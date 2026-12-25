"""Open data access: hourly German load and wind/solar capacity factors (OPSD).

Source: Open Power System Data, "Time series" package, version 2020-10-06,
60-minute single-index file (CC BY 4.0), https://data.open-power-system-data.org/time_series/
  * DE_load_actual_entsoe_transparency  -> actual load [MW] (ENTSO-E Transparency Platform)
  * DE_solar_profile / DE_wind_onshore_profile / DE_wind_offshore_profile
      -> OPSD capacity factors [per unit] = actual TSO-reported generation / installed capacity.
The profiles therefore *include* historical curtailment and the grid/market effects of the
year; they are a realistic but imperfect proxy for the resource-only capacity factor.
"""
from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pandas as pd

OPSD_URL = (
    "https://data.open-power-system-data.org/time_series/2020-10-06/"
    "time_series_60min_singleindex.csv"
)
COSTS_URL = (
    "https://raw.githubusercontent.com/PyPSA/technology-data/v0.16.0/outputs/costs_2030.csv"
)
COLUMNS = {
    "DE_load_actual_entsoe_transparency": "load_mw",
    "DE_solar_profile": "solar_cf",
    "DE_wind_onshore_profile": "onwind_cf",
    "DE_wind_offshore_profile": "offwind_cf",
}
YEARS = (2015, 2016, 2017, 2018, 2019)  # full UTC calendar years in the OPSD release
PROCESSED_NAME = "de_hourly_2015_2019.csv"


def data_dir() -> Path:
    env = os.environ.get("PYPSALAB_DATA")
    return Path(env) if env else Path(__file__).resolve().parents[2] / "data"


def build_processed(raw_csv: Path, out_csv: Path) -> pd.DataFrame:
    """Extract the four DE columns for 2015-2019, fill short gaps, write a small CSV."""
    raw = pd.read_csv(
        raw_csv,
        usecols=["utc_timestamp", *COLUMNS],
        parse_dates=["utc_timestamp"],
        index_col="utc_timestamp",
    ).rename(columns=COLUMNS)
    raw.index = raw.index.tz_convert("UTC").tz_localize(None)
    df = raw[raw.index.year.isin(YEARS)].copy()
    n_missing = int(df.isna().sum().sum())
    df = df.interpolate(limit=96, limit_direction="both")  # gaps are <= 74 h
    assert not df.isna().any().any(), "unfilled gaps remain"
    df[["solar_cf", "onwind_cf", "offwind_cf"]] = df[["solar_cf", "onwind_cf", "offwind_cf"]].clip(0, 1)
    df.index.name = "utc_timestamp"
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    df.round(5).to_csv(out_csv)
    print(f"wrote {out_csv} ({len(df)} rows); interpolated {n_missing} missing cells")
    return df


COST_TECHS = [
    "onwind", "offwind", "solar", "OCGT", "CCGT", "gas",
    "battery inverter", "battery storage",
    "electrolysis", "fuel cell", "hydrogen storage underground",
    "hydrogen storage tank type 1 including compressor",
    "decentral air-sourced heat pump", "decentral gas boiler", "decentral resistive heater",
    "decentral water tank storage", "central water tank storage",
]


def build_costs_subset(raw_csv: Path, out_csv: Path) -> pd.DataFrame:
    c = pd.read_csv(raw_csv)
    sub = c[c.technology.isin(COST_TECHS)].copy()
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    sub.to_csv(out_csv, index=False)
    print(f"wrote {out_csv} ({len(sub)} rows)")
    return sub


def fetch_all() -> None:
    import requests

    raw = data_dir() / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    for url, name in ((OPSD_URL, "opsd_60min.csv"), (COSTS_URL, "costs_2030.csv")):
        dest = raw / name
        if not dest.exists():
            print("downloading", url)
            r = requests.get(url, timeout=600)
            r.raise_for_status()
            dest.write_bytes(r.content)
    build_processed(raw / "opsd_60min.csv", data_dir() / "processed" / PROCESSED_NAME)
    build_costs_subset(raw / "costs_2030.csv", data_dir() / "costs" / "costs_2030_subset.csv")


def load_hourly(year: int = 2019, path: Path | None = None) -> pd.DataFrame:
    """Hourly UTC data for one calendar year: load_mw and solar/onwind/offwind capacity factors."""
    p = path or data_dir() / "processed" / PROCESSED_NAME
    df = pd.read_csv(p, parse_dates=["utc_timestamp"], index_col="utc_timestamp")
    out = df[df.index.year == year]
    if out.empty:
        raise ValueError(f"year {year} not in processed data ({YEARS})")
    return out


def downsample(df: pd.DataFrame, step: int) -> pd.DataFrame:
    """Average consecutive blocks of `step` hours (step=1 returns the input unchanged)."""
    if step == 1:
        return df
    n = len(df) // step * step
    g = np.arange(n) // step
    out = df.iloc[:n].groupby(g).mean()
    out.index = df.index[:n:step]
    return out
