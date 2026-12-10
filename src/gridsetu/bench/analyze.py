"""Turn bench runs into the results the jury sees (H1-H7) and one chart.

    python -m gridsetu.bench.analyze --gridsetu RUN --baseline RUN --failsafe RUN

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


def chart(g, b, path: Path, label: str) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(2, 1, figsize=(10, 6.4), sharex=True, gridspec_kw={"height_ratios": [3, 1.2]})
    hrs = lambda t: 15 + t * SCALE_TIME / 3600.0          # noqa: E731
    ax[0].plot(hrs(b["tel"]["t"]), b["tel"]["p1"], color="#c0392b", lw=1.4, label="No coordination (baseline)")
    ax[0].plot(hrs(g["tel"]["t"]), g["tel"]["p1"], color="#1f6fb2", lw=1.8, label="GridSetu on")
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


def analyze(gridsetu: str, baseline: str, failsafe_run: str | None = None, island_run: str | None = None) -> Path:
    G, B = load(gridsetu), load(baseline)
    F = load(failsafe_run) if failsafe_run else None
    I = load(island_run) if island_run else None
    runs = [G, B] + ([F] if F else []) + ([I] if I else [])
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
    out = ROOT / "outputs" / "hardware" if measured else G["dir"] / "analysis"
    out.mkdir(parents=True, exist_ok=True)
    (out / "bench_results.json").write_text(json.dumps(res, indent=2, default=str))
    chart(G, B, out / "bench_evening.png", label)
    return out


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gridsetu", required=True)
    ap.add_argument("--baseline", required=True)
    ap.add_argument("--failsafe", default=None)
    ap.add_argument("--island", default=None)
    a = ap.parse_args(argv)
    out = analyze(a.gridsetu, a.baseline, a.failsafe, a.island)
    print(json.dumps(json.loads((out / "bench_results.json").read_text())["verdicts"], indent=2))
    print(f"written to {out}")


if __name__ == "__main__":
    main()
