#!/usr/bin/env python3
"""GridSetu bench dashboard for Raspberry Pi 5.

Reads the ESP32-S3 over USB serial, shows the bench live in a browser, sends the same one-letter
commands you would type in the Serial Monitor, and saves every run as a log file.

The ESP32 does all control and safety. This program only displays and sends commands:
if it stops, the bench keeps running.

Run:  python3 app.py            (then open http://localhost:8080)
Options (environment variables):
  GRIDSETU_PORT   serial port, e.g. /dev/ttyACM0 (default: found automatically)
  GRIDSETU_HTTP   web port (default 8080)
  GRIDSETU_LOGS   folder for run logs (default ~/gridsetu_logs)
"""
import glob
import json
import logging
import os
import re
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path

import serial                      # apt: python3-serial
from flask import Flask, abort, jsonify, request, send_file, send_from_directory   # apt: python3-flask

BAUD = 115200
HTTP_PORT = int(os.environ.get("GRIDSETU_HTTP", "8080"))
LOG_DIR = Path(os.environ.get("GRIDSETU_LOGS", Path.home() / "gridsetu_logs"))
HERE = Path(__file__).resolve().parent
ALLOWED = set("hscgbfixrd123")      # commands the dashboard may send (j/k are sent by this program)

LOG_DIR.mkdir(parents=True, exist_ok=True)
lock = threading.Lock()
state = {
    "connected": False, "port": None, "last_rx": 0.0,
    "live": None,                      # latest J line (dict)
    "events": deque(maxlen=150),       # [wall time, text]
    "history": deque(maxlen=1800),     # [wall time, p1, p2, p3, target], at most 2 a second (15 min)
    "summaries": {},                   # mode -> {"time":..., "values": {key: value}}
    "run": None,                       # {"mode", "file", "started"}
    "prompt_until": 0.0,
    "prompt_text": "",
    "console": deque(maxlen=60),       # last lines that are not J or D
}
tx_queue = deque()
SUMMARY_FILE = LOG_DIR / "summaries.json"
TESTS_FILE = LOG_DIR / "tests.json"
state["tests"] = {}                    # test case -> {"pass": bool, "detail": str, "time": wall time}
for key, path in (("summaries", SUMMARY_FILE), ("tests", TESTS_FILE)):
    try:                               # keep results across restarts of the Pi
        state[key] = json.loads(path.read_text())
    except (OSError, ValueError):
        pass
cur = None                             # the run in progress: what the test checks need
cal_steps = None                       # lamp watts during a calibration
estop = None                           # E-stop latch being watched


def save_tests():
    try:
        TESTS_FILE.write_text(json.dumps(state["tests"], indent=1))
    except OSError:
        pass


def set_test_raw(name, ok, detail, timing="full"):
    state["tests"][name] = {"pass": bool(ok), "detail": detail, "time": time.time(), "timing": timing}
    save_tests()


set_test = set_test_raw


def finish_run(mode, values):
    """Called with lock held when a run completes: turn the log into test results."""
    c = cur or {}
    num = lambda k: float(values.get(k, "nan"))
    demo = values.get("timing") == "demo"
    min_per_s = 4 if demo else 1
    tag = "DEMO timing · " if demo else ""

    def set_test(name, ok, detail):                      # every result says which timing it used
        set_test_raw(name, ok, tag + detail, values.get("timing", "full"))
    if mode == "baseline":
        trips = num("breaker_trips")
        set_test("baseline", trips >= 1,
                 f"Problem reproduced: {trips:.0f} breaker trip(s), {num('seconds_over_300W'):.0f} s above 300 W, "
                 f"highest {num('max_p1_W'):.1f} W" if trips >= 1 else
                 "No trip without GridSetu: the evening did not exceed 300 W. Check L3 and L4, then calibrate.")
    elif mode == "gridsetu":
        trips, viol = num("breaker_trips"), num("fairness_violations")
        set_test("gridsetu", trips == 0 and viol == 0,
                 f"{trips:.0f} trips, {num('seconds_over_300W'):.0f} s above 300 W, {viol:.0f} fairness violations, "
                 f"{values.get('overrides_pressed', '0')} override(s) honoured")
        calls = []
        ok = True
        for k in ("discom_call-1", "discom_call-2"):
            if k in values:
                f = dict(re.findall(r"(requested|offer|accepted|declined|relief_ms) (-?[\d.]+)", values[k]))
                req, off, acc = float(f.get("requested", 0)), float(f.get("offer", 0)), float(f.get("accepted", 0))
                ok &= acc <= off + 0.5 and abs(acc - min(req, off)) < 0.5
                rel = float(f.get("relief_ms", -1))
                calls.append(f"{k[7:]}: {req:.0f} W asked, {acc:.1f} W accepted, {req - acc:.1f} W declined"
                             + (f", relief in {rel:.0f} ms" if rel >= 0 else ""))
        if calls:
            set_test("calls", ok, "; ".join(calls) + (". Never promised more than the feeder could give." if ok
                                                      else ". Accepted more than the feeder could give: check calibration."))
    elif mode == "failsafe":
        if "ctl_stop" in c and "watchdog" in c:
            dt = c["watchdog"] - c["ctl_stop"]
            set_test("failsafe", dt <= 6.0,
                     f"Controller stopped at {c['ctl_stop']:.0f} s; every home restored {dt:.1f} s later. "
                     + ("The feeder then tripped, as it does without GridSetu (expected)." if num("breaker_trips") >= 1
                        else "No trip followed."))
        else:
            set_test("failsafe", False, "The watchdog did not restore the homes during the test.")
    elif mode == "island":
        lo = c.get("p2_min_loss")
        dead = c.get("back", 0) - c.get("lost", 0)
        if lo is None:
            set_test("island", False, "No meter readings during the grid loss.")
        else:
            set_test("island", lo > 5,
                     f"Feeder dead for {dead:.0f} s ({dead * min_per_s:.0f} simulated minutes). Critical load L8 stayed on: lowest {lo:.1f} W on M2."
                     if lo > 5 else f"Critical load dropped to {lo:.1f} W during the grid loss. Check L8 and the UPS socket.")


def find_port():
    if os.environ.get("GRIDSETU_PORT"):
        return os.environ["GRIDSETU_PORT"]
    for pattern in ("/dev/serial/by-id/*", "/dev/ttyACM*", "/dev/ttyUSB*"):
        hits = sorted(glob.glob(pattern))
        if hits:
            return hits[0]
    return None


def open_port(port):
    """Open the ESP32 without pulsing DTR/RTS, so opening the port does not reset the ESP32 mid-run."""
    ser = serial.Serial()
    ser.port, ser.baudrate, ser.timeout = port, BAUD, 0.2
    try:
        ser.dtr = False
        ser.rts = False
    except (OSError, serial.SerialException):
        pass
    try:
        ser.open()
    except (OSError, serial.SerialException):
        ser = serial.Serial(port, BAUD, timeout=0.2)   # some adapters refuse the line settings
    return ser


class RunLog:
    """Writes one run's lines (D, E, S and comments) to logs/<date>_<mode>.log."""

    def __init__(self):
        self.fh = None
        self.session = open(LOG_DIR / f"session_{datetime.now():%Y%m%d_%H%M%S}.log", "a", buffering=1)

    def start(self, mode):
        self.stop()
        name = f"{datetime.now():%Y%m%d_%H%M%S}_{mode}.log"
        self.fh = open(LOG_DIR / name, "w", buffering=1)
        return name

    def write(self, line):
        self.session.write(line + "\n")
        if self.fh:
            self.fh.write(line + "\n")

    def stop(self):
        if self.fh:
            self.fh.close()
            self.fh = None


runlog = RunLog()
summary_mode = None
summary_values = {}


def handle(line):
    """Parse one line from the ESP32."""
    global summary_mode, summary_values, cur, cal_steps, estop
    now = time.time()
    with lock:
        state["last_rx"] = now
        if line.startswith("J,"):
            try:
                live = json.loads(line[2:])
            except ValueError:
                return
            state["live"] = live
            if live.get("demo"):
                state["last_demo"] = now
            if estop and live.get("latched") and "1" in str(live.get("rel", "")):
                estop["closed"] = True                   # a relay closed while latched: must never happen
            hist = state["history"]
            if not hist or now - hist[-1][0] >= 0.5:
                hist.append([now, live.get("p1"), live.get("p2"), live.get("p3"), live.get("tgt")])
            return                                       # J lines are not written to the run log
        runlog.write(line)
        if line.startswith("D,"):
            if cur and cur["mode"] == "island":
                f = line.split(",")
                try:
                    t, p2 = float(f[1]), float(f[4])
                except (IndexError, ValueError):
                    return
                if "lost" in cur and "back" not in cur and t >= cur["lost"] + 1:   # inside the grid loss
                    p2 = max(p2, 0.0)
                    cur["p2_min_loss"] = p2 if cur.get("p2_min_loss") is None else min(cur["p2_min_loss"], p2)
            return
        if line.startswith("# CALIBRATION"):
            cal_steps = {}
        elif cal_steps is not None:
            m = re.match(r"^#\s+(L\d)\b(.*?)\s(-?\d+\.\d) W", line)
            if m:
                key = "L1+L2" if "L1 + L2" in line else m.group(1)
                cal_steps[key] = float(m.group(3))
            elif line.startswith("# Saved in flash"):
                switched = [k for k in cal_steps if k not in ("L1+L2", "L8")]
                low = [k for k in switched if cal_steps[k] < 5] + (["L3 (battery stand-in)"] if cal_steps.get("L3", 0) < 15 else [])
                base = cal_steps.get("L1+L2", 0)
                if base > 190:
                    low.append(f"always-on load {base:.0f} W (expected about 160 W: something else on the feeder?)")
                set_test("calibration", not low and len(switched) == 5,
                         ", ".join(f"{k} {v:.1f} W" for k, v in cal_steps.items())
                         + (f". Check: {', '.join(sorted(set(low)))}" if low else ". Every lamp answered."))
                cal_steps = None
            elif "Calibration stopped" in line or "not answering" in line:
                set_test("calibration", False, line.lstrip("# "))
                cal_steps = None
        state["console"].append(line)
        m = re.match(r"# RUN (\w+)", line)
        if m:
            name = runlog.start(m.group(1))
            runlog.write(line)
            state["run"] = {"mode": m.group(1), "file": name, "started": now}
            state["prompt_until"] = 0.0                    # a prompt belongs to the case it was shown in
            cur = {"mode": m.group(1)}
            state["events"].appendleft([now, f"Run started: {m.group(1)} (log {name})"])
        elif line.startswith("# SUMMARY"):
            m = re.match(r"# SUMMARY (\w+) \((.*)\)", line)
            summary_mode = m.group(1) if m else "run"
            summary_values = {"_why": m.group(2) if m else ""}
        elif line.startswith("S,") and summary_mode:
            parts = line.split(",", 2)
            if len(parts) == 3:
                summary_values[parts[1]] = parts[2]
        elif line.startswith("# END"):
            if summary_mode and summary_values.get("_why") == "complete":   # aborted runs never replace a result
                state["summaries"][summary_mode] = {"time": now, "values": summary_values}
                finish_run(summary_mode, summary_values)
                try:
                    SUMMARY_FILE.write_text(json.dumps(state["summaries"], indent=1))
                except OSError:
                    pass
                state["events"].appendleft([now, f"Run finished: {summary_mode} ({summary_values.get('_why', '')})"])
            elif summary_mode:
                state["events"].appendleft([now, f"Run finished: {summary_mode} ({summary_values.get('_why', '')}). Not used in the result table."])
            summary_mode = None
            runlog.stop()
            state["run"] = None
            cur = None
        elif line.startswith("E,"):
            parts = line.split(",", 3)
            text = parts[3] if len(parts) == 4 else line
            clock = parts[2] if len(parts) == 4 else ""
            state["events"].appendleft([now, f"{clock}  {text}" if state["run"] else text])
            try:
                t = float(parts[1])
            except (IndexError, ValueError):
                t = None
            if cur is not None and t is not None:
                if text.startswith("controller_stopped"):
                    cur["ctl_stop"] = t
                elif text.startswith("grid_lost"):
                    cur["lost"] = t
                elif text.startswith("grid_back"):
                    cur["back"] = t
                elif text.startswith("watchdog_safe"):
                    cur.setdefault("watchdog", t)
            if text.startswith("supply_lost"):
                estop = {"at": now, "closed": False}
                state["prompt_until"] = 0.0                # the E-stop prompt is answered
            elif text.startswith("re-armed") and estop:
                held = now - estop["at"]
                set_test("estop", not estop["closed"],
                         f"All relays latched OFF; nothing switched back on for {held:.0f} s until the deliberate Re-arm."
                         if not estop["closed"] else "A relay closed while latched. Do not demo: check the firmware.")
                estop = None
        elif line.startswith(">>>"):
            text = line.strip("> <").strip()
            estop_prompt = "E-STOP" in text
            state["prompt_until"] = now + (60 if estop_prompt else 12)
            state["prompt_text"] = text
            state["events"].appendleft([now, "Prompt: " + text])


def serial_worker():
    while True:
        port = find_port()
        if not port:
            with lock:
                state["connected"], state["port"] = False, None
            time.sleep(1)
            continue
        try:
            with open_port(port) as ser:
                with lock:
                    state["connected"], state["port"] = True, port
                    state["events"].appendleft([time.time(), f"ESP32 connected on {port}"])
                buf = b""
                last_j_request = 0.0
                time.sleep(0.5)
                while True:
                    now = time.time()
                    live_age = now - (state["history"][-1][0] if state["history"] else 0)
                    if live_age > 3 and now - last_j_request > 2:   # ask for telemetry (again after a reset)
                        ser.write(b"j")
                        last_j_request = now
                    while tx_queue:
                        ser.write(tx_queue.popleft().encode())
                    chunk = ser.read(512)
                    if chunk:
                        buf += chunk
                        while b"\n" in buf:
                            raw, buf = buf.split(b"\n", 1)
                            text = raw.decode("utf-8", "replace").strip()
                            if text:
                                handle(text)
        except (serial.SerialException, OSError) as exc:
            with lock:
                if state["connected"]:
                    state["events"].appendleft([time.time(), f"ESP32 disconnected ({exc.__class__.__name__}). Retrying."])
                state["connected"] = False
                state["live"] = None
            time.sleep(1)


app = Flask(__name__, static_folder=None)


@app.get("/")
def index():
    return send_file(HERE / "static" / "index.html")


@app.get("/favicon.ico")
def favicon():
    return ("", 204)


@app.get("/static/<path:name>")
def static_files(name):
    return send_from_directory(HERE / "static", name)


@app.get("/api/state")
def api_state():
    now = time.time()
    with lock:
        live = state["live"]
        stale = (now - state["last_rx"] > 3) if state["connected"] else True
        return jsonify({
            "now": now,
            "connected": state["connected"] and not stale,
            "port": state["port"],
            "live": live,
            "events": [[round(t), s] for t, s in list(state["events"])[:40]],
            "history": [[round(t, 1), a, b, c, d] for t, a, b, c, d in state["history"]],
            "summaries": state["summaries"],
            "tests": state["tests"],
            "run": state["run"],
            "prompt": now < state["prompt_until"],
            "prompt_text": state["prompt_text"],
            "demo_recent": now - state.get("last_demo", 0) < 180,
            "console": list(state["console"])[-12:],
        })


@app.post("/api/cmd")
def api_cmd():
    c = (request.get_json(silent=True) or {}).get("c", "")
    if len(c) != 1 or c not in ALLOWED:
        abort(400)
    tx_queue.append(c)
    with lock:
        state["events"].appendleft([time.time(), f"Dashboard sent command '{c}'"])
    return jsonify({"ok": True})


@app.post("/api/clear")
def api_clear():
    """Clear the result table and the test checks (run logs are kept)."""
    with lock:
        state["summaries"], state["tests"] = {}, {}
        for path in (SUMMARY_FILE, TESTS_FILE):
            try:
                path.unlink()
            except OSError:
                pass
        state["events"].appendleft([time.time(), "Results cleared from the dashboard (run logs kept)"])
    return jsonify({"ok": True})


@app.get("/api/logs")
def api_logs():
    files = sorted(LOG_DIR.glob("*.log"), key=lambda p: p.stat().st_mtime, reverse=True)
    return jsonify([{"name": p.name, "bytes": p.stat().st_size} for p in files[:50]])


@app.get("/logs/<name>")
def get_log(name):
    if not re.fullmatch(r"[\w\-]+\.log", name):
        abort(404)
    return send_from_directory(LOG_DIR, name, as_attachment=True)


if __name__ == "__main__":
    logging.getLogger("werkzeug").setLevel(logging.WARNING)   # do not log every 0.5 s poll
    threading.Thread(target=serial_worker, daemon=True).start()
    print(f"GridSetu dashboard on http://0.0.0.0:{HTTP_PORT}  (logs in {LOG_DIR})")
    app.run(host="0.0.0.0", port=HTTP_PORT, threaded=True)
