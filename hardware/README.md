# GridSetu bench: hardware-in-the-loop demonstrator

The 340 kW pilot feeder, built at **1:1000 power and 60× time**: 1 W on the bench is 1 kW on the
feeder, and 1 bench second is 1 simulated minute. The 15:00 to 24:00 evening runs in 9 minutes.

> **Labels, always.** Numbers from the real bench are **MEASURED, BENCH SCALE 1:1000**. Runs with
> the emulated device (`--device fake`) are **EMULATED DEVICE, NOT MEASURED** and are never written
> to `outputs/`. The DISCOM side is a **mock ADMS**: no real ADMS, DISCOM or utility system is
> connected. Solar is **EMULATED** from the simulator's peak-day profile.

Wiring, panel layout, 3D view and parts list: see the hardware page (link in the PR). This file is
the software side and the run procedure.

## What is in here

| Path | What it is |
|---|---|
| `firmware/gridsetu_edge/gridsetu_edge.ino` | ESP32 firmware: relays, three PZEM-004T meters, signed commands only, breaker emulation, 5 s watchdog, override buttons, µs timestamps |
| `firmware/gridsetu_edge/gs_sign.c/.h` | Canonical payload + MAC message in plain C, byte-identical to `src/gridsetu/security.py` |
| `firmware/host_test/` | PC tests: `host_sign.c` (C vs Python signatures, run by `tests/test_bench.py`), `syntax_check.sh` (type-checks the sketch against the real ArduinoJson) |
| `src/gridsetu/bench/` | Controller, dispatch policy (uses the simulator's `FairnessLedger`), mock ADMS, attacker, emulated device, calibration, analysis, lab dashboard |
| `runs/` | One folder per run: `telemetry.csv`, `events.jsonl`, `meta.json`. Measured runs are committed; emulated ones are git-ignored |

## The evening the bench plays

| Simulated time | Bench time | Loads on | Rated W | What should happen |
|---|---|---|---|---|
| 15:00–18:00 | 0–180 s | L1 L2 L5 L6 L7 L8 | 275 (+UPS idle) | Nothing. Emulated solar charges the virtual battery |
| 16:00 | 60 s | | | Mock ADMS call-1: cut 30 W for 15 min. Inside the offer: accepted in full |
| 16:40 | 100 s | | | Seven forged or replayed commands. All must be rejected |
| 18:00–20:00 | 180–300 s | + L3 + L4 | 340 | Peak. Baseline trips at 18:30. GridSetu: battery carries L8, one household group paused per 15 min, rotating |
| 19:00 | 240 s | | | Operator presses B1 (household override). Group 1 is left alone for an hour |
| 20:00–22:00 | 300–420 s | + L4 | 300 (+UPS idle) | One group per interval |
| 22:30 | 450 s | | | Mock ADMS call-2: cut 200 W. Above the offer: GridSetu gives what it has, declines the rest |

## Run procedure (lab day)

1. **Laptop:** `pip install -e .` then install mosquitto (`sudo apt install mosquitto` or the Windows
   installer). Allow port 1883 on the lab network only.
2. **Keys:** `python -m gridsetu.bench.keys`. It writes three keys to `.env` (git-ignored) and prints
   two lines for `secrets.h`.
3. **Firmware:** copy `secrets.example.h` to `secrets.h`, fill in Wi-Fi, the laptop's IP and the two
   keys. Arduino IDE: board "ESP32 Dev Module", libraries PubSubClient, ArduinoJson 7, PZEM004Tv30.
   Upload. Serial monitor at 115200 must print `GridSetu edge ready`.
4. **Rehearse without mains:** `python -m gridsetu.bench.run --device fake --fast` (seconds).
5. **Calibrate (mains on, all checks in the wiring page's test list passed):**
   `python -m gridsetu.bench.calibrate [--plug tasmota:<ip>]` → `hardware/runs/calibration.json`.
6. **Baseline:** `python -m gridsetu.bench.run --mode baseline --cal hardware/runs/calibration.json --dashboard`
7. **GridSetu:** `python -m gridsetu.bench.run --mode gridsetu --cal hardware/runs/calibration.json --dashboard`.
   Press B1 when the terminal says so (19:00 simulated).
8. **Fail-safe:** `python -m gridsetu.bench.run --scenario failsafe --cal hardware/runs/calibration.json`.
   The controller stops at 20 s; the relays must return to safe state within 5 s.
9. **Results:** `python -m gridsetu.bench.analyze --gridsetu hardware/runs/<g> --baseline hardware/runs/<b> --failsafe hardware/runs/<f>`
   → `outputs/hardware/bench_results.json` and `bench_evening.png`.
10. Repeat 6–8 three times; report the median and the spread, not the best run.

## What the bench must show (pass criteria)

| | Check | Pass if |
|---|---|---|
| H1 | Trips | Baseline ≥ 1, GridSetu 0 |
| H2 | Feeder held under the limit | Highest 30 s mean of P1 ≤ 300 W |
| H3 | Critical load | M2 never below 80 % of L8's calibrated watts |
| H4 | Fair rotation | No group paused in two consecutive intervals; pause hours within one interval of each other |
| H5 | Speed | DISCOM call to measured relief ≤ 2 s (PZEM updates about once a second, so this is the resolution) |
| H6 | Security | 7 of 7 attack messages rejected; no legitimate command rejected |
| H7 | Fail-safe and override | Safe state ≤ 5 s after the last heartbeat (+1.5 s meter/telemetry slack); B1 honoured |

## Known limits (say them before a juror does)

* A bench at 1:1000 shows the control logic, timing and safety behaviour on real switching and real
  meters. It does not show feeder voltage, losses or protection coordination (those are in the
  simulator and the network studies).
* The battery's state of charge is VIRTUAL; the UPS really carries L8, but its battery is not the
  200 kWh pack.
* After R3 recloses, a real UPS recharges its battery and draws extra power. The controller sees it
  on M1 as load and reacts; it will show in the measured curve.
* If SNTP is blocked on the lab network, the ESP32 takes its time from the first signed heartbeat.
  Until then it rejects every command except a heartbeat ("no clock").
* The smart plug's self-restore (`Delay` inside `Backlog`) must be checked once during calibration;
  if it fails, use relay R6 for group 3.
