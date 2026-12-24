# Hard questions and our answers

The questions a Schneider grid engineer, a DISCOM CFO or a judge is most likely to ask, with
answers we can back with evidence. Keep answers short enough to say aloud in 30 seconds.

## Trust in the numbers

**Q: How do we know your numbers aren't tuned to look good?**
Every headline figure is in `outputs/numbers.json` with the exact path it comes from in
`results.json`. `scripts/reproduce.sh` re-runs the whole study from scratch and fails if a single
value changes, and CI runs it on every pull request. We also publish results that went against
us: the solar-utilisation claim we dropped, and the 30-hour shortfall GridSetu can't fully cover.

**Q: If I install it myself, will I get your numbers?**
With `requirements-lock.txt`, yes, exactly. With loose versions the headline figures move by 1–3%
because solver and ML library versions differ, but every percentage change stays the same. We
found this ourselves and pinned the versions.

**Q: "Never the same home twice in a row": is that true?**
Almost. The rule is enforced inside dispatch, but if honouring it would leave the DISCOM's request
unmet, it's relaxed for that interval and logged. In the stress week that happened in 11 intervals
(`fairness.back_to_back_relaxations` in `outputs/numbers.json`). We report the count rather than claim "never".

## Reliability Reserve confidence

**Q: Your reserve says 100% confidence. Is it ever wrong?**
On what it measures, no: across 1,260 published forecasts the feeder held its own evening peak
every time. The DISCOM's call is a separate promise, so it now has its own number: a firm call
capacity with a 90% confidence. When calls are bounded by our day-ahead offer, as in an ADMS
dispatch contract, the call was met on 53 of 60 evenings and the 90% held 90.8% of the time.

**Q: And if the DISCOM asks for more than you offered?**
That is how our model's DISCOM behaves today: it asks for the feeder's full share of the
shortage, a median 2.15 times our call capacity. Then the feeder met 0 of 60 calls in full and
was switched off for part of those evenings, with the clinic, school and pump on the battery.
A shared battery cannot carry a city-wide generation shortfall; it can keep the promise it
publishes. We report both cases.

**Q: Then what's the value on the worst nights?**
Critical loads stay on through the stress week, and GridSetu is honest about what it can't do, so the operator can
plan the rest of the shed. A feeder that over-promises is worse than one that says "twice that is
beyond me".

**Q: You simulated one month. What about a whole year?**
We ran 52 weeks on real 2025 weather, with coal units breaking down at CEA's published rate, on one
fixed feeder. Hours without supply per home fall 68%, or 84% at a lower breakdown rate. When only
the transformer is the problem they fall to almost nothing. GridSetu fixes an overloaded
transformer; it only softens a generation shortage. The yearly baseline is a stress case, well above
measured Tamil Nadu hours, so we quote the percentages (docs/FULL_YEAR.md).

**Q: So do critical loads ever go dark?**
In the headline month, no. Over a full year, yes: 32 h on average against 490 h today. Most of that
is one run in five where both coal units were out at once. A 200 kWh battery cannot carry a clinic
through a shortage that lasts days. In those weeks a plain battery that ignores the DISCOM does
slightly better for the clinic, because GridSetu also spends energy on the DISCOM's calls.

**Q: Why 200 kWh? Would a smaller battery do?**
We ran the same year with four sizes. 100 kWh is too small: it cuts outage almost as well, but only by pausing home
appliances nearly twice as long. 300 kWh costs 40% more for 11 fewer hours a year. 150 kWh would work: 20% cheaper, a 66% cut
in hours without power instead of 68%, and 30% more pauses, and it holds up after ten years. We designed for 200 kWh to keep
pauses low, and would offer 150 kWh to a DISCOM with a tighter budget (docs/BATTERY_SIZE.md).

## Sustainability

**Q: Does GridSetu cut emissions?**
On its own, no: homes that were dark now use power, so the feeder draws 2.8% more grid energy. With
about 45 kWp more shared solar (105 kWp in all) it becomes carbon-neutral, battery manufacture
included. The solar gives the carbon saving; GridSetu gives the reliability. Solar alone still
leaves 15 h of outage a month, because the outages come after sunset (docs/SUSTAINABILITY.md).

**Q: Is it cleaner than diesel backup?**
At India's average grid factor, yes: 0.77 against 0.89 kg of CO2 per kWh of outage avoided. If all
the extra power came from thermal plants it would be 1.08, worse than diesel. That is why the extra
solar belongs in the design.

## The MATLAB model

**Q: Why a second model in MATLAB?**
The Python simulator treats the feeder as one point, so it can't see losses or voltage along the
wires. The MATLAB model runs a load flow on the low-voltage network with exactly the same loads.
Where the two overlap (transformer loading) they must agree, and that agreement is checked.

**Q: Where do the bus loads come from?**
From `python -m gridsetu export-matlab`. Each home, enterprise and critical load is placed on a
named bus; a test proves the bus loads add up to the feeder import at every step.

**Q: Does GridSetu reduce technical losses?**
Not with the battery at the transformer. In the stress week, technical losses (lines plus
transformer) are 2,461 kWh in the baseline and 2,501 kWh with GridSetu: about 2% more, because
GridSetu supplies energy that the baseline shed. Split across the three circuits, the same
battery brings them to 2,370 kWh, about 4% below the baseline. So only the placement cuts
losses, and we recommend the split layout. (`matlab/results/summary.json`; see `docs/NUMBERS_LEDGER.md`.)

**Q: What does it do for the transformer?**
Peak loading falls from 1.26 pu to 1.10 pu and the hot-spot peak by about 5 °C, from 82.7 °C to 78.0 °C (IEC 60076-7 model, stress week).
In this IS 1180 Level-2 unit ageing is already low in absolute terms, so the real benefit is
fewer overload trips and headroom, not years of life.

**Q: Where do your network parameters come from?**
`matlab/f07_params.json`: transformer data from a DISCOM specification to IS 1180 Level 2,
conductor resistance from MSEDCL's aerial bunched cable specification (IS 14255), and every assumption (lengths,
spacing, power factor, voltage limit) marked as one.

## Real data

**Q: Is any of this real data?**
Weather and exchange prices, yes. NASA POWER sunshine and temperature for Coimbatore, and IEX
day-ahead prices for the same September week in 2025. Household load is still synthetic. Every
input is labelled REAL, DERIVED, SOURCED or SYNTHETIC in `docs/DATA_CARD.md`.

**Q: Does GridSetu still work on real weather?**
Yes. On the real week the critical loads stayed powered and evening unserved energy fell from
808 to 408 kWh, a bigger cut than in our synthetic week. That's because our synthetic stress
week forces two overcast days and the real week had none, so we kept the harsher synthetic
week for the headline.

**Q: Your price assumptions?**
Real prices are more extreme than ours. In the real week the evening price hit the ₹10/kWh
ceiling on 6 of 7 days; our curve peaks at ₹9.8. Real midday power averaged ₹1.17/kWh against
our ₹2.6. A battery that charges at midday and serves the evening is worth more than we
assumed.

**Q: How good is the forecast on real weather?**
Backtested on three real weeks with only yesterday's weather as the weather forecast, the
actual load fell inside our 80% range 79.2% of the time (78.0% on synthetic weather). The
range calibrates itself on all past weeks and adjusts each day to the previous day's misses,
so it stays close to 80% even on spiky real homes.

**Q: How did you get the IEX data?**
From IEX's public market snapshot page, 15-minute blocks. Each day's 96 prices average exactly
to IEX's published daily figure, and a test checks it.

## Lifeline mode

**Q: What is lifeline?**
When the DISCOM needs more relief than the battery and flexible loads can give, a normal feeder
is switched off. GridSetu instead sets a load limit on every home's smart meter, as low as
200 W: lights, a fan, phone charging. The DISCOM gets its relief and the homes are not dark.
Over a month, home-hours without supply fall from 18,167 to 2,483.

**Q: Can smart meters really do that?**
Indian prepaid smart-meter specifications (for example MSEDCL's, which follows IS 16444)
already include a utility-set load limit with automatic disconnect and reconnect, and remote
connect/disconnect. Whether the limit can be changed remotely in real time is something we
still have to confirm with a DISCOM or meter vendor, and rationing would need the regulator's
approval. We say so.

**Q: Isn't 200 W an arbitrary number?**
It's our assumption, and it matters: at 400 W lifeline helps far less. A DISCOM and regulator
would set it. We show the sensitivity.

**Q: What happens to a home that uses more than 200 W?**
Its meter disconnects it, as prepaid meters already do when a load limit is exceeded. We assume
5% of limited homes do that, and count them as dark.

## Money

**Q: What does it cost, and who pays?**
About ₹6.9 lakh a year for one 1,090-home feeder, or ₹52.5 per home per month. Most of it is the
battery, priced from the 2025 Indian benchmark for 2-hour storage and doubled for small scale.
Smart plugs go only to the 365 homes with an evening AC or water heater; a plug in every home
would cost ₹69.1 per home per month for almost no extra reliability.
It pays for itself if an avoided outage is worth more than ₹17.6 per kWh. Diesel backup costs
about ₹33/kWh, so for anyone who would otherwise run a generator, it pays.

**Q: Who owns the battery and who runs it?**
We recommend the DISCOM buys feeder reliability as a service: a local operator owns the battery
and is paid a fixed monthly availability fee, the same contract form as India's 2025 utility
battery tenders. A trained local operator, for example from a women's self-help group, does the
daily checks and the help desk; the residents' committee sets the fairness rules; the vendor
maintains the battery. The Electricity (Amendment) Rules, 2025 allow an independent storage
provider to own a battery and lease its capacity to a DISCOM. Details in docs/OWNERSHIP.md.

**Q: Will low-income homes have to pay?**
No. The DISCOM pays the availability fee and the smart plugs are a one-off grant. The whole
cost is ₹59.8 per home per month; Tamil Nadu's recent move to 200 free units costs about
₹99 per benefiting home per month, so reliability costs less than the subsidy the state already
chose to pay.

**Q: Why would the DISCOM pay?**
It gets a transformer upgrade put off (₹20 lakh, worth about ₹1.9 lakh a year), fewer
technical losses, no overload trips, the clinic and pump always on, and a day-ahead reserve it
can count on. Net of those savings it pays about ₹9.03 per kWh of outage avoided, below the
₹10 exchange ceiling it faces on short evenings.

**Q: At ₹10/kWh it doesn't pay. Isn't that a problem?**
On energy value alone, no, it doesn't: benefit ÷ cost is 0.57 at the IEX ceiling. We say so.
The case rests on reliability: the clinic, school and pump never go dark, homes keep a lifeline
instead of a blackout, and the transformer stops tripping. Those are worth more than the
exchange price, which is why people buy diesel generators.

**Q: Doesn't the battery make money by buying cheap and selling dear?**
Not on this feeder. GridSetu serves more energy in the expensive evening than a feeder that is
switched off, so the average price paid per kWh stays the same (₹4.00 in both cases). We don't claim
arbitrage income.

**Q: What would make it cheaper?**
Battery price is the biggest lever: at utility-scale cost the break-even falls to about
₹12/kWh. Viability gap funding, pooling several feeders' batteries in one tender, or RDSS
funding for the smart plugs would all help.

## Household data

**Q: Is your household load realistic?**
It is fitted to real homes. Our first model was not: against 116 measured Indian homes (Prayas
eMARC, public domain) its homes used 8.6 kWh a day against 4.6, and all peaked together. We
refitted it: each home now follows the measured daily shape with random appliance bursts on top.
It matches measured daily energy (4.9 vs 4.6 kWh), evening load (0.22 vs 0.21 kW) and diversity
(coincidence 0.30 vs 0.35). The Tamil Nadu average is lower, 3.5 kWh a day.

**Q: Did the refit change your results?**
Yes, and we show both. The same transformer now serves 1,090 lighter homes instead of 420 heavy
ones. Critical loads still stay on all month and overload trips still disappear; evening unserved
energy falls 74% instead of 82%. Lifeline helps less, because real homes already draw little in
the evening, so capping them at 200 W frees less power.

**Q: Why is the data from Maharashtra and Uttar Pradesh, not Tamil Nadu?**
It's the largest public 15-minute smart-meter dataset of Indian homes we found. We use the
Tamil Nadu state average as a cross-check, and a DISCOM's smart-meter data would replace it in
a pilot.

## Control-room advice

**Q: What does the DISCOM operator actually get from this?**
A list each day of which feeders are likely to be in trouble, why, and what to do, written the day before. For example:
"F07 could reach 354 kW on a 300 kW transformer from 17:30 to 22:00. Fill the water tank before 17:00; have the battery at
95% by 17:30."

**Q: How often is it right?**
In simulation, on six weeks it had not seen, it warned about 91% of the days with a transformer trip. Feeders marked "act"
tripped on 56% of those days, feeders marked "OK" on 3%. With GridSetu running, none tripped. Real feeders would score lower
until the fuse curve is fitted to the DISCOM's own records.

**Q: Can it predict power cuts?**
Only the ones the day-ahead market can already see; in our stress week it warned about that one every time. The other
shortage follows a power plant breaking down that evening. Nobody can predict that, which is why GridSetu always holds a
reserve.

**Q: Is this AI?**
The forecast is a machine-learning model. The advice is fixed rules on top of it, so an operator can check every line.
