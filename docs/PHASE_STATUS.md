# PHASE_STATUS

Read this first in every session (see `CLAUDE.md`). Pick the first phase that is not DONE and whose prerequisites are DONE, open its guide in `docs/phases/`, and follow it. Each phase appends its handoff block (master plan §5) below and updates `docs/phases/defects.md`.

| Phase | Branch | Status |
|---|---|---|
| P0 Scaffold | `phase-0-scaffold` | DONE 2026-10-31 |
| P1 Feeds + generator | `phase-1-feeds-generator` | DONE 2026-10-31 |
| P2 Engine core | `phase-2-engine-core` | DONE 2026-10-31 |
| P3 ML drop / P3-INT | `phase-3-ml-integration` | DONE 2026-11-01 (drop verified 12/12; see the P3 block) |
| P4 API | `phase-4-api` | DONE 2026-10-31 |
| P5 Dynamics + planner | `phase-5-dynamics-planner` | PARTIAL 2026-11-01: P5-3 uncertainty, P5-4 planner, `/uncertainty`, `/plan` merged; P5-1/P5-2 (replay, timeline) wait for P3-INT (D-501) |
| P6 Dashboard | `phase-6-dashboard` | IN PROGRESS: mock mode and the real P4 API done 2026-10-31; P5 and P7 routes pending |
| P7 Explainer + compliance | `phase-7-explainer-compliance` | not started |
| P8 Ship | `phase-8-ship` | not started |
| P9 Judge follow-ups (failover twin, lab replay) | `p9-judge-followups` | PARTIAL: Python side built and tested; frontend written but untested (no Node); see the P9 block |

## Blocked

- **P5-1 / P5-2 (replay, LR timeline, `/timeline`, `/replay/*`)** wait for P3-INT (`engine/lr.py`, `tests/fixtures/ml_stub/`, `make ml-verify`) to be merged from `phase-3-ml-integration` into `main` (defects.md D-501). P5-3 (uncertainty) and P5-4 (planner) are done and merged.

## Decisions and follow-ups (as of 2026-11-01)

One list of everything that still needs a decision or handling. IDs point to `docs/phases/defects.md`.

**Decisions for the project owner**
1. **How P3 reaches `main`** (D-501): Manav merges `main` into `phase-3-ml-integration` himself, or the core team merges it on a separate integration branch without touching his. Blocks P5-1/P5-2. A dry run conflicts only in `PHASE_STATUS.md`, `defects.md` and `tests/test_stubs.py`.
2. **Dataset-derived files in git** (D-033): P3 commits `cityrisk_ml_drop.zip` (726 KB) with HAI/MSU replay and calibration parquet. The rule so far keeps these local (`.gitignore`). Decide: keep them out of the repo (local and deploy only), or commit them with attribution under each dataset's licence (HAI: CC BY-SA 4.0). Decide before P3 merges.
3. **Rate limit for the demo** (D-614): one dashboard session uses close to 60 requests a minute. Keep 60/min, or raise the default (`CITYRISK_RATE_LIMIT`).
4. **Organiser questions** (D-035): offline judging or not, hardware, time slot. The answer settles D-406 (Swagger assets) and part of D-033.
5. **Deviations from research.md to acknowledge:** `entry_weight.ot` = 0.0, not 0.15 (D-101). A patch is refused when no vendor fix exists (D-513). Compute-size assumption keys are read-only through the API, and unbounded ones accept up to 10x their configured value (D-402, D-411). City risk is labelled `city_risk`, not "P50" (D-407).

**For the ML collaborator (P3)**
6. Add `models/metrics.json` (and `models/README.md` hashes, `models/splits.json`) per the delivery contract, so `make ml-verify` passes and MODEL badges can appear. Neither the branch nor the zip has `metrics.json` today.
7. Run the CVE model (`cve_xgb`, still pending) with `feeds/cve_list.yaml`. Confirm the MSU gate and trailing smoothing (D-023) and the NVD 2.0 source (D-036).

**For the frontend collaborator (P6)**
8. Add `/uncertainty` (P10/P50/P90; `/city` `band` once computed) and `/plan` (ours vs CVSS-first curves, OT refusals) to the dashboard, and regenerate the typed client from `web/src/api/openapi.json`. Step the budget slider in whole hours (D-509).
9. D-615: the three mypy errors did not reproduce on macOS with a fresh `make setup` (mypy 2.4.1, numpy 2.4.6). Share the versions that fail.
10. D-609 (KEV markers vs replay time axis) waits for P5-2's timeline.

**For the core team (P5, P8)**
11. P5-1/P5-2 once P3-INT is on `main`.
12. P8: Swagger UI assets offline (D-406). Run one uvicorn worker with `--proxy-headers`, and measure memory on the deploy tier (D-412 residual). Persist plans in `make precompute` the way uncertainty is (D-514). A first plan or band for new inputs still holds the engine lock for 2-6 s (D-509 residual). Check the image size (D-034).
13. Watch item: Starlette deprecates `httpx` in its TestClient in favour of `httpx2`. Tests pass; no change yet.
14. Demo wording: planner results come from the synthetic city and the configured control strengths. Say "on our synthetic city", never a real-world percentage (`docs/PERFORMANCE.md`).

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


## P1 — Feed cache and synthetic city generator — DONE 2026-10-31
- Commit: b0b5dc1. Steps: P1-A1 e04f3e4 … P1-A6 0bdb2ea, P1-B1 1695740 … P1-B8 2a7a896. Phase-gate review fixes: P1-R1 6962ef7, P1-R2 fdad5f9, P1-R3 b0b5dc1.
- Acceptance: all green, run from a fresh clone of the branch:
  ```
  CITYRISK_ALLOW_NET=1 make feeds -> kev 1766 (catalog 2026.10.30), attack_ics 104 (collection 20.0),
                                     epss 43 (model v2026.06.15, scores 2026-10-30), nvd 43
  make feeds (offline; also with outbound network denied by sandbox-exec) -> cache verified against manifest
  make seed (demo, cold process)   -> 0.22 s wall (build 0.07 s); same for all four scenarios
  git status after make seed for every scenario -> clean (no diff)
  make lint -> clean | make test -> 146 passed (also with network denied)
  PYTHONHASHSEED 0 / 1 / 12345    -> byte-identical to the committed data
  city profile  -> 600 assets, 1,594 edges, 1,119 dependencies (0.2 s)
  state profile -> 5,000 assets, 13,127 edges, 9,387 dependencies (about 3 s)
  ```
- Produced:
  - `data/feeds/`: `kev.json`, `epss.json`, `nvd.json` (with reference tags), `attack_ics.json`, `cna_cvss.json` (empty fallback), `manifest.json`; `feeds/cve_list.yaml` (43 CVEs, 24 product families).
  - `data/city/{baseline,vendor_compromise,iot_botnet,insider_sldc}/`: `assets.json, dependencies.csv, network_edges.csv, vulnerabilities.csv, vendors.csv, narrative.json, build_meta.json`.
  - Loaders: `feeds.fetch_kev.load_kev()`, `feeds.fetch_nvd.load_nvd()`, `feeds.fetch_epss.load_epss()`, `feeds.fetch_attack_ics.load_attack_ics()`, `feeds.manifest.read_manifest()`.
  - Helpers: `cityrisk.io.read_csv(path, model)` (typed for the strict models), `read_json`; `cityrisk.rng.stream(seed, name)`.
  - Build entry point: `generator.build_city.build(profile, scenario="baseline", seed=None)`.
  - Design config: `config/city_design.yaml`.
- Narrative and anchor IDs (demo baseline; machine-readable in `data/city/baseline/narrative.json`):
  - **Vendor VPN `PWR-001`** (FortiOS family): KEV CVE-2018-13379, CVE-2022-42475, CVE-2023-27997, all ransomware "Known"; `shared_vendor_creds`.
  - **Path 1:** `PWR-001` → `PWR-002` jump host → `WTR-002` water HMI → `WTR-004` Unitronics PLC (CVE-2023-6448, `default_creds`, unpatchable) → `WTR-009` "Water Pump Stn-2" → hospitals `HLT-001`, `HLT-004`, `HLT-006` (single-fed).
  - **Path 2:** `PWR-001` → `PWR-003` power SCADA → 9 substations. A SCADA compromise reaches exchanges `TEL-002`, `TEL-003` and traffic controllers `ICC-007, ICC-009, ICC-010, ICC-011, ICC-012`.
  - **Segment edge:** `PWR-002` → `WTR-002`.
  - **Decoy `ITS-001`:** CVE-2015-9280 (MailEnable), CVSS 10.0, EPSS 0.018, not in KEV, no path into OT.
  - **Replay targets:** HAI → `WTR-009`; MSU → `PWR-015` "Substation-07".
  - **Anchors:** dual-fed hospital `HLT-002`; diesel hospital `HLT-008` fed by `PWR-018` (restore 6 h, diesel 8 h).
- Demo counts for the runtime budget (§10.10 estimated ~260 edges / ~150 dependencies): 90 assets, **161 network edges, 168 dependencies**, 32 vulnerabilities.
- `feeds/cve_list.yaml` sent to the ML collaborator: **not yet**. Send it with `config/assumptions.yaml` (seed, lr_bins, lr_clip); the P3 contract needs both.
- Deviations from research.md: D-105 (ATT&CK T0812 absent from collection 20.0), D-113 ("single-fed" read as single power and single water feed). D-101 is open (the §16.2 "≤ 1 %" threshold; decision at P2).
- Defects: opened D-101…D-116; verified D-012, D-013, D-103…D-116; D-102 RESOLVED (P2 completes it); D-101 OPEN.
- Open for next phase (P2):
  - **D-101 needs your decision before P2's ranking tests.** The OT entry weight 0.15 makes "remove IT→OT edges → OT loss ≤ 1 %" impossible and weakens the "segment jump host → HMI" demo beat (approximate review numbers in D-101).
  - `engine/rng.py` re-exports `cityrisk.rng.stream` (D-102). Load CSVs with `cityrisk.io.read_csv`, then the models.
  - ATT&CK IDs come from `data/feeds/attack_ics.json`. T0812 is absent, so map default credentials to T0859 (D-105).
  - Assets with neither CVEs nor floor weaknesses (hospitals, directory/file servers, signal controllers) have p_local 0 and fail only through cascades.
  - Two historian CVEs carry CVSS v4.0 scores in `cvss_base` (vector shows the version, D-111).
  - Editing `config/assumptions.yaml`, `profiles.yaml` or `actions.json` does not touch `data/city/` (D-114). Changing any generator input requires `make seed` for all four scenarios and committing the result.
  - GitHub Actions status is still unconfirmed (D-009); the repo is private.

---


## P2 — Engine core (test-first against the §16 oracle) — DONE 2026-10-31
- Commit: d23517c. Steps: P2-1 5df6401 (oracle tests, written first and failing with ModuleNotFoundError) … P2-10 dcfbeae. Phase-gate review fixes: P2-R1 4ef8316, P2-R2 651ade5, P2-R3 d23517c.
- Acceptance: all green, run from a fresh clone of the branch:
  ```
  pytest tests/test_fixture.py        -> every §16.1 row: analytic exact, Monte Carlo within 3 SE
     MC on mini_city: P(A,B,M) 0.906/0.434/0.299; city risk 107.9 ± 1.4 (107.4); G(A,B,M) 104.9/86.8/3.0;
     segment -70.3 % (-70.4), patch M -2.8 %, unidirectional -80.4 %
  pytest tests/test_ranking_demo.py   -> green on demo (KEV VPN G about 230,000x the CVSS-10 decoy)
  make bench (demo, cold)             -> startup 3.0 s (target < 20 s); worst what-if p95 0.21 s
                                         (target < 1.0 s); G exact for all 90 assets
  mypy --strict engine cityrisk       -> clean | make lint -> clean
  make test                           -> 221 passed (also with outbound network denied)
  engine/ imports nothing from api/web/llm/ml/feeds/generator, transitively (test_architecture.py)
  make seed after P2                  -> no diff in data/city (P2's assumptions change does not touch it, D-114)
  ```
- Produced (P4 wraps exactly these):
  - `state.CityState.from_dir(path, assumptions, predictions=None) -> CityState`. Overrides: `override_p_local(asset_id, v)`, `override_edge_factor(edge_index, v)`. `trace(asset_id) -> LikelihoodTrace`; `mc_trials` comes from profiles.yaml.
  - `attack_mc.run(state, trials=None, seed=None) -> MCResult(compromised, P, trials, seed, badges)`; `attack_mc.top_paths(state, target, k=3) -> list[AttackPath(hops[Hop(asset_id, p_local, f_in, attack_ids)], prob)]`.
  - `cascade.cascade(state, down0[U,V]) -> hours_lost[U,V]`; `impact.impact(state, hours_lost) -> [U]`.
  - `risk.evaluate(state, trials=None, seed=None) -> RiskResult(city_risk, city_risk_se, P, impact_single, R, trials, seed, badges)`; `risk.city_risk(...) -> float`.
  - `risk.gateway_values(state, trials=None, seed=None, assets=None) -> GatewayResult(G, G_se, exact_mask, computed, badges)`; `risk.ranked_gateway_values(state, risk_result, top_n, must_include=None)`; `risk.urgency_bands(G, assumptions) -> list['24h'|'7d'|'30d']`.
  - `whatif.ActionInstance(id, target)` with targets `ASSET:CVE`, `SRC->DST`, `ASSET` or group id. `whatif.apply(state, actions) -> (CityState, [Refusal(action, reason, alternatives)])`; `whatif.run_whatif(state, actions, trials=None, seed=None) -> WhatIfResult(before, after, delta, delta_se, delta_pct, changed_assets, refusals, badges)`. `delta = after - before` (negative means risk removed).
  - `provenance.Badge(kind, detail)`; every result dataclass has `badges: dict[field, Badge]`; `unbadged_numeric_fields(obj)` for P4's badge walker.
  - `config/attack_map.yaml` (ATT&CK IDs, all checked against the cache; T0859 instead of the absent T0812).
- Fixture: seed 42, 5,000 trials (profiles.demo), report checks at 20,000 trials (`tests/test_propagation.py`).
- G is exact for all 90 demo assets; the top-N fallback (`ranked_gateway_values`) exists for larger profiles.
- Deviations from research.md: **`entry_weight.ot` 0.15 → 0.0** (D-101, measured; table in defects.md); cascade recovery rule (D-208); §16.2 test as resolved in D-101; attack map uses T0859 for default credentials (D-105).
- Defects: opened D-201…D-214. Verified D-009 (user confirmed GitHub Actions green), D-015–D-021, D-101, D-102, D-201–D-211, D-213, D-214. **D-212 OPEN:** the city profile (600 assets) misses the runtime budget: startup 146 s with top-25 G, what-ifs about 0.9 s.
- Open for next phases:
  - P4: serve the `demo` profile (D-212). `/whatif` p95 must be measured per action type (the slow type is `backup_upgrade`, now 0.21 s p95). Keep one process-wide `CityState` per scenario; the impact cache is process-local.
  - P4/P7: `CityState.trace(asset_id)` gives the "why" trace (contributions with FEED/MODEL/ASSUMPTION badges, floors, EDR). Refusals carry only alternatives that would change something.
  - P5: apply LR-updated priors with `override_p_local`, and re-apply them after any `apply()` (D-204). Copy before jittering tolerances (D-205). `backup_upgrade` what-ifs take the exact fast path, which matters for the planner's dependency candidates.
  - P5: two historian CVEs are CVSS v4.0 in `cvss_base` (D-111); the CVSS-first baseline ranks them with v3.1 scores.
  - P8: LIMITATIONS must state the D-101 default (OT entered only via modelled network paths; insider access via scenario and the assumption slider).

### P2 follow-up — D-212 closed (2026-10-31)
- Exact speed-ups (cascade gathers + event skipping, memoised Monte Carlo), bit-identical to the previous engine: `tests/test_cascade_equivalence.py`.
- demo: full compute 0.7 s, worst what-if p95 0.06 s. city (600 assets): exact G for all assets 56 s (precompute), worst what-if p95 0.53 s. state (5,000): no runtime claim.
- What may be claimed, and how to word it: `docs/PERFORMANCE.md`. Reproduce: `make bench`, `make bench-city`.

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
  edges / 10 bins** per the contract and D-022 — logged as D-302, research.md left unedited.
  The MSU gate (D-023) is an addition §9 lacks.
- Defects: opened D-301, D-302; verified D-022, D-023, D-024, D-301, D-302.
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

---

---


## P3-INT — ML drop verified and swapped in — DONE 2026-11-01

- Commit: this commit (drop produced on Kaggle 2026-10-31, seed 42)
- Acceptance:
  ```
  make ml-verify DROP=.                  -> 12/12 checks passed
                                            drop matches the delivery contract.
  make ml-verify DROP=tests/fixtures/ml_stub -> 12/12 checks passed
  make test                              -> 400 passed
  make lint                              -> clean | mypy engine -> 13 files, no issues
  ```
- **Measured results** (full record, with limitations, in `docs/RESULTS_P3_ML.md`):

  | Model | Metric | Value | Baseline | Lift | Gate |
  |---|---|---|---|---|---|
  | `hai_if` | PR-AUC on `test4-5` | 0.217184 | positive rate 0.007961 | 27.3x | PASSED |
  | `msu_rf` | macro-F1 on 3 held-out files | 0.594942 | — | — | PASSED |
  | `msu_rf` | Attack-vs-rest PR-AUC | 0.828287 | Attack rate 0.690623 | 1.20x | PASSED |
  | `cve_xgb` | PR-AUC on 2024 | 0.348142 | base rate 0.002678 | 130x | PASSED |

  All three gates passed, so all three may carry a `MODEL` badge. LR tables exist for `hai_if`
  and `msu_rf` (the CVE model feeds `likelihood.py` directly, not the LR path).
- Committed from the drop (the contract's "In git = yes"): `models/lr_table.json`,
  `metrics.json`, `splits.json`, `ENV.json`, `cve_model_predictions.json` (all 43 CVEs in
  `feeds/cve_list.yaml`), `README.md` (sha256 of all 21 artefacts) and `MODEL_CARD.md` stamped
  with the measured numbers. Replay parquet, calibration parquet and `cve_xgb.json` stay
  git-ignored (D-033).
- HAI tag list used: `P3_FIT01`, `P3_LCP01D`, `P3_LCV01D`, `P3_LH`, `P3_LIT01`, `P3_LL`,
  `P3_PIT01` (7 tags; `P4_FEEDERS` was left empty this run).
- MSU `marker` strings found: `Attack`, `Natural` — **no `NoEvent`** in this mirror, so macro-F1
  is a three-class metric over two classes and the Attack-vs-rest PR-AUC is the figure that
  reflects use. Held-out files: `data4`, `data5`, `data10`.
- Environment: python 3.13.15, numpy 2.1.3, pandas 2.3.3, scikit-learn 1.6.1, xgboost 3.4.1,
  joblib 1.6.0, shap 0.52.0, Linux-6.18.55+, seed 42.
- Defects: opened and verified D-303 (HAI mirror reports 79 tags; the exact-count assertions
  hard-failed a good drop). D-001 now proven — `make ml-verify` PASSes on the first real drop.
- Open for P5:
  - `engine.lr.lookup(table, model, score)` is the only entry point; never re-implement the
    binning and never load a joblib model (D-025).
  - Replay series are **not in git**: unpack them from the drop, or run against
    `tests/fixtures/ml_stub/`. HAI replay files are `hai_test4`/`hai_test5`; MSU are
    `msu_data4`/`msu_data5`/`msu_data10`.
  - Mean LR the tables apply on held-out data: HAI 3.18-4.04 on attack rows vs 1.18-1.23 on
    normal; MSU 1.62-1.78 vs 1.02-1.05. Both rebuild from their calibration files to 0.0.
  - D-033 is still open: the licence decision for shipping dataset-derived replay series is due
    before P8-3.

---


## P4 — FastAPI surface with provenance on every number — DONE 2026-10-31
- Commit: 6ad4ee1 (+ this handoff). Steps: P4-1 48ea865 (engine helpers, tests written first and failing on import), P4-1..P4-5 c21d831 (app factory, middleware, badged models, routes, OpenAPI export: one commit, because the routes, the stub removal and the OpenAPI sync test only pass together), P4-6 2b0b313 (CI + API import rule). Gate-review fixes: P4-R1 fbd11e7, P4-R2 6ad4ee1.
- Acceptance: all green, run from a fresh clone of the branch (`make setup` installs `limits`, no `slowapi`; fastapi 0.162.0, pydantic 2.14.2):
  ```
  make lint    -> ruff clean; mypy --strict engine api clean (32 files)
  make test    -> 485 passed (smoke included; CI sets CITYRISK_SKIP_PERF=1 for the p95 test only)
  make smoke   -> 124 passed: every route 200 + valid body; badge walker over every response,
                  including numbers under session/request overrides (kinds, ASSUMPTION keys, FEED
                  dates); route coverage from the OpenAPI paths (13 operations); narrative segment
                  PWR-002->WTR-002 delta -20.4 %; WTR-004 patch refused with 3 alternatives;
                  p95 of 20 what-ifs < 1 s; all 3 scenarios change city risk; session overrides
                  cookie-scoped, reach what-ifs, YAML untouched; locked keys, bounds, NaN/Infinity;
                  CORS, 429, 413, 500 readable by the UI, headers, log forging, telemetry off,
                  engine caches only touched under the lock; OpenAPI file in sync
  make bench   -> demo worst what-if p95 0.069 s (target < 1.0 s)
  outbound network denied by the OS (sandbox-exec): smoke suite green; uvicorn starts in 3.1 s
  for all four scenarios (target < 20 s) and serves /api/health, /api/docs, /api/whatif (0.06 s)
  mutation checks: no lock, no re-check, sync health, series shifted by one step -> each fails
  ```
- Produced:
  - Base URL `http://localhost:8000/api` via `make run` (regenerates `web/src/api/openapi.json`, then uvicorn with `--no-access-log`; the API logs one line per request with its request ID). Docs `/api/docs`, `/api/redoc`; schema `/api/openapi.json`.
  - Number/Badge shape: `{"value": float, "badge": {"kind": "FEED"|"MODEL"|"GRAPH"|"ASSUMPTION"|"SYNTHETIC", "detail": str}}`. Bare numbers only for `asset_id, lat, lon, rank, count, *_at, seed, *_ms, version, schema_version, trials`. Under session or request overrides, GRAPH details end with `; session overrides: <keys>` / `; request overrides: <keys>`.
  - Routes (all under `/api`): `GET health, city, assets?sector=&sort=gateway_value|p|impact&limit=, assets/{id}, graph?kind=dependency|network, paths/{id}?k=, cascade/{id}, scenario/{name}, assumptions, model-card`; `POST whatif {actions:[{id,target}], assumption_overrides?, scenario?}`; `PUT assumptions {key: number}` (merges into the session), `DELETE assumptions` (reset). Read routes take `?scenario=`; `/scenario/{name}` is a stateless read (it does not switch the served scenario). `rank` in `/assets` is the position in that response, not the city-wide G rank.
  - Env vars (`api/settings.py`): `CITYRISK_PROFILE` (demo), `CITYRISK_SCENARIO` (baseline), `CITYRISK_DATA_DIR` (data/city), `CITYRISK_CORS_ORIGINS` (http://localhost:5173; `*` refused), `CITYRISK_RATE_LIMIT` (60/minute per client IP across routes; `off`; `/api/health` exempt), `CITYRISK_SESSION_CAP` (256), `CITYRISK_RESULT_CACHE` (16), `CITYRISK_MAX_PATHS_K` (10), `CITYRISK_MAX_BODY_BYTES` (65536), `CITYRISK_COOKIE_SECURE` (0), `CITYRISK_COOKIE_SAMESITE` (lax).
  - Headers on every response, errors included: `X-Data-Provenance: synthetic`, `X-CityRisk-Profile`, `X-CityRisk-Seed`, `X-Request-ID`; exposed to the browser with `Retry-After`.
  - Scenario directories served: `data/city/{baseline, vendor_compromise, iot_botnet, insider_sldc}` (90 assets each).
  - Engine additions (additive, tested): `cascade.cascade_series`, `risk.gateway_deciles`, `likelihood.confidence`, `whatif.candidate_actions`, `CityState.with_assumptions`.
- Deviations from research.md: none in the model. API decisions: compute-size keys are read-only through `PUT /assumptions` (D-402); confidence edge cases (D-403); `city_risk` is not labelled P50 until P5's band exists (D-407); unbounded assumption keys accept up to 10x their configured value (D-411).
- Dependencies: `slowapi` removed (it silently limited nothing under FastAPI 0.162, D-409); `limits>=5.8,<6` added; `fastapi>=0.162,<0.163` and `pydantic>=2.14,<2.15` pinned (D-410). `make lint` now type-checks `api/`.
- Defects: opened D-401…D-416. Verified D-026, D-027, D-028, D-401–D-405, D-407–D-416. **D-406 OPEN** (P8: Swagger UI assets load from a CDN in the browser). D-412 has a residual for P8.
- Open for next phases:
  - P5: add `/timeline`, `/replay/*`, `/uncertainty`, `/plan` as routers in `api/routers/`, listed in `api.main.ROUTERS`; `test_every_api_route_is_exercised` will fail until each is in the smoke suite. Fill `CityOut.band` (P10/P50/P90) and `threat_level`. `whatif.candidate_actions` is the planner's candidate list. Wrap every engine call in `api.deps.ENGINE_LOCK`; the cache-guard test will catch a miss.
  - P6: generate the TypeScript client from `web/src/api/openapi.json`. Sessions are an HttpOnly cookie: call with `credentials: "include"` (CORS allows credentials for listed origins) or proxy `/api` through Vite. Use the assumption table's `minimum`/`maximum` for slider ranges. Show `X-Request-ID` on errors.
  - P7: add `/explain`, `/compliance`, `/report/incident-draft` the same way. `/assets/{id}` already returns the likelihood trace and the controls with refs from `controls.json`.
  - P8: one uvicorn worker (sessions, results and the limiter are per process), `--proxy-headers` behind Render so the limit keys on the caller, `CITYRISK_CORS_ORIGINS` set to the UI origin. If UI and API are on different sites (two `*.onrender.com` subdomains count as different sites), set `CITYRISK_COOKIE_SECURE=1` and `CITYRISK_COOKIE_SAMESITE=none`. Measure memory on the deploy tier (D-412: the engine impact cache can grow to about 300 MB under many distinct overrides). Decide D-406.
  - Watch item: Starlette warns that `httpx` in its TestClient is deprecated in favour of `httpx2`. Tests pass today; no dependency change made.

---


## P6 — Dashboard — mock mode and the real P4 API DONE 2026-10-31 (P5 and P7 routes pending)
- Branch `phase-6-dashboard`. Commit 1 is the mock-mode milestone (17e1184); commit 2 merges `main` (P4) and moves the dashboard onto the real API. The user chose few commits instead of one per step.
- Acceptance, run in `web/` from a clean `npm ci` (npm 10, Node 20 lockfile) and in the repo venv:
  ```
  npm run lint && npm run format:check && npm run build   -> clean; bundle about 417 kB gzip (< 2 MB); real build ships no mock code
  npm test                                                -> 48 passed (every fixture validated against the OpenAPI schemas,
                                                             adapters on real responses, Num, layout, chartData, client, App integration)
  npm run e2e (mock)                                      -> 10 passed
  E2E_API=real npm run e2e (make run + dev:real)          -> 9 passed, 1 skipped (replay is a P5 route): GRAPH mark on city risk,
                                                             FEED mark on a CVE row, segment what-if -20.4 %, every number has a mark,
                                                             Sources switch, graph views, scenario switch, activity, offline
  make smoke / pytest -m "not docker"                     -> see the numbers in the commit message
  ```
- Produced: typed client + TanStack hooks + SSE hook (`src/api`); `types.gen.ts` generated from `openapi.json`; adapters from wire to view models (D-604); scenario chosen per request (D-611); `Num` + shape provenance mark (D-602); panels from the wireframe; asset drawer (Overview, Flaws, Paths, Cascade, Why, Fixes with on-demand comparison, Explain); activity page; mock API recorded from the real API in-process (D-612, `python web/mock/record_snapshot.py`).
- Change in `api/` (additive, user approved, D-613, **P4 owner please review**): `G_share` and `cvss_max` on assets, `G_share` on top gateways, `GET /api/actions`; 4 new tests in `tests/test_api_smoke.py`; `web/src/api/openapi.json` regenerated.
- Dependencies added beyond the guide: vitest, @testing-library/react, @testing-library/jest-dom, jsdom (unit tests); react-markdown (model card); prettier, eslint-config-prettier; @types/geojson. CI gets one appended step, `npm test`. No Python dependency changes.
- Defects: opened D-601…D-615. **OPEN:** D-609 (KEV markers vs replay axis, P5), D-614 (rate limit vs one dashboard session, P8: set `CITYRISK_RATE_LIMIT` >= 240/minute or `off`), D-615 (`mypy engine api` reports 3 errors on unmodified main in a fresh venv: engine owner). D-610 notes the one unresolved gap: `reach` is not served, so the Why tab stops at the local chance and the final chance.
- Not done yet: `/plan`, `/timeline`, `/replay/*`, `/uncertainty` on real data (P5); `/explain`, `/compliance` (P7); light theme (colours are CSS variables); a real-mode e2e for the plan and replay once P5 lands.
- Next for P6 when P5 lands: merge `main`, `npm run gen:api`, replace the hand-typed `Plan`/`Timeline`/`Uncertainty` types with generated ones, drop the `E2E_API=real` skip for replay, re-record the mock with `record_snapshot.py`.

## P5 — Dynamics and planner — PARTIAL 2026-11-01 (P5-3, P5-4, routes merged; P5-1, P5-2 pending D-501)
- Commits: P5-3 1388962 (uncertainty, test-first), P5-4 d95c23b (planner, test-first), P5-5 96ba840 (`/uncertainty`, `/plan`, `/city` band), P5-R1 c2a04b2 (gate-review fixes), 00c6e7f (merge of `main` with P6).
- Acceptance for the merged part, run locally on the merged code: ruff and `mypy --strict engine api` clean; `make test` 535 passed; web lint, build and 48 unit tests green. Planner on demo: 5.6 s (target < 20 s). Startup including the default plan: 7.7 s (target < 40 s). `/whatif` p95 unchanged.
- Produced:
  - `engine/uncertainty.py`: 40 outer draws (p_local, f ~ Beta(mean, 20) by inverse CDF from fixed uniforms; tolerance x U(0.7, 1.3)) x 1,000 inner trials, giving P10/P50/P90 for P, Impact({a}) and city risk. Demo: 9.8M / 16.6M / 29.6M PHE around a 17.9M point estimate; 3.1 s. Cache: `<CITYRISK_CACHE_DIR, default data/city/cache>/<scenario>/uncertainty.json`, keyed by an input hash (`make precompute` in P8 should build it).
  - `engine/planner.py`: greedy risk removed per hour vs a CVSS-first baseline under `planner.budget_hours` (40 h). The OT rule and no-fix refusals come first, with alternatives tagged `compensating_for`. Exact by construction: each step equals a full what-if. On the synthetic demo city at 40 h, ours removes 99.9 % of modelled risk in 21 steps and CVSS-first 41.4 % (only 8 of 32 CVEs are patchable).
  - Routes: `GET /api/uncertainty?scenario=` (computed on demand and cached; `cached`, `computed_at`), and `POST /api/plan {budget_hours?, scenario?}` (ours/baseline steps, both curves as `[{hours, city_risk}]`, `ot_refusals`, `candidates_considered`). The budget is rounded down to whole hours, which is exact, and capped at 400. `/city` and `/scenario` fill `band` when an uncertainty run exists. `CITYRISK_CACHE_DIR` env var.
  - Engine additions: `risk.unique_rows` (exact, about 30x faster than `np.unique(axis=0)`; engine outputs bit-identical to before), a no-fix patch refusal in `whatif`.
- Threat-level thresholds (for P5-2): `threat_level_ratios` elevated 1.1, high 1.3; `/city` still reports `baseline`.
- Deviations: D-513 (no-fix refusal), D-514 (only the served scenario's default plan is precomputed).
- Defects: opened D-501…D-514; D-501 OPEN (blocks P5-1/P5-2); D-509, D-514 carry P8 follow-ups.
- Open for next: P5-1 replay adapters and P5-2 LR timeline on `engine.lr` and the stub drop, then `/timeline`, `/replay/*`, live `threat_level` in `/city`, `test_hai_attack_raises_p`, `test_lr_update_monotone`, `test_sse_stream`.


## P9 — Judge follow-ups: failover twin and lab replay — DONE 2026-11-01 (PR pending CI)
- Commits: the `P9-*` commits on `p9-judge-followups` (see `git log main..p9-judge-followups`)
- Acceptance:
  - Python: `ruff check .` clean; `mypy engine api` clean; `tests/test_failover_twin.py` 7 passed; `tests/test_lab.py` 10 passed; `tests/test_api_twin.py` 5 passed (twin route, lab route, fixture coverage).
  - Full suite before the review fixes (`CITYRISK_SKIP_PERF=1`): 620 passed, 3 failed, 2 skipped. The failures: `test_every_number_has_badge` (mine: twin and lab ASSUMPTION badge details were not an allowed form; fixed to `config/twin.json: <key>` and `config/lab_events.yaml: <key>`, and the prefixes added to the smoke walker) and `test_health` / `test_startup_offline_under_20s` (startup 23-96 s against a 20 s limit on this Windows machine; not caused by P9). Re-run on the badge-fixed code (smoke, twin, lab, architecture, config): 168 passed, 2 failed (only the two startup-time checks).
  - Frontend (Node 20.18.1, portable, `npm ci`): `tsc -b` exit 0, `eslint .` exit 0, `prettier --check` clean, `vitest run` 48 passed (7 files, includes the 'provenance mark beside every number' test with the new panel). `npm run build`, `gen:api` and the Playwright e2e suite were not run. The TwinCard and LabAttack panel were type-checked and rendered inside `App.test.tsx`, but not clicked in a real browser.
  - `test_plan_runtime` (limit 20 s) fails on this Windows machine at about 85 s, **on `main` and on this branch alike** (pre-existing; measured with the branch's tracked changes stashed). Use `CITYRISK_SKIP_PERF=1`; the 20 s figure needs a faster machine.
- Produced:
  - Failover twin (what-if only, not a planner action): `config/twin.json` (`failover_restore_hours` 2, `effort_hours` 6, both ASSUMPTIONs), `engine/twin.py` (`apply_twin`, `run_twin_whatif`), `engine/whatif.py::compare_states` (extracted from `run_whatif`, same numbers), `cityrisk.config.load_twin`, `POST /api/twin`, `api/routers/twin.py`, asset-drawer `TwinCard` in `web/src/sheet/AssetSheet.tsx`, mock handler and `web/mock/fixtures/twins.json` (recorded from the real engine, all 90 assets).
  - Lab replay (recorded, never live): `scripts/lab/` (`plc_sim.py`, `attacker.py`, `record.py`, `README.md`), `config/lab_events.yaml`, `data/lab/lab_attack.json` + `manifest.json`, `engine/lab.py` (`load_recording`, `lab_timeline`), `cityrisk.config.load_lab`, `GET /api/lab`, `api/routers/lab.py`. Dashboard: `web/src/panels/LabAttack.tsx` (section `#lab` in `App.tsx`), `useLab`, `api.lab`, mock `web/mock/fixtures/lab.json` (recorded from the real route).
  - `config/actions.json`, the planner, `/api/plan` and `/api/actions` are unchanged; precomputed results are unchanged.
- Deviations from research.md: D-901 (a "digital twin" is built as a what-if failover action; §9.6 lists it as not built), D-902 (lab attack is a recording; event LRs are hand-set ASSUMPTIONs, no MODEL badge).
- Shared files touched: `tests/test_api_smoke.py` (documented-route count 16 to 18, `/api/twin` and `/api/lab` covered, both added to the badge walker), `web/src/api/openapi.json` (regenerated with `python -m api.openapi_export`), `web/src/api/types.ts`, `web/src/api/client.ts`, `web/src/api/hooks.ts`, `web/mock/handlers.ts`, `api/main.py`, `api/schemas.py`, `cityrisk/config.py`, `docs/phases/defects.md`. Dependencies added: none.
- Defects: opened D-901, D-902 (both RESOLVED; see `defects.md`).
- Open for next:
  - Regenerate `web/src/api/types.gen.ts` with `npm run gen:api` once Node is available (it already lagged `openapi.json` for `/plan`, `/uncertainty`, D-604), then replace the hand-typed `TwinOut` and `LabOut`.
  - When P5-1/P5-2 land, fold the lab timeline into `/timeline` or keep `/api/lab` as is.
  - Demo wording: the twin and the lab numbers are ASSUMPTIONs on the synthetic city; say "recorded", "modelled replica", never "live" or "validated".
  - The lab recording regenerates byte-identically with `python -m scripts.lab.record`; re-record only when `scripts/lab/attacker.py` changes.
  - Review fixes (reviewer agent): `/api/lab` cache now keyed on override values and the recording sha256; a bad LR gives 422; `read_victim_log` validates events; the toy PLC survives malformed requests.
  - The real two-VM VirtualBox recording was not made (decision: the in-process recording is enough); the recipe is in `scripts/lab/README.md`.
