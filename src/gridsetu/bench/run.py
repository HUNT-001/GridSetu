"""Run one bench evening (or the fail-safe test) and log it.

    python -m gridsetu.bench.run --mode baseline  --device mqtt          # real bench, no coordination
    python -m gridsetu.bench.run --mode gridsetu  --device mqtt          # real bench, GridSetu on
    python -m gridsetu.bench.run --scenario failsafe --device mqtt       # watchdog + override test
    python -m gridsetu.bench.run --scenario island --device mqtt         # grid loss: scope on TP1-TP3
    python -m gridsetu.bench.run --mode gridsetu  --device fake --fast   # rehearsal, EMULATED device

The harness (evening load profile on R7/R8), the mock ADMS (two DISCOM calls) and the attacker
(forged and replayed commands) run in this process with their own keys, so the controller has no
privileged knowledge of them. Every run writes hardware/runs/<run_id>/ with meta.json.
"""
from __future__ import annotations

import argparse
import copy
import json
import secrets as pysecrets
import time
from datetime import datetime
from pathlib import Path

from ..security import Signer
from .bus import LocalBus, MqttBus
from .config import (ADMS_CALLS, ATTACK_T, KEY_IDS, OVERRIDE_T, PROFILE_RELAYS, RUN_S, TOPIC_ADMS,
                     TOPIC_CMD, Calibration, load_keys)
from .controller import Controller
from .profile import lamps_on

ROOT = Path(__file__).resolve().parents[3]
RUNS = ROOT / "hardware" / "runs"


class Harness:
    """Switches the profile lamps L3/L4 (relays R7/R8) on the evening schedule."""

    def __init__(self, bus, key: bytes, epoch, schedule=lamps_on, feed_events=()):
        self.bus, self.signer, self.state = bus, Signer(KEY_IDS["harness"], key, clock=epoch), {}
        self.schedule, self.started = schedule, False
        self.feed_events = list(feed_events)          # [(t, 0|1)]: open / close R1+R2 (grid loss)

    def tick(self, t: float) -> None:
        if not self.started:
            self.started = True
            self.bus.publish(TOPIC_CMD, self.signer.sign({"cmd": "reset", "target": "bench", "value": 1}))
        while self.feed_events and t >= self.feed_events[0][0]:
            _, v = self.feed_events.pop(0)
            self.bus.publish(TOPIC_CMD, self.signer.sign({"cmd": "set", "target": "FEED", "value": v}))
        want = self.schedule(t)
        for lamp, relay in PROFILE_RELAYS.items():
            on = int(lamp in want)
            if self.state.get(relay) != on:
                self.state[relay] = on
                self.bus.publish(TOPIC_CMD, self.signer.sign({"cmd": "set", "target": relay, "value": on}))


class MockAdms:
    """A stand-in for the DISCOM's ADMS. It is a mock: no real ADMS is connected."""

    def __init__(self, bus, key: bytes, epoch, calls=ADMS_CALLS):
        self.bus, self.signer, self.calls = bus, Signer(KEY_IDS["adms"], key, clock=epoch), list(calls)

    def tick(self, t: float) -> None:
        while self.calls and t >= self.calls[0]["t"]:
            c = self.calls.pop(0)
            self.bus.publish(TOPIC_ADMS, self.signer.sign(
                {"cmd": "reduce", "target": c["id"], "value": int(c["reduce_w"]), "dur": int(c["dur_s"])}))


class Attacker:
    """H6: seven kinds of bad command, each sent once at ATTACK_T. All must be rejected."""

    KINDS = ["unsigned", "unknown key", "bad signature", "stale", "from the future", "replay", "harness key on R4"]

    def __init__(self, bus, keys: dict[str, bytes], epoch, harness: Harness, t0: float = ATTACK_T):
        self.bus, self.epoch, self.t0, self.done = bus, epoch, t0, False
        self.harness = harness
        self.keys = keys
        self.captured = None
        self.q = bus.subscribe(TOPIC_CMD)          # an eavesdropper on the lab network
        self.log: list[dict] = []

    def tick(self, t: float) -> None:
        if self.done:
            return
        while not self.q.empty():
            raw = self.q.get_nowait()
            try:
                env = json.loads(raw)
            except ValueError:
                continue
            if env.get("key_id") == KEY_IDS["ctl"] and env.get("payload", {}).get("cmd") == "set":
                self.captured = env                  # a genuine signed command seen on the wire
        if t < self.t0:
            return
        self.done = True
        ep = self.epoch()
        rogue = Signer(KEY_IDS["ctl"], pysecrets.token_bytes(32), clock=lambda: ep)
        pl = {"cmd": "set", "target": "R4", "value": 0}
        stale = Signer(KEY_IDS["ctl"], self.keys["ctl"], clock=lambda: ep - 120)
        stale.seq = 10**9
        future = Signer(KEY_IDS["ctl"], self.keys["ctl"], clock=lambda: ep + 120)
        future.seq = 10**9 + 1
        msgs = {
            "unsigned": {"payload": pl},
            "unknown key": Signer("intruder-01", pysecrets.token_bytes(32), clock=lambda: ep).sign(pl),
            "bad signature": rogue.sign(pl),
            "stale": stale.sign(pl),
            "from the future": future.sign(pl),
            "replay": copy.deepcopy(self.captured) if self.captured else rogue.sign(pl),
            # a genuine harness signature on a relay the harness may not touch (key misuse)
            "harness key on R4": self.harness.signer.sign(pl),
        }
        for kind in self.KINDS:
            self.bus.publish(TOPIC_CMD, msgs[kind])
            self.log.append({"t": t, "attack": kind})


def run(mode: str = "gridsetu", device: str = "fake", fast: bool = True, scenario: str = "evening",
        host: str = "127.0.0.1", plug_spec: str | None = None, cal_path: str | None = None,
        run_id: str | None = None, dashboard: bool = False, out_root: Path = RUNS) -> Path:
    cal = Calibration()
    if cal_path:
        cal.__dict__.update(json.loads(Path(cal_path).read_text()))
    fake = device == "fake"
    keys = load_keys(allow_test_keys=fake)
    run_id = run_id or f"{datetime.now():%Y%m%d-%H%M%S}-{scenario}-{mode}-{'emulated' if fake else 'bench'}"
    run_dir = Path(out_root) / run_id

    if fake:
        t_virtual = [0.0]
        t0_epoch = time.time()
        epoch = (lambda: t0_epoch + t_virtual[0]) if fast else time.time
        bus = LocalBus()
    else:
        fast = False
        epoch = time.time
        bus = MqttBus(host)

    from .smartplug import from_spec
    ctl = Controller(bus, keys, epoch, run_dir, mode=mode, cal=cal, plug=from_spec(plug_spec))
    schedule = {"failsafe": lambda _t: {"L3", "L4"},        # fail-safe starts at the peak
                "island": lambda _t: set()}.get(scenario, lamps_on)
    feed = [(20.0, 0), (40.0, 1)] if scenario == "island" else []   # grid lost for 20 s (20 simulated min)
    harness = Harness(bus, keys["harness"], epoch, schedule, feed)
    actors = [harness]
    attacker = None
    if scenario == "evening":
        actors.append(MockAdms(bus, keys["adms"], epoch))
        if mode == "gridsetu":
            attacker = Attacker(bus, keys, epoch, harness)
            actors.append(attacker)
    dev = None
    if fake:
        from .fake_device import FakeDevice
        dev = FakeDevice(bus, keys, epoch, cal)
    server = None
    if dashboard:
        from .dashboard import serve
        server = serve(ctl)

    duration = RUN_S if scenario == "evening" else 60.0
    pressed = False
    start = time.time()
    t, dt = 0.0, 0.05
    meta = {"run_id": run_id, "mode": mode, "scenario": scenario,
            "source": "emulated" if fake else "bench",
            "label": "EMULATED DEVICE, NOT MEASURED" if fake else "MEASURED, BENCH SCALE 1:1000",
            "started": datetime.now().isoformat(timespec="seconds"), "calibration": cal.__dict__}
    ctl.label = meta["label"]
    try:
        while t <= duration:
            if fake and fast:
                t_virtual[0] = t
            else:
                t = time.time() - start
            for a in actors:
                a.tick(t)
            if dev:
                dev.tick(t)
            # scripted operator actions
            press_t = OVERRIDE_T if scenario == "evening" else 40.0
            if mode == "gridsetu" and scenario != "island" and not pressed and t >= press_t:
                pressed = True
                if dev:
                    dev.press(1)
                else:
                    print(f"[{t:6.1f}s] PRESS BUTTON B1 NOW (household override)")
            if scenario == "failsafe" and mode == "gridsetu" and not ctl.stopped and t >= 20.0:
                ctl.stop()
            ctl.tick(t)
            if fake and fast:
                t += dt
            else:
                time.sleep(dt)
    finally:
        meta["policy"] = ctl.close()
        meta["attacks"] = attacker.log if attacker else []
        meta["ended"] = datetime.now().isoformat(timespec="seconds")
        (run_dir / "meta.json").write_text(json.dumps(meta, indent=2))
        if server:
            server.shutdown()
        bus.close()
    return run_dir


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", choices=["gridsetu", "baseline"], default="gridsetu")
    ap.add_argument("--scenario", choices=["evening", "failsafe", "island"], default="evening")
    ap.add_argument("--device", choices=["mqtt", "fake"], default="mqtt")
    ap.add_argument("--fast", action="store_true", help="fake device only: run on a virtual clock")
    ap.add_argument("--host", default="127.0.0.1", help="MQTT broker (mosquitto on this laptop)")
    ap.add_argument("--plug", default=None, help="tasmota:<ip> or tuya:<id>:<ip>:<key>; default relay R6")
    ap.add_argument("--cal", default=None, help="calibration JSON from `python -m gridsetu.bench.calibrate`")
    ap.add_argument("--dashboard", action="store_true", help="serve the lab dashboard on http://localhost:8765")
    a = ap.parse_args(argv)
    d = run(a.mode, a.device, a.fast, a.scenario, a.host, a.plug, a.cal, dashboard=a.dashboard)
    print(f"run written to {d}")


if __name__ == "__main__":
    main()
