"""v0.2.0 weather-year study: headline scenarios on 2015-2019, design-year regret matrix, offshore re-level check.

One solve at a time (shared box). Checkpoints after every solve, so a re-run resumes:
    python scripts/run_weather_years.py              # full hourly (~40 min)
    python scripts/run_weather_years.py --step-hours 3   # quick development run (writes to results/dev_*)
"""
from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

import pandas as pd

from pypsalab import weather_years as W
from pypsalab.data import YEARS
from pypsalab.model import build_network, solve

logging.getLogger("linopy").setLevel(logging.WARNING)
logging.getLogger("pypsa").setLevel(logging.WARNING)

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--step-hours", type=int, default=1)
    ap.add_argument("--threads", type=int, default=4)
    a = ap.parse_args()
    res = ROOT / "results"
    pre = "" if a.step_hours == 1 else f"dev{a.step_hours}h_"
    designs_path = res / f"{pre}weather_years_designs.json"
    designs = json.loads(designs_path.read_text()) if designs_path.exists() else {}
    table = res / f"{pre}weather_years.csv"
    done = pd.read_csv(table) if table.exists() else pd.DataFrame()

    # 1) headline scenarios x weather years (+ capacities of every design for the regret matrix)
    for sc in W.HEADLINE:
        for y in YEARS:
            cfg = W.scenario_config(sc, y, step_hours=a.step_hours)
            if not done.empty and (done["name"] == cfg.name).any() and cfg.name in designs:
                continue
            n = build_network(cfg)
            solve(n, threads=a.threads)
            n.cfg = cfg
            designs[cfg.name] = [[c, k, v] for (c, k), v in W.capacities(n).items()]
            designs_path.write_text(json.dumps(designs))
            if done.empty or not (done["name"] == cfg.name).any():
                row = W._row(n, scenario=sc, weather_year=y, offwind_relevel=False)
                done = pd.concat([done, pd.DataFrame([row])], ignore_index=True)
                done.to_csv(table, index=False)
            print(f"{cfg.name}: {done.loc[done.name == cfg.name, 'system_cost_eur_per_mwh'].iloc[0]:.2f} EUR/MWh", flush=True)
            del n

    # 2) offshore re-levelled check on the -80 % battery case
    for y in YEARS:
        if y == W.REF_YEAR:
            continue
        cfg = W.scenario_config("battery_cap020", y, step_hours=a.step_hours, offwind_relevel=True)
        if not done.empty and (done["name"] == cfg.name).any():
            continue
        n = build_network(cfg)
        solve(n, threads=a.threads)
        n.cfg = cfg
        row = W._row(n, scenario="battery_cap020", weather_year=y, offwind_relevel=True)
        done = pd.concat([done, pd.DataFrame([row])], ignore_index=True)
        done.to_csv(table, index=False)
        print(f"{cfg.name}: {row['system_cost_eur_per_mwh']:.2f} EUR/MWh", flush=True)
        del n

    # 3) regret matrix for the -80 % battery case: every design year operated in every weather year
    cross_path = res / f"{pre}weather_years_cross.csv"
    cross = pd.read_csv(cross_path) if cross_path.exists() else pd.DataFrame()
    for dy in YEARS:
        caps = {(c, k): v for c, k, v in designs[W.scenario_config("battery_cap020", dy, step_hours=a.step_hours).name]}
        for oy in YEARS:
            if not cross.empty and ((cross.design_year == dy) & (cross.weather_year == oy)).any():
                continue
            r = W.cross_evaluate(caps, "battery_cap020", dy, years=(oy,), step_hours=a.step_hours, threads=a.threads)
            cross = pd.concat([cross, r], ignore_index=True)
            cross.to_csv(cross_path, index=False)
    print("done")


if __name__ == "__main__":
    main()
