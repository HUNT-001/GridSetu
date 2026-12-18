# Reality check: do our baseline outage hours look like measured ones?

A juror may say the outage numbers are synthetic. This note puts them next to the only measured Tamil Nadu figures
we could get without a login. It is a plausibility check, not a calibration. The simulator was not tuned to these
numbers.

## Measured (CAG with Prayas, ESMI monitors, May to December 2018)

Twelve residential locations in Cuddalore, Thiruvallur and Chennai. Hours of power cuts over the eight months,
district averages, as published by CAG: Cuddalore 127 h, Thiruvallur 99 h, Chennai 62 h. Cuts shorter than one hour
count as short and longer as long. The page gives no duration per cut and no time-of-day pattern.

## Side by side

| Per household, per year | Hours |
|---|---|
| Measured, annualised x 12/8: Chennai | 93 |
| Measured, annualised: Thiruvallur | 149 |
| Measured, annualised: Cuddalore | 191 |
| Simulator baseline, 3 stress weeks a year (`stress_freq.3.baseline.saidi_h_per_year`) | 170 |
| Simulator baseline, 6 stress weeks a year | 184 |
| Simulator baseline, the 12 headline months (`reliability.baseline.saidi_h_per_year`) | 200 |

The simulator's baseline is the same order as what was measured and sits at the upper end of the range. It is not
an outlier, and it is closer to the semi-rural district than to Chennai.

## What this does and does not show

- The measured hours include every cause: faults, maintenance, storms and shedding. GridSetu acts only on the part
  caused by an overloaded transformer and the DISCOM's rotation. We do not know that share for these locations.
- So **do not** say "GridSetu removes 200 hours of outage a year". Say "in the simulated stress weeks, where the
  transformer is overloaded, hours without supply fall from X to Y; measured outage hours in Tamil Nadu are of the
  same order, but only the overload-driven part is addressed".
- Weak points of the comparison: 12 locations, eight months, 2018, annualised crudely (the period includes the
  northeast monsoon), and the monitors measure supply at the home, not feeder-level shedding.

## What would make it a real calibration

ESMI's minute-by-minute data is downloadable from watchyourpower.org, but it needs a free login, which has to be
created by a team member and not by us. With it: outage count and duration per location, the share of cuts longer
than one hour, and the time of day. That would let us check the evening share of cuts against the 17:00 to 23:00
window the simulator reports, and fit the rotation durations. Estimated 2 days once the file is in hand. Prayas
describes the initiative in the past tense, so confirm the data is still available before planning on it.

## Sources

- CAG, Power Supply Quality in Select Districts of Tamil Nadu: A Report Card (Jan to Mar 2019): https://www.cag.org.in/newsletters/public-newsense/power-supply-quality-select-districts-tamil-nadu-report-card
- CAG, Electricity Supply Monitoring Initiative (Chennai, Cuddalore, Kanchipuram, Thiruvallur): https://www.cag.org.in/project/electricity-supply-monitoring-initiative
- Prayas ESMI data portal (login needed for minute-wise download): https://watchyourpower.org/index.php
