"""Pre-computed what-ifs for the hosted dashboard, which has no simulator behind it.

    python -m gridsetu whatif          # writes outputs/whatif/whatif.json (about 10 minutes on 2 cores)

Every combination of the settings below is a real run of the feeder simulator: the headline month (3 normal
weeks + 1 stress week), mean of the headline's 3 seeds. Nothing is interpolated, so the default setting gives
the headline figures. The battery keeps the design's two-hour ratio (power = energy / 2). City, weather and
loads are shared between settings; only the plant breakdown changes the city.
"""
from __future__ import annotations

import copy
import itertools
import json
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

SEEDS = (42, 142, 242)
OPTIONS = {"battery_kwh": [100, 200, 300, 400], "transformer_kw": [280, 300, 340], "community_solar_kwp": [60, 110],
           "breakdown": [True, False], "message_loss_pct": [15, 60]}
DEFAULT = {"battery_kwh": 200, "transformer_kw": 300, "community_solar_kwp": 60, "breakdown": True, "message_loss_pct": 15}
KEYS = {"saidi_h": 2, "critical_outage_hours": 2, "overload_trips": 1, "evening_window_unserved_kwh": 0, "total_unserved_kwh": 0,
        "lifeline_home_hours": 0, "feeder_peak_import_kw": 0}


def key(o: dict) -> str:
    return "|".join(str(int(o[k])) for k in OPTIONS)


def _one(args) -> list:
    """One seed, week type, breakdown setting and solar size: city and forecast once, then every feeder setting."""
    seed, week, breakdown, solar = args
    from .config import load_scenario
    from .feeder import simulate_feeder
    from .simulate import run_week
    ov = {"simulation": {"seed": seed + (week == "representative")}, "pilot_feeder": {"community_solar_kwp": solar}}
    if week == "representative" or not breakdown:
        ov["forced_outages"] = []
    sc = load_scenario(None, ov)
    wk = run_week(sc, week, cloudy_days=[2, 4] if week == "stress" else None, verbose=False, coordinated=False)
    draws = sc.rng(31337).random(sc.n_steps)
    out = []
    for e, cap, loss in itertools.product(OPTIONS["battery_kwh"], OPTIONS["transformer_kw"], OPTIONS["message_loss_pct"]):
        sc2 = copy.copy(sc)
        sc2.raw = copy.deepcopy(sc.raw)
        f = sc2.raw["pilot_feeder"]
        f["capacity_kw"], f["battery"]["energy_kwh"], f["battery"]["power_kw"] = cap, e, e / 2
        comm = {k: dict(v) for k, v in sc2.raw["comm_slices"].items()}
        if loss != 15:                                   # as in runner.py: both slices degraded, no retries
            for s in ("control_2g4g", "urllc_protection"):
                comm[s].update(loss=loss / 100, retries=0)
        for v in ("baseline", "gridsetu"):
            m = simulate_feeder(sc2, wk.feeder_loads, wk.forecast, wk.signals["baseline"], v, draws, comm,
                                hist_last=wk.history_last).metrics
            out.append(((e, cap, solar, breakdown, loss), v, week, seed, {k: float(m[k]) for k in KEYS}))
    return out


def build(workers: int | None = None, options: dict | None = None) -> dict:
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    os.environ.setdefault("GRIDSETU_LGBM_THREADS", "1")
    jobs = [(s, "stress", b, sol) for s in SEEDS for b in OPTIONS["breakdown"] for sol in OPTIONS["community_solar_kwp"]]
    jobs += [(s, "representative", True, sol) for s in SEEDS for sol in OPTIONS["community_solar_kwp"]]
    acc: dict = {}
    with ProcessPoolExecutor(workers or max(1, min(8, (os.cpu_count() or 2)))) as ex:
        for rows in ex.map(_one, jobs):
            for (e, cap, sol, brk, loss), v, week, seed, m in rows:
                acc[(e, cap, sol, brk, loss, v, week, seed)] = m
    cases = {}
    for combo in itertools.product(*OPTIONS.values()):
        o = dict(zip(OPTIONS, combo))
        e, cap, sol, brk, loss = combo
        r = {}
        for v in ("baseline", "gridsetu"):
            months = []
            for s in SEEDS:
                st = acc[(e, cap, sol, brk, loss, v, "stress", s)]
                rp = acc[(e, cap, sol, True, loss, v, "representative", s)]
                months.append({k: max(st[k], rp[k]) if k == "feeder_peak_import_kw" else st[k] + 3 * rp[k] for k in KEYS})
            r[v] = {k: round(float(np.mean([m[k] for m in months])), n) for k, n in KEYS.items()}
        cases[key(o)] = r
    return {"about": {"label": "SIMULATION: every setting is a full run, 3 seeds, headline month; nothing is interpolated",
                      "battery_power": "energy / 2 hours"},
            "options": OPTIONS, "default": DEFAULT, "order": list(OPTIONS), "cases": cases}


def run_study(out_dir: str | Path = "outputs/whatif", workers: int | None = None) -> dict:
    res = build(workers)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "whatif.json").write_text(json.dumps(res, separators=(",", ":")), encoding="utf-8")
    return res
