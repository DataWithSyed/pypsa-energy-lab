"""v0.9.0: electric vehicles - unmanaged charging, smart charging and V2G (backlog 9)."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from pypsalab import ev as E
from pypsalab.model import Config

BASE = dict(max_hours=24 * 28, step_hours=3, hydrogen=True)


@pytest.fixture(scope="module")
def prof():
    p = E.hourly_profiles(2019)
    return p.join(E.unmanaged_charging(p))


def test_week_profile_and_hourly_profiles(prof):
    wk = E.load_week_profile()
    assert len(wk) == 168 and set(wk["day"]) == set(range(7))
    assert len(prof) == 8760
    assert prof["traffic_share"].sum() == pytest.approx(1.0, rel=1e-9)
    # 15 million cars x 13,602 km x 0.18 kWh/km = 36.73 TWh at the battery
    assert prof["driving_mw"].sum() / 1e6 == pytest.approx(36.7254, abs=1e-3)
    assert prof["availability"].max() == pytest.approx(E.AVAIL_MAX)
    assert 0.5 < prof["availability"].min() < E.AVAIL_MEAN
    # weekday traffic peaks in the morning / afternoon, weekend mornings are quieter
    loc = prof.index.tz_localize("UTC").tz_convert("Europe/Berlin")
    by = prof.groupby([loc.day_of_week < 5, loc.hour])["traffic_share"].mean()
    assert by[(True, 3)] < by[(True, 8)] and by[(False, 8)] < by[(True, 8)]
    # DSM hour is 07:00 local on every day (DST-aware)
    assert prof["dsm_hour"].sum() == 365
    assert set(loc.hour[prof["dsm_hour"].to_numpy(bool)]) == {7}


def test_unmanaged_charging_energy_balance_and_evening_peak(prof):
    grid = prof["unmanaged_grid_mw"].sum()
    drive = prof["driving_mw"].sum()
    assert grid * E.EFF == pytest.approx(drive, rel=1e-6)
    assert (prof["unmanaged_soc_mean"] >= 0).all() and (prof["unmanaged_soc_mean"] <= 1 + 1e-9).all()
    loc = prof.index.tz_localize("UTC").tz_convert("Europe/Berlin")
    hourly = prof["unmanaged_grid_mw"].groupby(loc.hour).mean()
    assert hourly.idxmax() in (18, 19, 20)
    evening = prof.loc[np.isin(loc.hour, [17, 18, 19, 20]), "unmanaged_grid_mw"].sum() / grid
    assert evening > 0.4  # 17-20 local; hours 21-23 also carry unmanaged charging


def test_default_cases():
    cases = E.default_cases()
    names = [c.name for c in cases]
    assert names[0] == "noev_unc" and len(names) == len(set(names)) == 16
    assert "v2g_fleet30m_cap020" in names


def test_network_structure_and_caps(prof):
    cfg = Config(**BASE)
    n = E.build_ev_network(cfg, E.EVCase("s", "smart"), prof)
    assert "EV charger all" in n.links.index and "EV V2G all" not in n.links.index
    assert n.links.at["EV charger all", "p_nom"] == pytest.approx(15e6 * 11 / 1e3)
    assert n.stores.at["EV battery all", "e_nom"] == pytest.approx(15e6 * 50 / 1e3)
    assert n.links_t.p_max_pu["EV charger all"].max() <= E.AVAIL_MAX + 1e-9
    v = E.build_ev_network(cfg, E.EVCase("v", "v2g"), prof)
    assert "EV V2G all" in v.links.index
    # same inverter convention as the stationary battery: discharge-side rating = charger rating x efficiency
    assert v.links.at["EV V2G all", "p_nom"] == pytest.approx(v.links.at["EV charger all", "p_nom"] * E.EFF)
    m = E.build_ev_network(cfg, E.EVCase("m", "mix", smart_share=0.5), prof)
    assert m.stores.at["EV battery smart", "e_nom"] == pytest.approx(0.5 * 15e6 * 50 / 1e3)
    assert "EV unmanaged charging unmanaged" in m.loads.index
    # CO2 cap is applied to EV cases and to the no-EV reference cases
    for case in (E.EVCase("c", "none", cap_fraction=0.5), E.EVCase("c", "v2g", cap_fraction=0.5)):
        c = E.build_ev_network(cfg, case, prof, cap_mt=40.0)
        assert c.global_constraints.at["co2_limit", "constant"] == pytest.approx(40e6)
    u = E.build_ev_network(cfg, E.EVCase("u", "none"), prof)
    assert "EV battery" not in u.buses.index and u.global_constraints.empty


def _solve(case, prof, cap_mt=None):
    cfg = Config(**BASE)
    n = E.build_ev_network(cfg, case, prof, cap_mt=cap_mt)
    E.solve_ev(n)
    n.cfg = cfg
    return n


@pytest.fixture(scope="module")
def solved(prof):
    return {m: _solve(E.EVCase(m, m), prof) for m in ("none", "unmanaged", "smart", "v2g")}


def test_energy_balance_dsm_and_modes(solved):
    rows = {k: E.summarise_ev(n) for k, n in solved.items()}
    for m in ("unmanaged", "smart", "v2g"):
        r = rows[m]
        assert r["ev_driving_twh"] == pytest.approx(36.7254, rel=1e-3)
        assert r["ev_grid_charging_twh"] - r["ev_v2g_to_grid_twh"] - r["ev_driving_twh"] == pytest.approx(
            r["ev_charging_losses_twh"], abs=1e-6)
        assert r["ev_charging_losses_twh"] > 0
        assert r["unserved_twh"] < 0.5
    assert rows["smart"]["ev_v2g_to_grid_twh"] == 0
    assert rows["v2g"]["ev_v2g_to_grid_twh"] >= 0
    # smart charging and V2G cannot cost more than the fixed unmanaged profile
    assert rows["smart"]["objective_bn_eur"] <= rows["unmanaged"]["objective_bn_eur"] + 1e-6
    assert rows["v2g"]["objective_bn_eur"] <= rows["smart"]["objective_bn_eur"] + 1e-6
    # unmanaged charging is concentrated in the evening; smart charging shifts it
    assert rows["unmanaged"]["ev_evening_share_of_grid_charging"] > 0.4
    assert rows["smart"]["ev_evening_share_of_grid_charging"] < rows["unmanaged"]["ev_evening_share_of_grid_charging"]
    # minimum SoC of 0.75 at 07:00 local time for optimised charging
    for m in ("smart", "v2g"):
        n = solved[m]
        soc = n.stores_t.e["EV battery all"] / n.stores.at["EV battery all", "e_nom"]
        loc = n.snapshots.tz_localize("UTC").tz_convert("Europe/Berlin")
        assert soc[loc.hour == 7].min() >= E.DSM_MIN_SOC - 1e-4


def test_cap_binds_for_no_ev_reference(prof):
    ref = E.summarise_ev(_solve(E.EVCase("none", "none"), prof))["co2_mt"]
    n = _solve(E.EVCase("none_cap", "none", cap_fraction=0.5), prof, cap_mt=0.5 * ref)
    assert E.summarise_ev(n)["co2_mt"] == pytest.approx(0.5 * ref, rel=1e-3)


def test_comparison_table_and_plot(tmp_path):
    from pathlib import Path

    res = Path(__file__).resolve().parents[1] / "results" / "ev_sweep.csv"
    if not res.exists():
        pytest.skip("results/ev_sweep.csv not present")
    df = pd.read_csv(res)
    t = E.comparison_table(df).set_index("case")
    assert t.at["noev_unc", "cost_minus_noev_bn_eur"] == pytest.approx(0)
    assert t.at["v2g_fleet30m_cap020", "co2_level"] == "cap020"
    assert t.at["smart_cap020", "cost_minus_unmanaged_bn_eur"] < 0
    out = E.plot_ev(df, tmp_path / "ev.png")
    assert out.stat().st_size > 20000


def test_cli_has_ev():
    from pypsalab.cli import main

    with pytest.raises(SystemExit) as e:
        main(["ev", "--help"])
    assert e.value.code == 0
