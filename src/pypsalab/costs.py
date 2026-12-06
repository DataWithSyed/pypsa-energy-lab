"""Technology cost assumptions from PyPSA technology-data v0.16.0 (costs_2030.csv, EUR2025).

Annualised capital cost follows the technology-data / PyPSA-Eur convention:
    annuity(r, n) = r / (1 - (1 + r)^-n)           (r = 0.07 unless changed)
    capital_cost  = (annuity + FOM/100) * investment
Units are converted to PyPSA's MW/MWh basis (EUR/kW -> EUR/MW, EUR/kWh -> EUR/MWh).
"""
from __future__ import annotations

import pandas as pd

from .data import data_dir

DISCOUNT_RATE = 0.07
COSTS_VINTAGE = "PyPSA technology-data v0.16.0, outputs/costs_2030.csv (EUR2025)"


def annuity(rate: float, years: float) -> float:
    if rate == 0:
        return 1.0 / years
    return rate / (1.0 - (1.0 + rate) ** -years)


def load_costs(discount_rate: float = DISCOUNT_RATE, path=None) -> pd.DataFrame:
    """Return one row per technology with annualised capex and the parameters the model uses.

    Columns: investment [EUR/MW or EUR/MWh], FOM [%], lifetime [a], VOM [EUR/MWh],
    efficiency [p.u.], fuel [EUR/MWh_th], co2 [t/MWh_th], capital_cost [EUR/MW/a or EUR/MWh/a].
    """
    raw = pd.read_csv(path or data_dir() / "costs" / "costs_2030_subset.csv")
    wide = raw.pivot_table(index="technology", columns="parameter", values="value", aggfunc="first")
    c = pd.DataFrame(index=wide.index)
    for col in ("FOM", "VOM", "efficiency", "fuel", "lifetime", "investment", "CO2 intensity"):
        c[col] = wide[col] if col in wide else 0.0
    c = c.fillna(0.0)
    c["investment"] = c["investment"] * 1000.0  # EUR/kW -> EUR/MW (or EUR/kWh -> EUR/MWh)
    c = c.rename(columns={"CO2 intensity": "co2"})
    ann = c["lifetime"].map(lambda n: annuity(discount_rate, n) if n > 0 else 0.0)
    c["capital_cost"] = (ann + c["FOM"] / 100.0) * c["investment"]
    return c


def source_table(path=None) -> pd.DataFrame:
    """Full parameter list (value, unit, source) behind the assumptions, for docs."""
    return pd.read_csv(path or data_dir() / "costs" / "costs_2030_subset.csv")
