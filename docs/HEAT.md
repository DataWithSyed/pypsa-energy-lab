# Sector coupling: heat pumps and hot-water tanks (v0.8.0)

Backlog item 8. Building heat (space heating and hot water) is added to the single-node German power model, with
air-source heat pumps, gas boilers, resistive heaters and hot-water tanks competing to supply it. The heat pumps use a
temperature-dependent COP from open weather-derived data. Battery and hydrogen storage stay available on the power side.

## Data

* **Heat demand and COP:** Open Power System Data, *When2Heat*, version 2023-07-27 (DOI 10.25832/when2heat/2023-07-27,
  CC BY 4.0; Ruhnau, Hirth and Praktiknjo 2019, *Scientific Data* 6, 189; Ruhnau and Muessel 2023). When2Heat derives
  demand and COP from reanalysis weather, so the COP series is weather-driven. Details and processing are in
  [data/heat/README.md](../data/heat/README.md).
* **Demand level is a proxy:** When2Heat has absolute German demand only up to 2015. The 2019 profiles are scaled with
  the 2015 annual demand of each building type: 482.95 TWh space + 89.92 TWh water = **572.87 TWh_th/yr**. Peak demand
  is 211 GW_th for space heat.
* **Costs:** PyPSA technology-data v0.16.0, `costs_2030.csv` (EUR2025, real discount rate 7 %), decentral units:

| technology | investment | FOM | lifetime | annualised cost |
|---|---|---|---|---|
| decentral air-sourced heat pump | 1,135.43 EUR/kW_th | 3.00 %/a | 18 a | 146,955 EUR/MW_th/a |
| decentral gas boiler | 396.50 EUR/kW_th | 6.69 %/a | 20 a | 63,961 EUR/MW_th/a |
| decentral resistive heater | 133.58 EUR/kW_th | 2.00 %/a | 20 a | 15,281 EUR/MW_th/a |
| decentral water tank storage (small) | 527.91 EUR/kWh | 1.00 %/a | 30 a | 47,821 EUR/MWh/a |
| central water tank storage (large) | 3.82 EUR/kWh | 1.00 %/a | 40 a | 325 EUR/MWh/a |

  Boiler efficiency 0.98, resistive heater 0.90, gas 28.42 EUR/MWh_th, 0.198 t CO2/MWh_th. Standing losses: small tank
  2.1 %/h, large tank 0.0077 %/h (technology-data values).

## Model

* Two heat buses, `heat space` and `heat water`. Each has a gas boiler (gas taken from a fuel bus supplied by a gas
  generator with the gas CO2 intensity), an optional resistive heater, an optional heat pump and an optional tank.
* Heat-pump link capacity is the thermal output: the electrical input is limited by `p_max_pu = 1 / COP`, and the
  investment is per kW_th. Space heat uses the When2Heat COP for air-source heat pumps with radiators (assumption: all
  space heat is delivered by radiators). Water heat uses the When2Heat COP for water heating.
* "Constant COP" cases replace the hourly COP by its demand-weighted annual mean (space 3.131, water 2.651). This
  isolates the effect of the temperature dependence.
* Tanks are stores on the heat bus, cyclic over the year, with standing losses and no charge/discharge power limit.
* **Joint CO2 cap:** power-sector gas and gas boilers share one cap. The reference is the joint emissions of
  `boiler_unc` (no CO2 limit, boilers only). Caps are 50 % and 20 % of that reference.
* Heat pumps and tanks for space and water heating are sized separately. Greenfield, perfect foresight, no existing
  heating stock, no district heating, no building retrofit costs, no heat distribution costs.

## Resolution

All 14 cases use **3-hourly blocks of the full year 2019 (2,920 snapshots)**. Hourly heat-coupled solves took about
5-20 minutes each in an earlier run, so a full hourly sweep was not practical on this machine. The 3-hourly sweep took
about 14 minutes in total (30-93 s per solve).

Resolution check against hourly solves (same model, `step_hours=1`):

| case | metric | hourly | 3-hourly | difference |
|---|---|---|---|---|
| boiler_unc | system cost [bn EUR/a] | 63.82 | 63.31 | -0.81 % |
| boiler_unc | joint CO2 [Mt/a] | 192.99 | 191.20 | -0.93 % |
| boiler_unc | solve time [s] | 296 | 35 | 8.4x faster |
| hp_var_notank_unc | system cost [bn EUR/a] | 63.82 | 63.31 | -0.81 % |
| hp_var_notank_unc | joint CO2 [Mt/a] | 192.99 | 191.20 | -0.93 % |
| hp_var_notank_unc | solve time [s] | 491 | 47 | 10.5x faster |
| hp_var_tank_unc | system cost [bn EUR/a] | 63.82 | 63.31 | -0.81 % |
| hp_var_tank_unc | joint CO2 [Mt/a] | 192.99 | 191.20 | -0.93 % |
| hp_var_tank_unc | solve time [s] | 1146 | 70 | 16.5x faster |
| boiler_cap020 | system cost [bn EUR/a] | 107.39 | 107.11 | -0.26 % |
| boiler_cap020 | joint CO2 [Mt/a] | 38.60 | 38.24 | -0.93 % |
| boiler_cap020 | CO2 shadow price [EUR/t] | 1117 | 1146 | +2.55 % |
| boiler_cap020 | solve time [s] | 294 | 41 | 7.2x faster |
| hp_var_tank_cap020 | system cost [bn EUR/a] | 88.49 | 88.12 | -0.42 % |
| hp_var_tank_cap020 | joint CO2 [Mt/a] | 38.60 | 38.24 | -0.93 % |
| hp_var_tank_cap020 | CO2 shadow price [EUR/t] | 577 | 584 | +1.14 % |
| hp_var_tank_cap020 | heat-pump share of heat [%] | 81.8 | 82.3 | +0.60 % |
| hp_var_tank_cap020 | solve time [s] | 631 | 77 | 8.1x faster |

The hourly rows for the three unconstrained cases come from an earlier run that stopped after three cases. The two
20 % cap cases were re-solved hourly for this check. Differences in the last column are relative. Five of the 14 cases
were checked. The 3-hourly results are close to the hourly ones: system cost is 0.26-0.81 % lower, and unconstrained
joint CO2 is 0.93 % lower, because averaging into 3-hour blocks smooths the peaks. CO2 shadow prices differ by up to
2.6 %, and the heat-pump share at the 20 % cap is 81.8 % hourly vs 82.3 % 3-hourly. The caps are 20 % of each
resolution's own reference, so the hourly cap is 38.60 Mt and the 3-hourly cap is 38.24 Mt. The main comparison also
holds at hourly resolution: at the 20 % cap, heat pumps save 18.90 bn EUR/a hourly (107.39 - 88.49) and 18.99 bn EUR/a
3-hourly (107.11 - 88.12). Both resolutions give the same qualitative results in the checked cases: no heat pumps
without a CO2 limit, and no small tanks. The check is in `results/heat_resolution_check.csv`.

## Cases

`boiler_*`: boilers + resistive heaters, no heat pumps. `hp_var_*`: variable COP. `hp_const_*`: constant COP.
`notank`: no tanks. `tank`: small decentral tanks. `centraltank`: large central tanks. `unc` / `cap050` / `cap020`:
no CO2 limit / 50 % / 20 % joint cap.

```
pypsalab heat                      # 14 sequential 3-hourly solves, resumable
pypsalab heat --step-hours 1       # hourly (slow: ~5-20 min per solve)
```

Outputs: `results/heat_sweep.csv`, `results/heat_comparison.csv`, `results/heat_technology_costs.csv`,
`figures/heat_sector_coupling.png`.

![Sector coupling](../figures/heat_sector_coupling.png)

## Results (3-hourly, 2019)

System cost is the annual objective for power plus building heat. "EUR/MWh served" divides it by electricity load
(490.47 TWh) plus heat demand (572.87 TWh), so it is not comparable with the power-only EUR/MWh of earlier versions.

| case | system cost [bn EUR/a] | EUR/MWh served | power CO2 [Mt] | boiler CO2 [Mt] | CO2 shadow [EUR/t] | HP share of heat | resistive heat [TWh] | HP [GW_th] | tank [GWh] | VRE [GW] | battery [GWh] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| boiler_unc | 63.31 | 59.54 | 78.39 | 112.82 | 0 | 0.0 % | 14.5 | 0.0 | 0 | 67.0 | 0.8 |
| hp_var_notank_unc | 63.31 | 59.54 | 78.39 | 112.82 | 0 | 0.0 % | 14.5 | 0.0 | 0 | 67.0 | 0.8 |
| hp_var_tank_unc | 63.31 | 59.54 | 78.39 | 112.82 | 0 | 0.0 % | 14.5 | 0.0 | 0 | 67.0 | 0.8 |
| hp_const_tank_unc | 63.31 | 59.54 | 78.39 | 112.82 | 0 | 0.0 % | 14.5 | 0.0 | 0 | 67.0 | 0.8 |
| boiler_cap050 | 75.25 | 70.77 | 19.35 | 76.25 | 261 | 0.0 % | 195.5 | 0.0 | 0 | 316.9 | 62.2 |
| hp_var_notank_cap050 | 70.63 | 66.42 | 55.27 | 40.33 | 155 | 59.9 % | 29.8 | 59.1 | 0 | 211.0 | 26.3 |
| hp_var_tank_cap050 | 70.63 | 66.42 | 55.27 | 40.33 | 155 | 59.9 % | 29.8 | 59.1 | 0 | 211.0 | 26.3 |
| hp_const_tank_cap050 | 70.07 | 65.90 | 61.96 | 33.64 | 141 | 67.5 % | 19.7 | 66.8 | 0 | 202.6 | 22.7 |
| boiler_cap020 | 107.11 | 100.73 | 2.47 | 35.77 | 1146 | 0.0 % | 395.8 | 0.0 | 0 | 646.4 | 368.0 |
| hp_var_notank_cap020 | 88.12 | 82.87 | 24.67 | 13.57 | 584 | 82.3 % | 34.0 | 93.2 | 0 | 405.8 | 274.1 |
| hp_var_tank_cap020 | 88.12 | 82.87 | 24.67 | 13.57 | 584 | 82.3 % | 34.0 | 93.2 | 0 | 405.8 | 274.1 |
| hp_const_tank_cap020 | 86.14 | 81.01 | 28.32 | 9.92 | 548 | 87.4 % | 23.4 | 103.0 | 0 | 392.8 | 264.3 |
| hp_const_notank_cap020 | 86.14 | 81.01 | 28.32 | 9.92 | 548 | 87.4 % | 23.4 | 103.0 | 0 | 392.8 | 264.3 |
| hp_var_centraltank_cap020 | 74.11 | 69.70 | 36.05 | 2.19 | 290 | 75.7 % | 131.9 | 89.8 | 14265 | 306.3 | 5.9 |

### Findings

* **Without a CO2 limit, heat pumps are not built.** All four unconstrained cases give the same result: 63.31 bn EUR/a,
  191.20 Mt CO2, of which 112.82 Mt comes from gas boilers. Heat is supplied by boilers (558.4 TWh) plus a little
  resistive heat (14.5 TWh, 2.5 %). At 28.4 EUR/MWh gas and no carbon cost, the heat pump's higher capital cost
  (146,955 vs 63,961 EUR/MW_th/a) is not recovered.
* **Under joint caps, heat pumps take most of the heat and lower the cost of meeting the cap.** At the 50 % cap
  (95.60 Mt), variable-COP heat pumps supply 59.9 % of heat and cut system cost from 75.25 to 70.63 bn EUR/a
  (-4.63 bn EUR/a). At the 20 % cap (38.24 Mt), they supply 82.3 % and cut it from 107.11 to 88.12 bn EUR/a
  (-18.99 bn EUR/a). The CO2 shadow price falls from 261 to 155 EUR/t (50 % cap) and from 1,146 to 584 EUR/t (20 % cap).
* **Without heat pumps, the cap is met mainly with resistive heaters.** In `boiler_cap020`, resistive heaters supply
  395.8 TWh (69.1 % of heat) with 152.7 GW_th, and VRE capacity reaches 646 GW with a 368 GWh battery. This is a
  direct-electric backup, not a realistic heating plan, but it shows the cost of decarbonising heat without heat pumps.
* **Small decentral tanks are never built** (0 GWh in every case where they are allowed). At 527.91 EUR/kWh and
  2.1 %/h standing losses they are not worth it, so `hp_var_tank_*` equals `hp_var_notank_*` and
  `hp_const_tank_cap020` equals `hp_const_notank_cap020`.
* **Large central tanks change the 20 % cap result a lot.** `hp_var_centraltank_cap020` builds 12,000 GWh of space-heat
  tank and 2,264 GWh of water tank (14.26 TWh in total) and costs 74.11 bn EUR/a, 14.01 bn EUR/a less than the same case
  with small tanks, and 33.00 bn EUR/a less than boilers only. Boiler heat falls to 10.8 TWh, resistive heat rises to
  131.9 TWh (23.0 %), the battery shrinks from 274 to 6 GWh, and the CO2 shadow price falls to 290 EUR/t. The heat-pump
  share is lower (75.7 %) because cheap resistive heat stored in the tanks covers peaks. The tank is seasonal in scale.
  It is modelled as one national store with no siting, land, network or district-heating cost, so treat this as an
  upper bound on the value of large thermal storage.
* **A constant COP flatters heat pumps.** With the demand-weighted mean COP, heat pumps supply more heat (67.5 % vs
  59.9 % at the 50 % cap, 87.4 % vs 82.3 % at the 20 % cap) and system cost is lower by 0.56 bn EUR/a (50 %) and
  1.98 bn EUR/a (20 %). The constant COP hides the low COP in cold hours, when space-heat demand peaks: the
  demand-weighted monthly space-heat COP is 2.64 in January against 4.04 in summer. The achieved seasonal COP with
  variable COP is 3.05-3.10.
* Hydrogen storage is not built in any heat case.

## Limitations

* 3-hourly resolution smooths peaks within each block (see the resolution check above).
* 2019 heat demand level uses the 2015 When2Heat totals (proxy). One weather year.
* Single node, no gas or heat networks, no district heating, decentral heat pumps only, radiators assumed for all space
  heat, no retrofit or insulation costs, no existing heating stock.
* Tanks have no power limit. Large tanks have no siting or network constraints.
* Paper model with scenario inputs, not a forecast and not policy advice.
