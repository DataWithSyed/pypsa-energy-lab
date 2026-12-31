# Network clustering: 1, 5 and 10 nodes (v0.11.0)

How much does the German transmission grid change the cost and location of a greenfield power system?
This feature groups the open PyPSA-Eur transmission network into 1, 5 or 10 clusters and compares
linearised optimal power flow on the aggregated grid with an unlimited "copper plate" for the same clusters.
All five published cases cover the full year 2019 at **6-hourly resolution (1,460 snapshots)**, without a CO2 limit
or a CO2 price. All five terminated **optimal** in HiGHS (interior point with crossover); the largest nodal
balance residual is 1.0e-10 MW.

## Data

Sources, extraction notes and licences are in [data/grid/README.md](../data/grid/README.md).

- **Grid:** B. Xiong, D. Fioriti, F. Neumann, I. Riepin and T. Brown (2024),
  *Prebuilt Electricity Network for PyPSA-Eur based on OpenStreetMap Data*, v0.1,
  [doi:10.5281/zenodo.12799202](https://doi.org/10.5281/zenodo.12799202), ODbL 1.0,
  © OpenStreetMap contributors. The German extract has 750 buses, 848 AC lines and 192 transformers.
  The model uses the largest connected component of AC buses that are not marked under construction:
  737 buses, all 848 AC lines and 192 transformers. Transformers connect buses when finding components;
  only lines crossing cluster boundaries become corridors.
- **Weather:** hourly ERA5 reanalysis for 2019 at 12 sites, via the
  [Open-Meteo historical weather API](https://open-meteo.com/en/docs/historical-weather-api) (CC BY 4.0).
- **Load and offshore wind:** Open Power System Data time series 2020-10-06 (CC BY 4.0).
- **Costs:** PyPSA technology-data v0.16.0, 2030 costs in EUR2025, 7 % discount rate ([ASSUMPTIONS.md](ASSUMPTIONS.md)).
- **Alternative demand proxy:** Natural Earth populated places (public domain), not used in the five published cases.

## Method and assumptions

1. **Clustering.** Deterministic k-means (seed 0, best of 10 k-means++ starts) on unweighted bus coordinates,
   projected approximately to kilometres. Clusters are numbered from north to south. Lines between the same pair
   of clusters are merged: thermal ratings add, and impedance is the parallel combination, referred to 380 kV.
   The 5-node model has 6 corridors and the 10-node model has 17.
2. **Line parameters (assumed standard types).** 220 kV: 1.29 kA, 0.301 ohm/km; 380 kV: 2.58 kA, 0.246 ohm/km
   per circuit (PyPSA standard line types Al/St 240/40, 2- and 4-bundle). Rating = sqrt(3) x voltage x current x circuits.
   Usable capacity is **70 %** of the rating, an N-1 security allowance (the PyPSA-Eur default). The 9 underground
   lines use the same standard types. Flows are lossless linearised power flows.
3. **Demand (proxy).** Each cluster receives German load in proportion to its number of transmission buses.
   This is not measured regional demand, and every cluster has the same national load shape.
4. **Regional wind and solar (calibrated proxies).** Each bus takes the nearest weather site; cluster profiles average
   the hourly outputs over the cluster's buses. Wind uses a generic cubic power curve (cut-in 3 m/s, rated 12 m/s,
   cut-out 25 m/s); solar uses shortwave radiation / 1000 x 0.85. Each technology is then multiplied by one national
   factor and clipped to [0, 1], so that its bus-weighted annual mean equals the OPSD national mean 2019 capacity factor
   (onshore wind factor 1.572, solar factor 0.860). The OPSD capacity factors include historical curtailment.
   Conversion happens hourly, before averaging into 6-hour blocks.
5. **Offshore wind (proxy).** Limited to 70 GW nationally, split among buses at or north of 53.4 degrees latitude.
   Every offshore generator uses the national OPSD offshore profile.
6. **Other technologies.** Each cluster can build CCGT, OCGT, batteries and a hydrogen chain. Onshore wind and solar
   have no regional capacity limits. Storage can only exchange electricity locally; there is no hydrogen or battery
   transport between clusters. Germany is an island: no imports or exports.
7. **Copper plate.** The same clusters and profiles, connected without transmission constraints.
   The single-node case is itself a copper plate.
8. **Published grid cases fix the existing grid** and exclude the cost of existing generation and transmission.
   Load shedding costs 10,000 EUR/MWh and is reported as unserved energy.

## Results

| case | cost bn EUR/a | vs 1 node | EUR/MWh of load | CO2 Mt/a | CO2 vs 1 node | unserved GWh | solve time s |
|---|---|---|---|---|---|---|---|
| 1 node | 33.051 | +0.00 % | 67.39 | 87.53 | +0.0 % | 11.01 | 5.6 |
| 5 nodes, grid | 33.314 | +0.80 % | 67.92 | 94.03 | +7.4 % | 0.00 | 98.6 |
| 5 nodes, copper plate | 33.003 | -0.14 % | 67.29 | 86.70 | -1.0 % | 0.00 | 109.6 |
| 10 nodes, grid | 33.448 | +1.20 % | 68.19 | 96.84 | +10.6 % | 3.44 | 549.4 |
| 10 nodes, copper plate | 32.918 | -0.40 % | 67.11 | 86.65 | -1.0 % | 0.00 | 466.7 |

| case | onshore GW | offshore GW | solar GW | CCGT GW | OCGT GW | VRE curtailment TWh | hours with congestion | mean price spread EUR/MWh |
|---|---|---|---|---|---|---|---|---|
| 1 node | 0.0 | 57.3 | 0.0 | 33.4 | 33.6 | 4.55 | 0 | 0.00 |
| 5 nodes, grid | 17.5 | 42.7 | 0.0 | 35.4 | 32.5 | 3.72 | 1,554 | 3.94 |
| 5 nodes, copper plate | 7.0 | 54.0 | 0.0 | 33.2 | 33.9 | 5.19 | 0 | 0.00 |
| 10 nodes, grid | 25.9 | 33.1 | 8.4 | 36.5 | 31.5 | 3.24 | 2,178 | 4.19 |
| 10 nodes, copper plate | 13.1 | 49.9 | 0.0 | 33.2 | 34.1 | 5.92 | 0 | 0.00 |

![Network clustering](../figures/network_clusters.png)

The maps show the transmission-grid cases. Map labels are load-weighted annual prices in EUR/MWh; red corridors are
congested (flow at or above 99 % of the limit) for more than 10 % of the year. A snapshot counts as congested if at least
one corridor is congested. Mean price spread is the time average of the difference between the highest and lowest
nodal price.

### What the results show

- **With the grid, cost rises moderately:** from 33.051 bn EUR/a at 1 node to
  33.314 at 5 nodes (+0.80 %)
  and 33.448 at 10 nodes (+1.20 %).
  Compared with the copper plate at the same clustering, transmission constraints add
  0.311 bn EUR/a at 5 nodes and 0.530 bn EUR/a at 10 nodes.
- **Emissions change proportionally more than cost:** CO2 rises from 87.53 to
  94.03 and 96.84 Mt/a
  (+10.6 % at 10 nodes). Offshore wind falls from
  57.3 to 42.7 and 33.1 GW,
  while onshore wind rises from 0 to 17.5 and 25.9 GW.
  Solar is built only in the 10-node grid case (8.4 GW).
- **Surprising: the copper-plate systems get cheaper with more nodes.** With unlimited transmission, regional detail lets the
  optimiser put onshore wind and solar in the better locations, whereas the single node sees only the averaged profile.
  The two effects act in opposite directions when going from 1 node to a multi-node grid.
- **Surprising: curtailment falls as the grid becomes more detailed.** Curtailment is 4.55 TWh at
  1 node, 3.72 at 5 and 3.24 TWh at 10 nodes
  with the grid. Offshore wind investment also falls, and gas generation increases. The copper-plate
  cases curtail more than their constrained counterparts, so lower curtailment here does not mean a better supply mix.
- **Onshore wind and solar are highly concentrated.** With no land or siting limits, all
  25.9 GW of onshore wind in the 10-node grid case is in C6, and all solar is in C9.
  C1 and C2 have higher onshore wind capacity factors than C6 but export offshore wind and face congested corridors.
- **No battery or hydrogen storage is built** in any of the five cases. Without a CO2 limit or price, gas covers
  periods of low renewable output.
- Load shedding is small: 11.01 GWh at 1 node and
  3.44 GWh at 10 nodes (all in C6), and zero in the other cases.

These nodal prices are model shadow prices. Germany is a single bidding zone, and this is a paper model, not a forecast
or financial or policy advice.

### 5 nodes with the grid

| cluster | buses | load share | onshore wind CF | solar CF | onshore GW | offshore GW | solar GW | gas GW | load-weighted price EUR/MWh |
|---|---|---|---|---|---|---|---|---|---|
| C1 | 134 | 18.2 % | 0.306 | 0.091 | 0.0 | 24.2 | 0.0 | 10.2 | 67.18 |
| C2 | 100 | 13.6 % | 0.286 | 0.095 | 0.7 | 18.5 | 0.0 | 10.4 | 67.16 |
| C3 | 237 | 32.2 % | 0.288 | 0.094 | 16.8 | 0.0 | 0.0 | 16.3 | 70.13 |
| C4 | 157 | 21.3 % | 0.193 | 0.102 | 0.0 | 0.0 | 0.0 | 14.5 | 70.25 |
| C5 | 109 | 14.8 % | 0.201 | 0.103 | 0.0 | 0.0 | 0.0 | 16.7 | 70.51 |

Congested corridors:

| corridor | usable limit GW | absolute flow TWh/a | net flow TWh/a (first to second cluster) | congested hours |
|---|---|---|---|---|
| C2-C5 | 7.82 | 32.9 | 29.2 | 1,260 |
| C1-C3 | 13.79 | 59.1 | 56.1 | 1,104 |

### 10 nodes with the grid

| cluster | buses | load share | onshore wind CF | solar CF | onshore GW | offshore GW | solar GW | gas GW | load-weighted price EUR/MWh |
|---|---|---|---|---|---|---|---|---|---|
| C1 | 60 | 8.1 % | 0.319 | 0.089 | 0.0 | 18.5 | 0.0 | 4.3 | 66.65 |
| C2 | 37 | 5.0 % | 0.322 | 0.091 | 0.0 | 13.7 | 0.0 | 4.2 | 66.66 |
| C3 | 90 | 12.2 % | 0.297 | 0.091 | 0.0 | 0.9 | 0.0 | 11.1 | 70.35 |
| C4 | 54 | 7.3 % | 0.270 | 0.096 | 0.0 | 0.0 | 0.0 | 3.4 | 69.45 |
| C5 | 69 | 9.4 % | 0.259 | 0.095 | 0.0 | 0.0 | 0.0 | 4.3 | 70.33 |
| C6 | 140 | 19.0 % | 0.304 | 0.094 | 25.9 | 0.0 | 0.0 | 14.7 | 70.24 |
| C7 | 55 | 7.5 % | 0.233 | 0.100 | 0.0 | 0.0 | 0.0 | 5.8 | 70.01 |
| C8 | 118 | 16.0 % | 0.203 | 0.101 | 0.0 | 0.0 | 0.0 | 9.0 | 70.48 |
| C9 | 69 | 9.4 % | 0.176 | 0.105 | 0.0 | 0.0 | 8.4 | 6.3 | 70.37 |
| C10 | 45 | 6.1 % | 0.185 | 0.105 | 0.0 | 0.0 | 0.0 | 5.0 | 70.27 |

Congested corridors:

| corridor | usable limit GW | absolute flow TWh/a | net flow TWh/a (first to second cluster) | congested hours |
|---|---|---|---|---|
| C1-C2 | 2.38 | 10.5 | -4.4 | 1,248 |
| C1-C3 | 13.79 | 55.0 | 50.2 | 1,044 |
| C3-C5 | 6.48 | 34.9 | 34.9 | 1,014 |
| C2-C4 | 7.82 | 37.2 | 37.2 | 450 |
| C5-C8 | 2.38 | 6.8 | 5.7 | 270 |
| C6-C8 | 13.42 | 58.3 | 58.2 | 258 |
| C3-C6 | 7.82 | 20.3 | 9.9 | 240 |
| C5-C6 | 2.38 | 7.9 | -7.8 | 186 |

## Time resolution check

The 10-node grid case did not reach an optimal solution in about an hour at 3-hourly resolution, and no result from that
attempt was saved. The published comparison therefore uses 6-hourly data for every node count. Earlier optimal 3-hourly
results exist for three cases:

| case | 3-hourly cost bn EUR/a | 6-hourly cost bn EUR/a | 6-hourly vs 3-hourly | 3-hourly CO2 Mt/a | 6-hourly CO2 Mt/a |
|---|---|---|---|---|---|
| 1 node | 33.161 | 33.051 | -0.33 % | 88.98 | 87.53 |
| 5 nodes, grid | 33.423 | 33.314 | -0.33 % | 95.51 | 94.03 |
| 5 nodes, copper plate | 33.159 | 33.003 | -0.47 % | 88.82 | 86.70 |

The 6-hourly costs are 0.33-0.47 % lower in these three cases. The cost increase from 1 to 5 nodes with the grid is
0.262 bn EUR/a at 3 hours and
0.263 bn EUR/a at 6 hours.
There is no 3-hourly or hourly result for 10 nodes. Earlier single-node results in this repository use the OPSD national
profiles directly, so they differ slightly from the single-node case here, which uses the calibrated regional proxies.

## Limitations

- The grid snapshot (2024 dataset) is combined with 2019 weather and load. The dataset contains no internal German DC links.
- Coarse clusters ignore congestion inside a cluster. Several geographic k-means clusters are not fully connected
  internally within the extracted German grid; each cluster is still modelled as one node.
- Demand, renewable profiles and offshore locations rely on the proxies listed above.
- No cross-border trade, transmission losses, existing plants, grid expansion, CO2 pricing or land limits in the published cases.
- Six-hour averaging smooths short peaks and reduces the detail available for storage operation.
- The LP can have alternative optima; individual cluster capacities may shift between clusters at nearly the same cost.

CO2-cap comparisons and the additional sensitivity cases (stronger grid, transport model, grid expansion, city-based
demand) are implemented in the code but are not part of this published analysis.

## Reproduce

```bash
pypsalab clusters                          # 5 core cases, full-year 2019, 6-hourly; about 21 min sequentially
# or: python scripts/run_clusters_core.py
pypsalab clusters --out /tmp/clusters      # recompute from scratch in another directory
pypsalab clusters --weeks 4 --out /tmp/clusters-weeks --figures /tmp/clusters-weeks   # smaller representative-period run
```

Run from the repository root. Cases run one after another, and existing optimal results in the output directory are reused.
The default solver limit is 1,200 s per case (change with `--time-limit`). If a solve does not end optimal, the run stops
with an error and that case is not saved. If a finer resolution is too slow, run a coarser step or representative weeks
for **all** node counts in a separate output directory. Representative weeks are evenly spaced seven-day periods, weighted
to 8,760 hours; storage carries over between the selected weeks, so this is only an approximation.

Output: `results/clusters_6h/clusters_sweep.csv` and node and corridor details in `results/clusters_6h/clusters/`.
The 3-hourly check is in `results/clusters_sweep.csv` and `results/clusters/`.
Corridor results and cluster maps derived from the grid are under ODbL 1.0.

```python
from pypsalab.clusters import GridCase, build_cluster_network, solve_clusters, summarise_clusters

n = build_cluster_network(GridCase("five", clusters=5, mode="lopf"), step_hours=6)
solve_clusters(n)
summary, nodes, corridors = summarise_clusters(n)
```
