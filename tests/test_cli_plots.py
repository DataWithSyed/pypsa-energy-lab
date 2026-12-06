import numpy as np
import pandas as pd
import pytest

from pypsalab import cli, plots


def test_cli_help_exits_cleanly():
    with pytest.raises(SystemExit) as e:
        cli.main(["run", "--help"])
    assert e.value.code == 0


def _fake_sweep():
    rows = []
    for s in ("gas_only", "battery", "battery_h2"):
        for frac, g in ((None, 330.0), (0.2, 70.0), (0.0, 0.0)):
            rows.append(dict(storage=s, cap_fraction=frac, co2_g_per_kwh=g, system_cost_eur_per_mwh=60 + (330 - g) / 10,
                             co2_shadow_eur_per_t=(330 - g), cap_gw_battery=1.0, cap_gwh_battery=4.0,
                             cap_gwh_h2_store=10.0, **{f"cap_gw_{t}": 10.0 for t in ("onwind", "offwind", "solar", "CCGT", "OCGT")},
                             **{f"value_factor_{t}": 0.8 for t in ("onwind", "offwind", "solar")}))
    return pd.DataFrame(rows)


def test_figures_are_written(tmp_path):
    df = _fake_sweep()
    plots.fig_cost_curve(df, tmp_path)
    plots.fig_capacity(df, tmp_path)
    plots.fig_storage(df, tmp_path)
    plots.fig_market_value(df, tmp_path)
    for f in ("cost_vs_co2", "capacity_vs_co2", "storage_sizing", "value_factor"):
        assert (tmp_path / f"{f}.png").stat().st_size > 5_000
