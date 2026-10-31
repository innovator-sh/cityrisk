# Phase 5 — Dynamics: anomaly LR update, uncertainty, planner, timeline, replay

**Goal:** the "changing threat levels" and "recommend preventive measures" halves of PS 03: a live replay of real dataset segments that moves `P` through a likelihood-ratio update, P10/P50/P90 bands, a greedy planner that beats a CVSS-first baseline under a 40-hour budget while obeying the OT rule, and the API routes that expose them.

**Owner:** B (engine, API) + M (replay data). **Budget:** 3–4 hours. **Spec:** §10.4, §10.8, §10.9, §13 (remaining routes), §12.1, §9.4.

## Prerequisites
- P2, P4 DONE. P3 has committed `models/lr_table.json` (or `models/UNAVAILABLE`), `models/metrics.json`, and the joblib models exist locally.
- P1 narrative IDs known (Water Pump Stn-2 equivalent, Substation-07 equivalent).

## Scope
**In:** `engine/timeline.py, uncertainty.py, planner.py`; `ml/replay.py`; routes `/timeline, /replay/start, /replay/stream (SSE), /uncertainty, /plan`; tests.
**Out:** UI (P6), explainer (P7).

## Steps

### P5-1 Replay source (`ml/replay.py`, adapter `TelemetrySource`)
- `HAIReplay(file, process="P3", model=hai_if)`: windows the chosen HAI test file exactly as P3 did, scores each window, maps to synthetic asset `WTR-xxx` (the pump station / water SCADA from `narrative.json`), yields `{ts, asset_id, score, label, source_dataset:"hai"}` at `speed×` real time.
- `MSUReplay(file, model=msu_rf)`: scores rows, smooths P(Attack) over 10 rows, maps to the substation relay asset, yields the same record shape.
- Both read the `MODEL` badge detail from `models/metrics.json`. If `models/UNAVAILABLE` exists, a `SyntheticReplay` yields a labelled sine+noise stream badged `SYNTHETIC` and the API reports `models_loaded: []`.
- Precompute each replay segment once to `data/city/replay/<source>_<file>.parquet` so demo playback is file reads, not model inference (Render 0.1 CPU).

### P5-2 LR update (`engine/timeline.py`, §10.4)
- `lookup(model, score) → lr` via `ml.lr_table` (edges → bin → clipped LR).
- Per tick for asset a: `lr_eff = max(lr over last 5 ticks)`; `odds' = odds(p_local[a]) × lr_eff`; `p_local'[a] = odds'/(1+odds')`.
- Recompute `P`, `city_risk` with **common random numbers** (same MC seed) so the timeline moves only because the prior moved.
- Threat level from `city_risk / baseline_city_risk`: `baseline < 1.1 ≤ elevated < 1.3 ≤ high` (store the thresholds in `assumptions.yaml` as `threat_level_ratios` — add the key, badge `ASSUMPTION`).
- Emit `TimelinePoint{ts, asset_id, score, lr, p_before, p_after, city_risk, threat_level, badges}`; keep an in-memory ring buffer plus KEV "markers" (dates from `kev.json` for the CVEs in the city) for the UI's annotated chart.

### P5-3 Uncertainty (`engine/uncertainty.py`, §10.8)
- 40 outer draws: `p_local ~ Beta(mean=p, concentration=20)`, `f ~ Beta(mean=f, concentration=20)`, `tolerance_hours × U(0.7, 1.3)`; 1,000 inner MC trials per draw.
- Report P10/P50/P90 for `P[a]`, `Impact({a})`, `city_risk`.
- Runs on demand (`GET /uncertainty`) and caches to `data/city/cache/uncertainty.json`; `make precompute` (P8) builds it ahead of the demo.
- Test: `P10 ≤ P50 ≤ P90` everywhere; widening concentration from 20 to 5 widens the city band.

### P5-4 Planner (`engine/planner.py`, §10.9)
- Candidate actions: every applicable `actions.json` action × target (edges on paths into OT, assets with weaknesses, vulns, dependency groups with low tolerance). Cap candidates at 200 by pre-sorting on a cheap heuristic (`G` of the touched asset) — record this as an assumption.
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
- `test_hai_attack_raises_p`: replaying a labelled attack window raises `P` of the mapped asset; a normal window does not raise it above baseline + 1 SE.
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
Record: replay files precomputed and their asset mappings; the threat-level thresholds added to `assumptions.yaml`; the shape of both plan curves; uncertainty cache location and compute time (P8's `make precompute` must include it).
