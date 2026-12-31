"""Figures for the clustered German transmission network."""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .clusters import cluster_grid

NICE = {f"n{k:02d}_unc": f"{k} nodes, transmission grid, no CO2 limit" for k in (1, 5, 10)}


def plot_clusters(df: pd.DataFrame, results: Path, path: Path) -> Path:
    results, path = Path(results), Path(path)
    t = df.set_index("name")
    fig, axes = plt.subplots(2, 2, figsize=(13, 11))
    colors = plt.get_cmap("tab10")

    for ax, k in ((axes[0, 0], 5), (axes[0, 1], 10)):
        nodes, corr, ac = cluster_grid(k)
        for i, c in enumerate(nodes.index):
            sub = ac[ac.cluster == c]
            ax.scatter(sub.lon, sub.lat, s=12, color=colors(i), alpha=0.75)
        candidates = [f"n{k:02d}_unc", f"n{k:02d}_cap020"]
        name = next((x for x in candidates if x in t.index), None)
        if name is None and k == int(df.clusters.iloc[0]):
            name = str(df.name.iloc[0])
        detail = results / "clusters"
        if name is not None:
            res = pd.read_csv(detail / f"{name}_nodes.csv").set_index("cluster")
            cr = pd.read_csv(detail / f"{name}_corridors.csv").set_index("corridor")
            for l, r in corr.iterrows():
                a, b = nodes.loc[r.bus0], nodes.loc[r.bus1]
                width = 0.5 + float(r.rating_mw) * 0.7 / 5000
                congested = l in cr.index and cr.at[l, "congested_hours"] > 0.1 * 8760
                ax.plot([a.lon, b.lon], [a.lat, b.lat], color="#c0392b" if congested else "#555555",
                        lw=width, alpha=0.55, zorder=1)
        else:
            res = None
        for c, r in nodes.iterrows():
            label = c
            if res is not None:
                mark = f"{res.at[c, 'price_load_weighted']:.0f}"
                label = f"{c}: {mark}"
            ax.text(r.lon, r.lat, label, ha="center", va="center", fontsize=8, zorder=3,
                    bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="#888888", alpha=0.9))
        ax.set_title(f"{k} clusters" + (" (transmission grid)" if name == f"n{k:02d}_unc" else f" ({name})" if name else ""), loc="left")
        ax.set_xlabel("longitude")
        ax.set_ylabel("latitude")
        ax.set_aspect(1 / np.cos(np.deg2rad(51.2)))
        ax.grid(alpha=0.2)

    ax = axes[1, 0]
    groups = ["1 node", "5 nodes", "10 nodes"]
    series = [
        ("no CO2 limit, grid", "unc", "", "#4c78a8"),
        ("no CO2 limit, copper plate", "unc", "_copper", "#a0cbe8"),
        ("20 % CO2 cap, grid", "cap020", "", "#e45756"),
        ("20 % CO2 cap, copper plate", "cap020", "_copper", "#f2b8b5"),
    ]
    plotted = False
    active = []
    for label, tag, mid, col in series:
        ref = f"n01_{tag}"
        if ref not in t.index:
            continue
        vals = []
        for k in (1, 5, 10):
            name = f"n{k:02d}{mid if k > 1 else ''}_{tag}"
            vals.append(1000 * (float(t.at[name, "objective_bn_eur"]) - float(t.at[ref, "objective_bn_eur"]))
                        if name in t.index and not (mid and k == 1) else np.nan)
        if not np.isnan(vals).all():
            active.append((label, vals, col))
    width = 0.8 / max(len(active), 1)
    for j, (label, vals, col) in enumerate(active):
        xs = np.arange(3) + (j - (len(active) - 1) / 2) * width
        ax.bar(xs, vals, width, label=label, color=col)
        for x, v in zip(xs, vals):
            if not np.isnan(v):
                ax.annotate(f"{v:+.0f}" if abs(v) >= 0.5 else "0", (x, v), ha="center",
                            va="bottom" if v >= 0 else "top", fontsize=8,
                            xytext=(0, 3 if v >= 0 else -3), textcoords="offset points")
        plotted = True
    if plotted:
        ax.set_xticks(range(3), groups)
        ax.axhline(0, color="#333333", lw=0.8)
        ax.margins(y=0.18)
    else:
        ax.bar(range(len(df)), df.objective_bn_eur)
        ax.set_xticks(range(len(df)), df.name)
    ax.set_ylabel("cost difference vs 1 node [million EUR/a]" if plotted else "annual system cost [bn EUR/a]")
    ax.set_title("System cost by spatial resolution", loc="left")
    if plotted:
        ax.legend(fontsize=8, frameon=False)
    ax.grid(alpha=0.3, axis="y")

    ax = axes[1, 1]
    name = next((x for x in ("n10_unc", "n10_cap020", "n05_unc", "n05_cap020", str(df.name.iloc[-1])) if x in t.index), str(df.name.iloc[0]))
    res = pd.read_csv(results / "clusters" / f"{name}_nodes.csv").set_index("cluster")
    bottom = np.zeros(len(res))
    for tech, label, col in (("onwind", "onshore wind", "#4c78a8"), ("offwind", "offshore wind", "#72b7b2"),
                             ("solar", "solar", "#f2cf5b"), ("CCGT", "CCGT", "#9d755d"),
                             ("OCGT", "OCGT", "#bab0ac")):
        v = res[f"cap_gw_{tech}"].clip(lower=0).to_numpy()
        ax.bar(range(len(res)), v, bottom=bottom, label=label, color=col)
        bottom += v
    ax.set_xticks(range(len(res)), res.index)
    ax.set_ylabel("installed capacity [GW]")
    title = "10 nodes, transmission grid" if name == "n10_unc" else name
    ax.set_title(f"Generation capacity by cluster ({title})", loc="left")
    ax.legend(fontsize=8, frameon=False)
    ax.grid(alpha=0.3, axis="y")

    res_label = ""
    if "step_hours" in df and df["step_hours"].nunique() == 1:
        res_label = f", {int(df['step_hours'].iloc[0])}-hourly"
    fig.suptitle(f"Clustered German transmission grid, 2019{res_label} - paper model, no cross-border trade\n"
                 "Map labels: load-weighted price [EUR/MWh]; red corridors congested >10 % of the year. "
                 "Grid data: © OpenStreetMap contributors (ODbL)", fontsize=10)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return path
