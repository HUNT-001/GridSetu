"""Turn a bench run (telemetry.csv + events.jsonl + meta.json) into one compact JSON that the
dashboard's Bench page plays back. The same builder feeds the live view (the controller's files
are flushed every tick), so live and replay show exactly the same data.

    python -m gridsetu.bench.replay export --gridsetu RUN [--baseline RUN] [--predicted RUN] \
        [--out web/public/bench]
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from .config import LIMIT_W, sim_clock

SCHEMA = 1


def _f(v, d=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return d


def _events(rows: list[dict], raw: list[dict]) -> list[dict]:
    out: list[dict] = []

    def add(t, kind, tone, text):
        out.append({"t": round(float(t), 1), "sim": sim_clock(float(t)), "kind": kind, "tone": tone, "text": text})

    for e in raw:
        src = e.get("src")
        if src == "adms":
            if not e.get("verified", True):
                add(e["t"], "adms", "ok", f"Call {e.get('call')} rejected: {e.get('reason')}")
            elif "note" in e:
                add(e["t"], "adms", "info", f"DISCOM call {e.get('call')}: {e.get('requested_w')} W requested, no coordination")
            else:
                add(e["t"], "adms", "info",
                    f"DISCOM call {e.get('call')}: {e.get('requested_w')} W requested, {e.get('accepted_w')} W accepted "
                    f"(offer {e.get('offer_w')} W)")
        elif src == "decision" and e.get("kind") == "reserve_reached":
            add(e["t"], "reserve", "warn", "Reserve floor reached: critical circuit back on the grid")
        elif src == "controller":
            if e.get("ev") == "controller_stopped":
                add(e.get("t_ctl", 0) or 0, "failsafe", "warn", "Controller stopped (fail-safe test)")
            elif e.get("ev") == "voltage_drift":
                add(e.get("t_ctl", 0) or 0, "voltage", "warn",
                    f"Mains at {e.get('v')} V, calibrated at {e.get('v_cal')} V: lamp power has moved")
            elif e.get("ev") == "plug_error":
                add(e.get("t_ctl", 0) or 0, "plug", "bad", f"Smart plug error: {e.get('err')}")
        elif src == "device":
            t = e.get("t_ctl", 0.0)
            ev = e.get("ev")
            if ev == "cmd_rejected":
                add(t, "attack", "ok", f"Command rejected ({e.get('reason')}): attack blocked")
            elif ev == "relief":
                add(t, "relief", "ok", f"Relief for {e.get('call')} in {round(_f(e.get('ms')))} ms")
            elif ev == "button":
                add(t, "override", "info", f"Household override pressed (group {e.get('group')})")
            elif ev == "watchdog_resume" and t > 1.0:
                add(t, "failsafe", "info", "Device left its safe state: controller commands accepted again")
            elif ev == "relay" and e.get("r") in ("R1", "R2"):
                add(t, "breaker", "warn", f"Feeder breaker {e.get('r')} {'closed' if e.get('on') else 'opened'} ({e.get('why')})")
    prev_paused, prev_trips, prev_safe = "", 0, None
    for r in rows:
        t = _f(r["t"])
        p = r.get("paused") or ""
        if p != prev_paused:
            add(t, "pause", "info", f"Paused: {p.replace('|', ', ')}" if p else "All household groups restored")
            prev_paused = p
        tr = int(_f(r.get("trips")))
        if tr > prev_trips:
            add(t, "trip", "bad", "Transformer-breaker emulation tripped (over 300 W for 30 s)")
        prev_trips = tr
        sf = int(_f(r.get("safe")))
        if prev_safe is not None and sf != prev_safe and t > 1.0 and sf == 1:
            add(t, "failsafe", "warn", "Device entered its safe state (no heartbeat for 5 s): everything stays powered")
        prev_safe = sf
    out.sort(key=lambda x: x["t"])
    merged: list[dict] = []                       # a burst of forged commands is one line, not seven
    for e in out:
        m = merged[-1] if merged else None
        if m and e["kind"] == "attack" and m["kind"] == "attack" and e["t"] - m["t"] <= 2.0:
            m["n"] += 1
            m["why"].append(e["text"].split("(")[1].split(")")[0])
            m["text"] = f"{m['n']} forged commands rejected ({', '.join(m['why'])})"
            continue
        if e["kind"] == "attack":
            e = {**e, "n": 1, "why": [e["text"].split("(")[1].split(")")[0]]}
        merged.append(e)
    for e in merged:
        e.pop("n", None), e.pop("why", None)
    return merged


def build(run_dir: Path, predicted_dir: Path | None = None) -> dict:
    run_dir = Path(run_dir)
    rows = list(csv.DictReader(open(run_dir / "telemetry.csv")))
    raw = [json.loads(line) for line in open(run_dir / "events.jsonl") if line.strip()]
    meta = json.loads((run_dir / "meta.json").read_text()) if (run_dir / "meta.json").exists() else {}
    label = meta.get("label") or ("MEASURED, BENCH SCALE 1:1000" if meta.get("source") == "bench" else "EMULATED DEVICE, NOT MEASURED")
    one: list[dict] = []
    last = -1
    for r in rows:                                 # one point per bench second keeps the file small
        s = int(_f(r["t"]))
        if s != last:
            one.append(r)
            last = s
    col = lambda k, nd=1: [round(_f(r.get(k)), nd) for r in one]  # noqa: E731
    doc = {
        "schema": SCHEMA, "run_id": meta.get("run_id", run_dir.name), "mode": meta.get("mode", ""),
        "scenario": meta.get("scenario", ""), "source": meta.get("source", ""), "label": label,
        "limit_w": LIMIT_W, "live": "ended" not in meta,
        "t": [int(_f(r["t"])) for r in one], "sim": [r["sim_time"] for r in one],
        "p1": col("p1"), "p2": col("p2"), "p3": col("p3"), "net": col("net_w"), "target": col("target_w"),
        "solar": col("solar_w"), "soc": col("soc_wh"), "trips": [int(_f(r.get("trips"))) for r in one],
        "rej": [int(_f(r.get("rej"))) for r in one], "paused": [r.get("paused") or "" for r in one],
        "events": _events(rows, raw),
    }
    if predicted_dir:
        pr = build(Path(predicted_dir))
        if pr["source"] != "emulated":
            raise SystemExit("--predicted must be an emulated run")
        by_t = dict(zip(pr["t"], pr["p1"]))
        doc["predicted_p1"] = [by_t.get(t) for t in doc["t"]]
        doc["predicted_run"] = pr["run_id"]
    return doc


def export(out: Path, runs: dict[str, Path], predicted: Path | None = None) -> None:
    out.mkdir(parents=True, exist_ok=True)
    n = 0
    for name, rd in runs.items():
        doc = build(rd, predicted if name == "gridsetu" else None)
        fn = f"{doc['source'] or 'run'}-{doc['scenario']}-{doc['mode']}.json"
        (out / fn).write_text(json.dumps(doc, separators=(",", ":")))
        n += 1
    print(f"wrote {n} replay file(s) to {out}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    ex = sub.add_parser("export")
    ex.add_argument("--gridsetu", required=True)
    ex.add_argument("--baseline")
    ex.add_argument("--predicted")
    ex.add_argument("--out", default="web/public/bench")
    a = ap.parse_args()
    runs = {"gridsetu": Path(a.gridsetu)}
    if a.baseline:
        runs["baseline"] = Path(a.baseline)
    export(Path(a.out), runs, Path(a.predicted) if a.predicted else None)


if __name__ == "__main__":
    main()
