import numpy as np
import pandas as pd
import pytest

from pypsalab.bess_sizing import (BessCase, battery_cost_per_kw_yr, cap_levels, run_name, sizing_sweep,
                                   solve_case, summarise_case)
from pypsalab.model import Config


def test_names_and_cost():
    assert run_name(0.4, 0.5) == "cap040_capex050"
    assert run_name(0.2, 1.0, 6) == "cap020_capex100_dur06"
    # cost per kW rises with the factor and with duration
    assert battery_cost_per_kw_yr(0.5, 6) == pytest.approx(0.5 * battery_cost_per_kw_yr(1.0, 6))
    assert battery_cost_per_kw_yr(1.0, 8) > battery_cost_per_kw_yr(1.0, 4)
    lv = cap_levels("results")
    assert lv[0.2] < lv[0.4]


def test_capex_changes_battery_size_and_zero_profit(tmp_path):
    df = sizing_sweep(tmp_path, factors=[0.5, 1.5], caps=[0.4], durations=[4.0], duration_caps=[0.4],
                      step_hours=3, max_hours=24 * 30, threads=2)
    assert len(df) == 3
    cheap = df[np.isclose(df["battery_capex_factor"], 0.5) & df["fixed_duration_h"].isna()].iloc[0]
    dear = df[np.isclose(df["battery_capex_factor"], 1.5) & df["fixed_duration_h"].isna()].iloc[0]
    assert cheap["cap_gwh_battery"] >= dear["cap_gwh_battery"] - 1e-6
    # free-entry LP: arbitrage revenue per kW equals the annualised battery cost per kW (if built)
    for _, r in df[df["fixed_duration_h"].isna()].iterrows():
        if r["cap_gw_battery"] > 1e-3:
            assert r["battery_revenue_minus_cost_eur_per_kw_yr"] == pytest.approx(0.0, abs=1.0)
    fx = df[df["fixed_duration_h"].notna()].iloc[0]
    if fx["cap_gw_battery"] > 1e-3:
        assert fx["battery_hours"] == pytest.approx(4.0, rel=1e-4)
    # checkpoint: rerun does not add rows
    df2 = sizing_sweep(tmp_path, factors=[0.5, 1.5], caps=[0.4], durations=[4.0], duration_caps=[0.4],
                       step_hours=3, max_hours=24 * 30, threads=2)
    assert len(df2) == 3
