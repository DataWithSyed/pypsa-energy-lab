"""Command line: `pypsalab run | sweep | plots`."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd


def _run(a) -> None:
    from .metrics import summarise
    from .model import Config, run

    cfg = Config(year=a.year, step_hours=a.step_hours, battery=not a.no_battery,
                 hydrogen=a.hydrogen, co2_cap_mt=a.co2_cap_mt, co2_price=a.co2_price,
                 offwind_max_gw=None if a.offwind_unlimited else 70.0, name="cli")
    n = run(cfg, threads=a.threads)
    s = summarise(n)
    keep = {k: round(v, 3) if isinstance(v, float) else v for k, v in s.items()}
    print(json.dumps(keep, indent=2, default=str))
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        pd.Series(keep).to_csv(a.out, header=False)


def _sweep(a) -> None:
    from .scenarios import sweep

    sweep(Path(a.out), step_hours=a.step_hours, year=a.year, threads=a.threads)


def _plots(a) -> None:
    from .plots import make_all

    make_all(Path(a.results), Path(a.out))


def main(argv=None) -> None:
    p = argparse.ArgumentParser(prog="pypsalab", description=__doc__)
    sub = p.add_subparsers(required=True)
    r = sub.add_parser("run", help="solve one scenario and print the summary")
    r.add_argument("--year", type=int, default=2019)
    r.add_argument("--step-hours", type=int, default=1)
    r.add_argument("--no-battery", action="store_true")
    r.add_argument("--hydrogen", action="store_true")
    r.add_argument("--co2-cap-mt", type=float, default=None)
    r.add_argument("--co2-price", type=float, default=0.0)
    r.add_argument("--offwind-unlimited", action="store_true")
    r.add_argument("--threads", type=int, default=4)
    r.add_argument("--out", default=None)
    r.set_defaults(fn=_run)
    s = sub.add_parser("sweep", help="CO2-cap sweep across storage configurations (~20-30 min)")
    s.add_argument("--out", default="results")
    s.add_argument("--year", type=int, default=2019)
    s.add_argument("--step-hours", type=int, default=1)
    s.add_argument("--threads", type=int, default=4)
    s.set_defaults(fn=_sweep)
    g = sub.add_parser("plots", help="redraw figures from results/sweep.csv")
    g.add_argument("--results", default="results")
    g.add_argument("--out", default="figures")
    g.set_defaults(fn=_plots)
    a = p.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main()
