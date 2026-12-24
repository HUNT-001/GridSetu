"""How big should the shared battery be? The full-year study (fullyear.py) repeated for several battery sizes.

    python -m gridsetu battery-size       # writes outputs/battery_size/ (needs `fetch-weather` once)

For each size: hours without power, critical-site outage, how much the homes themselves give up (paused
appliances), what the feeder can promise the DISCOM, and cost. Weather, loads, plant breakdowns and trip draws
are the same for every size, so differences come from the battery alone. GridSetu runs with smart plugs only in
the targeted homes, as in the business case. Batteries keep the design's two-hour ratio (power = energy / 2).

Settings fixed before the first run:
  sizes    75, 100, 150, 200 (design) and 300 kWh. 75 kWh at 50 kW stands for the 100 kWh pack after ten years
           (25 % fade, futures.py), 150 kWh at 100 kW for the 200 kWh pack after ten years.
           The aged 150 kWh pack was added after the first run, which showed 150 kWh to be the closest rival.
  cost     linear in size at the business-case tariff. A smaller unit may cost more per kWh; not included.
"""
from __future__ import annotations

import copy
import json
import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd

from . import fullyear as FY
from .config import load_scenario
from .realdata import NASA_YEAR_FILE, ROOT

DESIGN = "200"
SIZES = {"100": (100, 50), "100_aged": (75, 50), "150": (150, 75), "150_aged": (112.5, 75), "200": (200, 100), "200_aged": (150, 100), "300": (300, 150)}
CASES = ("main", "low")
KEYS = ("saidi_h", "critical_outage_hours", "overload_trips", "total_unserved_kwh", "dark_home_hours",
        "lifeline_home_hours", "tier3_curtailed_kwh", "battery_cycles")


def feeder_at(wk, kwh: float, kw: float, target: np.ndarray):
    """GridSetu on this week's feeder with another battery; city, loads, forecast and draws unchanged."""
    import dataclasses

    from .feeder import simulate_feeder
    sc = copy.copy(wk.sc)
    sc.raw = copy.deepcopy(wk.sc.raw)
    sc.raw["pilot_feeder"]["battery"].update(energy_kwh=kwh, power_kw=kw)
    fl = dataclasses.replace(wk.feeder_loads, hh_tier3=wk.feeder_loads.hh_tier3 * target[:, None])
    return simulate_feeder(sc, fl, wk.forecast, wk.signals["baseline"], "gridsetu", sc.rng(31337).random(sc.n_steps),
                           hist_last=wk.history_last)


def run_one(case: str, i_seed: int, week: int, source: str = "nasa_power_year") -> dict:
    from .economics import plug_settings, targeted_homes
    from .simulate import run_week
    seed = 42 + 100 * i_seed
    start = pd.Timestamp(FY.YEAR_START) + pd.Timedelta(days=7 * week)
    outs = FY.in_week(FY.draw_breakdowns(FY.CASES[case]["rate"], seed), start)
    sc = load_scenario(None, {"simulation": {"start": str(start), "seed": seed * 1000 + week, "weather_source": source},
                              "forced_outages": outs})
    wk = run_week(sc, "size", verbose=False, hh_scale=FY._reference(seed, source), coordinated=False)
    p = plug_settings()
    target = targeted_homes(wk, p["min_evening_tier3_kw"], p["evening"])
    row = {"case": case, "seed": i_seed, "week": week, "plug_homes": int(target.sum()),
           "sizes": {"none": {k: float(wk.feeder["baseline"].metrics[k]) for k in KEYS}}}
    for name, (kwh, kw) in SIZES.items():
        r = feeder_at(wk, kwh, kw, target)
        calls = [o["call_capacity_kw"] for o in r.reserves if o["stage"] == "T-24h" and o["call_capacity_kw"] is not None]
        row["sizes"][name] = {**{k: float(r.metrics[k]) for k in KEYS},
                              "paused_h_worst_home": float(r.fairness["max_household_hours"]),
                              "paused_home_hours": float(r.fairness["mean_hours_if_curtailed"] * r.fairness["households_ever_curtailed"]),
                              "call_capacity_kw": float(np.mean(calls)) if calls else 0.0}
    return row


def _signature() -> str:
    import hashlib
    return hashlib.sha256(FY._signature().encode() + Path(__file__).read_bytes()).hexdigest()[:16]


def _job(args) -> dict:
    cache, sig, case, s, w = args
    f = Path(cache) / f"{case}-{s}-{w:02d}.json"
    if f.exists():
        d = json.loads(f.read_text())
        if d.get("sig") == sig:
            return d
    d = {**run_one(case, s, w), "sig": sig}
    f.write_text(json.dumps(d))
    return d


def annual_cost(kwh: float) -> dict:
    """INR a year at the business-case tariff (economics.annual), battery scaled by its contracted power."""
    from .economics import ASSUMPTIONS as A
    plugs = json.loads((ROOT / "outputs" / "economics" / "economics.json").read_text(encoding="utf-8"))["smart_plugs"]["headline_homes_with_plug"]
    bat = A["bess_benchmark_inr_per_mw_month"] * kwh / 2 / 1000 * 12 * A["community_scale_premium"]
    rest = plugs * A["smart_plug_inr_per_home"] / A["smart_plug_life_years"] + A["controller_comms_inr_per_year"]
    return {"battery": round(bat), "total": round(bat + rest), "per_home_month": round((bat + rest) / A["homes"] / 12, 1)}


def summarise(rows: list[dict]) -> dict:
    seeds = sorted({r["seed"] for r in rows})
    out = {}
    for name in ("none", *SIZES):
        per = []
        for s in seeds:
            xs = [r["sizes"][name] for r in rows if r["seed"] == s]
            y = {k: sum(x[k] for x in xs) for k in xs[0] if k not in ("paused_h_worst_home", "call_capacity_kw")}
            if name != "none":
                y["paused_h_worst_home_week"] = max(x["paused_h_worst_home"] for x in xs)
                y["call_capacity_kw"] = float(np.mean([x["call_capacity_kw"] for x in xs]))
            per.append(y)
        out[name] = {k: {"mean": round(float(np.mean([p[k] for p in per])), 2), "min": round(float(np.min([p[k] for p in per])), 2),
                         "max": round(float(np.max([p[k] for p in per])), 2)} for k in per[0]}
        if name != "none":
            out[name]["cost"] = annual_cost(SIZES[name][0] if not name.endswith("_aged") else float(name.split("_")[0]))
            avoided = out["none"]["dark_home_hours"]["mean"] - out[name]["dark_home_hours"]["mean"]
            out[name]["service_cost_per_avoided_home_hour_inr"] = round(out[name]["cost"]["total"] / avoided, 2) if avoided > 0 else None
    return out


def _chart(res: dict, path: Path) -> None:
    import matplotlib.pyplot as plt
    from .plots import AMBER, GREY, INK, TEAL, _save, _sim_tag, _style
    _style()
    names = ["100", "150", "200", "300"]
    m = res["cases"]["main"]
    fig, axes = plt.subplots(1, 3, figsize=(12, 4.6))
    panels = [("saidi_h", 1, "Hours without power\nper home, a year", TEAL), ("critical_outage_hours", 1, "Clinic, school and pump\ndark, hours a year", GREY),
              ("paused_home_hours", 1000, "Appliances paused,\nthousand home-hours a year", AMBER)]
    for ax, (k, div, title, col) in zip(axes, panels):
        v = [m[n][k]["mean"] / div for n in names]
        ax.bar(range(len(names)), v, 0.6, color=col)
        for i, x in enumerate(v):
            ax.text(i, x, f"{x:,.0f}", ha="center", va="bottom", fontsize=10, color=INK)
        ax.set_xticks(range(len(names)), [f"{n} kWh\n₹{m[n]['cost']['per_home_month']:.0f}" for n in names], fontsize=9.5)
        ax.set_title(title, loc="left", fontsize=11)
        ax.grid(axis="x", visible=False)
        ax.set_ylim(0, max(v) * 1.15 if max(v) > 0 else 1)
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    _sim_tag(fig, "SIMULATION, mean of 5 runs of 52 weeks, breakdowns at CEA's 8.72 % rate · ₹ = cost per home per month · 200 kWh is the design")
    path.parent.mkdir(parents=True, exist_ok=True)
    _save(fig, path)


def run_study(out_dir: str | Path = "outputs/battery_size", workers: int | None = None, quick: bool = False) -> dict:
    if not NASA_YEAR_FILE.exists():
        raise SystemExit("Real weather for the year is missing. Run first: python -m gridsetu fetch-weather")
    for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "GRIDSETU_LGBM_THREADS"):
        os.environ[k] = "1"
    workers = workers or max(1, min(16, (os.cpu_count() or 2) - 2))
    cache = ROOT / ".cache" / ("battery_size")
    cache.mkdir(parents=True, exist_ok=True)
    sig = _signature()
    weeks = range(0, FY.N_WEEKS, 13) if quick else range(FY.N_WEEKS)
    jobs = [(str(cache), sig, c, s, w) for c in (("main",) if quick else CASES)
            for s in range(1 if quick else FY.CASES[c]["seeds"]) for w in weeks]
    print(f"{len(jobs)} weeks x {len(SIZES)} battery sizes on {workers} processes; it can be stopped and restarted", flush=True)
    t0, rows = time.time(), []
    with ProcessPoolExecutor(workers) as ex:
        for f in as_completed([ex.submit(_job, j) for j in jobs]):
            rows.append(f.result())
            n = len(rows)
            if n % max(1, len(jobs) // 15) == 0 or n == len(jobs):
                el = time.time() - t0
                print(f"  {n}/{len(jobs)} weeks, {el / 60:.1f} min, about {el / n * (len(jobs) - n) / 60:.0f} min left", flush=True)
    rows.sort(key=lambda r: (r["case"], r["seed"], r["week"]))
    res = {"about": {"label": FY.LABEL, "sizes_kwh_kw": SIZES, "design": DESIGN, "quick": quick,
                     "aged": "a pack after ten years at 25 % fade, same inverter; cost is that of the pack when new",
                     "cost": "business-case tariff, linear in size; extra grid energy not included"},
           "cases": {c: summarise([r for r in rows if r["case"] == c]) for c in sorted({r["case"] for r in rows}, reverse=True)}}
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / ("battery_size_quick.json" if quick else "battery_size.json")).write_text(json.dumps(res, indent=2), encoding="utf-8")
    if not quick:
        _chart(res, out / "charts" / "battery_size.png")
    for c, s in res["cases"].items():
        print(f"\n{c}: per year       h without power   critical dark h   paused home-h   lifeline home-h   offer kW   Rs/home/month")
        for n, y in s.items():
            g = lambda k: f"{y[k]['mean']:>12,.1f}" if k in y else f"{'-':>12}"
            print(f"  {n:9s} {g('saidi_h')} {g('critical_outage_hours')}     {g('paused_home_hours')}   {g('lifeline_home_hours')} {g('call_capacity_kw')}"
                  f" {y['cost']['per_home_month'] if 'cost' in y else '-':>10}")
    print(f"\nwritten to {out}, {(time.time() - t0) / 60:.1f} min")
    return res
