"""Command line: `pypsalab run | sweep | co2-price | bess-sizing | gas-price | discount-rate | hydrogen | heat | ev | dr | clusters | market-value | plots`."""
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


def _co2_price(a) -> None:
    from .co2_price import DEFAULT_PRICES, compare_with_caps, plot_price_response, price_sweep

    out = Path(a.out)
    prices = DEFAULT_PRICES if not a.prices else {a.storage: [float(x) for x in a.prices.split(",")]}
    df = price_sweep(out, prices=prices, step_hours=a.step_hours, year=a.year, threads=a.threads)
    caps = out / "sweep.csv"
    if caps.exists():
        cap_df = pd.read_csv(caps)
        compare_with_caps(df, cap_df).to_csv(out / "co2_price_vs_cap.csv", index=False)
        Path(a.figures).mkdir(parents=True, exist_ok=True)
        plot_price_response(df, cap_df, Path(a.figures) / "co2_price_response.png")
    if a.exact:
        from .co2_price import exact_equivalence

        exact_equivalence(out, pd.read_csv(out / "sweep.csv"),
                          [("battery", 0.8), ("battery", 0.6), ("battery", 0.4), ("battery_h2", 0.2),
                           ("battery_h2", 0.1)], step_hours=a.step_hours, year=a.year, threads=a.threads)


def _bess_sizing(a) -> None:
    from .bess_sizing import plot_sizing, sizing_sweep

    out = Path(a.out)
    df = sizing_sweep(out, results_dir=Path(a.results), step_hours=a.step_hours, year=a.year, threads=a.threads)
    Path(a.figures).mkdir(parents=True, exist_ok=True)
    plot_sizing(df, Path(a.figures) / "bess_sizing_sensitivity.png")


def _gas_price(a) -> None:
    from .gas_price import decarbonisation_table, gas_sweep, plot_gas

    out = Path(a.out)
    prices = [float(x) for x in a.prices.split(",")] if a.prices else None
    df = gas_sweep(out, results_dir=Path(a.results), prices=prices, step_hours=a.step_hours, year=a.year,
                   threads=a.threads)
    dec = decarbonisation_table(df)
    dec.to_csv(out / "gas_price_decarbonisation.csv", index=False)
    Path(a.figures).mkdir(parents=True, exist_ok=True)
    plot_gas(df, dec, Path(a.figures) / "gas_price_sensitivity.png")


def _discount_rate(a) -> None:
    from .discount_rate import annualised_cost_table, decarbonisation_table, mix_table, plot_wacc, wacc_sweep

    out = Path(a.out)
    rates = [float(x) for x in a.rates.split(",")] if a.rates else None
    df = wacc_sweep(out, results_dir=Path(a.results), rates=rates, step_hours=a.step_hours, year=a.year,
                    threads=a.threads)
    dec = decarbonisation_table(df)
    dec.to_csv(out / "discount_rate_decarbonisation.csv", index=False)
    mix_table(df).to_csv(out / "discount_rate_mix.csv", index=False)
    annualised_cost_table(rates).to_csv(out / "discount_rate_costs.csv", index=False)
    Path(a.figures).mkdir(parents=True, exist_ok=True)
    plot_wacc(df, dec, Path(a.figures) / "discount_rate_sensitivity.png")


def _hydrogen(a) -> None:
    from .hydrogen import (hydrogen_sweep, industry_demand_table, plot_hydrogen,
                           store_comparison_table, store_cost_table)

    out = Path(a.out)
    df = hydrogen_sweep(out, results_dir=Path(a.results), step_hours=a.step_hours, year=a.year,
                        threads=a.threads)
    store_comparison_table(df).to_csv(out / "hydrogen_store_comparison.csv", index=False)
    industry_demand_table(df).to_csv(out / "hydrogen_industry_demand.csv", index=False)
    store_cost_table().to_csv(out / "hydrogen_store_costs.csv", index=False)
    Path(a.figures).mkdir(parents=True, exist_ok=True)
    plot_hydrogen(df, Path(a.figures) / "hydrogen_sensitivity.png")


def _heat(a) -> None:
    from .heat import comparison_table, heat_cost_table, heat_sweep, plot_heat

    out = Path(a.out)
    df = heat_sweep(out, step_hours=a.step_hours, year=a.year, threads=a.threads)
    comparison_table(df).to_csv(out / "heat_comparison.csv", index=False)
    heat_cost_table().to_csv(out / "heat_technology_costs.csv")
    Path(a.figures).mkdir(parents=True, exist_ok=True)
    plot_heat(df, Path(a.figures) / "heat_sector_coupling.png")


def _dr(a) -> None:
    from .dr import comparison_table, dr_sweep, plot_dr

    out = Path(a.out)
    df = dr_sweep(out, step_hours=a.step_hours, year=a.year, threads=a.threads)
    comparison_table(df).to_csv(out / "dr_comparison.csv", index=False)
    Path(a.figures).mkdir(parents=True, exist_ok=True)
    plot_dr(df, Path(a.figures) / "demand_response.png")


def _market_value(a) -> None:
    from .market_value import LEVELS, default_cases, market_sweep, plot_market
    from .model import Config

    levels = LEVELS if a.levels is None else tuple(float(x) for x in a.levels.split(","))
    portfolios = tuple(dict.fromkeys(a.portfolios.split(",")))
    cases = default_cases(levels=tuple(dict.fromkeys(levels)), portfolios=portfolios)
    cfg = Config(year=a.year, step_hours=a.step_hours, co2_price=a.co2_price)
    df = market_sweep(Path(a.out), cfg=cfg, cases=cases, threads=a.threads, overwrite=a.overwrite)
    plot_market(df, Path(a.figures) / "market_value.png")


def _clusters(a) -> None:
    from .cluster_plots import plot_clusters
    from .clusters import cluster_sweep, core_cases, default_cases

    out = Path(a.out)
    cases = default_cases() if a.all else core_cases()
    if a.cap and not a.all:
        cases = core_cases(capped=True)
    df = cluster_sweep(out, step_hours=a.step_hours, year=a.year, threads=a.threads, cases=cases,
                       weeks=a.weeks, time_limit=a.time_limit)
    shown = df[df.name.isin([c.name for c in cases])]
    plot_clusters(shown.reset_index(drop=True), out, Path(a.figures) / "network_clusters.png")


def _ev(a) -> None:
    from .ev import comparison_table, ev_sweep, plot_ev

    out = Path(a.out)
    df = ev_sweep(out, step_hours=a.step_hours, year=a.year, threads=a.threads)
    comparison_table(df).to_csv(out / "ev_comparison.csv", index=False)
    Path(a.figures).mkdir(parents=True, exist_ok=True)
    plot_ev(df, Path(a.figures) / "ev_flexibility.png")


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
    c = sub.add_parser("co2-price", help="CO2 price sweep (EUR/t), compared with the cap sweep's shadow prices (~17 min)")
    c.add_argument("--out", default="results")
    c.add_argument("--figures", default="figures")
    c.add_argument("--year", type=int, default=2019)
    c.add_argument("--step-hours", type=int, default=1)
    c.add_argument("--threads", type=int, default=4)
    c.add_argument("--storage", default="battery", choices=["gas_only", "battery", "battery_h2"])
    c.add_argument("--prices", default=None, help="comma-separated EUR/t for --storage (default: built-in grid)")
    c.add_argument("--exact", action="store_true",
                   help="also re-solve at five cap shadow prices to check price/cap equivalence (5 more solves)")
    c.set_defaults(fn=_co2_price)
    b = sub.add_parser("bess-sizing", help="BESS sizing sensitivity: battery capex -50..+50 %, optimal duration, fixed durations (~35 min)")
    b.add_argument("--out", default="results")
    b.add_argument("--results", default="results", help="folder with the committed sweep.csv (CO2 cap levels)")
    b.add_argument("--figures", default="figures")
    b.add_argument("--year", type=int, default=2019)
    b.add_argument("--step-hours", type=int, default=1)
    b.add_argument("--threads", type=int, default=4)
    b.set_defaults(fn=_bess_sizing)
    q = sub.add_parser("gas-price", help="gas price sensitivity 14-60 EUR/MWh_th: no limit, 40 % and 10 % CO2 caps (~25 min)")
    q.add_argument("--out", default="results")
    q.add_argument("--results", default="results", help="folder with the committed sweep.csv (CO2 cap levels)")
    q.add_argument("--figures", default="figures")
    q.add_argument("--year", type=int, default=2019)
    q.add_argument("--step-hours", type=int, default=1)
    q.add_argument("--threads", type=int, default=4)
    q.add_argument("--prices", default=None, help="comma-separated EUR/MWh_th (default: 14,20,28.42,36,48,60)")
    q.set_defaults(fn=_gas_price)
    w = sub.add_parser("discount-rate", help="real discount rate (WACC) 3-12 %: no limit, 40 % and 10 % CO2 caps (~40 min)")
    w.add_argument("--out", default="results")
    w.add_argument("--results", default="results", help="folder with the committed sweep.csv (CO2 cap levels)")
    w.add_argument("--figures", default="figures")
    w.add_argument("--year", type=int, default=2019)
    w.add_argument("--step-hours", type=int, default=1)
    w.add_argument("--threads", type=int, default=4)
    w.add_argument("--rates", default=None, help="comma-separated fractions (default: 0.03,0.05,0.07,0.10,0.12)")
    w.set_defaults(fn=_discount_rate)
    h = sub.add_parser("hydrogen", help="hydrogen sensitivity: electrolyser capex/efficiency, cavern vs tank, industrial H2 demand (~10 min)")
    h.add_argument("--out", default="results")
    h.add_argument("--results", default="results", help="folder with the committed sweep.csv (CO2 cap levels)")
    h.add_argument("--figures", default="figures")
    h.add_argument("--year", type=int, default=2019)
    h.add_argument("--step-hours", type=int, default=1)
    h.add_argument("--threads", type=int, default=4)
    h.set_defaults(fn=_hydrogen)
    hp = sub.add_parser("heat", help="sector coupling: heat pumps + hot-water tanks with temperature-dependent COP")
    hp.add_argument("--out", default="results")
    hp.add_argument("--figures", default="figures")
    hp.add_argument("--year", type=int, default=2019)
    hp.add_argument("--step-hours", type=int, default=3,
                    help="snapshot length in hours (default 3 = 2,920 snapshots; hourly solves take ~5-20 min each)")
    hp.add_argument("--threads", type=int, default=4)
    hp.set_defaults(fn=_heat)
    ev = sub.add_parser("ev", help="electric vehicles: unmanaged, smart charging and V2G with BASt mobility profiles")
    ev.add_argument("--out", default="results")
    ev.add_argument("--figures", default="figures")
    ev.add_argument("--year", type=int, default=2019)
    ev.add_argument("--step-hours", type=int, default=3, help="snapshot length in hours (default 3)")
    ev.add_argument("--threads", type=int, default=4)
    ev.set_defaults(fn=_ev)
    dr = sub.add_parser("dr", help="demand response: shiftable share of load as a flexibility option vs battery")
    dr.add_argument("--out", default="results")
    dr.add_argument("--figures", default="figures")
    dr.add_argument("--year", type=int, default=2019)
    dr.add_argument("--step-hours", type=int, default=3, help="snapshot length in hours (default 3)")
    dr.add_argument("--threads", type=int, default=4)
    dr.set_defaults(fn=_dr)
    cl = sub.add_parser("clusters", help="network clustering: German transmission grid with 1, 5 and 10 nodes (2019)")
    cl.add_argument("--out", default="results/clusters_6h")
    cl.add_argument("--figures", default="figures")
    cl.add_argument("--year", type=int, default=2019, choices=[2019])
    cl.add_argument("--step-hours", type=int, default=6,
                    help="snapshot length in hours (default 6; the 10-node grid LP did not finish in an hour at 3)")
    cl.add_argument("--threads", type=int, default=4)
    cl.add_argument("--time-limit", type=float, default=1200.0,
                    help="solver time limit per case in seconds (default 1200); non-optimal results are not saved")
    cl.add_argument("--weeks", type=int, default=None,
                    help="use this many evenly spaced representative weeks for all cases (separate --out required)")
    cl.add_argument("--cap", action="store_true", help="also run the five cases at a 20 %% CO2 cap")
    cl.add_argument("--all", action="store_true",
                    help="also run CO2-cap cases and extra cases (double grid, transport model, expansion, city load)")
    cl.set_defaults(fn=_clusters)
    mv = sub.add_parser("market-value", help="renewable market value versus prescribed wind and solar penetration")
    mv.add_argument("--out", default="results/market_value")
    mv.add_argument("--figures", default="figures")
    mv.add_argument("--year", type=int, default=2019, choices=[2015, 2016, 2017, 2018, 2019])
    mv.add_argument("--step-hours", type=int, default=1, choices=[1, 2, 3, 4, 6, 8, 12, 24])
    mv.add_argument("--levels", default=None, help="comma-separated available energy / demand (default 0,0.2,0.4,0.6,0.8,1)")
    mv.add_argument("--portfolios", default="solar,onwind,mixed", help="comma-separated: solar, onwind, mixed")
    mv.add_argument("--co2-price", type=float, default=0.0, help="EUR per tonne CO2 (default 0)")
    mv.add_argument("--threads", type=int, default=4)
    mv.add_argument("--overwrite", action="store_true", help="recompute results in this output directory")
    mv.set_defaults(fn=_market_value)
    g = sub.add_parser("plots", help="redraw figures from results/sweep.csv")
    g.add_argument("--results", default="results")
    g.add_argument("--out", default="figures")
    g.set_defaults(fn=_plots)
    a = p.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main()
