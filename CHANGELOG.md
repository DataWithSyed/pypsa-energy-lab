# Changelog

All notable changes to this project. Dates are real commit dates.

## [0.3.0] - 2026-12-17
### Added
- CO2 price sweep (backlog 3): `pypsalab.co2_price` with a checkpointed sequential sweep (battery 0-500 EUR/t, battery + H2 100-1000 EUR/t,
  full hourly 2019), system cost excluding the carbon payment, comparison with the cap sweep's shadow prices
  (interpolated and exact re-solves at the shadow price), CLI `pypsalab co2-price [--exact]`, `figures/co2_price_response.png`,
  `results/co2_price_sweep.csv`, `co2_price_vs_cap.csv`, `co2_price_exact_check.csv`, `docs/CO2_PRICE.md`; 2 new tests (34 in total).
### Findings
- Emissions 89.8 / 60.2 / 44.3 / 22.9 Mt at 0 / 100 / 200 / 500 EUR/t and 6.7 Mt at 1000 EUR/t (battery + H2); resource cost
  67.8 / 70.2 / 75.0 / 89.1 / 111.0 EUR/MWh. H2 is not built up to 500 EUR/t.
- A price equal to a cap's shadow price reproduces the cap's emissions within 0.03 Mt (five checks); gaps of up to 2.6 Mt in the
  interpolated comparison are interpolation error on the convex curve.

## [0.2.0] - 2026-12-07
### Added
- Weather-year comparison: the three headline scenarios (unconstrained, -80% CO2 with battery, zero CO2 with battery + H2) re-run
  for 2015-2019 at full hourly resolution, with the load scaled to the 2019 annual energy and absolute CO2 caps.
- Design-year regret matrix (-80% CO2): every year's build operated in every other weather year with fixed capacities,
  re-optimised dispatch and load shedding at VOLL (25 runs).
- Offshore capacity-factor re-level check for the OPSD offshore-profile saturation in 2015-2017.
- `pypsalab.weather_years`, `scripts/run_weather_years.py` (resumable), `scripts/weather_years_report.py`, `docs/WEATHER_YEARS.md`,
  3 figures, `results/weather_years*.csv`; 6 new tests (32 in total).
- `Config.offwind_cf_scale`; the battery inverter constraint is skipped for fixed-capacity (dispatch-only) runs.
### Findings
- Weather alone moves the optimal system cost by 5.4% (unconstrained), 8.4% (-80%) and 7.7% (zero CO2) of the mean; the technology mix
  moves more (onshore wind 14.9-49.4 GW at -80%). A system built for one year can leave up to 12.5 TWh unserved in another.

## [0.1.0] - 2026-12-06
### Added
- `pypsalab` package: data loader (OPSD 2015-2019 German load and wind/solar capacity factors),
  technology-data v0.16.0 cost loader, single-node German greenfield capacity-expansion model in PyPSA
  solved with HiGHS (onshore/offshore wind, solar, CCGT, OCGT, battery with tied inverter,
  hydrogen chain), CO2 cap / CO2 price options.
- Metrics: optimal capacities, dispatch, curtailment, system cost, CO2, LCOE (plant and dispatched),
  market value and value factor, CO2 shadow price, settlement identity, battery cycles/revenue.
- `pypsalab` CLI: `run`, `sweep`, `plots`.
- CO2-cap sweep across three storage configurations (no storage, battery, battery + H2), results in
  `results/sweep.csv`, figures in `figures/`, write-up in `docs/RESULTS.md`.
- 26 pytest tests (data sanity, cost formulas, model balances, zero-profit and settlement identities).
- Docs: `docs/ASSUMPTIONS.md`, `docs/CI_EXAMPLE.md`.
