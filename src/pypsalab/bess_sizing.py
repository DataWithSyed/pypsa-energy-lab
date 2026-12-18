"""BESS sizing sensitivity (backlog 4): battery capex -50 %..+50 %, optimal duration, cycles, revenue per kW.

The battery's annualised capital cost (power conversion incl. FOM, and energy storage) is scaled by a
factor f in {0.5, 0.75, 1.0, 1.25, 1.5}; power and energy are still sized separately by the optimiser, so
the duration E/P_discharge is an outcome ("duration optimum"). Two policy settings are used, both from
the v0.1.0 CO2-cap sweep: a 40 % cap and a 20 % cap (share of the unconstrained battery-scenario
emissions). A second, smaller study fixes the duration (2, 4, 6, 8, 10, 12 h) at the reference capex to
show how flat the cost is around the optimal duration.

Revenue per kW is the battery's arbitrage revenue at the model's own marginal prices (discharge sales
minus charging purchases). In an LP optimum with free entry it equals the battery's annualised cost
(zero profit), so it is a model-internal value, not a market forecast. Paper model only.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from .metrics import summarise
from .model import Config, build_network, solve

CAPEX_FACTORS = [0.5, 0.75, 1.0, 1.25, 1.5]
CAP_FRACTIONS = [0.4, 0.2]
FIXED_DURATIONS = [2.0, 4.0, 6.0, 8.0, 10.0, 12.0]


@dataclass
class BessCase:
    capex_factor: float = 1.0
    fixed_duration_h: float | None = None


def cap_levels(results_dir: Path) -> dict[float, float]:
    """Absolute CO2 caps [Mt] for the cap fractions, taken from the committed v0.1.0 sweep."""
    s = pd.read_csv(Path(results_dir) / "sweep.csv")
    out = {}
    for f in CAP_FRACTIONS:
        r = s[(s["storage"] == "battery") & np.isclose(s["cap_fraction"], f)]
        out[f] = float(r["co2_cap_mt"].iloc[0])
    return out


def run_name(frac: float, factor: float, duration: float | None = None) -> str:
    base = f"cap{int(round(frac * 100)):03d}_capex{int(round(factor * 100)):03d}"
    return base if duration is None else f"{base}_dur{int(round(duration)):02d}"


def build_case(cfg: Config, case: BessCase):
    n = build_network(cfg)
    f = float(case.capex_factor)
    n.stores.at["battery", "capital_cost"] *= f
    n.links.at["battery charger", "capital_cost"] *= f
    if case.fixed_duration_h is not None:
        # duration = energy / discharge power; discharge power = eff * charger power (inverter ratio)
        eff = float(n.links.at["battery charger", "efficiency"])
        n._fixed_duration = (float(case.fixed_duration_h), eff)  # type: ignore[attr-defined]
    return n


def _extra(n, sns):
    from .model import _battery_constraint

    _battery_constraint(n, sns)
    if hasattr(n, "_fixed_duration"):
        dur, eff = n._fixed_duration
        m = n.model
        m.add_constraints(
            m["Store-e_nom"].sel(name="battery", drop=True)
            - dur * eff * m["Link-p_nom"].sel(name="battery charger", drop=True) == 0,
            name="battery_fixed_duration",
        )


def solve_case(cfg: Config, case: BessCase, threads: int = 4):
    n = build_case(cfg, case)
    status, cond = n.optimize(
        solver_name="highs",
        solver_options={"threads": threads, "time_limit": 1800.0, "solver": "ipm", "run_crossover": "on"},
        extra_functionality=_extra,
        include_objective_constant=False,
    )
    if status != "ok":
        raise RuntimeError(f"optimisation not ok: {status} / {cond}")
    n.cfg = cfg  # type: ignore[attr-defined]
    return n


def battery_cost_per_kw_yr(capex_factor: float, duration_h: float, discount_rate: float = 0.07) -> float:
    """Annualised battery cost per kW of charging power (inverter + energy), EUR/kW/yr."""
    from .costs import load_costs

    c = load_costs(discount_rate)
    eff = c.at["battery inverter", "efficiency"]
    # discharge power = eff * charger power, duration defined on discharge power
    per_kw_charge = c.at["battery inverter", "capital_cost"] + c.at["battery storage", "capital_cost"] * duration_h * eff
    return float(capex_factor * per_kw_charge / 1e3)


def summarise_case(n, frac: float, case: BessCase) -> dict:
    row = summarise(n)
    row["cap_fraction"] = frac
    row["battery_capex_factor"] = case.capex_factor
    row["fixed_duration_h"] = case.fixed_duration_h
    row["battery_annual_cost_eur_per_kw_yr"] = battery_cost_per_kw_yr(case.capex_factor, row.get("battery_hours", 0.0))
    rev = row.get("battery_arbitrage_revenue_eur_per_kw_yr", np.nan)
    row["battery_revenue_minus_cost_eur_per_kw_yr"] = rev - row["battery_annual_cost_eur_per_kw_yr"]
    return row


def sizing_sweep(out: Path, results_dir: Path = Path("results"), year: int = 2019, step_hours: int = 1,
                threads: int = 4, max_hours: int | None = None, factors=None, caps=None,
                durations=None, duration_caps=None) -> pd.DataFrame:
    """Sequential, checkpointed to out/bess_sizing.csv."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    csv = out / "bess_sizing.csv"
    done = pd.read_csv(csv) if csv.exists() else pd.DataFrame()
    if max_hours is None:
        levels = cap_levels(results_dir)
    else:
        # short test windows: the committed annual caps do not apply, so use the cap fraction of
        # the window's own unconstrained battery-scenario emissions, at most 10 % (the 40 % cap builds no battery on a short winter window)
        from .metrics import emissions_mt
        from .model import run
        ref = emissions_mt(run(Config(year=year, step_hours=step_hours, battery=True, max_hours=max_hours), threads=threads))
        levels = {f: min(f, 0.1) * ref for f in CAP_FRACTIONS}
    jobs = []
    for frac in (caps or CAP_FRACTIONS):
        for f in (factors or CAPEX_FACTORS):
            jobs.append((frac, f, None))
    for frac in (duration_caps if duration_caps is not None else CAP_FRACTIONS):
        for d in (durations if durations is not None else FIXED_DURATIONS):
            jobs.append((frac, 1.0, d))
    for frac, f, d in jobs:
        name = run_name(frac, f, d)
        if not done.empty and (done["name"] == name).any():
            continue
        cfg = Config(year=year, step_hours=step_hours, battery=True, co2_cap_mt=levels[frac], name=name,
                     max_hours=max_hours)
        case = BessCase(f, d)
        t0 = time.time()
        n = solve_case(cfg, case, threads=threads)
        row = summarise_case(n, frac, case)
        row["solve_seconds"] = round(time.time() - t0, 1)
        done = pd.concat([done, pd.DataFrame([row])], ignore_index=True)
        done.to_csv(csv, index=False)
        print(f"[{time.strftime('%H:%M:%S')}] {name}: battery {row['cap_gw_battery']:.2f} GW / "
              f"{row['cap_gwh_battery']:.1f} GWh ({row['battery_hours']:.2f} h), cost "
              f"{row['system_cost_eur_per_mwh']:.2f} EUR/MWh, {row['solve_seconds']} s", flush=True)
        del n
    return done


def plot_sizing(df: pd.DataFrame, path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    free = df[df["fixed_duration_h"].isna()]
    fixed = df[df["fixed_duration_h"].notna()]
    col = {0.4: "#1f77b4", 0.2: "#d62728"}
    fig, ax = plt.subplots(2, 2, figsize=(11.5, 8))
    for frac, g in free.groupby("cap_fraction"):
        g = g.sort_values("battery_capex_factor")
        x = g["battery_capex_factor"] * 100 - 100
        lab = f"CO2 cap {int(frac * 100)} %"
        ax[0, 0].plot(x, g["cap_gwh_battery"], "o-", color=col[frac], label=lab + " energy")
        ax[0, 0].plot(x, g["cap_gw_battery"], "s--", color=col[frac], label=lab + " power")
        ax[0, 1].plot(x, g["battery_hours"], "o-", color=col[frac], label=lab)
        ax[1, 0].plot(x, g["battery_cycles_per_year"], "o-", color=col[frac], label=lab + " cycles")
        ax[1, 0].plot(x, g["battery_arbitrage_revenue_eur_per_kw_yr"], "^--", color=col[frac],
                      label=lab + " revenue EUR/kW/yr")
    for frac, g in fixed.groupby("cap_fraction"):
        g = g.sort_values("fixed_duration_h")
        base = float(free[(free["cap_fraction"] == frac) & np.isclose(free["battery_capex_factor"], 1.0)]
                     ["system_cost_eur_per_mwh"].iloc[0])
        ax[1, 1].plot(g["fixed_duration_h"], g["system_cost_eur_per_mwh"] - base, "o-", color=col[frac],
                      label=f"CO2 cap {int(frac * 100)} %")
        opt = float(free[(free["cap_fraction"] == frac) & np.isclose(free["battery_capex_factor"], 1.0)]
                    ["battery_hours"].iloc[0])
        ax[1, 1].axvline(opt, color=col[frac], ls=":", lw=1)
    ax[0, 0].set_title("Optimal battery size vs capex change", fontsize=9)
    ax[0, 0].set_ylabel("GW (power) / GWh (energy)")
    ax[0, 1].set_title("Optimal duration (energy / discharge power)", fontsize=9)
    ax[0, 1].set_ylabel("hours")
    ax[1, 0].set_title("Full cycles per year and arbitrage revenue per kW", fontsize=9)
    ax[1, 1].set_title("Cost penalty of a fixed duration (reference capex; dotted = free optimum)", fontsize=9)
    ax[1, 1].set_ylabel("EUR/MWh above free-duration optimum")
    ax[1, 1].set_xlabel("fixed duration (h)")
    for a in (ax[0, 0], ax[0, 1], ax[1, 0]):
        a.set_xlabel("battery capex change (%)")
    for a in ax.flat:
        a.grid(alpha=0.3)
        a.legend(fontsize=7)
    fig.suptitle("pypsa-energy-lab - BESS sizing sensitivity, DE single node, OPSD 2019 (paper model)", fontsize=10)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
