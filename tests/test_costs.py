import numpy as np

from pypsalab.costs import annuity, load_costs, source_table


def test_annuity_known_values():
    assert np.isclose(annuity(0.07, 25), 0.0858, atol=1e-4)
    assert np.isclose(annuity(0.0, 20), 0.05)


def test_capital_cost_formula_and_units():
    c = load_costs(0.07)
    row = c.loc["onwind"]
    expected = (annuity(0.07, row.lifetime) + row.FOM / 100) * row.investment
    assert np.isclose(row.capital_cost, expected)
    assert 1.0e6 < row.investment < 1.8e6  # EUR/MW, i.e. ~1000-1800 EUR/kW


def test_higher_discount_rate_costs_more():
    assert (load_costs(0.10)["capital_cost"] >= load_costs(0.04)["capital_cost"]).all()


def test_gas_parameters():
    c = load_costs()
    assert np.isclose(c.at["gas", "co2"], 0.198, atol=0.005)  # t/MWh_th
    assert 0.5 < c.at["CCGT", "efficiency"] < 0.65
    assert c.at["OCGT", "efficiency"] < c.at["CCGT", "efficiency"]
    assert c.at["OCGT", "capital_cost"] < c.at["CCGT", "capital_cost"]


def test_every_cost_row_has_a_source():
    t = source_table()
    assert t["source"].notna().all()
    assert {"onwind", "offwind", "solar", "battery storage", "electrolysis"} <= set(t.technology)
