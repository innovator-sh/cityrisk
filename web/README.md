# CityRisk dashboard (phase 6)

React 18, Vite 5, TypeScript strict, Tailwind 3, TanStack Query 5, Cytoscape, react-leaflet, Recharts.
Spec: `docs/phases/phase_6_dashboard.md`, `research.md` §13 and §14. Decisions and deviations are
logged in `docs/phases/defects.md` as D-601 onwards.

## Run

```bash
cd web
npm ci
npm run dev:mock   # msw serves recorded API responses (no backend needed; `npm run dev` is real mode)
```

Against the real API (from the repository root, after `make setup`):

```bash
make run           # FastAPI on http://localhost:8000 (also rewrites src/api/openapi.json)
cd web && npm run dev:real   # calls VITE_API_URL (default http://localhost:8000)
```

The API allows 60 requests a minute per IP by default and a dashboard session comes close to that
(defects.md D-614); for a local run use `CITYRISK_RATE_LIMIT=off make run`.

Mock mode shows a "Mock data" flag in the header. The fixtures in `mock/fixtures` are the real
API's responses, recorded in-process (D-612); after the API changes, regenerate the types and the
fixtures:

```bash
cd web && npm run gen:api                  # src/api/openapi.json -> src/api/types.gen.ts
.venv/bin/python web/mock/record_snapshot.py   # from the repo root, about 75 s; --quick skips details and what-ifs
```

## Check

```bash
npm run lint && npm run build && npm test   # what CI runs
npm run e2e                                  # Playwright against the mock (needs `npx playwright install chromium` once)
E2E_BASE_URL=http://localhost:5173 E2E_API=real npm run e2e   # same specs against `make run` + `npm run dev:real`
```

## How it is organised

| Path                                       | What it holds                                                                                                                    |
| ------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------- |
| `src/api/types.gen.ts`                     | Wire types generated from the API's `openapi.json` (not edited by hand).                                                         |
| `src/api/types.ts`, `adapters.ts`          | View models the components use, and the only code that maps the wire types onto them (D-604). Contract notes: `API_CONTRACT.md`. |
| `src/api/client.ts`, `hooks.ts`, `sse.ts`  | One function per route, TanStack Query hooks (keys carry the scenario, D-611), the replay SSE hook.                              |
| `src/api/contract.ts`                      | Runtime checks: bare-number walker, badge check, validation against the OpenAPI schemas. Used on fixtures and real responses.    |
| `src/components/Num.tsx`                   | The only component that renders an API number. It attaches the provenance mark. ESLint forbids `.value` as JSX text elsewhere.   |
| `src/components/ProvenanceMark.tsx`        | Shape mark with a tooltip from `badge.detail` (D-602). The header "Sources" switch shows the words.                              |
| `src/graph/`                               | Pure layouts (`layout.ts`, unit-tested), the Cytoscape canvas, attack path, service impact and map views.                        |
| `src/panels/`, `src/sheet/`, `src/layout/` | Page sections, the asset drawer and the shell.                                                                                   |
| `mock/`                                    | msw handlers, the recorder and fixtures. Dynamically imported, so a real build does not ship them.                               |
| `e2e/`                                     | Playwright specs for the guide's acceptance checks; routes of P5 and P7 are skipped with `E2E_API=real`.                         |

## Rules this code keeps

- The browser never computes a number. `src/format.ts` only changes units and rounding.
- Every number has a provenance mark (`data-number` next to `data-badge`); tests and e2e walk the page.
- No network call leaves localhost: fonts are self-hosted (IBM Plex Sans, SIL OFL) and the map has no tiles.
- Two themes, dark by default, light from the header switch. Colours are CSS variables in `src/index.css` (one block per theme, same names); `src/theme.test.ts` keeps every text colour at WCAG AA contrast in both.
