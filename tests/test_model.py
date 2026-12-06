import numpy as np
import pytest

from pypsalab.metrics import dispatch, emissions_mt, summarise
from pypsalab.model import Config, build_network, run

# two winter weeks, 2-hour blocks: small enough to solve in about a second
BASE = dict(max_hours=24 * 14, step_hours=2, offwind_max_gw=None)


@pytest.fixture(scope="module")
def unconstrained():
    return run(Config(hydrogen=True, **BASE), threads=2)


def test_network_structure():
    n = build_network(Config(hydrogen=True, **BASE))
    assert {"onwind", "offwind", "solar", "CCGT", "OCGT", "load shedding"} <= set(n.generators.index)
    assert {"battery", "H2 store"} <= set(n.stores.index)
    assert {"battery charger", "battery discharger", "electrolysis", "fuel cell"} <= set(n.links.index)
    assert np.isclose(n.snapshot_weightings.generators.sum(), 8760)


def test_no_battery_no_h2_network():
    n = build_network(Config(battery=False, **BASE))
    assert n.stores.empty and n.links.empty


def test_energy_balance_and_no_load_shedding(unconstrained):
    n = unconstrained
    d = dispatch(n)
    supply = d[[c for c in d if c not in ("battery charge", "electrolysis")]].sum(axis=1)
    demand = n.loads_t.p_set["demand"] - d["battery charge"] - d["electrolysis"]
    assert np.allclose(supply, demand, atol=1e-3)
    assert summarise(n)["unserved_twh"] < 1e-6


def test_capacity_bounds_dispatch(unconstrained):
    n = unconstrained
    for g in ("onwind", "offwind", "solar", "CCGT", "OCGT"):
        cap = n.generators.at[g, "p_nom_opt"]
        assert (n.generators_t.p[g] <= cap * n.generators_t.p_max_pu.get(g, 1.0) + 1e-3).all()


def test_zero_profit_for_each_renewable(unconstrained):
    s = summarise(unconstrained)
    for t in ("onwind", "offwind", "solar"):
        if s.get(f"gen_twh_{t}", 0) > 0 and s[f"cap_gw_{t}"] > 0.01:
            assert s[f"market_value_{t}"] == pytest.approx(s[f"lcoe_dispatched_{t}"], rel=1e-3)


def test_settlement_identity_without_constraints(unconstrained):
    s = summarise(unconstrained)
    assert s["load_payments_bn_eur"] == pytest.approx(s["objective_bn_eur"], rel=1e-4)


def test_battery_inverter_ratio_and_efficiency():
    n = run(Config(**BASE), threads=2)
    eff = n.links.at["battery charger", "efficiency"]
    assert n.links.at["battery discharger", "p_nom_opt"] == pytest.approx(
        eff * n.links.at["battery charger", "p_nom_opt"], abs=1e-3)
    s = summarise(n)
    if s["battery_discharge_twh"] > 1e-9:
        assert s["battery_roundtrip_eff"] == pytest.approx(eff * eff, rel=1e-6)


def test_co2_cap_binds_and_settlement_includes_carbon_rent():
    base = Config(**BASE)
    e0 = emissions_mt(run(base, threads=2))
    assert e0 > 0
    cfg = Config(co2_cap_mt=0.5 * e0, hydrogen=True, **BASE)
    n = run(cfg, threads=2)
    s = summarise(n)
    assert s["co2_mt"] == pytest.approx(0.5 * e0, rel=1e-4)
    assert s["co2_shadow_eur_per_t"] > 0
    assert s["system_cost_eur_per_mwh"] >= summarise(run(base, threads=2))["system_cost_eur_per_mwh"] - 1e-6
    assert s["load_payments_bn_eur"] == pytest.approx(s["objective_bn_eur"] + s["co2_rent_bn_eur"], rel=1e-4)


def test_gas_market_value_equals_cost_plus_carbon_cost():
    n = run(Config(co2_cap_mt=1.0, **BASE), threads=2)
    s = summarise(n)
    for g in ("CCGT", "OCGT"):
        if f"market_value_{g}" in s and s[f"cap_gw_{g}"] > 0.01:
            assert s[f"market_value_{g}"] == pytest.approx(s[f"lcoe_dispatched_{g}"] + s[f"co2_cost_{g}"], rel=1e-3)


def test_co2_price_raises_gas_marginal_cost():
    a = build_network(Config(co2_price=0.0, **BASE)).generators.at["CCGT", "marginal_cost"]
    b = build_network(Config(co2_price=100.0, **BASE)).generators.at["CCGT", "marginal_cost"]
    assert b - a == pytest.approx(100.0 * 0.198 / 0.58, rel=0.02)


def test_no_gas_without_storage_sheds_load():
    n = run(Config(gas=False, battery=False, **BASE), threads=2)
    s = summarise(n)
    assert s["unserved_twh"] > 0 or s["cap_gw_onwind"] > 100  # either shed or heavily overbuilt
    assert s["co2_mt"] == 0


def test_offshore_cap_is_respected():
    n = run(Config(max_hours=24 * 14, step_hours=2, offwind_max_gw=5.0), threads=2)
    assert n.generators.at["offwind", "p_nom_opt"] <= 5000 + 1e-6
