import numpy as np
import pytest

from pypsalab.data import downsample, load_hourly


def test_2019_has_8760_hours_and_no_gaps():
    df = load_hourly(2019)
    assert len(df) == 8760
    assert not df.isna().any().any()
    assert df.index.is_monotonic_increasing and df.index.is_unique


def test_leap_year_2016():
    assert len(load_hourly(2016)) == 8784


def test_capacity_factors_are_in_unit_interval():
    df = load_hourly(2019)
    for c in ("solar_cf", "onwind_cf", "offwind_cf"):
        assert df[c].between(0, 1).all()


def test_plausible_german_load():
    df = load_hourly(2019)
    assert 30_000 < df["load_mw"].min() < df["load_mw"].max() < 85_000
    assert 480 < df["load_mw"].sum() / 1e6 < 520  # TWh, ENTSO-E actual load


def test_plausible_capacity_factors():
    df = load_hourly(2019)
    assert 0.08 < df["solar_cf"].mean() < 0.14
    assert 0.20 < df["onwind_cf"].mean() < 0.32
    assert 0.40 < df["offwind_cf"].mean() < 0.65
    assert df["solar_cf"].iloc[[0, 1, 2, 3]].max() < 0.01  # no sun at 00-03 UTC on 1 Jan


def test_unknown_year_raises():
    with pytest.raises(ValueError):
        load_hourly(1999)


def test_downsample_preserves_mean():
    df = load_hourly(2019)
    d = downsample(df, 4)
    assert len(d) == 8760 // 4
    assert np.isclose(d["load_mw"].mean(), df["load_mw"].mean())
    assert downsample(df, 1) is df
