# A full year: 52 weeks of real weather and random plant breakdowns

**SIMULATION on real 2025 weather (NASA POWER, Coimbatore). Load, prices and breakdown dates are synthetic.**

The headline month is three normal weeks and one stress week in September. This study asks what happens over a whole
year on one fixed feeder, with coal-unit breakdowns at a published rate. It was run once, with its settings fixed
beforehand; nothing was tuned to the result.

![Hours without power per home, by month](../outputs/full_year/charts/full_year.png)

| Per home, per year | Today | Battery only | GridSetu | Change |
|---|--:|--:|--:|--:|
| Breakdowns at 8.72 % (main case, 5 runs) | 490 h | 245 h | 156 h | −68% |
| Breakdowns at 4 % (3 runs) | 466 h | 167 h | 76 h | −84% |
| No breakdowns: overloaded transformer only (3 runs) | 380 h | 59 h | 0.3 h | −100% |

| Clinic, school and pump dark, per year | Today | Battery only | GridSetu |
|---|--:|--:|--:|
| Main case, mean (lowest to highest run) | 490 h (337 to 571) | 18 h (0 to 91) | 32 h (1 to 145) |
| Breakdowns at 4 % | 466 h | 0 h | 3 h (1 to 6) |

## What it says

1. **GridSetu solves the overloaded transformer.** Without breakdowns, 380 h a year falls to under one hour.
2. **It only softens a generation shortage.** In the main case about 206 of the 490 h come from the DISCOM's shortage
   and grid events, not the transformer. Nearly all of GridSetu's remaining 156 h come from those weeks.
3. **"Critical loads never go dark" is true of the headline month, not of every year.** They lose supply in 26 of the
   260 simulated weeks. One run holds most of it: long breakdowns in one May week and the last two
   weeks of December are 87% of all the critical hours. The other four runs lose 1 to 11 h a year.
4. **In long shortages a plain battery protects the critical loads better than GridSetu** (18 h against 32 h), because
   GridSetu spends its battery on the DISCOM's calls down to the 2-hour reserve. Holding up to 4 hours when the
   day-ahead market shows a shortage was tried on the 12 worst weeks and removed only 9 of 158 critical hours, so it
   was not adopted. More solar at the critical bus or a longer reserve would be needed.

## Why the baseline is higher than the headline's 200 h a year

The feeder is scaled to its 340 kW peak in September, a mild month here, then left alone. March to May evenings
are about 2 to 3 °C warmer, load rises 2% per °C, and the same transformer trips far more often (without breakdowns,
about 13 times a week in April against 7 in September).

**The baseline is above what was measured.** ESMI monitors in three Tamil Nadu districts give about 93 to 191 h a year
from all causes ([OUTAGE_REALITY_CHECK.md](OUTAGE_REALITY_CHECK.md)). Our 490 h describes a chronically overloaded
transformer that nobody upgrades for a year, with an assumed trip rule. It is a stress case, not a typical feeder. Quote
the percentages and the pattern, not "490 hours", and never add this to the measured figures.

## Assumptions

- **Breakdown rate:** 8.72 % of the year per coal unit, CEA's all-India figure for 2010-11 without water shortage and
  low demand; 4 % is the level in CEA's 2024 pithead report. The spread of durations inside CEA's bands is ours.
- **The model city is small:** two coal units carry much of its load and imports are capped at 90 MW, so losing both is
  far worse than it would be for the real southern grid. This makes the worst weeks pessimistic.
- **Wind is real but probably low:** NASA's cell gives a 9% capacity factor against 40% in the synthetic scenario,
  because the cell is Coimbatore and not a wind-farm site. This also makes shortages worse.
- No planned maintenance, no seasonal hydro or irrigation, and homes are redrawn each week from the fitted distribution.

## Reproduce

```bash
python -m gridsetu fetch-weather     # NASA POWER, no login
python -m gridsetu full-year         # 572 weeks, 13 minutes on 16 processes
```

Sources: [CEA, Performance Review of Thermal Power Stations 2010-11](https://cea.nic.in/wp-content/uploads/2020/03/thermal_review-2010.pdf);
[CEA, report on the PLF of pithead plants, 2024](https://cea.nic.in/wp-content/uploads/notification/2024/01/Final_Report_for_Improving_of_Pithead_PLF-1.pdf).
