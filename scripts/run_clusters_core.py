"""Core network-clustering comparison (1 / 5 / 10 nodes, no CO2 limit) at a common resolution.

    python scripts/run_clusters_core.py [STEP_HOURS] [OUT_DIR] [--cap] [--weeks N] [--time-limit SECONDS]
"""
import argparse
from pathlib import Path

from pypsalab.clusters import DEFAULT_TIME_LIMIT, cluster_sweep, core_cases

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("step_hours", nargs="?", type=int, default=6)
p.add_argument("out_dir", nargs="?", type=Path, default=None)
p.add_argument("--cap", action="store_true", help="also run the CO2-cap cases")
p.add_argument("--weeks", type=int, default=None, help="number of representative weeks for all cases")
p.add_argument("--time-limit", type=float, default=DEFAULT_TIME_LIMIT)
a = p.parse_args()
if a.weeks is not None and a.out_dir is None:
    p.error("give a separate OUT_DIR when using --weeks")
out = a.out_dir or Path(f"results/clusters_{a.step_hours}h")
cluster_sweep(out, step_hours=a.step_hours, threads=4, cases=core_cases(capped=a.cap),
              weeks=a.weeks, time_limit=a.time_limit)
