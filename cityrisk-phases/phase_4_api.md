# Phase 4 — FastAPI surface with provenance on every number

**Goal:** a typed REST API under `/api` that exposes exactly the P2 engine outputs, with a `Badge` on every numeric field, OpenAPI docs judges can open, and a smoke suite. The API computes nothing itself; it wraps `CityState` and the engine functions.

**Owner:** B. **Budget:** 2–3 hours. **Spec:** §4.1, §13, §0.2 badges.

## Prerequisites
- P2 DONE (`engine/` functions and their signatures recorded in `docs/PHASE_STATUS.md`).
- P1 `data/city/` and `data/feeds/manifest.json` present.

## Scope
**In:** `api/main.py`, routers, pydantic response models with badges, startup precompute, CORS/rate limit/provenance header, smoke tests, OpenAPI export for P6.
**Out:** `/timeline`, `/replay/*`, `/uncertainty`, `/plan` (P5 adds them to this app); `/explain`, `/compliance`, `/report/incident-draft` (P7).

## Deliverables
```
api/
  main.py            app factory, lifespan precompute, middleware
  deps.py            get_state(), get_assumptions(), session override store
  schemas.py         response models: Number {value, badge}, AssetOut, CityOut, PathOut, CascadeOut, WhatIfOut, HealthOut
  routers/health.py  city.py  assets.py  graph.py  paths.py  cascade.py  whatif.py  scenario.py  assumptions.py  model_card.py
  openapi_export.py  writes web/src/api/openapi.json for the P6 client
tests/test_api_smoke.py (marker: smoke)
```

## Steps

### P4-1 App factory and lifespan
`create_app(profile="demo", scenario=None)`. On startup: `CityState.from_dir`, run `attack_mc.run`, `cascade`, `city_risk`, `gateway_values`, `top_paths` for all assets → store in `app.state.results`. Log the timings (P2 bench targets). The app must start with network disabled.

### P4-2 Middleware
- CORS allow-list from `CITYRISK_CORS_ORIGINS` env (default `http://localhost:5173`).
- Rate limit 60 req/min per IP (`slowapi`, added to deps in P0), read from env `CITYRISK_RATE_LIMIT` (default `60/minute`; `off` disables it). The test app factory sets `off`: the smoke suite alone (every route plus 20 `/whatif` calls for p95) exceeds 60 requests a minute from one client and would get 429s (D-027). `test_rate_limit` re-enables a low limit and asserts a 429.
- `X-Data-Provenance: synthetic` header on every response; `X-CityRisk-Profile`, `X-CityRisk-Seed`.
- Request IDs in logs. No request body is ever logged.

### P4-3 Response models — the badge rule
`Number = {value: float, badge: {kind: FEED|MODEL|GRAPH|ASSUMPTION|SYNTHETIC, detail: str}}`. **Every numeric field in every response model is a `Number`**, not a bare float, except IDs, counts of list items and timestamps. `tests/test_api_smoke.py::test_every_number_has_badge` walks each JSON response recursively and fails on any bare numeric leaf outside an allow-list (`asset_id`, `lat`, `lon`, `rank`, `count`, `*_at`, plus the metadata fields `seed`, `*_ms`, `version`, `schema_version`, `trials`, which describe the run rather than the city, D-028). Anything derived from the engine, including `G` deciles and edge `f` in `/graph`, is a `Number`.

### P4-4 Endpoints (§13)
| Route | Returns | Engine call |
|---|---|---|
| `GET /api/health` | status, version, profile, seed, manifest sha, models_loaded[], startup_ms | lifespan state |
| `GET /api/city` | sector counts; `city_risk` P50 (+ band if P5 cached, else `band: null`); top 5 by `G`; threat_level (static `baseline` until P5) | `risk.city_risk`, `risk.gateway_values` |
| `GET /api/assets?sector=&sort=gateway_value|p|impact&limit=` | list of `AssetOut` (id, name, sector, zone, lat, lon, `P`, `G`, `R`, urgency, confidence, top_driver) | precomputed |
| `GET /api/assets/{id}` | record + vulns (with FEED badges from manifest) + weaknesses + `P`, `G`, `R` + `LikelihoodTrace` + top paths + applicable controls (from `controls.json`) | precomputed + `likelihood.trace` |
| `GET /api/graph?kind=dependency|network` | Cytoscape JSON `{elements: {nodes, edges}}` with `G` decile per node and `f` per edge | state |
| `GET /api/paths/{id}?k=3` | paths `[ {hops: [{asset_id, p_local, f_in, attack_ids[]}], prob} ]` | `attack_mc.top_paths` |
| `GET /api/cascade/{id}` | time series 0–24 h of down-node sets at each step + `impact`, `hours_lost` per node | `cascade` on `{id}` |
| `POST /api/whatif` `{actions:[{id, target}], assumption_overrides?}` | `before, after, delta, delta_pct, changed_assets[], refusals[]` | `whatif.run_whatif` (common random numbers) |
| `GET /api/scenario/{name}` | loads `data/city/<name>/` and returns `/city` payload; unknown name → 404 | generator output dir per scenario (D-012), prebuilt by `make seed SCENARIO=<name>` |
| `GET /api/assumptions`, `PUT /api/assumptions` | current table with defaults, ranges, badge keys; PUT changes **session** values only (cookie-scoped store), never the YAML | `cityrisk.config` |
| `GET /api/model-card` | `models/MODEL_CARD.md` as markdown + `models/metrics.json` | file read |

`confidence`: High = any KEV vuln and `exposure_class ∈ {internet, vendor}`; Medium = EPSS only; Low = MODEL/SYNTHETIC `p_source` (§10.8).

### P4-5 OpenAPI export for the frontend
`python -m api.openapi_export` writes `web/src/api/openapi.json`; P6 generates its TypeScript client from it. Run it in `make run`'s prerequisite and in CI; `tests/test_api_smoke.py::test_openapi_in_sync` fails if the committed file differs from the generated one.

### P4-6 Smoke tests (`pytest -m smoke`)
Use `fastapi.testclient.TestClient(create_app(...))` **as a context manager** (`with TestClient(app) as client:`), which runs the lifespan precompute. Do not use `httpx.AsyncClient(app=...)`: the `app=` shortcut was removed in httpx 0.28, and its replacement `httpx.ASGITransport` does not run lifespan events, so `app.state.results` would be empty (D-026). Checks: every route returns 200 with a valid body; `/whatif` on the narrative `segment` action returns `delta < 0`; `/whatif` with `patch_cve` on an unpatchable PLC returns a `refusals[]` entry with alternatives; p95 latency of 20 `/whatif` calls < 1.0 s (§10.10; skip under CI with `CITYRISK_SKIP_PERF=1`); `/scenario/vendor_compromise` changes `city_risk` versus baseline; `PUT /assumptions {mfa_factor: 0.1}` then `/city` differs, and a fresh session sees defaults.

## Acceptance
- `make run` starts offline in < 20 s and `/api/docs` renders.
- `make smoke` green, including the badge walker and OpenAPI sync.
- `make lint` clean; `api/` imports `engine/` but `engine/` still imports nothing from `api/` (`tests/test_architecture.py`).

## Handoff → P5, P6, P7
Record: the base URL and the CORS and rate-limit env vars; the exact `Number`/`Badge` shape; the list of routes P5 and P7 will add to this same app (`/timeline, /replay/*, /uncertainty, /plan, /explain, /compliance, /report/incident-draft`); and the scenario directories built. Update `defects.md`.
