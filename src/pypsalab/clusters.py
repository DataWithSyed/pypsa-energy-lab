"""Network clustering of the German transmission grid: 1, 5 and 10 nodes (backlog 11).

Grid: PyPSA-Eur prebuilt OpenStreetMap network v0.1 (ODbL 1.0).
Regional onshore wind and solar profiles are proxies derived from Open-Meteo ERA5 weather.
Germany is modelled as an island; cross-border flows are excluded. Paper model only.
"""
from __future__ import annotations

import gc
import signal
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import pypsa

from .costs import annuity, load_costs
from .data import data_dir, downsample, load_hourly

VRE = ("onwind", "offwind", "solar")
TECHS = ("onwind", "offwind", "solar", "CCGT", "OCGT")
SECURITY = 0.7                 # PyPSA-Eur default s_max_pu
# PyPSA-Eur default line types; currents and reactances from PyPSA standard line types.
# 220 kV: Al/St 240/40 2-bundle 220.0; 380 kV: Al/St 240/40 4-bundle 380.0.
LINE_TYPES = {220.0: {"i_nom": 1.29, "x": 0.301, "r": 0.06},
              380.0: {"i_nom": 2.58, "x": 0.246, "r": 0.03}}
OFFSHORE_MIN_LAT = 53.4        # assumption: buses at or north of this latitude can land offshore wind
HVAC_COST_PER_MW_KM = 750.0    # PyPSA technology-data v0.16.0, HVAC overhead, EUR2025/MW/km
HVAC_FOM = 1.5
HVAC_LIFETIME = 40.0
LENGTH_FACTOR = 1.25           # PyPSA-Eur default expansion length factor
MODES = ("lopf", "transport", "copper", "expand")


@dataclass
class GridCase:
    name: str
    clusters: int = 1
    mode: str = "lopf"
    cap_fraction: float | None = None
    grid_scale: float = 1.0
    load_allocation: str = "buses"   # "buses" or "cities"
    profiles: str = "regional"       # "regional" or "opsd" (single node only)


def project(lon, lat) -> np.ndarray:
    """Approximate equirectangular projection in km."""
    return np.column_stack([np.asarray(lon, float) * 111.2 * np.cos(np.deg2rad(51.2)),
                            np.asarray(lat, float) * 111.2])


def connected_components(nodes, edges) -> list[list]:
    parent = {x: x for x in nodes}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in edges:
        if a in parent and b in parent:
            parent[find(a)] = find(b)
    groups: dict = {}
    for x in nodes:
        groups.setdefault(find(x), []).append(x)
    return sorted(groups.values(), key=len, reverse=True)


def load_grid(path: Path | None = None):
    """AC buses in the largest connected component, AC lines and transformers."""
    p = Path(path) if path else data_dir() / "grid"
    b = pd.read_csv(p / "de_buses.csv").set_index("bus_id").sort_index()
    l = pd.read_csv(p / "de_lines.csv")
    t = pd.read_csv(p / "de_transformers.csv")
    ac = b[(b.dc == 0) & (b.under_construction == 0)]
    comp = connected_components(list(ac.index), list(zip(l.bus0, l.bus1)) + list(zip(t.bus0, t.bus1)))
    ac = ac.loc[sorted(comp[0])].copy()
    keep = set(ac.index)
    l = l[l.bus0.isin(keep) & l.bus1.isin(keep)].copy()
    t = t[t.bus0.isin(keep) & t.bus1.isin(keep)].copy()
    if not set(l.voltage_kv).issubset(LINE_TYPES):
        raise ValueError("AC line with unsupported voltage")
    l["rating_mw"] = [np.sqrt(3) * v * LINE_TYPES[v]["i_nom"] * c
                      for v, c in zip(l.voltage_kv, l.circuits)]
    # Refer each circuit's reactance to a common 380 kV level.
    ref = (380.0 / l.voltage_kv) ** 2 / l.circuits
    l["x_ohm"] = [LINE_TYPES[v]["x"] for v in l.voltage_kv] * l.length_km * ref
    l["r_ohm"] = [LINE_TYPES[v]["r"] for v in l.voltage_kv] * l.length_km * ref
    return ac, l, t


def kmeans(x: np.ndarray, k: int, seed: int = 0, starts: int = 10):
    """Deterministic k-means with k-means++ initialisation; best of several starts."""
    x = np.asarray(x, float)
    if not isinstance(k, (int, np.integer)) or k < 1 or k > len(x):
        raise ValueError(f"number of clusters must be between 1 and {len(x)}")
    rng = np.random.default_rng(seed)
    best = None
    for _ in range(1 if k == 1 else starts):
        centers = [x[rng.integers(len(x))]]
        for _ in range(1, k):
            d = ((x[:, None, :] - np.array(centers)[None, :, :]) ** 2).sum(2).min(1)
            centers.append(x[rng.choice(len(x), p=d / d.sum())] if d.sum() > 0
                           else x[rng.integers(len(x))])
        c = np.array(centers, dtype=float)
        for _ in range(100):
            lab = ((x[:, None, :] - c[None, :, :]) ** 2).sum(2).argmin(1)
            nc = c.copy()
            for j in range(k):
                if (lab == j).any():
                    nc[j] = x[lab == j].mean(0)
            if np.allclose(nc, c, atol=1e-8):
                break
            c = nc
        d = ((x[:, None, :] - c[None, :, :]) ** 2).sum(2)
        lab = d.argmin(1)
        inertia = float(d.min(1).sum())
        if best is None or inertia < best[0]:
            best = (inertia, lab.copy(), c.copy())
    return best[1], best[2]


def nearest(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return ((a[:, None, :] - b[None, :, :]) ** 2).sum(2).argmin(1)


def cluster_grid(k: int, seed: int = 0, load_allocation: str = "buses"):
    """Return (cluster nodes, aggregated corridors, bus-to-cluster mapping)."""
    ac, lines, _ = load_grid()
    x = project(ac.lon, ac.lat)
    lab, centers = kmeans(x, k, seed=seed)
    order = sorted(range(k), key=lambda j: (-centers[j, 1], centers[j, 0]))
    names = {j: f"C{i + 1}" for i, j in enumerate(order)}
    mapping = pd.Series([names[j] for j in lab], index=ac.index, name="cluster")

    if load_allocation == "buses":
        weights = mapping.value_counts().astype(float)
    elif load_allocation == "cities":
        cities = pd.read_csv(data_dir() / "grid" / "de_cities.csv")
        idx = nearest(project(cities.lon, cities.lat), x)
        cl = mapping.to_numpy()[idx]
        weights = pd.Series(cities.population.to_numpy(float)).groupby(cl).sum()
    else:
        raise ValueError(f"unknown load allocation {load_allocation!r}")

    p = data_dir() / "grid"
    sites = pd.read_csv(p / "weather_sites.csv").set_index("site")
    ac["site"] = nearest(x, project(sites.lon, sites.lat))
    ac["cluster"] = mapping

    rows = []
    coastal_total = int((ac.lat >= OFFSHORE_MIN_LAT).sum())
    for i in range(k):
        name = f"C{i + 1}"
        sub = ac[ac.cluster == name]
        rows.append(dict(cluster=name, buses=len(sub), lon=float(sub.lon.mean()), lat=float(sub.lat.mean()),
                         load_share=float(weights.get(name, 0.0)) / float(weights.sum()),
                         offshore_share=float((sub.lat >= OFFSHORE_MIN_LAT).sum()) / coastal_total))
    nodes = pd.DataFrame(rows).set_index("cluster")

    corridors = []
    c0 = lines.bus0.map(mapping)
    c1 = lines.bus1.map(mapping)
    cross = lines[c0 != c1].copy()
    if len(cross):
        order_num = {f"C{i + 1}": i for i in range(k)}
        pairs = []
        for a, b in zip(c0[c0 != c1], c1[c0 != c1]):
            pairs.append((a, b) if order_num[a] < order_num[b] else (b, a))
        cross["a"] = [a for a, _ in pairs]
        cross["b"] = [b for _, b in pairs]
        for (a, b), g in cross.groupby(["a", "b"], sort=False):
            rating = float(g.rating_mw.sum())
            corridors.append(dict(corridor=f"{a}-{b}", bus0=a, bus1=b, lines=len(g),
                                  rating_mw=rating,
                                  length_km=float((g.length_km * g.rating_mw).sum() / rating),
                                  x_ohm=float(1.0 / (1.0 / g.x_ohm).sum()),
                                  r_ohm=float(1.0 / (1.0 / g.r_ohm).sum())))
    corr = pd.DataFrame(corridors, columns=["corridor", "bus0", "bus1", "lines", "rating_mw",
                                            "length_km", "x_ohm", "r_ohm"]).set_index("corridor")
    if len(corr):
        corr = corr.astype({"lines": int, "rating_mw": float, "length_km": float,
                            "x_ohm": float, "r_ohm": float})
        corr["_o"] = [order_num[a] * 1000 + order_num[b] for a, b in zip(corr.bus0, corr.bus1)]
        corr = corr.sort_values("_o").drop(columns="_o")
    return nodes, corr, ac


def wind_curve(speed) -> np.ndarray:
    """Generic assumed wind power curve: cut-in 3, rated 12, cut-out 25 m/s."""
    v = np.asarray(speed, float)
    out = np.zeros_like(v)
    ramp = (v >= 3) & (v < 12)
    out[ramp] = (v[ramp] ** 3 - 27.0) / (12.0 ** 3 - 27.0)
    out[(v >= 12) & (v < 25)] = 1.0
    return out


def _calibrate(site_cf: pd.DataFrame, weights: np.ndarray, target: float):
    """Multiply all sites by one factor so the bus-weighted annual mean matches target."""
    def scaled(f):
        return (site_cf * f).clip(0, 1)

    lo, hi = 0.0, 10.0
    for _ in range(60):
        mid = (lo + hi) / 2
        mean = float((scaled(mid).mean().to_numpy() * weights).sum())
        if mean < target:
            lo = mid
        else:
            hi = mid
    f = (lo + hi) / 2
    return scaled(f), f


def regional_profiles(ac: pd.DataFrame, year: int = 2019, step_hours: int = 3):
    """Calibrated cluster profiles, hourly conversion followed by block averaging."""
    if year != 2019:
        raise ValueError("regional weather data are available for 2019 only")
    p = data_dir() / "grid"
    weather = pd.read_csv(p / "weather_2019.csv.gz", parse_dates=["utc_timestamp"], index_col="utc_timestamp")
    base = load_hourly(year)
    if not weather.index.equals(base.index):
        raise ValueError("weather and OPSD timestamps differ")
    sites = [int(c.split("_")[1]) for c in weather.columns if c.startswith("wind_")]
    weights = np.array([(ac.site == s).mean() for s in sites], float)
    raw = {
        "onwind": pd.DataFrame({s: wind_curve(weather[f"wind_{s}"]) for s in sites}, index=weather.index),
        "solar": pd.DataFrame({s: (weather[f"solar_{s}"] / 1000.0 * 0.85).clip(0, 1) for s in sites},
                              index=weather.index),
    }
    result = {}
    for tech, df in raw.items():
        cal, factor = _calibrate(df, weights, float(base[f"{tech}_cf"].mean()))
        cal = downsample(cal, step_hours)
        cl = {}
        for c in sorted(ac.cluster.unique(), key=lambda z: int(z[1:])):
            counts = ac.loc[ac.cluster == c, "site"].value_counts(normalize=True)
            s = pd.Series(0.0, index=cal.index)
            for site, share in counts.items():
                s += cal[int(site)] * float(share)
            cl[c] = s
        result[tech] = pd.DataFrame(cl)
    return result


def transmission_cost(length_km: float, discount_rate: float = 0.07) -> float:
    """Annual cost of one additional MW of thermal rating, EUR/MW/year."""
    return HVAC_COST_PER_MW_KM * length_km * LENGTH_FACTOR * (annuity(discount_rate, HVAC_LIFETIME) + HVAC_FOM / 100)


def seasonal_weeks(index: pd.DatetimeIndex, weeks: int) -> pd.DatetimeIndex:
    """Select evenly spaced, chronological seven-day periods starting at midnight UTC."""
    if weeks < 1 or weeks > 52:
        raise ValueError("seasonal weeks must be between 1 and 52")
    days = index.normalize().unique()
    chosen = []
    for i in range(weeks):
        start = int(i * 365 / weeks)
        end = start + 7
        chosen.extend(days[start:end])
    return index[index.normalize().isin(chosen)]


def build_cluster_network(case: GridCase, step_hours: int = 3, max_hours: int | None = None,
                          co2_cap_mt: float | None = None, year: int = 2019,
                          discount_rate: float = 0.07, hydrogen: bool = True,
                          weeks: int | None = None) -> pypsa.Network:
    if case.mode not in MODES:
        raise ValueError(f"unknown mode {case.mode!r}")
    if case.grid_scale < 0:
        raise ValueError("grid scale must be non-negative")
    if step_hours < 1 or 8760 % step_hours:
        raise ValueError("step_hours must divide 8760")
    costs = load_costs(discount_rate)
    df = downsample(load_hourly(year), step_hours)
    nodes, corr, ac = cluster_grid(case.clusters, load_allocation=case.load_allocation)
    if case.profiles == "regional":
        prof = regional_profiles(ac, year, step_hours)
    elif case.profiles == "opsd" and case.clusters == 1:
        prof = {t: pd.DataFrame({"C1": df[f"{t}_cf"]}) for t in ("onwind", "solar")}
    else:
        raise ValueError("profiles must be regional, or opsd for a single node")
    if max_hours:
        count = max_hours // step_hours
        df = df.iloc[:count]
        prof = {t: v.iloc[:count] for t, v in prof.items()}
    if weeks is not None:
        if max_hours:
            raise ValueError("use either max_hours or weeks, not both")
        idx = seasonal_weeks(df.index, weeks)
        df = df.loc[idx]
        prof = {t: v.loc[idx] for t, v in prof.items()}

    n = pypsa.Network()
    n.set_snapshots(df.index)
    n.snapshot_weightings = n.snapshot_weightings.astype(float)
    n.snapshot_weightings.loc[:, :] = 8760.0 / len(df)
    for car in ("AC", "onwind", "offwind", "solar", "battery", "H2", "transmission", "load shedding"):
        n.add("Carrier", car)
    n.add("Carrier", "gas", co2_emissions=float(costs.at["gas", "co2"]))

    ebat = float(costs.at["battery inverter", "efficiency"])
    for c, node in nodes.iterrows():
        n.add("Bus", c, carrier="AC", v_nom=380.0, x=float(node.lon), y=float(node.lat))
        load = df["load_mw"] * float(node.load_share)
        n.add("Load", f"demand@{c}", bus=c, p_set=load)
        for tech in ("onwind", "offwind", "solar"):
            limit = float("inf")
            if tech == "offwind":
                limit = 70_000.0 * float(node.offshore_share)
                if limit <= 0:
                    continue
                series = df["offwind_cf"]
            else:
                series = prof[tech][c]
            n.add("Generator", f"{tech}@{c}", bus=c, carrier=tech, p_nom_extendable=True,
                  p_max_pu=series, p_nom_max=limit, capital_cost=float(costs.at[tech, "capital_cost"]),
                  marginal_cost=float(costs.at[tech, "VOM"]))
        for tech in ("CCGT", "OCGT"):
            eff = float(costs.at[tech, "efficiency"])
            n.add("Generator", f"{tech}@{c}", bus=c, carrier="gas", p_nom_extendable=True, efficiency=eff,
                  capital_cost=float(costs.at[tech, "capital_cost"]),
                  marginal_cost=float(costs.at["gas", "fuel"]) / eff + float(costs.at[tech, "VOM"]))
        n.add("Generator", f"load shedding@{c}", bus=c, carrier="load shedding",
              p_nom=float(df["load_mw"].max() * 2), marginal_cost=10_000.0)
        n.add("Bus", f"battery@{c}", carrier="battery")
        n.add("Store", f"battery@{c}", bus=f"battery@{c}", carrier="battery", e_nom_extendable=True,
              e_cyclic=True, capital_cost=float(costs.at["battery storage", "capital_cost"]))
        n.add("Link", f"battery charger@{c}", bus0=c, bus1=f"battery@{c}", carrier="battery",
              efficiency=ebat, p_nom_extendable=True,
              capital_cost=float(costs.at["battery inverter", "capital_cost"]))
        n.add("Link", f"battery discharger@{c}", bus0=f"battery@{c}", bus1=c, carrier="battery",
              efficiency=ebat, p_nom_extendable=True)
        if hydrogen:
            n.add("Bus", f"H2@{c}", carrier="H2")
            n.add("Store", f"H2 store@{c}", bus=f"H2@{c}", carrier="H2", e_nom_extendable=True,
                  e_cyclic=True, capital_cost=float(costs.at["hydrogen storage underground", "capital_cost"]))
            n.add("Link", f"electrolysis@{c}", bus0=c, bus1=f"H2@{c}", carrier="H2",
                  efficiency=float(costs.at["electrolysis", "efficiency"]), p_nom_extendable=True,
                  capital_cost=float(costs.at["electrolysis", "capital_cost"]))
            efc = float(costs.at["fuel cell", "efficiency"])
            n.add("Link", f"fuel cell@{c}", bus0=f"H2@{c}", bus1=c, carrier="H2", efficiency=efc,
                  p_nom_extendable=True, capital_cost=float(costs.at["fuel cell", "capital_cost"]) * efc)

    if case.mode == "copper":
        cl = list(nodes.index)
        for c in cl[1:]:
            n.add("Link", f"copper@C1-{c}", bus0="C1", bus1=c, carrier="transmission",
                  p_nom=2_000_000.0, p_min_pu=-1.0, p_max_pu=1.0, efficiency=1.0)
    else:
        for name, r in corr.iterrows():
            rating = float(r.rating_mw) * case.grid_scale
            if case.mode == "lopf":
                n.add("Line", name, bus0=r.bus0, bus1=r.bus1, carrier="AC", s_nom=rating,
                      s_max_pu=SECURITY, x=float(r.x_ohm), r=float(r.r_ohm), length=float(r.length_km))
            else:
                cap = rating * SECURITY
                n.add("Link", f"grid@{name}", bus0=r.bus0, bus1=r.bus1, carrier="transmission",
                      p_nom=cap, p_min_pu=-1.0, p_max_pu=1.0, efficiency=1.0, length=float(r.length_km))
                if case.mode == "expand":
                    # Independent bidirectional forward links avoid ambiguity in reverse-link efficiency.
                    # Pair as one signed link; capital cost is per MW of usable transfer capacity.
                    n.add("Link", f"new grid@{name}", bus0=r.bus0, bus1=r.bus1, carrier="transmission",
                          p_nom_extendable=True, p_min_pu=-1.0, p_max_pu=1.0, efficiency=1.0,
                          length=float(r.length_km),
                          capital_cost=transmission_cost(float(r.length_km), discount_rate) / SECURITY)

    if co2_cap_mt is not None:
        n.add("GlobalConstraint", "co2_limit", sense="<=", constant=co2_cap_mt * 1e6,
              type="primary_energy", carrier_attribute="co2_emissions")
    n.grid_case = case  # type: ignore[attr-defined]
    n.cluster_nodes = nodes  # type: ignore[attr-defined]
    n.cluster_corridors = corr  # type: ignore[attr-defined]
    n.battery_efficiency = ebat  # type: ignore[attr-defined]
    return n


def _constraints(n, sns) -> None:
    m = n.model
    p_nom = m["Link-p_nom"]
    eff = n.battery_efficiency
    for c in n.cluster_nodes.index:
        m.add_constraints(
            p_nom.sel(name=f"battery discharger@{c}", drop=True)
            - eff * p_nom.sel(name=f"battery charger@{c}", drop=True) == 0,
            name=f"battery_inverter_ratio_{c}",
        )


DEFAULT_TIME_LIMIT = 1200.0   # seconds per solve


def solve_clusters(n: pypsa.Network, threads: int = 4, time_limit: float = DEFAULT_TIME_LIMIT) -> str:
    """Solve under a time limit; only an optimal solution is accepted."""
    if not np.isfinite(time_limit) or time_limit <= 0:
        raise ValueError("time_limit must be a positive number of seconds")

    def expired(signum, frame):
        raise TimeoutError(f"optimisation exceeded {time_limit:g} s; result not saved")

    # HiGHS stops itself at time_limit; the alarm is a backstop if building or crossover hangs.
    use_alarm = hasattr(signal, "setitimer") and threading.current_thread() is threading.main_thread()
    previous = None
    started = False
    if use_alarm:
        previous = signal.getsignal(signal.SIGALRM)
        if signal.getitimer(signal.ITIMER_REAL)[0] == 0:
            signal.signal(signal.SIGALRM, expired)
            signal.setitimer(signal.ITIMER_REAL, time_limit + 60.0)
            started = True
    try:
        status, cond = n.optimize(
            solver_name="highs",
            solver_options={"threads": threads, "time_limit": float(time_limit), "solver": "ipm",
                            "run_crossover": "on", "output_flag": False},
            extra_functionality=_constraints, include_objective_constant=False,
        )
    finally:
        if started:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, previous)
    if status != "ok" or cond != "optimal":
        raise RuntimeError(f"optimisation not optimal: {status} / {cond}")
    return cond


def tech_of(name: str) -> str:
    return name.rsplit("@", 1)[0]


def corridor_results(n: pypsa.Network) -> pd.DataFrame:
    w = n.snapshot_weightings.generators
    case: GridCase = n.grid_case
    rows = []
    if case.mode == "copper":
        for name in n.links.index[n.links.carrier == "transmission"]:
            f = n.links_t.p0[name]
            rows.append(dict(corridor=name.split("@")[1], limit_gw=np.nan, added_gw=0.0,
                             flow_twh=float((f.abs() * w).sum() / 1e6),
                             net_flow_twh=float((f * w).sum() / 1e6),
                             peak_flow_gw=float(f.abs().max() / 1e3), congested_hours=0.0))
        return pd.DataFrame(rows, columns=["corridor", "limit_gw", "added_gw", "flow_twh",
                                           "net_flow_twh", "peak_flow_gw", "congested_hours"]).set_index("corridor")
    for name in n.cluster_corridors.index:
        if case.mode == "lopf":
            f = n.lines_t.p0[name].copy()
            cap = float(n.lines.at[name, "s_nom"] * n.lines.at[name, "s_max_pu"])
        else:
            f = n.links_t.p0[f"grid@{name}"].copy()
            cap = float(n.links.at[f"grid@{name}", "p_nom"])
        added = 0.0
        if case.mode == "expand":
            added = float(n.links.at[f"new grid@{name}", "p_nom_opt"])
            f = f + n.links_t.p0[f"new grid@{name}"]
        total = cap + added
        congested = float(w[(f.abs() >= 0.99 * total) & (total > 1e-6)].sum()) if total > 1e-6 else 0.0
        rows.append(dict(corridor=name, limit_gw=cap / 1e3, added_gw=added / 1e3,
                         flow_twh=float((f.abs() * w).sum() / 1e6),
                         net_flow_twh=float((f * w).sum() / 1e6),
                         peak_flow_gw=float(f.abs().max() / 1e3), congested_hours=congested))
    return pd.DataFrame(rows, columns=["corridor", "limit_gw", "added_gw", "flow_twh",
                                       "net_flow_twh", "peak_flow_gw", "congested_hours"]).set_index("corridor")


def node_results(n: pypsa.Network) -> pd.DataFrame:
    w = n.snapshot_weightings.generators
    rows = []
    for c, node in n.cluster_nodes.iterrows():
        load = n.loads_t.p_set[f"demand@{c}"]
        price = n.buses_t.marginal_price[c]
        row = dict(cluster=c, buses=int(node.buses), lon=node.lon, lat=node.lat,
                   load_share=node.load_share, load_twh=float((load * w).sum() / 1e6),
                   price_mean=float((price * w).sum() / w.sum()),
                   price_load_weighted=float((price * load * w).sum() / (load * w).sum())
                   if load.sum() > 0 else float(price.mean()))
        for tech in (*TECHS, "load shedding"):
            g = f"{tech}@{c}"
            cap = float(n.generators.at[g, "p_nom_opt"]) if g in n.generators.index else 0.0
            energy = float((n.generators_t.p[g] * w).sum() / 1e6) if g in n.generators.index else 0.0
            if tech == "load shedding":
                row["unserved_twh"] = energy
            else:
                row[f"cap_gw_{tech}"] = cap
                row[f"gen_twh_{tech}"] = energy
            if tech in VRE:
                avail = float((n.generators_t.p_max_pu[g] * cap * w).sum() / 1e6) if g in n.generators.index else 0.0
                row[f"curtail_twh_{tech}"] = avail - energy
                row[f"cf_{tech}"] = float(n.generators_t.p_max_pu[g].mean()) if g in n.generators.index else np.nan
        # p_nom_opt is not defined as optimal for fixed generators in every case; overwrite above values below.
        row["cap_gw_battery"] = float(n.links.at[f"battery charger@{c}", "p_nom_opt"]) / 1e3
        row["cap_gwh_battery"] = float(n.stores.at[f"battery@{c}", "e_nom_opt"]) / 1e3
        row["cap_gwh_h2"] = (float(n.stores.at[f"H2 store@{c}", "e_nom_opt"]) / 1e3
                             if f"H2 store@{c}" in n.stores.index else 0.0)
        for tech in (*TECHS,):
            row[f"cap_gw_{tech}"] /= 1e3
        rows.append(row)
    return pd.DataFrame(rows).set_index("cluster")


def max_balance_error(n: pypsa.Network) -> float:
    """Largest absolute nodal balance residual in MW across all buses and snapshots."""
    residual = pd.DataFrame(0.0, index=n.snapshots, columns=n.buses.index)
    for g, bus in n.generators.bus.items():
        residual[bus] += n.generators_t.p[g]
    for l, bus in n.loads.bus.items():
        residual[bus] -= n.loads_t.p_set[l]
    for l, r in n.links.iterrows():
        residual[r.bus0] -= n.links_t.p0[l]
        residual[r.bus1] -= n.links_t.p1[l]
    if len(n.lines):
        for l, r in n.lines.iterrows():
            residual[r.bus0] -= n.lines_t.p0[l]
            residual[r.bus1] -= n.lines_t.p1[l]
    for s, bus in n.stores.bus.items():
        residual[bus] += n.stores_t.p[s]  # store p > 0 injects into its bus
    return float(residual.abs().to_numpy().max())


def summarise_clusters(n: pypsa.Network):
    case: GridCase = n.grid_case
    w = n.snapshot_weightings.generators
    nodes = node_results(n)
    corr = corridor_results(n)
    co2 = 0.0
    for tech in ("CCGT", "OCGT"):
        for c in nodes.index:
            g = f"{tech}@{c}"
            co2 += float((n.generators_t.p[g] / n.generators.at[g, "efficiency"] * w).sum())
    co2 *= float(n.carriers.at["gas", "co2_emissions"]) / 1e6
    prices = n.buses_t.marginal_price[list(nodes.index)]
    loads = pd.DataFrame({c: n.loads_t.p_set[f"demand@{c}"] for c in nodes.index})
    total_load = float(loads.mul(w, axis=0).to_numpy().sum())
    spread = prices.max(axis=1) - prices.min(axis=1)
    new = n.links.loc[[l for l in n.links.index if l.startswith("new grid@")]]
    row = dict(name=case.name, clusters=case.clusters, mode=case.mode, cap_fraction=case.cap_fraction,
               grid_scale=case.grid_scale, load_allocation=case.load_allocation, profiles=case.profiles,
               objective_bn_eur=float(n.objective / 1e9),
               system_cost_eur_per_mwh=float(n.objective / total_load),
               load_twh=total_load / 1e6, co2_mt=co2,
               co2_shadow_eur_per_t=abs(float(n.global_constraints.at["co2_limit", "mu"]))
               if "co2_limit" in n.global_constraints.index else 0.0,
               unserved_twh=float(nodes.unserved_twh.sum()),
               corridors=len(corr))
    for tech in TECHS:
        row[f"cap_gw_{tech}"] = float(nodes[f"cap_gw_{tech}"].sum())
        row[f"gen_twh_{tech}"] = float(nodes[f"gen_twh_{tech}"].sum())
    row["vre_curtailment_twh"] = float(sum(nodes[f"curtail_twh_{t}"].sum() for t in VRE))
    for col in ("cap_gw_battery", "cap_gwh_battery", "cap_gwh_h2"):
        row[col] = float(nodes[col].sum())
    vre = sum(nodes[f"cap_gw_{t}"] for t in VRE)
    row["max_cluster_vre_share"] = float(vre.max() / vre.sum()) if vre.sum() > 1e-6 else 0.0
    row["transmission_flow_twh"] = float(corr.flow_twh.sum())
    row["hours_with_congestion"] = 0.0
    if len(corr) and case.mode != "copper":
        rows = []
        for name, r in corr.iterrows():
            if case.mode == "lopf":
                f = n.lines_t.p0[name]
            else:
                f = n.links_t.p0[f"grid@{name}"].copy()
                if case.mode == "expand":
                    f = f + n.links_t.p0[f"new grid@{name}"]
            lim = (r.limit_gw + r.added_gw) * 1e3
            rows.append((f.abs() >= 0.99 * lim) & (lim > 1e-6))
        anyc = pd.concat(rows, axis=1).any(axis=1)
        row["hours_with_congestion"] = float(w[anyc].sum())
    row["price_spread_mean"] = float((spread * w).sum() / w.sum())
    row["price_load_weighted"] = float((prices * loads).mul(w, axis=0).to_numpy().sum() / total_load)
    row["grid_expansion_gw"] = float(new.p_nom_opt.sum() / 1e3) if len(new) else 0.0
    row["grid_expansion_cost_bn_eur"] = float((new.p_nom_opt * new.capital_cost).sum() / 1e9) if len(new) else 0.0
    row["max_balance_error_mw"] = max_balance_error(n)
    return row, nodes, corr


def default_cases() -> list[GridCase]:
    cases = []
    for tag, frac in (("unc", None), ("cap020", 0.2)):
        cases.append(GridCase(f"n01_{tag}", 1, "lopf", frac))
        for k in (5, 10):
            cases.append(GridCase(f"n{k:02d}_{tag}", k, "lopf", frac))
            cases.append(GridCase(f"n{k:02d}_copper_{tag}", k, "copper", frac))
    cases += [
        GridCase("n10_double_cap020", 10, "lopf", 0.2, grid_scale=2.0),
        GridCase("n10_transport_cap020", 10, "transport", 0.2),
        GridCase("n10_expand_cap020", 10, "expand", 0.2),
        GridCase("n10_cities_cap020", 10, "lopf", 0.2, load_allocation="cities"),
        GridCase("n01_opsd_cap020", 1, "lopf", 0.2, profiles="opsd"),
        GridCase("n01_opsd_unc", 1, "lopf", None, profiles="opsd"),
    ]
    return cases


def core_cases(capped: bool = False) -> list[GridCase]:
    """Published comparison (v0.11.0): 1 / 5 / 10 nodes with the grid and as a copper plate, no CO2 limit.

    capped=True adds the same cases at 20 % of the single-node unconstrained CO2 emissions.
    """
    cases = []
    settings = [("unc", None)] + ([("cap020", 0.2)] if capped else [])
    for tag, frac in settings:
        cases.append(GridCase(f"n01_{tag}", 1, "lopf", frac))
        for k in (5, 10):
            cases.append(GridCase(f"n{k:02d}_copper_{tag}", k, "copper", frac))
            cases.append(GridCase(f"n{k:02d}_{tag}", k, "lopf", frac))
    return cases


def cluster_sweep(out: Path, step_hours: int = 6, year: int = 2019, threads: int = 4,
                  cases: list[GridCase] | None = None, weeks: int | None = None,
                  time_limit: float = DEFAULT_TIME_LIMIT) -> pd.DataFrame:
    """Solve cases sequentially; existing optimal result files in out are resumed."""
    out = Path(out)
    detail = out / "clusters"
    detail.mkdir(parents=True, exist_ok=True)
    csv = out / "clusters_sweep.csv"
    done = pd.read_csv(csv) if csv.exists() else pd.DataFrame()
    if not done.empty and set(done.step_hours) != {step_hours}:
        raise ValueError("existing results use a different time resolution; choose another output directory")
    if not done.empty:
        saved_weeks = done["weeks"].fillna(0) if "weeks" in done else pd.Series(0, index=done.index)
        if set(saved_weeks.astype(int)) != {weeks or 0} or set(done.year) != {year}:
            raise ValueError("existing results use different periods; choose another output directory")
    for case in cases or core_cases():
        if not done.empty and (done["name"] == case.name).any():
            old = done[done["name"] == case.name].iloc[0]
            if "termination_condition" in done and old["termination_condition"] != "optimal":
                raise RuntimeError(f"saved result for {case.name} is not optimal")
            for field in ("clusters", "mode", "grid_scale", "load_allocation", "profiles"):
                if old[field] != getattr(case, field):
                    raise ValueError(f"saved result for {case.name} differs in {field}")
            old_cap = None if pd.isna(old["cap_fraction"]) else float(old["cap_fraction"])
            if old_cap != case.cap_fraction:
                raise ValueError(f"saved result for {case.name} differs in cap_fraction")
            continue
        cap = None
        if case.cap_fraction is not None:
            ref = done[done["name"] == "n01_unc"] if not done.empty else pd.DataFrame()
            if ref.empty:
                raise RuntimeError("n01_unc must be solved first to set the CO2 reference")
            cap = float(case.cap_fraction * ref.co2_mt.iloc[0])
        t0 = time.time()
        n = build_cluster_network(case, step_hours=step_hours, co2_cap_mt=cap, year=year, weeks=weeks)
        cond = solve_clusters(n, threads=threads, time_limit=time_limit)
        row, nodes, corr = summarise_clusters(n)
        row["step_hours"] = step_hours
        row["year"] = year
        row["co2_cap_mt"] = cap
        row["solve_seconds"] = round(time.time() - t0, 1)
        row["termination_condition"] = cond
        if weeks is not None:
            row["weeks"] = weeks
        nodes.to_csv(detail / f"{case.name}_nodes.csv")
        corr.to_csv(detail / f"{case.name}_corridors.csv")
        done = pd.concat([done, pd.DataFrame([row])], ignore_index=True)
        done.to_csv(csv, index=False)
        print(f"{case.name}: cost {row['objective_bn_eur']:.3f} bn EUR/a, CO2 {row['co2_mt']:.2f} Mt, "
              f"unserved {row['unserved_twh']:.5f} TWh, {row['solve_seconds']} s", flush=True)
        del n
        gc.collect()
    return done
