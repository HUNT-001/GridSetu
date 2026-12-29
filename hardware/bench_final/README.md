# GridSetu bench, as built and measured (29 December 2026)

The pilot feeder F07 rebuilt at **1:1000 power**: 1 W on the bench is 1 kW on the street.
An ESP32-S3 runs the evening on its own, switching real lamps through eight relays and reading
three energy meters; a Raspberry Pi 5 shows the dashboard. Every safety rule (breaker, watchdog,
E-stop latch) lives on the ESP32: unplug the Pi and the bench keeps running safely.

> **Labels.** Bench readings are **MEASURED, BENCH SCALE 1:1000**. Solar is **EMULATED**, the battery's
> charge is **VIRTUAL** (lamp L3 stands in for the grid power the battery replaces), and DISCOM calls
> come from a **MOCK** control room. No real DISCOM, ADMS or utility system is connected.

![The bench, lamps labelled](evidence/bench_labelled.jpg)

## What is on the panel

| Lamp | Rating (written on the bulb) | Relay | Role |
|---|---|---|---|
| L1 | 100 W incandescent | R1 + R2 (feeder) | homes' base load, always on |
| L2 | 60 W incandescent | R1 + R2 (feeder) | homes' base load, always on |
| L3 | 40 W incandescent | R7 | battery stand-in: **off = the virtual battery is supplying** |
| L4 | 60 W incandescent | R8 | evening load (the peak) |
| L5 | 24 W LED | R4 | household group G1 |
| L6 | 24 W LED | R5 | household group G2 |
| L7 | 30 W LED | R6 | household group G3 |
| L8 | 30 W LED | lab UPS socket | clinic, school and pump: its own supply, never switched |

R3 is a spare relay with nothing connected.

| Part | Detail |
|---|---|
| Controller | ESP32-S3 Dev Module, 8-channel relay board (active low) |
| Meters | 3 × PZEM-004T v3 with CT rings: M1 = 0x01 feeder, M2 = 0x02 critical load, M3 = 0x03 household groups. One Modbus bus on GPIO 40/41, 1N5819 diodes, 4.7 kΩ pull-up |
| Buttons | B1, B2, B3 (resident override for G1, G2, G3) on GPIO 1, 2, 42 |
| Protection | MCB C6, RCCB 30 mA, mushroom-head E-stop (latching: loads never restart by themselves) |
| Dashboard | Raspberry Pi 5, Flask, USB serial at 115200, kiosk screen |

## Circuit, as built

Drawn from the checked wire list (`wiring/wirekeys.json`): 84 wires, each drawn once; the script
`wiring/draw_circuit.py` fails if any wire is missing or drawn twice. R3 is a spare relay (wires W40–W42
of the earlier design are not fitted).

![Power circuit, 230 V](wiring/power_circuit.png)

![Low-voltage circuit](wiring/low_voltage_circuit.png)

Full size: [power circuit](wiring/power_circuit.svg) · [low voltage](wiring/low_voltage_circuit.svg) ·
[both, with notes](wiring/GridSetu_complete_circuit.html) (download and open in a browser).

Limit 300 W (the 300 kW transformer), target 291 W. Measured: idle evening about 267 W,
evening peak about 325 W, critical lamp L8 about 28 W.

## The cases, photographed with the dashboard at the same moment

![Four cases: bench photo above, dashboard below](evidence/four_cases_photo_and_dashboard.jpg)

From left: **without GridSetu** the evening load pushes the feeder over 300 W and the breaker opens
(1 trip, peak 324.7 W); **with GridSetu**, the same evening,, one household group (G3) pauses instead
(0 trips); **controller stopped** on purpose, the ESP32 watchdog puts every home back on; **grid lost**,
homes dark, the clinic lamp L8 stays on at 28 W.

Every step of every run, with the lamp-by-lamp check (each photo's 8 lamps against the dashboard
lamp panel):

| Demo run (1 s = 4 simulated min, about 80 s) | Full runs (1 s = 1 simulated min, measured results) |
|---|---|
| [A1 Baseline evening](evidence/case_A1_Baseline.jpg) | [B1 Idle and a breaker trip](evidence/case_B1_Idle_and_Trip.jpg) |
| [A2 GridSetu: battery, fair pauses, DISCOM calls, B1 override](evidence/case_A2_GridSetu.jpg) | [B2 Baseline](evidence/case_B2_Baseline.jpg) |
| [A3 Fail-safe](evidence/case_A3_Failsafe.jpg) | [B3 GridSetu](evidence/case_B3_GridSetu.jpg) |
| [A4 Grid loss](evidence/case_A4_Grid_Loss.jpg) | [B4 Fail-safe](evidence/case_B4_Failsafe.jpg) |
| [A5 E-stop latch](evidence/case_A5_E-Stop.jpg) | [B5 Grid loss](evidence/case_B5_Grid_Loss.jpg) |

## Measured on the bench

| | Without GridSetu | With GridSetu |
|---|---|---|
| Breaker trips, same evening | 1 | **0** |
| Fairness violations (a group paused twice running) | | **0** |
| DISCOM call-1 (MOCK, 30 W) | | accepted in full, relief 1.95 s after the call (full run) |
| Controller stopped | | SAFE MODE: every home back on |
| Grid lost / E-stop pressed | | clinic lamp L8 kept on, about 28 W |

One grid-loss screen shows "highest 309461600 W": a single corrupt meter reply during the
supply cut. The firmware now rejects any reading outside 0 to 1500 W and keeps the last good value.

## Files

| Path | What it is |
|---|---|
| `firmware/gridsetu_pi_bench/gridsetu_pi_bench.ino` | The bench firmware: whole evening on the ESP32, relays, meters, breaker emulation, fair rotation, battery step, overrides, 5 s watchdog, E-stop latch, calibration, DEMO and FULL timing |
| `pi_dashboard/` | Raspberry Pi 5 dashboard (`app.py`, `static/index.html`), `install.sh`, setup guide |
| `tools/pzem_doctor/pzem_doctor.ino` | Meter check and address setting (M1/M2/M3) |
| `evidence/` | Bench photos and one storyboard per case |
| `wiring/` | Circuit diagrams as built (PNG, SVG, HTML), the wire list and the script that draws them |

## Run it

1. Arduino IDE, board **ESP32S3 Dev Module**, USB CDC on boot enabled; upload the firmware.
   Serial monitor at 115200, type `h` for the command list.
2. `t` relay test, `m` meter check, `c` calibrate the lamps (measured watts are kept in flash).
3. `d` runs every case back to back in about 80 s (for the video). `b`, `g`, `f`, `i` run the
   baseline, GridSetu, fail-safe and grid-loss evenings at full timing (9 minutes each).
4. On the Pi: `bash install.sh`, then open the dashboard (it starts on boot in kiosk mode).

## Known limits

- A bench at 1:1000 shows control logic, timing and safety on real switching and real meters. Feeder
  voltage, losses and protection coordination are in the simulator and the network studies.
- The battery's state of charge is virtual; the lab UPS carries L8, but it is not the 200 kWh pack.
- The meters update about once a second, so relief times are good to about 1 s.
- Signed commands (HMAC-SHA256) are implemented and tested in software (`src/gridsetu/security.py`,
  the earlier networked firmware in `../firmware/gridsetu_edge/`); this standalone bench takes
  commands over USB from the Pi only.
- The earlier lab-laptop design (MQTT, signed commands, 9 lamps) is documented in `../README.md`.
