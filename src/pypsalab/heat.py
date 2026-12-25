"""Sector coupling (backlog 8): building heat with air-source heat pumps and hot-water tanks.

Heat demand and temperature-dependent heat-pump COP come from the When2Heat dataset
(Open Power System Data, version 2023-07-27, CC BY 4.0; Ruhnau, Hirth and Praktiknjo 2019,
Sci. Data 6, 189; Ruhnau and Muessel 2023). When2Heat derives both from reanalysis weather
(temperature, and wind speed for the COP correction), so the COP series is weather-driven.

* Space and water heating are separate heat buses. Space heating uses the When2Heat COP for
  air-source heat pumps with radiators (assumption: all space heat delivered by radiators);
  water heating uses the When2Heat COP for air-source heat pumps heating water.
* 2019 When2Heat only publishes profiles scaled to 1 TWh per end use and building type.
  Each 2019 profile (SFH, MFH, COM; space and water) is scaled with the 2015 annual German
  heat demand of the same series, the last year with absolute values (proxy, labelled).
* One UTC hour missing in When2Heat at the 2019 DST switch (2019-10-27 01:00) is linearly
  interpolated.

Heat technologies (PyPSA technology-data v0.16.0, costs_2030.csv, EUR2025), decentral:
air-sourced heat pump, gas boiler, resistive heater, small hot-water tank.
Link p_nom is the thermal output capacity: the input is limited by p_max_pu = 1 / efficiency.
Heat pumps and tanks for space and water heating are sized separately (assumption).
Paper model only; scenario inputs, not a forecast.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from .costs import DISCOUNT_RATE, annuity
from .data import data_dir
from .metrics import summarise
from .model import Config, _battery_constraint, build_network

HEAT_FILE = "heat/de_heat_2019.csv"
USES = ("space", "water")
COP_COL = {"space": "cop_ashp_radiator", "water": "cop_ashp_water"}
HEAT_TECHS = ("decentral air-sourced heat pump", "decentral gas boiler", "decentral resistive heater",
              "decentral water tank storage", "central water tank storage")


def heat_cost_table(discount_rate: float = DISCOUNT_RATE) -> pd.DataFrame:
    raw = pd.read_csv(data_dir() / "costs" / "costs_2030_subset.csv")
    wide = raw.pivot_table(index="technology", columns="parameter", values="value", aggfunc="first")
    rows = []
    for tech in HEAT_TECHS:
        inv = float(wide.at[tech, "investment"]) * 1000.0
        life = float(wide.at[tech, "lifetime"])
        fom = wide.at[tech, "FOM"]
        fom = 0.0 if pd.isna(fom) else float(fom)
        rows.append({"technology": tech, "investment_eur_per_kw_or_kwh": inv / 1000.0, "fom_pct": fom,
                     "lifetime_years": life,
                     "capital_cost_eur_per_mw_yr": (annuity(discount_rate, life) + fom / 100.0) * inv})
    return pd.DataFrame(rows).set_index("technology")


def load_heat(year: int = 2019) -> pd.DataFrame:
    df = pd.read_csv(data_dir() / HEAT_FILE, parse_dates=["utc_timestamp"], index_col="utc_timestamp")
    return df[df.index.year == year]


def _heat_frame(cfg: Config) -> pd.DataFrame:
    heat = load_heat(cfg.year)
    if cfg.step_hours > 1:
        heat = heat.resample(f"{cfg.step_hours}h").mean()
    if cfg.max_hours:
        heat = heat.iloc[: cfg.max_hours // cfg.step_hours]
    return heat


@dataclass
class HeatCase:
    name: str
    study: str = "main"
    heat_pumps: bool = True
    tanks: bool = True
    cop: str = "variable"          # "variable" (hourly, temperature-dependent) or "constant"
    cap_fraction: float | None = None
    tank_cost_factor: float = 1.0
    resistive: bool = True
    tank_tech: str = "decentral water tank storage"


def default_cases() -> list[HeatCase]:
    """boiler_unc first: its joint CO2 emissions are the reference for the caps."""
    cases = [HeatCase("boiler_unc", "boiler", heat_pumps=False, tanks=False)]
    for frac in (None, 0.5, 0.2):
        tag = "unc" if frac is None else f"cap{int(frac * 100):03d}"
        if frac is not None:
            cases.append(HeatCase(f"boiler_{tag}", "boiler", heat_pumps=False, tanks=False, cap_fraction=frac))
        cases += [
            HeatCase(f"hp_var_notank_{tag}", "variable COP", tanks=False, cap_fraction=frac),
            HeatCase(f"hp_var_tank_{tag}", "variable COP", cap_fraction=frac),
            HeatCase(f"hp_const_tank_{tag}", "constant COP", cop="constant", cap_fraction=frac),
        ]
    cases += [
        HeatCase("hp_const_notank_cap020", "constant COP", tanks=False, cop="constant", cap_fraction=0.2),
        HeatCase("hp_var_centraltank_cap020", "large tank", cap_fraction=0.2,
                 tank_tech="central water tank storage"),
    ]
    return cases


def build_heat_network(cfg: Config, case: HeatCase, cap_mt: float | None = None):
    cfg = Config(**{**cfg.to_dict(), "battery": True, "hydrogen": True, "co2_cap_mt": None})
    n = build_network(cfg)
    costs = heat_cost_table(cfg.discount_rate)
    raw = pd.read_csv(data_dir() / "costs" / "costs_2030_subset.csv")
    wide = raw.pivot_table(index="technology", columns="parameter", values="value", aggfunc="first")
    heat = _heat_frame(cfg)
    heat = heat.reindex(n.snapshots)
    if heat.isna().any().any():
        raise ValueError("heat data does not align with the power snapshots")

    from .costs import load_costs
    base = load_costs(cfg.discount_rate)
    gas_fuel = base.at["gas", "fuel"] if cfg.gas_price is None else cfg.gas_price
    gas_co2 = float(base.at["gas", "co2"])
    boiler_eff = float(wide.at["decentral gas boiler", "efficiency"])
    res_eff = float(wide.at["decentral resistive heater", "efficiency"])
    tank_loss = float(wide.at[case.tank_tech, "standing losses"]) / 100.0

    n.add("Bus", "gas fuel", carrier="gas boiler")
    n.add("Generator", "gas supply", bus="gas fuel", carrier="gas boiler", p_nom=1e6,
          marginal_cost=gas_fuel + cfg.co2_price * gas_co2)

    for car in ("heat", "heat pump", "resistive heater", "hot water tank"):
        n.add("Carrier", car)
    n.add("Carrier", "gas boiler", co2_emissions=gas_co2)

    for use in USES:
        bus = f"heat {use}"
        n.add("Bus", bus, carrier="heat")
        n.add("Load", f"{use} heat", bus=bus, p_set=heat[f"{use}_mw"])
        # boiler burns gas from a fuel bus supplied by a gas generator (carrier "gas boiler", same CO2 intensity)
        n.add("Link", f"gas boiler {use}", bus0="gas fuel", bus1=bus, carrier="gas boiler",
              efficiency=boiler_eff, p_nom_extendable=True, p_max_pu=1.0 / boiler_eff,
              capital_cost=float(costs.at["decentral gas boiler", "capital_cost_eur_per_mw_yr"]))
        if case.resistive:
            n.add("Link", f"resistive heater {use}", bus0="DE", bus1=bus, carrier="resistive heater",
                  efficiency=res_eff, p_nom_extendable=True, p_max_pu=1.0 / res_eff,
                  capital_cost=float(costs.at["decentral resistive heater", "capital_cost_eur_per_mw_yr"]))
        if case.heat_pumps:
            cop = heat[COP_COL[use]]
            if case.cop == "constant":
                mean = float((cop * heat[f"{use}_mw"]).sum() / heat[f"{use}_mw"].sum())
                cop = pd.Series(mean, index=cop.index)
            elif case.cop != "variable":
                raise ValueError(f"unknown cop mode {case.cop!r}")
            n.add("Link", f"heat pump {use}", bus0="DE", bus1=bus, carrier="heat pump",
                  efficiency=cop, p_nom_extendable=True, p_max_pu=1.0 / cop,
                  capital_cost=float(costs.at["decentral air-sourced heat pump", "capital_cost_eur_per_mw_yr"]))
        if case.tanks:
            n.add("Store", f"hot water tank {use}", bus=bus, carrier="hot water tank",
                  e_nom_extendable=True, e_cyclic=True, standing_loss=tank_loss,
                  capital_cost=float(costs.at[case.tank_tech, "capital_cost_eur_per_mw_yr"])
                  * case.tank_cost_factor)

    if cap_mt is not None:
        n.add("GlobalConstraint", "co2_limit", sense="<=", constant=cap_mt * 1e6,
              type="primary_energy", carrier_attribute="co2_emissions")
    n.heat_case = case  # type: ignore[attr-defined]
    return n


def solve_heat(n, threads: int = 4) -> str:
    status, cond = n.optimize(
        solver_name="highs",
        solver_options={"threads": threads, "time_limit": 1800.0, "solver": "ipm", "run_crossover": "on"},
        extra_functionality=_battery_constraint,
        include_objective_constant=False,
    )
    if status != "ok":
        raise RuntimeError(f"optimisation not ok: {status} / {cond}")
    return cond


def _link_energy(n, name, side="p1"):
    w = n.snapshot_weightings.generators
    if name not in n.links.index:
        return 0.0
    s = n.links_t[side][name]
    return float(((-s if side == "p1" else s) * w).sum())


def heat_emissions_mt(n) -> float:
    co2 = float(n.carriers.at["gas boiler", "co2_emissions"]) if "gas boiler" in n.carriers.index else 0.0
    fuel = sum(_link_energy(n, f"gas boiler {u}", "p0") for u in USES)
    return fuel * co2 / 1e6


def summarise_heat(n) -> dict:
    row = summarise(n)
    case: HeatCase = n.heat_case
    w = n.snapshot_weightings.generators
    row["name"] = case.name
    row["study"] = case.study
    row["heat_pumps"] = case.heat_pumps
    row["tanks"] = case.tanks
    row["cop_mode"] = case.cop if case.heat_pumps else "none"
    row["heat_cap_fraction"] = case.cap_fraction
    row["tank_cost_factor"] = case.tank_cost_factor
    row["resistive"] = case.resistive
    demand = 0.0
    hp_el = 0.0
    hp_heat = 0.0
    for use in USES:
        d = n.loads_t.p_set[f"{use} heat"]
        e = float((d * w).sum())
        demand += e
        row[f"heat_demand_twh_{use}"] = e / 1e6
        row[f"cap_gw_boiler_{use}"] = n.links.at[f"gas boiler {use}", "p_nom_opt"] / 1e3
        row[f"heat_twh_boiler_{use}"] = _link_energy(n, f"gas boiler {use}") / 1e6
        row[f"cap_gw_hp_{use}"] = (n.links.at[f"heat pump {use}", "p_nom_opt"] / 1e3
                                   if f"heat pump {use}" in n.links.index else 0.0)
        h = _link_energy(n, f"heat pump {use}")
        el = _link_energy(n, f"heat pump {use}", "p0")
        hp_heat += h
        hp_el += el
        row[f"heat_twh_hp_{use}"] = h / 1e6
        row[f"cap_gw_resistive_{use}"] = (n.links.at[f"resistive heater {use}", "p_nom_opt"] / 1e3
                                          if f"resistive heater {use}" in n.links.index else 0.0)
        row[f"heat_twh_resistive_{use}"] = _link_energy(n, f"resistive heater {use}") / 1e6
        row[f"cap_gwh_tank_{use}"] = (n.stores.at[f"hot water tank {use}", "e_nom_opt"] / 1e3
                                      if f"hot water tank {use}" in n.stores.index else 0.0)
        if f"hot water tank {use}" in n.stores.index:
            dis = n.stores_t.p[f"hot water tank {use}"]
            row[f"tank_discharge_twh_{use}"] = float((-dis.clip(upper=0) * w).sum()) / 1e6
    row["heat_demand_twh"] = demand / 1e6
    row["hp_electricity_twh"] = hp_el / 1e6
    row["hp_heat_twh"] = hp_heat / 1e6
    row["hp_seasonal_cop"] = hp_heat / hp_el if hp_el > 1.0 else np.nan
    row["hp_share_of_heat"] = hp_heat / demand
    row["heat_co2_mt"] = heat_emissions_mt(n)
    row["power_co2_mt"] = row["co2_mt"]
    row["total_co2_mt"] = row["power_co2_mt"] + row["heat_co2_mt"]
    row["co2_cap_mt_joint"] = (float(n.global_constraints.at["co2_limit", "constant"]) / 1e6
                               if "co2_limit" in n.global_constraints.index else np.nan)
    # cost per MWh of electricity load plus heat demand
    row["cost_eur_per_mwh_served"] = n.objective / ((row["load_twh"] + row["heat_demand_twh"]) * 1e6)
    price = n.buses_t.marginal_price["DE"]
    row["hp_electricity_price_eur_per_mwh"] = np.nan
    if hp_el > 1.0:
        el = sum(n.links_t.p0[f"heat pump {u}"] for u in USES if f"heat pump {u}" in n.links.index)
        row["hp_electricity_price_eur_per_mwh"] = float((price * el * w).sum() / (el * w).sum())
    return row


CAP_FRACTIONS = (None, 0.5, 0.2)


def heat_sweep(out: Path, step_hours: int = 1, year: int = 2019, threads: int = 4,
               cases: list[HeatCase] | None = None) -> pd.DataFrame:
    """Run the heat cases sequentially (one solve at a time), checkpointing each row."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    csv = out / "heat_sweep.csv"
    done = pd.read_csv(csv) if csv.exists() else pd.DataFrame()
    cases = cases or default_cases()
    ref = None
    if not done.empty and (done["name"] == "boiler_unc").any():
        ref = float(done.loc[done["name"] == "boiler_unc", "total_co2_mt"].iloc[0])
    for case in cases:
        if not done.empty and (done["name"] == case.name).any():
            continue
        if case.cap_fraction is not None and ref is None:
            raise RuntimeError("boiler_unc must be solved first to set the joint CO2 reference")
        cap = None if case.cap_fraction is None else case.cap_fraction * ref
        cfg = Config(year=year, step_hours=step_hours, battery=True, hydrogen=True, name=case.name)
        t0 = time.time()
        n = build_heat_network(cfg, case, cap_mt=cap)
        solve_heat(n, threads=threads)
        n.cfg = cfg  # type: ignore[attr-defined]
        row = summarise_heat(n)
        row["step_hours"] = step_hours
        row["solve_seconds"] = round(time.time() - t0, 1)
        if case.name == "boiler_unc":
            ref = row["total_co2_mt"]
        row["ref_total_co2_mt"] = ref
        done = pd.concat([done, pd.DataFrame([row])], ignore_index=True)
        done.to_csv(csv, index=False)
        print(f"[{time.strftime('%H:%M:%S')}] {case.name}: cost {row['objective_bn_eur']:.2f} bn EUR, "
              f"CO2 {row['total_co2_mt']:.2f} Mt (power {row['power_co2_mt']:.2f}, heat {row['heat_co2_mt']:.2f}), "
              f"HP share {row['hp_share_of_heat']:.3f}, {row['solve_seconds']} s", flush=True)
        del n
    return done


def comparison_table(df: pd.DataFrame) -> pd.DataFrame:
    """Compact comparison of all heat cases."""
    cols = {
        "name": "case", "heat_cap_fraction": "cap_fraction", "objective_bn_eur": "objective_bn_eur",
        "cost_eur_per_mwh_served": "cost_eur_per_mwh_served", "total_co2_mt": "total_co2_mt",
        "power_co2_mt": "power_co2_mt", "heat_co2_mt": "heat_co2_mt",
        "co2_shadow_eur_per_t": "co2_shadow_eur_per_t", "hp_share_of_heat": "hp_share_of_heat",
        "hp_seasonal_cop": "hp_seasonal_cop", "hp_electricity_twh": "hp_electricity_twh",
    }
    out = df[list(cols)].rename(columns=cols).copy()
    out["hp_gw_th"] = df["cap_gw_hp_space"] + df["cap_gw_hp_water"]
    out["boiler_gw_th"] = df["cap_gw_boiler_space"] + df["cap_gw_boiler_water"]
    out["resistive_gw_th"] = df["cap_gw_resistive_space"] + df["cap_gw_resistive_water"]
    out["resistive_heat_twh"] = df["heat_twh_resistive_space"] + df["heat_twh_resistive_water"]
    out["tank_gwh"] = df["cap_gwh_tank_space"] + df["cap_gwh_tank_water"]
    out["vre_gw"] = df["cap_gw_onwind"] + df["cap_gw_offwind"] + df["cap_gw_solar"]
    out["battery_gwh"] = df["cap_gwh_battery"]
    out["h2_store_gwh"] = df["cap_gwh_h2_store"]
    out["electrolysis_gw"] = df["cap_gw_electrolysis"]
    return out


def plot_heat(df: pd.DataFrame, path: Path) -> Path:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    t = comparison_table(df).set_index("case")
    fig, axes = plt.subplots(2, 2, figsize=(14, 9))
    groups = [("unc", "no CO2 limit"), ("cap050", "50 % joint CO2 cap"), ("cap020", "20 % joint CO2 cap")]
    series = [("boiler", "gas boilers only", "#7f7f7f"), ("hp_var_notank", "HP, variable COP, no tank", "#9ecae1"),
              ("hp_var_tank", "HP, variable COP, small tanks", "#2f6fb2"),
              ("hp_const_tank", "HP, constant COP, small tanks", "#e0a100")]

    ax = axes[0, 0]
    width = 0.2
    for i, (pre, lab, col) in enumerate(series):
        vals = [t.at[f"{pre}_{g}", "objective_bn_eur"] if f"{pre}_{g}" in t.index else np.nan for g, _ in groups]
        ax.bar(np.arange(3) + (i - 1.5) * width, vals, width, label=lab, color=col)
    ax.set_xticks(range(3), [g[1] for g in groups])
    lo = np.nanmin([t["objective_bn_eur"].min()]) * 0.9
    ax.set_ylim(lo, t["objective_bn_eur"].max() * 1.03)
    ax.set_ylabel("annual system cost [bn EUR/a]")
    ax.set_title("System cost (power + building heat)", loc="left")
    ax.legend(fontsize=8, frameon=False)

    ax = axes[0, 1]
    for i, (pre, lab, col) in enumerate(series[1:]):
        vals = [100 * t.at[f"{pre}_{g}", "hp_share_of_heat"] if f"{pre}_{g}" in t.index else np.nan for g, _ in groups]
        ax.bar(np.arange(3) + (i - 1) * 0.27, vals, 0.27, label=lab, color=col)
    ax.set_xticks(range(3), [g[1] for g in groups])
    ax.set_ylabel("heat-pump share of heat demand [%]")
    ax.set_title("Heat supplied by heat pumps", loc="left")
    ax.legend(fontsize=8, frameon=False)

    ax = axes[1, 0]
    names = [c for c in t.index if c.endswith("cap020")]
    x = np.arange(len(names))
    bottom = np.zeros(len(names))
    for col, lab, color in (("power_co2_mt", "gas power plants", "#555555"), ("heat_co2_mt", "gas boilers", "#d95f02")):
        ax.bar(x, t.loc[names, col], 0.6, bottom=bottom, label=lab, color=color)
        bottom += t.loc[names, col].to_numpy()
    ax.set_xticks(x, names, rotation=25, ha="right", fontsize=8)
    ax.set_ylabel("CO2 [Mt/a]")
    ax.set_title("CO2 split at the 20 % joint cap", loc="left")
    ax.set_ylim(0, float(bottom.max()) * 1.22)
    ax.legend(fontsize=8, frameon=False, loc="upper right", ncol=2)

    ax = axes[1, 1]
    for i, (pre, lab, col) in enumerate(series[1:]):
        vals = [t.at[f"{pre}_{g}", "hp_seasonal_cop"] if f"{pre}_{g}" in t.index else np.nan for g, _ in groups]
        ax.plot(range(3), vals, "o-", label=lab, color=col)
    ax.set_xticks(range(3), [g[1] for g in groups])
    ax.set_ylabel("seasonal COP (heat out / electricity in)")
    ax.set_title("Achieved heat-pump COP", loc="left")
    ax.legend(fontsize=8, frameon=False)
    for a in axes.flat:
        a.grid(axis="y", color="#e5e5e5", lw=0.6)
        a.set_axisbelow(True)
    step = int(df["step_hours"].iloc[0]) if "step_hours" in df.columns else 1
    res = "hourly" if step == 1 else f"{step}-hourly"
    fig.suptitle(f"Sector coupling: air-source heat pumps and hot-water tanks, Germany 2019 ({res}, greenfield, paper model)")
    fig.tight_layout()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return path
