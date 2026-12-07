"""Weather-year comparison and design-year robustness (v0.2.0).

v0.1.0 optimised one weather year (2019). This module re-runs the headline scenarios for every
full year in the OPSD extract (2015-2019) and asks two questions:

1. **Spread.** How much do the optimal system cost, technology mix and storage change with the
   weather year alone? Load is scaled to the 2019 annual energy (``normalise_load``) so the level
   differences in the ENTSO-E load series do not mix with weather; the hourly shape of each year
   is kept. CO2 caps are absolute (Mt) and equal in every year, taken from the 2019 v0.1.0
   reference (89.83 Mt unconstrained optimum), so "-80 %" means the same 17.97 Mt everywhere.
2. **Regret.** If the system is built for one design year and then operated in another
   (capacities fixed, dispatch re-optimised, same CO2 cap, load shedding at VOLL allowed), how
   much more does it cost than the other year's own optimum, and how much load is unserved?

Data caveat: the OPSD offshore profile is TSO generation / installed capacity and saturates in
2015-2017 (1,725-2,817 hours above 0.95 vs 910 in 2019; mean CF 0.53-0.59 vs 0.51), most likely
because the capacity denominator lags commissioning. ``offwind_cf_scale`` lets a run re-level the
offshore profile to the 2019 mean CF as a sensitivity. It fixes the level, not the shape.
"""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import pandas as pd
import pypsa

from .data import YEARS, load_hourly
from .metrics import summarise
from .model import Config, build_network, solve

REF_YEAR = 2019
REF_EMISSIONS_MT = 89.826508  # v0.1.0 2019 unconstrained optimum (results/sweep.csv, battery_unc)
# headline scenarios: name -> (battery, hydrogen, cap fraction of REF_EMISSIONS_MT or None)
HEADLINE = {
    "battery_unc": (True, False, None),
    "battery_cap020": (True, False, 0.2),
    "battery_h2_cap000": (True, True, 0.0),
}


def load_energy_twh(year: int) -> float:
    return float(load_hourly(year)["load_mw"].sum() * 8760.0 / len(load_hourly(year)) / 1e6)


def load_scale_to(year: int, ref_year: int = REF_YEAR) -> float:
    """Factor that scales ``year``'s load to the annual energy of ``ref_year`` (8760-h basis)."""
    return load_energy_twh(ref_year) / load_energy_twh(year)


def offwind_level_scale(year: int, ref_year: int = REF_YEAR) -> float:
    """Factor that re-levels the offshore CF mean of ``year`` to ``ref_year`` (before clipping)."""
    return float(load_hourly(ref_year)["offwind_cf"].mean() / load_hourly(year)["offwind_cf"].mean())


def scenario_config(name: str, year: int, *, step_hours: int = 1, normalise_load: bool = True,
                    offwind_relevel: bool = False, max_hours: int | None = None) -> Config:
    bat, h2, frac = HEADLINE[name]
    cap = None if frac is None else frac * REF_EMISSIONS_MT
    return Config(year=year, step_hours=step_hours, battery=bat, hydrogen=h2, co2_cap_mt=cap,
                  load_scale=load_scale_to(year) if normalise_load else 1.0,
                  offwind_cf_scale=offwind_level_scale(year) if offwind_relevel else 1.0,
                  max_hours=max_hours, name=f"{name}_wy{year}" + ("_offrelevel" if offwind_relevel else ""))


def total_cost_eur(n: pypsa.Network) -> float:
    """Annualised capex of *all* built capacity + operating cost (works for fixed-capacity runs too)."""
    w = n.snapshot_weightings.generators
    capex = float((n.generators.capital_cost * n.generators.p_nom_opt).sum())
    capex += float((n.links.capital_cost * n.links.p_nom_opt).sum()) if not n.links.empty else 0.0
    capex += float((n.stores.capital_cost * n.stores.e_nom_opt).sum()) if not n.stores.empty else 0.0
    opex = float((n.generators_t.p.mul(n.generators.marginal_cost, axis=1).mul(w, axis=0)).sum().sum())
    return capex + opex


def fix_capacities(n: pypsa.Network, design: pypsa.Network) -> pypsa.Network:
    """Copy the optimal capacities of ``design`` into ``n`` and make them non-extendable."""
    for comp, attr in (("generators", "p_nom"), ("links", "p_nom"), ("stores", "e_nom")):
        df, ddf = getattr(n, comp), getattr(design, comp)
        if df.empty:
            continue
        ext = df.index[df[f"{attr}_extendable"]]
        for c in ext:
            df.at[c, attr] = float(ddf.at[c, f"{attr}_opt"])
            df.at[c, f"{attr}_extendable"] = False
    return n


def _row(n: pypsa.Network, **extra) -> dict:
    r = summarise(n)
    r["total_cost_bn_eur"] = total_cost_eur(n) / 1e9
    r["total_cost_eur_per_mwh"] = total_cost_eur(n) / (r["load_twh"] * 1e6)
    r.update(extra)
    return r


def run_weather_years(out: Path, years=YEARS, scenarios=tuple(HEADLINE), step_hours: int = 1,
                      threads: int = 4, offwind_relevel: bool = False, designs: dict | None = None) -> pd.DataFrame:
    """Solve every (scenario, year) sequentially, checkpointing rows to ``out``. Returns the table.

    ``designs`` (optional dict) receives the solved networks' capacities for later cross-evaluation.
    """
    out = Path(out)
    done = pd.read_csv(out) if out.exists() else pd.DataFrame()
    for sc in scenarios:
        for y in years:
            cfg = scenario_config(sc, y, step_hours=step_hours, offwind_relevel=offwind_relevel)
            if not done.empty and (done["name"] == cfg.name).any() and designs is None:
                continue
            t0 = time.time()
            n = build_network(cfg)
            solve(n, threads=threads)
            n.cfg = cfg  # type: ignore[attr-defined]
            if designs is not None:
                designs[(sc, y)] = capacities(n)
            if done.empty or not (done["name"] == cfg.name).any():
                row = _row(n, scenario=sc, weather_year=y, offwind_relevel=offwind_relevel,
                           solve_seconds=round(time.time() - t0, 1))
                done = pd.concat([done, pd.DataFrame([row])], ignore_index=True)
                out.parent.mkdir(parents=True, exist_ok=True)
                done.to_csv(out, index=False)
                print(f"[{time.strftime('%H:%M:%S')}] {cfg.name}: {row['system_cost_eur_per_mwh']:.1f} EUR/MWh, "
                      f"{row['solve_seconds']} s", flush=True)
            del n
    return done


def capacities(n: pypsa.Network) -> dict:
    out = {}
    for comp, attr in (("generators", "p_nom_opt"), ("links", "p_nom_opt"), ("stores", "e_nom_opt")):
        df = getattr(n, comp)
        for c in df.index:
            out[(comp, c)] = float(df.at[c, attr])
    return out


def _apply_capacities(n: pypsa.Network, caps: dict) -> pypsa.Network:
    for (comp, c), v in caps.items():
        df = getattr(n, comp)
        attr = "e_nom" if comp == "stores" else "p_nom"
        if c in df.index and bool(df.at[c, f"{attr}_extendable"]):
            df.at[c, attr] = v
            df.at[c, f"{attr}_extendable"] = False
    return n


def cross_evaluate(design_caps: dict, scenario: str, design_year: int, years=YEARS, step_hours: int = 1,
                   threads: int = 4) -> pd.DataFrame:
    """Operate the ``design_year`` build in every year (capacities fixed, dispatch re-optimised)."""
    rows = []
    for y in years:
        cfg = scenario_config(scenario, y, step_hours=step_hours)
        cfg.name = f"{scenario}_design{design_year}_op{y}"
        n = _apply_capacities(build_network(cfg), design_caps)
        t0 = time.time()
        solve(n, threads=threads)
        n.cfg = cfg  # type: ignore[attr-defined]
        r = _row(n, scenario=scenario, design_year=design_year, weather_year=y, solve_seconds=round(time.time() - t0, 1))
        r["hours_with_shedding"] = float((n.generators_t.p["load shedding"] > 1.0).sum() * n.snapshot_weightings.generators.iloc[0])
        r["max_shed_gw"] = float(n.generators_t.p["load shedding"].max() / 1e3)
        rows.append(r)
        print(f"[{time.strftime('%H:%M:%S')}] {cfg.name}: {r['total_cost_eur_per_mwh']:.1f} EUR/MWh, "
              f"unserved {r['unserved_twh']:.3f} TWh, {r['solve_seconds']} s", flush=True)
        del n
    return pd.DataFrame(rows)


def spread_table(df: pd.DataFrame, cols=("system_cost_eur_per_mwh", "cap_gw_onwind", "cap_gw_offwind", "cap_gw_solar",
                                         "cap_gw_CCGT", "cap_gw_OCGT", "cap_gw_battery", "cap_gwh_battery",
                                         "cap_gw_electrolysis", "cap_gwh_h2_store", "co2_shadow_eur_per_t")) -> pd.DataFrame:
    """min / max / range / CV across weather years per scenario for the main outputs."""
    rows = []
    for sc, g in df.groupby("scenario"):
        for c in cols:
            if c not in g or g[c].isna().all():
                continue
            v = g[c].astype(float)
            ref = float(v[g["weather_year"] == REF_YEAR].iloc[0]) if (g["weather_year"] == REF_YEAR).any() else np.nan
            rows.append({"scenario": sc, "metric": c, "ref_2019": ref, "min": v.min(), "max": v.max(),
                         "range_pct_of_mean": 100 * (v.max() - v.min()) / v.mean() if v.mean() else np.nan,
                         "cv_pct": 100 * v.std(ddof=1) / v.mean() if v.mean() else np.nan,
                         "argmin_year": int(g.loc[v.idxmin(), "weather_year"]),
                         "argmax_year": int(g.loc[v.idxmax(), "weather_year"])})
    return pd.DataFrame(rows)
