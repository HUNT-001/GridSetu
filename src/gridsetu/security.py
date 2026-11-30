"""Signed control commands: message authentication, freshness and replay protection.

Every command from the DISCOM's ADMS (or GridSetu's own scheduler) to an edge device travels in an
envelope signed with HMAC-SHA256 over a canonical form of the payload, the sender's key id, a
timestamp, a per-sender sequence number and a random nonce. The receiver rejects a command that is
unsigned, signed with an unknown key, altered, too old or from the future, or replayed. A rejected
command changes nothing: the device keeps its last safe state, exactly as when a command is lost.

This follows the approach of IEC 62351 (message authentication and replay protection for power
system control); it is not a certified implementation, and in the field it would run inside an
authenticated, encrypted channel (TLS, IEC 62351-3) with keys held in the device's secure element.

    python -m gridsetu security-check     # writes outputs/security/command_check.json
"""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time
from collections import OrderedDict
from pathlib import Path

MAX_AGE_S = 30.0          # ASSUMED: commands older than this are stale (clock skew + network delay)
MAX_FUTURE_S = 5.0        # ASSUMED: tolerated clock skew into the future
NONCE_MEMORY = 10_000     # nonces remembered per receiver


def canonical(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def _mac(key: bytes, key_id: str, ts: float, seq: int, nonce: str, payload: dict) -> str:
    msg = b"|".join([key_id.encode(), f"{ts:.3f}".encode(), str(seq).encode(), nonce.encode(), canonical(payload)])
    return hmac.new(key, msg, hashlib.sha256).hexdigest()


class Signer:
    def __init__(self, key_id: str, key: bytes, clock=time.time):
        self.key_id, self.key, self.clock, self.seq = key_id, key, clock, 0

    def sign(self, payload: dict) -> dict:
        self.seq += 1
        ts, nonce = round(self.clock(), 3), secrets.token_hex(12)
        return {"payload": payload, "key_id": self.key_id, "ts": ts, "seq": self.seq, "nonce": nonce,
                "sig": _mac(self.key, self.key_id, ts, self.seq, nonce, payload)}


class Verifier:
    """Checks envelopes; remembers the last sequence number per sender and recent nonces."""

    def __init__(self, keys: dict[str, bytes], clock=time.time):
        self.keys, self.clock = keys, clock
        self.last_seq: dict[str, int] = {}
        self.nonces: OrderedDict[str, None] = OrderedDict()

    def check(self, env: dict) -> tuple[bool, str]:
        if not isinstance(env, dict) or "sig" not in env or "payload" not in env:
            return False, "unsigned"
        kid = env.get("key_id")
        key = self.keys.get(kid)
        if key is None:
            return False, "unknown key"
        try:
            ts, seq, nonce = float(env["ts"]), int(env["seq"]), str(env["nonce"])
        except (KeyError, TypeError, ValueError):
            return False, "malformed"
        expected = _mac(key, kid, ts, seq, nonce, env["payload"])
        if not hmac.compare_digest(expected, str(env["sig"])):
            return False, "bad signature"
        now = self.clock()
        if now - ts > MAX_AGE_S:
            return False, "stale"
        if ts - now > MAX_FUTURE_S:
            return False, "from the future"
        if nonce in self.nonces or seq <= self.last_seq.get(kid, 0):
            return False, "replay"
        self.last_seq[kid] = seq
        self.nonces[nonce] = None
        if len(self.nonces) > NONCE_MEMORY:
            self.nonces.popitem(last=False)
        return True, "accepted"


def run_check(out_dir: str | Path = "outputs/security", n_legit: int = 5000, seed: int = 11) -> dict:
    """Replay a stress week of control traffic with attacks mixed in; count what gets through."""
    import random

    rnd = random.Random(seed)
    n_legit = n_legit or 5000   # the stress week itself carried 34 control and protection commands
    t = [1_800_000_000.0]
    clock = lambda: t[0]                                           # noqa: E731
    key = bytes(rnd.getrandbits(8) for _ in range(32))
    signer = Signer("adms-tnpdcl-01", key, clock)
    rogue = Signer("adms-tnpdcl-01", bytes(rnd.getrandbits(8) for _ in range(32)), clock)
    ver = Verifier({"adms-tnpdcl-01": key}, clock)
    kinds = ["curtail_tier3", "lifeline_limit_w", "battery_discharge_kw", "release"]
    counts: dict[str, dict[str, int]] = {}

    def tally(kind, ok):
        c = counts.setdefault(kind, {"sent": 0, "accepted": 0})
        c["sent"] += 1
        c["accepted"] += int(ok)

    history, t_verify = [], 0.0
    for i in range(n_legit):
        t[0] += 900 / 40                                              # about 40 commands per 15-minute step
        env = signer.sign({"cmd": rnd.choice(kinds), "target": f"F07/bus{rnd.randint(1, 21)}",
                           "value": rnd.randint(0, 400)})
        t0 = time.perf_counter()
        ok, _ = ver.check(env)
        t_verify += time.perf_counter() - t0
        tally("legitimate", ok)
        history.append(env)
        if i % 20 == 0:                                               # one attack of each kind every 20 commands
            old = rnd.choice(history)
            tally("unsigned", ver.check({"payload": old["payload"]})[0])
            forged = dict(old, payload={**old["payload"], "value": 0}, seq=signer.seq + 1000 + i)
            tally("altered value", ver.check(forged)[0])
            tally("replayed", ver.check(dict(old))[0])
            stale = signer.sign(old["payload"]); stale["ts"] -= 120
            stale["sig"] = _mac(key, stale["key_id"], stale["ts"], stale["seq"], stale["nonce"], stale["payload"])
            tally("stale (2 minutes old)", ver.check(stale)[0])
            tally("wrong key", ver.check(rogue.sign(old["payload"]))[0])
    res = {
        "about": {"label": "Command authentication check: HMAC-SHA256 envelopes with timestamp, sequence "
                           "number and nonce; IEC 62351-style, not certified.",
                  "max_age_s": MAX_AGE_S, "max_future_s": MAX_FUTURE_S},
        "by_kind": counts,
        "legitimate_accepted_pct": round(100 * counts["legitimate"]["accepted"] / counts["legitimate"]["sent"], 2),
        "attacks_sent": sum(v["sent"] for k, v in counts.items() if k != "legitimate"),
        "attacks_accepted": sum(v["accepted"] for k, v in counts.items() if k != "legitimate"),
        "verify_microseconds_mean": round(1e6 * t_verify / n_legit, 1),
    }
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    stable = {k: v for k, v in res.items() if k != "verify_microseconds_mean"}   # timing varies by machine
    (out / "command_check.json").write_text(json.dumps(stable, indent=2), encoding="utf-8")
    return res
