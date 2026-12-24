"""Hydrogen sensitivity (backlog 7): electrolyser capex/efficiency, store type (cavern vs tank), industrial H2 demand.

All technology parameters come from PyPSA technology-data v0.16.0 (costs_2030.csv, EUR2025):
- electrolysis: 1,886.00 EUR/kW_e, 4.0 %/a FOM, 25 a, 62.17 % LHV efficiency;
- fuel cell: 1,469.38 EUR/kW_e, 5.0 %/a FOM, 10 a, 50.0 % LHV efficiency;
- cavern ("hydrogen storage underground", DEA 151c): 2.6741 EUR/kWh, 0 % FOM, 100 a -> 187.4 EUR/MWh/a at r=7 %;
- steel tank ("hydrogen storage tank type 1 including compressor", DEA 151a): 60.0469 EUR/kWh, 1.1133 %/a FOM,
  30 a -> 5,507.5 EUR/MWh/a at r=7 % (~29.4x the annualised cavern cost).

Three sub-studies anchored at the 10 % CO2 cap (8.98 Mt, where H2 is active in the v0.1.0 sweep):
1. Electrolyser capex factor in {0.5, 0.75, 1.0, 1.5} and LHV efficiency in {0.55, 0.6217, 0.70, 0.75};
2. H2 store type comparison (underground cavern vs above-ground steel tank incl. compressor) at 10 % CO2,
   5 % CO2 (4.49 Mt), and 10 % CO2 + 50 TWh_H2/yr industrial demand;
3. Exogenous flat industrial H2 demand (0, 20, 50, 100 TWh_H2/yr LHV) on the H2 bus, buffered by the H2 store
   so electrolysis acts as a flexible electrical load.

H2 LHV conversion: 33.33 kWh/kg (0.03333 MWh_H2/kg). Paper model only; scenario inputs, not a forecast.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from .costs import DISCOUNT_RATE, load_costs
from .metrics import summarise
from .model import Config, build_network, solve

H2_LHV_MWH_PER_KG = 0.03333  # 33.33 kWh/kg LHV (119.96 MJ/kg)

STORE_TECH = {
    "cavern": "hydrogen storage underground",
    "tank": "hydrogen storage tank type 1 including compressor",
}

CAPEX_FACTORS = [0.5, 0.75, 1.0, 1.5]
EFFICIENCIES = [0.55, 0.6217, 0.70, 0.75]
H2_DEMANDS_TWH = [0.0, 20.0, 50.0, 100.0]
DEFAULT_CAP_FRACTION = 0.1
DEEP_CAP_FRACTION = 0.05


@dataclass
class HydrogenCase:
    name: str
    study: str
    cap_fraction: float = DEFAULT_CAP_FRACTION
    capex_factor: float = 1.0
    efficiency: float | None = None
    store_type: str = "cavern"
    h2_demand_twh: float = 0.0


def default_cases() -> list[HydrogenCase]:
    """14 sequential cases covering capex, efficiency, cavern-vs-tank, and industrial H2 demand."""
    cases = [
        HydrogenCase("ref", "ref", DEFAULT_CAP_FRACTION, 1.0, None, "cavern", 0.0),
    ]
    for f in CAPEX_FACTORS:
        if np.isclose(f, 1.0):
            continue
        cases.append(HydrogenCase(f"capex_{int(round(f * 100)):03d}", "capex",
                                  DEFAULT_CAP_FRACTION, f, None, "cavern", 0.0))
    for eff in EFFICIENCIES:
        if np.isclose(eff, 0.6217, atol=1e-4):
            continue
        cases.append(HydrogenCase(f"eff_{int(round(eff * 100)):03d}", "efficiency",
                                  DEFAULT_CAP_FRACTION, 1.0, eff, "cavern", 0.0))
    cases.extend([
        HydrogenCase("store_tank_cap010", "store_type", DEFAULT_CAP_FRACTION, 1.0, None, "tank", 0.0),
        HydrogenCase("store_cavern_cap005", "store_type", DEEP_CAP_FRACTION, 1.0, None, "cavern", 0.0),
        HydrogenCase("store_tank_cap005", "store_type", DEEP_CAP_FRACTION, 1.0, None, "tank", 0.0),
    ])
    for dem in H2_DEMANDS_TWH:
        if dem <= 0.0:
            continue
        cases.append(HydrogenCase(f"ind_{int(round(dem)):03d}", "industry",
                                  DEFAULT_CAP_FRACTION, 1.0, None, "cavern", dem))
    cases.append(HydrogenCase("ind_050_tank", "store_type", DEFAULT_CAP_FRACTION, 1.0, None, "tank", 50.0))
    return cases


def cap_levels(results_dir: Path, fractions=(DEFAULT_CAP_FRACTION, DEEP_CAP_FRACTION)) -> dict[float, float]:
    """Absolute CO2 caps [Mt] from the committed v0.1.0 sweep.csv."""
    s = pd.read_csv(Path(results_dir) / "sweep.csv")
    out = {}
    for f in fractions:
        r = s[(s["storage"] == "battery_h2") & np.isclose(s["cap_fraction"], f)]
        if r.empty:
            r = s[(s["storage"] == "battery") & np.isclose(s["cap_fraction"], f)]
        out[f] = float(r["co2_cap_mt"].iloc[0])
    return out


def store_cost_table(discount_rate: float = DISCOUNT_RATE) -> pd.DataFrame:
    """Comparison of annualised H2 store parameters from technology-data v0.16.0."""
    c = load_costs(discount_rate)
    rows = []
    for stype, tech in STORE_TECH.items():
        r = c.loc[tech]
        rows.append({
            "store_type": stype,
            "technology": tech,
            "investment_eur_per_kwh": float(r["investment"]) / 1000.0,
            "fom_pct": float(r["FOM"]),
            "lifetime_years": float(r["lifetime"]),
            "capital_cost_eur_per_mwh_yr": float(r["capital_cost"]),
        })
    df = pd.DataFrame(rows)
    base = float(df.loc[df["store_type"] == "cavern", "capital_cost_eur_per_mwh_yr"].iloc[0])
    df["ratio_to_cavern"] = df["capital_cost_eur_per_mwh_yr"] / base
    return df


def build_case(cfg: Config, case: HydrogenCase):
    if case.store_type not in STORE_TECH:
        raise ValueError(f"unknown store_type {case.store_type!r}; choose from {sorted(STORE_TECH)}")
    if not cfg.hydrogen:
        cfg = Config(**{**cfg.to_dict(), "hydrogen": True})
    n = build_network(cfg)
    costs = load_costs(cfg.discount_rate)

    n.links.at["electrolysis", "capital_cost"] *= float(case.capex_factor)
    if case.efficiency is not None:
        n.links.at["electrolysis", "efficiency"] = float(case.efficiency)

    store_tech = STORE_TECH[case.store_type]
    n.stores.at["H2 store", "capital_cost"] = float(costs.at[store_tech, "capital_cost"])

    if case.h2_demand_twh > 0.0:
        # Constant hourly industrial H2 load [MW_H2 LHV]; snapshot weights sum to 8760 h
        p_h2_mw = float(case.h2_demand_twh) * 1e6 / 8760.0
        n.add("Load", "H2 industry", bus="H2", p_set=pd.Series(p_h2_mw, index=n.snapshots))
    return n


def solve_case(cfg: Config, case: HydrogenCase, threads: int = 4):
    if not cfg.hydrogen:
        cfg = Config(**{**cfg.to_dict(), "hydrogen": True})
    n = build_case(cfg, case)
    solve(n, threads=threads)
    n.cfg = cfg  # type: ignore[attr-defined]
    return n


def summarise_case(n, case: HydrogenCase) -> dict:
    row = summarise(n)
    w = n.snapshot_weightings.generators
    eff_el = float(n.links.at["electrolysis", "efficiency"])
    store_tech = STORE_TECH[case.store_type]

    row["study"] = case.study
    row["cap_fraction"] = case.cap_fraction
    row["electrolysis_capex_factor"] = float(case.capex_factor)
    row["electrolysis_efficiency"] = eff_el
    row["h2_store_type"] = case.store_type
    row["h2_store_tech"] = store_tech
    row["h2_store_capital_cost_eur_per_mwh_yr"] = float(n.stores.at["H2 store", "capital_cost"])
    row["h2_demand_twh"] = float(case.h2_demand_twh)

    p0_el = n.links_t.p0["electrolysis"]
    p1_el = -n.links_t.p1["electrolysis"]
    p0_fc = n.links_t.p0["fuel cell"]
    h2_prod_twh = float((p1_el * w).sum() / 1e6)
    h2_fc_twh = float((p0_fc * w).sum() / 1e6)
    row["h2_produced_twh"] = h2_prod_twh
    row["h2_to_fuel_cell_twh"] = h2_fc_twh

    cap_el_gw = row.get("cap_gw_electrolysis", 0.0)
    row["electrolysis_flh"] = (
        row["h2_electrolysis_twh_el"] * 1e3 / cap_el_gw if cap_el_gw > 1e-6 else 0.0
    )

    price_el = n.buses_t.marginal_price["DE"]
    el_in_mwh = float((p0_el * w).sum())
    row["electrolysis_elec_price_eur_per_mwh"] = (
        float((price_el * p0_el * w).sum() / el_in_mwh) if el_in_mwh > 1e-3 else np.nan
    )

    price_h2 = n.buses_t.marginal_price["H2"]
    h2_price_mean = float((price_h2 * w).sum() / w.sum())
    row["h2_price_mean_eur_per_mwh"] = h2_price_mean
    row["h2_price_eur_per_kg"] = h2_price_mean * H2_LHV_MWH_PER_KG

    if "H2 industry" in n.loads.index:
        load_h2 = n.loads_t.p_set["H2 industry"]
        h2_pay = float((price_h2 * load_h2 * w).sum())
        row["h2_payments_bn_eur"] = h2_pay / 1e9
        row["h2_price_demand_weighted_eur_per_mwh"] = h2_pay / float((load_h2 * w).sum())
    else:
        row["h2_payments_bn_eur"] = 0.0
        row["h2_price_demand_weighted_eur_per_mwh"] = np.nan

    total_energy_twh = row["load_twh"] + float(case.h2_demand_twh)
    row["total_energy_twh"] = total_energy_twh
    row["system_cost_per_total_mwh"] = n.objective / (total_energy_twh * 1e6)

    store_dis_twh = float((n.stores_t.p["H2 store"].clip(lower=0.0) * w).sum() / 1e6)
    row["h2_store_discharge_twh"] = store_dis_twh
    cap_store_twh = row.get("cap_gwh_h2_store", 0.0) / 1e3
    row["h2_store_cycles_per_year"] = store_dis_twh / cap_store_twh if cap_store_twh > 1e-6 else 0.0
    return row


def hydrogen_sweep(
    out: Path,
    results_dir: Path = Path("results"),
    cases: list[HydrogenCase] | None = None,
    year: int = 2019,
    step_hours: int = 1,
    threads: int = 4,
    max_hours: int | None = None,
) -> pd.DataFrame:
    """Sequential (one solve at a time), checkpointed to out/hydrogen_sweep.csv."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    csv = out / "hydrogen_sweep.csv"
    done = pd.read_csv(csv) if csv.exists() else pd.DataFrame()
    cases = cases or default_cases()
    fracs = sorted({c.cap_fraction for c in cases})

    if max_hours is None:
        levels = cap_levels(results_dir, fractions=fracs)
    else:
        from .metrics import emissions_mt
        from .model import run

        ref = emissions_mt(run(Config(year=year, step_hours=step_hours, battery=True, hydrogen=True,
                                      max_hours=max_hours), threads=threads))
        levels = {f: f * ref for f in fracs}

    for case in cases:
        if not done.empty and (done["name"] == case.name).any():
            continue
        cfg = Config(
            year=year, step_hours=step_hours, battery=True, hydrogen=True,
            co2_cap_mt=levels[case.cap_fraction], name=case.name, max_hours=max_hours,
        )
        t0 = time.time()
        n = solve_case(cfg, case, threads=threads)
        row = summarise_case(n, case)
        row["solve_seconds"] = round(time.time() - t0, 1)
        done = pd.concat([done, pd.DataFrame([row])], ignore_index=True)
        done.to_csv(csv, index=False)
        print(
            f"[{time.strftime('%H:%M:%S')}] {case.name}: cost {row['objective_bn_eur']:.2f} bn EUR "
            f"({row['system_cost_eur_per_mwh']:.2f} EUR/MWh_el), EL {row['cap_gw_electrolysis']:.1f} GW, "
            f"H2 store {row['cap_gwh_h2_store']:.0f} GWh, LCOH {row['h2_price_eur_per_kg']:.2f} EUR/kg, "
            f"{row['solve_seconds']} s",
            flush=True,
        )
        del n
    return done


def store_comparison_table(df: pd.DataFrame) -> pd.DataFrame:
    """Pair cavern vs tank runs that share cap_fraction, h2_demand_twh, capex_factor, and efficiency."""
    key = ["cap_fraction", "h2_demand_twh", "electrolysis_capex_factor"]
    rows = []
    for k, g in df.groupby(key):
        cav = g[g["h2_store_type"] == "cavern"]
        tnk = g[g["h2_store_type"] == "tank"]
        if cav.empty or tnk.empty:
            continue
        c = cav.iloc[0]
        t = tnk.iloc[0]
        rows.append({
            "cap_fraction": k[0],
            "h2_demand_twh": k[1],
            "cavern_objective_bn_eur": c["objective_bn_eur"],
            "tank_objective_bn_eur": t["objective_bn_eur"],
            "tank_penalty_bn_eur": t["objective_bn_eur"] - c["objective_bn_eur"],
            "tank_penalty_eur_per_mwh_el": t["system_cost_eur_per_mwh"] - c["system_cost_eur_per_mwh"],
            "cavern_store_gwh": c["cap_gwh_h2_store"],
            "tank_store_gwh": t["cap_gwh_h2_store"],
            "cavern_electrolysis_gw": c["cap_gw_electrolysis"],
            "tank_electrolysis_gw": t["cap_gw_electrolysis"],
            "cavern_fuelcell_gw": c["cap_gw_fuelcell_el"],
            "tank_fuelcell_gw": t["cap_gw_fuelcell_el"],
            "cavern_battery_gwh": c["cap_gwh_battery"],
            "tank_battery_gwh": t["cap_gwh_battery"],
            "cavern_h2_price_eur_per_kg": c["h2_price_eur_per_kg"],
            "tank_h2_price_eur_per_kg": t["h2_price_eur_per_kg"],
        })
    return pd.DataFrame(rows).sort_values(["h2_demand_twh", "cap_fraction"], ascending=[True, False]).reset_index(drop=True)


def industry_demand_table(df: pd.DataFrame) -> pd.DataFrame:
    """Incremental system cost and capacity deltas for industrial H2 demand vs 0 TWh_H2/yr baseline."""
    ref_eff = float(load_costs().at["electrolysis", "efficiency"])
    rows = []
    sel = df[np.isclose(df["electrolysis_capex_factor"], 1.0) & np.isclose(df["electrolysis_efficiency"], ref_eff, atol=1e-3)]
    for (frac, stype), g_ref_eff in sel.groupby(["cap_fraction", "h2_store_type"]):
        if not (g_ref_eff["h2_demand_twh"] > 0).any():
            continue
        base = g_ref_eff[np.isclose(g_ref_eff["h2_demand_twh"], 0.0)]
        if base.empty:
            continue
        b = base.iloc[0]
        b_vre = sum(float(b.get(f"cap_gw_{t}", 0.0)) for t in ("onwind", "offwind", "solar"))
        for _, r in g_ref_eff.sort_values("h2_demand_twh").iterrows():
            dem = float(r["h2_demand_twh"])
            dcost_bn = float(r["objective_bn_eur"] - b["objective_bn_eur"])
            inc_mwh = dcost_bn * 1e9 / (dem * 1e6) if dem > 0 else np.nan
            vre = sum(float(r.get(f"cap_gw_{t}", 0.0)) for t in ("onwind", "offwind", "solar"))
            rows.append({
                "cap_fraction": frac,
                "h2_store_type": stype,
                "h2_demand_twh": dem,
                "objective_bn_eur": float(r["objective_bn_eur"]),
                "incremental_cost_bn_eur": dcost_bn,
                "incremental_h2_cost_eur_per_mwh": inc_mwh,
                "incremental_h2_cost_eur_per_kg": inc_mwh * H2_LHV_MWH_PER_KG if np.isfinite(inc_mwh) else np.nan,
                "h2_shadow_eur_per_mwh": float(r["h2_price_mean_eur_per_mwh"]),
                "h2_shadow_eur_per_kg": float(r["h2_price_eur_per_kg"]),
                "electrolysis_gw": float(r["cap_gw_electrolysis"]),
                "electrolysis_flh": float(r["electrolysis_flh"]),
                "h2_store_gwh": float(r["cap_gwh_h2_store"]),
                "vre_gw": vre,
                "delta_vre_gw": vre - b_vre,
                "co2_shadow_eur_per_t": float(r["co2_shadow_eur_per_t"]),
            })
    return pd.DataFrame(rows).sort_values(["h2_store_type", "cap_fraction", "h2_demand_twh"]).reset_index(drop=True)


def plot_hydrogen(df: pd.DataFrame, path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(2, 2, figsize=(12, 8.2))

    # (0, 0) Electrolyser capex sensitivity at 10 % CO2 cap, cavern, 0 TWh industry
    capex_df = df[
        np.isclose(df["cap_fraction"], DEFAULT_CAP_FRACTION)
        & (df["h2_store_type"] == "cavern")
        & np.isclose(df["h2_demand_twh"], 0.0)
        & np.isclose(df["electrolysis_efficiency"], 0.6217, atol=1e-3)
    ].sort_values("electrolysis_capex_factor")
    if not capex_df.empty:
        x = capex_df["electrolysis_capex_factor"] * 100.0
        a = ax[0, 0]
        l1 = a.plot(x, capex_df["cap_gw_electrolysis"], "o-", color="#1f77b4", label="electrolysis [GW_e]")
        l2 = a.plot(x, capex_df["cap_gw_fuelcell_el"], "s-", color="#ff7f0e", label="fuel cell [GW_e]")
        a.set_xlabel("electrolyser capex [% of 2030 ref]")
        a.set_ylabel("capacity [GW_e]")
        a.axvline(100, color="k", lw=0.6, ls=":")
        a.grid(alpha=0.3)
        a2 = a.twinx()
        l3 = a2.plot(x, capex_df["system_cost_eur_per_mwh"], "^--", color="#d62728", label="system cost [EUR/MWh]")
        a2.set_ylabel("system cost [EUR/MWh]", color="#d62728")
        lines = l1 + l2 + l3
        a.legend(lines, [l.get_label() for l in lines], fontsize=7, loc="upper right")
        a.set_title("A. Electrolyser capex sensitivity (10 % CO2 cap)")

    # (0, 1) Electrolyser efficiency sensitivity at 10 % CO2 cap, cavern, 0 TWh industry
    eff_df = df[
        np.isclose(df["cap_fraction"], DEFAULT_CAP_FRACTION)
        & (df["h2_store_type"] == "cavern")
        & np.isclose(df["h2_demand_twh"], 0.0)
        & np.isclose(df["electrolysis_capex_factor"], 1.0)
    ].sort_values("electrolysis_efficiency")
    if not eff_df.empty:
        x = eff_df["electrolysis_efficiency"] * 100.0
        a = ax[0, 1]
        l1 = a.plot(x, eff_df["cap_gw_electrolysis"], "o-", color="#1f77b4", label="electrolysis [GW_e]")
        l2 = a.plot(x, eff_df["cap_gw_fuelcell_el"], "s-", color="#ff7f0e", label="fuel cell [GW_e]")
        a.set_xlabel("electrolyser efficiency [% LHV]")
        a.set_ylabel("capacity [GW_e]")
        a.axvline(62.17, color="k", lw=0.6, ls=":")
        a.grid(alpha=0.3)
        a2 = a.twinx()
        l3 = a2.plot(x, eff_df["system_cost_eur_per_mwh"], "^--", color="#d62728", label="system cost [EUR/MWh]")
        a2.set_ylabel("system cost [EUR/MWh]", color="#d62728")
        lines = l1 + l2 + l3
        a.legend(lines, [l.get_label() for l in lines], fontsize=7, loc="lower left")
        a.set_title("B. Electrolyser efficiency sensitivity (10 % CO2 cap)")

    # (1, 0) Cavern vs tank comparison
    comp = store_comparison_table(df)
    if not comp.empty:
        a = ax[1, 0]
        labels = [
            f"{int(round(r.cap_fraction * 100))}% CO2\n{int(round(r.h2_demand_twh))} TWh H2"
            for r in comp.itertuples()
        ]
        idx = np.arange(len(labels))
        w = 0.35
        a.bar(idx - w / 2, comp["cavern_objective_bn_eur"], w, color="#2ca02c", label="cavern (2.7 EUR/kWh)")
        a.bar(idx + w / 2, comp["tank_objective_bn_eur"], w, color="#9467bd", label="steel tank (60.0 EUR/kWh)")
        for i, r in enumerate(comp.itertuples()):
            a.text(i + w / 2, r.tank_objective_bn_eur + 0.5, f"+{r.tank_penalty_bn_eur:.1f} bn",
                   ha="center", va="bottom", fontsize=7.5, color="#5a2d82")
        a.set_xticks(idx)
        a.set_xticklabels(labels, fontsize=8)
        a.set_ylim(0, comp["tank_objective_bn_eur"].max() * 1.15)
        a.set_ylabel("annual system cost [bn EUR/a]")
        a.grid(axis="y", alpha=0.3)
        a.legend(fontsize=7.5, loc="upper left")
        a.set_title("C. H2 store type: underground cavern vs steel tank")

    # (1, 1) Industrial H2 demand (cavern, 10 % CO2 cap)
    ind = industry_demand_table(df)
    ind_cav = ind[(ind["h2_store_type"] == "cavern") & np.isclose(ind["cap_fraction"], DEFAULT_CAP_FRACTION)]
    if not ind_cav.empty:
        a = ax[1, 1]
        x = ind_cav["h2_demand_twh"]
        l1 = a.plot(x, ind_cav["electrolysis_gw"], "o-", color="#1f77b4", label="electrolysis [GW_e]")
        l2 = a.plot(x, ind_cav["h2_store_gwh"] / 1e3, "s-", color="#2ca02c", label="H2 cavern store [TWh_H2]")
        a.set_xlabel("industrial H2 demand [TWh_H2/yr LHV]")
        a.set_ylabel("electrolysis [GW_e] / store [TWh_H2]")
        a.grid(alpha=0.3)
        a2 = a.twinx()
        l3 = a2.plot(x, ind_cav["h2_shadow_eur_per_kg"], "^--", color="#d62728", label="H2 shadow price [EUR/kg]")
        inc = ind_cav.dropna(subset=["incremental_h2_cost_eur_per_kg"])
        l4 = a2.plot(inc["h2_demand_twh"], inc["incremental_h2_cost_eur_per_kg"], "D:", color="#8c564b",
                     label="avg incremental H2 cost [EUR/kg]")
        a2.set_ylabel("H2 cost / shadow price [EUR/kg]", color="#d62728")
        lines = l1 + l2 + l3 + l4
        a.legend(lines, [l.get_label() for l in lines], fontsize=7, loc="upper left")
        a.set_title("D. Industrial H2 demand (10 % CO2 cap, cavern)")

    fig.suptitle("Hydrogen sensitivity: electrolysis, store type & industrial demand (DE 2019 hourly, r = 7 %)")
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
