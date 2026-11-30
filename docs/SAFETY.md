# Safety: lineworkers, earthing and the battery

How GridSetu keeps line crews, residents and the battery site safe. Results come from the
islanding model (`matlab/islanding/run_islanding.m`) and the fault study
(`python -m gridsetu fault-study`). This is a design basis for a pilot, not a certified
protection or earthing design; a licensed electrical contractor and the DISCOM's protection
engineer must sign off the final design.

## 1. Lineworker safety: the battery never energises a dead line

The danger: when the DISCOM switches a feeder off to work on it, a battery that keeps feeding the
street circuits could backfeed through the transformer to 11 kV and kill a line crew who believe
the line is dead.

How GridSetu prevents it:

| Measure | What it does | Result in the model |
|---|---|---|
| Dedicated critical-load circuit | The battery feeds only the clinic, school, pump and street-light circuit, never the street circuits or the transformer | Homes and the transformer are dead in the island |
| Static transfer switch at the head of that circuit | Opens as soon as the grid is lost | Battery tied to the dead feeder for **4 ms** (grid-forming design) or **100 ms** (grid-following design), far inside the 2 s within which an inverter must cease to energise an unintentional island (IEEE 1547 / 1547.1 test) |
| Dead-line closing blocked | The tie closes only when grid voltage is present, within 5% and in phase | **Never closed onto a dead feeder** in the model |
| Interlock with the DISCOM | The switch's open/closed state goes to the DISCOM's ADMS with the Reliability Reserve; a crew's permit-to-work can lock the switch open | Design requirement |
| Signed commands only | A command to close the switch or dispatch the battery must carry a valid signature (see the security section of the README) | 0 of 1,250 forged, replayed or stale commands accepted |

**Reconnection transient.** When the grid returns, the island resynchronises and the tie closes
at 5.4° and 0.094 pu voltage difference. Across the transformer impedance alone (4.5% on 315 kVA)
that drives up to 6.6 times the inverter's rated current for the first cycles; switch and cable
impedance would reduce it. Two consequences for the design: the static switch's surge rating must
cover it, and tightening the closing window (for example to 3°) would roughly halve it.

## 2. Earthing

The DISCOM's LV network is TN-C-S: the transformer star point is earthed at the substation and
the combined neutral-earth (the aerial bunched cable's messenger) is re-earthed along the line.

| Design point | Why |
|---|---|
| **Neutral never switched** (3-pole static switch; the critical circuit's neutral stays connected to the transformer star point) | The system neutral must stay connected to its earth reference at all times. Switching it upstream of an inverter-fed island cuts the earth-fault return path, lets the neutral float and can leave one phase near earth potential (Eaton, 3- and 4-pole switching white paper) |
| **Battery yard earth electrode**, bonded to the neutral-earth at the yard | A local, low-impedance path for faults at the battery and inverter; keeps touch voltages low at the yard fence |
| **RCDs (300 mA) on each critical-circuit leg** | In the island the inverter gives only 153 A into a fault (fault study), too little for overcurrent protection to be relied on for earth faults. A residual current device trips on 0.3 A of leakage, whatever the source |
| **Inverter undervoltage stop** (below 0.5 pu for 0.5 s with no breaker open) | A fault that no device clears is never fed indefinitely (ASSUMPTION for the setting) |
| **Earth resistance tested yearly** with the battery capacity test | In the maintenance schedule (docs/OWNERSHIP.md) |

## 3. Battery fire safety

A lithium-ion battery fire cannot be modelled here. What we can do is specify what the battery
container must meet, and rely on that.

**India.** The CEA's 2026 amendment to the Measures relating to Safety and Electric Supply
Regulations adds a battery energy storage chapter, in force from 1 April 2027. Its detailed
chapter applies to systems above 650 V; systems at or below that level, like GridSetu's 415 V
battery, must meet the relevant standards, and the CEA is to publish the list. What the chapter
requires is still the right checklist:

- design that stays safe after two independent failures;
- a battery management system that monitors cell voltage, temperature and current, raises
  alarms and shuts down automatically (overcharge, deep discharge, short circuit, temperature);
- smoke, gas, heat and flame detection and automatic fire suppression in the container;
- explosion protection (forced ventilation, pressure relief), and shutdown if cooling fails;
- minimum distances to buildings, set by battery chemistry;
- fencing of at least 1.8 m, CCTV and alarms; accessible emergency stops;
- an independent fire-safety audit, and fire crews trained on battery risks.

**International standards commonly specified for battery containers** (to be confirmed against
the CEA list when it is published): IEC 62619 (safety of industrial lithium cells and batteries),
IEC 62933-5-2 (safety of grid-connected battery systems), UL 9540A (thermal-runaway propagation
test) and NFPA 855 (installation of stationary storage).

**Chemistry.** We assume lithium iron phosphate (LFP), the usual choice for stationary storage
because it is harder to drive into thermal runaway than nickel-based chemistries.

**Siting.** The container sits in the transformer yard, inside the yard fence, away from the
clinic and the school, with road access for a fire tender.

## Sources

- CEA (Measures relating to Safety and Electric Supply) Amendment Regulations, 2026: battery
  energy storage chapter (Energetica India, 14 April 2026; Mercom)
- Eaton, *3- and 4-pole switching* white paper (neutral switching and earth faults)
- OSTI 1640766 (IEEE 1547.1 unintentional islanding test: cease to energise within 2 s)
- Schneider ComPacT NSX MicroLogic 2.2 user guide (trip settings, used in the fault study)
