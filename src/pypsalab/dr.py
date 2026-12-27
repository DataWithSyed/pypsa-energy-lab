"""Demand response: a shiftable share of electricity demand (backlog 10).

A share SHARE of the German load in every snapshot can be moved in time,
but only within the same shifting window (default: the calendar day in
Europe/Berlin local time), and the energy moved within a window must be
returned within that window (lossless shifting, no load shedding by DR).

Formulation: one generator "demand response" whose dispatch p_dr is positive
when demand is reduced and negative when deferred demand is consumed.
Bounds per snapshot: -share * load_t <= p_dr_t <= share * load_t, so the
shiftable part of demand stays between 0 and twice its baseline. For every
window, sum_t w_t * p_dr_t = 0.

Assumptions (labelled): the shiftable share, the window length and zero
cost of enabling demand response are scenario assumptions, not measured
values. DR is treated as free, so results are an upper bound on its value
to the power system. Paper model only.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

from .metrics import summarise
from .model import Config, _battery_constraint, build_network

DR = "demand response"


@dataclass
class DRCase:
    name: str
    share: float = 0.0                 # shiftable share of load (0..1)
    cap_fraction: float | None = None  # CO2 cap as fraction of the no-DR unconstrained CO2
    battery: bool = True
    window: str = "day"                # "day" (local calendar day) or "week"


def window_labels(snapshots: pd.DatetimeIndex, window: str = "day") -> pd.Series:
    local = snapshots.tz_localize("UTC").tz_convert("Europe/Berlin")
    if window == "day":
        lab = list(local.strftime("%Y-%m-%d"))
    elif window == "week":
        iso = local.isocalendar()
        lab = [f"{y}-W{w:02d}" for y, w in zip(iso["year"], iso["week"])]
    else:
        raise ValueError(f"unknown window {window!r}")
    return pd.Series(lab, index=snapshots)


def build_dr_network(cfg: Config, case: DRCase, cap_mt: float | None = None):
    cfg = Config(**{**cfg.to_dict(), "battery": case.battery, "hydrogen": True, "co2_cap_mt": None})
    n = build_network(cfg)
    n.dr_case = case  # type: ignore[attr-defined]
    if case.share > 0:
        load = n.loads_t.p_set["demand"]
        n.add("Carrier", DR)
        n.add("Generator", DR, bus="DE", carrier=DR, p_nom=1.0,
              p_max_pu=case.share * load, p_min_pu=-case.share * load)
    if cap_mt is not None:
        n.add("GlobalConstraint", "co2_limit", sense="<=", constant=cap_mt * 1e6,
              type="primary_energy", carrier_attribute="co2_emissions")
    return n


def _dr_constraints(n, sns) -> None:
    _battery_constraint(n, sns)
    if DR not in n.generators.index:
        return
    case: DRCase = n.dr_case
    m = n.model
    p = m["Generator-p"].sel(name=DR)
    w = n.snapshot_weightings.generators.reindex(n.snapshots)
    lab = window_labels(n.snapshots, case.window)
    groups = pd.Series(list(n.snapshots), index=n.snapshots).groupby(lab.to_numpy())
    for key, idx in groups:
        snaps = list(idx)
        sel = p.sel(snapshot=snaps)
        expr = (sel * w.loc[snaps].to_numpy()).sum("snapshot")
        m.add_constraints(expr == 0, name=f"dr_window_balance_{key}")


def solve_dr(n, threads: int = 4) -> str:
    status, cond = n.optimize(
        solver_name="highs",
        solver_options={"threads": threads, "time_limit": 3600.0, "solver": "ipm", "run_crossover": "on"},
        extra_functionality=_dr_constraints,
        include_objective_constant=False,
    )
    if status != "ok":
        raise RuntimeError(f"optimisation not ok: {status} / {cond}")
    return cond


def summarise_dr(n) -> dict:
    row = summarise(n)
    case: DRCase = n.dr_case
    w = n.snapshot_weightings.generators
    row["name"] = case.name
    row["dr_share"] = case.share
    row["dr_window"] = case.window
    row["dr_cap_fraction"] = case.cap_fraction
    load = n.loads_t.p_set["demand"]
    p = n.generators_t.p[DR] if DR in n.generators.index else pd.Series(0.0, index=n.snapshots)
    row["dr_shifted_twh"] = float((p.clip(lower=0) * w).sum()) / 1e6
    net = load - p
    row["peak_load_gw"] = float(load.max()) / 1e3
    row["peak_net_load_gw"] = float(net.max()) / 1e3
    row["dr_max_reduction_gw"] = float(p.max()) / 1e3
    row["dr_max_increase_gw"] = float(-p.min()) / 1e3
    curt = 0.0
    for g in ("onwind", "offwind", "solar"):
        curt += float(((n.generators_t.p_max_pu[g] * n.generators.at[g, "p_nom_opt"] - n.generators_t.p[g]) * w).sum())
    row["vre_curtailment_twh"] = curt / 1e6
    row["vre_gw"] = sum(n.generators.at[g, "p_nom_opt"] for g in ("onwind", "offwind", "solar")) / 1e3
    if DR in n.generators.index:
        lab = window_labels(n.snapshots, case.window)
        bal = (p * w).groupby(lab.to_numpy()).sum()
        row["dr_window_balance_max_abs_mwh"] = float(bal.abs().max())
    else:
        row["dr_window_balance_max_abs_mwh"] = 0.0
    return row


CAP_TAGS = (("unc", None), ("cap050", 0.5), ("cap020", 0.2))
SHARES = (0.05, 0.10, 0.20)


def default_cases() -> list[DRCase]:
    cases = []
    for tag, frac in CAP_TAGS:
        cases.append(DRCase(f"dr00_{tag}", 0.0, frac))
        for s in SHARES:
            cases.append(DRCase(f"dr{int(round(s * 100)):02d}_{tag}", s, frac))
    # weekly shifting window and no stationary battery, at the 20 % cap
    cases.append(DRCase("dr10_week_cap020", 0.10, 0.2, window="week"))
    cases.append(DRCase("nobatt_dr00_cap020", 0.0, 0.2, battery=False))
    cases.append(DRCase("nobatt_dr10_cap020", 0.10, 0.2, battery=False))
    return cases


def dr_sweep(out: Path, step_hours: int = 3, year: int = 2019, threads: int = 4,
             cases: list[DRCase] | None = None) -> pd.DataFrame:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    csv = out / "dr_sweep.csv"
    done = pd.read_csv(csv) if csv.exists() else pd.DataFrame()
    cases = cases or default_cases()
    ref = None
    if not done.empty and (done["name"] == "dr00_unc").any():
        ref = float(done.loc[done["name"] == "dr00_unc", "co2_mt"].iloc[0])
    for case in cases:
        if not done.empty and (done["name"] == case.name).any():
            continue
        if case.cap_fraction is not None and ref is None:
            raise RuntimeError("dr00_unc must be solved first to set the CO2 reference")
        cap = None if case.cap_fraction is None else case.cap_fraction * ref
        cfg = Config(year=year, step_hours=step_hours, battery=case.battery, hydrogen=True, name=case.name)
        t0 = time.time()
        n = build_dr_network(cfg, case, cap_mt=cap)
        solve_dr(n, threads=threads)
        n.cfg = cfg  # type: ignore[attr-defined]
        row = summarise_dr(n)
        row["step_hours"] = step_hours
        row["solve_seconds"] = round(time.time() - t0, 1)
        if case.name == "dr00_unc":
            ref = row["co2_mt"]
        row["ref_co2_mt"] = ref
        done = pd.concat([done, pd.DataFrame([row])], ignore_index=True)
        done.to_csv(csv, index=False)
        print(f"[{time.strftime('%H:%M:%S')}] {case.name}: cost {row['objective_bn_eur']:.3f} bn EUR, "
              f"CO2 {row['co2_mt']:.2f} Mt, shifted {row['dr_shifted_twh']:.2f} TWh, "
              f"battery {row.get('cap_gwh_battery', 0.0):.1f} GWh, {row['solve_seconds']} s", flush=True)
        del n
    return done



def comparison_table(df: pd.DataFrame) -> pd.DataFrame:
    """One row per case with the cost difference against the no-DR case of the same CO2 level."""
    t = df.set_index("name")
    rows = []
    for name, r in t.iterrows():
        tag = "cap020" if name.endswith("cap020") else next(g for g, _ in CAP_TAGS if name.endswith(g))
        # compare with the no-DR case of the same CO2 level and the same battery availability
        base_name = "nobatt_dr00_cap020" if name.startswith("nobatt_") else f"dr00_{tag}"
        base = t.at[base_name, "objective_bn_eur"] if base_name in t.index else np.nan
        rows.append({
            "case": name,
            "dr_share": r["dr_share"],
            "dr_window": r["dr_window"],
            "battery": bool(r["battery"]) if "battery" in r else np.nan,
            "co2_level": tag,
            "objective_bn_eur": r["objective_bn_eur"],
            "cost_minus_no_dr_bn_eur": r["objective_bn_eur"] - base,
            "co2_mt": r["co2_mt"],
            "co2_shadow_eur_per_t": r.get("co2_shadow_eur_per_t", np.nan),
            "dr_shifted_twh": r["dr_shifted_twh"],
            "dr_max_reduction_gw": r["dr_max_reduction_gw"],
            "dr_max_increase_gw": r["dr_max_increase_gw"],
            "peak_load_gw": r["peak_load_gw"],
            "peak_net_load_gw": r["peak_net_load_gw"],
            "battery_gw": r.get("cap_gw_battery", np.nan),
            "battery_gwh": r.get("cap_gwh_battery", np.nan),
            "h2_store_gwh": r.get("cap_gwh_h2_store", np.nan),
            "vre_gw": r["vre_gw"],
            "vre_curtailment_twh": r["vre_curtailment_twh"],
            "step_hours": r["step_hours"],
        })
    return pd.DataFrame(rows)


def plot_dr(df: pd.DataFrame, path: Path) -> Path:
    """Three panels: system cost by shiftable share, battery energy, shifted energy and curtailment."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    t = df.set_index("name")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 3, figsize=(17, 5.2))
    shares = [0.0, *SHARES]
    colors = {"unc": "#7f7f7f", "cap050": "#2f6fb2", "cap020": "#1b9e77"}
    names = {"unc": "no CO2 limit", "cap050": "50 % CO2 cap", "cap020": "20 % CO2 cap"}

    ax = axes[0]
    for tag, _ in CAP_TAGS:
        vals = [t.at[f"dr{int(round(s * 100)):02d}_{tag}", "objective_bn_eur"] for s in shares]
        ax.plot([s * 100 for s in shares], vals, "o-", color=colors[tag], label=names[tag])
    ax.set_xlabel("shiftable share of load [%] (daily window)")
    ax.set_ylabel("annual system cost [bn EUR/a]")
    ax.set_title("System cost vs shiftable share", loc="left")
    ax.legend(fontsize=8, frameon=False)
    ax.grid(alpha=0.3)

    ax = axes[1]
    width = 0.25
    for i, (tag, _) in enumerate(CAP_TAGS):
        vals = [t.at[f"dr{int(round(s * 100)):02d}_{tag}", "cap_gwh_battery"] for s in shares]
        ax.bar(np.arange(len(shares)) + (i - 1) * width, vals, width, color=colors[tag], label=names[tag])
    ax.set_xticks(range(len(shares)), [f"{int(s * 100)} %" for s in shares])
    ax.set_xlabel("shiftable share of load")
    ax.set_ylabel("stationary battery energy [GWh]")
    ax.set_title("Battery built", loc="left")
    ax.legend(fontsize=8, frameon=False)
    ax.grid(alpha=0.3, axis="y")

    ax = axes[2]
    for tag, _ in CAP_TAGS:
        vals = [t.at[f"dr{int(round(s * 100)):02d}_{tag}", "dr_shifted_twh"] for s in shares]
        ax.plot([s * 100 for s in shares], vals, "s-", color=colors[tag], label=names[tag])
    ax.set_xlabel("shiftable share of load [%]")
    ax.set_ylabel("energy shifted by demand response [TWh/a]")
    ax.set_title("Shifted energy", loc="left")
    ax.legend(fontsize=8, frameon=False)
    ax.grid(alpha=0.3)

    fig.suptitle("Demand response as a flexibility option vs battery, Germany 2019, 3-hourly (v0.10.0) - DR assumed free", fontsize=11)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return path
