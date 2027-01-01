"""Tests for renewable market values and prescribed penetration sweeps."""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from pypsalab import market_value as M
from pypsalab import cli
from pypsalab.model import Config, solve

ROOT = Path(__file__).resolve().parents[1]
# Use a full-year coarse model so winter and summer solar are both represented.
CFG = Config(step_hours=12)


def test_default_cases_unique():
    cases = M.default_cases()
    assert len(cases) == len({c.name for c in cases}) == 36
    assert {c.portfolio for c in cases} == {"solar", "onwind", "mixed"}


@pytest.mark.parametrize("portfolio", ["solar", "onwind", "mixed"])
def test_capacity_matches_requested_energy(portfolio):
    n = M.build_market_network(CFG, M.MarketCase(portfolio, 0.6, True))
    w = n.snapshot_weightings.generators.to_numpy()
    demand = np.dot(n.loads_t.p_set["demand"], w)
    assert "offwind" not in n.generators.index
    for g in ("solar", "onwind"):
        cap = n.generators.at[g, "p_nom_min"]
        assert cap == n.generators.at[g, "p_nom_max"]
        expected = 0.6 * demand * M.PORTFOLIOS[portfolio].get(g, 0)
        assert np.dot(n.generators_t.p_max_pu[g], w) * cap == pytest.approx(expected, abs=1e-5)


@pytest.mark.parametrize("case", [
    M.MarketCase("offwind", 0.2),
    M.MarketCase("solar", -0.1),
    M.MarketCase("solar", float("nan")),
    M.MarketCase("solar", float("inf")),
])
def test_invalid_cases(case):
    with pytest.raises(ValueError):
        M.build_market_network(CFG, case)


def test_invalid_config():
    with pytest.raises(ValueError):
        M.build_market_network(Config(step_hours=5), M.MarketCase("solar", 0.2))
    with pytest.raises(ValueError):
        M.build_market_network(Config(co2_cap_mt=10), M.MarketCase("solar", 0.2))


def test_weighted_profile_metrics():
    case = M.MarketCase("solar", 0.0, False)
    n = M.build_market_network(Config(step_hours=6, max_hours=48), case)
    solve(n, threads=1)
    row = M.market_metrics(n, case)
    assert row["price_mean"] > 0
    assert np.isnan(row["portfolio_capture_price"])
    assert np.isnan(row["portfolio_cost_recovery"])
    price = n.buses_t.marginal_price["DE"].to_numpy()
    cf = n.generators_t.p_max_pu["onwind"].to_numpy()
    assert row["onwind_profile_factor"] == pytest.approx(np.dot(price, cf) / cf.sum() / price.mean())
    assert row["load_payments_bn"] == pytest.approx(row["system_cost_bn"], rel=1e-5)


@pytest.fixture(scope="module")
def swept(tmp_path_factory):
    out = tmp_path_factory.mktemp("market")
    cases = [M.MarketCase(p, 0, b) for p in ("solar", "onwind") for b in (False, True)]
    cases += [M.MarketCase("mixed", 0.8, False), M.MarketCase("mixed", 0.8, True)]
    calls = []
    original = M.run_case

    def counted(*args, **kwargs):
        calls.append(args[1])
        return original(*args, **kwargs)

    M.run_case = counted
    try:
        df = M.market_sweep(out, CFG, cases, threads=1)
    finally:
        M.run_case = original
    return out, df, cases, calls


def test_sweep_reuses_zero_cases(swept):
    _, df, _, calls = swept
    assert len(df) == 6
    assert len(calls) == 4
    mixless = df[df.level == 0]
    assert mixless.available_twh.eq(0).all()


def test_accounting_balance_and_battery(swept):
    _, df, _, _ = swept
    np.testing.assert_allclose(df.accounted_cost_bn, df.system_cost_bn, rtol=1e-6)
    assert df.max_balance_mw.max() < 1e-3
    for b in (False, True):
        r = df[(df.portfolio == "mixed") & (df.battery == b)].iloc[0]
        assert r.available_twh == pytest.approx(0.8 * r.load_twh)
        assert 0 <= r.curtailment_share <= 1
        assert r.renewable_twh == pytest.approx(r.available_twh * (1 - r.curtailment_share))
        assert r.portfolio_value_factor == pytest.approx(r.portfolio_capture_price / r.price_mean)
    mixed = df[df.portfolio == "mixed"].set_index("battery")
    assert mixed.loc[True, "system_cost_bn"] <= mixed.loc[False, "system_cost_bn"] + 1e-6
    assert mixed.loc[False, "battery_gwh"] == 0


def test_marginal_difference(swept):
    _, df, _, _ = swept
    cases = df[(df.portfolio == "solar") & (~df.battery)].copy()
    assert cases.avoided_cost_eur_per_available_mwh.isna().all()
    a = df[(df.portfolio == "solar") & (~df.battery)].iloc[0].copy()
    b = df[(df.portfolio == "mixed") & (~df.battery)].iloc[0].copy()
    a["portfolio"] = b["portfolio"] = "mixed"
    out = M.add_marginals(pd.DataFrame([b, a]).sort_index())
    i = out.index[out.level > 0][0]
    de = (b.available_twh - a.available_twh) * 1e6
    assert out.at[i, "net_saving_eur_per_available_mwh"] == pytest.approx(
        (a.system_cost_bn - b.system_cost_bn) * 1e9 / de)
    assert out.at[i, "avoided_cost_eur_per_available_mwh"] == pytest.approx(
        ((a.system_cost_bn - a.renewable_cost_bn) - (b.system_cost_bn - b.renewable_cost_bn)) * 1e9 / de)


def test_resume_and_configuration_guard(swept, monkeypatch):
    out, df, cases, _ = swept

    def fail(*args, **kwargs):
        raise AssertionError("should not solve again")

    monkeypatch.setattr(M, "run_case", fail)
    resumed = M.market_sweep(out, CFG, cases, threads=1)
    np.testing.assert_allclose(resumed.system_cost_bn, df.system_cost_bn)
    with pytest.raises(ValueError, match="different settings"):
        M.market_sweep(out, Config(step_hours=12, co2_price=50), cases, threads=1)


def test_plot(swept, tmp_path):
    _, df, _, _ = swept
    p = tmp_path / "fig" / "market.png"
    M.plot_market(df, p)
    assert p.read_bytes().startswith(b"\x89PNG")


def test_cli(monkeypatch, tmp_path):
    import sys
    seen = {}

    def fake(out, cfg, cases, threads, overwrite):
        seen.update(out=out, cfg=cfg, cases=cases, overwrite=overwrite)
        return pd.DataFrame()

    monkeypatch.setattr(M, "market_sweep", fake)
    monkeypatch.setattr(M, "plot_market", lambda df, path: seen.update(path=path))
    cli.main(["market-value", "--levels", "0,0.5", "--portfolios", "solar",
              "--co2-price", "100", "--out", str(tmp_path), "--figures", str(tmp_path)])
    assert len(seen["cases"]) == 4
    assert seen["cfg"].co2_price == 100
    assert seen["cfg"].step_hours == 1
    assert seen["path"] == tmp_path / "market_value.png"


def test_published_results():
    d = pd.read_csv(ROOT / "results/market_value/market_value.csv")
    c = pd.read_csv(ROOT / "results/market_value_3h/market_value.csv")
    assert len(d) == len(c) == 36
    assert d.step_hours.eq(1).all() and c.step_hours.eq(3).all()
    assert d.max_balance_mw.max() < 1e-3
    np.testing.assert_allclose(d.available_twh, d.level * d.load_twh, atol=1e-7)
    np.testing.assert_allclose(d.accounted_cost_bn, d.system_cost_bn, rtol=1e-6)
