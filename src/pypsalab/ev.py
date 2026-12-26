"""Electric vehicles: unmanaged charging, smart charging and V2G (backlog 9).

Mobility profiles come from public German traffic counts:
*Week-Hourly vehicle activity profiles for Germany based on BASt measurements*, Zenodo
record 16964996 (version 2025-08-13), file ``pkw.csv`` (passenger cars), aggregated by
PyPSA-Eur from permanent automatic counting stations of the Bundesanstalt fuer
Strassenwesen (BASt). Licence CC BY 4.0. The weekly profile (Monday = day 0, local time)
is repeated over every week of 2019 and mapped from Europe/Berlin local time to UTC.

Derived profiles (PyPSA-Eur method, ``build_transport_demand``):
* driving / consumption profile proportional to the passenger-car counts;
* plug-in availability = avail_max - (avail_max - avail_mean) * (count - min) / (mean - min),
  with the PyPSA-Eur defaults avail_max 0.95 and avail_mean 0.8;
* a minimum state of charge of 0.75 at 07:00 local time every day (PyPSA-Eur DSM profile,
  bev_dsm_restriction_value 0.8 shifted by 2 h, as in the PyPSA sector-coupling example).

Fleet assumptions (scenario, labelled): 15 million battery-electric passenger cars, each
driving 13,602 km/yr (KBA, average annual mileage per passenger car, 2019), consuming
0.18 kWh/km at the battery (PyPSA example value), 50 kWh battery, 11 kW charger, 90 %
charging and discharging efficiency (PyPSA-Eur defaults). Vehicle and charger costs are
exogenous and excluded from the objective; only power-system costs are compared.

Charging modes for the share of cars that can plug in:
* unmanaged: every car starts charging at full charger power as soon as it is plugged in
  and stops when its battery is full (a fixed load profile, pre-computed hour by hour);
* smart: charging is optimised within plug-in availability, no feed-back;
* v2g: smart charging plus feed-back from the car battery to the grid while plugged in.
Paper model only; scenario inputs, not a forecast.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from .data import data_dir, downsample, load_hourly
from .metrics import summarise
from .model import Config, _battery_constraint, build_network

MOBILITY_FILE = "mobility/bast_pkw_week_hourly.csv"

N_CARS = 15e6                 # scenario: 15 million BEVs
KM_PER_CAR_YEAR = 13602.0     # KBA 2019 average annual mileage per passenger car
KWH_PER_KM = 0.18             # PyPSA BEV example
BATTERY_KWH = 50.0            # PyPSA-Eur bev_energy 0.05 MWh
CHARGE_KW = 11.0              # PyPSA-Eur bev_charge_rate 0.011 MW
EFF = 0.9                     # PyPSA-Eur bev_charge_efficiency
AVAIL_MAX, AVAIL_MEAN = 0.95, 0.8
DSM_MIN_SOC, DSM_HOUR_LOCAL = 0.75, 7


def load_week_profile() -> pd.DataFrame:
    return pd.read_csv(data_dir() / MOBILITY_FILE, skiprows=2)


def hourly_profiles(year: int = 2019) -> pd.DataFrame:
    """Hourly UTC profiles for the year: traffic share, driving power (MW at battery), availability, dsm flag."""
    idx_utc = pd.date_range(f"{year}-01-01", f"{year}-12-31 23:00", freq="h")
    local = idx_utc.tz_localize("UTC").tz_convert("Europe/Berlin")
    wk = load_week_profile()
    lut = {(int(d), int(h)): float(c) for d, h, c in zip(wk["day"], wk["hour"], wk["count"])}
    counts = np.array([lut[(t.dayofweek, t.hour)] for t in local])
    share = counts / counts.sum() * (len(counts) / 8760.0)  # leap years: keep annual total
    battery_mwh = N_CARS * KM_PER_CAR_YEAR * KWH_PER_KM / 1e3
    driving = share * battery_mwh  # MW averaged over the hour = MWh in the hour
    avail = AVAIL_MAX - (AVAIL_MAX - AVAIL_MEAN) * (counts - counts.min()) / (counts.mean() - counts.min())
    dsm = np.array([t.hour == DSM_HOUR_LOCAL for t in local])
    return pd.DataFrame({"traffic_share": share, "driving_mw": driving, "availability": avail,
                         "dsm_hour": dsm, "local_hour": [t.hour for t in local]}, index=idx_utc)


def unmanaged_charging(prof: pd.DataFrame, soc0: float = 0.8, burn_in_days: int = 14) -> pd.DataFrame:
    """Aggregate unmanaged charging with two pools: cars plugged in and cars driving.

    * The driving pool discharges at the fleet driving demand; its mean SoC cannot fall below 0.
    * When the plugged-in share falls, cars leave with the mean SoC of the plugged pool; when it
      rises, cars arrive with the mean SoC of the driving pool.
    * Plugged-in cars charge at full charger power (11 kW, 90 % efficiency) until full.
    The year is simulated twice in a row after ``burn_in_days`` so the result does not depend on
    the initial SoC; the second pass is returned. Returns grid charging power (MW) and pool SoCs.
    """
    e_car = BATTERY_KWH / 1e3
    p_car = CHARGE_KW / 1e3
    avail = prof["availability"].to_numpy()
    drive = prof["driving_mw"].to_numpy() / N_CARS  # MWh per car in the hour
    n = len(prof)

    def step(state, t):
        (np_, sp), (nd, sd) = state
        a = avail[t]
        if a < np_:
            leave = np_ - a
            nd_new = nd + leave
            sd = (sd * nd + sp * leave) / nd_new if nd_new > 0 else sd
            nd, np_ = nd_new, a
        elif a > np_:
            arrive = min(a - np_, nd)
            sp = (sp * np_ + sd * arrive) / (np_ + arrive)
            np_, nd = np_ + arrive, nd - arrive
        if nd > 1e-12:
            sd = max(sd - drive[t] / (nd * e_car), 0.0)
        charge_soc = min(1.0 - sp, p_car * EFF / e_car) if np_ > 0 else 0.0
        sp += max(charge_soc, 0.0)
        grid = max(charge_soc, 0.0) * np_ * e_car * N_CARS / EFF
        return ((np_, sp), (nd, sd)), grid, sp, sd

    state = ((avail[0], soc0), (1 - avail[0], soc0))
    for t in list(range(n - burn_in_days * 24, n)) + list(range(n)):
        state, *_ = step(state, t)
    grid, spl, sdr, av = [], [], [], []
    for t in range(n):
        state, g, sp, sd = step(state, t)
        grid.append(g)
        spl.append(sp)
        sdr.append(sd)
    spl, sdr, av = np.array(spl), np.array(sdr), avail
    mean = spl * av + sdr * (1 - av)
    return pd.DataFrame({"unmanaged_grid_mw": grid, "unmanaged_soc_plugged": spl,
                         "unmanaged_soc_driving": sdr, "unmanaged_soc_mean": mean}, index=prof.index)


def _block(df: pd.DataFrame, step: int) -> pd.DataFrame:
    if step == 1:
        return df
    n = len(df) // step * step
    g = np.arange(n) // step
    out = df.iloc[:n].groupby(g).agg({"driving_mw": "mean", "availability": "mean", "unmanaged_grid_mw": "mean",
                                      "dsm_hour": "max"})
    out.index = df.index[:n:step]
    return out


@dataclass
class EVCase:
    name: str
    mode: str = "none"            # none | unmanaged | smart | v2g | mix
    smart_share: float = 1.0      # share of cars in the smart / V2G pool (mix)
    cap_fraction: float | None = None
    fleet_million: float = 15.0


def default_cases() -> list[EVCase]:
    cases = [EVCase("noev_unc")]
    for frac in (None, 0.5, 0.2):
        tag = "unc" if frac is None else f"cap{int(frac * 100):03d}"
        if frac is not None:
            cases.append(EVCase(f"noev_{tag}", "none", cap_fraction=frac))
        for mode in ("unmanaged", "smart", "v2g"):
            cases.append(EVCase(f"{mode}_{tag}", mode, cap_fraction=frac))
        cases.append(EVCase(f"mix50v2g_{tag}", "mix", smart_share=0.5, cap_fraction=frac))
    cases.append(EVCase("v2g_fleet30m_cap020", "v2g", cap_fraction=0.2, fleet_million=30.0))
    return cases


def build_ev_network(cfg: Config, case: EVCase, prof: pd.DataFrame, cap_mt: float | None = None):
    cfg = Config(**{**cfg.to_dict(), "battery": True, "hydrogen": True, "co2_cap_mt": None})
    n = build_network(cfg)
    p = _block(prof, cfg.step_hours).reindex(n.snapshots)
    if p.isna().any().any():
        raise ValueError("EV profiles do not align with the power snapshots")
    scale = case.fleet_million * 1e6 / N_CARS
    n.ev_case = case  # type: ignore[attr-defined]
    n.ev_driving_accounting = None  # type: ignore[attr-defined]
    if case.mode == "none":
        _add_cap(n, cap_mt)
        return n
    n.add("Bus", "EV battery", carrier="EV battery")
    n.add("Carrier", "EV battery")

    def add_pool(tag: str, share: float, mode: str):
        if share <= 0:
            return
        drv = p["driving_mw"] * scale * share
        if mode == "unmanaged":
            # fixed grid load; the pre-computed profile already includes charger losses and the
            # battery balance unmanaged_grid * EFF = driving is checked in the summary
            n.add("Load", f"EV unmanaged charging {tag}", bus="DE",
                  p_set=p["unmanaged_grid_mw"] * scale * share)
            n.ev_driving_accounting = drv  # type: ignore[attr-defined]
            return
        n.add("Load", f"EV driving {tag}", bus="EV battery", p_set=drv)
        e_nom = case.fleet_million * 1e6 * share * BATTERY_KWH / 1e3
        p_nom = case.fleet_million * 1e6 * share * CHARGE_KW / 1e3
        emin = pd.Series(np.where(p["dsm_hour"].to_numpy(bool), DSM_MIN_SOC, 0.0), index=n.snapshots)
        n.add("Store", f"EV battery {tag}", bus="EV battery", carrier="EV battery", e_nom=e_nom,
              e_cyclic=True, e_min_pu=emin)
        n.add("Link", f"EV charger {tag}", bus0="DE", bus1="EV battery", carrier="EV battery",
              efficiency=EFF, p_nom=p_nom, p_max_pu=p["availability"])
        if mode == "v2g":
            n.add("Link", f"EV V2G {tag}", bus0="EV battery", bus1="DE", carrier="EV battery",
                  efficiency=EFF, p_nom=p_nom * EFF, p_max_pu=p["availability"])

    if case.mode == "mix":
        add_pool("smart", case.smart_share, "v2g")
        add_pool("unmanaged", 1 - case.smart_share, "unmanaged")
    else:
        add_pool("all", 1.0, case.mode)
    _add_cap(n, cap_mt)
    return n


def _add_cap(n, cap_mt: float | None) -> None:
    if cap_mt is not None:
        n.add("GlobalConstraint", "co2_limit", sense="<=", constant=cap_mt * 1e6,
              type="primary_energy", carrier_attribute="co2_emissions")


def solve_ev(n, threads: int = 4) -> str:
    status, cond = n.optimize(
        solver_name="highs",
        solver_options={"threads": threads, "time_limit": 3600.0, "solver": "ipm", "run_crossover": "on"},
        extra_functionality=_battery_constraint,
        include_objective_constant=False,
    )
    if status != "ok":
        raise RuntimeError(f"optimisation not ok: {status} / {cond}")
    return cond


def _e(n, comp_t, name, sign=1.0):
    w = n.snapshot_weightings.generators
    if name not in comp_t.columns:
        return 0.0
    return float((sign * comp_t[name] * w).sum())


def summarise_ev(n) -> dict:
    row = summarise(n)
    case: EVCase = n.ev_case
    w = n.snapshot_weightings.generators
    row["name"] = case.name
    row["mode"] = case.mode
    row["smart_share"] = case.smart_share if case.mode == "mix" else (0.0 if case.mode in ("none", "unmanaged") else 1.0)
    row["fleet_million"] = case.fleet_million if case.mode != "none" else 0.0
    row["ev_cap_fraction"] = case.cap_fraction
    lt = n.links_t
    charge = discharge = drive = unmanaged = 0.0
    for tag in ("all", "smart", "unmanaged"):
        charge += _e(n, lt.p0, f"EV charger {tag}")
        discharge += _e(n, lt.p1, f"EV V2G {tag}", -1.0)
        if tag == "all" and case.mode == "unmanaged" and getattr(n, "ev_driving_accounting", None) is not None:
            drive += float((n.ev_driving_accounting.reindex(n.snapshots) * w).sum())
        elif tag == "unmanaged" and case.mode == "mix" and getattr(n, "ev_driving_accounting", None) is not None:
            drive += float((n.ev_driving_accounting.reindex(n.snapshots) * w).sum())
        else:
            drive += _e(n, n.loads_t.p_set, f"EV driving {tag}")
        unmanaged += _e(n, n.loads_t.p_set, f"EV unmanaged charging {tag}")
    row["ev_driving_twh"] = drive / 1e6
    row["ev_grid_charging_twh"] = (charge + unmanaged) / 1e6
    row["ev_unmanaged_grid_twh"] = unmanaged / 1e6
    row["ev_v2g_to_grid_twh"] = discharge / 1e6
    row["ev_charging_losses_twh"] = (charge + unmanaged - discharge - drive) / 1e6
    price = n.buses_t.marginal_price["DE"]
    grid_draw = pd.Series(0.0, index=n.snapshots)
    for tag in ("all", "smart", "unmanaged"):
        if f"EV charger {tag}" in lt.p0:
            grid_draw = grid_draw + lt.p0[f"EV charger {tag}"]
        if f"EV unmanaged charging {tag}" in n.loads_t.p_set:
            grid_draw = grid_draw + n.loads_t.p_set[f"EV unmanaged charging {tag}"]
        if f"EV V2G {tag}" in lt.p1:
            grid_draw = grid_draw + lt.p1[f"EV V2G {tag}"]  # negative when feeding back
    row["ev_net_grid_twh"] = float((grid_draw * w).sum()) / 1e6
    row["ev_charging_price_eur_per_mwh"] = (float((price * grid_draw * w).sum() / (grid_draw * w).sum())
                                            if abs(float((grid_draw * w).sum())) > 1.0 else np.nan)
    row["ev_peak_grid_draw_gw"] = float(grid_draw.max()) / 1e3
    local_hour = pd.Series(n.snapshots.tz_localize("UTC").tz_convert("Europe/Berlin").hour, index=n.snapshots)
    evening = local_hour.isin([17, 18, 19, 20])
    row["ev_evening_share_of_grid_charging"] = (float((grid_draw[evening] * w[evening]).sum() / (grid_draw * w).sum())
                                                if grid_draw.sum() > 1 else np.nan)
    row["total_demand_twh"] = row["load_twh"] + row["ev_net_grid_twh"]
    row["cost_eur_per_mwh_total_demand"] = n.objective / (row["total_demand_twh"] * 1e6)
    vre_cap = sum(n.generators.at[g, "p_nom_opt"] for g in ("onwind", "offwind", "solar"))
    curt = 0.0
    for g in ("onwind", "offwind", "solar"):
        curt += float(((n.generators_t.p_max_pu[g] * n.generators.at[g, "p_nom_opt"] - n.generators_t.p[g]) * w).sum())
    row["vre_curtailment_twh"] = curt / 1e6
    row["vre_gw"] = vre_cap / 1e3
    soc = [c for c in n.stores_t.e.columns if c.startswith("EV battery")]
    if soc:
        e = sum(n.stores_t.e[c] / n.stores.at[c, "e_nom"] for c in soc) / len(soc)
        row["ev_soc_min"] = float(e.min())
        row["ev_soc_mean"] = float(e.mean())
    return row


def ev_sweep(out: Path, step_hours: int = 3, year: int = 2019, threads: int = 4,
             cases: list[EVCase] | None = None) -> pd.DataFrame:
    """Run EV cases sequentially, checkpointing each row. Caps are fractions of the no-EV unconstrained CO2."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    csv = out / "ev_sweep.csv"
    done = pd.read_csv(csv) if csv.exists() else pd.DataFrame()
    cases = cases or default_cases()
    prof = hourly_profiles(year)
    prof = prof.join(unmanaged_charging(prof))
    ref = None
    if not done.empty and (done["name"] == "noev_unc").any():
        ref = float(done.loc[done["name"] == "noev_unc", "co2_mt"].iloc[0])
    for case in cases:
        if not done.empty and (done["name"] == case.name).any():
            continue
        if case.cap_fraction is not None and ref is None:
            raise RuntimeError("noev_unc must be solved first to set the CO2 reference")
        cap = None if case.cap_fraction is None else case.cap_fraction * ref
        cfg = Config(year=year, step_hours=step_hours, battery=True, hydrogen=True, name=case.name)
        t0 = time.time()
        n = build_ev_network(cfg, case, prof, cap_mt=cap)
        solve_ev(n, threads=threads)
        n.cfg = cfg  # type: ignore[attr-defined]
        row = summarise_ev(n)
        row["step_hours"] = step_hours
        row["solve_seconds"] = round(time.time() - t0, 1)
        if case.name == "noev_unc":
            ref = row["co2_mt"]
        row["ref_co2_mt"] = ref
        done = pd.concat([done, pd.DataFrame([row])], ignore_index=True)
        done.to_csv(csv, index=False)
        print(f"[{time.strftime('%H:%M:%S')}] {case.name}: cost {row['objective_bn_eur']:.3f} bn EUR, "
              f"CO2 {row['co2_mt']:.2f} Mt, EV grid {row['ev_net_grid_twh']:.2f} TWh, "
              f"V2G {row['ev_v2g_to_grid_twh']:.2f} TWh, {row['solve_seconds']} s", flush=True)
        del n
    return done


CAP_TAGS = (("unc", "no CO2 limit"), ("cap050", "50 % CO2 cap"), ("cap020", "20 % CO2 cap"))
MODES = (("unmanaged", "unmanaged charging"), ("smart", "smart charging"),
         ("v2g", "smart charging + V2G"), ("mix50v2g", "50 % V2G + 50 % unmanaged"))


def comparison_table(df: pd.DataFrame) -> pd.DataFrame:
    """One row per case with cost differences against the no-EV and unmanaged cases of the same CO2 level."""
    t = df.set_index("name")
    rows = []
    for name, r in t.iterrows():
        tag = next(g for g, _ in CAP_TAGS if name.endswith(g))
        base = t.at[f"noev_{tag}", "objective_bn_eur"] if f"noev_{tag}" in t.index else np.nan
        unm = t.at[f"unmanaged_{tag}", "objective_bn_eur"] if f"unmanaged_{tag}" in t.index else np.nan
        rows.append({
            "case": name,
            "mode": r["mode"],
            "co2_level": tag,
            "fleet_million": r["fleet_million"],
            "objective_bn_eur": r["objective_bn_eur"],
            "cost_minus_noev_bn_eur": r["objective_bn_eur"] - base,
            "cost_minus_unmanaged_bn_eur": (r["objective_bn_eur"] - unm) if r["mode"] != "none" else np.nan,
            "co2_mt": r["co2_mt"],
            "co2_shadow_eur_per_t": r["co2_shadow_eur_per_t"],
            "ev_driving_twh": r["ev_driving_twh"],
            "ev_grid_charging_twh": r["ev_grid_charging_twh"],
            "ev_v2g_to_grid_twh": r["ev_v2g_to_grid_twh"],
            "ev_net_grid_twh": r["ev_net_grid_twh"],
            "ev_charging_price_eur_per_mwh": r["ev_charging_price_eur_per_mwh"],
            "ev_peak_grid_draw_gw": r["ev_peak_grid_draw_gw"],
            "ev_evening_share_of_grid_charging": r["ev_evening_share_of_grid_charging"],
            "vre_gw": r["vre_gw"],
            "vre_curtailment_twh": r["vre_curtailment_twh"],
            "battery_gw": r["cap_gw_battery"],
            "battery_gwh": r["cap_gwh_battery"],
            "h2_store_gwh": r["cap_gwh_h2_store"],
            "step_hours": r["step_hours"],
        })
    return pd.DataFrame(rows)


def plot_ev(df: pd.DataFrame, path: Path, prof: pd.DataFrame | None = None) -> Path:
    """Four-panel figure: system cost, cost difference to unmanaged, charging profiles, storage."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    t = comparison_table(df).set_index("case")
    fig, axes = plt.subplots(2, 2, figsize=(14, 9))
    colors = {"noev": "#7f7f7f", "unmanaged": "#d95f02", "smart": "#2f6fb2", "v2g": "#1b9e77",
              "mix50v2g": "#9ecae1"}
    labels = {"noev": "no EVs", **dict(MODES)}

    ax = axes[0, 0]
    series = ["noev", "unmanaged", "smart", "v2g", "mix50v2g"]
    width = 0.16
    for i, m in enumerate(series):
        vals = [t.at[f"{m}_{g}", "objective_bn_eur"] if f"{m}_{g}" in t.index else np.nan for g, _ in CAP_TAGS]
        ax.bar(np.arange(3) + (i - 2) * width, vals, width, label=labels[m], color=colors[m])
    ax.set_xticks(range(3), [g[1] for g in CAP_TAGS])
    ax.set_ylim(t["objective_bn_eur"].min() * 0.9, t["objective_bn_eur"].max() * 1.04)
    ax.set_ylabel("annual system cost [bn EUR/a]")
    ax.set_title("System cost (15 million BEVs, vehicle costs excluded)", loc="left")
    ax.legend(fontsize=8, frameon=False, ncol=2)

    ax = axes[0, 1]
    for i, (m, _) in enumerate(MODES):
        vals = [t.at[f"{m}_{g}", "cost_minus_unmanaged_bn_eur"] for g, _ in CAP_TAGS]
        bars = ax.bar(np.arange(3) + (i - 1.5) * 0.2, vals, 0.2, label=labels[m], color=colors[m])
        ax.bar_label(bars, fmt="%.2f", fontsize=7, padding=1)
    ax.axhline(0, color="k", lw=0.8)
    ax.set_xticks(range(3), [g[1] for g in CAP_TAGS])
    ax.set_ylabel("system cost minus unmanaged charging [bn EUR/a]")
    ax.set_title("Value of smart charging and V2G", loc="left")
    ax.legend(fontsize=8, frameon=False)

    ax = axes[1, 0]
    if prof is None:
        prof = hourly_profiles(2019)
        prof = prof.join(unmanaged_charging(prof))
    loc = prof.index.tz_localize("UTC").tz_convert("Europe/Berlin")
    h = pd.Series(loc.hour, index=prof.index)
    ax.plot(range(24), prof["driving_mw"].groupby(h).mean() / 1e3, "k--", label="driving consumption (battery)")
    ax.plot(range(24), prof["unmanaged_grid_mw"].groupby(h).mean() / 1e3, color=colors["unmanaged"],
            label="unmanaged charging from grid")
    ax2 = ax.twinx()
    ax2.plot(range(24), prof["availability"].groupby(h).mean(), color="#7f7f7f", lw=1, label="plug-in availability")
    ax2.set_ylim(0, 1)
    ax2.set_ylabel("share of cars plugged in")
    ax.set_xlabel("hour of day (Europe/Berlin)")
    ax.set_ylabel("fleet power [GW]")
    ax.set_title("Mobility-derived profiles (BASt counts, annual mean by hour)", loc="left")
    lines = ax.get_lines() + ax2.get_lines()
    ax.legend(lines, [x.get_label() for x in lines], fontsize=8, frameon=False, loc="center left",
              bbox_to_anchor=(0.0, 0.62))

    ax = axes[1, 1]
    names = [n for n in t.index if n.endswith("cap020")]
    x = np.arange(len(names))
    ax.bar(x - 0.2, t.loc[names, "battery_gwh"], 0.4, label="stationary battery energy [GWh]", color="#7570b3")
    ax.set_ylabel("stationary battery energy [GWh]")
    axb = ax.twinx()
    axb.bar(x + 0.2, t.loc[names, "ev_v2g_to_grid_twh"], 0.4, label="V2G feed-back to grid [TWh/a]", color=colors["v2g"])
    axb.set_ylabel("V2G feed-back to grid [TWh/a]")
    axb.set_ylim(0, max(1.0, float(t.loc[names, "ev_v2g_to_grid_twh"].max()) * 1.3))
    ax.set_xticks(x, names, rotation=25, ha="right", fontsize=8)
    ax.set_title("Stationary batteries and V2G at the 20 % CO2 cap", loc="left")
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = axb.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, fontsize=8, frameon=False, loc="upper left")

    for a in axes.flat:
        a.grid(axis="y", color="#e5e5e5", lw=0.6)
        a.set_axisbelow(True)
    step = int(df["step_hours"].iloc[0]) if "step_hours" in df.columns else 1
    res = "hourly" if step == 1 else f"{step}-hourly"
    fig.suptitle(f"Electric vehicles: unmanaged, smart charging and V2G, Germany 2019 ({res}, greenfield, paper model)")
    fig.tight_layout()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return path
