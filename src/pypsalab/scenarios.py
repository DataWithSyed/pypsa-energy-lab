"""Scenario sets: CO2-cap sweeps across storage configurations."""
from __future__ import annotations

import time
from pathlib import Path

import pandas as pd

from .metrics import dispatch, summarise
from .model import Config, run

# storage configuration -> (battery, hydrogen)
STORAGE = {
    "gas_only": (False, False),
    "battery": (True, False),
    "battery_h2": (True, True),
}
# CO2 cap as a fraction of the unconstrained-optimum emissions (None = no cap)
DEFAULT_SWEEP = {
    "gas_only": [None, 0.5, 0.2],
    "battery": [None, 0.8, 0.6, 0.4, 0.2, 0.1, 0.05],
    "battery_h2": [0.6, 0.4, 0.2, 0.1, 0.05, 0.0],
}
FEATURED = {("battery", None), ("battery", 0.2), ("battery_h2", 0.0)}


def run_name(storage: str, frac: float | None) -> str:
    return f"{storage}_unc" if frac is None else f"{storage}_cap{int(round(frac * 100)):03d}"


def sweep(out: Path, step_hours: int = 1, year: int = 2019, sweep_def=None, threads: int = 4) -> pd.DataFrame:
    """Run the sweep sequentially (one solve at a time), checkpointing each result row."""
    out = Path(out)
    (out / "featured").mkdir(parents=True, exist_ok=True)
    csv = out / "sweep.csv"
    done = pd.read_csv(csv) if csv.exists() else pd.DataFrame()
    sweep_def = sweep_def or DEFAULT_SWEEP
    ref_emissions = None
    if not done.empty and (done["name"] == run_name("battery", None)).any():
        ref_emissions = float(done.loc[done["name"] == run_name("battery", None), "co2_mt"].iloc[0])
    order = [("battery", None)] + [(s, f) for s, fr in sweep_def.items() for f in fr if (s, f) != ("battery", None)]
    for storage, frac in order:
        name = run_name(storage, frac)
        if not done.empty and (done["name"] == name).any():
            continue
        bat, h2 = STORAGE[storage]
        cap = None if frac is None else frac * ref_emissions
        cfg = Config(year=year, step_hours=step_hours, battery=bat, hydrogen=h2, co2_cap_mt=cap, name=name)
        t0 = time.time()
        n = run(cfg, threads=threads)
        row = summarise(n)
        row["storage"] = storage
        row["cap_fraction"] = frac
        row["solve_seconds"] = round(time.time() - t0, 1)
        if frac is None and storage == "battery":
            ref_emissions = row["co2_mt"]
        row["ref_emissions_mt"] = ref_emissions
        if (storage, frac) in FEATURED:
            d = dispatch(n)
            d["price"] = n.buses_t.marginal_price["DE"]
            d["load"] = n.loads_t.p_set["demand"]
            d.round(2).to_csv(out / "featured" / f"{name}_dispatch.csv.gz")
        done = pd.concat([done, pd.DataFrame([row])], ignore_index=True)
        done.to_csv(csv, index=False)
        print(f"[{time.strftime('%H:%M:%S')}] {name}: cost {row['objective_bn_eur']:.1f} bn EUR, "
              f"CO2 {row['co2_mt']:.1f} Mt, {row['solve_seconds']} s", flush=True)
        del n
    return done
