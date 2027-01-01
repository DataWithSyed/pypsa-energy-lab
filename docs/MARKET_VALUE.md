# Renewable market value and cannibalisation (v0.12.0)

Backlog item 12. Module pypsalab.market_value, CLI pypsalab market-value.
This is a stylised paper model, not a forecast or investment advice.

## Experiment

Renewable capacity is prescribed for three portfolios (**scenario assumptions**): solar only, onshore wind only,
and a mix with half of the available renewable energy from each. Available annual energy is set to 0, 20, 40, 60,
80 or 100 % of annual demand. Each case is solved without storage and with an optimally sized battery.
CCGT and OCGT capacities are re-optimised in every case. Offshore wind and hydrogen are excluded to isolate the effect.
The published baseline has no CO2 price or CO2 cap. Prescribed capacity can exceed the cost-optimal amount,
and no land-use limit is applied.

There are 36 rows per resolution. The identical zero-renewable case is solved only once per storage option and
reused across portfolios, giving 32 sequential solves. Published results use the **full hourly year 2019**.

## Data

* Open Power System Data, Time series 2020-10-06, 60-minute single-index file (CC BY 4.0):
  https://data.open-power-system-data.org/time_series/ . German load is from ENTSO-E Transparency Platform.
  OPSD wind and solar capacity factors are **proxies** for resource availability because they are realised
  generation divided by capacity and include historical curtailment.
* Costs: PyPSA technology-data v0.16.0, outputs/costs_2030.csv, EUR2025, 7 % discount rate.
  https://github.com/PyPSA/technology-data/tree/v0.16.0

## Metrics

All sums use snapshot weights. The price is the shadow price of the German electricity balance.

* **Available-profile value factor:** price weighted by the renewable capacity-factor profile, divided by the
  time-weighted mean price. It is defined at zero capacity too, where it describes a first incremental unit.
  The CSV also gives this measure for both solar and wind in every scenario (cross-effects).
* **Delivered capture price:** price weighted by delivered generation after curtailment.
  **Delivered value factor:** delivered capture price divided by the time-weighted mean price.
  These are undefined at zero capacity.
* **Curtailment:** available renewable energy minus delivered energy, divided by available energy.
* **Cost recovery:** delivered renewable revenue divided by annualised renewable capital cost plus variable cost.
* **Avoided cost:** the reduction in system cost excluding all renewable investment and variable costs,
  between the previous and current penetration level, divided by the increase in available renewable energy.
  The CSV also contains net saving, which includes renewable costs. These are finite differences, not derivatives.
* All system costs include the capital cost of the prescribed renewable capacity.

## Results without storage (hourly)

| portfolio | available energy / demand | mean price EUR/MWh | profile value factor | delivered value factor | capture price EUR/MWh | curtailment % | cost recovery % | avoided cost EUR/MWh available | system cost bn EUR/a | CO2 Mt/a | battery GWh |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Solar | 0 % | 69.70 | 1.046 | – | – | – | – | – | 36.146 | 170.57 | 0.00 |
| Solar | 20 % | 68.62 | 0.740 | 0.750 | 51.49 | 1.4 | 66.4 | 59.38 | 37.819 | 138.78 | 0.00 |
| Solar | 40 % | 61.10 | 0.339 | 0.435 | 26.57 | 22.0 | 27.1 | 32.58 | 42.120 | 119.78 | 0.00 |
| Solar | 60 % | 57.00 | 0.194 | 0.318 | 18.12 | 39.1 | 14.4 | 15.14 | 48.132 | 110.90 | 0.00 |
| Solar | 80 % | 54.76 | 0.134 | 0.269 | 14.75 | 50.4 | 9.6 | 8.86 | 54.760 | 105.77 | 0.00 |
| Solar | 100 % | 53.16 | 0.098 | 0.235 | 12.50 | 58.2 | 6.8 | 6.14 | 61.654 | 102.17 | 0.00 |
| Onshore wind | 0 % | 69.70 | 1.053 | – | – | – | – | – | 36.146 | 170.57 | 0.00 |
| Onshore wind | 20 % | 69.70 | 0.866 | 0.866 | 60.39 | 0.0 | 103.0 | 62.91 | 35.724 | 138.21 | 0.00 |
| Onshore wind | 40 % | 66.07 | 0.743 | 0.764 | 50.46 | 2.8 | 83.8 | 56.61 | 35.910 | 107.62 | 0.00 |
| Onshore wind | 60 % | 59.76 | 0.601 | 0.681 | 40.72 | 12.4 | 61.1 | 41.56 | 37.526 | 85.66 | 0.00 |
| Onshore wind | 80 % | 53.87 | 0.509 | 0.643 | 34.63 | 22.0 | 46.4 | 30.68 | 40.175 | 70.27 | 0.00 |
| Onshore wind | 100 % | 48.50 | 0.440 | 0.616 | 29.90 | 30.5 | 35.8 | 22.99 | 43.555 | 59.68 | 0.00 |
| Mixed | 0 % | 69.70 | 1.050 | – | – | – | – | – | 36.146 | 170.57 | 0.00 |
| Mixed | 20 % | 69.70 | 0.874 | 0.874 | 60.95 | 0.0 | 90.3 | 64.84 | 36.409 | 137.85 | 0.00 |
| Mixed | 40 % | 67.33 | 0.776 | 0.790 | 53.21 | 1.8 | 77.4 | 57.86 | 37.352 | 106.11 | 0.00 |
| Mixed | 60 % | 60.46 | 0.606 | 0.675 | 40.81 | 10.3 | 54.3 | 43.75 | 39.661 | 82.43 | 0.00 |
| Mixed | 80 % | 53.63 | 0.484 | 0.606 | 32.49 | 20.3 | 38.4 | 30.52 | 43.250 | 66.91 | 0.00 |
| Mixed | 100 % | 48.65 | 0.411 | 0.578 | 28.10 | 29.3 | 29.5 | 22.32 | 47.629 | 56.38 | 0.00 |

## Results with optional battery (hourly)

| portfolio | available energy / demand | mean price EUR/MWh | profile value factor | delivered value factor | capture price EUR/MWh | curtailment % | cost recovery % | avoided cost EUR/MWh available | system cost bn EUR/a | CO2 Mt/a | battery GWh |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Solar | 0 % | 69.70 | 1.052 | – | – | – | – | – | 36.146 | 170.56 | 0.67 |
| Solar | 20 % | 68.67 | 0.743 | 0.753 | 51.69 | 1.3 | 66.7 | 59.44 | 37.813 | 138.65 | 2.73 |
| Solar | 40 % | 61.45 | 0.358 | 0.447 | 27.47 | 19.9 | 28.8 | 33.87 | 41.987 | 117.78 | 21.06 |
| Solar | 60 % | 57.59 | 0.222 | 0.342 | 19.72 | 35.2 | 16.7 | 16.49 | 47.866 | 106.71 | 45.83 |
| Solar | 80 % | 55.39 | 0.160 | 0.292 | 16.16 | 45.1 | 11.6 | 10.57 | 54.326 | 98.71 | 76.12 |
| Solar | 100 % | 53.85 | 0.123 | 0.260 | 13.98 | 52.7 | 8.7 | 7.67 | 61.071 | 93.21 | 94.48 |
| Onshore wind | 0 % | 69.70 | 1.054 | – | – | – | – | – | 36.146 | 170.56 | 0.67 |
| Onshore wind | 20 % | 69.70 | 0.866 | 0.866 | 60.39 | 0.0 | 103.0 | 62.90 | 35.724 | 138.21 | 0.00 |
| Onshore wind | 40 % | 66.07 | 0.743 | 0.764 | 50.46 | 2.8 | 83.8 | 56.61 | 35.910 | 107.62 | 0.00 |
| Onshore wind | 60 % | 59.76 | 0.601 | 0.681 | 40.72 | 12.4 | 61.1 | 41.56 | 37.526 | 85.66 | 0.00 |
| Onshore wind | 80 % | 53.87 | 0.509 | 0.643 | 34.63 | 22.0 | 46.4 | 30.68 | 40.175 | 70.27 | 0.00 |
| Onshore wind | 100 % | 48.50 | 0.440 | 0.616 | 29.90 | 30.5 | 35.8 | 22.99 | 43.555 | 59.68 | 0.00 |
| Mixed | 0 % | 69.70 | 1.053 | – | – | – | – | – | 36.146 | 170.56 | 0.67 |
| Mixed | 20 % | 69.70 | 0.874 | 0.874 | 60.95 | 0.0 | 90.3 | 64.84 | 36.409 | 137.85 | 0.00 |
| Mixed | 40 % | 67.33 | 0.776 | 0.790 | 53.21 | 1.8 | 77.4 | 57.86 | 37.352 | 106.11 | 0.00 |
| Mixed | 60 % | 61.40 | 0.627 | 0.684 | 42.00 | 8.4 | 57.0 | 44.58 | 39.583 | 80.20 | 27.14 |
| Mixed | 80 % | 54.17 | 0.503 | 0.609 | 33.02 | 17.7 | 40.3 | 31.84 | 43.044 | 63.18 | 41.31 |
| Mixed | 100 % | 49.18 | 0.433 | 0.579 | 28.48 | 25.6 | 31.5 | 23.63 | 47.296 | 50.08 | 66.41 |

![Market value](../figures/market_value.png)

## Interpretation

Without storage, the solar available-profile value factor falls from 1.046 at zero renewable capacity to 0.098
when available solar energy equals annual demand. Over the same range, the onshore-wind factor falls from 1.053
to 0.440. At 100 %, allowing batteries reduces solar curtailment only from 58.2 % to 52.7 % and raises the solar
profile factor to 0.123. No battery is built in the onshore-wind cases. Solar does not recover its costs at any
positive level in this zero-CO2-price sweep; among all cases, only the two onshore-wind cases at 20 % fully recover
renewable costs.

Delivered value factors are higher than available-profile factors when there is curtailment, because curtailment
removes energy in low-price hours. The two should not be compared as if they measured the same quantity.
They are also relative to a mean price that itself changes along the sweep.

Solar expansion raises the relative value of a wind profile: in the solar-only cases without storage,
the onshore-wind profile factor increases from 1.053 to 1.184.
At 100 %, the mixed portfolio curtails 29.3 % without storage and emits 56.38 Mt CO2,
less than solar only (102.17 Mt) or wind only (59.68 Mt).

## Mixed portfolio by technology

| available energy / demand | battery | solar profile factor | solar delivered factor | solar cost recovery % | wind profile factor | wind delivered factor | wind cost recovery % |
|---|---|---:|---:|---:|---:|---:|---:|
| 0 % | no | 1.046 | – | – | 1.053 | – | – |
| 40 % | no | 0.675 | 0.684 | 59.4 | 0.877 | 0.897 | 100.8 |
| 100 % | no | 0.167 | 0.243 | 10.6 | 0.656 | 0.892 | 54.5 |
| 0 % | yes | 1.052 | – | – | 1.054 | – | – |
| 40 % | yes | 0.675 | 0.684 | 59.4 | 0.877 | 0.897 | 100.8 |
| 100 % | yes | 0.214 | 0.288 | 13.8 | 0.653 | 0.870 | 54.8 |

## Resolution check

The same 36 cases were solved at 3-hourly resolution (results/market_value_3h/). Compared with hourly results,
3-hourly system costs differ by at most 0.99 %. The maximum absolute differences are 0.039 for the profile value factor,
0.032 for the delivered value factor and 1.87 percentage points for curtailment. These differences are small for total
cost but more noticeable for low market values: solar at 100 % without storage has a profile factor of 0.098 hourly
and 0.114 at 3-hourly resolution.

## Checks and limitations

The maximum hourly electricity-balance error is below 0.001 MW, and independently summed component costs
match the objective in every case. Unserved energy is at most 15.647 GWh per year.
With prescribed renewable capacity, consumer payments need not equal total system cost: the constraints fixing
capacity have shadow values, and prescribed plants may lose money.

The model is a single copper plate with one weather year, perfect foresight, no existing generation, no imports
or exports, no flexible demand and no subsidies or support contracts. Prices are linear-program shadow prices
and may not be unique when several optimal dual solutions exist. CO2 prices can change the economics; the CLI
accepts --co2-price, but no carbon-price sensitivity is included in these published results.

## Reproduce

Use the following commands:

    pypsalab market-value
    pypsalab market-value --step-hours 3 --out results/market_value_3h --figures /tmp/market-value-3h
    pypsalab market-value --step-hours 6 --levels 0,0.4,0.8 --portfolios solar --co2-price 100 --out /tmp/market-co2 --figures /tmp/market-co2-figures

The command resumes from saved rows if the settings are identical. Use a separate --out for different years,
resolutions or CO2 prices, or --overwrite to recompute.
