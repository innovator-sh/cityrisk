# plan.md — judge suggestions (as built on `p9-judge-followups`)

Context: the project was deployed and done. The venue allows no live data (D-035 unanswered; the user answered "No"). Both items are therefore **dev-time artefacts replayed offline**; nothing makes a network call at demo time. Work is on branch `p9-judge-followups` off `main`; one commit per step, `P9-<step>: <what>`. Legend: [x] done and tested, [~] written but not run, [ ] not done.

## Verdict on the two suggestions
| Suggestion | Valid? | Resolution |
|---|---|---|
| 1. Attack from a separate VM/PC | Yes. It answers "you only have static data". | A scripted attack is **recorded once at dev time** and replayed offline through the LR update (`engine/lab.py`). No live run on stage. |
| 2. Digital twin of the attacked asset | Yes, reframed. A twin is a replica; a backup is a copy for restore. | **Failover twin**: an isolated standby that takes over when its asset is compromised, as a **what-if-only** engine function. |

research.md §9.6 lists "digital twin" as *Not built* (ML sense). Logged as `D-901`: a failover what-if with ASSUMPTION provenance, not a learned or cloned twin.

## Part A — Failover twin (what-if only)
Design as built:
- **Not in `config/actions.json`.** Adding it there would change the planner's candidates, the precomputed plan and uncertainty results, `test_actions_match_research_12_1` and the frontend action union. `actions.json`, `/api/plan` and `/api/actions` are untouched.
- Numbers live in **`config/twin.json`** (not `assumptions.yaml`): `failover_restore_hours` 2 and `effort_hours` 6, both ASSUMPTIONs (badge `twin.failover_restore_hours`).
- `engine/twin.py`: `apply_twin` sets the asset's `restore_time_hours` to `min(current, failover)`; it adds no edge, entry weight or vulnerability, so draw shapes are unchanged (D-019) and risk can only fall. `run_twin_whatif` compares before/after with common random numbers via `engine/whatif.py::compare_states`.
- `POST /api/twin`; `TwinCard` in the asset drawer.

Steps:
- [x] **P9-A1** `tests/test_failover_twin.py` (7 tests; failed before the code existed). `tests/fixtures/mini_city/` and `tests/test_fixture.py` untouched.
- [x] **P9-A2** `config/twin.json`, `cityrisk.config.load_twin`, `engine/twin.py`, `compare_states` extracted from `run_whatif`.
- [x] **P9-A3** `POST /api/twin` (`api/routers/twin.py`, `tests/test_api_twin.py`), smoke suite and `openapi.json` updated.
- [~] **P9-A4** Dashboard `TwinCard`, client, hook, mock handler and `web/mock/fixtures/twins.json` (recorded from the real engine, 90 assets). **Not built or linted: Node is not installed on the machine that wrote it.**
- [ ] **P9-A5** Demo beat on `WTR-004` (the unpatchable PLC): to rehearse once the frontend runs.

## Part B — Recorded lab attack replay
Design as built:
- `scripts/lab/`: `attacker.py` (scripted default-credential intrusion), `plc_sim.py` (toy PLC victim; in-process or TCP), `record.py` (writes `data/lab/lab_attack.json` plus `manifest.json` with a sha256). The committed recording is the deterministic in-process run; a two-VM VirtualBox host-only run is optional (`record.py --victim-log`, see `scripts/lab/README.md`).
- Event likelihood ratios are **hand-set ASSUMPTIONs** in `config/lab_events.yaml`, not ML; no MODEL badge; never trained on our own labels.
- `engine/lab.py`: per tick the largest event LR, then the rolling max over `lr_window_ticks` (research.md §10.4), `odds' = odds(p_local) x LR` for `WTR-004`, city risk recomputed with common random numbers. It refuses a recording whose sha256 does not match the manifest.
- P5-1/P5-2 (`/timeline`, `/replay/*`) are still unbuilt (D-501), so `GET /api/lab` is a **standalone route**.

Steps:
- [x] **P9-B1** `scripts/lab/*`, `config/lab_events.yaml`, `data/lab/*`; recording is byte-identical across runs.
- [x] **P9-B2** `cityrisk.config.load_lab`, `engine/lab.py` (`tests/test_lab.py`, 8 tests). Done as a plain engine function, not a `TelemetrySource` class: no such class exists in code yet (P5-1).
- [x] **P9-B3** `GET /api/lab` (`api/routers/lab.py`); API test in `tests/test_api_twin.py`.
- [ ] **P9-B4** `LabAttack` dashboard panel ("Lab attack (recorded)", `SYNTHETIC` badge, never "live"), `LabOut` type, client, hook, mock handler and fixture. Not written yet.

## Part C — Wiring and docs
- [x] **P9-C1** `D-901` and `D-902` in `docs/phases/defects.md`; P9 handoff block and status row in `docs/PHASE_STATUS.md` (commit sha and full-suite counts are TODO lines for the parent).
- [ ] **P9-C2** One-slide script for the judges: "Suggestion 1: recorded attack replayed through our LR update. Suggestion 2: failover twin as a what-if. All numbers are labelled ASSUMPTION or SYNTHETIC."

## Known issues and risks
- The twin is a model of failover, not a real clone; the lab attack is a recording against a simulator. Say so on stage; never "live" or "validated".
- Frontend changes are unverified until `npm run lint && npm run build && npm test` run on a machine with Node; `web/src/api/types.gen.ts` still needs `npm run gen:api` (it already lagged `/plan` and `/uncertainty`, D-604).
- `tests/test_plan_runtime` fails on this Windows machine (~85 s vs the 20 s limit) on `main` and on this branch alike; run the suite with `CITYRISK_SKIP_PERF=1`.
- `engine/` imports nothing from `api/`, `web/`, `llm/` or `ml/` (`tests/test_architecture.py`).
- Shared files touched: `tests/test_api_smoke.py` (route count 18), `web/src/api/openapi.json`, `api/main.py`, `api/schemas.py`, `cityrisk/config.py`.
