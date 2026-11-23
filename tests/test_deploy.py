"""Public-demo guardrails: queue cap on scenario runs and the per-visitor copilot limit."""
import pytest
from fastapi.testclient import TestClient

from gridsetu.api import app as api


def test_rate_limiter_window():
    rl = api.RateLimiter(2)
    assert rl.check("a") == 0 and rl.check("a") == 0
    assert rl.check("a") > 3500            # third hit within the hour waits ~an hour
    assert rl.check("b") == 0              # other visitors are unaffected
    off = api.RateLimiter(0)
    assert all(off.check("a") == 0 for _ in range(50))


def test_queue_cap_refuses_extra_scenarios_but_not_references(tmp_path, monkeypatch):
    store = api.RunStore(tmp_path, max_queue=1)
    monkeypatch.setattr(store.pool, "submit", lambda *a, **k: None)   # keep runs queued
    store.submit({"feeder": {"battery_kwh": 400}}, "A", 1)
    with pytest.raises(api.Busy):
        store.submit({"feeder": {"battery_kwh": 500}}, "B", 1)
    assert store.submit({"feeder": {"battery_kwh": 400}}, "A again", 1).label == "A"   # cached, no new work
    store.submit({}, "Reference", 1)                                                    # never refused


def test_api_returns_429_when_busy_and_when_chat_limit_hit(monkeypatch):
    client = TestClient(api.app)
    fake = api.RunRecord("busy0000", "fake", 1, {"x": 1}, status="running")
    monkeypatch.setitem(api.store.runs, fake.id, fake)
    monkeypatch.setattr(api.store, "max_queue", 1)
    r = client.post("/api/v1/runs", json={"knobs": {"battery_kwh": 777}, "label": "t"})
    assert r.status_code == 429 and "busy" in r.json()["detail"] and r.headers["retry-after"] == "60"

    monkeypatch.setattr(api, "chat_limiter", api.RateLimiter(1))
    body = {"messages": [{"role": "user", "content": "hi"}], "context": {"run_id": "nope"}}
    assert client.post("/api/v1/copilot/chat", json=body).status_code == 409   # allowed, run missing
    r = client.post("/api/v1/copilot/chat", json=body)
    assert r.status_code == 429 and "per hour" in r.json()["detail"]


def test_client_key_uses_forwarded_ip_only_when_trusted(monkeypatch):
    req = type("R", (), {"headers": {"x-forwarded-for": "1.2.3.4, 10.0.0.1"},
                         "client": type("C", (), {"host": "10.0.0.9"})()})()
    monkeypatch.setattr(api, "TRUST_PROXY", False)
    assert api.client_key(req) == "10.0.0.9"
    monkeypatch.setattr(api, "TRUST_PROXY", True)
    assert api.client_key(req) == "1.2.3.4"
