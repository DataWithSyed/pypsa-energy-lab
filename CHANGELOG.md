# Changelog

All notable changes to this project. Dates are real commit dates.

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
