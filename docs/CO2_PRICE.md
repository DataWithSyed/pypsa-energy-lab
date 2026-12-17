# CO2 price sweep (v0.3.0)

Instead of a CO2 cap, this study puts a **price** on CO2 (EUR/t) and lets the optimiser choose emissions. The price is added
to the gas plants' marginal cost (price x CO2 intensity / efficiency). The question: how do the capacity mix and emissions
respond to a carbon price, and does a price give the same answer as the cap whose shadow price equals it?

Paper model only (single node, greenfield, 2019 weather, perfect foresight). Not policy or market advice.

## Setup
- Same model, data and costs as v0.1.0 (OPSD 2019 hourly load and wind/solar capacity factors, technology-data v0.16.0 2030 costs,
  7% discount, offshore wind limited to 70 GW), full hourly year, one solve at a time.
- Battery case: prices 0, 25, 50, 80, 100, 130, 160, 200, 300, 500 EUR/t.
- Battery + H2 case: prices 100, 200, 500, 1000 EUR/t.
- System cost is reported **without the carbon payment** (objective minus price x emissions). The carbon payment is a transfer
  between emitters and the state, not a resource cost; this makes the cost comparable with the cap runs, whose objective does
  not include a permit rent.
- Code: `pypsalab.co2_price` (`price_sweep`, `compare_with_caps`, `exact_equivalence`, `plot_price_response`);
  CLI `pypsalab co2-price [--exact]`. Results are checkpointed, so an interrupted sweep resumes where it stopped.

## Results

![CO2 price response](../figures/co2_price_response.png)

### Price sweep with battery (full hourly 2019)

| CO2 price [EUR/t] | CO2 [Mt/a] | CO2 [g/kWh] | System cost excl. CO2 [EUR/MWh] | Onshore / offshore wind [GW] | Solar [GW] | CCGT + OCGT [GW] | Battery [GW / GWh] |
|---|---|---|---|---|---|---|---|
| 0 | 89.83 | 183.1 | 67.75 | 0 / 56.0 | 0.0 | 33.9 + 34.9 | 0.0 / 0.1 |
| 25 | 80.01 | 163.1 | 68.00 | 0 / 63.2 | 0.2 | 35.2 + 33.1 | 0.4 / 1.7 |
| 50 | 70.66 | 144.1 | 68.72 | 0 / 67.4 | 13.8 | 35.0 + 31.7 | 1.8 / 8.3 |
| 80 | 63.33 | 129.1 | 69.67 | 0 / 69.6 | 31.0 | 35.1 + 30.7 | 2.7 / 12.3 |
| 100 | 60.19 | 122.7 | 70.24 | 0 / 70.0 | 41.1 | 35.1 + 30.1 | 3.4 / 16.0 |
| 130 | 55.16 | 112.5 | 71.42 | 4.6 / 70.0 | 52.5 | 35.2 + 28.8 | 4.4 / 21.2 |
| 160 | 50.22 | 102.4 | 72.86 | 8.1 / 70.0 | 68.0 | 34.0 + 28.3 | 5.8 / 31.9 |
| 200 | 44.31 | 90.4 | 75.01 | 14.0 / 70.0 | 83.8 | 32.7 + 26.5 | 9.0 / 56.0 |
| 300 | 35.05 | 71.5 | 79.45 | 21.4 / 70.0 | 116.5 | 30.3 + 23.4 | 15.2 / 111.3 |
| 500 | 22.89 | 46.7 | 89.12 | 43.4 / 70.0 | 150.9 | 25.3 + 23.1 | 26.5 / 230.5 |

### Price sweep with battery + H2

| CO2 price [EUR/t] | CO2 [Mt/a] | System cost excl. CO2 [EUR/MWh] | Electrolysis / fuel cell [GW_e] | H2 store [GWh LHV] |
|---|---|---|---|---|
| 100 | 60.19 | 70.24 | 0 / 0 | 0 |
| 200 | 44.31 | 75.01 | 0 / 0 | 0 |
| 500 | 22.89 | 89.12 | 0 / 0 | 0 |
| 1000 | 6.68 | 111.03 | 13.6 / 10.7 | 7,252 |

Up to 500 EUR/t the battery + H2 runs are identical to the battery-only runs: the H2 chain is not built. It appears only at
the high end (built at 1,000 EUR/t, and already 3.6 GW electrolysis at 571 EUR/t in the exact check below).

### Comparison with the cap sweep (results/sweep.csv)

By LP duality a cap with shadow price lambda and a price p = lambda have the same optimum (up to degenerate ties).
Two checks:

1. **Interpolated** (`results/co2_price_vs_cap.csv`): emissions read off the price-sweep curve at each cap's shadow price.
   Differences of -0.25 to +0.90 Mt (battery) and +0.57 to +2.61 Mt (battery + H2). These are interpolation errors: the curve
   is convex and steep, so a straight line between price grid points overestimates emissions, most where the grid is coarse
   (300-500 and 500-1000 EUR/t).
2. **Exact** (`results/co2_price_exact_check.csv`): the model re-solved at exactly the cap's shadow price.

| Storage | Cap | Cap shadow price [EUR/t] | Cap emissions [Mt] | Emissions at price = shadow [Mt] | Difference [Mt] | Cost difference [EUR/MWh] |
|---|---|---|---|---|---|---|
| battery | -20% | 47.46 | 71.86 | 71.86 | -0.005 | 0.000 |
| battery | -40% | 136.10 | 53.90 | 53.87 | -0.023 | 0.006 |
| battery | -60% | 280.83 | 35.93 | 35.93 | -0.002 | 0.001 |
| battery + H2 | -80% | 571.47 | 17.97 | 17.96 | -0.004 | 0.005 |
| battery + H2 | -90% | 849.49 | 8.98 | 8.98 | -0.001 | 0.001 |

The equivalence holds to within 0.03 Mt and 0.01 EUR/MWh. The larger gaps in the interpolated table are therefore an artefact
of interpolation, not of the model.

## What the numbers say
- **Emissions fall smoothly with the price, but with diminishing returns.** From 0 to 100 EUR/t emissions drop by 29.6 Mt
  (89.8 to 60.2 Mt, -33%); from 100 to 200 by 15.9 Mt; from 200 to 500 by 21.4 Mt; from 500 to 1000 by 16.2 Mt (with H2).
- **The resource cost of abatement rises, but much more slowly than the price.** The average resource cost per tonne abated
  (system cost increase divided by emissions reduction, against the 0 EUR/t case) is 25 EUR/t at a 50 EUR/t price, 41 at 100,
  78 at 200 and 157 at 500. The difference between the price and this average is the infra-marginal surplus on cheaper
  abatement; the marginal cost at the optimum equals the price.
- **The mix follows the same path as the cap sweep.** Offshore wind reaches its 70 GW limit at about 100 EUR/t; onshore wind
  enters between 100 and 130 EUR/t; solar grows steadily (41 GW at 100, 151 GW at 500 EUR/t); the battery grows from
  essentially zero to 26.5 GW / 230 GWh at 500 EUR/t.
- **A price does not pin down emissions exactly.** Because emissions respond to the price along a curve, a planner who wants a
  specific emissions level would need to know the curve in advance; conversely, a cap gives a certain quantity but an uncertain
  price (the shadow price). In this deterministic model the two instruments are equivalent; under uncertainty they are not
  (not modelled).

## Caveats
- Single node, greenfield (no existing fleet, hydro or biomass), 2019 weather only, perfect foresight LP.
- Technology costs are 2030 assumptions; gas price fixed at 28.4 EUR/MWh_th. A different gas price shifts the whole curve.
- The offshore 70 GW limit is a policy target, not a physical potential.
- Prices above 1000 EUR/t and the zero-CO2 end (shadow price 20,681 EUR/t in the cap sweep) are not covered.

## Reproduce
```bash
pypsalab co2-price --out results --exact   # 14 + 5 full hourly solves, about 25 min on 4 threads; resumable
```
