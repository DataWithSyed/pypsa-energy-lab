# Weather-year comparison and design-year regret (v0.2.0)

v0.1.0 optimised one weather year (2019). This study re-runs the three headline scenarios for every full year in the
OPSD extract (2015-2019), full hourly resolution (8,760 / 8,784 h, one solve at a time, 19 optimisations + 25 fixed-capacity
dispatch runs). Code: `src/pypsalab/weather_years.py`, `scripts/run_weather_years.py`, `scripts/weather_years_report.py`.
Data: `results/weather_years.csv`, `results/weather_years_cross.csv`, `results/weather_years_spread.csv`,
`results/weather_years_designs.json`.

## Design of the experiment
- **Load** of each year is scaled to the 2019 annual energy (490.5 TWh) so that the level of the ENTSO-E load series
  (479.5 to 498.9 TWh over 2015-2019) does not mix with weather; the hourly *shape* of each year is kept.
- **CO2 caps are absolute** and identical in every year: the 2019 v0.1.0 reference (89.83 Mt), so "-80%" is always 17.97 Mt.
- **Spread:** each year gets its own cost-optimal system (perfect foresight within that year).
- **Regret matrix** (-80% CO2, battery case): the system built for design year *d* is fixed (all capacities) and operated in
  weather year *o* with re-optimised dispatch, the same CO2 cap and load shedding allowed at the 10,000 EUR/MWh value of lost load.
  Regret = (annualised capex of the fixed build + operating cost incl. shedding) - (the cost-optimal system of year *o*), in EUR/MWh of load.
  Regret is therefore dominated by shed load whenever shedding occurs; the unserved-energy tables show how much.

## Results
#### unconstrained, battery

| | 2015 | 2016 | 2017 | 2018 | 2019 |
|---|---|---|---|---|---|
| system cost [EUR/MWh] | 67.3 | 67.4 | 64.2 | 66.7 | 67.8 |
| onshore [GW] | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| offshore [GW] | 53.2 | 51.6 | 55.3 | 55.6 | 56.0 |
| solar [GW] | 2.3 | 0.0 | 0.0 | 1.9 | 0.0 |
| gas CCGT+OCGT [GW] | 69.7 | 70.7 | 70.0 | 67.8 | 68.8 |
| battery [GW] | 1.7 | 0.0 | 1.3 | 0.8 | 0.0 |
| battery [GWh] | 3.6 | 0.0 | 4.3 | 2.1 | 0.1 |
| electrolysis [GW] | - | - | - | - | - |
| H2 store [TWh] | - | - | - | - | - |
| CO2 shadow [EUR/t] | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| curtailment [TWh] | 5.5 | 5.8 | 10.1 | 5.6 | 5.1 |

#### -80% CO2, battery

| | 2015 | 2016 | 2017 | 2018 | 2019 |
|---|---|---|---|---|---|
| system cost [EUR/MWh] | 96.3 | 99.8 | 93.1 | 91.8 | 94.8 |
| onshore [GW] | 26.9 | 37.1 | 14.9 | 31.5 | 49.4 |
| offshore [GW] | 70.0 | 70.0 | 70.0 | 70.0 | 70.0 |
| solar [GW] | 208.7 | 208.3 | 196.1 | 191.3 | 173.7 |
| gas CCGT+OCGT [GW] | 49.8 | 38.1 | 46.5 | 40.7 | 46.0 |
| battery [GW] | 46.0 | 48.0 | 46.0 | 38.2 | 34.8 |
| battery [GWh] | 344.9 | 415.9 | 402.8 | 300.8 | 310.3 |
| electrolysis [GW] | - | - | - | - | - |
| H2 store [TWh] | - | - | - | - | - |
| CO2 shadow [EUR/t] | 719.2 | 726.5 | 736.1 | 634.7 | 646.1 |
| curtailment [TWh] | 139.6 | 144.6 | 125.8 | 128.0 | 128.3 |

#### zero CO2, battery + H2

| | 2015 | 2016 | 2017 | 2018 | 2019 |
|---|---|---|---|---|---|
| system cost [EUR/MWh] | 138.1 | 136.2 | 134.9 | 127.8 | 134.7 |
| onshore [GW] | 68.9 | 86.5 | 51.8 | 81.7 | 84.7 |
| offshore [GW] | 70.0 | 70.0 | 70.0 | 70.0 | 70.0 |
| solar [GW] | 192.8 | 180.7 | 190.3 | 167.4 | 179.0 |
| gas CCGT+OCGT [GW] | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| battery [GW] | 35.9 | 38.6 | 35.4 | 32.1 | 32.5 |
| battery [GWh] | 282.6 | 506.4 | 335.9 | 383.6 | 363.7 |
| electrolysis [GW] | 29.5 | 26.4 | 29.5 | 26.3 | 23.0 |
| H2 store [TWh] | 24.3 | 18.8 | 27.8 | 11.5 | 18.9 |
| CO2 shadow [EUR/t] | 16339.2 | 24604.7 | 16707.3 | 29133.0 | 20681.4 |
| curtailment [TWh] | 81.5 | 85.3 | 58.9 | 82.7 | 84.2 |

#### regret [EUR/MWh] (rows: built for, columns: operated in)

| | 2015 | 2016 | 2017 | 2018 | 2019 |
|---|---|---|---|---|---|
| 2015 | 0.00 | 131.29 | 2.81 | 3.91 | 1.53 |
| 2016 | 32.18 | 0.00 | 24.06 | 6.66 | 11.73 |
| 2017 | 85.78 | 247.13 | 0.00 | 20.88 | 128.36 |
| 2018 | 79.54 | 235.41 | 24.00 | 0.00 | 66.39 |
| 2019 | 42.92 | 167.14 | 2.93 | 2.55 | 0.00 |

#### unserved energy [GWh]

| | 2015 | 2016 | 2017 | 2018 | 2019 |
|---|---|---|---|---|---|
| 2015 | 0.0 | 6613.2 | 0.0 | 0.0 | 0.0 |
| 2016 | 1455.1 | 0.0 | 911.6 | 0.0 | 375.0 |
| 2017 | 4364.1 | 12452.7 | -0.0 | 962.4 | 6376.6 |
| 2018 | 4119.6 | 11939.1 | 1238.9 | 0.0 | 3398.4 |
| 2019 | 2181.5 | 8447.9 | 68.4 | 0.0 | -0.0 |

#### hours with shedding

| | 2015 | 2016 | 2017 | 2018 | 2019 |
|---|---|---|---|---|---|
| 2015 | 0 | 415 | 0 | 0 | 0 |
| 2016 | 106 | 0 | 70 | 0 | 27 |
| 2017 | 230 | 735 | 0 | 82 | 383 |
| 2018 | 295 | 743 | 114 | 0 | 201 |
| 2019 | 187 | 525 | 10 | 0 | 0 |

#### offshore re-level check (-80% CO2)

- 2015: 96.3 -> 97.6 EUR/MWh; offshore 70->68 GW, onshore 27->36 GW, solar 209->210 GW, battery 345->343 GWh
- 2016: 99.8 -> 101.7 EUR/MWh; offshore 70->70 GW, onshore 37->44 GW, solar 208->207 GW, battery 416->422 GWh
- 2017: 93.1 -> 98.5 EUR/MWh; offshore 70->70 GW, onshore 15->37 GW, solar 196->196 GW, battery 403->391 GWh
- 2018: 91.8 -> 93.2 EUR/MWh; offshore 70->70 GW, onshore 31->36 GW, solar 191->192 GW, battery 301->305 GWh


![cost](../figures/weather_years_cost.png)
![capacity](../figures/weather_years_capacity.png)
![regret](../figures/weather_years_regret.png)

## What the numbers say
- **Weather alone moves the optimal system cost by 5-8%.** Range as % of the five-year mean: 5.4% unconstrained
  (64.2 in 2017 to 67.8 EUR/MWh in 2019), 8.4% at -80% CO2 (91.8 in 2018 to 99.8 in 2016), 7.7% at zero CO2 (127.8 in 2018 to 138.1 in 2015).
  2019, the year used in v0.1.0, is not extreme: 94.8 EUR/MWh at -80% sits near the middle of the five values (91.8-99.8).
- **The technology mix is much less stable than the cost.** At -80% the onshore wind capacity ranges from 14.9 GW (2017) to
  49.4 GW (2019) and solar from 173.7 to 208.7 GW; the battery from 301 to 416 GWh. The v0.1.0 numbers (49 GW onshore, 174 GW solar) are the
  lowest-solar / highest-onshore end of the range, so quote them as one weather year, not as a design answer.
  The zero-CO2 hydrogen store ranges from 11.5 to 27.8 TWh and the CO2 shadow price from 16,339 to 29,133 EUR/t.
- **Designing for one year is risky.** The build for 2017 (windy offshore year, onshore only 14.9 GW) leaves up to 12.5 TWh (2.5% of load)
  unserved in 2016 and 6.4 TWh in 2019 at -80% CO2; the v0.1.0 (2019) build sheds 8.4 TWh in 2016. The 2016 build, in contrast, never sheds
  more than 1.5 TWh in another year (mean regret 18.7 EUR/MWh, max 32.2); 2016 has the lowest onshore capacity factor of the five years (0.230 vs
  0.258 in 2019). Designing for the worst year is the robust choice here, at the price of a higher cost in good years.
  These regrets are the model's idealised value-of-lost-load accounting, not an estimate of outage costs.
- **Data caveat, tested.** The OPSD offshore profile (generation / installed capacity) saturates more in 2015-2017
  (1,725 / 2,370 / 2,817 hours above 0.95, mean CF 0.534 / 0.540 / 0.593) than in 2018-2019 (1,489 / 910 hours; 0.532 / 0.511), most likely because
  the capacity denominator lags commissioning. Re-levelling the offshore profile of each year to the 2019 mean CF (the "offshore re-level check"
  above) raises the -80% cost by 1.3-5.4 EUR/MWh and shifts onshore wind up (e.g. 2017: 14.9 to 37.0 GW) while solar and
  battery barely move. So the *ranking* of years by cost is sensitive to this proxy (2017 moves from the second-cheapest to the fourth-cheapest of five years), but the
  size of the spread (about 8%) and the conclusion about single-year design risk are not. The re-level fixes the level, not the shape.
- **Limits.** Five years, one load shape per year, single node, perfect foresight within a year; five years do not give a 1-in-20 or 1-in-50 year.
