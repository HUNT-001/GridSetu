# Changelog

## Unreleased: safety, security, 2047 solar, sharing, privacy (November 2026)

### Added
- Lineworker safety and reconnection metrics in the islanding model: battery tied to the dead feeder 4 ms (grid-forming) or 100 ms; never closes onto a dead feeder; reclosing at 5.4 deg drives up to 6.6 x inverter current (upper bound). Summary committed to `outputs/islanding/`.
- `docs/SAFETY.md`: lineworker safety, earthing (neutral never switched, battery-yard electrode, 300 mA RCDs), battery fire safety (CEA 2026 BESS amendment; IEC 62619, IEC 62933-5-2, UL 9540A, NFPA 855).
- Signed control commands (`src/gridsetu/security.py`, `POST /api/v1/edge/command`, `python -m gridsetu security-check`): HMAC-SHA256 with timestamp, sequence and nonce; 5,000 legitimate accepted, 0 of 1,250 attacks accepted.
- `python -m gridsetu futures`: rooftop solar at 1x, 2x, 3x and 10x; battery ageing (98.4% of the benefit kept over ten years); second-life battery break-even.
- `python -m gridsetu p2p`: peer-to-peer sharing ledger for rooftop solar, settled through the DISCOM bill.
- Phase-unbalance sensitivity in the LV study (`outputs/lv/sensitivity_unbalance.json`).
- `docs/PRIVACY.md` (DPDP Act 2023 and Rules 2025), `docs/SERVICE_BLUEPRINT.md` (design artefact).
- Ownership: the critical-load island's equipment (Rs 12.0 lakh); as a grant the DISCOM cost stays Rs 8.92/kWh, inside the fee Rs 11.86/kWh; unmaintained battery Rs 9.06/kWh.
- README: Power-system studies rows 12 to 22, design artefacts, new sections.

### Changed
- Feeder day-ahead plan: a penalised slack for rooftop reverse flow beyond the export limit, so very high rooftop solar no longer makes the plan infeasible. Existing results are unchanged (reproduce check).

## Unreleased: realistic LV network, fault study (November 2026)

### Changed
- LV feeder reconductored to 3x95 mm2 LT aerial bunched cable (MSEDCL specification, IS 14255; CEA guidelines recommend ABC for congested, theft-prone lanes). The earlier bare ACSR Rabbit layout, which put voltage outside limits in 93% to over 99% of steps, is kept as a sensitivity (`outputs/lv/sensitivity_bare_rabbit.json`). Stress week: losses about 6%; storage split across the circuits cuts losses about 4% and voltage violations 42%; peak transformer loading 1.26 -> 1.10 pu. MATLAB and Python still agree to 5e-9.
- Ownership: losses avoided now worth Rs 0.19 lakh a year (was 0.43), so the DISCOM's net cost is Rs 8.92 per kWh of outage avoided (was 8.45).
- Line-model check redone for the cable: charging current at most 24 mA, Ferranti rise about 2.5e-6 pu.

### Added
- `python -m gridsetu fault-study` (`src/gridsetu/faults.py`, `tests/test_faults.py`): IEC 60909-0 fault currents in grid and island mode, breaker pickups (MicroLogic 2.2 ranges), fault location from meter voltages. Grid 9.4 kA at the transformer to 365 A at the tail; island 153 A; the pump leg needs a soft starter for island faults to clear; faulted bus found in 99.1% of trials. Added to `scripts/reproduce.sh` and the number registry.
- README: Power-system studies rows 3, 4, 5 updated and row 11 (faults) added; new section "Faults: grid mode against island mode".

## Unreleased: dashboard screenshots retaken (November 2026)

### Changed
- Every README screenshot and both feeder animations retaken from the current run (1,090 fitted homes): control room (dark, light, phone), city and market, pilot feeder, city map, households, protection, architecture, scenario lab, copilot what-if, live ticker.
- The one-day chart now also plots what the feeder draws from the grid (demand minus solar). With the fitted homes gross demand peaks mid-morning, but rooftop solar covers it; the draw from the grid peaks in the evening window (337 kW on the chart day).
- Figures in `numbers.json` round halves up (2.25 h is 2.3 h), as the dashboard does, so the README and the dashboard show the same value. Whole-feeder outage with GridSetu now reads 2.3 h (−87%).

## Unreleased: fast-transfer islanding, recalibrated forecast band, ownership model (November 2026)

### Added
- `python -m gridsetu ownership` and `docs/OWNERSHIP.md`: who owns, runs and pays for one feeder. Recommended model: the DISCOM buys reliability as a service from a local operator (availability fee ₹6.73 lakh a year); smart plugs as a one-off grant (₹16.4 lakh); homes pay nothing extra. The DISCOM gets back a deferred transformer upgrade (₹1.90 lakh a year) and lower losses (₹0.43 lakh a year): net ₹4.40 lakh, ₹8.45 per kWh of outage avoided. Roles, maintenance schedule, training, money flow, open questions. Every input tagged SOURCED or ASSUMED; checked by `tests/test_ownership.py` and `scripts/reproduce.sh`.
- Islanding variant 2: an inverter that is always grid-forming plus a static transfer switch (sense + transfer 4 ms, ABB data sheet). The critical bus is below 0.7 pu for 12 ms and below 0.9 pu for 23 ms, within the ITIC curve; variant 1 (grid-following, 100 ms) is not. `run_islanding` runs all three variants and reports the ITIC check.

### Changed
- Forecast band: cross-conformal calibration over all 8 history weeks (4 folds) instead of the 2 newest, final models fitted on all weeks, and a daily adaptive update from the previous day's misses (adaptive conformal inference). On 6 held-out weeks q10–q90 coverage rose from about 75% to about 80%.

### Results after the full regeneration
- Stress-week forecast coverage 72% → 78% (nominal 80%), median error 4.7% → 4.4%; real-weather backtest 73.6% → 79.2%.
- Monthly evening unserved energy 2,223 → 574 kWh (was 577); home-hours dark 18,167 → 2,483; break-even ₹21.7 per kWh (was ₹21.8). Critical loads, overload trips and feeder outage unchanged.
- DISCOM calls bounded by the offer: 53 of 60 met (was 52); 90% call confidence held 90.8% of the time over 153 forecasts (was 89.7%).

## Unreleased: Simulink islanding model (November 2026)

### Added
- `matlab/islanding/`: the critical bus through a feeder trip at 0.1 ms steps. Island detection (40 ms), tie opening (60 ms), grid-forming droop control with secondary frequency restoration, a direct-on-line pump start in the island, and synchronised reconnection to a grid that returns 115° out of phase.
- The Simulink model is generated by `build_islanding_model.m` (a MATLAB Function block calling `islanding_step.m`, a Unit Delay for the 16 states, scopes). `run_islanding` runs GridSetu and the baseline, checks Simulink against the plain-loop reference, and writes a summary and a figure. Also runs in Octave without Simulink.

### Found
- The transfer leaves the critical bus at 0.55 pu for 100 ms: fine for lights, fans and the pump, outside ITIC for sensitive electronics. The clinic needs a small UPS, or the inverter should stay grid-forming while connected.

## Unreleased: household model fitted to measured Indian homes (November 2026)

### Changed
- Households now follow Prayas eMARC (`household_model.source: emarc`): the measured average day, a per-home time shift and lognormal size, and random appliance bursts. Fitted to Aug–Oct: 4.9 kWh a day (measured 4.6), evening 0.22 kW (0.21), coincidence 0.30 (0.35).
- The 340 kW target is anchored at the evening peak (`target_peak_window: evening`), so feeder F07 now has 1,090 homes. The first model stays available as `source: legacy` (420 homes).
- Other feeders, the MATLAB export (homes spread over the 21 buses), the business case and the dashboard's house grid follow the home count.
- Fairness Gini is computed over homes that had Tier-3 load to pause (841 of 1,090); the all-homes figure is also reported. 1 test (72).
- Business case costs a smart plug for every home, because every home in the model has some Tier-3 load.

### Results on the fitted homes (all regenerated)
- Monthly evening unserved energy 2,223 → 577 kWh (−74%; was −82%); critical-load outage 0 h; overload trips 13 → 0; home-hours dark 18,167 → 2,484.
- DISCOM calls bounded by the offer: 52 of 60 met, call confidence 90% stated, 89.7% observed. Calls as today: 0 of 60 met in full.
- Fleet, stress week, full adoption: home-hours dark −44% (was −75%). Lifeline frees less power from real homes.
- Business case: ₹9.0 lakh a year (₹69 per home per month); break-even ₹21.8 per kWh.
- Forecast q10–q90 coverage fell to 72% (nominal 80%) on the spikier homes.

## Unreleased: households against real Indian data (November 2026)

### Added
- `data/real/emarc_mainline_summary.json`: a summary of Prayas eMARC smart-meter data (116 homes, 2018–20, CC0), from 6.1 million readings, with checks.
- `python -m gridsetu household-check [--sensitivity]`: our homes against measured homes and the Tamil Nadu average; the same feeder demand over 420, 720 and 1,030 homes. Chart, README section, data card, Q&A; 2 tests (71).

### Found
- Our synthetic homes use 8.6 kWh a day (measured 4.6; TN average 3.5) and are far too coincident (0.85 vs 0.35). Feeder-level results hold with more, lighter homes; lifeline helps less.

## Unreleased: business case (November 2026)

### Added
- `python -m gridsetu economics`: a year of the pilot feeder priced with real IEX prices. Costs come from the 2025 Indian battery benchmark tariff (×2 for small scale), smart plugs, and controller and comms. It reports the break-even value of an avoided kWh of outage (₹21.8) and a sensitivity on four assumptions. Results and 2 charts in `outputs/economics/`; README section "What it costs, and when it pays"; figures in `numbers.json`; checked by `reproduce.sh`.
- Data card: business-case inputs with sources. Q&A: money questions.
- 2 tests (69 in total).

### Fixed
- README test counts (badge said 59, table 63).

## Unreleased: lifeline mode and the second confidence (November 2026)

### Added
- **Lifeline mode** (`pilot_feeder.lifeline`, on): when a DISCOM request exceeds battery and flexible load, every home's smart meter is capped at a common limit (at least 200 W) instead of the feeder being switched off. New metrics: dark and lifeline home-hours.
- The Reliability Reserve publishes a firm **call capacity** and a **call confidence**; `calibrate` scores it. `calibrate --bounded-calls` runs the ADMS dispatch case where calls are bounded by the day-ahead offer (`outputs/calibration_bounded/`).
- Dashboard: lifeline state and dimly lit lifeline homes.
- 4 tests (67 in total).

### Changed (headline figures)
- GridSetu evening unserved energy 529 → 484 kWh/month (−82%); whole-feeder outage 2.8 → 0.5 h/month; home-hours without supply 5,740 (baseline) → 291.
- DISCOM call evenings met: 0 → 20 of 60 (calls as today); 58 of 60 with calls bounded by the offer.
- 20-feeder fleet, stress week, full adoption: home-hours dark −75% (was −26%).
- MATLAB low-voltage results re-run on the new loads (GridSetu losses 2,215 → 2,226 kWh; agreement with the Python twin 5e-9).

### Fixed
- An accepted DISCOM cap outside the rotation group could be missed with no consequence; lifeline now meets it or the shortfall is visible.
- Missed calls are recorded at their full size.
- The README results chart is now the generated one (`outputs/charts/slide8_baseline_vs_proposed.png`), not a static copy.

## Unreleased: real weather and prices (November 2026)

### Added
- `data/real/`: NASA POWER hourly weather for Coimbatore (20 Jul to 21 Sep 2025) and IEX day-ahead 15-minute prices (14–20 Sep 2025), each checked against totals published by its source.
- `docs/DATA_CARD.md`: every input labelled REAL, DERIVED, SOURCED or SYNTHETIC, with sources and checks.
- `simulation.weather_source: nasa_power` and `exchange_price.source: iex` in `config/city.yaml` (defaults unchanged: synthetic).
- `python -m gridsetu real-data`: price check, weather check, forecast backtest on real weather and the stress week on real inputs. Results and 3 charts in `outputs/real_data/`; figures in `numbers.json`; README section "Checked against real weather and real prices".
- 4 tests (63 in total). `scripts/reproduce.sh` now also checks `outputs/real_data/real_data.json`.

### Found
- Real evening prices reached the ₹10/kWh ceiling on 6 of 7 days; our curve stops at ₹9.8. Real midday prices averaged ₹1.17/kWh against our ₹2.6.
- Real monsoon sunshine averaged 4.13 kWh/m²/day over 63 days against 5.15 in our synthetic weather.
- Forecast coverage on real weather is 79.2% (84.8% on synthetic weather).
- On the real stress week GridSetu's evening unserved energy is 408 kWh (617 kWh on the synthetic week, which is harsher).

## Unreleased: MATLAB low-voltage model (November 2026)

### Added
- `matlab/`: low-voltage model of feeder F07 (`run_f07.m`, `bfs_loadflow.m`, `dt_thermal.m`, `make_figures.m`, `test_bfs.m`), with all parameters and their sources in `f07_params.json`. Results in `matlab/results/`.
- `python -m gridsetu lv-study`: the Python twin (`lvnetwork.py`) and the six deck charts (`outputs/lv/charts/`).
- Low-voltage figures in `numbers.json` and a README results section.
- 5 tests: hand-calculated load flow, thermal steady state, energy balance, voltage profile, and step-by-step agreement with the MATLAB results (59 in total).

### Found
- A battery at the transformer bus cuts the transformer's peak loading (1.37 → 1.19 pu) but not line losses or voltage drop; splitting the storage across the circuits cuts technical losses about 7%. Voltage is outside ±6% on the assumed network in every case.

## Unreleased: trust, calibration and the MATLAB bridge (November 2026)

### Added
- `outputs/numbers.json`, generated by `python -m gridsetu numbers`: every headline figure with its value, unit, quoted text and source path, plus the run's git commit and library versions. `--check FILE...` fails if a document quotes a figure that no longer matches.
- `python -m gridsetu calibrate --seeds 30`: checks all 1,260 published reserve confidences (30 seeds × 2 weeks × 3 stages) against what happened, scoring own peak, DISCOM call and end to end separately, with Brier scores. Writes `outputs/calibration/`. README section "Does the Reliability Reserve keep its word?".
- `python -m gridsetu export-matlab`: per-bus load profiles of feeder F07 (21 buses, 3 circuits) for the MATLAB low-voltage model, with a balance test. Files in `outputs/matlab/`.
- `requirements-lock.txt` (exact versions) and `scripts/reproduce.sh`, which re-runs the full study and fails if any committed value changes.
- GitHub Actions CI: tests, README figure check and full reproduction on every push and pull request.
- `AI_USAGE.md`, `docs/TEAM_BRIEF.md`, `docs/QA_BANK.md`.
- 9 tests for the registry, calibration scoring and the MATLAB export (54 in total).

### Changed
- `outputs/` regenerated under the pinned versions. Absolute figures moved slightly (GridSetu evening unserved energy 546 → 529 kWh; baseline critical-load outage 13.6 → 13.7 h; GridSetu whole-feeder outage 2.9 → 2.8 h). Every percentage change is unchanged.

### Fixed
- README: a baseline seed-range typo, now checked automatically.
- README: "no home twice in a row" now states the exception the code already logs (4 intervals in the stress week).

### Found
- The published confidence covers only the feeder's own evening peak, which held on all 1,260 forecasts. On all 60 evenings with a DISCOM call, the request was 1.2 to 4.3 times the published reserve and was not met. Stated in the README results and limitations.
- `feeder.py`: outside the rotation group a feeder accepts any DISCOM cap, even one it can't meet, and the unmet part has no consequence. To be fixed with the two-confidence reserve.
