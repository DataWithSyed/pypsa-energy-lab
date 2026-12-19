# Gas price sensitivity (v0.5.0, backlog 5)

How the gas price changes the unconstrained system and the cost of decarbonisation. The CCGT/OCGT fuel cost is set to 14 / 20 / 28.42 / 36 / 48 / 60 EUR/MWh_th (28.42 = PyPSA technology-data v0.16.0 default). Paper model only: single-node Germany, greenfield, OPSD 2019 weather and load, technology-data v0.16.0 costs, 7 % discount rate, full hourly year, battery + H2 available. Gas prices are scenario inputs, not a forecast.

## Method

- `pypsalab.gas_price`: three regimes per price: no CO2 limit; absolute 40 % cap (35.93 Mt); absolute 10 % cap (8.98 Mt). The caps are the v0.1.0 battery-scenario shares, held fixed in Mt across gas prices.
- Decarbonisation premium = system cost (capped) - system cost (no limit) at the same gas price. Average abatement cost = cost difference / emissions avoided vs the no-limit run at that price; marginal abatement cost = the cap's shadow price.
- 18 solves, sequential and checkpointed to `results/gas_price_sweep.csv`; summary in `results/gas_price_decarbonisation.csv`. Reproduce with `pypsalab gas-price` (~50 min).
- Reference check: the 28.42 runs reproduce earlier results (no limit 67.76 EUR/MWh and 89.8 Mt; 40 % cap 78.93 EUR/MWh).

## Results

| Gas EUR/MWh_th | 14 | 20 | 28.42 | 36 | 48 | 60 |
|---|---|---|---|---|---|---|
| No limit: system cost EUR/MWh | 47.83 | 58.49 | 67.76 | 74.18 | 82.38 | 89.20 |
| No limit: CO2 Mt | 180.0 | 146.8 | 89.8 | 75.6 | 60.3 | 50.2 |
| No limit: offshore / solar / onshore GW | 0 / 0 / 0 | 18 / 0 / 0 | 56 / 0 / 0 | 66 / 2 / 0 | 70 / 41 / 0 | 70 / 68 / 8 |
| No limit: battery GWh | 0.1 | 0.0 | 0.1 | 5.7 | 15.7 | 31.9 |
| 40 % cap: system cost EUR/MWh | 73.59 | 75.81 | 78.93 | 81.73 | 86.17 | 90.61 |
| 40 % cap: premium EUR/MWh | 25.76 | 17.32 | 11.17 | 7.55 | 3.80 | 1.42 |
| 40 % cap: avg / marginal EUR/t | 88 / 354 | 77 / 323 | 102 / 281 | 93 / 243 | 76 / 182 | 49 / 121 |
| 10 % cap: system cost EUR/MWh | 105.29 | 105.85 | 106.62 | 107.33 | 108.44 | 109.55 |
| 10 % cap: premium EUR/MWh | 57.46 | 47.35 | 38.87 | 33.14 | 26.06 | 20.35 |
| 10 % cap: avg / marginal EUR/t | 165 / 922 | 169 / 892 | 236 / 849 | 244 / 811 | 249 / 751 | 242 / 690 |

## Findings

- **Cheap gas makes the unconstrained system all-gas.** At 14 EUR/MWh_th no wind or solar is built and emissions are 180 Mt; at 60 EUR/MWh_th the model builds 70 GW offshore (the cap on offshore), 68 GW solar, 8 GW onshore and 32 GWh of battery, and emissions fall to 50 Mt without any CO2 policy.
- **Under a binding cap the gas price does not change the build.** With the 40 % and 10 % caps, capacities and dispatch are identical at all six gas prices (the cap fixes how much gas can burn); only the fuel bill changes. The capped system cost rises linearly (73.6 -> 90.6 and 105.3 -> 109.6 EUR/MWh) and the CO2 shadow price falls correspondingly (354 -> 121 and 922 -> 690 EUR/t).
- **Expensive gas shrinks the decarbonisation premium.** The 40 % cap premium falls from 25.8 to 1.4 EUR/MWh between 14 and 60 EUR/MWh_th; the 10 % cap premium from 57.5 to 20.4 EUR/MWh.

## Caveats

Greenfield single node, one weather year, perfect foresight, no existing fleet, no neighbours. Average abatement costs use a baseline that itself changes with the gas price, so they are not monotone. The cap levels are modelling choices from v0.1.0.

![Gas price sensitivity](../figures/gas_price_sensitivity.png)
