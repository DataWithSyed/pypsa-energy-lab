"""Figures, spread table and markdown tables for the v0.2.0 weather-year study (reads results/weather_years*.csv)."""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from pypsalab import weather_years as W

ROOT = Path(__file__).resolve().parents[1]
pre = sys.argv[1] if len(sys.argv) > 1 else ""
res, fig = ROOT / "results", ROOT / "figures"
df = pd.read_csv(res / f"{pre}weather_years.csv")
cross = pd.read_csv(res / f"{pre}weather_years_cross.csv")
base = df[~df.offwind_relevel.astype(bool)].copy()
LAB = {"battery_unc": "unconstrained, battery", "battery_cap020": "-80% CO2, battery",
       "battery_h2_cap000": "zero CO2, battery + H2"}
years = sorted(base.weather_year.unique())

spread = W.spread_table(base)
spread.to_csv(res / f"{pre}weather_years_spread.csv", index=False, float_format="%.3f")

# regret matrix (EUR/MWh of load): design-year build operated in weather year minus that year's own optimum
own = cross[cross.design_year == cross.weather_year].set_index("weather_year")["total_cost_eur_per_mwh"]
cross["regret_eur_per_mwh"] = cross.total_cost_eur_per_mwh - cross.weather_year.map(own)
cross.to_csv(res / f"{pre}weather_years_cross.csv", index=False)
R = cross.pivot(index="design_year", columns="weather_year", values="regret_eur_per_mwh")
U = cross.pivot(index="design_year", columns="weather_year", values="unserved_twh")
H = cross.pivot(index="design_year", columns="weather_year", values="hours_with_shedding")

# figure 1: system cost by scenario and weather year
f, ax = plt.subplots(figsize=(8, 4.2))
w = 0.26
for i, (sc, lab) in enumerate(LAB.items()):
    g = base[base.scenario == sc].set_index("weather_year").reindex(years)
    ax.bar(np.arange(len(years)) + (i - 1) * w, g.system_cost_eur_per_mwh, w, label=lab)
rl = df[df.offwind_relevel.astype(bool)].set_index("weather_year")
if not rl.empty:
    xs = [years.index(y) for y in rl.index]
    ax.scatter(xs, rl.system_cost_eur_per_mwh, marker="_", s=300, c="k", zorder=3,
               label="-80% CO2, offshore CF re-levelled to 2019")
ax.set_xticks(range(len(years)), years)
ax.set_ylabel("system cost [EUR/MWh of load]")
ax.set_title("Optimal system cost by weather year (load scaled to 2019 energy)")
ax.legend(fontsize=8, loc="upper left", ncol=2)
ax.set_ylim(0, base.system_cost_eur_per_mwh.max() * 1.25)
f.tight_layout(); f.savefig(fig / f"{pre}weather_years_cost.png", dpi=150); plt.close(f)

# figure 2: capacity mix by weather year
techs = [("cap_gw_onwind", "onshore"), ("cap_gw_offwind", "offshore"), ("cap_gw_solar", "solar"),
         ("cap_gw_CCGT", "CCGT"), ("cap_gw_OCGT", "OCGT"), ("cap_gw_battery", "battery"),
         ("cap_gw_electrolysis", "electrolysis")]
f, axs = plt.subplots(1, 3, figsize=(12, 4), sharey=True)
for ax, (sc, lab) in zip(axs, LAB.items()):
    g = base[base.scenario == sc].set_index("weather_year").reindex(years)
    bottom = np.zeros(len(years))
    for c, t in techs:
        v = g[c].fillna(0).to_numpy() if c in g else np.zeros(len(years))
        ax.bar([str(y) for y in years], v, bottom=bottom, label=t); bottom += v
    ax.set_title(lab, fontsize=10)
axs[0].set_ylabel("capacity [GW]"); axs[-1].legend(fontsize=8, loc="upper right")
f.suptitle("Optimal capacities by weather year"); f.tight_layout()
f.savefig(fig / f"{pre}weather_years_capacity.png", dpi=150); plt.close(f)

# figure 3: regret matrix
f, ax = plt.subplots(figsize=(8.2, 5.2))
im = ax.imshow(R.to_numpy(), cmap="Reds")
for i, dy in enumerate(R.index):
    for j, oy in enumerate(R.columns):
        u = U.loc[dy, oy]
        ax.text(j, i, f"{R.loc[dy, oy]:.1f}" + (f"\n{u:.1f} TWh shed" if u > 1e-4 else ""),
                ha="center", va="center", fontsize=8, color="white" if R.loc[dy, oy] > 120 else "black")
ax.set_xticks(range(len(R.columns)), R.columns); ax.set_yticks(range(len(R.index)), R.index)
ax.set_xlabel("operated in weather year"); ax.set_ylabel("built for weather year")
ax.set_title("-80% CO2, battery: cost regret [EUR/MWh of load]\n(capacities fixed, dispatch re-optimised)", fontsize=10)
f.colorbar(im, ax=ax, shrink=0.8); f.tight_layout()
f.savefig(fig / f"{pre}weather_years_regret.png", dpi=150); plt.close(f)

# markdown tables to stdout
def md(t: pd.DataFrame, fmt="{:.1f}") -> str:
    cols = list(t.columns)
    s = "| | " + " | ".join(map(str, cols)) + " |\n|---|" + "---|" * len(cols) + "\n"
    for i, r in t.iterrows():
        s += f"| {i} | " + " | ".join(fmt.format(v) if isinstance(v, (int, float, np.floating)) and not pd.isna(v) else "-" for v in r) + " |\n"
    return s

for sc, lab in LAB.items():
    g = base[base.scenario == sc].set_index("weather_year").reindex(years)
    t = pd.DataFrame({y: {"system cost [EUR/MWh]": g.at[y, "system_cost_eur_per_mwh"],
                          "onshore [GW]": g.at[y, "cap_gw_onwind"], "offshore [GW]": g.at[y, "cap_gw_offwind"],
                          "solar [GW]": g.at[y, "cap_gw_solar"],
                          "gas CCGT+OCGT [GW]": g.at[y, "cap_gw_CCGT"] + g.at[y, "cap_gw_OCGT"],
                          "battery [GW]": g.at[y, "cap_gw_battery"], "battery [GWh]": g.at[y, "cap_gwh_battery"],
                          "electrolysis [GW]": g.get("cap_gw_electrolysis", pd.Series(np.nan, index=g.index)).at[y],
                          "H2 store [TWh]": g.get("cap_gwh_h2_store", pd.Series(np.nan, index=g.index)).at[y] / 1e3,
                          "CO2 shadow [EUR/t]": g.at[y, "co2_shadow_eur_per_t"],
                          "curtailment [TWh]": sum(g.at[y, f"curtail_twh_{k}"] for k in ("onwind", "offwind", "solar")),
                          "solve [s]": g.at[y, "solve_seconds"] if "solve_seconds" in g else np.nan}
                      for y in years})
    print(f"### {lab}\n\n{md(t)}")
print("### regret [EUR/MWh] (rows: built for, columns: operated in)\n\n" + md(R.rename_axis(None).rename_axis(None, axis=1), "{:.2f}"))
print("### unserved [GWh]\n\n" + md((U * 1e3).rename_axis(None).rename_axis(None, axis=1), "{:.1f}"))
print("### hours with shedding\n\n" + md(H.rename_axis(None).rename_axis(None, axis=1), "{:.0f}"))
print("### offshore re-level check (-80% CO2)\n")
for y, r in rl.iterrows():
    b = base[(base.scenario == "battery_cap020") & (base.weather_year == y)].iloc[0]
    print(f"- {y}: {b.system_cost_eur_per_mwh:.1f} -> {r.system_cost_eur_per_mwh:.1f} EUR/MWh; offshore "
          f"{b.cap_gw_offwind:.0f}->{r.cap_gw_offwind:.0f} GW, onshore {b.cap_gw_onwind:.0f}->{r.cap_gw_onwind:.0f} GW, "
          f"solar {b.cap_gw_solar:.0f}->{r.cap_gw_solar:.0f} GW, battery {b.cap_gwh_battery:.0f}->{r.cap_gwh_battery:.0f} GWh")
print("\n### spread\n")
print(spread[spread.metric == "system_cost_eur_per_mwh"].to_string(index=False))
