
"""Tests for v0.10.0 demand response: a shiftable share of electricity demand (backlog 10)."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from pypsalab import dr as D
from pypsalab.model import Config

BASE = dict(max_hours=24 * 42, step_hours=3, hydrogen=True)
ROOT = Path(__file__).resolve().parents[1]


def test_window_labels_local_day_and_iso_week():
    snaps = pd.date_range("2019-01-01", periods=24 * 10, freq="h")  # UTC
    day = D.window_labels(snaps, "day")
    # 2019-01-01 00:00 UTC is 01:00 local, so the first local day starts at the first snapshot
    assert day.iloc[0] == "2019-01-01"
    # 23:00 UTC is 00:00 local next day
    assert day.loc[pd.Timestamp("2019-01-01 23:00")] == "2019-01-02"
    assert day.loc[pd.Timestamp("2019-01-01 22:00")] == "2019-01-01"
    wk = D.window_labels(snaps, "week")
    assert wk.iloc[0] == "2019-W01"
    with pytest.raises(ValueError):
        D.window_labels(snaps, "month")


def test_default_cases():
    cases = D.default_cases()
    names = [c.name for c in cases]
    assert names[0] == "dr00_unc" and len(names) == len(set(names)) == 15
    assert {"dr10_week_cap020", "nobatt_dr00_cap020", "nobatt_dr10_cap020"} <= set(names)
    assert all(0.0 <= c.share <= 1.0 for c in cases)


def test_network_structure():
    cfg = Config(**BASE)
    n0 = D.build_dr_network(cfg, D.DRCase("a", 0.0))
    assert D.DR not in n0.generators.index and n0.global_constraints.empty
    n = D.build_dr_network(cfg, D.DRCase("b", 0.10, 0.5), cap_mt=40.0)
    load = n.loads_t.p_set["demand"]
    assert np.allclose(n.generators_t.p_max_pu[D.DR], 0.10 * load)
    assert np.allclose(n.generators_t.p_min_pu[D.DR], -0.10 * load)
    assert n.global_constraints.at["co2_limit", "constant"] == pytest.approx(40e6)
    nb = D.build_dr_network(Config(**{**BASE}), D.DRCase("c", 0.10, battery=False))
    assert "battery charger" not in nb.links.index or not nb.links.at["battery charger", "p_nom_extendable"]


def _solve(case, cap_mt=None):
    cfg = Config(**BASE)
    n = D.build_dr_network(cfg, case, cap_mt=cap_mt)
    D.solve_dr(n)
    n.cfg = cfg
    return n


@pytest.fixture(scope="module")
def solved():
    return {
        "base": _solve(D.DRCase("base", 0.0)),
        "dr10": _solve(D.DRCase("dr10", 0.10)),
        "dr20": _solve(D.DRCase("dr20", 0.20)),
        "week": _solve(D.DRCase("week", 0.10, window="week")),
    }


def test_zero_share_matches_plain_model(solved):
    from pypsalab.model import build_network, solve
    cfg = Config(**BASE, battery=True)
    n = build_network(cfg)
    solve(n)
    n.cfg = cfg
    from pypsalab.metrics import summarise
    assert D.summarise_dr(solved["base"])["objective_bn_eur"] == pytest.approx(summarise(n)["objective_bn_eur"], rel=1e-6)


def test_window_balance_bounds_and_value(solved):
    rows = {k: D.summarise_dr(n) for k, n in solved.items()}
    for k in ("dr10", "dr20", "week"):
        n = solved[k]
        p = n.generators_t.p[D.DR]
        load = n.loads_t.p_set["demand"]
        share = n.dr_case.share
        assert (p <= share * load + 1e-3).all() and (p >= -share * load - 1e-3).all()
        assert rows[k]["dr_window_balance_max_abs_mwh"] < 1e-3
        assert rows[k]["dr_shifted_twh"] > 0
        # free demand response cannot increase system cost
        assert rows[k]["objective_bn_eur"] <= rows["base"]["objective_bn_eur"] + 1e-6
        assert rows[k]["unserved_twh"] < 0.5
    # a larger shiftable share cannot cost more
    assert rows["dr20"]["objective_bn_eur"] <= rows["dr10"]["objective_bn_eur"] + 1e-6
    # a weekly window contains the daily windows, so it cannot cost more than daily shifting
    assert rows["week"]["objective_bn_eur"] <= rows["dr10"]["objective_bn_eur"] + 1e-6
    assert rows["base"]["dr_shifted_twh"] == 0


def test_committed_results_if_present():
    csv = ROOT / "results" / "dr_sweep.csv"
    if not csv.exists():
        pytest.skip("dr_sweep.csv not generated")
    df = pd.read_csv(csv).set_index("name")
    assert set(c.name for c in D.default_cases()) <= set(df.index)
    assert (df["dr_window_balance_max_abs_mwh"] < 1e-2).all()
    for tag in ("unc", "cap050", "cap020"):
        base = df.at[f"dr00_{tag}", "objective_bn_eur"]
        for s in ("05", "10", "20"):
            assert df.at[f"dr{s}_{tag}", "objective_bn_eur"] <= base + 1e-6
    import pypsalab
    assert tuple(int(x) for x in pypsalab.__version__.split(".")) >= (0, 10, 0)
    assert (ROOT / "docs" / "DEMAND_RESPONSE.md").exists()
