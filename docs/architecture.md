# Architecture

CityRisk is an offline-first pipeline. Dev-time feed fetchers (`feeds/`) cache CISA KEV, FIRST EPSS, NVD and MITRE ATT&CK for ICS under `data/feeds/` with a checksummed manifest. A seeded generator (`generator/`) builds a synthetic city that validates against the frozen v1 JSON Schemas in `schemas/`. Data enters the engine only through adapters (`AssetSource`, `VulnSource`, `TelemetrySource`). A pure-Python engine (`engine/`, importing nothing from `api/`, `web/`, `llm/` or `ml/`) then computes, on a `CityState`:
- local exploit probability;
- Monte Carlo attack reachability;
- a time-stepped 24 h dependency cascade;
- impact in person-hour-equivalents;
- city risk and the gateway value `G` used for ranking;
- what-if deltas with common random numbers.

A FastAPI layer (`api/`) exposes those outputs with a provenance badge on every number. A React dashboard (`web/`) only displays them. Model artefacts and replay series come from the external ML collaborator's drop (`models/`, `data/city/replay/`) and are read-only at runtime. The explainer (`llm/`) renders a template first; an optional LLM is behind a flag.

Full design, diagram and scale path: [`research.md` §4](../research.md#4-architecture). Phase work orders: [`docs/phases/`](phases/). Discrepancies and their resolutions: [`docs/phases/defects.md`](phases/defects.md).
