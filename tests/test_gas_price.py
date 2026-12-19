import pytest

from pypsalab.gas_price import cap_levels, decarbonisation_table, gas_sweep, reference_gas_price, run_name


def test_names_reference_and_caps():
    assert run_name("unc", 28.42) == "unc_gas02842"
    assert run_name("cap010", 14) == "cap010_gas01400"
    assert reference_gas_price() == pytest.approx(28.4158, abs=1e-3)
    lv = cap_levels("results")
    assert lv[0.1] < lv[0.4]


def test_gas_price_shifts_cost_and_checkpoints(tmp_path):
    kw = dict(prices=[14.0, 60.0], regimes=["unc", "cap040"], step_hours=3, max_hours=24 * 30, threads=2)
    df = gas_sweep(tmp_path, **kw)
    assert len(df) == 4
    unc = df[df["regime"] == "unc"].set_index("gas_price_eur_per_mwh_th")
    assert unc.loc[60.0, "system_cost_eur_per_mwh"] > unc.loc[14.0, "system_cost_eur_per_mwh"]
    assert unc.loc[60.0, "co2_mt"] <= unc.loc[14.0, "co2_mt"] + 1e-6
    dec = decarbonisation_table(df)
    assert len(dec) == 2
    assert (dec["decarb_premium_eur_per_mwh"] >= -1e-6).all()
    assert len(gas_sweep(tmp_path, **kw)) == 4
