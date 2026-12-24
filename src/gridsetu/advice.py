"""Day-ahead advice for the DISCOM control room: which of the 20 feeders will be under stress tomorrow, why,
and what to do locally.

    python -m gridsetu advice       # scores the advice on 3 unseen seeds x 2 weeks, writes outputs/advice/advice.json

Only what is known the day before is used: the quantile forecast of each feeder's demand and solar, the shortage
in the day-ahead market, and the call capacity GridSetu published at T-24h. What then happened is used only to score
the advice, never to write it.

Levels      act    the chance of a transformer trip that day is 40 % or more, or the day-ahead market is short
            watch  the chance is 15 to 40 %
            ok     below that
Voltage is flagged for the pilot F07 only: it is the one feeder with a street-level network model.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np

ACT_RISK, WATCH_RISK = 0.4, 0.15   # chance of a transformer trip in the day
SHORT = 0.01                      # smallest day-ahead shortage worth acting on, share of domestic load


@lru_cache(maxsize=1)
def pilot_voltage_limit_kw() -> float:
    """Transformer load at which the far end of F07's streets falls to the lower voltage limit (LV model, load
    spread evenly over the 21 buses)."""
    from .lvnetwork import bfs, load_params, network
    p = load_params()
    net, lo = network(p), p["v_limit_pu"][0]
    base = net["base_kva"]
    tanphi = np.tan(np.arccos(p["load_power_factor"]))

    def v_min(kw):
        s = np.zeros(net["n_bus"] + 1, dtype=complex)
        s[1:] = kw / net["n_bus"] * (1 + 1j * tanphi) / base
        return float(np.abs(bfs(net, s, p["solver"]["tol_pu"], p["solver"]["max_iter"])[0][1:]).min())
    a, b = 10.0, 600.0
    for _ in range(40):
        m = (a + b) / 2
        a, b = (m, b) if v_min(m) >= lo else (a, m)
    return a


def _span(index, mask) -> tuple[str, str]:
    i = np.flatnonzero(mask)
    end = index[i[-1]] + (index[1] - index[0])
    return index[i[0]].strftime("%H:%M"), "24:00" if end.hour == end.minute == 0 else end.strftime("%H:%M")


def trip_risk(ff, fc_day: dict, cfg: dict) -> float:
    """Chance that the transformer's fuse trips at least once in the day without GridSetu, from the 10, 50 and 90 %
    forecasts (weights 0.3, 0.4, 0.3) and the simulator's own protection curve."""
    p, out = cfg["overload_trip"], 0.0
    for q, w in (("q10", 0.3), ("q50", 0.4), ("q90", 0.3)):
        step = p["max_prob_per_step"] * np.clip((fc_day[q] / ff.rating_kw - 1) / p["full_prob_at_overload"], 0, 1)
        out += w * (1 - float(np.prod(1 - step)))
    return out


def _block(mask, at: int) -> np.ndarray:
    """The unbroken run of True around step `at`."""
    lo = hi = at
    while lo > 0 and mask[lo - 1]:
        lo -= 1
    while hi < len(mask) - 1 and mask[hi + 1]:
        hi += 1
    out = np.zeros(len(mask), bool)
    out[lo:hi + 1] = True
    return out


def feeder_day(ff, index, fc_day: dict, shed, cfg: dict, offer_kw: float | None) -> dict:
    """Advice for one feeder and one day. fc_day holds the forecast import (demand less solar), kW per step."""
    dt = (index[1] - index[0]).total_seconds() / 3600
    q50, q90 = fc_day["q50"], fc_day["q90"]
    rating, target = ff.rating_kw, cfg["import_target_margin"] * ff.rating_kw
    b, crit = cfg["battery"], ff.critical
    why, without, with_, tags = [], [], [], []
    names = [n for n, k in (("clinic", "health_subcentre"), ("school", "school"), ("water pump", "water_pumping")) if crit[k] > 0.01]
    sites = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1] if names else "critical sites"
    risk = trip_risk(ff, fc_day, cfg)
    level = "act" if risk >= ACT_RISK else "watch" if risk >= WATCH_RISK else "ok"

    if level != "ok":
        tags.append("overload")
        win = _block(q90 > rating, int(np.argmax(q90)))
        t0, t1 = _span(index, win)
        cut = float((q90[win] - target).max())
        energy = float(np.maximum(q90[win] - target, 0).sum() * dt)
        why.append(f"Demand could reach {q90.max():.0f} kW on a {rating:.0f} kW transformer, worst from {t0} to {t1}.")
        hours = np.asarray(index.hour + index.minute / 60)
        pump = crit["water_pumping"] if bool((win & (hours >= 17) & (hours < 19)).any()) else 0.0
        rest = cut - pump
        if pump > 1:
            without.append(f"Fill the water tank before 17:00. That frees {pump:.0f} kW until 19:00.")
        if rest > 1:
            without.append(f"Ask workshops and homes to move up to {rest:.0f} kW of flexible use out of {t0} to {t1}.")
        # the battery needs this much on top of the energy always held for the critical loads
        floor = b["soc_min"] * ff.battery_kwh + cfg["tier1_island_hours"] * sum(crit.values())
        full = b["soc_max"] * ff.battery_kwh
        want = min(floor + energy / b["eta_discharge"], full)
        with_.append(f"Have the battery at {100 * want / ff.battery_kwh:.0f}% by {t0}. It covers up to {min(ff.battery_kw, cut):.0f} kW.")
        if cut > ff.battery_kw + 0.5 or energy > max(full - floor, 0) * b["eta_discharge"] + 0.5:
            with_.append("The battery alone is not enough on a high day: appliance pauses will take turns for the rest.")
    short = shed > SHORT
    if short.any():
        level = "act"
        tags.append("shortage")
        t0, t1 = _span(index, short)
        ask, off_h = float((shed * q50).max()), float(shed.sum() * dt)
        why.append(f"The day-ahead market is short from {t0} to {t1}. This feeder's share is up to {ask:.0f} kW.")
        without.append(f"Expect about {off_h:.1f} hours off in turns. Warn residents and check backup at the {sites}.")
        if offer_kw:
            with_.append(f"Call its reserve instead of switching it off: {min(offer_kw, ask):.0f} of the {ask:.0f} kW is promised a day ahead.")
    if ff.is_pilot and level != "ok" and q90.max() > pilot_voltage_limit_kw():
        tags.append("voltage")
        t0, t1 = _span(index, _block(q90 > pilot_voltage_limit_kw(), int(np.argmax(q90))))
        why.append(f"Voltage at the street ends may drop more than 6% between {t0} and {t1}.")
        without.append("Check the voltage at the last pole of each street.")
    return {"group": ff.group, "id": ff.id, "level": level, "tags": tags, "trip_risk_pct": round(100 * risk),
            "peak_q50_kw": round(float(q50.max())), "peak_q90_kw": round(float(q90.max())),
            "loading_pct": round(100 * float(q90.max()) / rating), "why": why, "without": without, "with": with_}


def week_advice(sc, items: list, signals) -> dict:
    """items: (FleetFeeder, loads, forecast, results). Returns the advice per day and the raw score."""
    spd, cfg = sc.steps_per_day, sc.feeder
    shed_da, shed_rt = signals.shed_frac_da, signals.shed_frac_rt
    days, pairs, shortage = [], [], []
    for d in range(sc.n_days):
        st = slice(d * spd, (d + 1) * spd)
        day = str(sc.index[d * spd].date())
        rows = []
        for ff, fl, fc, res in items:
            fc_day = {q: getattr(fc["net_load"], q)[st] - fc["community_pv"].q50[st] for q in ("q10", "q50", "q90")}
            offer = next((r["call_capacity_kw"] for r in res["gridsetu"].reserves
                          if r["stage"] == "T-24h" and r["window_start"].startswith(day)), None)
            a = feeder_day(ff, sc.index[st], fc_day, shed_da[st], cfg, offer)
            trips = {m: int((res[m].ts["state"].astype(str).iloc[st] == "overload_event").sum()) for m in ("baseline", "gridsetu")}
            a["happened"] = trips
            pairs.append((trip_risk(ff, fc_day, cfg), trips["baseline"] > 0, trips["gridsetu"] > 0))
            rows.append(a)
        order = {"act": 0, "watch": 1, "ok": 2}
        rows.sort(key=lambda r: (order[r["level"]], -r["trip_risk_pct"], r["group"]))
        short = (bool((shed_da[st] > SHORT).any()), bool((shed_rt[st] > SHORT).any()))
        shortage.append(short)
        days.append({"day": d, "date": day, "market_short": short[0], "shortage_happened": short[1], "feeders": rows})
    return {"days": days, "score": {"pairs": pairs, "shortage": shortage}}


def score(pairs: list, shortage: list) -> dict:
    """How the warnings compared with what the simulation then did, one row per feeder and day."""
    r = np.array([p[0] for p in pairs])
    hit, hit_gs = (np.array([p[i] for p in pairs], bool) for i in (1, 2))
    bands = []
    for name, m in (("act", r >= ACT_RISK), ("watch", (r >= WATCH_RISK) & (r < ACT_RISK)), ("ok", r < WATCH_RISK)):
        k = int(m.sum())
        bands.append({"level": name, "feeder_days": k, "mean_risk_pct": round(100 * float(r[m].mean()), 1) if k else None,
                      "tripped": int(hit[m].sum()), "tripped_pct": round(100 * float(hit[m].mean()), 1) if k else None,
                      "tripped_with_gridsetu": int(hit_gs[m].sum())})
    warned = r >= WATCH_RISK
    return {"feeder_days": len(r), "trip_days": int(hit.sum()), "levels": bands,
            "caught_pct": round(100 * float(hit[warned].sum() / max(hit.sum(), 1)), 1),
            "shortage_days": sum(b for _, b in shortage), "shortage_days_warned": sum(a and b for a, b in shortage),
            "shortage_false_alarms": sum(a and not b for a, b in shortage)}


def run_study(out_dir: str | Path = "outputs/advice", seeds: int = 3) -> dict:
    from .fleet import run_fleet
    from .simulate import stress_and_representative
    pairs, shortage = [], []
    for i in range(seeds):        # weeks not used when the two risk levels were chosen (those were seeds 42, 142, 242)
        for w in stress_and_representative(None, {"simulation": {"seed": 342 + 100 * i}}, verbose=False).values():
            s = run_fleet(w)["advice"]["score"]
            pairs += s["pairs"]
            shortage += s["shortage"]
    return write(pairs, shortage, out_dir, seeds)


def write(pairs, shortage, out_dir, seeds) -> dict:
    res = {"about": {"label": "SIMULATION: 20 feeders, 7 days, 2 weeks per seed, one row per feeder and day",
                     "seeds": [342 + 100 * i for i in range(seeds)], "uses": "day-ahead forecast, day-ahead market and the T-24h reserve only",
                     "act_risk": ACT_RISK, "watch_risk": WATCH_RISK, "short_share": SHORT,
                     "pilot_voltage_limit_kw": round(pilot_voltage_limit_kw())},
           "score": score(pairs, shortage)}
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "advice.json").write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    return res
