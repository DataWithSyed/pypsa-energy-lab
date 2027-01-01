"""Market values and curtailment as prescribed wind and solar capacity increases.

Each portfolio fixes the available annual renewable energy as a fraction of
annual demand. Gas and (optionally) battery capacities are re-optimised.
Paper model only; prices are shadow prices of an energy-only greenfield model.
"""
from __future__ import annotations

import gc
import json
import logging
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from .metrics import dispatch, emissions_mt
from .model import Config, build_network, solve

PORTFOLIOS = {
    "solar": {"solar": 1.0},
    "onwind": {"onwind": 1.0},
    "mixed": {"solar": 0.5, "onwind": 0.5},
}
LEVELS = (0.0, 0.2, 0.4, 0.6, 0.8, 1.0)


@dataclass(frozen=True)
class MarketCase:
    portfolio: str
    level: float
    battery: bool = False

    @property
    def name(self) -> str:
        return f"{self.portfolio}_{self.level * 100:g}pct_{'battery' if self.battery else 'no_storage'}"


def _ratio(a: float, b: float) -> float:
    return float(a / b) if abs(b) > 1e-8 else float("nan")


def build_market_network(cfg: Config, case: MarketCase):
    """Fix renewable capacities; offshore wind and hydrogen are excluded."""
    if case.portfolio not in PORTFOLIOS:
        raise ValueError(f"unknown portfolio {case.portfolio!r}")
    if not np.isfinite(case.level) or case.level < 0:
        raise ValueError("level must be finite and non-negative")
    if cfg.step_hours not in range(1, 25) or 24 % cfg.step_hours:
        raise ValueError("step_hours must divide 24")
    if cfg.max_hours is not None and cfg.max_hours < cfg.step_hours:
        raise ValueError("max_hours must contain at least one snapshot")
    if cfg.co2_cap_mt is not None:
        raise ValueError("market-value sweeps do not use a CO2 cap")
    c = Config(**{**cfg.to_dict(), "battery": case.battery, "hydrogen": False})
    n = build_network(c)
    n.remove("Generator", "offwind")
    w = n.snapshot_weightings.generators.to_numpy(float)
    demand = float((n.loads_t.p_set["demand"].to_numpy() * w).sum())
    split = PORTFOLIOS[case.portfolio]
    for g in ("solar", "onwind"):
        unit = float((n.generators_t.p_max_pu[g].to_numpy() * w).sum())
        share = split.get(g, 0.0)
        cap = 0.0
        if share and case.level:
            if unit <= 0:
                raise ValueError(f"no available energy for {g}")
            cap = case.level * share * demand / unit
        n.generators.at[g, "p_nom"] = cap
        n.generators.at[g, "p_nom_min"] = cap
        n.generators.at[g, "p_nom_max"] = cap
    n.cfg = c
    return n


def market_metrics(n, case: MarketCase) -> dict:
    """Calculate profile values, delivered values, costs and storage metrics."""
    w = n.snapshot_weightings.generators.to_numpy(float)

    def dot(a) -> float:
        return float(np.dot(np.asarray(a, dtype=float), w))

    def val(a, price) -> float:
        return dot(np.asarray(a, dtype=float) * np.asarray(price, dtype=float))

    price = n.buses_t.marginal_price["DE"].to_numpy(float)
    load = n.loads_t.p_set["demand"].to_numpy(float)
    demand = dot(load)
    mean = float(np.dot(price, w) / w.sum())
    c = n.cfg
    row = {
        "portfolio": case.portfolio, "level": case.level, "battery": case.battery,
        "year": c.year, "step_hours": c.step_hours, "co2_price": c.co2_price,
        "price_mean": mean, "price_load_weighted": _ratio(val(load, price), demand),
        "price_min": float(price.min()), "price_max": float(price.max()),
        "low_price_hours": float(w[price < 1.0].sum()),
        "co2_mt": float(emissions_mt(n)),
        "unserved_twh": dot(n.generators_t.p["load shedding"]) / 1e6,
        "load_twh": demand / 1e6,
        "system_cost_bn": float(n.objective) / 1e9,
    }
    caps = n.generators.p_nom_opt.copy()
    fixed = ~n.generators.p_nom_extendable.astype(bool)
    caps.loc[fixed] = n.generators.loc[fixed, "p_nom"]
    capital = n.generators.capital_cost * caps
    renewable_cost = 0.0
    total_available = total_gen = total_revenue = 0.0
    for g in ("solar", "onwind"):
        cf = n.generators_t.p_max_pu[g].to_numpy(float)
        cap = float(caps[g])
        p = n.generators_t.p[g].to_numpy(float)
        available = dot(cf * cap)
        energy = dot(p)
        revenue = val(p, price)
        mc = float(n.generators.at[g, "marginal_cost"])
        cost = float(capital[g]) + mc * energy
        profile = _ratio(val(cf, price), dot(cf))
        capture = _ratio(revenue, energy) if cap > 1e-6 and energy > 1 else float("nan")
        row.update({
            f"{g}_gw": cap / 1e3,
            f"{g}_profile_value": profile,
            f"{g}_profile_factor": _ratio(profile, mean),
            f"{g}_capture_price": capture,
            f"{g}_value_factor": _ratio(capture, mean) if np.isfinite(capture) else float("nan"),
            f"{g}_cost_recovery": _ratio(revenue, cost) if cap > 1e-6 else float("nan"),
            f"{g}_lcoe": _ratio(cost, energy) if cap > 1e-6 and energy > 1 else float("nan"),
        })
        renewable_cost += cost
        total_available += available
        total_gen += energy
        total_revenue += revenue
    account = float(capital.sum())
    for g in n.generators.index:
        account += float(n.generators.at[g, "marginal_cost"]) * dot(n.generators_t.p[g])
    battery_gwh = battery_gw = 0.0
    for s in n.stores.index:
        account += float(n.stores.at[s, "capital_cost"] * n.stores.at[s, "e_nom_opt"])
        if s == "battery":
            battery_gwh = float(n.stores.at[s, "e_nom_opt"]) / 1e3
    for l in n.links.index:
        account += float(n.links.at[l, "capital_cost"] * n.links.at[l, "p_nom_opt"])
    if "battery charger" in n.links.index:
        battery_gw = float(n.links.at["battery charger", "p_nom_opt"]) / 1e3
    capture = _ratio(total_revenue, total_gen) if case.level > 0 and total_gen > 1 else float("nan")
    profile = sum(
        share * row[f"{g}_profile_factor"] for g, share in PORTFOLIOS[case.portfolio].items()
    )
    balance = dispatch(n).sum(axis=1).to_numpy(float) - load
    row.update({
        "available_twh": total_available / 1e6,
        "renewable_twh": total_gen / 1e6,
        "delivered_share": total_gen / demand,
        "curtailment_share": _ratio(max(total_available - total_gen, 0.0), total_available)
        if case.level > 0 else 0.0,
        "portfolio_profile_factor": profile,
        "portfolio_capture_price": capture,
        "portfolio_value_factor": _ratio(capture, mean) if np.isfinite(capture) else float("nan"),
        "portfolio_cost_recovery": _ratio(total_revenue, renewable_cost) if case.level > 0 else float("nan"),
        "renewable_cost_bn": renewable_cost / 1e9,
        "accounted_cost_bn": account / 1e9,
        "gas_gw": sum(float(caps.get(g, 0.0)) for g in ("CCGT", "OCGT")) / 1e3,
        "battery_gwh": battery_gwh,
        "battery_gw": battery_gw,
        "max_balance_mw": float(np.abs(balance).max()),
        "load_payments_bn": val(load, price) / 1e9,
        "settlement_residual_bn": (val(load, price) - float(n.objective)) / 1e9,
    })
    return row


def default_cases(levels=LEVELS, portfolios=("solar", "onwind", "mixed")) -> list[MarketCase]:
    return [MarketCase(p, float(l), b) for p in portfolios for b in (False, True) for l in levels]


def run_case(cfg: Config, case: MarketCase, threads: int = 4) -> dict:
    n = build_market_network(cfg, case)
    try:
        cond = solve(n, threads=threads)
        if cond != "optimal":
            raise RuntimeError(f"{case.name}: {cond}")
        return market_metrics(n, case)
    finally:
        del n
        gc.collect()


def add_marginals(df: pd.DataFrame) -> pd.DataFrame:
    """Finite differences between neighbouring penetration levels."""
    out = df.copy()
    out["avoided_cost_eur_per_available_mwh"] = np.nan
    out["net_saving_eur_per_available_mwh"] = np.nan
    for _, g in out.groupby(["portfolio", "battery"], sort=False):
        g = g.sort_values("level")
        for i in range(1, len(g)):
            a, b = g.iloc[i - 1], g.iloc[i]
            de = (b["available_twh"] - a["available_twh"]) * 1e6
            if de <= 0:
                continue
            net = -(b["system_cost_bn"] - a["system_cost_bn"]) * 1e9 / de
            ra = a["renewable_cost_bn"]
            rb = b["renewable_cost_bn"]
            # Renewable fixed costs only: variable costs are part of system operation.
            out.at[g.index[i], "net_saving_eur_per_available_mwh"] = net
            out.at[g.index[i], "avoided_cost_eur_per_available_mwh"] = (
                net + (rb - ra) * 1e9 / de
            )
    return out


def market_sweep(out: Path, cfg: Config | None = None, cases=None, threads: int = 4,
                 overwrite: bool = False) -> pd.DataFrame:
    """Run sequentially and save after every optimal solve; resume identical settings."""
    cfg = cfg or Config(step_hours=3)
    cases = list(default_cases() if cases is None else cases)
    if not cases:
        raise ValueError("no cases")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    manifest = out / "market_value_config.json"
    path = out / "market_value.csv"
    settings = cfg.to_dict()
    old = pd.DataFrame()
    if not overwrite and path.exists():
        if not manifest.exists() or json.loads(manifest.read_text()) != settings:
            raise ValueError(f"{out}: existing results use different settings; use another --out or --overwrite")
        old = pd.read_csv(path)
    saved = {}
    for r in old.to_dict("records"):
        saved[(r["portfolio"], float(r["level"]), bool(r["battery"]))] = r
    manifest.write_text(json.dumps(settings, indent=2) + "\n")
    zeros = {(k[2]): v for k, v in saved.items() if k[1] == 0}
    rows = []
    loggers = [logging.getLogger(x) for x in ("linopy", "pypsa")]
    previous = [lg.level for lg in loggers]
    try:
        for lg in loggers:
            lg.setLevel(logging.WARNING)
        for case in cases:
            key = (case.portfolio, case.level, case.battery)
            if key in saved:
                row = dict(saved[key])
            elif case.level == 0 and case.battery in zeros:
                row = dict(zeros[case.battery])
                row.update(asdict(case))
                row["portfolio_profile_factor"] = sum(
                    s * row[f"{g}_profile_factor"] for g, s in PORTFOLIOS[case.portfolio].items()
                )
                saved[key] = row
            else:
                print(f"solving {case.name}", flush=True)
                row = run_case(cfg, case, threads=threads)
                saved[key] = row
                if case.level == 0:
                    zeros[case.battery] = row
            rows.append(dict(row))
            add_marginals(pd.DataFrame(list(saved.values()))).to_csv(path, index=False)
    finally:
        for lg, level in zip(loggers, previous):
            lg.setLevel(level)
    return add_marginals(pd.DataFrame(rows)).reset_index(drop=True)


def plot_market(df: pd.DataFrame, path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(2, 2, figsize=(11, 8))
    colors = {"solar": "#d98c00", "onwind": "#2468a2", "mixed": "#31845b"}
    labels = {"solar": "Solar", "onwind": "Onshore wind", "mixed": "Mixed 50/50"}
    panels = [
        ("portfolio_profile_factor", "Available-profile value factor", 1),
        ("portfolio_capture_price", "Delivered capture price [EUR/MWh]", 1),
        ("curtailment_share", "Curtailed share of available renewable energy [%]", 100),
        ("portfolio_cost_recovery", "Renewable revenue / renewable cost", 1),
    ]
    for (p, b), g in df.groupby(["portfolio", "battery"], sort=False):
        g = g.sort_values("level")
        for ax, (col, title, scale) in zip(axes.flat, panels):
            ax.plot(g.level * 100, g[col] * scale, color=colors[p],
                    linestyle="--" if b else "-", marker="o" if not b else "s",
                    markersize=4, label=f"{labels[p]}, {'battery' if b else 'no storage'}")
            ax.set_title(title, fontsize=11)
            ax.set_xlabel("Available renewable energy / annual demand [%]")
            ax.grid(alpha=0.25)
    axes[0, 0].axhline(1, color="grey", lw=0.8)
    axes[1, 1].axhline(1, color="grey", lw=0.8)
    handles, labs = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, labs, loc="lower center", ncol=3, frameon=False)
    first = df.iloc[0]
    fig.suptitle(f"Renewable market values: Germany {int(first.year)}, "
                 f"{int(first.step_hours)}-hourly model (CO2 price {first.co2_price:g} EUR/t)")
    fig.tight_layout(rect=(0, 0.07, 1, 0.96))
    fig.savefig(path, dpi=150)
    plt.close(fig)
