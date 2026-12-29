# GridSetu bench: hardware-in-the-loop demonstrator

> **As built and measured (29 Dec 2026): see [`bench_final/`](bench_final/README.md).** The bench that ran
> the measured evenings is a standalone ESP32-S3 with a Raspberry Pi 5 dashboard, 8 lamps (24 to 100 W) and
> the clinic lamp on the lab UPS. This page documents the earlier lab-laptop design (MQTT, signed commands).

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
| `src/gridsetu/bench/` | Controller, dispatch policy (uses the simulator's `FairnessLedger`; `tests/test_bench_parity.py` checks its constants, reserve floor and rotation rules against the simulator), mock ADMS, attacker, emulated device, calibration, analysis, lab dashboard |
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

## Bring-up with only the ESP32 (no mains, no relays, no lamps)

Tests Wi-Fi, the broker, signed commands, the watchdog and the override button before the panel exists.

1. Keys, `secrets.h` and firmware upload: steps 2 and 3 of the run procedure below.
2. Broker on the laptop: `mosquitto -c hardware/mosquitto_bench.conf -v`. Mosquitto 2.x without this file refuses the ESP32.
3. `python -m gridsetu.bench.run --scenario failsafe --dashboard`, then `python -m gridsetu.bench.run --dashboard`.
   Pressing B1 = touching GPIO 22 to GND.

Without meters the power reads -1. The board LED blinks in the safe state and is steady while the controller is in charge.
**These run folders carry the bench label but measured nothing: delete them, never analyse or export them.**

The PZEM meters answer only while their mains terminals are live. Before the panel is wired, set their addresses one at a
time with `firmware/pzem_address` (M1 = 0x01, M2 = 0x02, M3 = 0x03), at the lab with the supervisor present.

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
9. **Grid loss:** scope CH1 on TP1, CH2 on TP2 (isolated/differential probes), then
   `python -m gridsetu.bench.run --scenario island --cal hardware/runs/calibration.json`.
   R1+R2 open at 20 s and close at 40 s. Read the transfer gap on TP2 and the voltage on TP1/TP3.
10. **Prediction (before the measured runs):** `python -m gridsetu.bench.run --device fake --mode gridsetu --cal hardware/runs/calibration.json`.
   This emulated run, made with the same calibration file, is the prediction the bench is checked against (H10).
11. Repeat 6–7 three times, then 8 and 9 once each.
12. **Results:** `python -m gridsetu.bench.analyze --gridsetu G1 G2 G3 --baseline B1 B2 B3 --failsafe F --island I --predicted P`
   → `outputs/hardware/bench_results.json` and `bench_evening.png`. Repeats are reported as median, min and max,
   every automatic check must pass in every repeat, and never the best run alone. Then `python -m gridsetu numbers`
   puts the measured figures into `outputs/numbers.json` as `hardware.*`, labelled measured.

## The Bench page (jury view)

The main dashboard has a **Hardware bench** page (`/bench`) with live watts from M1/M2, the virtual battery, an event
timeline (DISCOM calls, blocked attacks, relief, pauses, trips, overrides) and the no-coordination run and the
emulated prediction drawn behind the measurement.

- **Live:** start a run with `--dashboard`, open the main dashboard on the same laptop and press Live. It reads
  `http://127.0.0.1:8765/run.json`, so it never leaves this computer.
- **Replay:** `python -m gridsetu.bench.replay export --gridsetu <run> --baseline <run> [--predicted <emulated run>]`
  writes `web/public/bench/*.json`; rebuild the dashboard and the recorded run plays back with the same page.
  This is the backup if the final round does not allow live hardware.
- The banner follows the run's label: amber "EMULATED DEVICE, NOT MEASURED" for rehearsals, green "MEASURED, BENCH
  SCALE 1:1000" only for a real bench run. The shipped sample files are emulated rehearsals; replace them with the
  measured runs after lab day and delete the emulated ones from the public build.

## Mains voltage and the 300 W limit

Lamp power goes as V^1.55, so a 3% rise in mains volts is about 4.7% more watts, and the target (291 W) sits only
3% under the breaker emulation (300 W). Three guards, all cheap:

1. `calibrate` records the mains voltage (`v_cal`). Calibrate in the same hour as the run, on the same circuit.
2. `python -m gridsetu.bench.headroom --cal hardware/runs/calibration.json` computes, at -5%, 0 and +5% volts,
   whether the three groups and the battery can still bring the 340 W peak under target. It must print HEADROOM OK.
3. During the run the controller logs one `voltage_drift` event when the mains is more than 3% off `v_cal`; it shows
   as an amber event on the Bench page and `analyze` reports the run's minimum and maximum volts. A drifted run is
   still valid, because the controller is closed loop and escalates within a second, but say so when quoting it.

## Relay contacts: R1–R6 on NC

R1–R6 (feeder breaker, battery transfer, household groups) are wired on their **NC** contacts and the firmware
(`RELAY_NC_MASK = 0x3F`) energises a coil to *open* those circuits. If the ESP32 resets, crashes or loses its
USB power, every coil drops and the bench stays fed: feeder on, critical load on the grid, every home on. R7 and
R8 (the evening profile steps) stay on NO. If the panel is ever wired on NO instead, set `RELAY_NC_MASK = 0x00`;
the mask and the panel must match. Check it once before calibration: unplug the ESP32 with mains on, and every lamp must stay lit.

## What the bench must show (pass criteria)

| | Check | Pass if |
|---|---|---|
Numbered as on the hardware page. `analyze` fills in everything except H4 and H9, which are read
from the scope and the lab wattmeter and written into the results by hand.

| | Check | Pass if |
|---|---|---|
| H1 | Reserve call met | M1 at or under the call target for ≥ 90 % of each call (after 2 s to settle) |
| H2 | Overload prevented | Baseline trips ≥ 1; GridSetu 0, highest 30 s mean of M1 ≤ 300 W |
| H3 | Critical load kept | M2 never below 80 % of L8 in the evening or during grid loss; scope gap on TP2 ≤ 20 ms |
| H4 | No back-feed | TP1 and TP3 under 5 V while R1+R2 are open (scope or meter) |
| H5 | Fail-safe | Safe state ≤ 5 s after the last heartbeat (+1.5 s meter and telemetry slack) |
| H6 | Signed commands | 7 of 7 attack messages rejected; no legitimate command rejected |
| H7 | Fairness | No group paused two intervals running; B1 override honoured |
| — | Call-to-relief time | Reported from ESP32 timestamps (resolution about 1 s, set by the PZEM update rate) |
| H9 | Meter check | M1 within 2 % of the lab wattmeter, or corrected |

## Known limits (say them before a juror does)

- The bench and the simulator share the rotation ledger, the target, the limits and the 2-hour reserve floor, and the
  parity tests keep them equal. The battery *schedule* is not shared: the simulator plans it with an optimiser over a
  forecast, the bench uses a threshold rule. Say "same fairness and reserve rules", not "same code".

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
