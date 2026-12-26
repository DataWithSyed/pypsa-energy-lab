# Electric vehicles: unmanaged charging, smart charging and V2G (v0.9.0)

Backlog item 9. A fleet of battery-electric passenger cars is added to the single-node German power model, and three
ways of charging it are compared: unmanaged charging, smart (optimised) charging, and smart charging with
vehicle-to-grid (V2G). Battery and hydrogen storage stay available on the power side. Module `pypsalab.ev`, CLI
`pypsalab ev`.

## Data

* **Mobility profile:** *Week-Hourly vehicle activity profiles for Germany based on BASt measurements*, Zenodo record
  16964996, version 2025-08-13 (https://zenodo.org/records/16964996), file `pkw.csv`, CC BY 4.0. These are passenger-car
  counts from BASt permanent counting stations, aggregated by weekday and hour, as used by PyPSA-Eur. The file is kept
  unchanged in [data/mobility](../data/mobility/README.md). The week is repeated over 2019 and mapped from
  Europe/Berlin local time to UTC.
* **Derived profiles** follow the PyPSA-Eur transport method:
  * driving consumption proportional to the passenger-car counts;
  * plug-in availability = 0.95 - (0.95 - 0.8) x (count - min) / (mean - min), between 0.62 and 0.95;
  * a minimum state of charge of 0.75 at 07:00 local time every day for optimised charging.
* **Fleet (scenario assumptions):** 15 million BEVs (one case with 30 million), 13,602 km per car and year (KBA average
  annual mileage per passenger car, 2019), 0.18 kWh/km at the battery, 50 kWh battery, 11 kW charger, 90 % charging and
  discharging efficiency. Annual driving consumption is **36.73 TWh** at the battery (73.45 TWh for 30 million cars).
  Vehicle, battery-degradation and charger costs are **not** included; only power-system costs are compared.

## Model

* **Unmanaged:** cars start charging at full charger power as soon as they plug in and stop when full. A two-pool
  simulation (cars plugged in / cars driving) produces a fixed charging load. Grid charging is 40.81 TWh/yr, and
  charging peaks in the evening (about 21.5 GW mean at 19:00 local time).
* **Smart:** the fleet battery is a cyclic store on an EV battery bus. Charging is limited by plug-in availability and
  charger power; driving is a load on the EV battery bus. No feed-back.
* **V2G:** as smart, plus a discharge link from the EV battery to the grid while plugged in. The discharge link uses the
  same inverter convention as the stationary battery in this model (discharge-side rating = charger rating x efficiency).
* **Mix:** 50 % of cars use V2G, 50 % charge unmanaged.
* **CO2 caps** are 50 % and 20 % of the emissions of the no-EV case without a CO2 limit (88.96 Mt).
* Greenfield, perfect foresight, one node, no distribution-grid limits, no user behaviour constraints beyond plug-in
  availability and the morning minimum state of charge.

## Resolution

All 16 cases use **3-hourly blocks of 2019 (2,920 snapshots)**. The sweep took about 6.4 minutes (11-37 s per solve).

## Cases

| CO2 level | no EVs | unmanaged | smart | V2G | 50 % V2G + 50 % unmanaged |
|---|---|---|---|---|---|
| no CO2 limit | noev_unc | unmanaged_unc | smart_unc | v2g_unc | mix50v2g_unc |
| 50 % cap | noev_cap050 | unmanaged_cap050 | smart_cap050 | v2g_cap050 | mix50v2g_cap050 |
| 20 % cap | noev_cap020 | unmanaged_cap020 | smart_cap020 | v2g_cap020 | mix50v2g_cap020 |

Plus `v2g_fleet30m_cap020`: V2G with 30 million BEVs at the 20 % cap.

## Results (3-hourly, 2019)

System cost in bn EUR/a. "vs unmanaged" compares charging modes of the same fleet and CO2 level.

| case | system cost | vs no EVs | vs unmanaged | CO2 [Mt] | CO2 shadow [EUR/t] | V2G to grid [TWh] | peak EV grid draw [GW] | stationary battery [GWh] |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| noev_unc | 33.160 | 0 | - | 88.96 | 0 | - | - | 1.8 |
| unmanaged_unc | 36.300 | +3.140 | 0 | 93.30 | 0 | 0 | 19.4 | 18.0 |
| smart_unc | 34.789 | +1.629 | -1.512 | 82.31 | 0 | 0 | 45.7 | 0 |
| v2g_unc | 34.031 | +0.872 | -2.269 | 81.03 | 0 | 11.08 | 55.7 | 0 |
| mix50v2g_unc | 34.399 | +1.240 | -1.901 | 82.30 | 0 | 13.46 | 56.3 | 0 |
| noev_cap050 | 36.629 | 0 | - | 44.48 | 196.4 | - | - | 52.1 |
| unmanaged_cap050 | 41.149 | +4.519 | 0 | 44.48 | 222.5 | 0 | 19.4 | 97.9 |
| smart_cap050 | 38.221 | +1.592 | -2.928 | 44.48 | 200.5 | 0 | 55.9 | 24.2 |
| v2g_cap050 | 36.843 | +0.213 | -4.306 | 44.48 | 153.9 | 12.56 | 54.1 | 0 |
| mix50v2g_cap050 | 37.984 | +1.355 | -3.164 | 44.48 | 196.4 | 15.38 | 45.8 | 0 |
| noev_cap020 | 46.242 | 0 | - | 17.79 | 574.4 | - | - | 263.6 |
| unmanaged_cap020 | 51.616 | +5.375 | 0 | 17.79 | 600.5 | 0 | 19.4 | 334.5 |
| smart_cap020 | 47.862 | +1.620 | -3.754 | 17.79 | 575.5 | 0 | 66.7 | 230.2 |
| v2g_cap020 | 46.185 | -0.057 | -5.431 | 17.79 | 594.6 | 16.61 | 64.3 | 90.9 |
| mix50v2g_cap020 | 48.462 | +2.220 | -3.154 | 17.79 | 602.4 | 10.67 | 47.9 | 203.1 |
| v2g_fleet30m_cap020 | 47.302 | +1.061 | -4.314 | 17.79 | 610.4 | 27.30 | 93.2 | 0 |

![Electric vehicles](../figures/ev_flexibility.png)

### Findings

* **Unmanaged charging is the most expensive way to add EVs.** It adds 3.14 bn EUR/a without a CO2 limit, 4.52 bn EUR/a
  at the 50 % cap and 5.37 bn EUR/a at the 20 % cap, because cars charge in the evening peak.
* **Smart charging cuts that extra cost by about half or more:** -1.51, -2.93 and -3.75 bn EUR/a versus unmanaged.
  Without a CO2 limit, smart charging also lowers emissions below the no-EV case (82.31 vs 88.96 Mt), because charging
  moves into hours with surplus wind and solar and VRE curtailment falls from 4.71 to 2.65 TWh.
* **V2G adds further savings:** -2.27, -4.31 and -5.43 bn EUR/a versus unmanaged. At the 20 % cap, V2G with 15 million
  cars costs 46.185 bn EUR/a, 0.057 bn EUR/a **less** than the system without any EVs (46.242), even though the cars add
  36.7 TWh of driving demand. The flexibility is worth slightly more than the energy. This difference is tiny and
  should not be read as EVs being free.
* **V2G replaces stationary batteries.** Without a CO2 limit and at the 50 % cap, no stationary battery is built when
  all cars can do V2G. At the 20 % cap the stationary battery falls from 263.6 GWh (no EVs) to 90.9 GWh with V2G, and to
  0 with 30 million V2G cars. With 30 million V2G cars at the 20 % cap, system cost is 47.302 bn EUR/a, 1.06 bn EUR/a
  above no EVs, for twice the driving demand.
* **Partial participation:** if only half the cars use V2G and the other half charge unmanaged, the saving versus
  unmanaged is -1.90, -3.16 and -3.15 bn EUR/a. At the 20 % cap this mix (48.462) is slightly **worse** than smart
  charging without V2G (47.862), because the unmanaged half still charges in the evening.
* **Peak charging power rises with smart charging.** The peak EV grid draw is 19.4 GW unmanaged, but 45.7-66.7 GW with
  smart charging or V2G, and 93.2 GW with 30 million V2G cars, because the optimiser charges many cars at once in cheap
  hours. Distribution grids are not modelled, so these peaks are an upper bound on simultaneity, not a forecast.

Resolution check against hourly solves (same model, `step_hours=1`, `results/ev_resolution_check.csv`):

| case | metric | hourly | 3-hourly | difference |
|---|---|---:|---:|---:|
| noev_unc | system cost [bn EUR/a] | 33.230 | 33.160 | -0.21 % |
| noev_unc | CO2 [Mt/a] | 89.83 | 88.96 | -0.97 % |
| noev_unc | solve time [s] | 163 | 14 | about 12x faster |
| v2g_cap020 | system cost [bn EUR/a] | 46.104 | 46.185 | +0.18 % |
| v2g_cap020 | V2G to grid [TWh/a] | 17.55 | 16.61 | -5.3 % |
| v2g_cap020 | stationary battery [GWh] | 103.0 | 90.9 | -11.8 % |
| v2g_cap020 | solve time [s] | 213 | 29 | about 7x faster |

System cost is within 0.21 % for these two cases. Storage quantities are more sensitive to the time step: the 3-hourly
run feeds back 5.3 % less V2G energy and builds 11.8 % less stationary battery in `v2g_cap020`. The hourly no-EV 20 %
cap case was not solved, so the small -0.057 bn EUR/a difference between `v2g_cap020` and `noev_cap020` is a 3-hourly
result only.

## Limitations

* Vehicle, charger, bidirectional-charger and battery-degradation costs are excluded, and users are assumed to accept
  optimiser-controlled charging and discharging. Real participation would be lower and would cost money.
* The mobility profile is one average week of traffic counts repeated over the year; it is not measured plug-in behaviour.
  Availability is a PyPSA-Eur heuristic based on traffic counts.
* Perfect foresight, one node, no distribution-grid or connection-capacity limits, no charging at work versus home split.
* The fleet size (15 or 30 million BEVs) is a scenario, not a forecast.
* Evening shares and peak draws in the 3-hourly results refer to 3-hour blocks.

## Reproduce

```bash
pypsalab ev --out results --figures figures      # 16 cases, 3-hourly, about 6-7 min; writes results/ev_sweep.csv,
                                                # results/ev_comparison.csv and figures/ev_flexibility.png
pytest -q
```
