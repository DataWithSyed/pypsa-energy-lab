import numpy as np
import pandas as pd
import pytest

from pypsalab import heat as H
from pypsalab.model import Config

BASE = dict(max_hours=24 * 21, step_hours=3, hydrogen=True)


def test_heat_data_annual_totals_and_cop_ranges():
    h = H.load_heat(2019)
    assert len(h) == 8760
    assert not h.isna().any().any()
    # 2015 When2Heat absolute demand: space 482.87 TWh, water 89.93 TWh (proxy level for 2019)
    assert h["space_mw"].sum() / 1e6 == pytest.approx(482.87, abs=0.1)
    assert h["water_mw"].sum() / 1e6 == pytest.approx(89.93, abs=0.1)
    assert 1.5 < h["cop_ashp_radiator"].min() < h["cop_ashp_radiator"].max() < 5
    assert h["cop_ashp_water"].mean() < h["cop_ashp_radiator"].mean()
    # space heat peaks in winter
    monthly = h["space_mw"].groupby(h.index.month).mean()
    assert monthly.idxmax() in (1, 2, 12) and monthly.idxmin() in (6, 7, 8)


def test_heat_cost_table():
    c = H.heat_cost_table(0.07)
    assert c.at["decentral air-sourced heat pump", "investment_eur_per_kw_or_kwh"] == pytest.approx(1135.43, abs=0.01)
    assert c.at["decentral water tank storage", "capital_cost_eur_per_mw_yr"] > 20 * c.at[
        "central water tank storage", "capital_cost_eur_per_mw_yr"]


def test_default_cases_start_with_reference():
    cases = H.default_cases()
    assert cases[0].name == "boiler_unc"
    assert len({c.name for c in cases}) == len(cases) == 14


def test_network_structure_and_capacity_rating():
    cfg = Config(**BASE)
    n = H.build_heat_network(cfg, H.HeatCase("v"))
    assert n.links.at["gas boiler space", "bus0"] == "gas fuel"
    assert n.links.at["heat pump space", "bus0"] == "DE"
    cop = n.links_t.efficiency["heat pump space"]
    assert np.allclose(cop * n.links_t.p_max_pu["heat pump space"], 1.0)
    assert cop.nunique() > 10  # temperature-dependent
    c = H.build_heat_network(cfg, H.HeatCase("c", cop="constant"))
    assert c.links_t.efficiency["heat pump space"].nunique() == 1
    b = H.build_heat_network(cfg, H.HeatCase("b", heat_pumps=False, tanks=False))
    assert "heat pump space" not in b.links.index and "hot water tank space" not in b.stores.index


@pytest.fixture(scope="module")
def solved():
    cfg = Config(**BASE)
    out = {}
    for case in (H.HeatCase("b", heat_pumps=False, tanks=False), H.HeatCase("v")):
        n = H.build_heat_network(cfg, case)
        H.solve_heat(n)
        n.cfg = cfg
        out[case.name] = n
    return out


def test_heat_balance_and_boiler_emissions(solved):
    for n in solved.values():
        w = n.snapshot_weightings.generators
        r = H.summarise_heat(n)
        assert r["heat_demand_twh"] > 0
        for use in H.USES:
            supply = sum(H._link_energy(n, f"{k} {use}") for k in ("gas boiler", "heat pump", "resistive heater"))
            dem = float((n.loads_t.p_set[f"{use} heat"] * w).sum())
            store = float((n.stores_t.p[f"hot water tank {use}"] * w).sum()) if f"hot water tank {use}" in n.stores.index else 0.0
            assert supply + store == pytest.approx(dem, rel=1e-4)
            out = -n.links_t.p1[f"gas boiler {use}"]
            assert out.max() <= n.links.at[f"gas boiler {use}", "p_nom_opt"] * (1 + 1e-6)
        gas = float((n.generators_t.p["gas supply"] * w).sum())
        assert r["heat_co2_mt"] == pytest.approx(gas * float(n.carriers.at["gas", "co2_emissions"]) / 1e6, rel=1e-6)
        assert r["total_co2_mt"] == pytest.approx(r["power_co2_mt"] + r["heat_co2_mt"])
        assert r["unserved_twh"] < 0.5


def test_joint_cap_counts_boiler_emissions():
    cfg = Config(**BASE)
    ref = solved_ref = None
    n0 = H.build_heat_network(cfg, H.HeatCase("b", heat_pumps=False, tanks=False))
    H.solve_heat(n0)
    n0.cfg = cfg
    ref = H.summarise_heat(n0)["total_co2_mt"]
    n = H.build_heat_network(cfg, H.HeatCase("cap", cap_fraction=0.3), cap_mt=0.3 * ref)
    H.solve_heat(n)
    n.cfg = cfg
    r = H.summarise_heat(n)
    assert r["total_co2_mt"] == pytest.approx(0.3 * ref, rel=1e-3)
    assert r["hp_share_of_heat"] > 0
