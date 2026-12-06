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

## Run it
```bash
python -m venv .venv && source .venv/bin/activate
pip install -e . pytest          # PyPSA, HiGHS (highspy), pandas, matplotlib
pytest -q                        # 26 tests, about 15 s

pypsalab run --co2-cap-mt 18 --hydrogen            # one full hourly-year solve (1-3 min), prints a JSON summary
pypsalab run --step-hours 3 --co2-cap-mt 18        # 3-hour blocks, about 15 s (system cost within 0.5% of the hourly result at -80%: 94.3 vs 94.8 EUR/MWh)
pypsalab sweep --out results                       # the 16-solve sweep behind the results (~30 min)
pypsalab plots --results results --out figures
python scripts/make_results_md.py                  # regenerate docs/RESULTS.md from results/sweep.csv
python scripts/fetch_data.py                       # optional: re-download sources and rebuild data/processed, data/costs
```
Python API: `from pypsalab.model import Config, run; from pypsalab.metrics import summarise`.

## Repository layout
```
src/pypsalab/   data.py  costs.py  model.py  metrics.py  scenarios.py  plots.py  cli.py
data/           processed/de_hourly_2015_2019.csv (OPSD extract)  costs/costs_2030_subset.csv (technology-data extract)
results/        sweep.csv and featured dispatch files
figures/        PNGs used in this README and docs/RESULTS.md
docs/           RESULTS.md  ASSUMPTIONS.md  CI_EXAMPLE.md
tests/          26 pytest tests
```

## Assumptions (full list in [docs/ASSUMPTIONS.md](docs/ASSUMPTIONS.md))
- 2019 load and weather, no demand growth or electrification; greenfield (no existing plants, hydro or biomass).
- 2030 technology costs from technology-data v0.16.0 (EUR2025), 7% discount rate, gas at 28.4 EUR/MWh_th, no CO2 price (CO2 enters through the cap).
- OPSD capacity factors are realised generation / capacity: they include historical curtailment, so they are a proxy for the resource.
- Offshore wind limited to 70 GW (policy target, not a physical potential); onshore wind, solar and the H2 store are not limited.

## Limitations
- Single node: no grid, no imports/exports, no neighbours, no transmission costs. Real prices, congestion and cross-border flows are out of scope.
- Linear program with perfect foresight: no unit commitment, ramping, reserves or forecast errors. Scarcity prices and storage revenues are therefore idealised.
- One weather year (2019): capacity needs for rare low-wind years are not captured (see roadmap: weather-year comparison).
- Offshore grid-connection costs, land-use limits, heat and transport sectors, and existing assets are not modelled.
- Not financial or policy advice; the numbers describe this stylised model, not the actual German system.

## Roadmap
Next features, roughly in order (one per release): weather-year comparison 2015-2019; multi-node DE + neighbours with transfer
capacities; CO2-price sweep; BESS sizing sensitivity; gas-price and discount-rate sensitivities; sector coupling (heat pumps, EVs);
demand response; modelling to generate alternatives; rolling-horizon dispatch; reserves co-optimisation; scenario dashboard.

## Data and licences
Code: MIT (see `LICENSE`). Data extracts: Open Power System Data time series (CC BY 4.0, https://data.open-power-system-data.org/time_series/,
version 2020-10-06; load from the ENTSO-E Transparency Platform); PyPSA technology-data v0.16.0
(https://github.com/PyPSA/technology-data, DOI 10.5281/zenodo.3994163; the table carries per-row sources, other licences may apply to the underlying inputs).
