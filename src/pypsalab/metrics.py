"""Result metrics from a solved network: capacities, energy, cost, CO2, LCOE, market value."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pypsa

VRE = ("onwind", "offwind", "solar")
GAS = ("CCGT", "OCGT")


def _w(n: pypsa.Network) -> pd.Series:
    return n.snapshot_weightings.generators


def dispatch(n: pypsa.Network) -> pd.DataFrame:
    """Supply (+) and demand (-) at the German bus per snapshot, in MW."""
    d = pd.DataFrame(index=n.snapshots)
    for g in n.generators.index:
        d[g] = n.generators_t.p[g]
    if "fuel cell" in n.links.index:
        d["fuel cell"] = -n.links_t.p1["fuel cell"]
    if "battery discharger" in n.links.index:
        d["battery discharge"] = -n.links_t.p1["battery discharger"]
        d["battery charge"] = -n.links_t.p0["battery charger"]
    if "electrolysis" in n.links.index:
        d["electrolysis"] = -n.links_t.p0["electrolysis"]
    return d


def emissions_mt(n: pypsa.Network) -> float:
    w = _w(n)
    t = 0.0
    for g in GAS:
        if g in n.generators.index:
            eff = n.generators.at[g, "efficiency"]
            t += (n.generators_t.p[g] / eff * w).sum() * n.carriers.at["gas", "co2_emissions"]
    return t / 1e6


def co2_shadow_price(n: pypsa.Network) -> float:
    if "co2_limit" in n.global_constraints.index:
        return abs(float(n.global_constraints.at["co2_limit", "mu"]))
    return 0.0


def summarise(n: pypsa.Network) -> dict:
    cfg = n.cfg
    w = _w(n)
    price = n.buses_t.marginal_price["DE"]
    load = n.loads_t.p_set["demand"]
    load_twh = float((load * w).sum() / 1e6)
    out: dict = dict(cfg.to_dict())
    out["objective_bn_eur"] = n.objective / 1e9
    out["load_twh"] = load_twh
    out["system_cost_eur_per_mwh"] = n.objective / (load_twh * 1e6)
    out["co2_mt"] = emissions_mt(n)
    out["co2_g_per_kwh"] = out["co2_mt"] / load_twh * 1e3
    out["co2_shadow_eur_per_t"] = co2_shadow_price(n)
    out["price_mean"] = float(price.mean())
    out["price_load_weighted"] = float((price * load * w).sum() / (load * w).sum())
    out["price_max"] = float(price.max())
    out["hours_price_below_1"] = float((price < 1.0).mean() * 8760)
    shed = n.generators_t.p["load shedding"]
    out["unserved_twh"] = float((shed * w).sum() / 1e6)

    gen = n.generators
    for g in gen.index:
        if g == "load shedding":
            continue
        p = n.generators_t.p[g]
        e = float((p * w).sum())
        cap = gen.at[g, "p_nom_opt"]
        out[f"cap_gw_{g}"] = cap / 1e3
        out[f"gen_twh_{g}"] = e / 1e6
        if g in VRE:
            avail = float((n.generators_t.p_max_pu[g] * cap * w).sum())
            out[f"curtail_twh_{g}"] = (avail - e) / 1e6
            out[f"cf_avail_{g}"] = float(n.generators_t.p_max_pu[g].mean())
        if e > 1.0:
            cost = gen.at[g, "capital_cost"] * cap + gen.at[g, "marginal_cost"] * e
            out[f"lcoe_dispatched_{g}"] = cost / e
            out[f"market_value_{g}"] = float((price * p * w).sum() / e)
            out[f"value_factor_{g}"] = out[f"market_value_{g}"] / out["price_mean"] if out["price_mean"] else np.nan
            if g in GAS:  # carbon-permit cost implied by the cap's shadow price [EUR/MWh_el]
                out[f"co2_cost_{g}"] = out["co2_shadow_eur_per_t"] * n.carriers.at["gas", "co2_emissions"] / gen.at[g, "efficiency"]
        if g in VRE and cap > 1.0:
            out[f"lcoe_plant_{g}"] = (
                gen.at[g, "capital_cost"] / (8760 * out[f"cf_avail_{g}"]) + gen.at[g, "marginal_cost"]
            )
    if "battery" in n.stores.index:
        out["cap_gw_battery"] = n.links.at["battery charger", "p_nom_opt"] / 1e3
        out["cap_gwh_battery"] = n.stores.at["battery", "e_nom_opt"] / 1e3
        out["battery_hours"] = (
            n.stores.at["battery", "e_nom_opt"] / n.links.at["battery discharger", "p_nom_opt"]
            if n.links.at["battery discharger", "p_nom_opt"] > 1e-6 else 0.0
        )
        dis = float((-n.links_t.p1["battery discharger"] * w).sum())
        chg = float((n.links_t.p0["battery charger"] * w).sum())
        out["battery_discharge_twh"] = dis / 1e6
        out["battery_cycles_per_year"] = dis / (n.stores.at["battery", "e_nom_opt"] * n.links.at["battery discharger", "efficiency"]) if n.stores.at["battery", "e_nom_opt"] > 1e-6 else 0.0
        pb = price
        rev = float((pb * (-n.links_t.p1["battery discharger"] - n.links_t.p0["battery charger"]) * w).sum())
        out["battery_arbitrage_revenue_eur_per_kw_yr"] = rev / max(n.links.at["battery charger", "p_nom_opt"], 1e-9) / 1e3 * 1e0 if n.links.at["battery charger", "p_nom_opt"] > 1e-6 else 0.0
        out["battery_roundtrip_eff"] = chg and dis / chg
    if "H2 store" in n.stores.index:
        out["cap_gw_electrolysis"] = n.links.at["electrolysis", "p_nom_opt"] / 1e3
        out["cap_gw_fuelcell_el"] = n.links.at["fuel cell", "p_nom_opt"] * n.links.at["fuel cell", "efficiency"] / 1e3
        out["cap_gwh_h2_store"] = n.stores.at["H2 store", "e_nom_opt"] / 1e3
        out["gen_twh_fuel_cell"] = float((-n.links_t.p1["fuel cell"] * w).sum() / 1e6)
        out["h2_electrolysis_twh_el"] = float((n.links_t.p0["electrolysis"] * w).sum() / 1e6)
    # settlement identity: payments by load = total cost (+ value of the CO2 permit rent)
    pay = float((price * load * w).sum())
    out["load_payments_bn_eur"] = pay / 1e9
    out["co2_rent_bn_eur"] = out["co2_shadow_eur_per_t"] * out["co2_mt"] * 1e6 / 1e9
    return out


def flat_capacity_table(summary: dict) -> pd.Series:
    return pd.Series({k: v for k, v in summary.items() if k.startswith(("cap_gw", "cap_gwh"))})
