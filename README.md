# CityRisk

AI-based cyber-risk prediction and prioritisation for a simulated Mumbai (D3COY 1.0, PS 03).

CityRisk ranks fixes by how much **city-wide** risk they remove, not by CVSS. A seeded synthetic city (power, water, telecom, health, transport, ICCC/IoT) is scored by combining cached KEV/EPSS threat-intel priors, a Monte Carlo attack-reachability simulation and a time-stepped 24 h dependency cascade. Every number in the API and UI carries a provenance badge: `FEED`, `MODEL`, `GRAPH`, `ASSUMPTION` or `SYNTHETIC`.

> Synthetic data. No real infrastructure is scanned.

## Status

Phase 0 (scaffold) — see [`docs/PHASE_STATUS.md`](docs/PHASE_STATUS.md). The specification of record is [`research.md`](research.md); per-phase work orders are in [`docs/phases/`](docs/phases/).

## Quick start (development)

Requirements: Python 3.11, Node ≥ 20, `make`.

```bash
make setup   # creates .venv, installs the Python package with dev deps, runs npm ci in web/
make lint    # ruff + mypy --strict on engine/
make test    # pytest (network disabled inside tests)
```

Targets for later phases (`seed`, `feeds`, `run`, `precompute`, `bench`, `smoke`, `ml-verify`) print `not implemented until P<n>` and exit 2 until that phase lands.

## Licence

Code: Apache-2.0 (see `LICENSE` and `NOTICE`). HAI (CC BY-SA 4.0) and MSU/ORNL (licence unverified) data are never committed.
