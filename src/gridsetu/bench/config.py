"""Bench constants: the 340 kW pilot feeder scaled 1:1000 in power and 60x in time.

1 bench second = 1 simulated minute, so one 15-minute dispatch interval = 15 bench seconds and
the 15:00-24:00 evening = 540 bench seconds (9 minutes). Values that come from the simulator's
config/city.yaml are marked SIM; values that describe the bench hardware are marked BENCH.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field

from ..envfile import load_env

SCALE_POWER = 1000.0          # 1 W on the bench = 1 kW on the feeder
SCALE_TIME = 60.0             # 1 bench second = 1 simulated minute
START_HOUR = 15.0             # bench t = 0 s is 15:00
RUN_S = 540.0                 # 15:00 -> 24:00
INTERVAL_S = 15.0             # one 15-minute dispatch interval

LIMIT_W = 300.0               # SIM capacity_kw 300 -> 300 W (firmware trips above this)
TARGET_MARGIN = 0.97          # SIM import_target_margin
LAMP_V_EXP = 1.55             # BENCH: incandescent lamp power goes as V^1.55
V_DRIFT_WARN = 0.03           # BENCH: warn when mains is 3% off its calibration value (about +4.7% lamp power)
TRIP_AFTER_S = 30.0           # BENCH breaker emulation: 30 simulated minutes of overload
TRIP_HOLD_S = 60.0            # SIM restore_steps 4 = 1 h -> 60 bench seconds
HB_PERIOD_S = 1.0
HB_TIMEOUT_S = 5.0
OVERRIDE_S = 60.0

# Virtual battery (SIM battery block scaled 1:1000). The UPS's real battery only carries L8;
# its state of charge on the dashboard is this virtual one, labelled VIRTUAL.
BATT_WH = 200.0               # SIM energy_kwh 200
SOC_MIN = 0.10                # SIM soc_min
SOC_MAX = 0.95                # SIM soc_max
SOC_START = 0.80              # BENCH assumption at 15:00 (the simulator charges from midday solar)
ETA_CH = 0.95
ETA_DIS = 0.95
CRITICAL_RESERVE_H = 2.0      # SIM tier1_island_hours

# Rated lamp powers (BENCH). Replace with calibrated values from `calibrate` before a run.
LAMPS_W = {"L1": 100.0, "L2": 60.0, "L3": 40.0, "L4": 25.0,
           "L5": 25.0, "L6": 25.0, "L7": 25.0, "L8": 40.0}
GROUPS = ["G1", "G2", "G3"]                    # Tier-3 household groups
GROUP_LAMP = {"G1": "L5", "G2": "L6", "G3": "L7"}
GROUP_RELAY = {"G1": "R4", "G2": "R5", "G3": "R6"}   # G3 uses smart plug P1 when one is configured
BATTERY_RELAY = "R3"          # open R3 -> L8 runs from the UPS battery
PROFILE_RELAYS = {"L3": "R7", "L4": "R8"}

# Evening profile (bench seconds). L3 and L4 make the peak; everything else is on all evening.
#  15:00-18:00 275 W rated | 18:00-20:00 +L3 +L4 = 340 W | 20:00-22:00 +L4 = 300 W | 22:00-24:00 275 W
PROFILE = [  # (t_on, t_off, lamp)
    (180.0, 300.0, "L3"),
    (180.0, 420.0, "L4"),
]

# Mock ADMS calls (bench seconds): one inside the offer, one far above it.
ADMS_CALLS = [
    {"t": 60.0, "id": "call-1", "reduce_w": 30, "dur_s": 15},      # one interval, on the 15 s grid
    {"t": 450.0, "id": "call-2", "reduce_w": 200, "dur_s": 15},
]
ATTACK_T = 100.0              # injected forged / replayed commands (H6)
OVERRIDE_T = 240.0            # operator presses B1 at 19:00 (fake device presses it itself)

KEY_IDS = {"ctl": "edge-ctl-01", "harness": "harness-01", "adms": "adms-mock-01"}
ENV_KEYS = {"ctl": "GRIDSETU_KEY_EDGE_CTL", "harness": "GRIDSETU_KEY_HARNESS", "adms": "GRIDSETU_KEY_ADMS"}

TOPIC_CMD = "gridsetu/bench/cmd"
TOPIC_TEL = "gridsetu/bench/telemetry"
TOPIC_EVT = "gridsetu/bench/event"
TOPIC_ADMS = "gridsetu/bench/adms"
TOPIC_ADMS_RESP = "gridsetu/bench/adms/resp"


def sim_clock(t_bench: float) -> str:
    m = int(round(START_HOUR * 60 + t_bench * SCALE_TIME / 60.0))
    return f"{(m // 60) % 24:02d}:{m % 60:02d}"


def load_keys(allow_test_keys: bool = False) -> dict[str, bytes]:
    """Keys come from the environment or the git-ignored .env, never from the repository."""
    load_env()
    keys = {}
    for k, env in ENV_KEYS.items():
        val = os.environ.get(env)
        if val:
            keys[k] = bytes.fromhex(val)
        elif allow_test_keys:
            keys[k] = bytes([len(k)]) * 32           # deterministic TEST key, only for the fake device
        else:
            raise SystemExit(f"{env} is not set: run `python -m gridsetu.bench.keys` first")
    return keys


@dataclass
class Calibration:
    lamps_w: dict = field(default_factory=lambda: dict(LAMPS_W))
    ups_idle_w: float = 8.0       # BENCH estimate until measured: UPS draw with no load on its output
    v_cal: float | None = None    # mains voltage during calibration; the run warns when it drifts away from it
