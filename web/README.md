# CityRisk dashboard (phase 6)

React 18, Vite 5, TypeScript strict, Tailwind 3, TanStack Query 5, Cytoscape, react-leaflet, Recharts.
Spec: `docs/phases/phase_6_dashboard.md`, `research.md` §13 and §14. Decisions and deviations are
logged in `docs/phases/defects.md` as D-601 onwards.

## Run

```bash
cd web
npm ci
npm run dev:mock   # msw serves a recorded engine snapshot (default; no backend needed)
npm run dev:real   # calls the FastAPI app at VITE_API_URL (default http://localhost:8000) once phase 4 is up
```

Mock mode shows a "Mock data" flag in the header. Fixtures live in `mock/fixtures` and are
produced by running the real engine on `data/city/<scenario>` (D-601):

```bash
python web/mock/record_snapshot.py        # from the repo root, about 80 s; --quick skips what-ifs and cascades
```

## Check

```bash
npm run lint && npm run build && npm test   # what CI runs
npm run e2e                                  # Playwright against the mock (needs `npx playwright install chromium` once)
E2E_BASE_URL=http://localhost:5173 npm run e2e   # same specs against a running real stack
```

## How it is organised

| Path                                       | What it holds                                                                                                                     |
| ------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------- |
| `src/api/types.ts`                         | Wire types, a proposal until phase 4 publishes `openapi.json` (D-604). `API_CONTRACT.md` lists the open points for the API owner. |
| `src/api/client.ts`, `hooks.ts`, `sse.ts`  | One function per route, TanStack Query hooks, the replay SSE hook.                                                                |
| `src/api/contract.ts`                      | Runtime contract checks (bare-number walker, badge check). Reused on real responses.                                              |
| `src/components/Num.tsx`                   | The only component that renders an API number. It attaches the provenance mark. ESLint forbids `.value` as JSX text elsewhere.    |
| `src/components/ProvenanceMark.tsx`        | Shape mark with a tooltip from `badge.detail` (D-602). The header "Sources" switch shows the words.                               |
| `src/graph/`                               | Pure layouts (`layout.ts`, unit-tested), the Cytoscape canvas, attack path, service impact and map views.                         |
| `src/panels/`, `src/sheet/`, `src/layout/` | Page sections, the asset drawer and the shell.                                                                                    |
| `mock/`                                    | msw handlers, the snapshot recorder and fixtures. Dynamically imported, so a real build does not ship them.                       |
| `e2e/`                                     | Playwright specs for the guide's acceptance checks.                                                                               |

## Rules this code keeps

- The browser never computes a number. `src/format.ts` only changes units and rounding.
- Every number has a provenance mark (`data-number` next to `data-badge`); tests and e2e walk the page.
- No network call leaves localhost: fonts are self-hosted (IBM Plex Sans, SIL OFL) and the map has no tiles.
- Dark theme first. Colours are CSS variables in `src/index.css`; a light theme is a second variable block.
