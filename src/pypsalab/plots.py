"""Figures for the README and docs/RESULTS.md, drawn from results/sweep.csv + featured dispatch."""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

COL = {
    "onwind": "#235ebc", "offwind": "#6895dd", "solar": "#f9d002", "CCGT": "#a85522",
    "OCGT": "#e05b09", "battery discharge": "#2ca02c", "fuel cell": "#9467bd",
    "load shedding": "#000000",
}
STORAGE_LABEL = {"gas_only": "no storage", "battery": "+ battery", "battery_h2": "+ battery + H2"}
STORAGE_COL = {"gas_only": "#888888", "battery": "#2ca02c", "battery_h2": "#9467bd"}


def _read(results: Path) -> pd.DataFrame:
    df = pd.read_csv(results / "sweep.csv")
    df["cap_fraction"] = df["cap_fraction"].astype(float)
    return df


def fig_cost_curve(df: pd.DataFrame, out: Path) -> None:
    fig, ax = plt.subplots(1, 2, figsize=(11, 4.2))
    for s, g in df.groupby("storage"):
        g = g.sort_values("co2_g_per_kwh")
        ax[0].plot(g["co2_g_per_kwh"], g["system_cost_eur_per_mwh"], "o-", color=STORAGE_COL[s], label=STORAGE_LABEL[s])
        ax[1].plot(g["co2_g_per_kwh"], g["co2_shadow_eur_per_t"], "o-", color=STORAGE_COL[s], label=STORAGE_LABEL[s])
    ax[0].set_xlabel("CO2 intensity of load [g/kWh]")
    ax[0].set_ylabel("system cost [EUR/MWh of load]")
    ax[0].set_title("Cost of decarbonising a German greenfield system")
    ax[1].set_xlabel("CO2 intensity of load [g/kWh]")
    ax[1].set_ylabel("marginal abatement cost [EUR/t CO2]")
    ax[1].set_title("Shadow price of the CO2 cap")
    ax[1].set_yscale("symlog", linthresh=10)
    for a in ax:
        a.invert_xaxis()
        a.grid(alpha=0.3)
        a.legend()
    fig.tight_layout()
    fig.savefig(out / "cost_vs_co2.png", dpi=140)
    plt.close(fig)


def fig_capacity(df: pd.DataFrame, out: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.6), sharey=True)
    techs = ["onwind", "offwind", "solar", "CCGT", "OCGT"]
    for ax, s in zip(axes, ("battery", "battery_h2")):
        g = df[df.storage == s].sort_values("co2_g_per_kwh", ascending=False)
        if s == "battery_h2":  # the unconstrained battery run is the common reference
            g = pd.concat([df[(df.storage == "battery") & df.cap_fraction.isna()], g]).sort_values("co2_g_per_kwh", ascending=False)
        x = np.arange(len(g))
        bottom = np.zeros(len(g))
        for t in techs:
            v = g[f"cap_gw_{t}"].to_numpy()
            ax.bar(x, v, bottom=bottom, color=COL[t], label=t)
            bottom += v
        ax.plot(x, g["cap_gw_battery"], "k^", label="battery power")
        ax.set_xticks(x)
        ax.set_xticklabels([f"{c:.0f}" for c in g["co2_g_per_kwh"]])
        ax.set_xlabel("CO2 intensity of load [g/kWh]")
        ax.set_title(STORAGE_LABEL[s])
        ax.grid(axis="y", alpha=0.3)
    axes[0].set_ylabel("optimal capacity [GW]")
    axes[1].legend(fontsize=8, ncol=2)
    fig.tight_layout()
    fig.savefig(out / "capacity_vs_co2.png", dpi=140)
    plt.close(fig)


def fig_storage(df: pd.DataFrame, out: Path) -> None:
    fig, ax = plt.subplots(figsize=(6.5, 4.2))
    g = df[df.storage.isin(["battery", "battery_h2"])].sort_values("co2_g_per_kwh", ascending=False)
    for s, gg in g.groupby("storage"):
        ax.plot(gg["co2_g_per_kwh"], gg["cap_gwh_battery"], "o-", color=STORAGE_COL[s], label=f"battery GWh ({STORAGE_LABEL[s]})")
    h = df[df.storage == "battery_h2"].sort_values("co2_g_per_kwh", ascending=False)
    ax.plot(h["co2_g_per_kwh"], h["cap_gwh_h2_store"], "s--", color="#9467bd", label="H2 store GWh (LHV)")
    ax.set_yscale("symlog", linthresh=1)
    ax.invert_xaxis()
    ax.set_xlabel("CO2 intensity of load [g/kWh]")
    ax.set_ylabel("energy capacity [GWh]")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    ax.set_title("Storage sizing along the decarbonisation path")
    fig.tight_layout()
    fig.savefig(out / "storage_sizing.png", dpi=140)
    plt.close(fig)


def fig_market_value(df: pd.DataFrame, out: Path) -> None:
    g = df[df.storage == "battery"].sort_values("co2_g_per_kwh", ascending=False)
    fig, ax = plt.subplots(figsize=(6.5, 4.2))
    for t in ("onwind", "offwind", "solar"):
        ax.plot(g["co2_g_per_kwh"], g[f"value_factor_{t}"], "o-", color=COL[t], label=t)
    ax.axhline(1.0, color="k", lw=0.8)
    ax.invert_xaxis()
    ax.set_xlabel("CO2 intensity of load [g/kWh]")
    ax.set_ylabel("value factor = market value / mean price")
    ax.set_title("Market value of variable renewables (battery config)")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(out / "value_factor.png", dpi=140)
    plt.close(fig)


def _stack(ax, d: pd.DataFrame) -> None:
    pos = [c for c in ("onwind", "offwind", "solar", "CCGT", "OCGT", "battery discharge", "fuel cell", "load shedding") if c in d]
    ax.stackplot(d.index, [d[c] / 1e3 for c in pos], colors=[COL[c] for c in pos], labels=pos, linewidth=0)
    neg = [c for c in ("battery charge", "electrolysis") if c in d]
    if neg:
        ax.stackplot(d.index, [d[c] / 1e3 for c in neg], colors=["#98df8a", "#c5b0d5"][: len(neg)], labels=neg, linewidth=0)
    ax.plot(d.index, d["load"] / 1e3, "k", lw=1.0, label="load")


def fig_dispatch(results: Path, out: Path) -> None:
    runs = [("battery_cap020", "80% CO2 reduction, battery"), ("battery_h2_cap000", "zero CO2, battery + H2")]
    fig, axes = plt.subplots(len(runs), 2, figsize=(13, 7), sharey="row")
    for i, (name, title) in enumerate(runs):
        f = results / "featured" / f"{name}_dispatch.csv.gz"
        if not f.exists():
            continue
        d = pd.read_csv(f, index_col=0, parse_dates=True)
        vre = d[["onwind", "offwind", "solar"]].sum(axis=1)
        tight = (d["load"] - vre).rolling(168).mean().idxmax()  # hardest week (end of window)
        w1 = d.loc[tight - pd.Timedelta(hours=167): tight]
        summer = d[(d.index.month >= 5) & (d.index.month <= 8)]
        s_end = summer["solar"].rolling(168).mean().idxmax()
        w2 = d.loc[s_end - pd.Timedelta(hours=167): s_end]
        for j, (w, lab) in enumerate(((w1, "tightest week"), (w2, "sunniest summer week"))):
            _stack(axes[i, j], w)
            axes[i, j].set_title(f"{title}: {lab} ({w.index[0]:%d %b})", fontsize=9)
            axes[i, j].tick_params(axis="x", labelsize=7)
        axes[i, 0].set_ylabel("power [GW]")
    h, l = axes[0, 0].get_legend_handles_labels()
    h2, l2 = axes[1, 0].get_legend_handles_labels()
    seen = dict(zip(l + l2, h + h2))
    fig.legend(seen.values(), seen.keys(), loc="lower center", ncol=8, fontsize=8)
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(out / "dispatch.png", dpi=140)
    plt.close(fig)


def fig_price_duration(results: Path, out: Path) -> None:
    fig, ax = plt.subplots(figsize=(6.5, 4.2))
    for name, lab in (("battery_unc", "unconstrained"), ("battery_cap020", "80% CO2 reduction"),
                      ("battery_h2_cap000", "zero CO2 (+H2)")):
        f = results / "featured" / f"{name}_dispatch.csv.gz"
        if f.exists():
            p = pd.read_csv(f, index_col=0)["price"].sort_values(ascending=False).to_numpy()
            ax.plot(np.arange(len(p)), p, label=lab)
    ax.set_yscale("symlog", linthresh=10)
    ax.set_xlabel("hours of the year (sorted)")
    ax.set_ylabel("shadow price of electricity [EUR/MWh]")
    ax.set_title("Price-duration curves of the optimised systems")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(out / "price_duration.png", dpi=140)
    plt.close(fig)


def make_all(results: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    df = _read(results)
    fig_cost_curve(df, out)
    fig_capacity(df, out)
    fig_storage(df, out)
    fig_market_value(df, out)
    fig_dispatch(results, out)
    fig_price_duration(results, out)
