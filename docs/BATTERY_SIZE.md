# How big should the shared battery be?

**SIMULATION on real 2025 weather. 52 weeks, 5 runs, coal-unit breakdowns at 8.72% (main case).** Results:
`outputs/battery_size/battery_size.json`. Re-run: `python -m gridsetu battery-size` (13 minutes on 16 processes).

Every size saw the same weather, loads, breakdowns and fuse draws, so the differences come from the battery alone.

![Outage, critical outage and appliance pauses for four battery sizes](../outputs/battery_size/charts/battery_size.png)

| Per year | No GridSetu | 100 kWh | 150 kWh | **200 kWh (design)** | 300 kWh |
|---|--:|--:|--:|--:|--:|
| Hours without power, per home | 490 | 176 (−64%) | 166 (−66%) | **158 (−68%)** | 147 (−70%) |
| Clinic, school and pump dark, hours | 490 | 35 | 33 | **32** | 31 |
| Transformer trips | 284 | 9 | 5 | **3** | 1 |
| Appliances paused, thousand home-hours | – | 178 | 120 | **92** | 67 |
| Worst-hit home, hours paused in its worst week | – | 30 | 27 | **26** | 22 |
| Cost per home per month | – | ₹31 | ₹42 | **₹52** | ₹74 |

After ten years, with a quarter of the capacity gone:

| Per year | 100 kWh | 150 kWh | **200 kWh** |
|---|--:|--:|--:|
| Hours without power, per home | 177 | 174 | **168** |
| Clinic, school and pump dark, hours | 36 | 35 | **34** |
| Appliances paused, thousand home-hours | 240 | 157 | **120** |
| Worst-hit home, hours paused in its worst week | 33 | 29 | **27** |

## What it says

The test was set before the results: a smaller battery is acceptable if the critical sites lose no more than a few extra
hours, the worst-hit home is not paused much more, and both still hold after ten years.

1. **100 kWh fails.** It cuts outage almost as well, but only by pausing appliances twice as long. About 80 kWh is always held
   for the clinic, school and pump, so little is left for the evening.
2. **150 kWh passes.** It costs 20% less. The price is 7 more hours without power per home a year, 1 more hour for the
   critical sites and 30% more appliance pauses. The picture is the same after ten years and at the lower breakdown rate.
3. **300 kWh buys little:** 11 fewer hours a year for 40% more money.

**We keep 200 kWh as the design** because it keeps appliance pauses low, and every other result,
the bench scale and the business case are built on it. **150 kWh is the lower-cost option** for a DISCOM that wants one.

## Limits

- Cost is linear in size. A smaller unit usually costs more per kWh, so the real saving is probably below 20%.
- Nearly all the critical hours come from one run in five, with both coal units out. No size here fixes that.
- Smart plugs are only in the homes the business case pays for, so 200 kWh gives 158 h here and 156 h in
  [FULL_YEAR.md](FULL_YEAR.md), where every home has one.
- The yearly baseline is a stress case, above measured outage. Quote the percentages.
