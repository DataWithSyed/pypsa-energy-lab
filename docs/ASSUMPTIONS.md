# Assumptions and data (v0.1.0)

Everything below is an input to the model, not a finding. Change `src/pypsalab/model.py::Config`
or the data files to test other assumptions.

## Demand and weather
| Item | Value | Source |
|---|---|---|
| Load | German actual load, hourly, 2019 (490.5 TWh, peak 76 GW) | Open Power System Data (OPSD) time series 2020-10-06, from ENTSO-E Transparency Platform; CC BY 4.0 |
| Solar PV capacity factor | OPSD `DE_solar_profile` = reported generation / installed capacity, 2019 mean 9.6% | OPSD, CC BY 4.0 |
| Onshore wind capacity factor | OPSD `DE_wind_onshore_profile`, 2019 mean 25.8% | OPSD |
| Offshore wind capacity factor | OPSD `DE_wind_offshore_profile`, 2019 mean 51.1% | OPSD |
| Gap handling | 324 missing cells (2015-2019) linearly interpolated or edge-filled (2019: 25 hours of solar/wind at the end of the year) | `src/pypsalab/data.py` |

The OPSD profiles are *realised* generation divided by capacity, so they contain the historical
curtailment, outages and the part-year ramp-up of new capacity. They are a proxy for
resource-only capacity factors (typically a slight underestimate).
Demand is **not** grown for electrification: it is the 2019 load, as is.

## Technology costs
PyPSA technology-data **v0.16.0**, `outputs/costs_2030.csv` (EUR2025). The 46 rows used are
in `data/costs/costs_2030_subset.csv`, each with the upstream source string. Annualisation:
`(annuity(7%, lifetime) + FOM%) x investment`. Key values (EUR2025):

| Technology | Investment | FOM | Lifetime | Other |
|---|---|---|---|---|
| Onshore wind | 1383 EUR/kW | 1.2%/a | 30 a | VOM 1.8 EUR/MWh |
| Offshore wind | 2115 EUR/kW | 2.3%/a | 30 a | no grid-connection cost (see limitations) |
| Solar PV (utility + rooftop mix) | 683 EUR/kW | 1.9%/a | 40 a | |
| CCGT | 1109 EUR/kW | 3.3%/a | 25 a | efficiency 58%, VOM 5.6 EUR/MWh |
| OCGT | 581 EUR/kW | 1.8%/a | 25 a | efficiency 41%, VOM 6.0 EUR/MWh |
| Battery inverter | 214 EUR/kW | 0.34%/a | 10 a | 96% each way (round trip 92.2%) |
| Battery storage | 190 EUR/kWh | 0 | 25 a | no self-discharge, cyclic state of charge |
| Electrolysis | 1886 EUR/kW_e | 4%/a | 25 a | efficiency 62.2% (LHV) |
| H2 underground store | 2.67 EUR/kWh | 0 | 100 a | cyclic; no geological limit imposed |
| Fuel cell | 1469 EUR/kW_e | 5%/a | 10 a | efficiency 50% |
| Natural gas | 28.4 EUR/MWh_th fuel, 0.198 tCO2/MWh_th | | | |

## Model structure
- One German bus (copper plate), greenfield (no existing plants), one year of hourly snapshots.
- Linear program (no unit commitment, no ramping), perfect foresight, HiGHS interior point + crossover.
- Offshore wind is limited to 70 GW (the 2045 target in the German offshore wind act, a *policy* limit
  rather than a physical potential). Onshore wind and solar are unconstrained.
- Load shedding is available at 10,000 EUR/MWh; any use is reported (`unserved_twh`).
- No CO2 price unless stated; CO2 limits are annual caps on gas-fired emissions (no upstream emissions,
  no embodied emissions).
- Electricity prices are the dual variables of the nodal balance (shadow prices) in EUR/MWh.
