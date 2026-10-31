# PHASE_STATUS

Read this first in every session (see `CLAUDE.md`). Pick the first phase that is not DONE and whose prerequisites are DONE, open its guide in `docs/phases/`, and follow it. Each phase appends its handoff block (master plan §5) below and updates `docs/phases/defects.md`.

| Phase | Branch | Status |
|---|---|---|
| P0 Scaffold | `phase-0-scaffold` | DONE 2026-10-31 |
| P1 Feeds + generator | `phase-1-feeds-generator` | not started |
| P2 Engine core | `phase-2-engine-core` | not started |
| P3 ML drop / P3-INT | `phase-3-ml-integration` | not started (drop from external ML collaborator) |
| P4 API | `phase-4-api` | not started |
| P5 Dynamics + planner | `phase-5-dynamics-planner` | not started |
| P6 Dashboard | `phase-6-dashboard` | not started |
| P7 Explainer + compliance | `phase-7-explainer-compliance` | not started |
| P8 Ship | `phase-8-ship` | not started |

## Blocked

(none)

---

## P0 — Scaffold, schemas, config, rules — DONE 2026-10-31
- Commit: affa836 (step commits P0-1 be70138, P0-2 e05add9, P0-3 70baad5, P0-4 816a261, P0-5 affa836)
- Acceptance: all green, run from a fresh clone of the branch:
  ```
  make setup                 -> exit 0 (.venv; npm ci)
  make lint                  -> All checks passed! | Success: no issues found in 3 source files
  make test                  -> 79 passed (also 79 passed with outbound network denied by sandbox-exec)
  make seed                  -> make seed: not implemented until P1 (exit 2)
  make feeds|bench|precompute|smoke|ml-verify|run -> "not implemented until P<n>" (exit 2 each)
  cd web && npm run lint && npm run build -> clean; react 18.3.1, vite 5.4.21
  mypy --strict cityrisk engine (extra) -> no issues in 6 files
  ```
- Produced:
  - `schemas/*.schema.json` (schema **v1, frozen**) + `schemas/examples/`; `cityrisk/models.py` (strict pydantic mirrors, `ENTITY_MODELS`).
  - `config/assumptions.yaml, profiles.yaml, actions.json, controls.json, scenarios.yaml`; `cityrisk/config.py`: `load_assumptions(path=None)`, `load_profile(name)`, `load_profiles()`, `load_actions()`, `load_controls()`, `load_scenarios()`, `load_assumption_notes()`, `REF_PATTERN`, `RESERVED_SCENARIOS`.
  - `Makefile` targets; stubs for later phases; `tests/conftest.py` network guard.
  - `web/` scaffold with `Badge` stub; CI workflow; `docs/architecture.md`.
- Deviations from research.md: `asset_id` allows 3–4 digits (D-003); assumption keys added for later phases, no §11 value changed (D-006).
- Defects: opened D-037…D-041; verified D-002–D-008, D-010, D-011, D-037, D-038, D-040, D-041 (see `docs/phases/defects.md`).
- Open for next phase (P1):
  - Schemas are frozen at v1: any change needs v2, a migration note and a defects entry.
  - Models are **strict** (no type coercion). The generator must build typed records (`bool`, not `"true"`) and convert CSV values before validating.
  - `make seed` writes `data/city/$(SCENARIO)/` (default `baseline`); `cache` and `replay` are reserved names (D-012).
  - `scenarios.yaml` holds empty override lists for P1-B7 to fill; `controls.json` uses the `actions` / `topics` shape (D-004).
  - `load_assumptions(path)` accepts the fixture-only file P2 needs (D-015).
  - Environment: Python 3.11.0, numpy 2.4.6, pandas **3.1.0** (copy-on-write and string dtype defaults), scipy 1.17.1, pydantic 2.14.2, fastapi 0.162.0, httpx 0.28.1, mypy 2.4.1, ruff 0.17.3, pytest 9.2.0.
  - D-009 stays open until GitHub Actions shows a green run on Node 20.
