"""Bench code: firmware signing matches Python byte for byte; the emulated evening behaves as the
hardware is meant to; rehearsal runs can never be written out as measurements."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from gridsetu.bench.analyze import analyze
from gridsetu.bench.bus import LocalBus, drain
from gridsetu.bench.config import KEY_IDS, TOPIC_CMD, TOPIC_EVT, load_keys
from gridsetu.bench.fake_device import FakeDevice
from gridsetu.bench.policy import BenchPolicy
from gridsetu.bench.run import run
from gridsetu.security import Signer, canonical

ROOT = Path(__file__).resolve().parents[1]
FW = ROOT / "hardware" / "firmware"


@pytest.mark.skipif(shutil.which("gcc") is None or not Path("/usr/include/openssl/hmac.h").exists(),
                    reason="needs gcc and OpenSSL headers")
def test_firmware_signature_matches_python(tmp_path):
    exe = tmp_path / "host_sign"
    subprocess.run(["gcc", "-std=c99", "-Wall", "-Werror", "-O1", "-o", str(exe),
                    str(FW / "host_test" / "host_sign.c"), str(FW / "gridsetu_edge" / "gs_sign.c"), "-lcrypto"],
                   check=True)
    key = bytes(range(32))
    payloads = [{"cmd": "set", "target": "R4", "value": 0}, {"cmd": "heartbeat", "target": "edge", "value": 1798000000},
                {"value": -7, "target": "call-17", "cmd": "mark"}, {"cmd": "reset", "target": "bench", "value": 1}]
    clocks = [1798000000.0, 1798000000.1, 1798000000.123, 1798000000.999, 1798000123.5]
    lines, expect = [], []
    for i, pl in enumerate(payloads * 3):
        s = Signer(KEY_IDS["ctl"], key, clock=lambda c=clocks[i % len(clocks)]: c)
        s.seq = 40 + i
        env = s.sign(pl)
        fields = [("i" if isinstance(v, int) else "s") + f":{k}={v}" for k, v in pl.items()]
        lines.append("\t".join([env["key_id"], json.dumps(env["ts"]), str(env["seq"]), env["nonce"], key.hex(), *fields]))
        expect.append((env["sig"], canonical(pl).decode()))
    out = subprocess.run([str(exe)], input="\n".join(lines) + "\n", capture_output=True, text=True, check=True)
    got = [tuple(line.split(" ", 1)) for line in out.stdout.strip().splitlines()]
    assert got == expect
    # unsafe characters never reach the MAC: the device rejects them as malformed
    bad = "\t".join([KEY_IDS["ctl"], "1798000000.0", "1", "ab", key.hex(), 's:target=R4"}', "i:value=0"])
    assert subprocess.run([str(exe)], input=bad + "\n", capture_output=True, text=True).stdout.strip() == "REJECTED"


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    root = tmp_path_factory.mktemp("bench")
    g = run("gridsetu", "fake", True, "evening", run_id="g", out_root=root)
    b = run("baseline", "fake", True, "evening", run_id="b", out_root=root)
    f = run("gridsetu", "fake", True, "failsafe", run_id="f", out_root=root)
    i = run("gridsetu", "fake", True, "island", run_id="i", out_root=root)
    out = analyze(g, b, f, i)
    return {"g": g, "b": b, "f": f, "out": out, "res": json.loads((out / "bench_results.json").read_text())}


def test_emulated_evening_passes_every_check(runs):
    res = runs["res"]
    assert res["baseline"]["trips"] >= 1
    assert res["gridsetu"]["trips"] == 0
    automatic = {k: v for k, v in res["verdicts"].items() if v is not None}   # H4, H9 need the scope/wattmeter
    assert set(res["verdicts"]) - set(automatic) == {"H4_no_backfeed", "H9_meter_vs_wattmeter"}
    assert all(automatic.values()), res["verdicts"]
    assert res["island"]["critical_kept"]
    assert res["gridsetu"]["household_unserved_wh_bench"] < res["baseline"]["household_unserved_wh_bench"]


def test_rehearsal_is_never_labelled_measured(runs):
    res = runs["res"]
    assert res["label"] == "EMULATED DEVICE, NOT MEASURED"
    assert runs["out"] == runs["g"] / "analysis"                    # not outputs/hardware
    assert json.loads((runs["g"] / "meta.json").read_text())["source"] == "emulated"


def test_battery_never_touches_critical_reserve(runs):
    pol = json.loads((runs["g"] / "meta.json").read_text())["policy"]
    assert pol["soc_end_wh"] >= pol["soc_floor_wh"] - 1e-6


def test_discom_call_bounded_by_offer(runs):
    calls = {c["call"]: c for c in runs["res"]["speed"]["adms_calls"]}
    assert calls["call-1"]["accepted_w"] == 30 and calls["call-1"]["declined_w"] == 0
    assert calls["call-2"]["accepted_w"] == calls["call-2"]["offer_w"] < 200


def test_device_rejects_tampered_and_unsigned_commands():
    keys = load_keys(allow_test_keys=True)
    bus = LocalBus()
    now = [1_800_000_000.0]
    dev = FakeDevice(bus, keys, lambda: now[0])
    evq = bus.subscribe(TOPIC_EVT)
    s = Signer(KEY_IDS["ctl"], keys["ctl"], clock=lambda: now[0])
    bus.publish(TOPIC_CMD, s.sign({"cmd": "heartbeat", "target": "edge", "value": 0}))
    env = s.sign({"cmd": "set", "target": "R4", "value": 0})
    env["payload"]["value"] = 1                                       # altered in transit
    bus.publish(TOPIC_CMD, env)
    bus.publish(TOPIC_CMD, {"payload": {"cmd": "set", "target": "R4", "value": 0}})
    dev.tick(0.0)
    reasons = [e["reason"] for e in drain(evq) if e["ev"] == "cmd_rejected"]
    assert reasons == ["bad signature", "unsigned"]
    assert dev.on["R4"] is True


def test_policy_never_pauses_overridden_group():
    pol = BenchPolicy()
    for k in range(8):
        dec = pol.plan_interval(k * 15.0, 330.0, 291.0, overridden={"G1"})
        assert "G1" not in dec["paused"]


def test_repeats_and_prediction_are_reported(runs, tmp_path):
    g2 = run("gridsetu", "fake", True, "evening", run_id="g2", out_root=tmp_path)
    b2 = run("baseline", "fake", True, "evening", run_id="b2", out_root=tmp_path)
    p = run("gridsetu", "fake", True, "evening", run_id="p", out_root=tmp_path)
    out = analyze([runs["g"], g2], [runs["b"], b2], predicted=p)
    res = json.loads((out / "bench_results.json").read_text())
    assert res["repeats"]["n"] == 2 and len(res["repeats"]["verdicts_per_repeat"]) == 2
    assert res["repeats"]["summary"]["g_trips"]["max"] == 0
    twin = res["twin"]["rows"]
    assert twin["trips"]["within"] and twin["max_30s_mean_p1_w"]["rel_diff"] == 0.0   # same emulator, same answer
    assert res["verdicts"]["H10_sim_to_real"] is True


def test_prediction_must_be_emulated(runs, tmp_path):
    d = tmp_path / "measured_copy"
    shutil.copytree(runs["g"], d, ignore=shutil.ignore_patterns("analysis"))
    meta = json.loads((d / "meta.json").read_text())
    meta["source"] = "bench"
    (d / "meta.json").write_text(json.dumps(meta))
    with pytest.raises(SystemExit):
        analyze(runs["g"], runs["b"], predicted=d)


def test_numbers_registry_takes_only_measured_bench_results(tmp_path):
    from gridsetu.numbers import build_numbers
    out = tmp_path / "outputs"
    shutil.copytree(ROOT / "outputs", out, ignore=shutil.ignore_patterns("hardware", "*.png", "*.pdf", "*.gif"))
    hw = out / "hardware"
    hw.mkdir()
    res = {"label": "EMULATED DEVICE, NOT MEASURED", "gridsetu": {"max_30s_mean_p1_w": 290.0, "trips": 0},
           "baseline": {"max_30s_mean_p1_w": 335.0, "trips": 1},
           "security": {"attacks_rejected": 7, "attacks_sent": 7}, "speed": {"relief": [{"ms": 1800}]},
           "failsafe": {"seconds_to_safe": 5.4}, "island": {}, "verdicts": {}}
    (hw / "bench_results.json").write_text(json.dumps(res))
    assert not any(k.startswith("hardware.") for k in build_numbers(out)["figures"])
    res["label"] = "MEASURED, BENCH SCALE 1:1000"
    (hw / "bench_results.json").write_text(json.dumps(res))
    figs = build_numbers(out)["figures"]
    assert figs["hardware.gridsetu.max_30s_mean_p1_w"]["display"] == "290 W (measured, bench 1:1000)"
    assert figs["hardware.attacks_rejected"]["display"] == "7 of 7"
    assert figs["hardware.call_to_relief_s"]["value"] == 1.8
    assert not any(f["check"] for k, f in figs.items() if k.startswith("hardware."))


def test_replay_matches_the_run_and_keeps_the_label(runs, tmp_path):
    from gridsetu.bench.replay import build, export
    doc = build(runs["g"], predicted_dir=runs["g"])
    n = len(doc["t"])
    assert all(len(doc[k]) == n for k in ("p1", "p2", "soc", "trips", "rej", "paused", "predicted_p1"))
    assert doc["label"].startswith("EMULATED") and doc["source"] == "emulated"
    kinds = {e["kind"] for e in doc["events"]}
    assert {"adms", "relief", "attack", "override", "pause"} <= kinds
    attacks = [e for e in doc["events"] if e["kind"] == "attack"]
    assert len(attacks) == 1 and attacks[0]["text"].startswith("7 forged commands rejected")
    base = build(runs["b"])
    assert max(base["trips"]) >= 1 and max(doc["trips"]) == 0          # the story the page tells
    fs = build(runs["f"])
    assert any(e["kind"] == "failsafe" for e in fs["events"])
    export(tmp_path / "w", {"gridsetu": runs["g"], "baseline": runs["b"]})
    assert sorted(p.name for p in (tmp_path / "w").iterdir()) == ["emulated-evening-baseline.json", "emulated-evening-gridsetu.json"]


def test_replay_rejects_a_measured_run_as_prediction(runs, tmp_path):
    from gridsetu.bench.replay import build
    d = tmp_path / "m"
    shutil.copytree(runs["g"], d, ignore=shutil.ignore_patterns("analysis"))
    meta = json.loads((d / "meta.json").read_text())
    meta["source"] = "bench"
    (d / "meta.json").write_text(json.dumps(meta))
    with pytest.raises(SystemExit):
        build(runs["g"], predicted_dir=d)


def test_headroom_is_comfortable_by_default_and_flags_a_tight_bench():
    from gridsetu.bench.config import Calibration
    from gridsetu.bench.headroom import headroom
    ok = headroom(Calibration())
    assert ok["ok"] and all(r["margin_w"] > 40 for r in ok["rows"])          # the 340 W peak has 70+ W of spare relief
    tight = Calibration()
    tight.lamps_w = {**tight.lamps_w, "L5": 5.0, "L6": 5.0, "L7": 5.0, "L8": 10.0, "L1": 180.0}
    assert not headroom(tight)["ok"]


def test_voltage_drift_is_logged_once_and_shown_in_the_replay(tmp_path):
    from gridsetu.bench.replay import build
    cal = tmp_path / "cal.json"
    cal.write_text(json.dumps({"v_cal": 215.0}))                              # emulated mains sits near 230 V: 7% off
    d = run("gridsetu", "fake", True, "evening", run_id="drift", out_root=tmp_path, cal_path=str(cal))
    ev = [json.loads(line) for line in open(d / "events.jsonl")]
    assert sum(e.get("ev") == "voltage_drift" for e in ev) == 1
    assert any(e["kind"] == "voltage" for e in build(d)["events"])


def test_analysis_reports_mains_voltage(runs):
    ev = runs["res"]["evening"]["gridsetu"] if "evening" in runs["res"] else None
    flat = json.dumps(runs["res"])
    assert "mains_v_min" in flat and "mains_v_max" in flat
