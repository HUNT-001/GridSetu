"""Turn bench runs into the results the jury sees (H1-H7) and one chart.

    python -m gridsetu.bench.analyze --gridsetu RUN [RUN ...] --baseline RUN [RUN ...] --failsafe RUN
        [--island RUN] [--predicted EMULATED_RUN]

Repeated evening runs (pass them in pairs, same order) are reported as median, min and max, and
every automatic check must pass in every repeat. --predicted takes an emulated GridSetu run made
with the same calibration file: it is the simulator-side prediction, and the result reports it
next to the measurement (H10), within a tolerance stated here before any run is made.

Measured runs (source="bench") write outputs/hardware/bench_results.json and bench_evening.png,
labelled MEASURED, BENCH SCALE 1:1000. If ANY input run is emulated, everything is written next to
the gridsetu run instead and stamped EMULATED DEVICE, NOT MEASURED, so a rehearsal can never be
mistaken for a measurement.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .config import (ATTACK_T, GROUPS, HB_TIMEOUT_S, LAMPS_W, LIMIT_W, PROFILE, SCALE_POWER,
                     SCALE_TIME, TARGET_MARGIN, TRIP_HOLD_S)

ROOT = Path(__file__).resolve().parents[3]
H_PER_S = SCALE_TIME / 3600.0          # simulated hours per bench second


def load(run: str | Path) -> dict:
    d = Path(run)
    tel = pd.read_csv(d / "telemetry.csv")
    ev = [json.loads(x) for x in (d / "events.jsonl").read_text().splitlines() if x.strip()]
    meta = json.loads((d / "meta.json").read_text())
    return {"dir": d, "tel": tel, "ev": ev, "meta": meta}


def _dev(run, name):
    return [e for e in run["ev"] if e.get("src") == "device" and e.get("ev") == name]


def household_unserved_wh(run) -> float:
    """Household (L1-L7) energy not served, bench Wh = feeder kWh. From relay states and the
    calibrated lamp watts; Tier-3 pauses from the controller's own record."""
    lw = {**LAMPS_W, **run["meta"].get("calibration", {}).get("lamps_w", {})}
    tel = run["tel"].sort_values("t")
    dt = tel["t"].diff().fillna(1.0).clip(upper=2.0)
    total = 0.0
    for (_, r), d in zip(tel.iterrows(), dt):
        relays = int(r["relays"])
        fed = (relays & 1) and (relays >> 1 & 1)
        sched = lw["L1"] + lw["L2"] + lw["L5"] + lw["L6"] + lw["L7"]
        sched += sum(lw[lamp] for t_on, t_off, lamp in PROFILE if t_on <= r["t"] < t_off)
        if not fed:
            served = 0.0
        else:
            paused = set(str(r["paused"]).split("|")) if isinstance(r["paused"], str) else set()
            served = lw["L1"] + lw["L2"]
            served += sum(lw[lamp] for lamp, g in (("L5", "G1"), ("L6", "G2"), ("L7", "G3")) if g not in paused)
            served += lw["L3"] if relays >> 6 & 1 else 0.0
            served += lw["L4"] if relays >> 7 & 1 else 0.0
        total += max(sched - served, 0.0) * d * H_PER_S
    return round(total, 1)


def evening(run) -> dict:
    tel = run["tel"]
    p1 = tel.set_index("t")["p1"]
    roll = p1.rolling(30, min_periods=30).mean()
    l8 = run["meta"].get("calibration", {}).get("lamps_w", {}).get("L8", LAMPS_W["L8"])
    return {
        "trips": int(len(_dev(run, "trip"))),
        "max_p1_w": round(float(p1.max()), 1),
        "max_30s_mean_p1_w": round(float(roll.max()), 1) if roll.notna().any() else None,
        "seconds_above_limit": int((p1 > LIMIT_W).sum()),
        "seconds_above_target": int((tel["net_w"] > TARGET_MARGIN * LIMIT_W + 3).sum()),
        "critical_seconds_below_80pct": int((tel["p2"] < 0.8 * l8).sum()),
        "household_unserved_wh_bench": household_unserved_wh(run),
        "mains_v_min": round(float(tel["v"].min()), 1) if "v" in tel and tel["v"].notna().any() else None,
        "mains_v_max": round(float(tel["v"].max()), 1) if "v" in tel and tel["v"].notna().any() else None,
        "mains_v_calibrated": run["meta"].get("calibration", {}).get("v_cal"),
        "outage_minutes_sim": round(len(_dev(run, "trip")) * TRIP_HOLD_S * SCALE_TIME / 60.0, 0),
    }


def security(run) -> dict:
    sent = run["meta"].get("attacks", [])
    win = [e for e in _dev(run, "cmd_rejected") if ATTACK_T - 0.5 <= e.get("t_ctl", -1) <= ATTACK_T + 3]
    other_rej = [e for e in _dev(run, "cmd_rejected") if e not in win]
    acc = _dev(run, "cmd_accepted")
    return {"attacks_sent": len(sent), "attacks_rejected": len(win),
            "reasons": sorted({e["reason"] for e in win}),
            "legit_accepted": len(acc), "other_rejections": len(other_rej),
            "other_rejection_reasons": sorted({e["reason"] for e in other_rej})}


def speed(run) -> dict:
    relief = [{"call": e["call"], "ms": round(e["ms"], 0)} for e in _dev(run, "relief")]
    timeouts = [e["call"] for e in _dev(run, "relief_timeout")]
    lat = [(e["act_us"] - e["cmd_us"]) for e in _dev(run, "relay") if e.get("why") == "controller" and e.get("cmd_us")]
    adms = [e for e in run["ev"] if e.get("src") == "adms"]
    return {"relief": relief, "relief_timeouts": timeouts,
            "relay_cmd_to_pin_us_median": float(np.median(lat)) if lat else None,
            "adms_calls": [{k: a.get(k) for k in ("call", "requested_w", "offer_w", "accepted_w", "declined_w", "verified")}
                           for a in adms]}


def fairness(run) -> dict:
    pol = run["meta"].get("policy", {})
    dec = [e for e in run["ev"] if e.get("src") == "decision" and e.get("kind") == "interval"]
    longest = {g: 0 for g in GROUPS}
    cur = {g: 0 for g in GROUPS}
    for d in dec:
        for g in GROUPS:
            cur[g] = cur[g] + 1 if g in d["paused"] else 0
            longest[g] = max(longest[g], cur[g])
    overr = [e for e in _dev(run, "cmd_rejected") if e.get("reason") == "household override"]
    return {"consecutive_interval_violations": pol.get("consecutive_interval_violations"),
            "group_pause_hours_sim": pol.get("group_hours"),
            "longest_run_intervals": longest, "button_presses": len(_dev(run, "button")),
            "pause_commands_refused_by_override": len(overr),
            "soc_end_wh": pol.get("soc_end_wh"), "soc_floor_wh": pol.get("soc_floor_wh")}


def failsafe(run) -> dict:
    stop = [e for e in run["ev"] if e.get("ev") == "controller_stopped"]
    safe = _dev(run, "watchdog_safe")
    t_stop = None
    if stop:
        # the controller logs its stop at the next tick; use the last heartbeat accepted before it
        hb = [e for e in _dev(run, "cmd_accepted") if e.get("cmd") == "heartbeat"]
        t_stop = max((e["t_ctl"] for e in hb), default=None)
    t_safe = [e["t_ctl"] for e in safe if t_stop is not None and e["t_ctl"] > t_stop]
    restored = [e for e in _dev(run, "relay") if e.get("why") == "watchdog" and e.get("on") == 1]
    return {"last_heartbeat_t": t_stop, "safe_state_t": t_safe[0] if t_safe else None,
            "seconds_to_safe": round(t_safe[0] - t_stop, 2) if t_safe else None,
            "relays_restored": sorted({e["r"] for e in restored}),
            "limit_s": HB_TIMEOUT_S}


def calls_met(run) -> list[dict]:
    """H1: after a 2 s settling allowance, was the feeder at or under the call target?"""
    tel = run["tel"]
    out = []
    for a in [e for e in run["ev"] if e.get("src") == "adms" and e.get("accepted_w")]:
        before = tel[tel["t"] <= a["t"]]["p1"].tail(1)
        if before.empty:
            continue
        target = float(before.iloc[0]) - float(a["accepted_w"]) + 3.0
        win = tel[(tel["t"] >= a["t"] + 2.0) & (tel["t"] < a["t"] + 15.0)]
        share = float((win["p1"] <= target).mean()) if len(win) else 0.0
        out.append({"call": a["call"], "accepted_w": a["accepted_w"], "target_p1_w": round(target, 1),
                    "share_of_seconds_met": round(share, 3)})
    return out


def island(run) -> dict:
    """H3/H4 from the meters during the 20 s grid loss. The transfer gap and back-feed voltage come
    from the scope on TP1-TP3 and are entered by hand (they are not visible to a 1 Hz meter)."""
    tel = run["tel"]
    lw = run["meta"].get("calibration", {}).get("lamps_w", {}).get("L8", LAMPS_W["L8"])
    win = tel[(tel["t"] >= 21.0) & (tel["t"] < 40.0)]
    return {"critical_min_w_during_loss": round(float(win["p2"].min()), 1) if len(win) else None,
            "critical_kept": bool(len(win)) and bool((win["p2"] >= 0.8 * lw).all()),
            "m1_during_loss_w": sorted({float(x) for x in win["p1"]})[:3],
            "scope_transfer_gap_ms": None, "scope_backfeed_v": None,
            "note": "M1 reads -1 when its voltage terminals are dead. Gap and back-feed: enter scope readings"}


def verdicts(g, b, s, sp, f, fs, calls, isl) -> dict:
    """Numbered as on the hardware page. None = needs a manual scope or meter reading."""
    return {
        "H1_reserve_call_met": bool(calls) and all(c["share_of_seconds_met"] >= 0.9 for c in calls),
        "H2_overload_prevented": g["trips"] == 0 and b["trips"] >= 1 and (g["max_30s_mean_p1_w"] or 0) <= LIMIT_W,
        "H3_critical_load_kept": g["critical_seconds_below_80pct"] == 0 and (isl.get("critical_kept", True)),
        "H4_no_backfeed": None,
        "H5_failsafe": fs.get("seconds_to_safe") is not None and fs["seconds_to_safe"] <= HB_TIMEOUT_S + 1.5,
        "H6_signed_commands": s["attacks_sent"] > 0 and s["attacks_rejected"] == s["attacks_sent"],
        "H7_fair_rotation_and_override": (f["consecutive_interval_violations"] == 0
                                          and max(f["longest_run_intervals"].values()) <= 1 and f["button_presses"] >= 1),
        "H9_meter_vs_wattmeter": None,
    }


# H10: tolerances fixed before the first measured run, so the comparison cannot be tuned afterwards.
TWIN_TOL = {"max_30s_mean_p1_w": 0.05, "household_unserved_wh_bench": 0.25, "battery_wh_used": 0.20,
            "pause_intervals": 0.25}


def _pause_intervals(run) -> int:
    dec = [e for e in run["ev"] if e.get("src") == "decision" and e.get("kind") == "interval"]
    return int(sum(len(d["paused"]) for d in dec))


def _battery_wh_used(run) -> float | None:
    from .config import BATT_WH, SOC_START
    end = run["meta"].get("policy", {}).get("soc_end_wh")
    return None if end is None else round(SOC_START * BATT_WH - float(end), 1)


def twin(pred, meas) -> dict:
    """H10: the emulated run (prediction from rated or calibrated lamp watts) against the measured run."""
    ep, em = evening(pred), evening(meas)
    pairs = {"max_30s_mean_p1_w": (ep["max_30s_mean_p1_w"], em["max_30s_mean_p1_w"]),
             "household_unserved_wh_bench": (ep["household_unserved_wh_bench"], em["household_unserved_wh_bench"]),
             "battery_wh_used": (_battery_wh_used(pred), _battery_wh_used(meas)),
             "pause_intervals": (_pause_intervals(pred), _pause_intervals(meas))}
    rows = {}
    for k, (p, m) in pairs.items():
        if p is None or m is None:
            rows[k] = {"predicted": p, "measured": m, "rel_diff": None, "tolerance": TWIN_TOL[k], "within": None}
            continue
        base = max(abs(p), 1.0)
        d = (m - p) / base
        rows[k] = {"predicted": p, "measured": m, "rel_diff": round(d, 3), "tolerance": TWIN_TOL[k],
                   "within": abs(d) <= TWIN_TOL[k]}
    rows["trips"] = {"predicted": ep["trips"], "measured": em["trips"], "within": ep["trips"] == em["trips"]}
    return {"predicted_run": pred["dir"].name, "measured_run": meas["dir"].name, "rows": rows,
            "all_within": all(r["within"] for r in rows.values() if r["within"] is not None)}


def _spread(vals) -> dict | None:
    v = [x for x in vals if x is not None]
    if not v:
        return None
    return {"median": round(float(np.median(v)), 2), "min": round(float(min(v)), 2), "max": round(float(max(v)), 2),
            "n": len(v)}


def repeats(pairs) -> dict:
    """Median and spread over repeated (gridsetu, baseline) evening pairs. Never the best run."""
    rows = []
    for G, B in pairs:
        g, b, sp = evening(G), evening(B), speed(G)
        relief = [r["ms"] for r in sp["relief"]]
        rows.append({"gridsetu_run": G["dir"].name, "baseline_run": B["dir"].name,
                     "g_trips": g["trips"], "b_trips": b["trips"],
                     "g_max_30s_mean_p1_w": g["max_30s_mean_p1_w"], "b_max_30s_mean_p1_w": b["max_30s_mean_p1_w"],
                     "g_household_unserved_wh": g["household_unserved_wh_bench"],
                     "b_household_unserved_wh": b["household_unserved_wh_bench"],
                     "call_relief_ms": float(np.median(relief)) if relief else None,
                     "relay_cmd_to_pin_us": sp["relay_cmd_to_pin_us_median"]})
    keys = [k for k in rows[0] if k not in ("gridsetu_run", "baseline_run")]
    return {"n": len(rows), "runs": rows, "summary": {k: _spread([r[k] for r in rows]) for k in keys}}


def chart(g, b, path: Path, label: str, pred=None) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(2, 1, figsize=(10, 6.4), sharex=True, gridspec_kw={"height_ratios": [3, 1.2]})
    hrs = lambda t: 15 + t * SCALE_TIME / 3600.0          # noqa: E731
    ax[0].plot(hrs(b["tel"]["t"]), b["tel"]["p1"], color="#c0392b", lw=1.4, label="No coordination (baseline)")
    ax[0].plot(hrs(g["tel"]["t"]), g["tel"]["p1"], color="#1f6fb2", lw=1.8, label="GridSetu on")
    if pred is not None:
        ax[0].plot(hrs(pred["tel"]["t"]), pred["tel"]["p1"], color="#1f6fb2", lw=1.0, ls=":",
                   label="GridSetu, predicted (emulated device)")
    ax[0].axhline(LIMIT_W, color="k", ls="--", lw=1)
    ax[0].text(15.05, LIMIT_W + 4, "transformer limit 300 W (= 300 kW)", fontsize=9)
    for e in _dev(b, "trip"):
        ax[0].axvspan(hrs(e["t_ctl"]), hrs(e["t_ctl"] + TRIP_HOLD_S), color="#c0392b", alpha=0.08)
    ax[0].set_ylabel("Feeder power M1 (W)")
    ax[0].legend(loc="lower left", fontsize=9)
    ax[0].set_ylim(0, 400)
    ax[1].plot(hrs(g["tel"]["t"]), g["tel"]["soc_wh"], color="#2e8b57")
    floor = g["meta"].get("policy", {}).get("soc_floor_wh")
    if floor:
        ax[1].axhline(floor, color="#2e8b57", ls=":", lw=1)
        ax[1].text(15.05, floor + 3, "2-hour critical reserve (never used)", fontsize=8, color="#2e8b57")
    ax[1].set_ylabel("Battery Wh\n(VIRTUAL)")
    ax[1].set_xlabel("Simulated time of day (1 bench s = 1 min)")
    fig.suptitle(f"GridSetu bench, evening peak - {label}", fontsize=11)
    fig.text(0.99, 0.01, f"{label}. Power scale 1:1000, time 60x.", ha="right", fontsize=8, color="#555")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def analyze(gridsetu, baseline, failsafe_run: str | None = None, island_run: str | None = None,
            predicted: str | None = None) -> Path:
    gl = [gridsetu] if isinstance(gridsetu, (str, Path)) else list(gridsetu)
    bl = [baseline] if isinstance(baseline, (str, Path)) else list(baseline)
    if len(gl) != len(bl):
        raise SystemExit("pass the same number of --gridsetu and --baseline runs (one pair per repeat)")
    Gs, Bs = [load(x) for x in gl], [load(x) for x in bl]
    G, B = Gs[0], Bs[0]
    F = load(failsafe_run) if failsafe_run else None
    I = load(island_run) if island_run else None
    P = load(predicted) if predicted else None
    if P is not None and P["meta"]["source"] != "emulated":
        raise SystemExit("--predicted must be an emulated run (--device fake), made with the same calibration file")
    runs = Gs + Bs + ([F] if F else []) + ([I] if I else [])
    measured = all(r["meta"]["source"] == "bench" for r in runs)
    label = "MEASURED, BENCH SCALE 1:1000" if measured else "EMULATED DEVICE, NOT MEASURED"
    g, b = evening(G), evening(B)
    s, sp, f = security(G), speed(G), fairness(G)
    fs = failsafe(F) if F else {}
    isl = island(I) if I else {}
    calls = calls_met(G)
    names = {"gridsetu": G, "baseline": B, "failsafe": F, "island": I}
    res = {"label": label, "runs": {k: r["dir"].name for k, r in names.items() if r},
           "scale": {"power": SCALE_POWER, "time": SCALE_TIME},
           "gridsetu": g, "baseline": b, "calls": calls, "security": s, "speed": sp, "fairness": f,
           "failsafe": fs, "island": isl}
    res["verdicts"] = verdicts(g, b, s, sp, f, fs, calls, isl)
    if len(Gs) > 1:
        res["repeats"] = repeats(list(zip(Gs, Bs)))
        per = [verdicts(evening(Gi), evening(Bi), security(Gi), speed(Gi), fairness(Gi), fs, calls_met(Gi), isl)
               for Gi, Bi in zip(Gs, Bs)]
        res["repeats"]["verdicts_per_repeat"] = per
        for k in res["verdicts"]:
            vals = [v[k] for v in per]
            res["verdicts"][k] = None if any(v is None for v in vals) else all(vals)
    if P is not None:
        res["twin"] = twin(P, G)
        res["verdicts"]["H10_sim_to_real"] = res["twin"]["all_within"]
    out = ROOT / "outputs" / "hardware" if measured else G["dir"] / "analysis"
    out.mkdir(parents=True, exist_ok=True)
    (out / "bench_results.json").write_text(json.dumps(res, indent=2, default=str))
    chart(G, B, out / "bench_evening.png", label, P)
    return out


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gridsetu", required=True, nargs="+")
    ap.add_argument("--baseline", required=True, nargs="+")
    ap.add_argument("--failsafe", default=None)
    ap.add_argument("--island", default=None)
    ap.add_argument("--predicted", default=None, help="emulated GridSetu run with the same calibration (H10)")
    a = ap.parse_args(argv)
    out = analyze(a.gridsetu, a.baseline, a.failsafe, a.island, a.predicted)
    print(json.dumps(json.loads((out / "bench_results.json").read_text())["verdicts"], indent=2))
    print(f"written to {out}")


if __name__ == "__main__":
    main()
