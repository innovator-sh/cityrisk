# CityRisk — Master Implementation Plan

**Product:** CityRisk — AI-based cyber-risk prediction and prioritisation for a simulated Mumbai (D3COY 1.0, PS 03).
**Root spec:** `research.md` (the team's final research document). Every phase guide cites it by section number (§). When a phase guide and `research.md` disagree, `research.md` wins; open an issue noting the conflict.
**Secondary specs:** the Technical Architecture & Build Spec doc and the earlier `resource.md`. Use them for background only.

This folder is the operating manual for an agentic coding assistant (Claude Code). Each `phase_N_*.md` is a complete, self-contained work order. An agent opens the master plan, reads `docs/PHASE_STATUS.md` in the repo, picks the first phase whose gate is open, executes it, runs its acceptance checks, writes the handoff block, and stops.

---

## 1. How to use these guides

1. **Start every session** by reading, in order: `CLAUDE.md` (repo rules), `docs/PHASE_STATUS.md` (what is done), and the phase guide for the next open phase.
2. **Never skip a gate.** Each guide lists `Prerequisites` with the exact `make` target or file that must exist. If a prerequisite is missing, stop and do that phase instead.
3. **Tests first where the guide says so.** Phase 2 is test-first by design; the §16 fixture is the oracle. Do not write engine code before `tests/test_fixture.py` exists and fails for the right reason.
4. **Finish means acceptance passes.** A phase is complete only when every `Acceptance` item is green, `docs/PHASE_STATUS.md` has been updated with the handoff block from the guide, and `defects.md` has been updated (new discrepancies logged; resolved ones flipped to VERIFIED with the test that proves them).
5. **Interlinked phases.** Phase 3 (ML) is produced by an **external ML collaborator** and arrives as an artefact drop that must match the delivery contract in `phase_3_ml_kaggle.md`; our side builds against a contract stub and swaps the drop in with `make ml-verify` (P3-INT). Phase 6 (dashboard) runs in parallel with the backend phases. Both guides say exactly which mock or stub to use until the upstream work lands, and which `make` target proves the real wiring.
6. **No invented facts.** CVE IDs, ATT&CK IDs, CERT-In section numbers and citations come from the feed cache or `config/controls.json`. If an ID is not there, the test fails; do not type one from memory (§0.2).
7. **Defects are logged, not patched around.** Any discrepancy between a guide, `research.md` and reality goes into `defects.md` (next `D-NNN`) before it is worked around.

---

## 2. Phase map and dependency graph

```
P0 scaffold ─────────────────────────────────────────────────────────────┐
  │                                                                      │
  ├─▶ P1 feeds + generator ─▶ P2 engine core (fixture-first) ─▶ P4 API ─┼─▶ P5 dynamics + planner ─▶ P8 ship
  │                               ▲                           │         │        ▲
  ├─▶ P3 ML on Kaggle ────────────┘ (lr_table.json, models/)  │         │        │
  │                                                           ▼         │        │
  └─▶ P6 dashboard (mock API until P4) ◀──────────────────────┘         └─▶ P7 explainer (template first)
```

| Phase | Name | Owner (default) | Hard prerequisite | Produces for | Est. hours |
|---|---|---|---|---|---|
| P0 | Scaffold, schemas, config, CLAUDE.md | B | — | everyone | 1 |
| P1 | Feed cache + synthetic city generator | B | P0 | P2, P4, P6 | 3 |
| P2 | Engine core: likelihood, attack MC, cascade, impact, risk, G, what-if | B | P1 (data), P0 (schemas) | P4, P5 | 4–6 |
| P3 | ML: HAI anomaly, MSU classifier, CVE model, LR table, model card (delivered as a drop) + P3-INT integration | external ML collaborator; P3-INT: B | P0 (config); P1-A6 (`cve_list.yaml`) for CVE predictions | P5 (LR table, replay series), P4 (`/model-card`), P2 (`cve_model_predictions.json`, optional) | 6–8 (parallel) |
| P4 | FastAPI surface with provenance badges | B | P2 | P6, P7 | 2–3 |
| P5 | Dynamics: LR update, uncertainty, planner, timeline, SSE replay | B + M | P2, P3 (`lr_table.json`), P4 | P6 | 3–4 |
| P6 | Dashboard (React + Vite + TS) | F | P0 (schemas, mock), P4 for real wiring | demo | 6–8 (parallel) |
| P7 | Explainer: template first, LLM behind flag, compliance chips | F | P4 | demo | 2 |
| P8 | Ship: precompute caches, Docker, runbook, limitations, backup video | all | P2, P4, P5, P6 green | judging | 2 |

Critical path: **P0 → P1 → P2 → P4 → P5 → P8**. P3 and P6 are slack consumers; they must never block the critical path, which is why both start against stubs. P3 is off-team: P5 runs on `tests/fixtures/ml_stub/` until the collaborator's drop passes `make ml-verify`.

---

## 3. Cross-phase contracts (freeze in P0; never change silently)

| Contract | Defined in | Consumed by |
|---|---|---|
| JSON Schemas for asset, dependency, network_edge, vulnerability, vendor (§6) | P0 `schemas/` | P1, P2, P4, P6 |
| `config/assumptions.yaml` (§11), `profiles.yaml`, `actions.json`, `controls.json`, `scenarios.yaml` | P0 `config/` | P2, P5, P7 |
| `data/feeds/manifest.json` (§7) | P1 | P2 badges, P4 `/health` |
| `CityState` object and pure engine functions (§4.2, §10) | P2 `engine/state.py` | P4, P5 |
| ML drop: `models/lr_table.json`, `metrics.json`, `splits.json`, `ENV.json`, `cve_model_predictions.json`, `MODEL_CARD.md`, `data/city/replay/*.parquet` (§9; schemas in the P3 delivery contract) | P3 (ML collaborator) | P5 `engine/lr.py` + `ml/replay.py`, P4 `/model-card`, P2 `likelihood.py`, badges |
| `data/city/<scenario>/` layout (`baseline` default; `cache/`, `replay/` reserved) | P0 Makefile, P1 | P2, P4, P5, P8 |
| OpenAPI schema at `/api/openapi.json` (§13) | P4 | P6, P7 |
| `tests/fixtures/mini_city/` oracle (§16) | P2 | every later phase's regression |
| `docs/PHASE_STATUS.md` handoff blocks | every phase | the next agent |
| `defects.md` (discrepancy log, `D-NNN` IDs) | every phase | every phase; final check in P8 |

---

## 4. Conventions every phase follows

- **Language/tooling:** Python 3.11, `pydantic` v2, `pytest`, `ruff`, `mypy --strict` on `engine/`; Node ≥ 20 (CI and Docker pin 20), TypeScript strict, Vite 5, React 18, `eslint`.
- **Determinism:** one seed from `config/assumptions.yaml` (`seed: 42`). All randomness via named streams `engine.rng.stream(seed, name)` = `default_rng([seed, zlib.crc32(name)])`, never `hash()` and never a string inside the seed list. Same seed → byte-identical outputs (§0.2). Common random numbers: fixed draw shapes, and actions never add or delete nodes or edges.
- **Profiles:** `demo` (90 assets, 5,000 trials), `city` (600, 5,000), `state` (5,000 assets, 2,000 trials). No hard-coded sizes anywhere (§0.2, §4.2).
- **Provenance badges on every number:** `FEED`, `MODEL`, `GRAPH`, `ASSUMPTION`, `SYNTHETIC` (§0.2). A numeric field without a badge is a test failure from P4 onward.
- **Offline at demo time:** no network calls outside `feeds/` (dev-time only). Tests run with network disabled.
- **Licences:** our code Apache-2.0. HAI and MSU data are never committed (`data/external/` is git-ignored).
- **Commit discipline:** one commit per numbered step in a phase guide; message prefix `P<n>-<step>:`.
- **Branching:** one branch per phase; bring it up to date with `git merge main` before work starts; merge into `main` by pull request as soon as the phase's acceptance passes (critical path in order P1 → P2 → P4 → P5 → P8; P3 and P6 whenever ready). Shared files are append-only per phase. Defect IDs are phase-prefixed (`D-<phase><nn>`, see `defects.md`).
- **Stop conditions:** if an acceptance check cannot pass because of an upstream defect, do not patch around it. Write the defect into `docs/PHASE_STATUS.md` under `Blocked`, and stop.

---

## 5. Handoff protocol

At the end of each phase the agent appends this block to `docs/PHASE_STATUS.md`:

```markdown
## P<n> — <name> — DONE <ISO date>
- Commit: <sha>
- Acceptance: all green (`make <target>` output pasted below)
- Produced: <list of files/endpoints other phases consume>
- Deviations from research.md: <none | list with § refs>
- Defects: opened <D-ids>; verified <D-ids> (see `defects.md`)
- Open for next phase: <anything the next agent must know>
```

The next session reads the latest block before opening its guide.

---

## 6. Cut-list and never-cut (from §17.3–17.4)

**Cut in this order if late:** LLM → uncertainty bands → CVE model (fall back to EPSS/KEV) → MSU classifier → map tiles → Render deploy.

**Never cut:** fixture tests, badges, G ranking, what-if Δ, CVSS-first vs ours chart, HAI replay changing P, limitations slide.

---

## 7. File index

| File | Phase |
|---|---|
| `CLAUDE.md` | repo rules; moved to the repo root in P0 (D-037) |
| `defects.md` | discrepancy log, updated at the end of every phase |
| `phase_0_scaffold.md` | P0 |
| `phase_1_feeds_generator.md` | P1 |
| `phase_2_engine_core.md` | P2 |
| `phase_3_ml_kaggle.md` | P3 |
| `phase_4_api.md` | P4 |
| `phase_5_dynamics_planner.md` | P5 |
| `phase_6_dashboard.md` | P6 |
| `phase_7_explainer_compliance.md` | P7 |
| `phase_8_ship.md` | P8 |
