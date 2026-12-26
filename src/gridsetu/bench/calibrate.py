"""Measure every lamp on the real bench before the runs (about 40 s), so the controller works with
measured watts, not nameplate ones. Writes hardware/runs/calibration.json.

    python -m gridsetu.bench.calibrate --device mqtt [--plug tasmota:192.168.1.50]

Steps: everything switchable off -> P1 = L1 + L2; then R3 (L9, the 40 W battery stand-in lamp), R4, R5, R6 (or the plug),
R7, R8 one at a time; the rise in P1 is that load. The R3 rise is saved as s1_w: the relief the
virtual battery gives on M1. M2 gives L8 directly (it runs from the lab UPS socket). s1_ok is False
when the R3 step adds under 15 W (L9 missing or dead): fix lamp L9 before the runs.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from ..security import Signer
from .bus import LocalBus, MqttBus, drain
from .config import KEY_IDS, LAMPS_W, TOPIC_CMD, TOPIC_TEL, load_keys

ROOT = Path(__file__).resolve().parents[3]
STEPS = [("R3", "L8"), ("R4", "L5"), ("R5", "L6"), ("R6", "L7"), ("R7", "L3"), ("R8", "L4")]


def calibrate(bus, keys, sleep=time.sleep, tick=None, settle_s: float = 4.0, plug=None) -> dict:
    ctl = Signer(KEY_IDS["ctl"], keys["ctl"])
    har = Signer(KEY_IDS["harness"], keys["harness"])
    if tick is not None:                                   # fake device: share its clock
        ctl.clock = har.clock = tick.epoch
    q = bus.subscribe(TOPIC_TEL)
    last = {}

    def wait(s: float) -> float:
        readings = []
        end = s / 0.05
        n = 0
        while n < end:
            if tick is not None:
                tick.step()
            else:
                sleep(0.05)
            n += 1
            if n % 20 == 0:
                bus.publish(TOPIC_CMD, ctl.sign({"cmd": "heartbeat", "target": "edge", "value": int(ctl.clock())}))
            for tel in drain(q):
                readings.append(tel)
                last.update(tel)
        tail = readings[-2:] or [last]
        return sum(float(r["p1"]) for r in tail) / len(tail)

    def relay(r: str, on: int):
        signer = har if r in ("R7", "R8") else ctl
        bus.publish(TOPIC_CMD, signer.sign({"cmd": "set", "target": r, "value": on}))

    bus.publish(TOPIC_CMD, har.sign({"cmd": "reset", "target": "bench", "value": 1}))
    bus.publish(TOPIC_CMD, ctl.sign({"cmd": "heartbeat", "target": "edge", "value": int(ctl.clock())}))
    wait(2.0)
    for r, _ in STEPS:
        relay(r, 0)
    if plug is not None:
        plug.set(False)
    base = wait(settle_s)
    out = {"lamps_w": {}, "base_w": round(base, 1)}
    for r, lamp in STEPS:
        if r == "R6" and plug is not None:
            p3_before = float(last.get("p3", 0))
            plug.set(True)
            p = wait(settle_s)
            out["plug_ok"] = float(last.get("p3", 0)) - p3_before > 15
        else:
            relay(r, 1)
            p = wait(settle_s)
        out["lamps_w"][lamp] = round(p - base, 1)
        if r == "R3":
            out["lamps_w"]["L8"] = round(float(last.get("p2", 0)), 1)
            out["ups_idle_w"] = round(max(p - base - out["lamps_w"]["L8"], 0.0), 1)
            out["s1_w"] = round(p - base, 1)
            out["s1_ok"] = p - base > 15
        base = p
    rated12 = LAMPS_W["L1"] + LAMPS_W["L2"]
    out["lamps_w"]["L1"] = round(out["base_w"] * LAMPS_W["L1"] / rated12, 1)   # L1, L2 are always on:
    out["lamps_w"]["L2"] = round(out["base_w"] * LAMPS_W["L2"] / rated12, 1)   # split by nameplate
    out["note"] = "MEASURED on the bench; L1/L2 split by nameplate ratio"
    return out


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--plug", default=None)
    a = ap.parse_args(argv)
    from .smartplug import from_spec
    bus = MqttBus(a.host, client_id="gridsetu-cal")
    res = calibrate(bus, load_keys(), plug=from_spec(a.plug))
    path = ROOT / "hardware" / "runs" / "calibration.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"lamps_w": res["lamps_w"], "ups_idle_w": res.get("ups_idle_w", 8.0), "s1_w": res.get("s1_w")}, indent=2))
    print(json.dumps(res, indent=2))
    if not res.get("s1_ok", True):
        print("WARNING: R3 added under 15 W on M1. Lamp L9 (40 W battery stand-in) is missing or dead: fix it and calibrate again.")
    print(f"written {path}; pass it to run.py with --cal")
    bus.close()


__all__ = ["calibrate", "LocalBus"]

if __name__ == "__main__":
    main()
