# Phase 5 — Dynamics: anomaly LR update, uncertainty, planner, timeline, replay

**Goal:** the "changing threat levels" and "recommend preventive measures" halves of PS 03: a live replay of real dataset segments that moves `P` through a likelihood-ratio update, P10/P50/P90 bands, a greedy planner that beats a CVSS-first baseline under a 40-hour budget while obeying the OT rule, and the API routes that expose them.

**Owner:** B (engine, API) + M (replay data). **Budget:** 3–4 hours. **Spec:** §10.4, §10.8, §10.9, §13 (remaining routes), §12.1, §9.4.

## Prerequisites
- P2, P4 DONE. Either the ML drop is integrated (P3-INT: `models/lr_table.json` or `models/UNAVAILABLE`, `models/metrics.json`, `data/city/replay/*.parquet`), or, until it arrives, the contract stub `tests/fixtures/ml_stub/` is used. P5 never waits for the collaborator, and joblib models are not needed (D-025).
- P1 narrative IDs known (Water Pump Stn-2 equivalent, Substation-07 equivalent).

## Scope
**In:** `engine/lr.py, timeline.py, uncertainty.py, planner.py`; `ml/replay.py` (TelemetrySource adapters over pre-scored parquet); routes `/timeline, /replay/start, /replay/stream (SSE), /uncertainty, /plan`; tests.
**Out:** UI (P6), explainer (P7).

## Steps

### P5-1 Replay source (`ml/replay.py`, adapter `TelemetrySource`)
- `HAIReplay(path)`: reads the collaborator's pre-scored `data/city/replay/hai_test<k>.parquet` (contract schema; no model inference and no scikit-learn at runtime, D-025), maps each row to synthetic asset `WTR-xxx` (the pump station / water SCADA from `narrative.json`), and yields `{ts, asset_id, score, label, source_dataset:"hai"}` at `speed×` real time.
- `MSUReplay(path)`: reads pre-scored `data/city/replay/msu_<file_id>.parquet` (already smoothed, trailing), maps to the substation relay asset, yields the same record shape.
- Both read the `MODEL` badge detail from `models/metrics.json`; a model with `gate_passed: false` gets no `MODEL` badge. If `models/UNAVAILABLE` exists or no replay file is present, a `SyntheticReplay` yields a labelled sine+noise stream badged `SYNTHETIC` and the API reports `models_loaded: []`.
- Playback is file reads by construction, so it fits Render's 0.1 CPU. Until the drop lands, the same adapters read `tests/fixtures/ml_stub/` (P3-INT).

### P5-2 LR update (`engine/timeline.py`, §10.4)
- `engine/lr.py`: `LRTable.from_json(path)` and `lookup(table, model, score) → lr` (`bin = numpy.searchsorted(edges, score, side="right")`, then `lr[bin]`, exactly the P3 contract rule). It lives in `engine/`, not `ml/`, because `engine/` may not import `ml/` and `tests/test_architecture.py` enforces that (D-029). The API loads the table once and passes it in.
- Per tick for asset a: `lr_eff = max(lr over the last lr_window_ticks)` (assumption key, default 5, declared in P0); `odds' = odds(p_local[a]) × lr_eff`; `p_local'[a] = odds'/(1+odds')`.
- Recompute `P`, `city_risk` with **common random numbers** (same MC seed and draw shapes, D-019) so the timeline moves only because the prior moved.
- Threat level from `ratio = city_risk / baseline_city_risk`: `baseline` if `ratio < elevated`, `elevated` if `elevated ≤ ratio < high`, `high` if `ratio ≥ high`, with thresholds from `threat_level_ratios` (`{elevated: 1.1, high: 1.3}`, declared in P0, badge `ASSUMPTION`).
- Emit `TimelinePoint{ts, asset_id, score, lr, p_before, p_after, city_risk, threat_level, badges}`; keep an in-memory ring buffer plus KEV "markers" (dates from `kev.json` for the CVEs in the city) for the UI's annotated chart.

### P5-3 Uncertainty (`engine/uncertainty.py`, §10.8)
- 40 outer draws: `p_local ~ Beta(mean=p, concentration=20)`, `f ~ Beta(mean=f, concentration=20)`, `tolerance_hours × U(0.7, 1.3)`; 1,000 inner MC trials per draw.
- Report P10/P50/P90 for `P[a]`, `Impact({a})`, `city_risk`.
- Runs on demand (`GET /uncertainty`) and caches to `data/city/cache/<scenario>/uncertainty.json` (D-012); `make precompute` (P8) builds it ahead of the demo. The outer draws use `rng.stream(seed, "uncertainty")`.
- Test: `P10 ≤ P50 ≤ P90` everywhere; widening concentration from 20 to 5 widens the city band.

### P5-4 Planner (`engine/planner.py`, §10.9)
- Candidate actions: every applicable `actions.json` action × target (edges on paths into OT, assets with weaknesses, vulns, dependency groups with low tolerance). Cap candidates at `planner.candidate_cap` (200, declared in P0 as an assumption) by pre-sorting on a cheap heuristic (`G` of the touched asset).
- **OT rule first:** if `patchable=false` or `patch_window_days > ot_patch_window_max_days`, remove `patch_cve` for that asset and add `segment / enable_mfa / monitor / disable_service / remove_exposure` alternatives tagged `compensating_for: <cve_id>`.
- Greedy: compute `ΔCityRisk / effort_hours` for each candidate (what-if with common random numbers), pick max, apply, recompute, repeat until `budget_hours` (40) is spent. Return the ordered list with cumulative risk removed and cumulative hours.
- Baseline: `patch_cve` by descending CVSS under the same budget with the OT rule applied; return its curve too.
- Output both curves as `[{hours, city_risk}]` for the UI's "CVSS-first vs ours" chart.
- Runtime: < 20 s on a laptop; precompute at startup into `app.state.plan` and refresh on `/scenario` or `PUT /assumptions`.

### P5-5 API routes (add to the P4 app)
| Route | Body/params | Returns |
|---|---|---|
| `GET /api/timeline` | `?since_ts` | ring buffer of `TimelinePoint` + KEV markers |
| `POST /api/replay/start` | `{source: hai|msu|synthetic, file, speed}` | `{replay_id}`; starts a background task writing to the ring buffer |
| `GET /api/replay/stream` | `?replay_id` | `text/event-stream` of `TimelinePoint` |
| `POST /api/replay/stop` | `{replay_id}` | ok |
| `GET /api/uncertainty` | — | cached bands + `computed_at` |
| `POST /api/plan` | `{budget_hours: 40}` | ours[], baseline[], both curves, `ot_refusals[]` |

Update `/api/city` to use the live `threat_level` and the cached band when present.

## Tests
- `test_hai_attack_raises_p`: replaying a labelled attack window raises `P` of the mapped asset; a normal window does not raise it above baseline + 1 SE. It always runs on the stub. It also runs on the real drop when `data/city/replay/hai_test*.parquet` exists, and is skipped with a reason otherwise (the files are local only, D-033).
- `test_lr_update_monotone`: LR > 1 never lowers `P`; LR < 1 never raises it.
- `test_ot_no_patch_rule`: planner output contains no `patch_cve` for any `patchable=false` asset; each such asset has a `compensating_for` alternative.
- `test_greedy_beats_cvss_first`: at 40 h, ours removes strictly more city risk than baseline on `demo`.
- `test_uncertainty_order`: P10 ≤ P50 ≤ P90.
- `test_sse_stream`: `/replay/stream` yields ≥ 3 events within 2 s at `speed=50`.

## Acceptance
- All tests above green; `make smoke` still green.
- Startup including planner precompute < 40 s on a laptop; `/whatif` still < 1.0 s p95.
- With `models/UNAVAILABLE` present, the app still starts and `/timeline` streams `SYNTHETIC`-badged points.

## Handoff → P6, P8
Record: replay files used (stub or drop date) and their asset mappings; the threat-level thresholds in effect; the shape of both plan curves; uncertainty cache location and compute time (P8's `make precompute` must include it). Update `defects.md`.
