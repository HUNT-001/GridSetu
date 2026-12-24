# Day-ahead advice for the control room

**SIMULATION. 20 feeders of region R3, scored on 6 weeks (3 seeds) that were not used to set the warning levels.**
Results: `outputs/advice/advice.json`. Re-run: `python -m gridsetu advice` (about 4 minutes).

The City map page lists, for each day, which feeders will be under stress, why, and what to do about it, with and without
GridSetu. The advice is written before the day starts.

## What it uses, and what it doesn't

- **Uses:** the 10, 50 and 90% forecasts of each feeder's demand and solar, the shortage in the day-ahead market, and the
  reserve GridSetu published 24 hours ahead.
- **Never uses:** what happened that day. The page shows it afterwards, next to the advice.

It is a fixed set of rules, not a language model, so the same forecast always gives the same advice.

| Level | Rule |
|---|---|
| Act | 40% or higher chance of a transformer trip that day, or the day-ahead market is short |
| Watch | 15 to 40% chance |
| OK | below 15% |

Low voltage is flagged for the pilot F07 only: it is the one feeder with a street-level network model. The far end of its
streets falls 6% low at about 291 kW.

## How good are the warnings?

| Warning | Feeder-days | Tripped without GridSetu | Tripped with GridSetu |
|---|--:|--:|--:|
| Act (from trip risk) | 158 | 88 (56%) | 0 |
| Watch | 247 | 56 (23%) | 0 |
| OK | 435 | 15 (3.4%) | 0 |

- **91% of the days with a trip were warned about** (144 of 159).
- **Supply shortages:** each stress week has two, by design. The one the day-ahead market can see was warned about every
  time, with no false alarms. The other follows a power plant breaking down that evening, which nobody can know the day
  before; the reserve covers it in real time. That is too few cases to quote as a success rate.

## Limits

- The trip chance uses the simulator's own fuse curve, so real feeders would not score this well at first. A pilot would
  fit the curve to the DISCOM's own fuse records.
- "Move up to 48 kW" is what the feeder needs, not what people have agreed to.
