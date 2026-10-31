# PHASE_STATUS

Read this first in every session (see `CLAUDE.md`). Pick the first phase that is not DONE and whose prerequisites are DONE, open its guide in `docs/phases/`, and follow it. Each phase appends its handoff block (master plan §5) below and updates `docs/phases/defects.md`.

| Phase | Branch | Status |
|---|---|---|
| P0 Scaffold | `phase-0-scaffold` | DONE 2026-10-31 |
| P1 Feeds + generator | `phase-1-feeds-generator` | not started |
| P2 Engine core | `phase-2-engine-core` | not started |
| P3 ML drop / P3-INT | `phase-3-ml-integration` | CODE DONE 2026-10-31; awaiting the Kaggle run (see the P3 block) |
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

---

## P3 — ML: trainers, LR table, stub, verifier — CODE DONE 2026-10-31 (drop pending)

**Status nuance.** P3 splits in two. **P3-INT (our side) is DONE and proven**: stub, verifier,
`engine.lr`, tests, CI. **P3-1…P3-5 (the collaborator work order) is written and exercised, but
not yet *run on the real datasets***: the code is verified end-to-end on synthetic fixtures of the
right shape, because HAI, MSU and NVD are not available locally. Until the Kaggle notebooks are
run and a drop is verified, **no `MODEL` badge may appear anywhere** — the committed stub reports
`gate_passed: false` for all three models, which enforces that by construction.

- Commits: 56604e3 (engine.lr), 5b29741 (ml.lr_table), f55a7d9 (ml.common), e97f9b7 (P3-1 HAI),
  903ae20 (P3-2 MSU), 1b79b33 (P3-3 CVE), 48659d9 (P3-INT-1 stub), ad50df3 (P3-INT-2 verifier),
  f19d7aa (P3-INT-3 tests), 0ceb5d6 (P3-5 notebooks + model card)
- Acceptance, run from this branch:
  ```
  make lint                        -> All checks passed! | Success: no issues found in 4 source files
  make test                        -> 124 passed  (79 from P0 + 45 new)
  make ml-verify DROP=tests/fixtures/ml_stub
                                   -> 11/11 checks passed, 1 skipped
                                      drop matches the delivery contract.
  pytest tests/test_ml_splits.py tests/test_lr_table.py -q  -> 45 passed
  mypy --strict cityrisk engine    -> no issues in 7 source files
  ```
- Produced:
  - `engine/lr.py` — **the lookup P5 calls**: `lookup(table, model, score) -> lr`, plus
    `bin_index`, `validate_table`. Pure Python + numpy, imports nothing from `api/`, `web/`,
    `llm/` or `ml/` (D-029). An absent model raises `KeyError` rather than returning a neutral LR.
  - `ml/lr_table.py` — the builder, importing its binning from `engine.lr` so build time and
    lookup time cannot drift (D-022).
  - `ml/common/{windows,splits}.py`; `ml/{hai_anomaly,msu_classifier,cve_model}/train.py`;
    `ml/notebooks/p3_{1,2,3}_*.ipynb`.
  - `scripts/make_ml_stub.py` + the committed `tests/fixtures/ml_stub/` (14 files, 167K);
    `scripts/verify_ml_artifacts.py` behind `make ml-verify`.
  - `tests/test_lr_table.py` (22), `tests/test_ml_splits.py` (23) — including the two tests the
    guide names, `test_msu_group_split` and `test_time_split_no_leak`.
  - `models/MODEL_CARD.md` (§9.5 structure, all three models); CI step verifying the stub.
- Deviations from research.md: §9.4's "10 quantile bin edges" is implemented as **9 interior
  edges / 10 bins** per the contract and D-022 — logged as D-043, research.md left unedited.
  The MSU gate (D-023) is an addition §9 lacks.
- Defects: opened D-042, D-043; verified D-022, D-023, D-024, D-042, D-043.
  D-001, D-014, D-025 stay RESOLVED until the real drop passes `make ml-verify`.
  D-033 unchanged — replay parquet is still git-ignored; the committed stub is generated, not
  dataset-derived, so the licence question does not touch it.
- **Open for the next phase (P5 especially):**
  - Call `engine.lr.lookup(table, model, score)`; never re-implement the binning, and never load
    a joblib model (D-025). A model missing from the table failed its gate — hide its badge.
  - Until the drop lands, point P5 at `tests/fixtures/ml_stub/`: `models/lr_table.json` and five
    replay parquet files, every one carrying `provenance = "SYNTHETIC"`.
  - Replay schemas are fixed: HAI `ts, score, label, label_any`; MSU `row, p_attack_raw, score,
    marker, label`. The stub adds `provenance`; the real drop will not, so read columns by name.
  - `make ml-verify DROP=<dir>` is ready for the real drop today. On arrival: unpack at the repo
    root, `make ml-verify && make test && make smoke`, then commit only the "In git = yes" files
    as `P3-INT: ML drop <date>`.
- **Still to do before P3 is fully DONE (needs Kaggle + the datasets):**
  1. Run the three notebooks on Kaggle with HAI 21.03, the MSU mirror and the NVD/KEV feeds.
  2. In `p3_1`, fill `P4_FEEDERS` from the HAI README (the only value the code deliberately
     leaves blank, so the tag choice is recorded rather than guessed).
  3. Re-run `p3_3` with `feeds/cve_list.yaml` once P1-A6 lands, to emit
     `models/cve_model_predictions.json`.
  4. Verify the drop, then record here: measured metrics, which models passed their gate, the HAI
     tag list, the MSU `marker` strings, the drop date and its `models/README.md` hashes.
