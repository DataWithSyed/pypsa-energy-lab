import numpy as np
import pandas as pd
import pytest

from pypsalab.costs import annuity, load_costs
from pypsalab.discount_rate import (annualised_cost_table, capital_cost_ratio, decarbonisation_table, mix_table,
                                    run_name, sensitivity_slopes, wacc_sweep)


def test_names_and_annuity_math():
    assert run_name("unc", 0.07) == "unc_r070"
    assert run_name("cap010", 0.03) == "cap010_r030"
    assert capital_cost_ratio(0.07, 25) == pytest.approx(1.0)
    # annuity is increasing in the rate, and long-lived assets are more rate-sensitive
    a = [annuity(r, 30) for r in (0.0, 0.03, 0.05, 0.07, 0.10, 0.12)]
    assert all(np.diff(a) > 0)
    assert annuity(0.07, 25) == pytest.approx(0.0858105, rel=1e-5)
    assert capital_cost_ratio(0.12, 100) > capital_cost_ratio(0.12, 30) > capital_cost_ratio(0.12, 10)


def test_cost_table_baseline_and_monotonic():
    tab = annualised_cost_table()
    base = tab[np.isclose(tab["discount_rate"], 0.07)]
    assert np.allclose(base["ratio_to_7pct"], 1.0)
    for _, g in tab.groupby("technology"):
        assert g.sort_values("discount_rate")["capital_cost"].is_monotonic_increasing
    c7 = load_costs()
    assert c7.at["onwind", "capital_cost"] == pytest.approx(load_costs(0.07).at["onwind", "capital_cost"])
    # fuel and VOM do not depend on the rate
    assert load_costs(0.12).at["gas", "fuel"] == c7.at["gas", "fuel"]


def test_slopes_and_tables_on_synthetic_rows():
    df = pd.DataFrame({"regime": ["unc"] * 3 + ["cap040"] * 3, "discount_rate": [0.03, 0.07, 0.12] * 2,
                       "system_cost_eur_per_mwh": [60, 68, 78, 70, 80, 93], "objective_bn_eur": [30, 34, 39, 35, 40, 46.5],
                       "co2_mt": [100, 90, 85, 36, 36, 36], "co2_shadow_eur_per_t": [0, 0, 0, 200, 280, 380]})
    s = sensitivity_slopes(df).set_index("regime")
    assert s.loc["unc", "slope_eur_per_mwh_per_pp"] == pytest.approx(np.polyfit([3, 7, 12], [60, 68, 78], 1)[0])
    assert s.loc["cap040", "delta_eur_per_mwh"] == pytest.approx(23)
    dec = decarbonisation_table(df)
    assert len(dec) == 3 and (dec["decarb_premium_eur_per_mwh"] > 0).all()
    assert dec.iloc[0]["avg_abatement_eur_per_t"] == pytest.approx(5e9 / 64e6)
    assert len(mix_table(df)) == 6


def test_rate_shifts_cost_and_checkpoints(tmp_path):
    kw = dict(rates=[0.03, 0.12], regimes=["unc", "cap040"], step_hours=3, max_hours=24 * 30, threads=2)
    df = wacc_sweep(tmp_path, **kw)
    assert len(df) == 4
    for reg in ("unc", "cap040"):
        g = df[df["regime"] == reg].set_index("discount_rate")
        assert g.loc[0.12, "system_cost_eur_per_mwh"] > g.loc[0.03, "system_cost_eur_per_mwh"]
    dec = decarbonisation_table(df)
    assert len(dec) == 2
    assert (dec["decarb_premium_eur_per_mwh"] >= -1e-6).all()
    assert len(wacc_sweep(tmp_path, **kw)) == 4
