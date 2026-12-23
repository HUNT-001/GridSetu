"""Full-year study: 52 separate weeks on real weather, instead of one simulated month x 12.

    python -m gridsetu fetch-weather        # once: NASA POWER, 14 months, no login
    python -m gridsetu full-year            # writes outputs/full_year/

What the headline month assumes and this study replaces:
  * "3 normal weeks + 1 stress week, all year" (13 stress weeks a year, the least certain input)
      -> coal-unit breakdowns drawn at random at a published rate, on any day of the year
  * a September week repeated 12 times
      -> each week has its own real sun, temperature and wind (NASA POWER, Coimbatore)
  * the feeder rescaled to a 340 kW peak in every week
      -> one feeder: scaled to 340 kW in the reference week (14-20 Sep), then left alone, so hot weeks
         load the transformer more and cool weeks less

Breakdowns (settings fixed before the first run):
  rate      share of the year a coal unit is out on forced outage. Main case 8.72 %: CEA's all-India
            figure for 2010-11 without water shortage and low demand. Later CEA averages (17-25 %) are
            not used because they count units shut for lack of demand. Low case 4 %: the level CEA's
            2024 pithead report treats as achievable. A no-breakdown case isolates the transformer.
  duration  CEA 2010-11: 62.33 % of forced shutdowns last up to 24 h, 36.64 % last 1 to 25 days (the
            1 % longer ones are left out). Inside each band the spread is an ASSUMPTION: uniform
            1-24 h, log-uniform 1-25 days.

Still synthetic or simplified: household and business load, the exchange price curve, market bids,
irrigation hours and hydro energy (same all year), planned maintenance (none). Every week starts with
the battery at its configured initial charge and draws its own homes from the fitted distribution.
"""
from __future__ import annotations

import json
import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd

from .config import load_scenario
from .realdata import NASA_YEAR_FILE, ROOT

LABEL = "SIMULATION on real 2025 weather (NASA POWER); load, prices and breakdown dates are synthetic"
YEAR_START = "2026-01-05"           # Monday; mapped to the same dates in 2025, like the headline week
REFERENCE_WEEK = "2026-09-14 00:00"
N_WEEKS = 52
UNITS = ("G1A", "G1B")
CASES = {"main": {"rate": 0.0872, "seeds": 5, "what": "CEA all-India 2010-11, 8.72 %"},
         "low": {"rate": 0.04, "seeds": 3, "what": "CEA 2024 achievable level, 4 %"},
         "none": {"rate": 0.0, "seeds": 3, "what": "no plant breakdowns: transformer overload only"}}
SHARE_SHORT, SHARE_LONG = 62.33, 36.64
SHORT_H, LONG_H = (1.0, 24.0), (24.0, 600.0)
VARIANTS = ("baseline", "gridsetu", "gridsetu_targeted_plugs", "battery_only")
KEYS = ("saidi_h", "saifi", "critical_outage_hours", "total_unserved_kwh", "overload_trips",
        "feeder_outage_hours", "dark_home_hours", "lifeline_home_hours", "battery_discharge_kwh")
FETCH = ("20241101", "20250630"), ("20250701", "20260110")
API = ("https://power.larc.nasa.gov/api/temporal/hourly/point?parameters=ALLSKY_SFC_SW_DWN,CLRSKY_SFC_SW_DWN,"
       "T2M,WS50M&community=RE&longitude=76.96&latitude=11.02&start={}&end={}&format=JSON&time-standard=LST")


# ---------------------------------------------------------------- weather file
def weather_table(parts: list[dict]) -> pd.DataFrame:
    """NASA POWER JSON replies -> one hourly table. Gaps (-999) up to 3 h are interpolated, longer ones refused."""
    names = {"ALLSKY_SFC_SW_DWN": "ghi_allsky_wm2", "CLRSKY_SFC_SW_DWN": "ghi_clearsky_wm2",
             "T2M": "temp_c", "WS50M": "ws50_ms"}
    d = pd.concat([pd.DataFrame(p["properties"]["parameter"]).rename(columns=names)[list(names.values())]
                   for p in parts])
    d.index = pd.to_datetime(d.index, format="%Y%m%d%H")
    d = d[~d.index.duplicated()].sort_index()
    full = pd.date_range(d.index[0], d.index[-1], freq="1h")
    d = d.reindex(full).where(lambda x: x > -900)
    gaps = int(d.isna().any(axis=1).sum())
    d = d.interpolate(limit=3, limit_area="inside")
    if d.isna().any().any():
        raise ValueError(f"NASA reply has gaps longer than 3 h: {d[d.isna().any(axis=1)].index[:3].tolist()}")
    d.attrs["filled_hours"] = gaps
    d.index.name = "timestamp"
    return d.round({"ghi_allsky_wm2": 0, "ghi_clearsky_wm2": 0, "temp_c": 2, "ws50_ms": 2})


def fetch_weather(path: Path = NASA_YEAR_FILE, force: bool = False) -> Path:
    import urllib.request
    if path.exists() and not force:
        print(f"{path} is already there (use --force to download it again)")
        return path
    parts = []
    for a, b in FETCH:
        print(f"NASA POWER {a} to {b} ...", flush=True)
        with urllib.request.urlopen(API.format(a, b), timeout=180) as r:
            parts.append(json.load(r))
    d = weather_table(parts)
    head = (f"# NASA POWER hourly point data, {parts[0].get('header', {}).get('api', {}).get('version', 'API')}, "
            f"retrieved {pd.Timestamp.now():%Y-%m-%d}\n# {API.format(FETCH[0][0], FETCH[-1][1])}\n"
            f"# Coimbatore (lat 11.02, lon 76.96), local solar time; {d.attrs['filled_hours']} missing hours interpolated\n")
    path.write_text(head + d.to_csv(date_format="%Y-%m-%d %H:%M"), encoding="utf-8")
    print(f"{len(d):,} hours written to {path}")
    return path


# ---------------------------------------------------------------- breakdowns
def mean_duration_h() -> float:
    short = sum(SHORT_H) / 2
    long = (LONG_H[1] - LONG_H[0]) / np.log(LONG_H[1] / LONG_H[0])
    return (SHARE_SHORT * short + SHARE_LONG * long) / (SHARE_SHORT + SHARE_LONG)


def draw_breakdowns(rate: float, seed: int, start: str = YEAR_START, weeks: int = N_WEEKS) -> list[dict]:
    """Random breakdowns of each coal unit over the year: up-times exponential, repair times as above."""
    out = []
    if rate <= 0:
        return out
    t0 = pd.Timestamp(start)
    hours = weeks * 168.0
    mean_up = mean_duration_h() * (1 - rate) / rate
    p_short = SHARE_SHORT / (SHARE_SHORT + SHARE_LONG)
    for i, u in enumerate(UNITS):
        rng = np.random.default_rng([seed, 77, i])
        t = -30 * 24.0 + rng.exponential(mean_up)        # a month of run-in, so January can start with a unit out
        while t < hours:
            dur = rng.uniform(*SHORT_H) if rng.random() < p_short else float(np.exp(rng.uniform(*np.log(LONG_H))))
            if t + dur > 0:
                s = (t0 + pd.Timedelta(hours=t)).floor("15min")
                out.append({"unit": u, "start": str(s), "end": str((s + pd.Timedelta(hours=dur)).ceil("15min"))})
            t += dur + rng.exponential(mean_up)
    return sorted(out, key=lambda o: o["start"])


def in_week(outages: list[dict], start: pd.Timestamp) -> list[dict]:
    end = start + pd.Timedelta(days=7)
    return [o for o in outages if pd.Timestamp(o["start"]) < end and pd.Timestamp(o["end"]) >= start]


# ---------------------------------------------------------------- one week
_REF: dict = {}


def _reference(seed: int, source: str):
    """The feeder: household scale and plug homes' share fixed in the reference week."""
    if (seed, source) not in _REF:
        from .profiles import feeder_loads
        from .realdata import weather_for
        sc = load_scenario(None, {"simulation": {"start": REFERENCE_WEEK, "seed": seed, "weather_source": source}})
        _, scale = feeder_loads(sc, weather_for(sc, sc.index, seed), seed=seed + 5)
        _REF[(seed, source)] = scale
    return _REF[(seed, source)]


def run_one(case: str, i_seed: int, week: int, source: str = "nasa_power_year") -> dict:
    from .economics import plug_settings, targeted_homes, targeted_run
    from .market import exchange_price_curve
    from .simulate import run_week
    seed = 42 + 100 * i_seed
    start = pd.Timestamp(YEAR_START) + pd.Timedelta(days=7 * week)
    outs = in_week(draw_breakdowns(CASES[case]["rate"], seed), start)
    # every case shares the seeds, so weather, loads and trip draws are the same; only breakdowns differ
    sc = load_scenario(None, {"simulation": {"start": str(start), "seed": seed * 1000 + week, "weather_source": source},
                              "forced_outages": outs})
    wk = run_week(sc, f"{case} {i_seed} {week}", verbose=False, hh_scale=_reference(seed, source), coordinated=False)
    p = plug_settings()
    runs = {**wk.feeder, "gridsetu_targeted_plugs":
            targeted_run(wk, targeted_homes(wk, p["min_evening_tier3_kw"], p["evening"]))}
    price = exchange_price_curve(sc)
    ev = sc.time_mask("17:00", "23:00")
    rt = wk.city["baseline"]["rt"]
    return {"case": case, "seed": i_seed, "week": week, "start": str(start.date()),
            "month": int((start + pd.Timedelta(days=3)).month),
            "new_breakdowns": sum(pd.Timestamp(o["start"]) >= start for o in outs),
            "unit_out": bool(outs), "evening_temp_c": float(wk.weather["temp_c"].values[ev].mean()),
            "wind_cf": float(wk.weather["wind_cf"].mean()), "ghi_kwh_m2_day": float(wk.weather["ghi"].sum() * sc.dt_h / 7000),
            "evening_peak_kw": float(wk.feeder_loads.gross_load[ev].max()),
            "city_shed_mwh": float(sum(d.values.sum() for d in rt.shed.values()) * sc.dt_h),
            "rotation_h": float(wk.signals["baseline"].rotation_trip.sum() * sc.dt_h),
            "variants": {v: {**{k: float(f.metrics[k]) for k in KEYS},
                             "energy_cost_inr": float((f.ts["import"].to_numpy() * price).sum() * sc.dt_h)}
                         for v, f in runs.items()}}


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


# ---------------------------------------------------------------- the year
def _signature() -> str:
    """Cached weeks are reused only for the same code, config and weather file."""
    import hashlib
    h = hashlib.sha256()
    here = Path(__file__).resolve().parent
    for n in ("fullyear", "simulate", "market", "feeder", "forecast", "profiles", "realdata", "weather", "fairness",
              "reserve", "reliability", "metrics", "comms", "economics"):
        h.update((here / f"{n}.py").read_bytes())
    h.update((ROOT / "config" / "city.yaml").read_bytes())
    h.update(NASA_YEAR_FILE.read_bytes())
    return h.hexdigest()[:16]


def _stat(x) -> dict:
    x = np.asarray(x, float)
    return {"mean": round(float(x.mean()), 3), "min": round(float(x.min()), 3), "max": round(float(x.max()), 3)}


def summarise(rows: list[dict]) -> dict:
    """Yearly totals per seed, then mean, min and max over the seeds; plus the month profile."""
    seeds = sorted({r["seed"] for r in rows})
    by = {s: [r for r in rows if r["seed"] == s] for s in seeds}
    out = {"seeds": len(seeds), "weeks": len(by[seeds[0]]),
           "breakdowns": _stat([sum(r["new_breakdowns"] for r in by[s]) for s in seeds]),
           "weeks_with_a_unit_out": _stat([sum(r["unit_out"] for r in by[s]) for s in seeds]),
           "weeks_with_rotation": _stat([sum(r["rotation_h"] > 0 for r in by[s]) for s in seeds]),
           "evening_peak_kw": _stat([max(r["evening_peak_kw"] for r in by[s]) for s in seeds]),
           "year": {}, "by_month": {}}
    for v in VARIANTS:
        out["year"][v] = {k: _stat([sum(r["variants"][v][k] for r in by[s]) for s in seeds])
                          for k in (*KEYS, "energy_cost_inr")}
        # weeks do not divide into months: report hours per week, by the month that holds the Thursday
        out["by_month"][v] = {m: round(float(np.mean([r["variants"][v]["saidi_h"] for r in rows if r["month"] == m])), 3)
                              for m in range(1, 13) if any(r["month"] == m for r in rows)}
    out["evening_temp_by_month"] = {m: round(float(np.mean([r["evening_temp_c"] for r in rows if r["month"] == m])), 1)
                                    for m in range(1, 13) if any(r["month"] == m for r in rows)}
    return out


def _chart(main: dict, path: Path) -> None:
    import matplotlib.pyplot as plt
    from .plots import GREY, INK, MUTED, TEAL, _save, _sim_tag, _style
    _style()
    months = sorted(int(m) for m in main["by_month"]["baseline"])
    names = [pd.Timestamp(2025, m, 1).strftime("%b") for m in months]
    x = np.arange(len(months))
    fig, ax = plt.subplots(figsize=(11, 5))
    for off, v, col, lab in ((-0.2, "baseline", GREY, "Today (DISCOM rotation)"), (0.2, "gridsetu", TEAL, "With GridSetu")):
        y = [main["by_month"][v][m] for m in months]
        ax.bar(x + off, y, 0.38, color=col, label=lab)
        for xi, yi in zip(x + off, y):
            ax.text(xi, yi, f"{yi:.1f}", ha="center", va="bottom", fontsize=9, color=INK if v == "gridsetu" else MUTED)
    ax.set_xticks(x, names)
    ax.grid(axis="x", visible=False)
    ax.set_ylabel("Hours without power, per home per week")
    yb, yg = (main["year"][v]["saidi_h"]["mean"] for v in ("baseline", "gridsetu"))
    ax.set_title(f"Over a full year a home loses {yb:.0f} h without GridSetu and {yg:.0f} h with it", loc="left")
    ax.legend(loc="upper right", ncol=2)
    _sim_tag(fig, f"SIMULATION, mean of {main['seeds']} runs of 52 weeks · real 2025 weather (NASA POWER, Coimbatore) · "
                  "breakdowns drawn at CEA's 8.72 % rate")
    path.parent.mkdir(parents=True, exist_ok=True)
    _save(fig, path)


def run_study(out_dir: str | Path = "outputs/full_year", workers: int | None = None, quick: bool = False) -> dict:
    if not NASA_YEAR_FILE.exists():
        raise SystemExit("Real weather for the year is missing. Run first: python -m gridsetu fetch-weather")
    for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "GRIDSETU_LGBM_THREADS"):
        os.environ[k] = "1"                              # one thread per week; the weeks run in parallel
    workers = workers or max(1, min(16, (os.cpu_count() or 2) - 2))
    out = Path(out_dir)
    cache = ROOT / ".cache" / "full_year"
    cache.mkdir(parents=True, exist_ok=True)
    sig = _signature()
    weeks = range(0, N_WEEKS, 13) if quick else range(N_WEEKS)
    cases = {"main": {**CASES["main"], "seeds": 1}} if quick else CASES
    jobs = [(str(cache), sig, c, s, w) for c, v in cases.items() for s in range(v["seeds"]) for w in weeks]
    print(f"{len(jobs)} weeks on {workers} processes; finished weeks are kept, so it can be stopped and restarted", flush=True)
    t0, rows = time.time(), []
    with ProcessPoolExecutor(workers) as ex:
        for f in as_completed([ex.submit(_job, j) for j in jobs]):
            rows.append(f.result())
            n = len(rows)
            if n % max(1, len(jobs) // 20) == 0 or n == len(jobs):
                el = time.time() - t0
                print(f"  {n}/{len(jobs)} weeks, {el / 60:.1f} min, about {el / n * (len(jobs) - n) / 60:.0f} min left", flush=True)
    rows.sort(key=lambda r: (r["case"], r["seed"], r["week"]))
    res = {"about": {"label": LABEL, "year": f"{N_WEEKS} weeks from {YEAR_START}, weather of the same dates in 2025",
                     "feeder": "scaled once to a 340 kW evening peak in 14-20 Sep, then fixed for the year",
                     "breakdown_cases": {c: v["what"] for c, v in cases.items()},
                     "breakdown_sources": ["CEA, Performance Review of Thermal Power Stations 2010-11",
                                           "CEA, report on increasing the PLF of pithead plants (2024)"],
                     "mean_breakdown_h": round(mean_duration_h(), 1), "quick": quick},
           "cases": {c: summarise([r for r in rows if r["case"] == c]) for c in cases}}
    m = res["cases"]["main"]["year"]
    if not quick:
        from .economics import ASSUMPTIONS as A, plug_settings
        share = json.loads((ROOT / "outputs" / "economics" / "economics.json").read_text(encoding="utf-8"))["smart_plugs"]
        fixed = (A["bess_benchmark_inr_per_mw_month"] * 0.1 * 12 * A["community_scale_premium"]
                 + share["headline_homes_with_plug"] * A["smart_plug_inr_per_home"] / A["smart_plug_life_years"]
                 + A["controller_comms_inr_per_year"])
        gs = m["gridsetu_targeted_plugs" if plug_settings()["headline"] == "targeted" else "gridsetu"]
        extra = gs["energy_cost_inr"]["mean"] - m["baseline"]["energy_cost_inr"]["mean"]
        avoided = m["baseline"]["dark_home_hours"]["mean"] - gs["dark_home_hours"]["mean"]
        res["economics"] = {"annual_cost_inr": round(fixed), "extra_energy_cost_inr": round(extra),
                            "home_outage_hours_avoided": round(avoided),
                            "cost_per_avoided_home_outage_hour_inr": round((fixed + extra) / avoided, 2) if avoided > 0 else None,
                            "price_curve": "the scenario's synthetic exchange price, not the IEX week"}
    out.mkdir(parents=True, exist_ok=True)
    name = "full_year_quick" if quick else "full_year"
    (out / f"{name}.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    pd.json_normalize(rows).drop(columns="sig").to_csv(out / f"{name}_weeks.csv", index=False, float_format="%.4g")
    if not quick:
        _chart(res["cases"]["main"], out / "charts" / "full_year.png")
    for c, s in res["cases"].items():
        y = s["year"]
        print(f"{c:5s} baseline {y['baseline']['saidi_h']['mean']:6.1f} h  GridSetu {y['gridsetu']['saidi_h']['mean']:6.1f} h  "
              f"battery only {y['battery_only']['saidi_h']['mean']:6.1f} h per home over {s['weeks']} weeks; critical outage with GridSetu "
              f"{y['gridsetu']['critical_outage_hours']['mean']:.1f} h; {s['breakdowns']['mean']:.0f} breakdowns")
    print(f"written to {out}, {(time.time() - t0) / 60:.1f} min")
    return res
