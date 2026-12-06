"""Download the public source files and build the small processed files committed in data/.

Sources (see data/README.md for licences):
  * Open Power System Data (OPSD), time series 2020-10-06, 60-min single-index CSV (CC BY 4.0)
  * PyPSA technology-data v0.16.0, outputs/costs_2030.csv (GPL-3.0 code / data tables cite their own sources)
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from pypsalab.data import fetch_all  # noqa: E402

if __name__ == "__main__":
    fetch_all()
