"""Signed control commands: every attack kind is rejected, every legitimate command accepted."""
import json
from pathlib import Path

from gridsetu.security import Signer, Verifier, run_check

ROOT = Path(__file__).resolve().parents[1]
KEY = bytes(range(32))


def _pair(t):
    clock = lambda: t[0]  # noqa: E731
    return Signer("adms", KEY, clock), Verifier({"adms": KEY}, clock)


def test_accepts_signed_and_rejects_each_attack():
    t = [1000.0]
    s, v = _pair(t)
    env = s.sign({"cmd": "curtail_tier3", "target": "F07/bus4", "value": 1})
    assert v.check(env) == (True, "accepted")
    assert v.check(dict(env))[1] == "replay"
    assert v.check({"payload": env["payload"]})[1] == "unsigned"
    e2 = s.sign({"cmd": "release", "target": "F07", "value": 0})
    assert v.check(dict(e2, payload={**e2["payload"], "value": 999}))[1] == "bad signature"
    assert v.check(Signer("adms", bytes(32), lambda: t[0]).sign({"cmd": "x"}))[1] == "bad signature"
    assert v.check(dict(e2, key_id="other"))[1] == "unknown key"
    e3 = s.sign({"cmd": "release"})
    t[0] += 31
    assert v.check(e3)[1] == "stale"


def test_api_endpoint_rejects_unsigned(monkeypatch):
    monkeypatch.setenv("GRIDSETU_COMMAND_KEY", KEY.hex())
    import importlib
    from fastapi.testclient import TestClient
    import gridsetu.api.app as app_mod
    app_mod = importlib.reload(app_mod)
    c = TestClient(app_mod.app)
    assert c.post("/api/v1/edge/command", json={"payload": {"cmd": "release"}}).status_code == 401
    env = Signer("adms", KEY).sign({"cmd": "release", "target": "F07"})
    r = c.post("/api/v1/edge/command", json=env)
    assert r.status_code == 202 and r.json()["accepted"]
    assert c.post("/api/v1/edge/command", json=env).status_code == 401          # replay


def test_committed_check(tmp_path):
    fresh = run_check(tmp_path)
    committed = json.loads((ROOT / "outputs" / "security" / "command_check.json").read_text(encoding="utf-8"))
    assert {k: v for k, v in fresh.items() if k != "verify_microseconds_mean"} == committed
    assert fresh["attacks_accepted"] == 0 and fresh["legitimate_accepted_pct"] == 100.0
