"""Discount-rate (WACC) sensitivity (backlog 6): 3-12 % real and its effect on the mix and the cost of decarbonisation.

The real discount rate r enters every annualised capital cost through annuity(r, n) = r / (1 - (1 + r)^-n)
(costs.load_costs); fuel and O&M are unchanged. r in {3, 5, 7, 10, 12} % (7 % = the v0.1.0-v0.5.0 baseline).
The rate is uniform across all technologies: no technology-specific risk premia, no tax, no inflation. Each
rate is solved in three regimes with battery + H2 storage available (the optimiser decides what to build):

- unc: no CO2 limit, no CO2 price;
- cap040: absolute 40 % cap (35.93 Mt, share of the v0.1.0 unconstrained battery-scenario emissions);
- cap010: absolute 10 % cap (8.98 Mt).

Caps are held fixed in Mt across rates, so the decarbonisation cost at rate r is cost(cap, r) - cost(unc, r) and the
average abatement cost is that difference divided by the emission reduction versus the unconstrained run at the same r.
Paper model only; financing costs are scenario inputs, not a forecast or investment advice.
"""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import pandas as pd

from .costs import DISCOUNT_RATE, annuity, load_costs
from .gas_price import cap_levels
from .metrics import summarise
from .model import Config, run

RATES = [0.03, 0.05, 0.07, 0.10, 0.12]
REGIMES = {"unc": None, "cap040": 0.4, "cap010": 0.1}
CAPEX_TECHS = ["onwind", "offwind", "solar", "CCGT", "OCGT", "battery storage", "battery inverter",
               "electrolysis", "fuel cell", "hydrogen storage underground"]


def run_name(regime: str, rate: float) -> str:
    return f"{regime}_r{int(round(rate * 1000)):03d}"


def capital_cost_ratio(rate: float, years: float, base: float = DISCOUNT_RATE) -> float:
    """Annuity factor at rate relative to the baseline rate (FOM excluded)."""
    return annuity(rate, years) / annuity(base, years)


def annualised_cost_table(rates=None) -> pd.DataFrame:
    """Annualised capital cost (incl. FOM) per technology at each rate, and its ratio to the 7 % baseline."""
    rates = rates or RATES
    base = load_costs(DISCOUNT_RATE)
    rows = []
    for r in rates:
        c = load_costs(r)
        for t in CAPEX_TECHS:
            if t not in c.index:
                continue
            rows.append({"technology": t, "discount_rate": r, "lifetime": c.at[t, "lifetime"],
                         "capital_cost": c.at[t, "capital_cost"],
                         "ratio_to_7pct": c.at[t, "capital_cost"] / base.at[t, "capital_cost"]
                         if base.at[t, "capital_cost"] > 0 else np.nan})
    return pd.DataFrame(rows)


def wacc_sweep(out: Path, results_dir: Path = Path("results"), rates=None, regimes=None, year: int = 2019,
               step_hours: int = 1, threads: int = 4, max_hours: int | None = None) -> pd.DataFrame:
    """Sequential (one solve at a time), checkpointed to out/discount_rate_sweep.csv."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    csv = out / "discount_rate_sweep.csv"
    done = pd.read_csv(csv) if csv.exists() else pd.DataFrame()
    regimes = regimes or list(REGIMES)
    if max_hours is None:
        levels = cap_levels(results_dir)
    else:
        # short test windows: caps as a fraction of the window's own unconstrained emissions (baseline rate)
        from .metrics import emissions_mt
        ref = emissions_mt(run(Config(year=year, step_hours=step_hours, battery=True, hydrogen=True,
                                      max_hours=max_hours), threads=threads))
        levels = {f: f * ref for f in REGIMES.values() if f is not None}
    for reg in regimes:
        for r in (rates or RATES):
            name = run_name(reg, r)
            if not done.empty and (done["name"] == name).any():
                continue
            frac = REGIMES[reg]
            cfg = Config(year=year, step_hours=step_hours, battery=True, hydrogen=True, discount_rate=float(r),
                         co2_cap_mt=None if frac is None else levels[frac], name=name, max_hours=max_hours)
            t0 = time.time()
            n = run(cfg, threads=threads)
            row = summarise(n)
            row["regime"] = reg
            row["cap_fraction"] = frac
            row["solve_seconds"] = round(time.time() - t0, 1)
            done = pd.concat([done, pd.DataFrame([row])], ignore_index=True)
            done.to_csv(csv, index=False)
            print(f"[{time.strftime('%H:%M:%S')}] {name}: CO2 {row['co2_mt']:.2f} Mt, cost "
                  f"{row['system_cost_eur_per_mwh']:.2f} EUR/MWh, {row['solve_seconds']} s", flush=True)
            del n
    return done


def decarbonisation_table(df: pd.DataFrame) -> pd.DataFrame:
    """Per rate and capped regime: cost premium vs unconstrained, average and marginal abatement cost."""
    unc = df[df["regime"] == "unc"].set_index("discount_rate")
    rows = []
    for _, r in df[df["regime"] != "unc"].iterrows():
        d = r["discount_rate"]
        if d not in unc.index:
            continue
        u = unc.loc[d]
        dcost = (r["objective_bn_eur"] - u["objective_bn_eur"]) * 1e9
        dco2 = (u["co2_mt"] - r["co2_mt"]) * 1e6
        rows.append({
            "regime": r["regime"], "discount_rate": d,
            "unc_cost_eur_per_mwh": u["system_cost_eur_per_mwh"], "cap_cost_eur_per_mwh": r["system_cost_eur_per_mwh"],
            "decarb_premium_eur_per_mwh": r["system_cost_eur_per_mwh"] - u["system_cost_eur_per_mwh"],
            "decarb_cost_bn_eur": dcost / 1e9, "unc_co2_mt": u["co2_mt"], "cap_co2_mt": r["co2_mt"],
            "abated_mt": dco2 / 1e6,
            "avg_abatement_eur_per_t": dcost / dco2 if dco2 > 1e-6 else np.nan,
            "marginal_abatement_eur_per_t": r["co2_shadow_eur_per_t"],
        })
    return pd.DataFrame(rows).sort_values(["regime", "discount_rate"]).reset_index(drop=True)


def _col(g: pd.DataFrame, c: str) -> pd.Series:
    return g[c].fillna(0.0) if c in g else pd.Series(0.0, index=g.index)


def mix_table(df: pd.DataFrame) -> pd.DataFrame:
    """Compact capacity/energy mix per run: VRE, gas, battery, H2 and the VRE + storage share of generation."""
    rows = []
    for _, r in df.iterrows():
        g = r.to_frame().T
        vre = sum(float(_col(g, f"cap_gw_{t}").iloc[0]) for t in ("onwind", "offwind", "solar"))
        gen_vre = sum(float(_col(g, f"gen_twh_{t}").iloc[0]) for t in ("onwind", "offwind", "solar"))
        gen_gas = sum(float(_col(g, f"gen_twh_{t}").iloc[0]) for t in ("CCGT", "OCGT"))
        rows.append({
            "regime": r["regime"], "discount_rate": r["discount_rate"],
            "system_cost_eur_per_mwh": r["system_cost_eur_per_mwh"], "co2_mt": r["co2_mt"],
            "vre_gw": vre, "gas_gw": float(_col(g, "cap_gw_CCGT").iloc[0] + _col(g, "cap_gw_OCGT").iloc[0]),
            "battery_gw": float(_col(g, "cap_gw_battery").iloc[0]), "battery_gwh": float(_col(g, "cap_gwh_battery").iloc[0]),
            "electrolysis_gw": float(_col(g, "cap_gw_electrolysis").iloc[0]),
            "h2_store_gwh": float(_col(g, "cap_gwh_h2_st").iloc[0]),
            "vre_gen_share": gen_vre / (gen_vre + gen_gas) if gen_vre + gen_gas > 0 else np.nan,
        })
    return pd.DataFrame(rows).sort_values(["regime", "discount_rate"]).reset_index(drop=True)


def sensitivity_slopes(df: pd.DataFrame) -> pd.DataFrame:
    """Least-squares slope of system cost [EUR/MWh per +1 pp] and the 3 -> 12 % change, per regime."""
    rows = []
    for reg, g in df.groupby("regime"):
        g = g.sort_values("discount_rate")
        x = g["discount_rate"].to_numpy() * 100.0
        y = g["system_cost_eur_per_mwh"].to_numpy()
        slope = float(np.polyfit(x, y, 1)[0]) if len(x) >= 2 else np.nan
        rows.append({"regime": reg, "slope_eur_per_mwh_per_pp": slope,
                     "cost_min_rate": float(y[0]), "cost_max_rate": float(y[-1]),
                     "delta_eur_per_mwh": float(y[-1] - y[0])})
    return pd.DataFrame(rows)


def plot_wacc(df: pd.DataFrame, dec: pd.DataFrame, path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    col = {"unc": "#7f7f7f", "cap040": "#1f77b4", "cap010": "#d62728"}
    lab = {"unc": "no CO2 limit", "cap040": "40 % cap (35.9 Mt)", "cap010": "10 % cap (9.0 Mt)"}
    fig, ax = plt.subplots(2, 2, figsize=(11.5, 8))
    for reg, g in df.groupby("regime"):
        g = g.sort_values("discount_rate")
        ax[0, 0].plot(g["discount_rate"] * 100, g["system_cost_eur_per_mwh"], "o-", color=col[reg], label=lab[reg])
    for reg, g in dec.groupby("regime"):
        g = g.sort_values("discount_rate")
        x = g["discount_rate"] * 100
        ax[0, 1].plot(x, g["decarb_premium_eur_per_mwh"], "o-", color=col[reg], label=lab[reg])
        ax[1, 0].plot(x, g["avg_abatement_eur_per_t"], "o-", color=col[reg], label=lab[reg] + " average")
        ax[1, 0].plot(x, g["marginal_abatement_eur_per_t"], "s--", color=col[reg], label=lab[reg] + " marginal (shadow)")
    unc = df[df["regime"] == "unc"].sort_values("discount_rate")
    x = unc["discount_rate"] * 100
    for tech, c in (("onwind", "#2ca02c"), ("offwind", "#17becf"), ("solar", "#ffbf00"), ("CCGT", "#8c564b"),
                    ("OCGT", "#e377c2"), ("battery", "#9467bd")):
        if f"cap_gw_{tech}" in unc:
            ax[1, 1].plot(x, unc[f"cap_gw_{tech}"].fillna(0), "o-", color=c, label=tech)
    ax[0, 0].set_ylabel("system cost [EUR/MWh]")
    ax[0, 1].set_ylabel("decarbonisation premium vs no limit [EUR/MWh]")
    ax[1, 0].set_ylabel("abatement cost [EUR/t CO2]")
    ax[1, 1].set_ylabel("capacity, no CO2 limit [GW]")
    for a in ax.flat:
        a.set_xlabel("real discount rate / WACC [%]")
        a.axvline(DISCOUNT_RATE * 100, color="k", lw=0.6, ls=":")
        a.grid(alpha=0.3)
        a.legend(fontsize=7)
    fig.suptitle("Discount-rate (WACC) sensitivity, DE 2019 hourly, battery + H2 (dotted: 7 % baseline)")
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
