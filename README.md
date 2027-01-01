# pypsa-energy-lab

A growing [PyPSA](https://pypsa.org) laboratory for power-system modelling on **open data**, solved with the open-source
**HiGHS** solver. v0.1.0 is a single-node German capacity-expansion model with batteries and hydrogen storage and a CO2-cap
sweep. New features are added regularly (see the roadmap and `CHANGELOG.md`).

![cost vs CO2](figures/cost_vs_co2.png)

## Problem
What does an optimal, fully greenfield German electricity system look like when it must meet the 2019 hourly load with wind,
solar, gas and storage, and how do the cost, the technology mix and the value of storage change as the CO2 limit tightens?

## Method
- **Model:** one copper-plate bus, one year (8,760 h) of hourly snapshots, perfect foresight, linear program
  (PyPSA 1.x + linopy, HiGHS interior point). Variables: capacities of onshore wind, offshore wind (limited to 70 GW), solar PV, CCGT, OCGT,
  battery (power and energy sized separately, tied inverter, 96% each way) and an optional hydrogen chain (electrolysis,
  underground store, fuel cell); hourly dispatch.
- **Objective:** annualised investment + fixed O&M + variable cost, minimised subject to an optional annual CO2 cap.
- **Data:** Open Power System Data hourly German load and wind/solar capacity factors for 2019 (CC BY 4.0) and PyPSA
  technology-data v0.16.0 cost assumptions for 2030 (EUR2025). Sources are listed per row in `data/costs/costs_2030_subset.csv`.
- **Metrics:** optimal capacities, dispatch, curtailment, system cost, CO2, LCOE, market value and value factor, CO2 shadow
  price (marginal abatement cost), battery cycles and revenue.

## Key results (full hourly year 2019; details in [docs/RESULTS.md](docs/RESULTS.md))
| | unconstrained | -80% CO2, no storage | -80% CO2, battery | zero CO2, battery + H2 |
|---|---|---|---|---|
| System cost [EUR/MWh of load] | 67.8 | 107.0 | 94.8 | 134.7 |
| System cost [bn EUR/a] | 33.2 | 52.5 | 46.5 | 66.1 |
| CO2 [Mt/a] | 89.8 | 18.0 | 18.0 | 0.0 |
| Onshore / offshore wind [GW] | 0 / 56 | 153 / 70 | 49 / 70 | 85 / 70 |
| Solar PV [GW] | 0 | 128 | 174 | 179 |
| Gas CCGT + OCGT [GW] | 34 + 35 | 35 + 26 | 24 + 22 | 0 |
| Battery [GW / GWh] | - | - | 35 / 310 | 33 / 364 |
| H2 electrolysis / fuel cell [GW_e], store [TWh LHV] | - | - | - | 23 / 43, 18.9 |
| CO2 shadow price [EUR/t] | 0 | 1,197 | 646 | 20,681 |

"-80%" = 20% of the unconstrained optimum's emissions (89.8 Mt, 183 g/kWh).

Highlights, including surprises (reported as found):
1. **Without a CO2 limit the optimum is offshore wind + gas.** Offshore wind has the lowest plant LCOE
   (49.0 EUR/MWh) so no onshore wind and no solar are built, and a battery is useless.
2. **Batteries become valuable only when the CO2 limit is tight.** At -80% the battery lowers system cost by
   11% against a no-storage system,
   and grows from 4.9 h (-20%) to 15.1 h (-95%) duration.
3. **Hydrogen only pays off at the end of the path** (it saves 0.2 EUR/MWh at -80%, 11.8 EUR/MWh at -95%), and the final step to zero carries an implied CO2 price of
   20,681 EUR/t in this stylised model (a modelling outcome, not a policy estimate).
4. **Onshore wind's value factor rises** (to 2.42 at -95%) while offshore wind and solar are cannibalised
   (0.53 and 0.52): details and caveat in `docs/RESULTS.md`.

![dispatch](figures/dispatch.png)

## v0.2.0: does the weather year matter? (details in [docs/WEATHER_YEARS.md](docs/WEATHER_YEARS.md))
The three headline scenarios re-run for 2015-2019 (full hourly years, load scaled to the 2019 energy, identical absolute CO2 caps),
plus a design-year regret matrix for the -80% case (a system built for one year, operated in another, shedding allowed at 10,000 EUR/MWh).

![weather-year cost](figures/weather_years_cost.png)

- **Cost spread from weather alone: 5.4% / 8.4% / 7.7%** of the mean (unconstrained / -80% / zero CO2): at -80% from 91.8 EUR/MWh (2018) to 99.8 (2016); 2019 (94.8) is mid-range.
- **The mix moves more than the cost:** at -80% onshore wind is 14.9-49.4 GW, solar 173.7-208.7 GW, battery 301-416 GWh; the v0.1.0 numbers are one end of that range.
- **Single-year design is fragile:** the -80% system built for 2017 leaves up to 12.5 TWh (2.5% of load) unserved in 2016; the 2019 build 8.4 TWh. The 2016 build (lowest onshore CF, 0.230) never sheds more than 1.5 TWh elsewhere.
- **Proxy caveat, tested:** the OPSD offshore profile saturates in 2015-2017; re-levelling it to the 2019 mean raises the -80% cost by 1.3-5.4 EUR/MWh and changes the year ranking, not the ~8% spread.

![regret](figures/weather_years_regret.png)

## v0.5.0: gas price sensitivity (details in [docs/GAS_PRICE.md](docs/GAS_PRICE.md))
Gas at 14-60 EUR/MWh_th with no CO2 limit and with fixed 40 % and 10 % caps, battery + H2, full hourly 2019. Without a limit, cheap gas (14) builds no wind or solar (180 Mt CO2), while 60 EUR/MWh_th builds 70 GW offshore and 68 GW solar (50 Mt). Under a binding cap the build is identical at every gas price; only the fuel bill moves, so the decarbonisation premium shrinks from 25.8 to 1.4 EUR/MWh (40 % cap) and 57.5 to 20.4 EUR/MWh (10 % cap), and the CO2 shadow price falls 354 -> 121 and 922 -> 690 EUR/t. Paper model; gas prices are scenarios, not a forecast.

![Gas price sensitivity](figures/gas_price_sensitivity.png)


## v0.12.0: renewable market value and cannibalisation (details in [docs/MARKET_VALUE.md](docs/MARKET_VALUE.md))
Solar, onshore wind and an equal-energy mix (scenario assumptions) are fixed at available energy of 0-100 % of annual German demand, with and without batteries. Full hourly 2019, 36 cases, no CO2 price. Without storage, the solar available-profile value factor falls from 1.046 at zero renewable capacity to 0.098 when available solar energy equals annual demand. Over the same range, the onshore-wind factor falls from 1.053 to 0.440. At 100 %, allowing batteries reduces solar curtailment only from 58.2 % to 52.7 % and raises the solar profile factor to 0.123. No battery is built in the onshore-wind cases. Solar does not recover its costs at any positive level in this zero-CO2-price sweep; among all cases, only the two onshore-wind cases at 20 % fully recover renewable costs. Paper model.

![Renewable market value](figures/market_value.png)

## v0.11.0: network clustering, 1 vs 5 vs 10 nodes (details in [docs/CLUSTERS.md](docs/CLUSTERS.md))
The German transmission grid from the open PyPSA-Eur OpenStreetMap network is clustered into 1, 5 and 10 nodes, with
regional wind and solar **proxy** profiles from ERA5 and demand distributed in proportion to transmission buses (**proxy**).
Five cases, full-year 2019 at 6-hourly resolution, no CO2 limit, all solved to optimality. With the grid, annual system cost is
33.051 / 33.314 / 33.448 bn EUR/a
and CO2 is 87.53 / 94.03 / 96.84 Mt/a (1 / 5 / 10 nodes).
With unlimited transmission, the 5- and 10-node systems are cheaper than the single node (33.003 and
32.918 bn EUR/a) because generation can move to better sites. Germany is modelled without cross-border trade. Paper model.

![Network clustering](figures/network_clusters.png)

## v0.10.0: demand response, a shiftable share of load versus battery (details in [docs/DEMAND_RESPONSE.md](docs/DEMAND_RESPONSE.md))
A share of the German load can be moved in time within a shifting window (lossless, energy balanced per window). Scenario assumptions: shiftable shares of 5 %, 10 % and 20 %, a daily window (one weekly case) and zero cost of enabling DR, so the DR savings are an upper bound. 15 cases, 3-hourly 2019. Free daily DR lowers system cost by 0.36 / 0.68 / 0.99 bn EUR/a without a CO2 limit, 0.60 / 1.12 / 1.75 at the 50 % cap and 0.76 / 1.40 / 2.38 at the 20 % cap (5 / 10 / 20 % shiftable). The stationary battery falls from 52.1 to 0 GWh at the 50 % cap and from 263.6 to 162.2 GWh at the 20 % cap. At the 20 % cap, 10 % shiftable within a week saves 3.86 bn EUR/a, more than 20 % within a day, and without a battery 10 % daily DR saves 2.74 bn EUR/a but does not fully replace the battery (+0.74 bn EUR/a versus battery without DR). Peak net load rises with DR (75.9 GW to 90-91 GW at 20 %), and curtailment rises at the 20 % cap. Two hourly spot checks put the 3-hourly system cost within 0.21 %. Paper model.

![Demand response](figures/demand_response.png)

## v0.9.0: electric vehicles, smart charging and V2G (details in [docs/EV.md](docs/EV.md))
A scenario fleet of 15 million battery-electric cars (36.73 TWh/yr driving consumption) is added to the power model, with mobility profiles from BASt traffic counts (Zenodo 16964996, CC BY 4.0). 16 cases, 3-hourly 2019. Unmanaged charging adds 3.14 / 4.52 / 5.37 bn EUR/a (no CO2 limit / 50 % cap / 20 % cap). Smart charging saves 1.51 / 2.93 / 3.75 bn EUR/a versus unmanaged, and V2G saves 2.27 / 4.31 / 5.43 bn EUR/a. At the 20 % cap, V2G costs 0.057 bn EUR/a less than the system without EVs (3-hourly result) and cuts stationary batteries from 263.6 to 90.9 GWh. If only half the cars use V2G and the rest charge unmanaged, the 20 % cap result (48.46 bn EUR/a) is slightly worse than smart charging alone (47.86). Vehicle and charger costs are excluded, and smart charging raises the peak EV grid draw to 46-67 GW (19.4 GW unmanaged). Two hourly spot checks put the 3-hourly system cost within 0.21 %. Paper model.

![Electric vehicles](figures/ev_flexibility.png)

## v0.8.0: sector coupling, heat pumps and hot-water tanks (details in [docs/HEAT.md](docs/HEAT.md))
Building heat (572.87 TWh_th/yr: space heating and hot water, When2Heat 2019 profiles scaled to the 2015 demand level, a proxy) is coupled to the power model through air-source heat pumps with a temperature-dependent COP, gas boilers, resistive heaters and hot-water tanks. 14 cases, 3-hourly 2019, with a joint CO2 cap on power-sector gas and gas boilers. Without a CO2 limit no heat pumps are built. With variable COP, heat pumps supply 59.9 % of heat at the 50 % joint cap and 82.3 % at the 20 % cap, and cut the cost of meeting the cap by 4.63 bn EUR/a (75.25 -> 70.63) and 18.99 bn EUR/a (107.11 -> 88.12). Small decentral tanks are never built. Large central tanks at the 20 % cap (14.26 TWh, no siting or network cost) cut cost further to 74.11 bn EUR/a. A constant COP makes heat pumps look cheaper than they are (-0.56 / -1.98 bn EUR/a). A check against hourly solves for 5 cases puts the 3-hourly system cost within 0.81 %. Paper model.

![Sector coupling](figures/heat_sector_coupling.png)

## v0.7.0: hydrogen sensitivity (details in [docs/HYDROGEN.md](docs/HYDROGEN.md))
Electrolyser capex (0.5x–1.5x) and LHV efficiency (55–75 %), H2 store type (underground cavern vs steel tank incl. compressor, 29.4x cost ratio from technology-data v0.16.0), and industrial H2 demand (0–100 TWh_H2/yr flat load buffered by the H2 store), full hourly 2019 at the 10 % CO2 cap (and 5 % CO2 cap for store type). Halving electrolyser capex nearly doubles electrolysis (11.5 -> 21.2 GW_e) and saves 3.89 EUR/MWh; capex moves system cost nearly 3x more than efficiency (6.12 vs 2.22 EUR/MWh). Switching from caverns to steel tanks eliminates power-only H2 completely (+2.15 bn EUR/a at 10 % CO2, +5.81 bn EUR/a at 5 % CO2) and raises industrial H2 LCOH at 50 TWh_H2/yr from 3.75 to 6.50 EUR/kg (+6.02 bn EUR/a). Adding 20–100 TWh_H2/yr with caverns costs 3.51–3.83 EUR/kg incremental (shadow 3.59–4.41 EUR/kg) and shrinks fuel cells (8.66 -> 0.68 GW_e) as flexible electrolysis absorbs surplus and ramps down in dark calm periods. Paper model.

![Hydrogen sensitivity](figures/hydrogen_sensitivity.png)

## v0.6.0: discount-rate sensitivity (details in [docs/DISCOUNT_RATE.md](docs/DISCOUNT_RATE.md))
Real discount rate 3-12 % (7 % = baseline) with no CO2 limit and fixed 40 % and 10 % caps, battery + H2, full hourly 2019. Without a limit, a 12 % rate builds almost no wind or solar (3.5 GW vs 108 GW at 3 %) and CO2 rises from 64.5 to 168.2 Mt. Under a cap the build barely moves, but the decarbonisation premium rises from 3.3 to 27.9 EUR/MWh (40 % cap) and from 20.0 to 71.1 EUR/MWh (10 % cap); the cost of capital mainly reprices the capped build. Paper model; rates are scenarios.
## v0.4.0: BESS sizing sensitivity (details in [docs/BESS_SIZING.md](docs/BESS_SIZING.md))
Battery capex from -50 % to +50 % at the 40 % and 20 % CO2 caps, full hourly 2019. From -50 % to +50 % capex the optimal battery energy falls 223 -> 44 GWh (40 % cap) and 577 -> 198 GWh (20 % cap), and the optimal duration falls 10.4 -> 5.7 h and 14.5 -> 8.0 h, while cycles rise (127 -> 226 and 96 -> 176 per year). The duration optimum is flat on the long side (8-12 h within 0.21 EUR/MWh at the 20 % cap), but a fixed 2 h battery costs +1.35 / +5.24 EUR/MWh. Paper model.

![BESS sizing sensitivity](figures/bess_sizing_sensitivity.png)

## v0.3.0: CO2 price instead of a CO2 cap (details in [docs/CO2_PRICE.md](docs/CO2_PRICE.md))
The battery system re-optimised at CO2 prices of 0-500 EUR/t, and battery + H2 at 100-1000 EUR/t (full hourly 2019), with the
system cost reported without the carbon payment.

![CO2 price response](figures/co2_price_response.png)

- **Emissions fall from 89.8 Mt (0 EUR/t) to 60.2 (100), 44.3 (200), 22.9 (500) and 6.7 Mt (1000 EUR/t, with H2).** Diminishing returns: -33% over the first 100 EUR/t.
- **Resource cost rises slowly:** 67.8 -> 70.2 -> 75.0 -> 89.1 -> 111.0 EUR/MWh at those prices; the average resource cost per tonne abated is 41 / 78 / 157 EUR/t at 100 / 200 / 500 EUR/t.
- **H2 is not built up to 500 EUR/t;** it appears only at higher prices (13.6 GW electrolysis at 1000 EUR/t).
- **Price and cap are equivalent:** re-solved at five cap shadow prices, emissions match the cap runs within 0.03 Mt and cost within 0.01 EUR/MWh.

## Run it
```bash
python -m venv .venv && source .venv/bin/activate
pip install -e . pytest          # PyPSA, HiGHS (highspy), pandas, matplotlib
pytest -q                        # 115 tests, about 1-2 min

pypsalab run --co2-cap-mt 18 --hydrogen            # one full hourly-year solve (1-3 min), prints a JSON summary
pypsalab run --step-hours 3 --co2-cap-mt 18        # 3-hour blocks, about 15 s (system cost within 0.5% of the hourly result at -80%: 94.3 vs 94.8 EUR/MWh)
pypsalab sweep --out results                       # the 16-solve sweep behind the results (~30 min)
pypsalab co2-price --out results --exact           # v0.3.0 CO2 price sweep + equivalence check, resumable (~25 min)
pypsalab bess-sizing                               # v0.4.0 BESS sizing sensitivity, resumable (~35 min)
pypsalab gas-price                                 # v0.5.0 gas price sensitivity, resumable (~50 min)
pypsalab discount-rate                             # v0.6.0 discount-rate sensitivity, resumable (~45 min)
pypsalab hydrogen                                  # v0.7.0 hydrogen sensitivity (capex/eff, cavern vs tank, industry H2, ~35 min)
pypsalab heat                                      # v0.8.0 sector coupling: heat pumps + hot-water tanks, 14 solves, 3-hourly (~15 min)
pypsalab ev                                        # v0.9.0 electric vehicles: unmanaged, smart charging and V2G, 16 solves, 3-hourly (~7 min)
pypsalab dr                                        # v0.10.0 demand response: shiftable load share vs battery, 15 solves, 3-hourly (~6 min)
pypsalab clusters                                  # v0.11.0 network clustering: 1, 5 and 10 nodes, 5 solves, 6-hourly (~21 min)
pypsalab market-value                              # v0.12.0 renewable market value vs penetration, 36 cases, hourly
pypsalab plots --results results --out figures
python scripts/make_results_md.py                  # regenerate docs/RESULTS.md from results/sweep.csv
python scripts/run_weather_years.py                # v0.2.0 weather-year study, resumable (~40 min); then scripts/weather_years_report.py
python scripts/fetch_data.py                       # optional: re-download sources and rebuild data/processed, data/costs
```
Python API: `from pypsalab.model import Config, run; from pypsalab.metrics import summarise`.

## Repository layout
```
src/pypsalab/   data.py  costs.py  model.py  metrics.py  scenarios.py  plots.py  weather_years.py  co2_price.py  hydrogen.py  heat.py  ev.py  dr.py  clusters.py  cluster_plots.py  market_value.py  cli.py
data/           processed/de_hourly_2015_2019.csv (OPSD extract)  costs/costs_2030_subset.csv (technology-data extract)  heat/de_heat_2019.csv (When2Heat extract)  mobility/bast_pkw_week_hourly.csv (BASt passenger-car profile)  grid/ (PyPSA-Eur grid, ERA5 proxies, Natural Earth cities)
results/        sweep.csv and featured dispatch files
figures/        PNGs used in this README and docs/RESULTS.md
docs/           RESULTS.md  WEATHER_YEARS.md  CO2_PRICE.md  HYDROGEN.md  HEAT.md  EV.md  DEMAND_RESPONSE.md  CLUSTERS.md  MARKET_VALUE.md  ASSUMPTIONS.md  CI_EXAMPLE.md
tests/          115 pytest tests
```

## Assumptions (full list in [docs/ASSUMPTIONS.md](docs/ASSUMPTIONS.md))
- 2019 load and weather, no demand growth or electrification; greenfield (no existing plants, hydro or biomass).
- 2030 technology costs from technology-data v0.16.0 (EUR2025), 7% discount rate, gas at 28.4 EUR/MWh_th, no CO2 price (CO2 enters through the cap).
- OPSD capacity factors are realised generation / capacity: they include historical curtailment, so they are a proxy for the resource.
- Offshore wind limited to 70 GW (policy target, not a physical potential); onshore wind, solar and the H2 store are not limited.

## Limitations
- Most features use a single node; v0.11.0 adds a clustered German grid. No imports/exports, no neighbours, no transmission costs. Real prices, congestion and cross-border flows are out of scope.
- Linear program with perfect foresight: no unit commitment, ramping, reserves or forecast errors. Scarcity prices and storage revenues are therefore idealised.
- The v0.1.0 headline results use one weather year (2019); v0.2.0 shows the spread over five years (2015-2019), which still does not cover rare 1-in-20 or 1-in-50 years. OPSD profiles are realised generation / capacity (offshore saturates in 2015-2017).
- Offshore grid-connection costs, land-use limits, the transport sector, and existing assets are not modelled. Building heat is included from v0.8.0 (docs/HEAT.md).
- Not financial or policy advice; the numbers describe this stylised model, not the actual German system.

## Roadmap
Done: v0.2.0 weather-year comparison; v0.3.0 CO2 price sweep; v0.4.0 BESS sizing sensitivity; v0.5.0 gas price sensitivity; v0.6.0 discount-rate sensitivity; v0.7.0 hydrogen sensitivity; v0.8.0 sector coupling (heat pumps + hot-water tanks); v0.9.0 electric vehicles (smart charging, V2G); v0.10.0 demand response (shiftable load share vs battery); v0.11.0 network clustering (1, 5 and 10 nodes); v0.12.0 renewable market value and cannibalisation. Next features, roughly in order: multi-node DE + neighbours with transfer
capacities (deferred: OPSD lacks licence-clean neighbour capacities/profiles);
modelling to generate alternatives; rolling-horizon dispatch; reserves co-optimisation; scenario dashboard.

## Data and licences
Code: MIT (see `LICENSE`). Data extracts: Open Power System Data time series (CC BY 4.0, https://data.open-power-system-data.org/time_series/,
version 2020-10-06; load from the ENTSO-E Transparency Platform); PyPSA technology-data v0.16.0
(https://github.com/PyPSA/technology-data, DOI 10.5281/zenodo.3994163; the table carries per-row sources, other licences may apply to the underlying inputs).
Heat demand and heat-pump COP (v0.8.0): Open Power System Data, When2Heat, version 2023-07-27 (CC BY 4.0,
https://data.open-power-system-data.org/when2heat/2023-07-27, DOI 10.25832/when2heat/2023-07-27).
EV mobility profile (v0.9.0): Week-Hourly vehicle activity profiles for Germany based on BASt measurements, Zenodo record 16964996,
version 2025-08-13 (CC BY 4.0, https://zenodo.org/records/16964996).
German transmission grid (v0.11.0): Prebuilt Electricity Network for PyPSA-Eur based on OpenStreetMap Data, v0.1,
Zenodo [10.5281/zenodo.12799202](https://doi.org/10.5281/zenodo.12799202), ODbL 1.0, © OpenStreetMap contributors;
that licence also covers the derived clustering maps and corridor results. Regional weather (v0.11.0): ERA5 via Open-Meteo
(CC BY 4.0). City population proxy: Natural Earth (public domain). See [data/grid/README.md](data/grid/README.md).
