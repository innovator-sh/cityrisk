# defects.md — CityRisk discrepancy log

One entry for every discrepancy between a phase guide, `research.md`, and reality (data, libraries, arithmetic). Log it **before** working around it. This file is updated at the end of every phase as part of the handoff (master plan §5); the handoff block lists the IDs opened and verified.

## How to use

- **IDs:** D-001…D-041 are the pre-P0 and P0 series. From P1 on, IDs carry the phase number so parallel branches never collide: P1 → D-101, D-102…; P2 → D-201…; P3 → D-301…; P4 → D-401…; P5 → D-501…; P6 → D-601…; P7 → D-701…; P8 → D-801….
- **New finding:** add a row to the index and a short entry under the current phase's log, using the next free ID in your phase's series. State where it is (file + §), what breaks, the resolution, and the test that will prove it.
- **Status:** `OPEN` = needs a decision or work · `RESOLVED` = guide or spec fixed, not yet proven · `VERIFIED` = the named test passed (add the commit sha) · `WONTFIX` = accepted with a reason (user-visible ones also go into `docs/LIMITATIONS.md`).
- **Severity:** `blocks-demo` · `breaks-test` (a phase's acceptance would fail as written) · `build` (setup, tooling, integration) · `minor`.
- **Dev? = yes:** the resolution deviates from `research.md`. `research.md` is never edited silently; every deviation is listed here and in the phase handoff block.
- **At phase end:** flip each proven item to `VERIFIED <sha>`, and log anything new under that phase's section at the bottom.

## Index

| ID | Phase | Severity | Title | Status | Dev? | Proven by |
|---|---|---|---|---|---|---|
| D-001 | all | build | ML moved to an external collaborator; integration contract | RESOLVED | no | `make ml-verify` PASS on the first drop |
| D-002 | P0 | breaks-test | Population-type fields must be `number`, not `integer` | VERIFIED 70baad5 | no | `test_schema_valid`; mini_city loads |
| D-003 | P0 | build | `asset_id` pattern too narrow for the `state` profile | VERIFIED 70baad5 | yes (§6.1) | `test_schema_valid`; `state` generation |
| D-004 | P0, P7 | build | `controls.json` shape cannot hold non-action rows | VERIFIED 816a261 | no | `test_config_loads`, `test_incident_draft_fields_from_config` |
| D-005 | P0, P1 | build | `city`/`state` profiles had no sector counts | VERIFIED 816a261 | no | `test_config_loads`; P1 city test |
| D-006 | P0, P5 | minor | Constants introduced by later phases | VERIFIED 816a261 | yes (adds keys to §11) | `test_config_loads` |
| D-007 | P0, P3 | build | `.gitignore` would ignore contract JSON files | VERIFIED be70138 | no | `git check-ignore` shows the 5 files tracked |
| D-008 | P0, P6 | build | `create-vite@latest` scaffolds React 19; pins say React 18 | VERIFIED affa836 | no | `npm ls react vite` |
| D-009 | P0 | minor | Spec says Node 20; dev machine runs Node 24 | RESOLVED | no | CI green on Node 20 |
| D-010 | P0, P2 | build | `mypy --strict` fails on untyped scipy/networkx | VERIFIED affa836 | no | `make lint` |
| D-011 | P0 | build | setuptools rejects a flat layout with many top-level packages | VERIFIED be70138 | no | `make setup` |
| D-012 | P0, P1, P4, P5, P8 | build | Scenario/cache directory layout inconsistent across phases | VERIFIED fdad5f9 | no | P1 acceptance; `/scenario` smoke |
| D-013 | P1 | breaks-test | Byte-identical outputs need explicit serialisation rules | VERIFIED fdad5f9 | no | same-seed sha256 test |
| D-014 | P3 | minor | MSU LR table calibrated on the rows that are replayed | RESOLVED | no | `ml-verify` calib ∩ replay = ∅ |
| D-015 | P2 | breaks-test | Fixture needs entry weight 0 for non-entry nodes | RESOLVED | no | `test_fixture.py` P(B) = 0.432 |
| D-016 | P2 | breaks-test | Cascade tolerance must be `>=`, not `>` | RESOLVED | yes (§10.5 wording) | `test_fixture.py` Impact({B}) = 200 |
| D-017 | P2 | breaks-test | E1 and two-parent checks impossible through the schema path | RESOLVED | no | `test_propagation.py` |
| D-018 | P2 | breaks-test | String in numpy seed list crashes | RESOLVED | no | `test_same_seed_identical` |
| D-019 | P2, P5 | breaks-test | Common random numbers break if actions change array shapes | RESOLVED | no | `test_control_never_raises_risk` |
| D-020 | P2 | build | P2's MODEL-branch test depended on the ML drop | RESOLVED | no | likelihood MODEL-branch unit test |
| D-021 | P2, P3 | minor | MODEL badge source: model card vs `metrics.json` | RESOLVED | no | `test_provenance.py` |
| D-022 | P3, P5 | breaks-test | LR table bins, edges and score orientation underspecified | RESOLVED | no | `test_lr_table.py` rebuild; `ml-verify` |
| D-023 | P3 | minor | MSU has no gate; smoothing could read the future | OPEN | yes (adds a gate) | collaborator confirms; `ml-verify` |
| D-024 | P3 | build | ML split tests needed datasets that are never committed | RESOLVED | no | `test_ml_splits.py` in CI |
| D-025 | P3, P5, P8 | build | joblib/sklearn version skew between environments | RESOLVED | no | API starts without scikit-learn |
| D-026 | P4 | breaks-test | `httpx.AsyncClient(app=)` removed; lifespan not run | RESOLVED | no | `make smoke` |
| D-027 | P4 | breaks-test | 60 req/min rate limit throttles the smoke suite | RESOLVED | no | `make smoke`, `test_rate_limit` |
| D-028 | P4 | breaks-test | Badge walker would fail on run metadata (`seed`, `startup_ms`) | RESOLVED | no | `test_every_number_has_badge` |
| D-029 | P5 | breaks-test | `engine/timeline.py` importing `ml/` breaks the architecture rule | RESOLVED | no | `test_architecture.py` |
| D-030 | P7 | minor | Explainer location: research.md `engine/` vs guide `llm/` | RESOLVED | no (reconciled) | `test_architecture.py` |
| D-031 | P7 | breaks-test | Validator would strip sentences containing CVE/ATT&CK IDs | RESOLVED | no | validator unit tests |
| D-032 | P8 | build | Docker-based test inside `make test` | RESOLVED | no | CI green without Docker |
| D-033 | P5, P8 | minor | Licence of dataset-derived replay series (repo, Render) | OPEN | no | decision recorded before P8-3 |
| D-034 | P8 | build | API image < 400 MB at risk with pandas + scipy + pyarrow | OPEN | no | measured size in P8 handoff |
| D-035 | all | blocks-demo | Organiser questions (§21) unanswered | OPEN | no | answers recorded here |
| D-036 | P3 | minor | NVD bulk-feed source for CVE training data unverified | OPEN | no | collaborator names the source |
| D-037 | P0 | minor | Repo rules file moved to the root instead of copied | VERIFIED be70138 | no | single copy at root |
| D-038 | P0, P4 | breaks-test | Replacing `socket.socket` in tests would break asyncio/TestClient | VERIFIED affa836 | no | `test_network_guard.py`; sandbox run |
| D-039 | P0, P6 | minor | Vite 5 pin carries dev-tooling advisories; fix needs Vite 8 | OPEN | no | P6 decision recorded |
| D-040 | P0 | minor | Makefile deviates from the guide's literal lines (venv, guards) | VERIFIED e05add9 | no | `tests/test_stubs.py` |
| D-041 | P0 | minor | Copyright line in NOTICE, LICENSE kept verbatim | VERIFIED be70138 | no | LICENSE sha256 `cfc7749b…` |
| D-101 | P2 (found in P1) | breaks-test | "Remove IT→OT edges → OT loss ≤ 1 %" conflicts with the OT entry weight 0.15 | OPEN | yes (§16.2 threshold) | P2 decision + rewritten test |
| D-102 | P1, P2 | build | Generator needs named RNG streams before P2 creates `engine/rng.py` | RESOLVED | no | `cityrisk/rng.py`; engine re-exports |
| D-103 | P1 | minor | CNA CVSS fallback taken from the NVD record, not only a hand file | VERIFIED 6962ef7 | no | `test_pick_cvss_falls_back_to_cna` |
| D-104 | P1 | minor | EPSS API does not report the model version; bulk CSV header does | VERIFIED 0bdb2ea | no | `test_epss_model_version_recorded` |
| D-105 | P1, P2 | breaks-test | ATT&CK T0812 (research §10.3 candidate) absent from ICS collection 20.0 | VERIFIED 0bdb2ea | yes (§10.3 list) | `test_attack_ics_has_research_candidates` |
| D-106 | P1 | minor | CVE list needs a product `family` so one asset never mixes vendors | VERIFIED fdad5f9 | no | `test_cve_families_are_single_asset_type` |
| D-107 | P1 | breaks-test | `build_meta.json` git sha would make every post-commit rebuild differ | VERIFIED fdad5f9 | no | `test_committed_city_matches_a_fresh_build` |
| D-108 | P1 | minor | City design values need a config home (no magic numbers in code) | VERIFIED fdad5f9 | no | `config/city_design.yaml` |
| D-109 | P1, P2 | build | "All-pairs" edge rules grow quadratically: state profile had 378k edges | VERIFIED fdad5f9 | no | `build("state")`: 13,127 edges |
| D-110 | P1 | should-fix | `fix_available` was false for patched KEV CVEs (Patch tag only) | VERIFIED fdad5f9 | no | `test_fix_fields_follow_nvd`, `test_fix_info_rules` |
| D-111 | P1, P5 | minor | CVSS source labels (CISA) and v4.0 scores sharing `cvss_base` | VERIFIED 6962ef7 | no | `test_pick_cvss_labels_cisa_sources` |
| D-112 | P1 | should-fix | No `.gitattributes`; numpy unpinned (byte-identity across machines) | VERIFIED b0b5dc1 | no | `.gitattributes`; `numpy>=2.4,<2.5` |
| D-113 | P1 | minor | Hospital mix drawn per hospital (11/12 dual-fed); "single-fed" ambiguous | VERIFIED fdad5f9 | yes (§6.6 reading) | `test_hospitals_mix_dual_and_single_fed` |
| D-114 | P1, P2 | should-fix | Build-metadata hash covered unrelated files, missed real inputs | VERIFIED fdad5f9 | no | committed-city tests stay green when P2 edits config |
| D-115 | P1, P2 | should-fix | Path-2 cascade to exchanges only held by luck at seed 42 | VERIFIED fdad5f9 | no | `test_narrative_holds_for_other_seeds` |
| D-116 | P1 | minor | Scenario overrides could silently do nothing or raise the wrong error | VERIFIED fdad5f9 | no | `test_bad_scenario_override_is_rejected` |

---

## Pre-P0 review (2026-10-31)

Found by checking every phase guide against the `research.md` §16 arithmetic, the other guides, and current library behaviour.

**D-001 — ML moved to an external collaborator.** *Where:* master plan §2, P1 owner line, P3, P5. *Problem:* the plan assumed an in-team ML owner. With an external collaborator there was no interface definition, and P5 loaded his joblib models directly. *Resolution:* P3 is now his work order plus a **Delivery contract** (zip layout, JSON schemas, score convention, replay files) and our **P3-INT** (contract stub `tests/fixtures/ml_stub/`, `make ml-verify`, swap-in). We own `feeds/cve_list.yaml` and send it to him with the assumptions file. *Proof:* `make ml-verify` PASS on the first real drop.

**D-002 — population fields must be `number`.** *Where:* P0-3. *Problem:* the §16 fixture sets `population_served = 20/24` (loss 20 PHE over 24 h); an `integer` schema rejects it. *Resolution:* `population_served`, `icu_beds`, `txn_per_hr` are `number ≥ 0`. *Proof:* `test_schema_valid`; the mini_city fixture validates.

**D-003 — `asset_id` pattern.** *Where:* P0-3, research.md §6.1 vs §4.2. *Problem:* `^[A-Z]{2,4}-\d{3}$` caps a prefix at 999, but the `state` profile has 1,111 power assets. *Resolution:* `^[A-Z]{2,4}-\d{3,4}$`; `demo` IDs remain 3 digits. Deviates from §6.1. *Proof:* `test_schema_valid`; a `state` build validates.

**D-004 — `controls.json` shape.** *Where:* P0-4, P7-5/6, research.md §12.2. *Problem:* P0 defined `{action_id: [refs]}`, but §12.2 also has asset-inventory, incident-draft and vendor rows, and P7 reads the incident fields and the 6 h window from this file. *Resolution:* `{actions: {...}, topics: {asset_inventory, vendor, incident_draft: {refs, reporting_window_hours, sabotage_window_hours, fields}}}`; the ref whitelist covers both sections. *Proof:* `test_config_loads`, `test_incident_draft_fields_from_config`.

**D-005 — profile sector counts.** *Where:* P0-4, P1-B1. *Problem:* only `demo` listed counts, so the generator would have had to invent a scaling rule in code. *Resolution:* explicit counts by largest-remainder scaling (`city` 600, `state` 5,000, `finance` 0), and `config.py` validates that they sum to `assets`. *Proof:* `test_config_loads`; the P1 city test.

**D-006 — later-phase constants.** *Where:* P5-2 (threat ratios 1.1/1.3, 5-tick LR window), P5-4 (candidate cap 200). *Problem:* these would be literals in code or late edits to frozen config. *Resolution:* declared in P0 `assumptions.yaml` as `threat_level_ratios`, `lr_window_ticks`, `planner.candidate_cap`, each with an `ASSUMPTION` badge. Adds keys to §11; no §11 value changes. *Proof:* `test_config_loads`.

**D-007 — `.gitignore` whitelist.** *Where:* P0-1 vs P3/P5. *Problem:* "`models/*.json` except `lr_table.json`" would ignore `metrics.json` and `cve_model_predictions.json`, which P3 and P5 require to be committed. *Resolution:* whitelist `lr_table`, `metrics`, `cve_model_predictions`, `splits`, `ENV`; also ignore `data/city/replay/*.parquet` and `ml/out/`. *Proof:* `git check-ignore -v` shows the five files tracked.

**D-008 — frontend scaffold pins.** *Where:* P0-5 vs P6 stack. *Problem:* `create-vite@latest` scaffolds React 19, but P6 pins React 18 / Vite 5 and react-leaflet 4 needs React 18. *Resolution:* `npm create vite@5`, then explicit `react@^18.3.1`, `vite@^5.4` pins, plus an acceptance check. *Proof:* `npm ls react vite`.

**D-009 — Node version.** *Where:* P0 prerequisites. *Problem:* spec says Node 20; this machine has Node 24. *Resolution:* Node ≥ 20 locally; CI (`setup-node`) and Docker pin 20; `engines` field set. *Proof:* CI green on Node 20.

**D-010 — mypy stubs.** *Where:* P0-1, P2 acceptance. *Problem:* `mypy --strict engine` fails on untyped scipy/networkx imports. *Resolution:* dev deps `types-networkx`, `scipy-stubs`, `types-PyYAML`; a per-module `ignore_missing_imports` override is the fallback. *Proof:* `make lint`.

**D-011 — setuptools flat layout.** *Where:* P0-1. *Problem:* `pip install -e .` aborts with "Multiple top-level packages discovered in a flat-layout". *Resolution:* explicit `[tool.setuptools.packages.find] include = [...]`. *Proof:* `make setup`.

**D-012 — directory layout.** *Where:* P1-B8, P4-4, P5-3, P8-1. *Problem:* P1 wrote to `data/city/`, P4 expected a directory per scenario, P5 cached to `data/city/cache/uncertainty.json`, and P8 used `data/city/<scenario>/`. *Resolution:* generator output `data/city/<scenario>/` (`baseline` default), caches `data/city/cache/<scenario>/`, replay `data/city/replay/`; `make seed SCENARIO=…`. *Proof:* P1 acceptance; `/api/scenario` smoke test.

**D-013 — byte-identical outputs.** *Where:* P1-B8. *Problem:* a timestamp in `build_meta.json`, dict/set ordering, or float repr would break the same-seed sha256 test. *Resolution:* no timestamps; `sort_keys`; fixed float rounding; sorted CSV rows; LF; git sha plus a `dirty` flag. *Proof:* same-seed sha256 test.

**D-014 — MSU calibration overlaps replay.** *Where:* P3-2 step 6, P5-1. *Problem:* the held-out MSU rows were both the LR calibration set and the replayed files, so the demo replay would run on an LR fitted to those same rows. *Resolution:* LR from out-of-fold scores on the 12 train files; replay uses the 3 held-out files (HAI already separates test1–3 from test4–5). *Proof:* `ml-verify` checks that calibration files and replay files are disjoint.

**D-015 — fixture entry weights.** *Where:* P2-1, research.md §16.1. *Problem:* P(B) = 0.432 and P(X) = 0.381 imply entry weight 0 for B, C, H and X. With the default `ot` weight of 0.15, P(B) = 0.6 × [1 − 0.85 × 0.28] = 0.457. The guide only overrode A. *Resolution:* fixture assumptions `entry_weight: {internet: 1.0, vendor: 1.0, corp_it: 0.0, ot: 0.0}`; B, C, H are `ot`. *Proof:* `test_fixture.py` P(B) row.

**D-016 — cascade tolerance comparison.** *Where:* P2-5, research.md §10.5 and §6.2 ("longer than") vs §16.1. *Problem:* Impact({B}) = 200 with tolerance 0 needs C and H down from t = 0. Strict `>` gives C 23.75 h and H 23.5 h, so the total misses 200. *Resolution:* `lost_duration >= tolerance_hours`, with consumers resolved in the same step by the fixed point. The §16 oracle decides the reading of §10.5's wording. *Proof:* `test_fixture.py` Impact({B}); `test_backup_tolerance` unaffected (8 h vs 6 h peaks at 5.75 h).

**D-017 — E1 and two-parent tests.** *Where:* P2-1. *Problem:* E1 needs parent P·f = 1, but schema edges have f ≤ 0.8. The two-parent node X needs an M→X edge, which would give M an OT path inside mini_city. *Resolution:* both are array-level `CityState` tests in `tests/test_propagation.py`. *Proof:* `test_propagation.py`.

**D-018 — RNG seeding crash.** *Where:* P2-4. *Problem:* `np.random.default_rng([seed, "attack_mc"])` raises `ValueError: unrecognized seed string` (checked on numpy 1.26.4). *Resolution:* `engine/rng.py` `stream(seed, name) = default_rng([seed, zlib.crc32(name.encode())])`; never `hash()`, which is salted per process. *Proof:* `test_same_seed_identical`; no `hash(` in `engine/`.

**D-019 — common-random-number invariants.** *Where:* P2-4/7/8/10, P5. *Problem:* "same seed" is not enough. If an action deletes an edge, the `[T,E]` draw shifts, so every later edge sees different uniforms, Δ becomes noise, and "a control never raises risk" can fail at random. *Resolution:* three named streams (entry, exploit, edge) with fixed shapes; actions change values only; a removed edge gets `f = 0`. *Proof:* `test_control_never_raises_risk`; `test_remove_it_ot_edges`.

**D-020 — P2 independent of the ML drop.** *Where:* P3 interlink ("commit predictions first so P2 can test the MODEL branch"). *Problem:* that put an external dependency on the critical path. *Resolution:* `tests/fixtures/cve_model_predictions.sample.json`. *Proof:* the likelihood MODEL-branch unit test.

**D-021 — MODEL badge source.** *Where:* P2-9 vs P3-5. *Problem:* P2 parsed `MODEL_CARD.md`; P3 defined `metrics.json`. *Resolution:* `metrics.json` only; `gate_passed: false` means no `MODEL` badge. *Proof:* `test_provenance.py`.

**D-022 — LR table specification.** *Where:* P3-4, P5-2, research.md §9.4. *Problem:* "10 quantile bin edges" is ambiguous (9 or 11 values?). The bin-boundary rule, the IsolationForest score orientation and MSU's positive class were also unstated, so the collaborator's build and our lookup could disagree silently. *Resolution:* 9 interior quantiles of normal calibration scores; `searchsorted(side="right")` on both sides; score = `-score_samples`; MSU Attack vs Natural + NoEvent; a model that fails its gate is omitted. *Proof:* `test_lr_table.py` rebuild to 1e-9; `ml-verify`.

**D-023 — MSU gate and causal smoothing (OPEN: confirm with the ML collaborator).** *Where:* P3-2, research.md §9.3. *Problem:* §9 defines no MSU gate, so there is no rule for when its `MODEL` badge may show. A centred rolling mean would leak future rows into the replay. *Resolution (proposed):* gate = Attack-vs-rest PR-AUC of the smoothed score > Attack positive rate on held-out files; trailing `rolling(10, min_periods=1)`. Adds a gate §9 lacks. *Proof:* the collaborator confirms; `metrics.json` carries `gate_passed`.

**D-024 — ML split tests without data.** *Where:* P3 acceptance. *Problem:* `test_ml_splits.py` needed HAI/MSU/NVD data, which is never committed, so CI would fail or skip silently. *Resolution:* the drop includes `models/splits.json`; tests run on it (on the stub before the drop). *Proof:* `test_ml_splits.py` green in CI.

**D-025 — model version skew.** *Where:* P5-1, P8-2. *Problem:* joblib pickles of scikit-learn models break across versions between his environment and ours, and loading them would put scikit-learn in the API image. *Resolution:* he delivers pre-scored replay parquet; our runtime never loads a model; `ENV.json` records his versions for audit. *Proof:* the API starts in an image without scikit-learn.

**D-026 — httpx test client.** *Where:* P4-6. *Problem:* `httpx.AsyncClient(app=...)` was removed in httpx 0.28, and `ASGITransport` skips lifespan events, so the precompute would never run. *Resolution:* `with TestClient(create_app(...)) as client:`. *Proof:* `make smoke`.

**D-027 — rate limit vs tests.** *Where:* P4-2, P4-6. *Problem:* the smoke suite makes more than 60 requests a minute from one client and would get 429s. *Resolution:* `CITYRISK_RATE_LIMIT` env (default `60/minute`, `off` in tests); a dedicated `test_rate_limit`. *Proof:* `make smoke`; `test_rate_limit`.

**D-028 — badge allow-list.** *Where:* P4-3. *Problem:* `/health` returns `seed`, `startup_ms` and `version` as bare numbers, which the walker would fail. *Resolution:* allow-list run-metadata fields; engine-derived numbers (G deciles, edge `f`) stay `Number`. *Proof:* `test_every_number_has_badge`.

**D-029 — engine importing `ml/`.** *Where:* P5-2, P3 handoff. *Problem:* `engine/timeline.py` calling `ml.lr_table.lookup` violates the "engine imports nothing from ml/" rule, which `test_architecture.py` enforces. *Resolution:* `engine/lr.py` (`LRTable.from_json`, `lookup`); `ml/` keeps only the build code. *Proof:* `test_architecture.py`.

**D-030 — explainer location.** *Where:* research.md §1/§5 (`engine/explain.py`) vs P7 (`llm/facts.py`). *Problem:* the two disagreed, and research.md wins conflicts. *Resolution:* facts bundle in `engine/explain.py`; template rendering, validator, provider and compliance in `llm/`. This satisfies both documents. *Proof:* `test_architecture.py`; `test_explain_numbers_grounded`.

**D-031 — validator vs identifiers.** *Where:* P7-3. *Problem:* the number regex matches digits inside `CVE-2023-6448`, `T0883`, `§6.1`, asset IDs and dates, so true sentences would be stripped and the template fallback would fire constantly. *Resolution:* mask identifier patterns first, check them against the facts ID set, then check numbers. *Proof:* validator unit tests (the ID cases are added in P7-3).

**D-032 — Docker test in the suite.** *Where:* P8-2. *Problem:* `test_offline_boot.py` needs Docker and would break `make test` and CI. *Resolution:* `@pytest.mark.docker`, excluded by default and run from the runbook. *Proof:* CI green without Docker.

**D-033 — licence of dataset-derived replay series (OPEN: decision for the user, and the organisers if needed).** *Where:* P3 contract, P5, P8-3. *Problem:* HAI is CC BY-SA 4.0 (share-alike applies to derivatives) and MSU's licence is unverified ("never redistribute"). Committing scored replay series to the public repo, or shipping them in a public Render image, may count as redistribution. *Current default:* git-ignored, local compose only; the Render image ships `SyntheticReplay`. *Close by:* recording the decision before P8-3.

**D-034 — Docker image size (OPEN: measure).** *Where:* P8-2. *Problem:* numpy + scipy + pandas + pyarrow on `python:3.11-slim` is close to the 400 MB target. *Close by:* recording the measured size in the P8 handoff; if over, drop pandas from the API image (pyarrow alone can read the parquet) or relax the target with a reason.

**D-035 — organiser questions (OPEN: user).** *Where:* research.md §21. *Problem:* unknown venue internet, cloud-LLM permission, pitch length, rubric and licence confirmation. Defaults assume no internet, LLM off, 4 min + 2 min cut, Apache-2.0. *Close by:* recording the answers here.

**D-036 — CVE training data source (OPEN: ML collaborator).** *Where:* P3-3, research.md §7. *Problem:* the "NVD bulk JSON feeds" for 2019–2024 are not verified (NVD retired the 1.1 feeds), so the collaborator must name and verify the actual source (NVD 2.0 feeds, the API, or the CVE List V5 repository). *Fallback:* cut-list item 3, CVE model → EPSS/KEV only. *Close by:* the source URL recorded in `MODEL_CARD.md`.

---

## Phase logs (append findings here at the end of each phase)

Template: `**D-NNN — title.** *Where:* … *Problem:* … *Resolution:* … *Proof:* …`

### P0 — Scaffold

Verified this phase (index updated): D-002, D-003, D-004, D-005, D-006, D-007, D-008, D-010, D-011. Still RESOLVED: D-009 (needs a green CI run on Node 20), D-012 (P1 proves the layout), D-032 (P8 adds the Docker test).

**D-037 — repo rules file moved, not copied.** *Where:* P0-1 step 3 ("copy `docs/phases/CLAUDE.md` to the root"). *Problem:* a second copy under `docs/phases/` would load as nested instructions whenever files there are read, and the two copies would drift. *Resolution:* `git mv` to the root; the master plan's file index says so. *Proof:* one copy, at the root (be70138).

**D-038 — test network guard.** *Where:* P0-5 ("a `conftest.py` fixture that monkeypatches `socket.socket` to raise"). *Problem:* replacing `socket.socket` also breaks `socket.socketpair`, which every asyncio event loop uses. FastAPI's `TestClient` (P4, D-026) would then fail in every test. *Resolution:* patch `socket.socket.connect`/`connect_ex` and `socket.getaddrinfo` to raise for non-loopback targets; loopback and AF_UNIX stay allowed; `CITYRISK_ALLOW_NET=1` disables the guard. *Proof:* `tests/test_network_guard.py` (blocked DNS, blocked public IP, loopback and socketpair work); the full suite passes with outbound network denied by `sandbox-exec` (affa836).

**D-039 — Vite 5 dev-tooling advisories (OPEN, P6 decides).** *Where:* `web/` pins (P6 stack, D-008). *Problem:* `npm audit` reports 14 findings (13 moderate, 1 high). All are in dev tooling: the ESLint chain (`minimatch`), the esbuild dev server, and the Vite dev server (path traversal in optimized deps). `npm audit --omit=dev` reports 0, so the production bundle is unaffected. The only fix is Vite 8, a major upgrade that breaks the P6 pins. *Current mitigation:* the dev server binds localhost only (Vite default); production is served as a static build (P8 nginx). *Close by:* P6 records either "stay on Vite 5 (dev-only risk accepted)" or "move to React 19 + react-leaflet 5 + current Vite".

**D-040 — Makefile vs the guide's literal lines.** *Where:* P0-2. *Problem:* four of the guide's lines would misbehave as written:
- `pip install -e .[dev]` installs into the global interpreter;
- `uvicorn --reload` keeps its reload supervisor running after the stub exits, so `make run` hangs instead of failing;
- `pytest -m smoke` with no smoke tests exits 5 without the required "not implemented" message;
- `pytest -q` would also collect the P8 Docker test.

*Resolution:* `make setup` builds `.venv` (`PYTHON=` overrides the interpreter; CI passes `PYTHON=python`), and every target runs `.venv/bin/python`; `run` first imports `api.main`; `smoke` checks that its test file exists; `test` runs `-m "not docker"`. *Proof:* `tests/test_stubs.py` and the stub-target checks in the P0 handoff (e05add9).

**D-041 — copyright line.** *Where:* P0-1 step 1 ("LICENSE … copyright 'CityRisk contributors'"). *Problem:* editing the Apache-2.0 text itself is discouraged. *Resolution:* LICENSE is the official text, verbatim (sha256 `cfc7749b96f6…`); `NOTICE` carries "Copyright 2026 CityRisk contributors" and the data-licence notes. *Proof:* be70138.

### P1 — Feeds and generator

Verified this phase: D-012, D-013, D-103–D-116. Still open or pending: D-101 (OPEN, user decision at P2), D-102 (RESOLVED; P2's `engine/rng.py` re-export completes it). A read-only phase-gate review (12 findings, none critical) produced D-110–D-116 and the D-101 addendum.

**D-101 — OT-isolation test vs OT entry weight (OPEN, P2 decides).** *Where:* P2-10 `test_remove_it_ot_edges`, research.md §16.2 vs §10.3. *Problem:* OT assets keep a direct entry weight of 0.15. With every IT→OT edge at f = 0, each OT asset still has P ≥ 0.15 · p_local ≥ 0.15 · P_before, so OT loss cannot drop much below about 15 % of baseline, never ≤ 1 %. *Proposed resolution:* assert that, with all IT→OT edges at f = 0, OT loss equals the "OT direct entry only" baseline within MC error (the network-attributable part goes to zero), instead of a fixed 1 %. *Close by:* P2 records the decision and the rewritten test.

*Phase-gate review addendum (approximate; the reviewer re-implemented §10 roughly, 2–3k trials; P2 must measure):* the same OT entry weight also weakens a demo beat. The Unitronics PLC tops G (≈31 % of city risk), ahead of the power SCADA (≈23 %) and the vendor VPN (≈21 %). Segmenting jump host → HMI removes only ≈7 %, because the PLC (p_local 0.85 from its KEV floor) can be entered directly at weight 0.15. research.md §18's "segment jump host→HMI: big drop" is therefore weakly supported. The KEV-VPN-vs-decoy, MFA-vs-decoy-patch and backup-tolerance tests are reported to hold (G(VPN) ≈ 7.3 M vs G(mail) ≈ 43). **Decision for the user at P2:** keep `entry_weight.ot = 0.15` and reword the demo beat, or limit direct OT entry (a §11 value change), and record the choice here.

**D-102 — shared RNG helper.** *Where:* P2-2 puts `stream()` in `engine/rng.py`, but the P1 generator needs the same stable named streams first. *Resolution:* `cityrisk/rng.py` defines `stream(seed, name)` (crc32 of the name, never `hash()`); P2's `engine/rng.py` re-exports it so `engine/` keeps importing only allowed packages. *Proof:* generator determinism tests; P2 architecture test.

**D-103 — CNA CVSS fallback.** *Where:* P1-A4 ("leave `cvss_source` empty; the generator fills from a hand-maintained `cna_cvss.json`"). *Problem:* the NVD 2.0 record already carries the CNA's metric (type `Secondary`) when NVD has not scored a CVE, so a hand file would copy data that is already in the feed. *Resolution:* `pick_cvss` prefers NVD Primary, then CNA Secondary (v3.1 > v3.0 > v4.0 > v2); `data/feeds/cna_cvss.json` stays as the last-resort hand file (empty today). Three listed CVEs are CNA-scored. *Proof:* `test_pick_cvss_falls_back_to_cna`, `test_every_listed_cve_has_cvss`.

**D-104 — EPSS model version.** *Where:* P1-A3 ("store the model version string reported by the API"). *Problem:* the FIRST API reports only `"version": "1.0"` (the API's own version). *Resolution:* read `#model_version:…,score_date:…` from the first 4 KB of the daily bulk CSV (`epss.empiricalsecurity.com`, reached via the old `epss.cyentia.com` redirect), and keep it only if its score date matches the API's. Cached value: `v2026.06.15`, consistent with research.md's "v5 since 15 Jun 2026". This also verifies the bulk URL that research.md §7 marked unverified. *Proof:* `test_epss_model_version_recorded`, `test_parse_bulk_header`.

**D-105 — ATT&CK T0812 missing.** *Where:* research.md §10.3 candidate list (T0883, T0812, T0859, T0886, T0866, T0831), used by P2 `config/attack_map.yaml`. *Problem:* T0812 (Default Credentials) is absent from the active techniques of ATT&CK for ICS collection 20.0 (revoked or deprecated); the other five exist. *Resolution:* P2 must not map anything to T0812; default credentials map to T0859 (Valid Accounts), which exists. Changes research.md's candidate list. *Proof:* `test_attack_ics_has_research_candidates`; P2's attack-map test.

**D-106 — CVE product families.** *Where:* P1-A6 (entries carry only `cve_id, intended_asset_type, note`). *Problem:* without a product line, the vulnerability join could hang a Fortinet and a Palo Alto CVE on the same VPN appliance, or Siemens and Rockwell CVEs on one PLC. *Resolution:* each entry has a `family`; the generator gives each asset exactly one family and attaches only that family's CVEs. The demo's narrative VPN is pinned to `fortinet_fortios` (three KEV, ransomware-linked CVEs), so the MailEnable decoy is the only CVSS 10.0 in the demo city. *Proof:* `test_cve_families_are_single_asset_type`; generator tests.

**D-107 — build metadata without a git sha.** *Where:* P1-B8 (`build_meta.json`: "seed, profile, scenario, schema version, git sha"). *Problem:* generating the data and then committing it moves HEAD, so the next `make seed` writes a new sha (and a `dirty` flag while code is uncommitted). The acceptance check "`git diff --stat` after two consecutive `make seed` runs is empty" would then fail after every commit. *Resolution:* `build_meta.json` records `inputs_sha256`, a hash of the generator code, `cityrisk/*.py`, every config file, the CVE list and the feed shas from the manifest. It is content-addressed: it changes exactly when an input changes, never because of a commit. No timestamps anywhere. *Proof:* `test_committed_city_matches_a_fresh_build`, `test_two_builds_are_byte_identical`.

**D-108 — city design lives in config.** *Where:* P1-B1–B3 (sector compositions, ranges, backup durations, edge and dependency rules). *Problem:* CLAUDE.md forbids magic numbers in code, and P1 needs dozens of synthetic design values. *Resolution:* `config/city_design.yaml` holds them all (every value `SYNTHETIC`). One builder serves all sectors (`build_sector`) instead of seven near-identical functions, because the sectors differ only in configuration. Other profiles scale the demo composition by largest remainder. *Proof:* generator tests; `test_scale_composition_matches_targets`.

**D-109 — edge counts at scale.** *Where:* P1-B3 rules with `mode: all` and the redundant signalling group. *Problem:* every-source-to-every-destination rules grow quadratically. The `state` profile (5,000 assets) produced 377,989 network edges and 46,018 dependencies, far beyond the sparse operation research.md §4.2 expects and too large for P2's Monte Carlo. *Resolution:* `edges.max_fan_in: 3` (each destination connects from at most 3 sources, a round-robin window, drawn in sorted order) and `control.max_redundant_providers: 2`. Demo groups are all within the caps, so the demo city is byte-identical to the uncapped build. *Result:* demo 161 edges / 176 dependencies; city 1,594 / 1,125; state 13,127 / 9,388 (average out-degree about 2.6). *Proof:* profile builds recorded in the P1 handoff.

**D-110 — fix fields.** *Where:* `generator/vulns.py` (P1-B6). *Problem:* `fix_available`/`fix_type` came only from NVD's "Patch" reference tag, so 19 of 32 demo rows said "no fix". That included the three KEV FortiOS CVEs, CVE-2023-6448 (fixed in VisiLogic 9.9.00, research.md §19) and the decoy (MailEnable "before 8.60"). *Resolution:* the NVD cache now keeps every reference tag (re-fetched 2026-10-31). `fix_info` applies, in order: Patch tag → `patch`; version wording ("before", "prior to", "through", "and earlier") → `upgrade`; Vendor Advisory or Release Notes tag → `patch`; Mitigation tag → `config`; otherwise `none`. It is a documented heuristic over FEED data, not a vendor-confirmed fix status. *Proof:* `test_fix_fields_follow_nvd`, `test_fix_info_rules`.

**D-111 — CVSS source and version.** *Where:* `feeds/fetch_nvd.py::pick_cvss`. *Problem:* every non-NVD metric was labelled CNA, although the schema has CISA. Two listed CVEs (CVE-2025-12768, CVE-2025-13036, Rockwell PSIRT) have only CVSS v4.0 scores, which share the `cvss_base` column with v3.1. *Resolution:* sources ending `@hq.dhs.gov` / `@cisa.dhs.gov` (CISA ICS-CERT as CNA) are labelled `CISA`; the three current non-NVD picks are genuine vendor CNAs (Siemens, Rockwell). The version stays visible in `cvss_vector` (`CVSS:4.0/…`); the frozen v1 schema has no version column. P5's CVSS-first baseline must treat v4.0 and v3.1 scores as comparable only approximately (noted for P5). *Proof:* `test_pick_cvss_labels_cisa_sources`.

**D-112 — byte-identity across machines.** *Problem:* a Windows checkout with `core.autocrlf=true` rewrites committed LF files and breaks every sha256 check. NumPy gives no cross-release promise for `Generator.integers/choice/normal` (NEP 19), so a newer numpy in CI could change every generated byte. *Resolution:* `.gitattributes` (`* text=auto eol=lf`, `data/** -text`); `numpy>=2.4,<2.5` in pyproject. *Proof:* committed-city tests in CI.

**D-113 — hospital mix and "single-fed".** *Where:* P1-B3 and B4, research.md §6.6 ("some dual-fed with 24 h diesel; others single-fed with 4–12 h diesel"; path 1 "→ 3 hospitals", phase guide "3 single-fed hospitals"). *Problem:* dual feeding was a coin flip per hospital, giving 11 of 12 dual-fed at seed 42, and the path-1 hospitals were dual-fed for power. *Resolution:* exactly `round(share × n)` consumers per type are dual-fed (6 of 12 hospitals), and the path-1 hospitals are chosen among single power-fed hospitals; their water comes only from the narrative pump. "Single-fed" is read as single power feed plus single water feed. *Proof:* `test_hospitals_mix_dual_and_single_fed`.

**D-114 — build-metadata hash scope.** *Where:* `generator/build_city.py::inputs_sha256` (D-107). *Problem:* the hash covered every `config/*` and `cityrisk/*.py` file, including files the generator never reads (`actions.json`, `controls.json`, `mc_trials`). P2 adding `config/attack_map.yaml` or lowering `mc_trials` would therefore make P1's committed data drift and conflict across parallel branches. It also missed `data/feeds/cna_cvss.json`, the feed loaders and the schemas. *Resolution:* an explicit `INPUT_FILES` list of what the build reads, plus feed shas, plus the effective values (seed, chosen profile's sector counts, scenario and overrides). *Proof:* committed-city tests; P2 can edit other config without touching `data/city/`.

**D-115 — path-2 cascade robustness.** *Where:* `generator/narrative.py` (P1-B4). *Problem:* "substations feed exchanges and signals" was checked as "some feeder in the power group is SCADA-controlled". Core exchanges are always dual-fed, so with one uncontrolled feeder a SCADA compromise took down no exchange. Seed 42 happened to work; seeds 10, 23, 26 and 31 did not, while every test passed. *Resolution:* the cascade itself is checked with `boolean_closure(deps, {power_scada})`. A consumer that escapes it gets an all-controlled power group; `narrative.json` lists the path-2 consumers; `assert_narrative` and a 24-seed test enforce it. *Proof:* `test_narrative_holds_for_other_seeds`.

**D-116 — scenario validation.** *Where:* `generator/scenarios.py`, `config/scenarios.yaml`. *Problem:* the vendor_compromise override `shared_creds: true` was a no-op (VND-01 already shares credentials in baseline), contradicting "never silently do nothing". Unknown roles or a missing `set` raised KeyError. *Resolution:* the no-op override is removed. Overrides that change nothing, unknown roles and missing `set` now raise ScenarioError. *Proof:* `test_bad_scenario_override_is_rejected`.

### P2 — Engine core

### P3 — ML drop / P3-INT

### P4 — API

### P5 — Dynamics and planner

### P6 — Dashboard

### P7 — Explainer and compliance

### P8 — Ship
