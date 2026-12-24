import numpy as np
import pytest

from pypsalab.hydrogen import (
    H2_LHV_MWH_PER_KG,
    HydrogenCase,
    build_case,
    default_cases,
    hydrogen_sweep,
    industry_demand_table,
    plot_hydrogen,
    solve_case,
    store_comparison_table,
    store_cost_table,
    summarise_case,
)
from pypsalab.metrics import emissions_mt
from pypsalab.model import Config, run

BASE = dict(max_hours=24 * 10, step_hours=2, offwind_max_gw=None)


def test_store_cost_table_cavern_much_cheaper_than_tank():
    t = store_cost_table(0.07)
    assert set(t["store_type"]) == {"cavern", "tank"}
    cav = float(t.loc[t["store_type"] == "cavern", "capital_cost_eur_per_mwh_yr"].iloc[0])
    tnk = float(t.loc[t["store_type"] == "tank", "capital_cost_eur_per_mwh_yr"].iloc[0])
    assert 150 < cav < 250
    assert 5000 < tnk < 6000
    assert tnk / cav > 25.0


def test_build_case_applies_overrides_and_h2_load():
    case = HydrogenCase("c", "industry", 0.1, capex_factor=0.5, efficiency=0.72, store_type="tank", h2_demand_twh=25.0)
    n_ref = build_case(Config(hydrogen=True, **BASE), HydrogenCase("r", "ref"))
    n = build_case(Config(hydrogen=True, **BASE), case)
    assert n.links.at["electrolysis", "capital_cost"] == pytest.approx(0.5 * n_ref.links.at["electrolysis", "capital_cost"])
    assert n.links.at["electrolysis", "efficiency"] == pytest.approx(0.72)
    assert n.stores.at["H2 store", "capital_cost"] > 20 * n_ref.stores.at["H2 store", "capital_cost"]
    assert "H2 industry" in n.loads.index
    w = n.snapshot_weightings.generators
    assert float((n.loads_t.p_set["H2 industry"] * w).sum() / 1e6) == pytest.approx(25.0, rel=1e-6)


def test_unknown_store_type_raises():
    with pytest.raises(ValueError, match="store_type"):
        build_case(Config(hydrogen=True, **BASE), HydrogenCase("bad", "store_type", store_type="pipeline"))


def test_default_cases_unique_names():
    cases = default_cases()
    names = [c.name for c in cases]
    assert len(names) == len(set(names))
    assert len(cases) == 14


def test_electrolyser_capex_and_efficiency_monotonicity():
    e0 = emissions_mt(run(Config(hydrogen=True, **BASE), threads=2))
    cap = 0.05 * e0
    c_lo = solve_case(Config(hydrogen=True, co2_cap_mt=cap, **BASE),
                      HydrogenCase("lo", "capex", 0.05, capex_factor=0.5), threads=2)
    c_hi = solve_case(Config(hydrogen=True, co2_cap_mt=cap, **BASE),
                      HydrogenCase("hi", "capex", 0.05, capex_factor=1.5), threads=2)
    assert c_lo.objective <= c_hi.objective + 1e-3

    e_lo = solve_case(Config(hydrogen=True, co2_cap_mt=cap, **BASE),
                      HydrogenCase("elo", "efficiency", 0.05, efficiency=0.55), threads=2)
    e_hi = solve_case(Config(hydrogen=True, co2_cap_mt=cap, **BASE),
                      HydrogenCase("ehi", "efficiency", 0.05, efficiency=0.75), threads=2)
    assert e_hi.objective <= e_lo.objective + 1e-3


def test_tank_costs_at_least_as_much_as_cavern():
    e0 = emissions_mt(run(Config(hydrogen=True, **BASE), threads=2))
    cap = 0.1 * e0
    cav = solve_case(Config(hydrogen=True, co2_cap_mt=cap, **BASE),
                     HydrogenCase("cav", "store_type", 0.1, store_type="cavern", h2_demand_twh=20.0), threads=2)
    tnk = solve_case(Config(hydrogen=True, co2_cap_mt=cap, **BASE),
                     HydrogenCase("tnk", "store_type", 0.1, store_type="tank", h2_demand_twh=20.0), threads=2)
    assert tnk.objective >= cav.objective - 1e-3


def test_industrial_h2_demand_balance_and_settlement():
    e0 = emissions_mt(run(Config(hydrogen=True, **BASE), threads=2))
    cap = 0.1 * e0
    case = HydrogenCase("ind", "industry", 0.1, store_type="cavern", h2_demand_twh=20.0)
    n = solve_case(Config(hydrogen=True, co2_cap_mt=cap, **BASE), case, threads=2)
    s = summarise_case(n, case)
    # H2 produced must cover industrial H2 demand + fuel cell H2 input (cyclic store)
    assert s["h2_produced_twh"] == pytest.approx(20.0 + s["h2_to_fuel_cell_twh"], rel=1e-4)
    # Settlement identity: electricity payments + H2 payments == total system cost + CO2 rent
    assert s["load_payments_bn_eur"] + s["h2_payments_bn_eur"] == pytest.approx(
        s["objective_bn_eur"] + s["co2_rent_bn_eur"], rel=1e-4
    )
    assert s["h2_price_eur_per_kg"] == pytest.approx(s["h2_price_mean_eur_per_mwh"] * H2_LHV_MWH_PER_KG)
    assert s["h2_price_eur_per_kg"] > 0


def test_hydrogen_sweep_tables_and_plot(tmp_path):
    mini = [
        HydrogenCase("ref", "ref", 0.1, 1.0, None, "cavern", 0.0),
        HydrogenCase("capex_050", "capex", 0.1, 0.5, None, "cavern", 0.0),
        HydrogenCase("eff_075", "efficiency", 0.1, 1.0, 0.75, "cavern", 0.0),
        HydrogenCase("store_tank_cap010", "store_type", 0.1, 1.0, None, "tank", 0.0),
        HydrogenCase("ind_020", "industry", 0.1, 1.0, None, "cavern", 20.0),
    ]
    df = hydrogen_sweep(tmp_path, cases=mini, threads=2, max_hours=BASE["max_hours"], step_hours=BASE["step_hours"])
    assert len(df) == 5
    # Re-running skips already checkpointed rows
    df2 = hydrogen_sweep(tmp_path, cases=mini, threads=2, max_hours=BASE["max_hours"], step_hours=BASE["step_hours"])
    assert len(df2) == 5

    comp = store_comparison_table(df)
    assert len(comp) == 1
    assert comp["tank_penalty_bn_eur"].iloc[0] >= -1e-6

    ind = industry_demand_table(df)
    assert len(ind) == 2
    assert ind.loc[ind["h2_demand_twh"] == 20.0, "incremental_cost_bn_eur"].iloc[0] > 0

    fig_path = tmp_path / "hydrogen_sensitivity.png"
    plot_hydrogen(df, fig_path)
    assert fig_path.exists() and fig_path.stat().st_size > 10_000
