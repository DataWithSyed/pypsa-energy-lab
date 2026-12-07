"""Single-node German capacity-expansion model built with PyPSA and solved with HiGHS.

Greenfield, copper-plate, one weather/load year at hourly (or block-averaged) resolution.
Technologies: onshore wind, offshore wind, solar PV, CCGT, OCGT (natural gas), lithium-ion
battery (power and energy sized separately), and optional hydrogen storage chain
(electrolysis -> underground store -> fuel cell). Optional CO2 cap and CO2 price.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict, field

import numpy as np
import pandas as pd
import pypsa

from .costs import DISCOUNT_RATE, load_costs
from .data import downsample, load_hourly

VOLL = 10_000.0  # EUR/MWh value of lost load (load-shedding generator); report any use
GAS_CO2 = None  # filled from cost table (t/MWh_th)


@dataclass
class Config:
    year: int = 2019
    step_hours: int = 1                # block-average the year to speed up solves
    max_hours: int | None = None       # truncate (used by tests)
    discount_rate: float = DISCOUNT_RATE
    battery: bool = True
    hydrogen: bool = False
    gas: bool = True                   # allow CCGT/OCGT
    offwind_max_gw: float | None = 70.0  # policy-based cap (WindSeeG 2045 target); None = unlimited
    co2_cap_mt: float | None = None    # annual CO2 limit [Mt]; None = unconstrained
    co2_price: float = 0.0             # EUR/t added to gas marginal cost
    gas_price: float | None = None     # EUR/MWh_th override (default: technology-data)
    load_scale: float = 1.0
    offwind_cf_scale: float = 1.0      # multiply the offshore profile (clipped at 1); weather-year level check
    voll: float = VOLL
    name: str = "run"
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop("extra")
        return d


def build_network(cfg: Config) -> pypsa.Network:
    costs = load_costs(cfg.discount_rate)
    df = downsample(load_hourly(cfg.year), cfg.step_hours)
    if cfg.max_hours:
        df = df.iloc[: cfg.max_hours // cfg.step_hours]
    n = pypsa.Network()
    n.set_snapshots(df.index)
    # weights normalised so a (possibly truncated / leap) year always sums to 8760 h:
    # annualised capital costs and annual energy are then on a consistent basis
    n.snapshot_weightings = n.snapshot_weightings.astype(float)
    n.snapshot_weightings.loc[:, :] = 8760.0 / len(df)
    n.add("Bus", "DE", carrier="AC")
    n.add("Carrier", "AC")
    n.add("Load", "demand", bus="DE", p_set=df["load_mw"] * cfg.load_scale)

    for car in ("onwind", "offwind", "solar", "battery", "H2"):
        n.add("Carrier", car)
    n.add("Carrier", "gas", co2_emissions=float(costs.at["gas", "co2"]))
    n.add("Carrier", "load shedding")

    for tech, col in (("onwind", "onwind_cf"), ("offwind", "offwind_cf"), ("solar", "solar_cf")):
        prof = df[col] if tech != "offwind" or cfg.offwind_cf_scale == 1.0 else (df[col] * cfg.offwind_cf_scale).clip(0, 1)
        n.add(
            "Generator", tech, bus="DE", carrier=tech, p_nom_extendable=True,
            p_max_pu=prof, capital_cost=costs.at[tech, "capital_cost"],
            marginal_cost=costs.at[tech, "VOM"],
            p_nom_max=(cfg.offwind_max_gw * 1e3 if tech == "offwind" and cfg.offwind_max_gw
                       else float("inf")),
        )
    if cfg.gas:
        fuel = costs.at["gas", "fuel"] if cfg.gas_price is None else cfg.gas_price
        co2 = costs.at["gas", "co2"]
        for tech in ("CCGT", "OCGT"):
            eff = costs.at[tech, "efficiency"]
            n.add(
                "Generator", tech, bus="DE", carrier="gas", p_nom_extendable=True,
                efficiency=eff, capital_cost=costs.at[tech, "capital_cost"],
                marginal_cost=(fuel + cfg.co2_price * co2) / eff + costs.at[tech, "VOM"],
            )
    n.add("Generator", "load shedding", bus="DE", carrier="load shedding",
          p_nom=float(df["load_mw"].max() * cfg.load_scale * 2), marginal_cost=cfg.voll)

    if cfg.battery:
        eff = costs.at["battery inverter", "efficiency"]
        n.add("Bus", "battery", carrier="battery")
        n.add("Store", "battery", bus="battery", carrier="battery", e_nom_extendable=True,
              e_cyclic=True, capital_cost=costs.at["battery storage", "capital_cost"])
        n.add("Link", "battery charger", bus0="DE", bus1="battery", carrier="battery",
              efficiency=eff, p_nom_extendable=True,
              capital_cost=costs.at["battery inverter", "capital_cost"])
        n.add("Link", "battery discharger", bus0="battery", bus1="DE", carrier="battery",
              efficiency=eff, p_nom_extendable=True)
    if cfg.hydrogen:
        eff_el = costs.at["electrolysis", "efficiency"]
        eff_fc = costs.at["fuel cell", "efficiency"]
        n.add("Bus", "H2", carrier="H2")
        n.add("Store", "H2 store", bus="H2", carrier="H2", e_nom_extendable=True, e_cyclic=True,
              capital_cost=costs.at["hydrogen storage underground", "capital_cost"])
        n.add("Link", "electrolysis", bus0="DE", bus1="H2", carrier="H2", efficiency=eff_el,
              p_nom_extendable=True, capital_cost=costs.at["electrolysis", "capital_cost"])
        # fuel-cell investment is quoted per kW_e of output; Link p_nom is the H2 input side
        n.add("Link", "fuel cell", bus0="H2", bus1="DE", carrier="H2", efficiency=eff_fc,
              p_nom_extendable=True, capital_cost=costs.at["fuel cell", "capital_cost"] * eff_fc)

    if cfg.co2_cap_mt is not None:
        n.add("GlobalConstraint", "co2_limit", sense="<=", constant=cfg.co2_cap_mt * 1e6,
              type="primary_energy", carrier_attribute="co2_emissions")
    return n


def _battery_constraint(n: pypsa.Network, sns) -> None:
    """Tie discharger power to charger power (same inverter): p_dis = eff * p_chg."""
    if "battery charger" not in n.links.index or not n.links.at["battery charger", "p_nom_extendable"]:
        return  # absent, or capacities fixed (dispatch-only run)
    m = n.model
    p_nom = m["Link-p_nom"]
    eff = n.links.at["battery charger", "efficiency"]
    m.add_constraints(
        p_nom.sel(name="battery discharger", drop=True)
        - eff * p_nom.sel(name="battery charger", drop=True) == 0,
        name="battery_inverter_ratio",
    )


def solve(n: pypsa.Network, threads: int = 4, time_limit: float = 1800.0) -> str:
    status, cond = n.optimize(
        solver_name="highs",
        solver_options={"threads": threads, "time_limit": time_limit, "solver": "ipm",
                        "run_crossover": "on"},
        extra_functionality=_battery_constraint,
        include_objective_constant=False,
    )
    if status != "ok":
        raise RuntimeError(f"optimisation not ok: {status} / {cond}")
    return cond


def run(cfg: Config, threads: int = 4) -> pypsa.Network:
    n = build_network(cfg)
    solve(n, threads=threads)
    n.cfg = cfg  # type: ignore[attr-defined]
    return n
