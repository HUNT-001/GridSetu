"""Pre-run check: with the lamps drawing more or less than calibrated because the mains voltage moved,
can the controller still bring the evening peak under the target with the relief it has?

    python -m gridsetu.bench.headroom --cal hardware/runs/calibration.json

Lamp power goes as V^1.55, so +3% volts is about +4.7% watts: the 9 W between the 291 W target and the 300 W
breaker is only 3%. The controller is closed loop (it escalates within a second of seeing the feeder above target)
and the breaker emulation needs 30 s above 300 W, so a step is caught. What this check guards against is the other
failure: not enough relief left in the three groups and the battery.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .config import GROUP_LAMP, GROUPS, LAMP_V_EXP, LIMIT_W, TARGET_MARGIN, Calibration


def headroom(cal: Calibration, dv: float = 0.05) -> dict:
    lw = cal.lamps_w
    peak = sum(lw[k] for k in ("L1", "L2", "L3", "L4", "L5", "L6", "L7", "L8"))   # 18:00-20:00, every lamp on the grid
    target = TARGET_MARGIN * LIMIT_W
    rows = []
    for d in (-dv, 0.0, dv):
        k = (1.0 + d) ** LAMP_V_EXP
        relief = k * (sum(lw[GROUP_LAMP[g]] for g in GROUPS) + lw["L8"]) + cal.ups_idle_w
        need = peak * k - target
        rows.append({"volts_pct": round(100 * d, 1), "peak_w": round(peak * k, 1), "need_w": round(need, 1),
                     "relief_w": round(relief, 1), "margin_w": round(relief - need, 1), "ok": relief - need > 10.0})
    return {"target_w": target, "rows": rows, "ok": all(r["ok"] for r in rows), "v_cal": cal.v_cal}


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cal", default=None)
    ap.add_argument("--dv", type=float, default=0.05)
    a = ap.parse_args(argv)
    cal = Calibration()
    if a.cal:
        cal.__dict__.update(json.loads(Path(a.cal).read_text()))
    res = headroom(cal, a.dv)
    for r in res["rows"]:
        print(f"{r['volts_pct']:+5.1f}% volts: peak {r['peak_w']:6.1f} W, need {r['need_w']:6.1f} W, "
              f"relief {r['relief_w']:6.1f} W, margin {r['margin_w']:6.1f} W  {'ok' if r['ok'] else 'TOO TIGHT'}")
    print("HEADROOM OK" if res["ok"] else "HEADROOM TOO TIGHT: re-check the lamps or lower the evening profile")
    raise SystemExit(0 if res["ok"] else 1)


if __name__ == "__main__":
    main()
