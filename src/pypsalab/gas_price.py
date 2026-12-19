"""Gas price sensitivity (backlog 5): 14-60 EUR/MWh_th and its effect on the cost of decarbonisation.

The fuel cost of CCGT/OCGT is set to a gas price g in {14, 20, 28.42, 36, 48, 60} EUR/MWh_th
(28.42 = the PyPSA technology-data v0.16.0 default, the reference anchor). Each price is solved in three
regimes with battery + H2 storage available (the optimiser decides what to build):

- unc: no CO2 limit, no CO2 price;
- cap040: absolute 40 % cap (35.93 Mt, share of the v0.1.0 unconstrained battery-scenario emissions);
- cap010: absolute 10 % cap (8.98 Mt).

The caps are held fixed in Mt across gas prices, so the decarbonisation cost at price g is
cost(cap, g) - cost(unc, g), and the average abatement cost is that difference divided by the emission
reduction versus the unconstrained run at the same g. The cap's shadow price is the marginal abatement cost.
Paper model only; gas prices are scenario inputs, not a forecast or market advice.
"""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import pandas as pd

from .costs import load_costs
from .metrics import summarise
from .model import Config, run

GAS_PRICES = [14.0, 20.0, 28.42, 36.0, 48.0, 60.0]
REGIMES = {"unc": None, "cap040": 0.4, "cap010": 0.1}


def reference_gas_price() -> float:
    return float(load_costs().at["gas", "fuel"])


def run_name(regime: str, gas_price: float) -> str:
    return f"{regime}_gas{int(round(gas_price * 100)):05d}"


def cap_levels(results_dir: Path) -> dict[float, float]:
    """Absolute CO2 caps [Mt] for the cap fractions, from the committed v0.1.0 sweep."""
    s = pd.read_csv(Path(results_dir) / "sweep.csv")
    out = {}
    for f in sorted({v for v in REGIMES.values() if v is not None}):
        r = s[(s["storage"] == "battery") & np.isclose(s["cap_fraction"], f)]
        out[f] = float(r["co2_cap_mt"].iloc[0])
    return out


def gas_sweep(out: Path, results_dir: Path = Path("results"), prices=None, regimes=None, year: int = 2019,
              step_hours: int = 1, threads: int = 4, max_hours: int | None = None) -> pd.DataFrame:
    """Sequential (one solve at a time), checkpointed to out/gas_price_sweep.csv."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    csv = out / "gas_price_sweep.csv"
    done = pd.read_csv(csv) if csv.exists() else pd.DataFrame()
    regimes = regimes or list(REGIMES)
    if max_hours is None:
        levels = cap_levels(results_dir)
    else:
        # short test windows: caps as a fraction of the window's own unconstrained emissions (reference gas price)
        from .metrics import emissions_mt
        ref = emissions_mt(run(Config(year=year, step_hours=step_hours, battery=True, hydrogen=True,
                                      max_hours=max_hours), threads=threads))
        levels = {f: f * ref for f in REGIMES.values() if f is not None}
    for reg in regimes:
        for g in (prices or GAS_PRICES):
            name = run_name(reg, g)
            if not done.empty and (done["name"] == name).any():
                continue
            frac = REGIMES[reg]
            cfg = Config(year=year, step_hours=step_hours, battery=True, hydrogen=True, gas_price=float(g),
                         co2_cap_mt=None if frac is None else levels[frac], name=name, max_hours=max_hours)
            t0 = time.time()
            n = run(cfg, threads=threads)
            row = summarise(n)
            row["regime"] = reg
            row["cap_fraction"] = frac
            row["gas_price_eur_per_mwh_th"] = float(g)
            row["solve_seconds"] = round(time.time() - t0, 1)
            done = pd.concat([done, pd.DataFrame([row])], ignore_index=True)
            done.to_csv(csv, index=False)
            print(f"[{time.strftime('%H:%M:%S')}] {name}: CO2 {row['co2_mt']:.2f} Mt, cost "
                  f"{row['system_cost_eur_per_mwh']:.2f} EUR/MWh, {row['solve_seconds']} s", flush=True)
            del n
    return done


def decarbonisation_table(df: pd.DataFrame) -> pd.DataFrame:
    """Per gas price and capped regime: cost premium vs unconstrained, average and marginal abatement cost."""
    unc = df[df["regime"] == "unc"].set_index("gas_price_eur_per_mwh_th")
    rows = []
    for _, r in df[df["regime"] != "unc"].iterrows():
        g = r["gas_price_eur_per_mwh_th"]
        if g not in unc.index:
            continue
        u = unc.loc[g]
        dcost = (r["objective_bn_eur"] - u["objective_bn_eur"]) * 1e9
        dco2 = (u["co2_mt"] - r["co2_mt"]) * 1e6
        rows.append({
            "regime": r["regime"], "gas_price_eur_per_mwh_th": g,
            "unc_cost_eur_per_mwh": u["system_cost_eur_per_mwh"], "cap_cost_eur_per_mwh": r["system_cost_eur_per_mwh"],
            "decarb_premium_eur_per_mwh": r["system_cost_eur_per_mwh"] - u["system_cost_eur_per_mwh"],
            "decarb_cost_bn_eur": dcost / 1e9, "unc_co2_mt": u["co2_mt"], "cap_co2_mt": r["co2_mt"],
            "abated_mt": dco2 / 1e6,
            "avg_abatement_eur_per_t": dcost / dco2 if dco2 > 1e-6 else np.nan,
            "marginal_abatement_eur_per_t": r["co2_shadow_eur_per_t"],
        })
    return pd.DataFrame(rows).sort_values(["regime", "gas_price_eur_per_mwh_th"]).reset_index(drop=True)


def plot_gas(df: pd.DataFrame, dec: pd.DataFrame, path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    col = {"unc": "#7f7f7f", "cap040": "#1f77b4", "cap010": "#d62728"}
    lab = {"unc": "no CO2 limit", "cap040": "40 % cap (35.9 Mt)", "cap010": "10 % cap (9.0 Mt)"}
    fig, ax = plt.subplots(2, 2, figsize=(11.5, 8))
    for reg, g in df.groupby("regime"):
        g = g.sort_values("gas_price_eur_per_mwh_th")
        ax[0, 0].plot(g["gas_price_eur_per_mwh_th"], g["system_cost_eur_per_mwh"], "o-", color=col[reg], label=lab[reg])
    for reg, g in dec.groupby("regime"):
        g = g.sort_values("gas_price_eur_per_mwh_th")
        x = g["gas_price_eur_per_mwh_th"]
        ax[0, 1].plot(x, g["decarb_premium_eur_per_mwh"], "o-", color=col[reg], label=lab[reg])
        ax[1, 0].plot(x, g["avg_abatement_eur_per_t"], "o-", color=col[reg], label=lab[reg] + " average")
        ax[1, 0].plot(x, g["marginal_abatement_eur_per_t"], "s--", color=col[reg], label=lab[reg] + " marginal (shadow)")
    unc = df[df["regime"] == "unc"].sort_values("gas_price_eur_per_mwh_th")
    x = unc["gas_price_eur_per_mwh_th"]
    for tech, c in (("onwind", "#2ca02c"), ("offwind", "#17becf"), ("solar", "#ffbf00"), ("CCGT", "#8c564b"),
                    ("OCGT", "#e377c2"), ("battery", "#9467bd")):
        if f"cap_gw_{tech}" in unc:
            ax[1, 1].plot(x, unc[f"cap_gw_{tech}"].fillna(0), "o-", color=c, label=tech)
    ax[0, 0].set_ylabel("system cost [EUR/MWh]")
    ax[0, 1].set_ylabel("decarbonisation premium vs no limit [EUR/MWh]")
    ax[1, 0].set_ylabel("abatement cost [EUR/t CO2]")
    ax[1, 1].set_ylabel("capacity, no CO2 limit [GW]")
    for a in ax.flat:
        a.set_xlabel("gas price [EUR/MWh_th]")
        a.axvline(28.42, color="k", lw=0.6, ls=":")
        a.grid(alpha=0.3)
        a.legend(fontsize=7)
    fig.suptitle("Gas price sensitivity, DE 2019 hourly, battery + H2 (dotted: technology-data 28.42 EUR/MWh_th)")
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
