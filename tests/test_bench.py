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
