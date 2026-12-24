# Sustainability: carbon, diesel and water

**SIMULATION with sourced emission factors. Headline month (3 normal weeks + 1 stress week, mean of 3 runs); a year is
13 such months.** Every input and its source is in `outputs/sustainability/sustainability.json`.

![kg of CO2 per kWh of outage avoided](../outputs/sustainability/charts/co2_per_kwh.png)

## The short answer

- **Raising the shared solar from 60 to about 105 kWp makes GridSetu carbon-neutral**, counting battery losses, the
  manufacture of the battery, and the extra power homes use because they are no longer in the dark.
- **As designed today (60 kWp) it is not carbon-neutral.** Keeping the lights on uses more electricity: 2.8% more from the
  grid, about 40 t of CO2 a year for 1,090 homes.
- **Per kWh of outage avoided it emits 0.77 kg of CO2 against 0.89 for a small diesel set**, 14% less. If all the extra
  power came from thermal plants it would be 1.08, worse than diesel. So the solar is part of the design, not an option.

| Against today | Community solar | Extra grid energy a month | CO2 a year | Hours without power per home, a month |
|---|--:|--:|--:|--:|
| GridSetu, as designed | 60 kWp | +4,312 kWh | +40 t | 2.3 h |
| **GridSetu with more solar** | **110 kWp** | **−758 kWh** | **−4 t** | **2.2 h** |
| GridSetu with much more solar | 160 kWp | −5,828 kWh | −49 t | 2.2 h |
| Solar only, no GridSetu | 110 kWp | −4,597 kWh | −40 t | 15.0 h |

The last row matters: **the carbon saving comes from the solar, the reliability from GridSetu.** Solar alone still leaves
homes and the clinic dark 15 h a month, because the outages come after sunset. The feeder uses all of the solar in
every case.

## Diesel and air

Supplying the same avoided outage with small diesel sets would burn about 17,400 litres a year (46 t of CO2, plus smoke and
noise beside homes and the clinic). This is what GridSetu makes unnecessary, not a saving from today: most of that energy is
simply missing now. In the off-grid hamlet, where diesel really runs, CO2 per kWh delivered falls 6% (0.60 to 0.56 kg);
litres burned barely change, because the same fuel now serves 500 kWh more a week.

## Water

- **For people:** outages stop the village water pump for 46 kWh a month. GridSetu keeps it running, about 280 m³ of
  water a month (30 m lift, 50% efficient pump: assumptions).
- **At power plants:** the extra grid energy uses up to 13 m³ a month at the 3 m³/MWh limit for new coal plants. With
  110 kWp of solar that disappears.

## What is not counted

Making the solar panels, end-of-life recycling, fuel production for diesel, seasonal sun (the month is September), and the
price of the extra solar (needs a quote). Battery manufacture is 117.7 kg CO2e per kWh, on the high side of published
values (54 to 152).

Sources: [CEA CO2 Baseline Database v22.0](https://cea.nic.in/api/cdm-report-version/view-pdf/en/82) (0.675 average, 0.963
operating margin, FY 2025-26); [Minviro LFP life cycle assessment](https://www.cobaltinstitute.org/wp-content/uploads/2025/04/CI-Battery-LCA-Report-V5-2.pdf);
[MoEFCC water limit, via CAG](https://www.cag.org.in/newsletters/public-newsense/water-consumption-data-thermal-power-plants).

```bash
python -m gridsetu sustainability     # about 5 minutes
```
