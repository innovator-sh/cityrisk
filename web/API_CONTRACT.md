# API contract: what the dashboard uses from the API

`src/api/openapi.json` (written by `make run` / `python -m api.openapi_export`) is the contract.
`npm run gen:api` turns it into `src/api/types.gen.ts`; `src/api/adapters.ts` is the only code that
reads those wire types and maps them to the view models in `src/api/types.ts`. Everything below is
what the dashboard depends on, so a change to one of these is a change to the adapters.

## Routes the dashboard calls (Phase 4)

| Route                                                       | Used for                                                                       |
| ----------------------------------------------------------- | ------------------------------------------------------------------------------ |
| `GET /api/health`                                           | feed names and dates, seed, the list of scenarios (`scenarios`)                |
| `GET /api/city?scenario=`                                   | city risk, sector counts, top gateways with `G_share`                          |
| `GET /api/assets?sector=&sort=&limit=&scenario=`            | ranking, search, map. `rank` is the position in the response                   |
| `GET /api/assets/{id}?scenario=`                            | drawer: record, flaws, trace (Why), paths, controls                            |
| `GET /api/graph?kind=network\|dependency&scenario=`         | attack path lanes, service impact, what-if link and supply pickers             |
| `GET /api/paths/{id}?k=&scenario=`, `GET /api/cascade/{id}` | most likely paths; the 24 h cascade (`steps[].down`, `hours_lost`)             |
| `POST /api/whatif {actions, scenario}`                      | Try a fix, drawer fixes, link fix under the map. `delta_pct` is percent points |
| `GET /api/actions`                                          | the what-if picker (added for the dashboard, D-613)                            |
| `GET/PUT/DELETE /api/assumptions`, `GET /api/model-card`    | Assumptions and model panels; sliders use `minimum`/`maximum` and `editable`   |

Sessions are an HttpOnly cookie: the client sends `credentials: 'include'`. Errors show the
`X-Request-ID`; a 429 shows `Retry-After`.

## Fields added to the API for the dashboard (D-613)

`G_share` (percent of city risk) on assets and top gateways, `cvss_max` on assets, and
`GET /api/actions`. All additive and badged, so nothing else changed.

## Routes that do not exist yet

`GET /api/explain/{id}` (P7) is mocked and typed in `src/api/types.ts`; the real API answers 404 and the Explain tab says so.

## Open points for the API owners

1. **City-level threat (D-519).** Over a real replay city risk moves about 0.002 %, so the level stays
   Baseline. The panel therefore shows the replayed asset's own probability per tick.
2. **KEV markers (D-609)** have no replay timestamp, so they are listed under the chart.
3. **Per-asset fix list.** Fixes are measured on demand with `/whatif` (up to 12 calls). A
   server-side "best fixes for this asset" would save them.
4. **Plan budget.** The browser asks for 40 h; the plan chart's x axis follows `budget_hours`.
