# Reality check: do our baseline outage hours look like measured ones?

A juror may say the outage numbers are synthetic. This note puts them next to published measured Tamil Nadu figures. It is a plausibility check, not a calibration. The simulator was not tuned to these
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

| Full-year study, main case (`full_year.main.baseline.saidi_h`) | 490 |

The simulator's headline baseline is the same order as what was measured and sits at the upper end of the range. It is not
an outlier, and it is closer to the semi-rural district than to Chennai.

The full-year study does not pass this check: its 490 h is 2.6 to 5 times the measured figures. It keeps one overloaded
transformer in service through the hot months with nobody upgrading it, so it is a stress case and not a typical feeder
([FULL_YEAR.md](FULL_YEAR.md)).

## What this does and does not show

- The measured hours include every cause: faults, maintenance, storms and shedding. GridSetu acts only on the part
  caused by an overloaded transformer and the DISCOM's rotation. We do not know that share for these locations.
- So **do not** say "GridSetu removes 200 hours of outage a year". Say "in the simulated stress weeks, where the
  transformer is overloaded, hours without supply fall from X to Y; measured outage hours in Tamil Nadu are of the
  same order, but only the overload-driven part is addressed".
- Weak points of the comparison: 12 locations, eight months, 2018, annualised crudely (the period includes the
  northeast monsoon), and the monitors measure supply at the home, not feeder-level shedding.

## What would make it a real calibration

ESMI's minute-by-minute data for 2014 to 2019 is on Harvard Dataverse (https://doi.org/10.7910/DVN/CLLZZM, CC0). The
site asks for a short guestbook form before each download. The location file lists 29 Tamil Nadu homes with 2018 data. With it: outage count and duration per location, the share of cuts longer
than one hour, and the time of day. That would let us check the evening share of cuts against the 17:00 to 23:00
window the simulator reports, and fit the rotation durations. Estimated 2 days once the files are in hand.

## Sources

- CAG, Power Supply Quality in Select Districts of Tamil Nadu: A Report Card (Jan to Mar 2019): https://www.cag.org.in/newsletters/public-newsense/power-supply-quality-select-districts-tamil-nadu-report-card
- CAG, Electricity Supply Monitoring Initiative (Chennai, Cuddalore, Kanchipuram, Thiruvallur): https://www.cag.org.in/project/electricity-supply-monitoring-initiative
- Prayas ESMI data portal (login needed for minute-wise download): https://watchyourpower.org/index.php
