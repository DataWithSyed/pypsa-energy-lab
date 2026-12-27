# Demand response: a shiftable share of load as a flexibility option versus battery (v0.10.0)

Backlog item 10. A share of the German electricity demand can be moved in time within a shifting window, and this
demand response (DR) is compared with the stationary battery as a flexibility option. Battery and hydrogen storage stay
available on the power side unless stated otherwise. Module `pypsalab.dr`, CLI `pypsalab dr`.

## Model

* **Shiftable share:** in every snapshot a share `share` of the load can be reduced or deferred. DR is one generator
  "demand response" with dispatch `p_dr`, positive when demand is reduced and negative when deferred demand is consumed,
  bounded by `-share x load_t <= p_dr_t <= share x load_t`. The shiftable part of demand therefore stays between 0 and
  twice its baseline.
* **Energy balance per window:** for every shifting window, `sum_t w_t x p_dr_t = 0`. Shifting is lossless, and DR cannot
  shed load. The default window is the calendar day in Europe/Berlin local time; one case uses the ISO week.
* **CO2 caps** are 50 % and 20 % of the emissions of the no-DR case without a CO2 limit (88.96 Mt at 3-hourly resolution).
* Greenfield, perfect foresight, one node, no distribution-grid limits. Hydrogen storage is available in all cases.

## Scenario assumptions (not measured values)

* **Shiftable share:** 5 %, 10 % and 20 % of load in every hour. These are scenario assumptions, not estimates of the
  German DR potential.
* **Window length:** one calendar day (default) or one ISO week (one case). Energy cannot be moved across windows.
* **Zero enabling cost:** DR has no investment, operating, automation, metering or compensation cost. Because DR is free,
  **all DR savings reported here are an upper bound** on the value of DR to the power system. Real DR costs money and
  participation would be lower, so real savings would be smaller.
* Consumers are assumed to accept optimiser-controlled shifting within the window, with perfect foresight.

## Resolution

All 15 cases use **3-hourly blocks of 2019 (2,920 snapshots)**. The sweep took about 5.9 minutes (10-32 s per solve).

## Cases

| CO2 level | no DR | 5 % shiftable | 10 % shiftable | 20 % shiftable |
|---|---|---|---|---|
| no CO2 limit | dr00_unc | dr05_unc | dr10_unc | dr20_unc |
| 50 % cap | dr00_cap050 | dr05_cap050 | dr10_cap050 | dr20_cap050 |
| 20 % cap | dr00_cap020 | dr05_cap020 | dr10_cap020 | dr20_cap020 |

Plus, at the 20 % cap: `dr10_week_cap020` (10 % shiftable, weekly window), `nobatt_dr00_cap020` (no stationary battery,
no DR) and `nobatt_dr10_cap020` (no stationary battery, 10 % shiftable, daily window).

## Results (3-hourly, 2019)

System cost in bn EUR/a. "vs no DR" compares with the no-DR case of the same CO2 level and battery availability
(`results/dr_comparison.csv`).

| case | system cost | vs no DR | CO2 [Mt] | CO2 shadow [EUR/t] | shifted [TWh/a] | peak net load [GW] | battery [GWh] | H2 store [GWh] | VRE curtailment [TWh] |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| dr00_unc | 33.160 | 0 | 88.96 | 0 | 0 | 75.91 | 1.8 | 0 | 4.71 |
| dr05_unc | 32.796 | -0.364 | 86.31 | 0 | 11.02 | 79.11 | 0.9 | 0 | 4.47 |
| dr10_unc | 32.484 | -0.676 | 84.39 | 0 | 20.64 | 82.88 | 0 | 0 | 4.24 |
| dr20_unc | 32.170 | -0.990 | 79.70 | 0 | 35.49 | 90.04 | 0 | 0 | 5.40 |
| dr00_cap050 | 36.629 | 0 | 44.48 | 196.4 | 0 | 75.91 | 52.1 | 0 | 49.01 |
| dr05_cap050 | 36.027 | -0.603 | 44.48 | 195.5 | 11.09 | 79.70 | 28.2 | 0 | 48.32 |
| dr10_cap050 | 35.512 | -1.118 | 44.48 | 192.4 | 20.65 | 83.50 | 10.4 | 0 | 47.31 |
| dr20_cap050 | 34.881 | -1.748 | 44.48 | 169.4 | 35.77 | 91.09 | 0 | 0 | 41.55 |
| dr00_cap020 | 46.242 | 0 | 17.79 | 574.4 | 0 | 75.91 | 263.6 | 951.4 | 106.69 |
| dr05_cap020 | 45.482 | -0.760 | 17.79 | 571.0 | 11.17 | 79.26 | 234.7 | 789.4 | 107.48 |
| dr10_cap020 | 44.844 | -1.398 | 17.79 | 560.2 | 21.51 | 82.96 | 223.3 | 618.6 | 108.05 |
| dr20_cap020 | 43.860 | -2.381 | 17.79 | 550.2 | 38.82 | 90.51 | 162.2 | 445.3 | 114.17 |
| dr10_week_cap020 | 42.383 | -3.858 | 17.79 | 539.9 | 23.11 | 83.50 | 201.7 | 35.8 | 104.76 |
| nobatt_dr00_cap020 | 49.719 | 0 | 17.79 | 687.5 | 0 | 75.91 | - | 2,233.8 | 149.35 |
| nobatt_dr10_cap020 | 46.977 | -2.742 | 17.79 | 666.4 | 21.19 | 83.40 | - | 1,871.1 | 134.26 |

Peak load of the baseline demand is 75.91 GW in every case. "Peak net load" is the peak of baseline load minus `p_dr`.

![Demand response](../figures/demand_response.png)

### Findings

* **Free daily DR lowers system cost, more so when the CO2 cap is tight.** Savings versus no DR are 0.36 / 0.68 /
  0.99 bn EUR/a without a CO2 limit, 0.60 / 1.12 / 1.75 bn EUR/a at the 50 % cap and 0.76 / 1.40 / 2.38 bn EUR/a at the
  20 % cap (5 / 10 / 20 % shiftable). These are upper bounds because DR is assumed free.
* **Diminishing returns per unit of shifted energy.** The average saving per MWh shifted falls as the share grows:
  33.0 -> 32.8 -> 27.9 EUR/MWh without a CO2 limit, 54.4 -> 54.1 -> 48.9 at the 50 % cap and 68.0 -> 65.0 -> 61.4 at the
  20 % cap. Shifted energy is 11.0-11.2 TWh/a at 5 %, 20.6-21.5 TWh/a at 10 % and 35.5-38.8 TWh/a at 20 %.
* **DR displaces the stationary battery.** Without a CO2 limit the small battery (1.8 GWh) disappears from 10 %
  shiftable. At the 50 % cap the battery falls from 52.1 GWh to 28.2, 10.4 and 0 GWh. At the 20 % cap it falls from
  263.6 GWh to 234.7, 223.3 and 162.2 GWh, so daily DR reduces but does not replace the battery there.
* **DR also reduces hydrogen storage at the 20 % cap:** the H2 store falls from 951.4 GWh to 789.4, 618.6 and 445.3 GWh,
  and electrolysis from 3.55 to 1.98 GW_e.
* **Without a CO2 limit, DR lowers emissions:** 88.96 -> 86.31 -> 84.39 -> 79.70 Mt, because deferred demand moves into
  hours with cheaper, lower-carbon generation.
* **The shifting window matters more than the share.** At the 20 % cap, 10 % shiftable within a week saves 3.858 bn EUR/a,
  more than 20 % shiftable within a day (2.381 bn EUR/a), and cuts the H2 store from 618.6 to 35.8 GWh. Weekly shifting
  lets demand move across days, which daily shifting cannot do.
* **DR is worth more when there is no battery.** At the 20 % cap without a stationary battery, 10 % daily DR saves
  2.742 bn EUR/a (49.719 -> 46.977), against 1.398 bn EUR/a with the battery. Still, no-battery + 10 % DR (46.977) costs
  0.736 bn EUR/a more than battery without DR (46.242), so 10 % daily DR does not fully replace the battery.
* **Surprise: peak net load rises with DR.** The peak of baseline load minus DR is 75.91 GW without DR and rises to
  79.1-79.7 GW (5 %), 82.9-83.5 GW (10 %) and 90.0-91.1 GW (20 %), because deferred demand is recovered in hours that
  already have high load or cheap supply. DR here shifts energy away from expensive hours; it does not act as peak
  shaving in this formulation, and the higher net-load peak is met by generation and storage.
* **Curtailment does not fall everywhere.** VRE curtailment falls with DR without a CO2 limit (4.71 -> 4.24 TWh at 10 %)
  and at the 50 % cap (49.01 -> 41.55 TWh at 20 %), but **rises** at the 20 % cap (106.69 -> 114.17 TWh at 20 %), where DR
  changes the VRE mix and the storage operation.

### Resolution check

Hourly spot checks (same model, `step_hours=1`, `results/dr_resolution_check.csv`). The hourly CO2 caps use the hourly
no-DR unconstrained emissions (89.83 Mt), so the hourly 20 % cap is 17.97 Mt versus 17.79 Mt at 3-hourly resolution.

| case | metric | hourly | 3-hourly | difference |
|---|---|---:|---:|---:|
| dr00_unc | system cost [bn EUR/a] | 33.230 | 33.160 | -0.21 % |
| dr00_unc | CO2 [Mt/a] | 89.83 | 88.96 | -0.97 % |
| dr00_unc | battery [GWh] | 0.09 | 1.84 | small absolute difference |
| dr00_unc | solve time [s] | 160 | 14 | about 12x faster |
| dr10_cap020 | system cost [bn EUR/a] | 44.912 | 44.844 | -0.15 % |
| dr10_cap020 | shifted energy [TWh/a] | 22.42 | 21.51 | -4.0 % |
| dr10_cap020 | battery [GWh] | 229.6 | 223.3 | -2.7 % |
| dr10_cap020 | peak net load [GW] | 83.87 | 82.96 | -1.1 % |
| dr10_cap020 | solve time [s] | 150 | 31 | about 5x faster |

System cost is within 0.21 % for these two cases. The hourly no-DR 20 % cap case was not solved, so the DR saving at the
20 % cap is a 3-hourly result only.

## Limitations

* The shiftable share, the window length and the zero enabling cost are scenario assumptions. Free DR is an upper bound.
* Shifting is lossless and limited to the window; load shedding, rebound beyond the window, payback effects and consumer
  behaviour are not modelled.
* The DR generator can reduce or increase the shiftable part by up to the share of the baseline load in each snapshot;
  there is no limit on how long a shift can last within the window other than the energy balance.
* Perfect foresight, one node, no distribution-grid or connection-capacity limits.
* Results use 3-hourly blocks of 2019; one weather year only.

## Reproduce

```bash
pypsalab dr --out results --figures figures      # 15 cases, 3-hourly, about 6 min; writes results/dr_sweep.csv,
                                                # results/dr_comparison.csv and figures/demand_response.png
pytest -q
```
