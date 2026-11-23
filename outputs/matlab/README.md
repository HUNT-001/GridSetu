# Feeder F07 profiles for the MATLAB model

Written by `python -m gridsetu export-matlab`. One file per week (`stress`, `representative`) and
scenario (`baseline`, `gridsetu`), 15-minute steps, one row per bus per step.

| Column | Meaning |
|---|---|
| `timestamp` | Step start, `YYYY-MM-DD HH:MM` (simulated week) |
| `bus_id` | 0 = transformer LV busbar; 1-21 = home buses (see `matlab/f07_buses.csv`) |
| `p_kw` | Load served at the bus (homes, micro-enterprises, critical loads, rebound) |
| `pv_kw` | Solar used at the bus (rooftop on home buses, community plant on bus 0) |
| `battery_kw` | GridSetu battery at bus 0: + discharging, - charging (0 in the baseline) |
| `energized` | 1 = feeder on the grid; 0 = tripped (rotation, SPS or overload). With 0, only the Tier-1 loads may be served, by the battery as an island |

Power balance at every step: sum over buses of `p_kw - pv_kw - battery_kw` equals the feeder
import of the Python model (checked when the files are written, and by the test suite).

Layout: three radial circuits of 600 m (A: buses 1-7, B: 8-14, C: 15-21), 20 homes per bus;
home i is on bus 1 + floor(i/20). Clinic on bus 4, school on bus 11, water pump on bus 21;
core street lighting split evenly over buses 1-21; 35 micro-enterprises spread evenly;
rooftop solar split by homes per bus. Line impedances belong to the MATLAB model.
