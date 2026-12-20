# Discount-rate (WACC) sensitivity (v0.6.0)

Backlog item 6. The real discount rate r sets every annualised capital cost through annuity(r, n) = r / (1 - (1 + r)^-n) in `costs.load_costs`; fuel and O&M are unchanged. Rates 3, 5, 7, 10 and 12 % (7 % is the v0.1.0-v0.5.0 baseline), uniform across technologies (no technology-specific risk premia, tax or inflation). Each rate is solved full-hourly for 2019 with battery + H2 available in three regimes: no CO2 limit, a fixed 40 % cap (35.93 Mt) and a fixed 10 % cap (8.98 Mt). 15 solves, 2-4 min each.

```
pypsalab discount-rate            # resumable, checkpointed (~45 min)
```

Outputs: `results/discount_rate_sweep.csv`, `results/discount_rate_decarbonisation.csv`, `results/discount_rate_mix.csv`, `results/discount_rate_costs.csv`, `figures/discount_rate_sensitivity.png`.

## Annualised capital cost relative to 7 %

| r | offshore wind (30 yr) | CCGT (25 yr) |
|---|---|---|
| 3 % | 0.715 | 0.762 |
| 5 % | 0.850 | 0.875 |
| 10 % | 1.246 | 1.204 |
| 12 % | 1.420 | 1.349 |

## Results

| r | no limit: cost EUR/MWh | CO2 Mt | wind+solar GW | battery GWh | 40 % cap: cost | premium | marginal EUR/t | 10 % cap: cost | premium | marginal EUR/t |
|---|---|---|---|---|---|---|---|---|---|---|
| 3 % | 55.90 | 64.5 | 108.2 | 12.4 | 59.20 | 3.29 | 135 | 75.87 | 19.97 | 534 |
| 5 % | 61.98 | 78.3 | 68.2 | 2.8 | 68.57 | 6.59 | 205 | 90.55 | 28.57 | 688 |
| 7 % | 67.75 | 89.8 | 56.0 | 0.1 | 78.93 | 11.18 | 281 | 106.62 | 38.87 | 849 |
| 10 % | 76.04 | 115.8 | 38.0 | 0.0 | 95.88 | 19.84 | 403 | 132.68 | 56.64 | 1,052 |
| 12 % | 79.91 | 168.2 | 3.5 | 0.0 | 107.84 | 27.93 | 492 | 150.99 | 71.08 | 1,212 |

- 7 % reproduces the earlier releases: no limit 67.75 EUR/MWh / 89.8 Mt (v0.3.0 at 0 EUR/t), 40 % cap 78.93 EUR/MWh with 14.86 GW / 106.46 GWh battery (v0.1.0, v0.4.0).
- Without a limit, a high rate pushes the system back to gas: wind + solar fall from 108 GW at 3 % to 3.5 GW at 12 %, and CO2 rises from 64.5 to 168.2 Mt.
- Under a fixed cap the build barely moves (40 % cap: 206 -> 202 GW wind + solar, 108 -> 105 GWh battery; 10 % cap: 325 -> 309 GW, 379 -> 288 GWh battery, electrolysis 9.3 -> 14.4 GW), but every capital-heavy unit costs more, so the decarbonisation premium rises 3.3 -> 27.9 EUR/MWh (40 %) and 20.0 -> 71.1 EUR/MWh (10 %), about 8x and 3.6x, and the CO2 shadow price 135 -> 492 and 534 -> 1,212 EUR/t.
- The average abatement cost peaks at 10 % (122 and 260 EUR/t) and falls at 12 %, only because the unconstrained reference emits much more at 12 % (168 Mt), so more tonnes share the premium. Compare the marginal (shadow) price or the premium, not the average, across rates.

## Caveats

One weather year (2019), single node (DE) with no interconnection, greenfield capacities, uniform rate for all technologies, fixed technology costs from the committed cost table. Paper model; financing costs are scenario inputs, not a forecast or investment advice.
