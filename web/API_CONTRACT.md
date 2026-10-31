# API contract: what the dashboard expects from phase 4 (and 5, 7)

For the phase 4 owner. `web/src/api/types.ts` is the single source of the shapes below, and
`web/mock/fixtures/**` is a recorded example of every response (real engine output on the demo
baseline). `web/src/api/contract.ts` has the checks the dashboard runs on responses: every numeric
field is `{value, badge}` except `lat`, `lon`, `rank`, `asset_count`, `seed`, `startup_ms`, `trials`,
`version`, `schema_version`, `*_at` and the counts in `sector_counts`.

`phase_4_api.md` names the response models but leaves their fields open (defects.md D-604). Where
the dashboard needed a field the guide does not list, it is marked **proposed**. If a different
shape is better on your side, say so and the dashboard adapts in `src/api/adapters` and `types.ts`
only; nothing else reads the wire shape. Please keep each difference in D-604.

## Routes and fields

| Route                                                                        | Response, with the fields the UI reads                                                                                                                                                                                                                         |
| ---------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `GET /api/health`                                                            | `status, version, profile, scenario, seed, manifest_sha, models_loaded[], startup_ms`, and **proposed** `feeds: [{name, fetched_at}]` (the header shows feed names and dates)                                                                                  |
| `GET /api/city`                                                              | `profile, scenario, asset_count, sector_counts, city_risk: Num, band: {p10,p50,p90} \| null, threat_level: {level, ratio: Num \| null}, top: AssetSummary[5]`                                                                                                  |
| `GET /api/assets?sector=&sort=gateway_value\|p\|impact&limit=`               | `AssetSummary[]`: `asset_id, name, sector, asset_type, zone, exposure_class, lat, lon, rank, P, G, R, urgency, confidence, top_driver, patchable, weaknesses`, plus **proposed** `G_share: Num` (percent of city risk) and `cvss_max: Num \| null`             |
| `GET /api/assets/{id}`                                                       | `AssetSummary` plus `vulns[]`, `paths[]`, `controls[]`, `why` (LikelihoodTrace fields plus **proposed** `entry_weight`, `reach`, `impact_single`, `impact_by_sector`), and **proposed** `fixes[]` (single-action what-ifs touching the asset) and `refusals[]` |
| `GET /api/graph?kind=network\|dependency`                                    | Cytoscape `{kind, elements:{nodes:[{data}], edges:[{data}]}}`; node data has `id,label,sector,zone,asset_type,lat,lon,g_decile: Num`; edge data has `f: Num` (network) or `dep_type, tolerance_hours: Num, redundancy_group` (dependency)                      |
| `GET /api/paths/{id}?k=`                                                     | `{asset_id, paths:[{hops:[{asset_id,name,p_local,f_in,attack_ids}], prob}]}`                                                                                                                                                                                   |
| `GET /api/cascade/{id}`                                                      | `{asset_id, impact: Num, steps:[{t: Num, down: asset_id[]}], hours_lost:[{asset_id, hours: Num}]}` (see gap 2)                                                                                                                                                 |
| `POST /api/whatif`                                                           | request `{actions:[{id,target}], assumption_overrides?}`; response `before, after, delta, delta_pct (percent points), changed_assets[], refusals[{action, reason, alternatives[]}]`                                                                            |
| `GET /api/assumptions`, `PUT /api/assumptions`                               | `{items:[{key, value: Num, default: Num, min: Num \| null, max: Num \| null}], actions: ActionSpec[]}` (see gap 1); PUT takes `{key: number}`                                                                                                                  |
| `GET /api/model-card`                                                        | `{markdown, metrics: {name: {metric, value: Num, split, gate_passed}}}`                                                                                                                                                                                        |
| `POST /api/plan` (P5)                                                        | `{budget_hours: Num, ours[], baseline[], ours_curve[], baseline_curve[], ot_refusals[]}`; steps carry `action, asset_id, effort_hours, delta, cumulative_hours, cumulative_removed`                                                                            |
| `GET /api/timeline`, `POST /api/replay/start`, `GET /api/replay/stream` (P5) | `{points:[TimelinePoint], kev_markers[]}`; the SSE stream sends one `TimelinePoint` per message and an `end` event                                                                                                                                             |
| `GET /api/explain/{id}` (P7)                                                 | `{summary, why[], fix, grounding:{stripped, template_used}}`                                                                                                                                                                                                   |

## Gaps found while building the UI

1. **No route exposes `config/actions.json`.** The what-if picker needs each action's id, target kind,
   effort and description. The mock puts them in `/api/assumptions` as `actions`; a separate
   `/api/actions` is equally fine.
2. **The engine returns `hours_lost` per node, not the set of down nodes at each step.** The Service
   impact slider and the cascade tab need `steps[].down`. The recorder rebuilds it by running
   `cascade` at 97 horizons per asset, which is fine offline but not at request time. A
   step-wise helper in `engine/cascade.py` would be exact and cheap.
3. **Per-asset fix list.** The Fixes tab lists single actions with their city-wide delta. The mock
   precomputes them; a server-side list (planner candidates for that asset) avoids the UI
   issuing many `/whatif` calls.
4. **Recent activity has no route.** It is a client-side session log plus signals from `/health`
   and the KEV markers (D-608). No API work needed unless you want a server-side log.
5. **KEV markers** are dates from 2018 to 2026, so they cannot sit on the replay's time axis; the UI
   lists them under the threat chart (D-609). If P5 gives each marker a replay timestamp, the UI will plot it.
6. **`percent` fields**: `delta_pct` and `G_share` are percent points (`-20.4` means 20.4 % lower),
   `P` and `f` are probabilities in 0..1.
