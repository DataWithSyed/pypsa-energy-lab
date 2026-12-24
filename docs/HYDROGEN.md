# Hydrogen sensitivity (v0.7.0)

Backlog item 7. Three sensitivity studies on the hydrogen chain at full hourly 2019 resolution (OPSD 2019, PyPSA technology-data v0.16.0 `outputs/costs_2030.csv`, EUR2025, real discount rate r = 7 %, battery + H2 enabled), anchored at the 10 % CO2 cap (8.98 Mt, where H2 is active in the v0.1.0 sweep):

1. **Electrolyser capex and efficiency:** annualised electrolyser capex scaled by 0.5x, 0.75x, 1.0x, 1.5x (ref: 1,886.00 EUR/kW_e, 4 %/a FOM, 25 a) and LHV efficiency swept over 55 %, 62.17 % (ref), 70 %, 75 %.
2. **H2 store type (underground cavern vs above-ground steel tank):** `hydrogen storage underground` (DEA 151c: 2.6741 EUR/kWh, 0 % FOM, 100 a -> 187.4 EUR/MWh/a) vs `hydrogen storage tank type 1 including compressor` (DEA 151a: 60.0469 EUR/kWh, 1.1133 % FOM, 30 a -> 5,507.5 EUR/MWh/a, **29.4x** the annualised cavern cost), tested at the 10 % CO2 cap, the 5 % CO2 cap (4.49 Mt), and the 10 % CO2 cap with 50 TWh_H2/yr industrial demand.
3. **Industrial H2 demand (flexible load via H2 store):** exogenous flat industrial H2 demand of 0, 20, 50, and 100 TWh_H2/yr (LHV, 33.33 kWh/kg) on the H2 bus, buffered by the H2 store so electrolysis ramps flexibly on the electricity bus.

```
pypsalab hydrogen                 # 14 sequential hourly solves, resumable (~35 min)
```

Outputs: `results/hydrogen_sweep.csv`, `results/hydrogen_store_comparison.csv`, `results/hydrogen_industry_demand.csv`, `results/hydrogen_store_costs.csv`, `figures/hydrogen_sensitivity.png`.

![Hydrogen sensitivity](../figures/hydrogen_sensitivity.png)

## 1. Electrolyser capex sensitivity (10 % CO2 cap, cavern, 0 TWh industry)

| Capex factor | System cost [EUR/MWh_el] | Objective [bn EUR/a] | Electrolysis [GW_e] | Fuel cell [GW_e] | H2 store [GWh_H2] | Battery [GWh] | Electrolyser FLH [h/a] | H2 shadow [EUR/MWh / EUR/kg] | CO2 shadow [EUR/t] |
|---|---|---|---|---|---|---|---|---|---|
| 0.50x | 102.74 | 50.39 | 21.17 | 12.68 | 5,916 | 252.9 | 4,209 | 81.6 / 2.72 | 716 |
| 0.75x | 104.92 | 51.46 | 15.93 | 10.78 | 4,828 | 286.5 | 4,649 | 92.3 / 3.08 | 779 |
| 1.00x (ref) | 106.62 | 52.30 | 11.53 | 8.66 | 3,835 | 334.5 | 5,064 | 103.8 / 3.46 | 849 |
| 1.50x | 108.86 | 53.39 | 7.11 | 5.99 | 2,918 | 394.6 | 5,589 | 124.2 / 4.14 | 983 |

- Reference reproduces v0.1.0 `battery_h2_cap010` (106.62 EUR/MWh, 11.53 GW electrolysis, 8.66 GW fuel cell, 3,835 GWh cavern).
- Halving electrolyser capex nearly doubles electrolysis capacity (11.5 -> 21.2 GW_e), trims battery energy by 24 % (334 -> 253 GWh), saves 3.89 EUR/MWh (-1.91 bn EUR/a), and lowers H2 shadow price from 3.46 to 2.72 EUR/kg.
- Electrolyser full-load hours fall as capex drops (5,589 -> 4,209 h/a): cheaper capital lets electrolysis run more selectively in low-price surplus hours.

## 2. Electrolyser efficiency sensitivity (10 % CO2 cap, cavern, 0 TWh industry)

| Efficiency [% LHV] | System cost [EUR/MWh_el] | Objective [bn EUR/a] | Electrolysis [GW_e] | Fuel cell [GW_e] | H2 store [GWh_H2] | Battery [GWh] | H2 shadow [EUR/MWh / EUR/kg] | CO2 shadow [EUR/t] |
|---|---|---|---|---|---|---|---|---|
| 55.0 % | 107.44 | 52.70 | 10.98 | 7.47 | 3,346 | 360.5 | 111.2 / 3.71 | 896 |
| 62.17 % (ref) | 106.62 | 52.30 | 11.53 | 8.66 | 3,835 | 334.5 | 103.8 / 3.46 | 849 |
| 70.0 % | 105.75 | 51.87 | 12.94 | 10.36 | 4,560 | 299.5 | 95.9 / 3.20 | 793 |
| 75.0 % | 105.22 | 51.61 | 12.93 | 10.86 | 4,803 | 290.5 | 91.7 / 3.06 | 773 |

- Moving from 55 % to 75 % LHV saves 2.22 EUR/MWh (-1.09 bn EUR/a) and cuts H2 shadow price from 3.71 to 3.06 EUR/kg.
- **Capex matters nearly 3x more than efficiency** for system cost (6.12 vs 2.22 EUR/MWh across the tested ranges) because electrolysis runs mainly on cheap surplus electricity (10.0–15.2 EUR/MWh_el input-weighted price), so annualised capital cost dominates variable electricity losses.

## 3. H2 store type: underground cavern vs above-ground steel tank

| Regime | Cavern cost [bn EUR/a] | Tank cost [bn EUR/a] | Tank penalty [bn EUR/a] | Cavern store [GWh] | Tank store [GWh] | Cavern / Tank EL [GW_e] | Cavern / Tank FC [GW_e] | Cavern / Tank battery [GWh] | Cavern / Tank LCOH [EUR/kg] |
|---|---|---|---|---|---|---|---|---|---|
| 10 % CO2, 0 TWh H2 | 52.30 | 54.45 | +2.15 (+4.38 EUR/MWh) | 3,835 | 0 | 11.5 / 0.0 | 8.7 / 0.0 | 334 / 516 | 3.46 / n/a* |
| 5 % CO2, 0 TWh H2 | 56.77 | 62.58 | +5.81 (+11.84 EUR/MWh) | 11,107 | 0 | 16.4 / 0.0 | 13.8 / 0.0 | 337 / 765 | 3.69 / n/a* |
| 10 % CO2, 50 TWh H2 | 57.72 | 63.74 | +6.02 | 3,924 | 543 | 21.1 / 15.4 | 5.4 / 0.4 | 346 / 464 | 3.75 / 6.50 |

\*In the power-only steel-tank runs, the optimiser builds **zero** H2 storage, electrolysis, or fuel cells, so the unused H2 bus dual (2.51 and 2.85 EUR/kg in the CSV) is not an active LCOH.

- **Key finding:** without cheap underground salt caverns, power-to-H2-to-power does not enter the optimal mix at either the 10 % or 5 % CO2 cap. The system falls back to VRE overbuild and larger batteries (+181 GWh at 10 % CO2, +428 GWh at 5 % CO2), doubling the CO2 shadow price at 5 % CO2 (1,106 -> 2,296 EUR/t).
- With 50 TWh_H2/yr of mandatory industrial H2 demand, steel tanks are built (543 GWh, cycling 35.9x/yr vs 3,924 GWh cavern cycling 9.3x/yr), but fuel cells nearly vanish (0.36 GW vs 5.39 GW), total cost rises by +6.02 bn EUR/a, and the H2 shadow price jumps **+73 %** (3.75 -> 6.50 EUR/kg; incremental H2 cost 3.61 -> 6.19 EUR/kg).

## 4. Industrial H2 demand (10 % CO2 cap, cavern, flat H2 load buffered by H2 store)

| Industrial H2 [TWh_H2/yr] | Objective [bn EUR/a] | Incremental cost [bn EUR/a] | Avg incremental H2 [EUR/MWh / EUR/kg] | H2 shadow [EUR/MWh / EUR/kg] | Electrolysis [GW_e / FLH] | Fuel cell [GW_e] | H2 cavern [GWh] | VRE [GW] (+delta) | EL input elec price [EUR/MWh] |
|---|---|---|---|---|---|---|---|---|---|
| 0 (ref) | 52.30 | — | — | 103.8 / 3.46 | 11.53 / 5,064 | 8.66 | 3,835 | 312.9 (+0.0) | 11.53 |
| 20 | 54.40 | +2.11 | 105.4 / 3.51 | 107.6 / 3.59 | 15.45 / 5,024 | 7.43 | 3,848 | 326.7 (+13.8) | 14.11 |
| 50 | 57.72 | +5.42 | 108.4 / 3.61 | 112.5 / 3.75 | 21.14 / 5,071 | 5.39 | 3,924 | 347.5 (+34.5) | 17.41 |
| 100 | 63.79 | +11.49 | 114.9 / 3.83 | 132.2 / 4.41 | 31.95 / 5,106 | 0.68 | 6,920 | 390.4 (+77.5) | 27.52 |

- Serving 20–100 TWh_H2/yr of industrial hydrogen costs **3.51–3.83 EUR/kg** on an average incremental basis (marginal H2 shadow price **3.59–4.41 EUR/kg**).
- **Sector-coupling surprise:** up to 50 TWh_H2/yr, the H2 cavern barely grows (3.83 -> 3.92 TWh_H2) while **fuel-cell capacity shrinks** from 8.66 GW_e down to 5.39 GW_e — and to just 0.68 GW_e at 100 TWh_H2/yr. The larger flexible electrolyser fleet (11.5 -> 32.0 GW_e at ~5,024–5,106 FLH) absorbs VRE surplus and curtails its own draw during dark calm periods, substituting downward load flexibility for H2-to-power re-electrification.
- Because offshore wind is already at its 70 GW policy cap, the extra +13.8 / +34.5 / +77.5 GW of renewables comes entirely from onshore wind (61.7 -> 94.6 GW) and solar PV (181.2 -> 225.7 GW), and the electricity price paid by electrolysis rises from 11.53 to 27.52 EUR/MWh_el as cheap surplus hours are exhausted.

## Limitations
- Single copper-plate bus: no H2 pipeline network, no regional cavern siting constraints (salt caverns in Germany are concentrated in the north), no H2 imports.
- Industrial H2 load is modelled as a constant hourly profile buffered by the H2 store; real industrial processes may have seasonal or maintenance profiles, or linepack/on-site buffer limits.
- Fuel-cell and electrolyser efficiencies are constant (no part-load curve, degradation, or stack replacement schedule beyond technology-data lifetimes/FOM). Paper model only; scenario inputs, not a forecast.
