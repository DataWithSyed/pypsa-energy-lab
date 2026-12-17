"""CO2 price sweep (backlog 3): capacity mix and emissions under a carbon price instead of a cap.

With a price p (EUR/t) the gas marginal cost rises by p x CO2 intensity / efficiency, and the solver
pays it. By LP duality a cap whose shadow price is lambda and a price p = lambda give the same optimum
(up to degenerate ties), so the price sweep traces the same marginal-abatement-cost curve as the
cap sweep from the other side. This module runs the price sweep and checks that equivalence
against results/sweep.csv.

System cost is reported WITHOUT the carbon payment (objective - p x emissions), so it can be compared
with the cap runs, where permits are a transfer (the cap's rent is not part of the objective).
Paper model only; not market advice.
"""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import pandas as pd

from .metrics import summarise
from .model import Config, run

DEFAULT_PRICES = {
    "battery": [0, 25, 50, 80, 100, 130, 160, 200, 300, 500],
    "battery_h2": [100, 200, 500, 1000],
}
STORAGE = {"gas_only": (False, False), "battery": (True, False), "battery_h2": (True, True)}


def run_name(storage: str, price: float) -> str:
    return f"{storage}_co2p{int(round(price)):04d}"


def cost_excluding_carbon(objective_eur: float, price: float, co2_mt: float) -> float:
    """System cost without the carbon payment, EUR."""
    return float(objective_eur) - float(price) * float(co2_mt) * 1e6


def summarise_price_run(n, storage: str, price: float) -> dict:
    row = summarise(n)
    row["storage"] = storage
    row["co2_price"] = float(price)
    obj = row["objective_bn_eur"] * 1e9
    ex = cost_excluding_carbon(obj, price, row["co2_mt"])
    row["system_cost_excl_co2_bn_eur"] = ex / 1e9
    row["system_cost_excl_co2_eur_per_mwh"] = ex / (row["load_twh"] * 1e6)
    row["carbon_payment_bn_eur"] = price * row["co2_mt"] * 1e6 / 1e9
    return row


def price_sweep(out: Path, prices: dict | None = None, step_hours: int = 1, year: int = 2019, threads: int = 4,
                max_hours: int | None = None) -> pd.DataFrame:
    """Sequential sweep (one solve at a time), checkpointed to out/co2_price_sweep.csv."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    csv = out / "co2_price_sweep.csv"
    done = pd.read_csv(csv) if csv.exists() else pd.DataFrame()
    for storage, plist in (prices or DEFAULT_PRICES).items():
        for p in plist:
            name = run_name(storage, p)
            if not done.empty and (done["name"] == name).any():
                continue
            bat, h2 = STORAGE[storage]
            cfg = Config(year=year, step_hours=step_hours, battery=bat, hydrogen=h2, co2_price=float(p), name=name,
                         max_hours=max_hours)
            t0 = time.time()
            n = run(cfg, threads=threads)
            row = summarise_price_run(n, storage, p)
            row["solve_seconds"] = round(time.time() - t0, 1)
            done = pd.concat([done, pd.DataFrame([row])], ignore_index=True)
            done.to_csv(csv, index=False)
            print(f"[{time.strftime('%H:%M:%S')}] {name}: CO2 {row['co2_mt']:.1f} Mt, cost excl. CO2 "
                  f"{row['system_cost_excl_co2_eur_per_mwh']:.1f} EUR/MWh, {row['solve_seconds']} s", flush=True)
            del n
    return done


def interpolate_emissions(price_df: pd.DataFrame, storage: str, price: float) -> float:
    """Emissions (Mt) at a given CO2 price by linear interpolation along the price sweep (NaN outside)."""
    g = price_df[price_df["storage"] == storage].sort_values("co2_price")
    if g.empty or not (g["co2_price"].min() <= price <= g["co2_price"].max()):
        return float("nan")
    return float(np.interp(price, g["co2_price"], g["co2_mt"]))


def compare_with_caps(price_df: pd.DataFrame, cap_df: pd.DataFrame) -> pd.DataFrame:
    """For every cap run with a positive shadow price, emissions the price sweep gives at that price."""
    rows = []
    for _, r in cap_df.iterrows():
        lam = r.get("co2_shadow_eur_per_t", np.nan)
        if pd.isna(r.get("cap_fraction")) or not (lam > 0):
            continue
        e_price = interpolate_emissions(price_df, r["storage"], float(lam))
        rows.append({"storage": r["storage"], "cap_fraction": r["cap_fraction"], "cap_mt": r["co2_cap_mt"],
                     "cap_shadow_eur_per_t": lam, "cap_emissions_mt": r["co2_mt"],
                     "price_sweep_emissions_mt_at_shadow": e_price,
                     "diff_mt": e_price - r["co2_mt"] if np.isfinite(e_price) else np.nan})
    return pd.DataFrame(rows)


def exact_equivalence(out: Path, cap_df: pd.DataFrame, cases: list[tuple[str, float]], step_hours: int = 1,
                      year: int = 2019, threads: int = 4, max_hours: int | None = None) -> pd.DataFrame:
    """Re-solve at exactly the cap runs' shadow prices (no interpolation) and compare emissions and resource cost.

    cases: (storage, cap_fraction). Results are checkpointed to out/co2_price_exact_check.csv.
    """
    out = Path(out)
    csv = out / "co2_price_exact_check.csv"
    done = pd.read_csv(csv) if csv.exists() else pd.DataFrame()
    for storage, frac in cases:
        r = cap_df[(cap_df["storage"] == storage) & np.isclose(cap_df["cap_fraction"], frac)].iloc[0]
        lam = float(r["co2_shadow_eur_per_t"])
        name = f"{storage}_cap{int(round(frac * 100)):03d}_at_shadow"
        if not done.empty and (done["name"] == name).any():
            continue
        bat, h2 = STORAGE[storage]
        cfg = Config(year=year, step_hours=step_hours, battery=bat, hydrogen=h2, co2_price=lam, name=name,
                     max_hours=max_hours)
        n = run(cfg, threads=threads)
        row = summarise_price_run(n, storage, lam)
        row.update({"cap_fraction": frac, "cap_mt": r["co2_cap_mt"], "cap_emissions_mt": r["co2_mt"],
                    "cap_system_cost_eur_per_mwh": r["system_cost_eur_per_mwh"],
                    "diff_mt": row["co2_mt"] - r["co2_mt"],
                    "diff_cost_eur_per_mwh": row["system_cost_excl_co2_eur_per_mwh"] - r["system_cost_eur_per_mwh"]})
        done = pd.concat([done, pd.DataFrame([row])], ignore_index=True)
        done.to_csv(csv, index=False)
        print(f"{name}: price {lam:.2f} -> {row['co2_mt']:.2f} Mt (cap {r['co2_mt']:.2f})", flush=True)
        del n
    return done


def plot_price_response(price_df: pd.DataFrame, cap_df: pd.DataFrame, path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    col = {"battery": "#2ca02c", "battery_h2": "#9467bd", "gas_only": "#888888"}
    lab = {"battery": "+ battery", "battery_h2": "+ battery + H2", "gas_only": "no storage"}
    fig, ax = plt.subplots(1, 2, figsize=(11.5, 4.3))
    for s, g in price_df.groupby("storage"):
        g = g.sort_values("co2_price")
        ax[0].plot(g["co2_price"], g["co2_mt"], marker="o", color=col.get(s), label=f"price sweep {lab.get(s, s)}")
        ax[1].plot(g["co2_price"], g["system_cost_excl_co2_eur_per_mwh"], marker="o", color=col.get(s), label=lab.get(s, s))
    c = cap_df[(cap_df["co2_shadow_eur_per_t"] > 0) & cap_df["cap_fraction"].notna() & cap_df["storage"].isin(price_df["storage"].unique()) & (cap_df["co2_shadow_eur_per_t"] <= price_df["co2_price"].max() * 1.05)]
    for s, g in c.groupby("storage"):
        ax[0].scatter(g["co2_shadow_eur_per_t"], g["co2_mt"], marker="x", s=60, color=col.get(s), label=f"cap sweep (shadow price) {lab.get(s, s)}")
    ax[0].set_xlabel("CO2 price / cap shadow price (EUR/t)")
    ax[0].set_ylabel("CO2 emissions (Mt/yr)")
    ax[0].set_title("Emissions response: price sweep vs cap sweep", fontsize=9)
    ax[0].legend(fontsize=7)
    ax[0].grid(alpha=0.3)
    ax[1].set_xlabel("CO2 price (EUR/t)")
    ax[1].set_ylabel("System cost excl. carbon payment (EUR/MWh)")
    ax[1].set_title("Resource cost of abatement", fontsize=9)
    ax[1].legend(fontsize=7)
    ax[1].grid(alpha=0.3)
    fig.suptitle("pypsa-energy-lab - CO2 price sweep, DE single node, OPSD 2019 (paper model)", fontsize=10)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
