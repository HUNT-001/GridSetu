"""EMULATED edge device: the firmware's logic in Python plus a lamp-bank model of the bench.

Use it to rehearse a run and to test the controller without hardware. It is NOT a measurement:
every run made with it is tagged source="emulated" and analyze.py stamps its charts
"EMULATED DEVICE, NOT MEASURED". The rules mirror gridsetu_edge.ino line for line: signed
commands only, breaker trip at 300 W for 30 s, 60 s hold, 5 s heartbeat watchdog, 60 s
household override, active-low relays that default open on power loss.
"""
from __future__ import annotations

import json

import numpy as np

from ..security import Verifier
from .bus import drain
from .config import (HB_TIMEOUT_S, KEY_IDS, LIMIT_W, OVERRIDE_S, TOPIC_CMD, TOPIC_EVT, TOPIC_TEL,
                     TRIP_AFTER_S, TRIP_HOLD_S, Calibration)

RELAYS = [f"R{i}" for i in range(1, 9)]


class FakeDevice:
    def __init__(self, bus, keys: dict[str, bytes], epoch, cal: Calibration | None = None, seed: int = 3):
        self.bus, self.epoch = bus, epoch
        self.cal = cal or Calibration()
        self.rng = np.random.default_rng(seed)
        self.q = bus.subscribe(TOPIC_CMD)
        self.ver = Verifier({KEY_IDS["ctl"]: keys["ctl"], KEY_IDS["harness"]: keys["harness"]}, clock=epoch)
        self.on = {r: False for r in RELAYS}
        for r in ["R1", "R2", "R3", "R4", "R5", "R6"]:
            self.on[r] = True                          # boot: safe start
        self.t = 0.0
        self.p1 = self.p2 = self.p3 = 0.0
        self.v = 230.0
        self.over_since = None
        self.trip_until = None
        self.trips = 0
        self.safe = True
        self.last_hb = -1e9
        self.override_until = [-1.0, -1.0, -1.0]
        self.mark = None
        self.acc = self.rej = 0
        self._next_tel = 0.0
        self._next_fast = 0.0

    # ---- plant model ----
    def _lamp(self, name: str) -> float:
        w = self.cal.lamps_w[name]
        return w * (self.v / 230.0) ** 1.54 * (1 + self.rng.normal(0, 0.004))

    def _meters(self):
        self.v = 230.0 + self.rng.normal(0, 0.8)
        fed = self.on["R1"] and self.on["R2"]
        tier3 = sum(self._lamp(l) for r, l in (("R4", "L5"), ("R5", "L6"), ("R6", "L7")) if self.on[r]) if fed else 0.0
        bus = 0.0
        if fed:
            bus = self._lamp("L1") + self._lamp("L2") + tier3
            bus += self._lamp("L3") if self.on["R7"] else 0.0
            bus += self._lamp("L4") if self.on["R8"] else 0.0
            if self.on["R3"]:
                bus += self._lamp("L8") + self.cal.ups_idle_w
        self.p1, self.p2, self.p3 = bus, self._lamp("L8"), tier3     # lab UPS socket keeps L8 lit either way; R3 adds the L9 stand-in lamp

    # ---- firmware mirror ----
    def _event(self, ev: str, **kw):
        self.bus.publish(TOPIC_EVT, {"ev": ev, "t_us": int(self.t * 1e6), "epoch": self.epoch(), **kw})

    def _set(self, r: str, on: bool, why: str, cmd_t=None):
        if self.on[r] == on:
            return
        self.on[r] = on
        self._event("relay", r=r, on=int(on), why=why,
                    cmd_us=int((cmd_t if cmd_t is not None else 0) * 1e6), act_us=int(self.t * 1e6))

    def _reject(self, reason: str, kid: str = ""):
        self.rej += 1
        self._event("cmd_rejected", reason=reason, key_id=kid)

    def handle(self, env: dict):
        rx = self.t
        if not isinstance(env, dict) or "sig" not in env or "payload" not in env:
            return self._reject("unsigned")
        kid = env.get("key_id", "")
        pl = env["payload"]
        if not isinstance(pl, dict) or any(not isinstance(v, (int, str)) or isinstance(v, bool) for v in pl.values()):
            return self._reject("malformed", kid)
        ok, reason = self.ver.check(env)
        if not ok:
            return self._reject(reason, kid)
        self.acc += 1
        cmd, target, value = pl.get("cmd"), pl.get("target", ""), pl.get("value", 0)
        self._event("cmd_accepted", key_id=kid, seq=env["seq"], cmd=cmd, target=target, rx_us=int(rx * 1e6))
        is_ctl, is_har = kid == KEY_IDS["ctl"], kid == KEY_IDS["harness"]
        if cmd == "heartbeat" and is_ctl:
            self.last_hb = self.t
            if self.safe:
                self.safe = False
                self._event("watchdog_resume")
            return
        if cmd == "mark" and is_ctl:
            self.mark = (target, float(value), self.t)
            return
        if cmd == "set" and is_har and target == "FEED":           # grid-loss test
            self._set("R1", bool(value), "harness grid loss", rx)
            self._set("R2", bool(value), "harness grid loss", rx)
            return
        if cmd == "set":
            idx = RELAYS.index(target) if target in RELAYS else -1
            allowed = (is_ctl and 2 <= idx <= 5) or (is_har and idx in (6, 7))
            if not allowed:
                return self._reject("target not allowed for key", kid)
            if is_ctl and self.safe:
                return self._reject("watchdog safe state", kid)
            if is_ctl and 3 <= idx <= 5 and value == 0 and self.t < self.override_until[idx - 3]:
                return self._reject("household override", kid)
            return self._set(target, bool(value), "controller" if is_ctl else "harness", rx)
        if cmd == "reset" and is_har:
            self.trips = self.acc = self.rej = 0
            self.trip_until, self.over_since = None, None
            for r in RELAYS[:6]:
                self._set(r, True, "reset", rx)
            self._set("R7", False, "reset", rx)
            self._set("R8", False, "reset", rx)
            return
        self._reject("unknown command", kid)

    def press(self, button: int):
        """Household override button B1..B3."""
        b = button - 1
        self.override_until[b] = self.t + OVERRIDE_S
        self._set(f"R{4 + b}", True, "household override")
        self._event("button", group=button, until_ms=int(OVERRIDE_S * 1000))

    def tick(self, t: float):
        self.t = t
        for env in drain(self.q):
            self.handle(env)
        if t >= self._next_fast:
            self._next_fast = t + 0.25
            self._meters()
            if self.mark and self.p1 <= self.mark[1]:
                self._event("relief", call=self.mark[0], ms=(t - self.mark[2]) * 1000.0, p1=self.p1)
                self.mark = None
            elif self.mark and t - self.mark[2] > 10.0:
                self._event("relief_timeout", call=self.mark[0])
                self.mark = None
        # protection
        if self.trip_until is not None:
            if t >= self.trip_until:
                self.trip_until = None
                self._set("R1", True, "breaker reclose")
                self._set("R2", True, "breaker reclose")
                self._event("restore")
        elif self.p1 > LIMIT_W:
            self.over_since = t if self.over_since is None else self.over_since
            if t - self.over_since >= TRIP_AFTER_S:
                self.trips += 1
                self.trip_until, self.over_since = t + TRIP_HOLD_S, None
                self._set("R1", False, "breaker trip")
                self._set("R2", False, "breaker trip")
                self._event("trip", p1=self.p1, trips=self.trips)
        else:
            self.over_since = None
        # watchdog
        if not self.safe and t - self.last_hb > HB_TIMEOUT_S:
            self.safe = True
            for r in ["R3", "R4", "R5", "R6"]:
                self._set(r, True, "watchdog")
            self._event("watchdog_safe")
        if t >= self._next_tel:
            self._next_tel = t + 1.0
            mask = sum(int(self.on[r]) << i for i, r in enumerate(RELAYS))
            ovr = sum(int(t < u) << i for i, u in enumerate(self.override_until))
            self.bus.publish(TOPIC_TEL, json.dumps({
                "t_us": int(t * 1e6), "epoch": self.epoch(), "p1": round(self.p1, 1), "p2": round(self.p2, 1),
                "p3": round(self.p3, 1), "v": round(self.v, 1), "relays": mask,
                "trip": int(self.trip_until is not None), "trips": self.trips, "safe": int(self.safe),
                "ovr": ovr, "acc": self.acc, "rej": self.rej}))
