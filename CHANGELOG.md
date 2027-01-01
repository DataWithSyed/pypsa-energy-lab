# Changelog

## [0.12.0] - 2027-01-01
### Added
- Renewable market value and cannibalisation (backlog 12): pypsalab.market_value and pypsalab market-value.
  Prescribed solar, onshore-wind and mixed portfolios with and without batteries; profile and delivered value factors,
  curtailment, cost recovery and finite-difference avoided costs.
- 36 full-year hourly 2019 cases and a matching 3-hourly check; docs/MARKET_VALUE.md, figures/market_value.png.

## [0.11.0] - 2026-12-31
### Added
- Network clustering (backlog 11): German transmission grid from the PyPSA-Eur OpenStreetMap network (ODbL), module `pypsalab.clusters` and CLI subcommand `pypsalab clusters`.
  - 1, 5 and 10 nodes with linearised power flow, plus copper-plate cases for 5 and 10 nodes; full-year 2019 at 6-hourly resolution, no CO2 limit.
  - Regional wind and solar are calibrated proxies from ERA5; demand is distributed by transmission-bus count as a proxy.
  - System cost with the grid: 33.051 / 33.314 / 33.448 bn EUR/a; CO2 87.53 / 94.03 / 96.84 Mt/a (1 / 5 / 10 nodes).
  - Time-limited, resumable sequential solves; only optimal solutions are saved. Optional representative weeks.
- Results `results/clusters_6h/`, 3-hourly check `results/clusters_sweep.csv`, figure `figures/network_clusters.png`, docs `docs/CLUSTERS.md`.
- 28 tests (`tests/test_clusters.py`). CO2-cap results are deferred.


## [0.10.0] - 2026-12-27
### Added
- Demand response (backlog 10): a shiftable share of load as a flexibility option versus battery, module `pypsalab.dr` and CLI subcommand `pypsalab dr` (default 3-hourly).
  - DR is a generator bounded by +/- share x load, with an energy balance per shifting window (local calendar day, or ISO week). Lossless, no shedding.
  - Scenario assumptions: shiftable shares 5 / 10 / 20 %, daily window (one weekly case), zero enabling cost. Free DR is an upper bound on its value.
  - 15 cases at 3-hourly resolution. Savings versus no DR: 0.36 / 0.68 / 0.99 bn EUR/a (no CO2 limit), 0.60 / 1.12 / 1.75 (50 % cap), 0.76 / 1.40 / 2.38 (20 % cap). Battery 52.1 -> 0 GWh at the 50 % cap (20 % share) and 263.6 -> 162.2 GWh at the 20 % cap. Weekly window, 10 % share, 20 % cap: -3.86 bn EUR/a. No battery, 10 % daily DR, 20 % cap: -2.74 bn EUR/a versus no battery and no DR, still +0.74 bn EUR/a versus battery without DR.
  - Peak net load rises with DR (75.9 to 90-91 GW at 20 %); VRE curtailment rises at the 20 % cap (106.7 -> 114.2 TWh).
  - Hourly spot check for 2 cases (`results/dr_resolution_check.csv`): 3-hourly system cost within 0.21 %.
- Results `results/dr_sweep.csv`, `results/dr_comparison.csv`, figure `figures/demand_response.png`, docs `docs/DEMAND_RESPONSE.md`.
- 6 tests (`tests/test_dr.py`).

### Fixed
- In `dr_comparison.csv`, the no-battery cases are compared with the no-battery, no-DR case instead of the case with a battery.

## [0.9.0] - 2026-12-26
### Added
- Electric vehicles (backlog 9): unmanaged charging, smart charging and V2G, module `pypsalab.ev` and CLI subcommand `pypsalab ev` (default 3-hourly).
  - Mobility profiles from BASt passenger-car counts, *Week-Hourly vehicle activity profiles for Germany based on BASt measurements*, Zenodo 16964996, version 2025-08-13 (CC BY 4.0), in `data/mobility/`. Driving profile, plug-in availability and a 07:00 minimum state of charge follow the PyPSA-Eur transport method.
  - Scenario fleet of 15 million BEVs (one case with 30 million): 36.73 TWh/yr driving consumption. Vehicle, charger and degradation costs excluded.
  - 16 cases at 3-hourly resolution. Unmanaged charging adds 3.14 / 4.52 / 5.37 bn EUR/a (no CO2 limit / 50 % cap / 20 % cap). Smart charging saves 1.51 / 2.93 / 3.75 bn EUR/a and V2G 2.27 / 4.31 / 5.43 bn EUR/a versus unmanaged. At the 20 % cap V2G is 0.057 bn EUR/a below the no-EV system (3-hourly only). With half the cars on V2G and half unmanaged, the 20 % cap cost is slightly above smart charging alone.
  - Hourly spot check for 2 cases (`results/ev_resolution_check.csv`): 3-hourly system cost within 0.21 %; V2G energy and stationary battery capacity differ by 5.3 % and 11.8 % in `v2g_cap020`.
- Results `results/ev_sweep.csv`, `results/ev_comparison.csv`, figure `figures/ev_flexibility.png`, docs `docs/EV.md`.
- 8 tests (`tests/test_ev.py`).

### Fixed
- The CO2 cap is now applied to the no-EV reference cases as well (an early return skipped it in the draft; caught before release).

## [0.8.0] - 2026-12-25
### Added
- Sector coupling (backlog 8): building heat with air-source heat pumps and hot-water tanks, module `pypsalab.heat` and CLI subcommand `pypsalab heat` (default 3-hourly).
  - Heat demand and temperature-dependent COP from Open Power System Data When2Heat v2023-07-27 (CC BY 4.0). The 2019 profiles are scaled with the 2015 annual demand by building type (proxy): 482.95 TWh space + 89.92 TWh water. One missing hour at the DST switch is interpolated. Extract in `data/heat/de_heat_2019.csv`.
  - Space and water heat buses with decentral gas boilers, resistive heaters, air-source heat pumps (radiator COP for space, water COP for water; thermal-output rating) and optional hot-water tanks. Heat-pump and tank costs from technology-data v0.16.0. Power-sector gas and gas boilers share one joint CO2 cap (50 % and 20 % of the unconstrained boiler-only joint emissions, 191.20 Mt).
  - 14 cases at 3-hourly resolution (2,920 snapshots): without a CO2 limit no heat pumps are built (63.31 bn EUR/a, 191.20 Mt). With variable COP, heat pumps supply 59.9 % of heat at the 50 % cap and 82.3 % at the 20 % cap, and lower system cost by 4.63 bn EUR/a (75.25 -> 70.63) and 18.99 bn EUR/a (107.11 -> 88.12). Small decentral tanks (527.91 EUR/kWh, 2.1 %/h standing loss) are never built. Large central tanks at the 20 % cap build 14.26 TWh and cut cost to 74.11 bn EUR/a (-14.01 bn vs small tanks). A constant demand-weighted COP overstates heat pumps: cost is lower by 0.56 bn EUR/a (50 % cap) and 1.98 bn EUR/a (20 % cap).
  - Resolution check against hourly solves for 5 cases (`results/heat_resolution_check.csv`): 3-hourly system cost is 0.26-0.81 % lower, and the 20 % cap saving is 18.90 bn EUR/a hourly vs 18.99 bn EUR/a 3-hourly.
- Results CSVs (`results/heat_sweep.csv`, `results/heat_comparison.csv`, `results/heat_technology_costs.csv`, `results/heat_resolution_check.csv`), figure `figures/heat_sector_coupling.png`, docs `docs/HEAT.md` and `data/heat/README.md`, updated `README.md` and `docs/RESULTS.md`, and 6 tests (`tests/test_heat.py`, 56 tests total).

## [0.7.0] - 2026-12-24
### Added
- Hydrogen sensitivity module (`pypsalab.hydrogen`) and CLI subcommand (`pypsalab hydrogen`) covering three studies at full hourly 2019 resolution (14 solves, anchored at the 10 % CO2 cap = 8.98 Mt):
  - Electrolyser capex (0.5x–1.5x) and LHV efficiency (55–75 %) sensitivity: capex shifts system cost by 6.12 EUR/MWh (102.74–108.86 EUR/MWh, LCOH 2.72–4.14 EUR/kg), nearly 3x the efficiency swing of 2.22 EUR/MWh (105.22–107.44 EUR/MWh).
  - H2 store type comparison using PyPSA technology-data v0.16.0 DEA entries: underground salt cavern (`hydrogen storage underground`, 2.6741 EUR/kWh, 187.4 EUR/MWh/a) vs steel tank incl. compressor (`hydrogen storage tank type 1 including compressor`, 60.0469 EUR/kWh, 5,507.5 EUR/MWh/a, 29.4x). Steel tanks eliminate power-only H2 completely (+2.15 bn EUR/a at 10 % CO2, +5.81 bn EUR/a at 5 % CO2) and raise industrial H2 LCOH at 50 TWh_H2/yr from 3.75 to 6.50 EUR/kg (+6.02 bn EUR/a).
  - Industrial H2 demand (0, 20, 50, 100 TWh_H2/yr flat load on H2 bus, flexibly buffered via H2 store): average incremental cost 3.51–3.83 EUR/kg (marginal shadow price 3.59–4.41 EUR/kg), +13.8 to +77.5 GW VRE, and fuel-cell capacity shrinks from 8.66 to 0.68 GW_e as flexible electrolysis replaces re-electrification.
- Added `hydrogen storage tank type 1 including compressor` to `COST_TECHS` and rebuilt `data/costs/costs_2030_subset.csv`.
- Results CSVs (`results/hydrogen_sweep.csv`, `results/hydrogen_store_comparison.csv`, `results/hydrogen_industry_demand.csv`, `results/hydrogen_store_costs.csv`), 4-panel figure (`figures/hydrogen_sensitivity.png`), documentation (`docs/HYDROGEN.md`, updated `docs/RESULTS.md` and `README.md`), and 8 unit/integration tests (`tests/test_hydrogen.py`, 50 tests total).

All notable changes to this project. Dates are real commit dates.

## [0.6.0] - 2026-12-20
### Added
- Discount-rate (WACC) sensitivity (backlog 6): `pypsalab.discount_rate` solves real rates 3/5/7/10/12 % with no CO2 limit and fixed 40 % (35.93 Mt) and 10 % (8.98 Mt) caps, battery + H2; annualised cost table, mix table, decarbonisation premium, average and marginal abatement cost. CLI `pypsalab discount-rate`, `results/discount_rate_*.csv` (15 solves), `figures/discount_rate_sensitivity.png`, `docs/DISCOUNT_RATE.md`; 4 new tests (42 in total).
### Findings
- No limit: 3 -> 12 % raises system cost 55.90 -> 79.91 EUR/MWh; wind + solar 108 -> 3.5 GW; CO2 64.5 -> 168.2 Mt.
- Capped builds barely move; the premium rises 3.29 -> 27.93 (40 %) and 19.97 -> 71.08 EUR/MWh (10 %), the shadow price 135 -> 492 and 534 -> 1,212 EUR/t. Average abatement cost is not comparable across rates because the unconstrained reference changes.

## [0.5.0] - 2026-12-19
### Added
- Gas price sensitivity (backlog 5): `pypsalab.gas_price` solves 14/20/28.42/36/48/60 EUR/MWh_th with no CO2 limit and fixed 40 % (35.93 Mt) and 10 % (8.98 Mt) caps, battery + H2; decarbonisation premium, average and marginal abatement cost. CLI `pypsalab gas-price`, `results/gas_price_sweep.csv` (18 solves), `results/gas_price_decarbonisation.csv`, `figures/gas_price_sensitivity.png`, `docs/GAS_PRICE.md`; 2 new tests (38 in total).
### Findings
- No limit: 14 -> 60 EUR/MWh_th raises system cost 47.8 -> 89.2 EUR/MWh and cuts CO2 180 -> 50 Mt (wind/solar 0 -> 146 GW).
- Under binding caps the build is gas-price invariant; the premium falls 25.8 -> 1.4 (40 %) and 57.5 -> 20.4 EUR/MWh (10 %), the shadow price 354 -> 121 and 922 -> 690 EUR/t.

## [0.4.0] - 2026-12-18
### Added
- BESS sizing sensitivity (backlog 4): `pypsalab.bess_sizing` scales the battery's annualised capital cost (energy + inverter) by 0.5-1.5 at the 40 % and 20 % CO2 caps, with power and energy sized separately (optimal duration as outcome); fixed-duration runs at 2/4/6/8/10/12 h; cycles, arbitrage revenue per kW and annualised cost per kW. CLI `pypsalab bess-sizing`, `results/bess_sizing.csv` (22 solves), `figures/bess_sizing_sensitivity.png`, `docs/BESS_SIZING.md`; 2 new tests (36 in total).
### Findings
- From -50 % to +50 % capex, battery energy falls 223 -> 44 GWh (40 % cap) and 577 -> 198 GWh (20 % cap); optimal duration 10.4 -> 5.7 h and 14.5 -> 8.0 h; cycles 127 -> 226 and 96 -> 176 per year. System cost -3.17/+1.59 and -8.23/+5.06 EUR/MWh.
- The duration optimum is flat on the long side (8-12 h within 0.21 EUR/MWh at the 20 % cap) but 2 h costs +1.35 / +5.24 EUR/MWh. Revenue per kW equals annualised cost per kW in every run (free-entry LP).

## [0.3.0] - 2026-12-17
### Added
- CO2 price sweep (backlog 3): `pypsalab.co2_price` with a checkpointed sequential sweep (battery 0-500 EUR/t, battery + H2 100-1000 EUR/t,
  full hourly 2019), system cost excluding the carbon payment, comparison with the cap sweep's shadow prices
  (interpolated and exact re-solves at the shadow price), CLI `pypsalab co2-price [--exact]`, `figures/co2_price_response.png`,
  `results/co2_price_sweep.csv`, `co2_price_vs_cap.csv`, `co2_price_exact_check.csv`, `docs/CO2_PRICE.md`; 2 new tests (34 in total).
### Findings
- Emissions 89.8 / 60.2 / 44.3 / 22.9 Mt at 0 / 100 / 200 / 500 EUR/t and 6.7 Mt at 1000 EUR/t (battery + H2); resource cost
  67.8 / 70.2 / 75.0 / 89.1 / 111.0 EUR/MWh. H2 is not built up to 500 EUR/t.
- A price equal to a cap's shadow price reproduces the cap's emissions within 0.03 Mt (five checks); gaps of up to 2.6 Mt in the
  interpolated comparison are interpolation error on the convex curve.

## [0.2.0] - 2026-12-07
### Added
- Weather-year comparison: the three headline scenarios (unconstrained, -80% CO2 with battery, zero CO2 with battery + H2) re-run
  for 2015-2019 at full hourly resolution, with the load scaled to the 2019 annual energy and absolute CO2 caps.
- Design-year regret matrix (-80% CO2): every year's build operated in every other weather year with fixed capacities,
  re-optimised dispatch and load shedding at VOLL (25 runs).
- Offshore capacity-factor re-level check for the OPSD offshore-profile saturation in 2015-2017.
- `pypsalab.weather_years`, `scripts/run_weather_years.py` (resumable), `scripts/weather_years_report.py`, `docs/WEATHER_YEARS.md`,
  3 figures, `results/weather_years*.csv`; 6 new tests (32 in total).
- `Config.offwind_cf_scale`; the battery inverter constraint is skipped for fixed-capacity (dispatch-only) runs.
### Findings
- Weather alone moves the optimal system cost by 5.4% (unconstrained), 8.4% (-80%) and 7.7% (zero CO2) of the mean; the technology mix
  moves more (onshore wind 14.9-49.4 GW at -80%). A system built for one year can leave up to 12.5 TWh unserved in another.

## [0.1.0] - 2026-12-06
### Added
- `pypsalab` package: data loader (OPSD 2015-2019 German load and wind/solar capacity factors),
  technology-data v0.16.0 cost loader, single-node German greenfield capacity-expansion model in PyPSA
  solved with HiGHS (onshore/offshore wind, solar, CCGT, OCGT, battery with tied inverter,
  hydrogen chain), CO2 cap / CO2 price options.
- Metrics: optimal capacities, dispatch, curtailment, system cost, CO2, LCOE (plant and dispatched),
  market value and value factor, CO2 shadow price, settlement identity, battery cycles/revenue.
- `pypsalab` CLI: `run`, `sweep`, `plots`.
- CO2-cap sweep across three storage configurations (no storage, battery, battery + H2), results in
  `results/sweep.csv`, figures in `figures/`, write-up in `docs/RESULTS.md`.
- 26 pytest tests (data sanity, cost formulas, model balances, zero-profit and settlement identities).
- Docs: `docs/ASSUMPTIONS.md`, `docs/CI_EXAMPLE.md`.
