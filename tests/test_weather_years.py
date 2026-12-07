import numpy as np
import pandas as pd
import pytest

from pypsalab import weather_years as W
from pypsalab.data import load_hourly
from pypsalab.model import Config, build_network, solve

SMALL = dict(step_hours=3, max_hours=24 * 14)


def test_load_scale_normalises_energy():
    for y in (2015, 2017):
        assert np.isclose(W.load_energy_twh(y) * W.load_scale_to(y), W.load_energy_twh(2019))
    assert W.load_scale_to(2019) == pytest.approx(1.0)


def test_offwind_scale_and_clip():
    s = W.offwind_level_scale(2017)
    assert 0.5 < s < 1.0  # 2017 offshore profile is brighter than 2019
    n = build_network(Config(year=2017, offwind_cf_scale=1.5, **SMALL))
    pmax = n.generators_t.p_max_pu["offwind"]
    assert pmax.max() <= 1.0 + 1e-12 and pmax.min() >= 0.0


def test_scenario_config_absolute_caps():
    c = W.scenario_config("battery_cap020", 2016)
    assert c.co2_cap_mt == pytest.approx(0.2 * W.REF_EMISSIONS_MT)
    assert c.name == "battery_cap020_wy2016" and c.battery and not c.hydrogen
    assert W.scenario_config("battery_h2_cap000", 2015).co2_cap_mt == 0.0
    assert W.scenario_config("battery_unc", 2018).co2_cap_mt is None
    assert W.scenario_config("battery_unc", 2018, offwind_relevel=True).name.endswith("_offrelevel")


@pytest.fixture(scope="module")
def design():
    n = build_network(Config(year=2019, battery=True, **SMALL))
    solve(n, threads=2)
    return n


def test_total_cost_equals_objective_when_extendable(design):
    assert W.total_cost_eur(design) == pytest.approx(float(design.objective), rel=1e-6)


def test_cross_run_fixed_capacities(design):
    caps = W.capacities(design)
    n = W._apply_capacities(build_network(Config(year=2015, battery=True, **SMALL)), caps)
    assert not n.generators.p_nom_extendable.drop("load shedding", errors="ignore").any()
    assert not n.stores.e_nom_extendable.any() and not n.links.p_nom_extendable.any()
    solve(n, threads=2)  # battery ratio constraint must be skipped, not crash
    for g in ("onwind", "solar", "CCGT"):
        assert n.generators.at[g, "p_nom_opt"] == pytest.approx(caps[("generators", g)])
    # operating cost only in the objective; total adds the fixed capex
    assert W.total_cost_eur(n) > float(n.objective)


def test_spread_table():
    df = pd.DataFrame({"scenario": ["a"] * 3, "weather_year": [2017, 2018, 2019],
                       "system_cost_eur_per_mwh": [90.0, 100.0, 110.0]})
    t = W.spread_table(df)
    r = t.iloc[0]
    assert r.ref_2019 == 110 and r.argmin_year == 2017 and r.range_pct_of_mean == pytest.approx(20.0)
