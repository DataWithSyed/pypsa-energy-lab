# BESS sizing sensitivity (v0.4.0, backlog 4)

How the optimal battery depends on its capital cost: battery capex from -50 % to +50 %, the optimal duration, full cycles per year and arbitrage revenue per kW. Paper model only (single-node Germany, greenfield, OPSD 2019 weather and load, PyPSA technology-data v0.16.0 costs, 7 % discount rate, full hourly year).

## Method

- `pypsalab.bess_sizing`. The annualised capital cost of the battery energy store and of the power conversion (inverter, incl. FOM) is multiplied by a factor 0.5 / 0.75 / 1.0 / 1.25 / 1.5. Power and energy are still sized separately, so the duration (energy / discharge power) is an outcome.
- Two policy settings from the v0.1.0 CO2-cap sweep: the 40 % cap (35.93 Mt, 73 g/kWh) and the 20 % cap (17.97 Mt, 37 g/kWh), both shares of the unconstrained battery-scenario emissions. Battery-only storage (no hydrogen).
- A second study fixes the duration at 2, 4, 6, 8, 10 and 12 h at reference capex, to see how flat the cost is around the optimal duration.
- Revenue per kW is the battery's arbitrage revenue at the model's own marginal prices, per kW of charging power. In this free-entry LP it equals the battery's annualised cost per kW (checked: difference 0.00 EUR/kW/yr in every run), so it is a model-internal value, not a market forecast.
- 22 solves, sequential and checkpointed to `results/bess_sizing.csv`. Reproduce with `pypsalab bess-sizing`.
- Reference check: factor 1.0 reproduces the v0.1.0 runs (40 % cap 14.86 GW / 106.46 GWh, 78.93 EUR/MWh; 20 % cap 34.76 GW / 310.27 GWh, 94.75 EUR/MWh).

## Capex sweep

| CO2 cap | Capex | Battery GW | Battery GWh | Duration h | Cycles/yr | Revenue EUR/kW/yr | System cost EUR/MWh | Solar GW | Onshore GW |
|---|---|---|---|---|---|---|---|---|---|
| 40 % | -50 % | 22.24 | 222.6 | 10.43 | 127 | 97.1 | 75.76 | 107.9 | 14.9 |
| 40 % | -25 % | 18.13 | 148.2 | 8.51 | 156 | 123.2 | 77.57 | 113.1 | 16.8 |
| 40 % | ref | 14.86 | 106.5 | 7.46 | 178 | 147.9 | 78.93 | 113.1 | 20.7 |
| 40 % | +25 % | 11.66 | 72.0 | 6.44 | 200 | 164.8 | 79.90 | 109.8 | 26.4 |
| 40 % | +50 % | 8.02 | 43.8 | 5.68 | 226 | 180.1 | 80.52 | 106.5 | 32.5 |
| 20 % | -50 % | 41.50 | 577.2 | 14.49 | 96 | 128.9 | 86.52 | 166.8 | 32.3 |
| 20 % | -25 % | 39.63 | 428.5 | 11.26 | 121 | 155.5 | 91.22 | 176.2 | 36.2 |
| 20 % | ref | 34.76 | 310.3 | 9.30 | 145 | 176.6 | 94.75 | 173.7 | 49.4 |
| 20 % | +25 % | 29.35 | 248.4 | 8.81 | 161 | 211.3 | 97.53 | 169.9 | 61.0 |
| 20 % | +50 % | 25.70 | 198.3 | 8.04 | 176 | 235.3 | 99.81 | 168.6 | 69.3 |

Battery GW is the charging power.

## Fixed duration at reference capex (system cost penalty vs the free optimum, EUR/MWh)

| Duration h | 2 | 4 | 6 | 8 | 10 | 12 |
|---|---|---|---|---|---|---|
| 40 % cap (free optimum 7.46 h, 78.93) | +1.35 | +0.50 | +0.10 | +0.02 | +0.18 | +0.52 |
| 20 % cap (free optimum 9.30 h, 94.75) | +5.24 | +2.01 | +0.71 | +0.09 | +0.01 | +0.21 |

## Findings

- **Energy is far more sensitive than power.** From -50 % to +50 % capex, battery energy falls by 80 % (223 -> 44 GWh) at the 40 % cap and by 66 % (577 -> 198 GWh) at the 20 % cap. Power falls by 64 % and 38 %.
- **Cheaper batteries are built longer, not just bigger.** The optimal duration rises from 7.46 h to 10.43 h at -50 % capex and falls to 5.68 h at +50 % (40 % cap); at the 20 % cap, 9.30 h becomes 14.49 h and 8.04 h. Expensive batteries cycle more often (178 -> 226 and 145 -> 176 cycles/yr) and earn more per kW, because each kW has to pay a higher annual cost.
- **The duration optimum is flat on the long side.** Fixing 8 h instead of the free 7.46 h costs 0.02 EUR/MWh (40 % cap); at the 20 % cap, 8-12 h is within 0.21 EUR/MWh of the optimum. Too short is costly: 2 h costs +1.35 EUR/MWh (40 %) and +5.24 EUR/MWh (20 %).
- **System cost moves moderately.** -50 % / +50 % capex changes system cost by -3.17 / +1.59 EUR/MWh (40 % cap) and -8.23 / +5.06 EUR/MWh (20 % cap). At +50 % capex the model builds more onshore wind (20.7 -> 32.5 GW and 49.4 -> 69.3 GW) instead of storage.

## Caveats

Greenfield single node, one weather year, perfect foresight, no degradation or cycle limit, no reserve markets, no existing fleet. Battery costs are technology-data 2030 projections scaled uniformly for power and energy. The cap levels are modelling choices from v0.1.0.

![BESS sizing sensitivity](../figures/bess_sizing_sensitivity.png)
