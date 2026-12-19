"""GridSetu bench controller: reads the edge device's telemetry, runs the dispatch policy, signs
every command, answers (mock) DISCOM calls and logs everything to hardware/runs/<run_id>/.

mode="gridsetu": the controller acts. mode="baseline": the controller only listens (no heartbeat,
so the device sits in its safe state with everything on) - the same evening with no coordination.
"""
from __future__ import annotations

import csv
import json
import threading
from pathlib import Path

from ..security import Signer, Verifier
from .bus import drain
from .config import (BATTERY_RELAY, GROUP_RELAY, GROUPS, HB_PERIOD_S, INTERVAL_S, KEY_IDS, LIMIT_W,
                     TARGET_MARGIN, V_DRIFT_WARN, TOPIC_ADMS, TOPIC_ADMS_RESP, TOPIC_CMD, TOPIC_EVT, TOPIC_TEL,
                     Calibration, sim_clock)
from .policy import BenchPolicy
from .profile import solar_w

TEL_FIELDS = ["t", "sim_time", "p1", "p2", "p3", "v", "solar_w", "charge_w", "net_w", "target_w",
              "soc_wh", "battery_on", "paused", "relays", "trip", "trips", "safe", "ovr", "acc", "rej", "dev_t_us"]


class Controller:
    def __init__(self, bus, keys: dict[str, bytes], epoch, run_dir: Path, mode: str = "gridsetu",
                 cal: Calibration | None = None, plug=None):
        self.bus, self.epoch, self.mode = bus, epoch, mode
        self.cal = cal or Calibration()
        self.policy = BenchPolicy(self.cal)
        self.signer = Signer(KEY_IDS["ctl"], keys["ctl"], clock=epoch)
        self.adms_ver = Verifier({KEY_IDS["adms"]: keys["adms"]}, clock=epoch)
        self.plug = plug
        self.q_tel = bus.subscribe(TOPIC_TEL)
        self.q_evt = bus.subscribe(TOPIC_EVT)
        self.q_adms = bus.subscribe(TOPIC_ADMS)
        self.run_dir = Path(run_dir)
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self._tel_f = open(self.run_dir / "telemetry.csv", "w", newline="")
        self._tel = csv.DictWriter(self._tel_f, fieldnames=TEL_FIELDS)
        self._tel.writeheader()
        self._evt_f = open(self.run_dir / "events.jsonl", "w")
        self.next_hb = 0.0
        self.next_interval = 0.0
        self.last_t = None
        self.call = None                     # (id, target_net_w, until_t)
        self.overridden: set[str] = set()
        self.state: dict = {"mode": mode}
        self.history: list[dict] = []
        self.stopped = False                 # failsafe scenario: controller "crashes"
        self._drift_logged = False

    # ---- output ----
    def log(self, kind: str, rec: dict) -> None:
        self._evt_f.write(json.dumps({"src": kind, **rec}) + "\n")
        self._evt_f.flush()

    def send(self, payload: dict) -> dict:
        env = self.signer.sign(payload)
        self.bus.publish(TOPIC_CMD, env)
        return env

    def _apply(self, t: float) -> None:
        """Push the policy's state to the actuators (signed relay commands, local plug call)."""
        self.send({"cmd": "set", "target": BATTERY_RELAY, "value": 0 if self.policy.battery_on else 1})
        for g in GROUPS:
            on = 0 if g in self.policy.paused else 1
            if g == "G3" and self.plug is not None:
                threading.Thread(target=self._plug_set, args=(bool(on),), daemon=True).start()
            else:
                self.send({"cmd": "set", "target": GROUP_RELAY[g], "value": on})

    def _plug_set(self, on: bool) -> None:
        try:
            self.plug.set(on)
        except Exception as e:                     # noqa: BLE001 - log and carry on; R6 is the fallback
            self.log("controller", {"ev": "plug_error", "err": str(e)})

    # ---- targets ----
    def target_w(self, t: float) -> float:
        base = TARGET_MARGIN * LIMIT_W
        if self.call and t < self.call[2]:
            return min(base, self.call[1])
        self.call = None
        return base

    # ---- DISCOM (mock ADMS) calls ----
    def _adms(self, t: float, env: dict, net_w: float, p1: float) -> None:
        ok, reason = self.adms_ver.check(env)
        pl = env.get("payload", {}) if isinstance(env, dict) else {}
        resp = {"call": pl.get("target"), "requested_w": pl.get("value"), "verified": ok, "reason": reason}
        if ok and self.mode == "gridsetu" and not self.stopped:
            offer = self.policy.offer_w(self.overridden)
            accepted = min(float(pl["value"]), offer)
            resp.update({"offer_w": round(offer, 1), "accepted_w": round(accepted, 1),
                         "declined_w": round(float(pl["value"]) - accepted, 1)})
            self.call = (pl["target"], net_w - accepted, t + float(pl.get("dur", 15)))
            self.send({"cmd": "mark", "target": pl["target"], "value": int(max(p1 - accepted + 3, 0))})
            if t >= self.next_interval - 1.0:         # call lands on an interval boundary: plan it whole
                self.next_interval = (int(round(t / INTERVAL_S)) + 1) * INTERVAL_S
                dec = self.policy.plan_interval(t, net_w, self.target_w(t), self.overridden)
                self.log("decision", dec)
                self._apply(t)
            else:
                esc = self.policy.escalate(t, net_w, self.target_w(t), self.overridden)
                if esc:
                    self.log("decision", esc)
                    self._apply(t)
        elif ok:
            resp.update({"offer_w": 0, "accepted_w": 0, "declined_w": pl.get("value"), "note": "no coordination (baseline)"})
        resp["t"] = t
        self.log("adms", resp)
        self.bus.publish(TOPIC_ADMS_RESP, self.signer.sign({"cmd": "reply", "target": str(pl.get("target", "")),
                                                            "value": int(resp.get("accepted_w", 0) or 0)}))

    # ---- main step ----
    def tick(self, t: float) -> None:
        acting = self.mode == "gridsetu" and not self.stopped
        if acting and t >= self.next_hb:
            self.next_hb = t + HB_PERIOD_S
            self.send({"cmd": "heartbeat", "target": "edge", "value": int(self.epoch())})
        for ev in drain(self.q_evt):
            ev["t_ctl"] = t
            self.log("device", ev)
            if ev.get("ev") == "button":
                self.overridden.add(GROUPS[int(ev["group"]) - 1])
                self.policy.paused.discard(GROUPS[int(ev["group"]) - 1])
        for tel in drain(self.q_tel):
            self._on_telemetry(t, tel, acting)
        for env in drain(self.q_adms):
            self._adms(t, env, self.state.get("net_w", 0.0), self.state.get("p1", 0.0))

    def _check_voltage(self, t: float, tel: dict) -> None:
        """Lamp power goes as V^1.55: tell the operator once if the mains moved away from the calibration."""
        v, vc = float(tel.get("v") or 0.0), self.cal.v_cal
        if vc and v > 100 and not self._drift_logged and abs(v / vc - 1.0) > V_DRIFT_WARN:
            self._drift_logged = True
            self.log("controller", {"ev": "voltage_drift", "t_ctl": t, "v": round(v, 1), "v_cal": vc})

    def _on_telemetry(self, t: float, tel: dict, acting: bool) -> None:
        dt = 0.0 if self.last_t is None else t - self.last_t
        self.last_t = t
        self._check_voltage(t, tel)
        sol = solar_w(t)
        was_on = self.policy.battery_on
        charge = self.policy.update_soc(dt, float(tel.get("p2", 0)), sol) if acting else 0.0
        if acting and was_on and not self.policy.battery_on:      # reserve reached: L8 back on the grid
            self.log("decision", {"t": t, "kind": "reserve_reached", "soc_wh": round(self.policy.soc_wh, 1)})
            self._apply(t)
        net = float(tel["p1"]) - (sol - charge)
        self.overridden = {g for i, g in enumerate(GROUPS) if int(tel.get("ovr", 0)) >> i & 1}
        target = self.target_w(t)
        if acting and not int(tel.get("safe", 0)) and t >= self.next_interval:
            self.next_interval = (int(t // INTERVAL_S) + 1) * INTERVAL_S   # fixed 15 s grid
            dec = self.policy.plan_interval(t, net, target, self.overridden)
            self.log("decision", dec)
            self._apply(t)
        elif acting and not int(tel.get("safe", 0)):
            esc = self.policy.escalate(t, net, target, self.overridden)
            if esc:
                self.log("decision", esc)
                self._apply(t)
        if acting and int(tel.get("safe", 0)) and t >= self.next_interval:
            self.next_interval = t + 1.0        # device not following yet (watchdog); retry soon
        row = {"t": round(t, 2), "sim_time": sim_clock(t), "p1": tel["p1"], "p2": tel.get("p2"), "p3": tel.get("p3"),
               "v": tel.get("v"), "solar_w": round(sol, 1), "charge_w": round(charge, 1), "net_w": round(net, 1),
               "target_w": round(target, 1), "soc_wh": round(self.policy.soc_wh, 1),
               "battery_on": int(self.policy.battery_on and acting), "paused": "|".join(sorted(self.policy.paused)) if acting else "",
               "relays": tel.get("relays"), "trip": tel.get("trip"), "trips": tel.get("trips"), "safe": tel.get("safe"),
               "ovr": tel.get("ovr"), "acc": tel.get("acc"), "rej": tel.get("rej"), "dev_t_us": tel.get("t_us")}
        self._tel.writerow(row)
        self._tel_f.flush()
        self.state = {**row, "mode": self.mode, "limit_w": LIMIT_W}
        self.history.append({k: row[k] for k in ("t", "p1", "net_w", "target_w", "soc_wh", "solar_w")})
        if len(self.history) > 900:
            self.history.pop(0)

    def stop(self) -> None:
        """Controller crash for the fail-safe test: stop heartbeats and commands, keep logging."""
        self.stopped = True
        self.log("controller", {"ev": "controller_stopped"})

    def close(self) -> dict:
        s = self.policy.summary() if self.mode == "gridsetu" else {}
        self._tel_f.close()
        self._evt_f.close()
        return s
