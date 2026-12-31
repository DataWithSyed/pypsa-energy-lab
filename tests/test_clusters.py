from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from pypsalab import clusters as C
from pypsalab.data import downsample, load_hourly

ROOT = Path(__file__).resolve().parents[1]


def test_grid_subset_and_ratings():
    ac, lines, _ = C.load_grid()
    assert len(ac) == 737 and len(lines) == 848
    assert (ac.dc == 0).all()
    expected = np.sqrt(3) * lines.voltage_kv * lines.circuits * np.where(lines.voltage_kv == 220, 1.29, 2.58)
    np.testing.assert_allclose(lines.rating_mw, expected)


@pytest.mark.parametrize("k", [1, 5, 10])
def test_clusters_conserve_topology_and_shares(k):
    nodes, corr, ac = C.cluster_grid(k)
    _, lines, _ = C.load_grid()
    assert list(nodes.index) == [f"C{i + 1}" for i in range(k)]
    assert nodes.buses.sum() == len(ac)
    assert nodes.load_share.sum() == pytest.approx(1)
    assert nodes.offshore_share.sum() == pytest.approx(1)
    assert nodes.lat.is_monotonic_decreasing
    cross = lines[lines.bus0.map(ac.cluster) != lines.bus1.map(ac.cluster)]
    assert corr.lines.sum() == len(cross)
    assert corr.rating_mw.sum() == pytest.approx(cross.rating_mw.sum())
    assert len(C.connected_components(list(nodes.index), list(zip(corr.bus0, corr.bus1)))) == 1
    _, _, ac2 = C.cluster_grid(k)
    pd.testing.assert_series_equal(ac.cluster, ac2.cluster)


def test_wind_curve():
    np.testing.assert_allclose(C.wind_curve([0, 3, 12, 20, 25, 30]), [0, 0, 1, 1, 0, 0])
    assert 0 < C.wind_curve([7])[0] < 1


def test_profiles_preserve_national_average():
    nodes, _, ac = C.cluster_grid(5)
    prof = C.regional_profiles(ac, 2019, 3)
    _, _, ac1 = C.cluster_grid(1)
    one = C.regional_profiles(ac1, 2019, 3)
    base = load_hourly(2019)
    for tech in ("onwind", "solar"):
        p = prof[tech]
        assert p.shape == (2920, 5)
        assert p.min().min() >= 0 and p.max().max() <= 1
        np.testing.assert_allclose(p.mul(nodes.load_share, axis=1).sum(axis=1), one[tech]["C1"], atol=1e-10)
        assert p.mul(nodes.load_share, axis=1).sum(axis=1).mean() == pytest.approx(base[f"{tech}_cf"].mean(), abs=1e-8)
    assert prof["onwind"].mean()["C1"] > prof["onwind"].mean()["C5"]


def test_network_inputs_and_city_allocation():
    n = C.build_cluster_network(C.GridCase("x", 5, grid_scale=2), step_hours=3, max_hours=48,
                                co2_cap_mt=20)
    base = downsample(load_hourly(2019), 3).iloc[:16]
    np.testing.assert_allclose(n.loads_t.p_set.sum(axis=1), base.load_mw)
    assert n.generators.loc[n.generators.carrier == "offwind", "p_nom_max"].sum() == pytest.approx(70000)
    np.testing.assert_allclose(n.lines.s_nom, 2 * n.cluster_corridors.rating_mw)
    cities, _, _ = C.cluster_grid(5, load_allocation="cities")
    assert cities.load_share.sum() == pytest.approx(1)
    assert not np.allclose(cities.load_share, n.cluster_nodes.load_share)


@pytest.mark.parametrize("case,kwargs", [
    (C.GridCase("x", 0), {}),
    (C.GridCase("x", 5, "unknown"), {}),
    (C.GridCase("x", 5, grid_scale=-1), {}),
    (C.GridCase("x", 5, profiles="opsd"), {}),
    (C.GridCase("x", 1), {"year": 2018}),
    (C.GridCase("x", 1), {"step_hours": 7}),
])
def test_invalid_inputs(case, kwargs):
    p = dict(step_hours=3, max_hours=24)
    p.update(kwargs)
    with pytest.raises(ValueError):
        C.build_cluster_network(case, **p)


@pytest.fixture(scope="module")
def solved():
    out = {}
    for mode in C.MODES:
        n = C.build_cluster_network(C.GridCase(mode, 5, mode), step_hours=3, max_hours=48, co2_cap_mt=20)
        C.solve_clusters(n)
        out[mode] = n
    return out


def test_solved_networks_balance_and_limits(solved):
    for mode, n in solved.items():
        row, nodes, corr = C.summarise_clusters(n)
        assert row["max_balance_error_mw"] < 1e-3
        assert row["co2_mt"] <= 20 + 1e-4
        for c in nodes.index:
            assert n.links.at[f"battery discharger@{c}", "p_nom_opt"] == pytest.approx(
                n.battery_efficiency * n.links.at[f"battery charger@{c}", "p_nom_opt"], abs=1e-3, rel=1e-5)
        if mode != "copper":
            assert (corr.peak_flow_gw <= corr.limit_gw + corr.added_gw + 1e-5).all()


def test_cost_ordering_between_flow_models(solved):
    cost = {k: n.objective / 1e9 for k, n in solved.items()}
    tol = 1e-4
    assert cost["copper"] <= cost["expand"] + tol
    assert cost["expand"] <= cost["transport"] + tol
    assert cost["transport"] <= cost["lopf"] + tol


def test_linearised_power_flow_cycle_law(solved):
    n = solved["lopf"]
    # Every cycle must have zero voltage-angle drop: verify by reconstructing angles from a spanning tree.
    drop = pd.DataFrame({l: n.lines_t.p0[l] * n.lines.at[l, "x"] for l in n.lines.index})
    angle = {"C1": pd.Series(0.0, index=n.snapshots)}
    while len(angle) < 5:
        for l, r in n.lines.iterrows():
            if r.bus0 in angle and r.bus1 not in angle:
                angle[r.bus1] = angle[r.bus0] - drop[l]
            elif r.bus1 in angle and r.bus0 not in angle:
                angle[r.bus0] = angle[r.bus1] + drop[l]
    for l, r in n.lines.iterrows():
        np.testing.assert_allclose(angle[r.bus0] - angle[r.bus1], drop[l], atol=1e-3)


def test_single_node_opsd_matches_plain_model():
    from pypsalab.model import Config, build_network, solve
    plain = build_network(Config(step_hours=3, max_hours=48, battery=True, hydrogen=True, co2_cap_mt=20))
    solve(plain)
    n = C.build_cluster_network(C.GridCase("x", 1, profiles="opsd"), step_hours=3, max_hours=48, co2_cap_mt=20)
    C.solve_clusters(n)
    assert n.objective == pytest.approx(plain.objective, rel=1e-6)


def test_sweep_requires_reference(tmp_path):
    with pytest.raises(RuntimeError):
        C.cluster_sweep(tmp_path, cases=[C.GridCase("capped", 1, cap_fraction=0.2)])


def test_plotting_and_default_cases(tmp_path, solved):
    cases = C.default_cases()
    assert len(cases) == len(set(c.name for c in cases)) == 16
    assert {c.clusters for c in cases} == {1, 5, 10}
    row, nodes, corr = C.summarise_clusters(solved["lopf"])
    df = pd.DataFrame([row])
    (tmp_path / "clusters").mkdir()
    nodes.to_csv(tmp_path / "clusters" / "lopf_nodes.csv")
    corr.to_csv(tmp_path / "clusters" / "lopf_corridors.csv")
    from pypsalab.cluster_plots import plot_clusters
    path = tmp_path / "plot.png"
    plot_clusters(df, tmp_path, path)
    assert path.stat().st_size > 1000


def test_core_cases():
    cases = C.core_cases()
    names = [c.name for c in cases]
    assert len(names) == len(set(names)) == 5
    assert names[0] == "n01_unc"                      # CO2 reference is solved first
    assert all(c.cap_fraction is None for c in cases)
    assert [c.name for c in C.core_cases(capped=True)][:5] == names
    assert len(C.core_cases(capped=True)) == 10
    assert {c.mode for c in cases} == {"lopf", "copper"}
    assert set(names) <= {c.name for c in C.default_cases()}


def test_cli_clusters_defaults():
    import argparse
    from pypsalab import cli
    seen = {}
    orig = argparse.ArgumentParser.parse_args

    def grab(self, argv=None, namespace=None):
        ns = orig(self, argv, namespace)
        seen.update(vars(ns))
        raise SystemExit(0)

    argparse.ArgumentParser.parse_args = grab
    try:
        with pytest.raises(SystemExit):
            cli.main(["clusters"])
    finally:
        argparse.ArgumentParser.parse_args = orig
    assert seen["step_hours"] == 6 and seen["all"] is False and seen["out"] == "results/clusters_6h"


def test_committed_results_if_present():
    csv = ROOT / "results" / "clusters_6h" / "clusters_sweep.csv"
    if not csv.exists():
        pytest.skip("clusters_sweep.csv not generated")
    df = pd.read_csv(csv).set_index("name")
    assert set(c.name for c in C.core_cases()) == set(df.index)
    assert set(df.termination_condition) == {"optimal"}
    assert set(df.step_hours) == {6}
    assert (df.max_balance_error_mw < 1e-2).all()
    capped = df[df.co2_cap_mt.notna()]
    assert (capped.co2_mt <= capped.co2_cap_mt + 1e-3).all()
    np.testing.assert_allclose(df.load_twh, df.load_twh.iloc[0], rtol=1e-6)
    for tag in ("unc",):
        for k in (5, 10):
            assert df.at[f"n{k:02d}_copper_{tag}", "objective_bn_eur"] <= df.at[f"n{k:02d}_{tag}", "objective_bn_eur"] + 1e-4
    assert (ROOT / "docs" / "CLUSTERS.md").exists()


class _FakeNetwork:
    def __init__(self, result):
        self.result = result
        self.options = None

    def optimize(self, **kwargs):
        self.options = kwargs["solver_options"]
        return self.result


@pytest.mark.parametrize("result", [("warning", "time_limit"), ("error", "infeasible"), ("ok", "unknown")])
def test_non_optimal_solution_is_rejected(result):
    n = _FakeNetwork(result)
    with pytest.raises(RuntimeError, match="not optimal"):
        C.solve_clusters(n, time_limit=30)
    assert n.options["time_limit"] == 30
    assert C.solve_clusters(_FakeNetwork(("ok", "optimal"))) == "optimal"


def test_failed_solve_is_not_saved(tmp_path, monkeypatch):
    def fail(n, **kwargs):
        raise TimeoutError("time limit")
    monkeypatch.setattr(C, "solve_clusters", fail)
    with pytest.raises(TimeoutError):
        C.cluster_sweep(tmp_path, cases=[C.GridCase("x", 1)], weeks=1)
    assert not (tmp_path / "clusters_sweep.csv").exists()
    assert list((tmp_path / "clusters").iterdir()) == []


def test_resume_uses_saved_results_and_rejects_mixed_periods(monkeypatch):
    import shutil, tempfile
    def forbidden(*args, **kwargs):
        raise AssertionError("saved optimal results must not be solved again")
    monkeypatch.setattr(C, "solve_clusters", forbidden)
    src = ROOT / "results" / "clusters_6h" / "clusters_sweep.csv"
    if not src.exists():
        pytest.skip("clusters_sweep.csv not generated")
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        shutil.copy(src, out / "clusters_sweep.csv")
        df = C.cluster_sweep(out, step_hours=6, cases=C.core_cases())
        assert len(df) == 5
        with pytest.raises(ValueError, match="different time resolution"):
            C.cluster_sweep(out, step_hours=3, cases=C.core_cases())
        with pytest.raises(ValueError, match="different periods"):
            C.cluster_sweep(out, step_hours=6, cases=C.core_cases(), weeks=4)
        with pytest.raises(ValueError, match="differs"):
            C.cluster_sweep(out, step_hours=6, cases=[C.GridCase("n01_unc", 5)])


def test_representative_weeks_annualised():
    n = C.build_cluster_network(C.GridCase("x", 5), step_hours=6, weeks=4)
    assert len(n.snapshots) == 4 * 7 * 4
    assert n.snapshot_weightings["generators"].sum() == pytest.approx(8760)
    assert len(set(n.snapshots.normalize())) == 28
    assert n.snapshots.is_monotonic_increasing
