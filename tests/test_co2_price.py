import numpy as np
import pandas as pd
import pytest

from pypsalab.co2_price import (compare_with_caps, cost_excluding_carbon, interpolate_emissions, price_sweep,
                                run_name)


def test_helpers():
    assert run_name("battery", 80) == "battery_co2p0080"
    assert cost_excluding_carbon(1e10, 100.0, 20.0) == pytest.approx(1e10 - 2e9)
    df = pd.DataFrame({"storage": ["battery"] * 3, "co2_price": [0, 100, 200], "co2_mt": [90.0, 50.0, 30.0]})
    assert interpolate_emissions(df, "battery", 150) == pytest.approx(40.0)
    assert np.isnan(interpolate_emissions(df, "battery", 250))
    caps = pd.DataFrame({"storage": ["battery", "battery"], "cap_fraction": [np.nan, 0.5], "co2_cap_mt": [np.nan, 45.0],
                         "co2_shadow_eur_per_t": [0.0, 120.0], "co2_mt": [90.0, 45.0]})
    c = compare_with_caps(df, caps)
    assert len(c) == 1 and c.loc[0, "price_sweep_emissions_mt_at_shadow"] == pytest.approx(46.0)


def test_small_price_sweep_is_monotone(tmp_path):
    # two winter weeks, 2-hour blocks: a few seconds
    df = price_sweep(tmp_path, prices={"battery": [0, 100, 400]}, step_hours=2, max_hours=24 * 14, threads=2)
    g = df.sort_values("co2_price")
    assert (np.diff(g["co2_mt"]) <= 1e-6).all()
    assert (np.diff(g["system_cost_excl_co2_eur_per_mwh"]) >= -1e-6).all()
    # the carbon payment is the gap between the objective and the resource cost
    r = g.iloc[1]
    assert r["objective_bn_eur"] - r["system_cost_excl_co2_bn_eur"] == pytest.approx(r["carbon_payment_bn_eur"], rel=1e-9)
    # checkpointing: a second call does not re-solve
    df2 = price_sweep(tmp_path, prices={"battery": [0, 100, 400]}, step_hours=2, max_hours=24 * 14, threads=2)
    assert len(df2) == 3
