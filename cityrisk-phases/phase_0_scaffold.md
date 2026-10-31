# Phase 0 — Scaffold, schemas, config, rules

**Goal:** a repository in which every later phase has a fixed place to put its work, a fixed data contract to code against, and a `make test` that runs. Nothing in this phase computes risk.

**Owner:** B. **Budget:** 1 hour. **Spec sections:** `research.md` §0, §4, §5, §6, §11, §12.

## Prerequisites
- Empty Git repository, Python 3.11, Node 20, `make`.
- `research.md` copied to the repo root. The `docs/phases/` folder populated with these guides.

## Scope
**In:** repo layout, licence, `CLAUDE.md`, Makefile, pyproject, JSON Schemas + pydantic models for the five data entities, config files with the §11–12 values, `docs/PHASE_STATUS.md`, CI, a sample asset that validates.
**Out:** any feed fetching, any generator logic, any engine code, any UI beyond `npm create vite` output.

## Deliverables (exact tree)

```
cityrisk/
  README.md  LICENSE (Apache-2.0)  CLAUDE.md  Makefile  pyproject.toml  docker-compose.yml  .gitignore  .env.example
  research.md
  config/   assumptions.yaml  profiles.yaml  actions.json  controls.json  scenarios.yaml
  schemas/  asset.schema.json  dependency.schema.json  network_edge.schema.json  vulnerability.schema.json  vendor.schema.json
  cityrisk/ __init__.py  models.py  (pydantic v2 models mirroring schemas/)  config.py (loads + validates config)
  data/     city/.gitkeep  feeds/.gitkeep  geo/.gitkeep  external/.gitkeep   (external/ is git-ignored)
  generator/ __init__.py        (empty, P1)
  feeds/     __init__.py        (empty, P1)
  engine/    __init__.py        (empty, P2)
  ml/        __init__.py  notebooks/.gitkeep   (P3)
  models/    .gitkeep  MODEL_CARD.md (stub)     (binaries git-ignored)
  api/       __init__.py        (P4)
  llm/       __init__.py  templates/.gitkeep   (P7)
  web/       (Vite + React + TS scaffold, P6 fills it)
  tests/     conftest.py  test_schema_valid.py  test_config_loads.py  fixtures/mini_city/.gitkeep
  docs/      PHASE_STATUS.md  phases/  architecture.md (one paragraph + link to research.md §4)
  .github/workflows/ci.yml
```

## Steps

### P0-1 Repository skeleton
1. `git init`, create the tree above, add `LICENSE` (Apache-2.0, year 2026, copyright "CityRisk contributors").
2. `.gitignore`: `data/external/`, `models/*.joblib`, `models/*.json` **except** `models/lr_table.json` (it is small and needed at runtime), `web/node_modules`, `web/dist`, `.env`, `__pycache__`, `.pytest_cache`.
3. Copy `CLAUDE.md` from `docs/phases/CLAUDE.md` to the repo root.
4. `pyproject.toml`: project `cityrisk`, Python `>=3.11`, deps: `pydantic>=2`, `pyyaml`, `numpy`, `pandas`, `networkx`, `scipy`, `fastapi`, `uvicorn`, `jsonschema`, `jinja2`. Dev deps: `pytest`, `pytest-cov`, `ruff`, `mypy`, `httpx`. Configure `ruff` (line length 100) and `mypy --strict` for `engine/` only.

### P0-2 Makefile
Targets, each one line that a human can read:
```
setup      pip install -e .[dev] && cd web && npm ci
lint       ruff check . && mypy engine
test       pytest -q
seed       python -m generator.build_city --profile $(PROFILE)   # P1 implements
feeds      python -m feeds.fetch_all                               # P1 implements
run        uvicorn api.main:app --reload --port 8000               # P4 implements
web        cd web && npm run dev
precompute python -m engine.precompute                              # P8 implements
bench      python -m engine.bench                                   # P2 implements
smoke      pytest -q -m smoke                                       # P4 implements
```
`PROFILE ?= demo`. Targets whose module does not exist yet must fail with a clear "not implemented until P<n>" message, not a Python traceback: create stub modules that print that line and exit 2.

### P0-3 JSON Schemas (§6.1–6.5) — the frozen contract
Write one Draft 2020-12 schema per entity. Field lists are exactly §6; key constraints:

- `asset.schema.json`: `asset_id` pattern `^[A-Z]{2,4}-\d{3}$`; `sector` enum `power|water|telecom|health|transport|iccc_iot|it_support|finance`; `zone` enum `internet|dmz|corp_it|ot_l3|ot_l2|ot_l1`; `purdue_level` 0–5; `exposure_class` enum `internet|vendor|corp_it|ot`; `weaknesses` items enum `default_creds|snmp_misconfig|remote_access_unrestricted|legacy_os|shared_vendor_creds|flat_it_ot`; `life_safety` 0–3; `restore_time_hours` exclusiveMinimum 0; `provenance` object of string→badge enum `FEED|MODEL|GRAPH|ASSUMPTION|SYNTHETIC`. Required: `asset_id,name,sector,asset_type,zone,purdue_level,lat,lon,exposure_class,edr,patchable,patch_window_days,population_served,life_safety,restore_time_hours,provenance`.
- `dependency.schema.json`: `src,dst,dep_type(power|water|telecom|control|data),redundancy_group,tolerance_hours(≥0)`.
- `network_edge.schema.json`: `src,dst,segmentation(flat|vlan|firewalled|unidirectional),mfa,monitored,crosses_zone,protocol`.
- `vulnerability.schema.json`: `asset_id,cve_id(^CVE-\d{4}-\d{4,}$),cvss_base(0–10),cvss_vector,cvss_source(NVD|CNA|CISA),epss(0–1,nullable),epss_percentile,epss_date,epss_model,in_kev,kev_date_added,kev_ransomware(Known|Unknown),fix_available,fix_type(patch|config|upgrade|none),p_source(EPSS|KEV_FLOOR|MODEL|WEAKNESS_FLOOR)`.
- `vendor.schema.json`: `vendor_id,name,remote_access,shared_creds,sbom_format(SPDX|CycloneDX|none)`.

Then `cityrisk/models.py`: pydantic v2 models generated to mirror the schemas (hand-written; keep enums as `Literal`). `tests/test_schema_valid.py` loads each schema, validates one good and one bad sample per entity, and asserts the pydantic model and the JSON Schema agree on the bad samples.

### P0-4 Config files (§11, §12)
- `config/assumptions.yaml`: paste §11 verbatim. Every key gets a one-line comment that is its `ASSUMPTION` badge text.
- `config/profiles.yaml`:
  ```yaml
  demo:  {assets: 90, mc_trials: 5000, sector_counts: {power: 20, water: 16, telecom: 10, health: 12, transport: 12, iccc_iot: 14, it_support: 6}}
  city:  {assets: 600, mc_trials: 5000}
  state: {assets: 5000, mc_trials: 2000, sparse: true}
  ```
- `config/actions.json`: the nine actions of §12.1 with `id, target(vuln|edge|asset|dependency), effort_hours, effect` (effect is a small dict the engine interprets in P2/P5, e.g. `{"set_segmentation": "firewalled"}`, `{"tolerance_hours_delta": 12}`), and `ot_rule_applies: bool`.
- `config/controls.json`: the §12.2 table as `{action_id: [ {"ref": "CERT-In Smart City §6.1", "title": "Implement Multi-Factor Authentication (MFA)", "url": "...", "verified": true}, ... ]}`. Only rows marked verified in §12.2. Anything from the "not re-verified" list is omitted or carries `"verified": false` and the UI will tag it `UNVERIFIED`.
- `config/scenarios.yaml`: three named scenarios `vendor_compromise`, `iot_botnet`, `insider_sldc`, each as a list of overrides the generator applies (which assets gain which weaknesses / exposure). P1 fills the details; here only the keys and an empty override list.
- `cityrisk/config.py`: `load_assumptions()`, `load_profile(name)`, `load_actions()`, `load_controls()`; all validated with pydantic; `tests/test_config_loads.py` asserts every §11 key is present and every `controls.json` ref string matches `^(CERT-In Smart City §\d+(\.\d+)?|CEA Regulations 2026|CISA AA23-335A|ACSC OT Principles 2024|CISA OT Asset Inventory 2025)`.

### P0-5 Docs and CI
- `docs/PHASE_STATUS.md` with the header and a `## P0` block left as "IN PROGRESS".
- `.github/workflows/ci.yml`: `make setup && make lint && make test` on push, with network disabled for tests (`pytest -p no:cacheprovider` plus a `conftest.py` fixture that monkeypatches `socket.socket` to raise, except when `CITYRISK_ALLOW_NET=1`).
- `web/`: `npm create vite@latest web -- --template react-ts`; add `eslint`; add `src/components/Badge.tsx` stub rendering `<span data-badge={kind}>{kind}</span>`. Nothing else.

## Acceptance
- `make setup && make lint && make test` green; `make seed` prints "not implemented until P1" and exits 2.
- `tests/test_schema_valid.py` passes with at least one bad sample rejected per entity.
- `tests/test_config_loads.py` passes; every `controls.json` reference is whitelisted.
- No network access from tests (verify by running with Wi-Fi off once).
- `git log` shows one commit per step `P0-1 … P0-5`.

## Handoff → P1
Append the handoff block to `docs/PHASE_STATUS.md`. Note explicitly: schema version `v1`, and that schemas are frozen — any later change needs a `v2` and a migration note.
