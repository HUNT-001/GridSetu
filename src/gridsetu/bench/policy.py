"""Bench dispatch policy. Same rules as the simulator, on three Tier-3 groups and one battery.

Every 15-second interval (one simulated 15 minutes) the plan is rebuilt:
  demand = measured feeder power - EMULATED solar + relief already in force
  need   = demand - target (0.97 x 300 W, or lower while a DISCOM call is being served)
  * need fits in one household group -> pause one group, chosen by the simulator's own
    FairnessLedger (least-paused first, never the same group two intervals running)
  * need is larger -> the battery carries the critical load (R3 opens and the L9 stand-in lamp leaves the feeder) as long
    as the VIRTUAL state of charge stays above the 2-hour critical reserve; groups cover the rest
Between intervals the controller only ADDS relief when the measured power rises (escalation):
battery first, then the least-paused rested group. It never releases mid-interval.
"""
from __future__ import annotations

import numpy as np

from ..fairness import FairnessLedger
from .config import (BATT_WH, CRITICAL_RESERVE_H, ETA_CH, ETA_DIS, GROUP_LAMP, GROUPS, INTERVAL_S,
                     SCALE_TIME, SOC_MAX, SOC_MIN, SOC_START, Calibration)

INTERVAL_H = INTERVAL_S * SCALE_TIME / 3600.0     # 0.25 simulated hours
TOL_W = 3.0


class BenchPolicy:
    def __init__(self, cal: Calibration | None = None, seed: int = 7):
        self.cal = cal or Calibration()
        self.ledger = FairnessLedger(len(GROUPS), 0.0, np.random.default_rng(seed))
        self.paused: set[str] = set()
        self.battery_on = False
        self.soc_wh = SOC_START * BATT_WH
        self.interval_start = 0.0
        self.escalations = 0
        self.reserve_blocks = 0

    # ---- battery ----
    @property
    def critical_w(self) -> float:
        return self.cal.lamps_w["L8"]

    @property
    def battery_relief_w(self) -> float:
        if self.cal.s1_w is not None:          # measured R3 (L9) step, the relief M1 really sees
            return self.cal.s1_w
        return self.cal.lamps_w["L8"] + self.cal.ups_idle_w

    @property
    def floor_wh(self) -> float:
        return SOC_MIN * BATT_WH + CRITICAL_RESERVE_H * self.critical_w / ETA_DIS

    def battery_available(self) -> bool:
        # enough above the critical reserve for at least a third of an interval (5 simulated minutes);
        # update_soc() hands the load back to the grid the moment the reserve is reached
        ok = self.soc_wh - self.floor_wh >= self.critical_w * INTERVAL_H / 3 / ETA_DIS
        if not ok:
            self.reserve_blocks += 1
        return ok

    def update_soc(self, dt_bench_s: float, p2_w: float, solar_w: float) -> float:
        """Integrate the VIRTUAL battery. Returns the solar power used for charging (W)."""
        dt_h = dt_bench_s * SCALE_TIME / 3600.0
        if self.battery_on:
            self.soc_wh -= max(p2_w, 0.0) * dt_h / ETA_DIS
            if self.soc_wh <= self.floor_wh:          # never dig into the 2-hour critical reserve
                self.battery_on = False
                self.reserve_blocks += 1
            return 0.0
        room_w = max(SOC_MAX * BATT_WH - self.soc_wh, 0.0) / max(dt_h, 1e-9) / ETA_CH
        charge = min(max(solar_w, 0.0), room_w, 100.0)        # SIM power_kw 100 -> 100 W
        self.soc_wh += charge * dt_h * ETA_CH
        return charge

    # ---- households ----
    def group_w(self, g: str) -> float:
        return self.cal.lamps_w[GROUP_LAMP[g]]

    def relief_active_w(self) -> float:
        return sum(self.group_w(g) for g in self.paused) + (self.battery_relief_w if self.battery_on else 0.0)

    def plan_interval(self, t: float, net_w: float, target_w: float, overridden: set[str]) -> dict:
        self.interval_start = t
        demand = net_w + self.relief_active_w()
        need = demand - target_w
        homes_need = max(need, 0.0)
        battery = False
        biggest = max(self.group_w(g) for g in GROUPS)
        if need > biggest and self.battery_available():
            battery, homes_need = True, max(need - self.battery_relief_w, 0.0)
        avail = np.array([0.0 if g in overridden else self.group_w(g) for g in GROUPS])
        got, mask = self.ledger.step(homes_need, avail, INTERVAL_H)
        self.paused = {g for g, m in zip(GROUPS, mask) if m}
        self.battery_on = battery
        return {"t": t, "kind": "interval", "demand_w": round(demand, 1), "target_w": round(target_w, 1),
                "need_w": round(need, 1), "battery": battery, "paused": sorted(self.paused),
                "soc_wh": round(self.soc_wh, 1)}

    def escalate(self, t: float, net_w: float, target_w: float, overridden: set[str]) -> dict | None:
        excess = net_w - target_w
        if excess <= TOL_W:
            return None
        added = []
        if not self.battery_on and self.battery_available():
            self.battery_on = True
            excess -= self.battery_relief_w
            added.append("battery")
        led = self.ledger
        frac = max(0.0, 1.0 - (t - self.interval_start) / INTERVAL_S) * INTERVAL_H
        while excess > TOL_W:
            free = [i for i, g in enumerate(GROUPS) if g not in self.paused and g not in overridden]
            if not free:
                break
            rested = [i for i in free if led.last_step[i] < led.step_id - 1]   # not paused last interval
            pool = rested or free
            if not rested:
                led.violations += 1
            i = min(pool, key=lambda k: led.hours[k])
            g = GROUPS[i]
            self.paused.add(g)
            led.hours[i] += frac
            led.last_step[i] = led.step_id
            excess -= self.group_w(g)
            added.append(g)
        if not added:
            return None
        self.escalations += 1
        return {"t": t, "kind": "escalation", "net_w": round(net_w, 1), "target_w": round(target_w, 1),
                "added": added, "battery": self.battery_on, "paused": sorted(self.paused)}

    def offer_w(self, overridden: set[str]) -> float:
        """Extra relief the feeder can give right now (what a DISCOM call is bounded by)."""
        w = 0.0 if self.battery_on or not self.battery_available() else self.battery_relief_w
        return w + sum(self.group_w(g) for g in GROUPS if g not in self.paused and g not in overridden)

    def summary(self) -> dict:
        s = self.ledger.summary()
        s.update({"group_hours": {g: round(float(h), 3) for g, h in zip(GROUPS, self.ledger.hours)},
                  "escalations": self.escalations, "soc_end_wh": round(self.soc_wh, 1),
                  "soc_floor_wh": round(self.floor_wh, 1)})
        return s
