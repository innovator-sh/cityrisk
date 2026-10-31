# Phase 6 — Dashboard (React + Vite + TypeScript)

**Goal:** the judge-facing surface: a city map coloured by gateway value, a priority list, a drawer that answers "why is this high risk?", a what-if panel that shows the city-wide Δ, the plan chart (CVSS-first vs ours), the live threat timeline, and a `Badge` on every number. It starts against a mock API on hour 1 and switches to the real API when P4 lands.

**Owner:** F. **Budget:** 6–8 hours, in parallel with P1–P5. **Spec:** §14, §13 (contract), §0.2 badges.

## Prerequisites
- P0 DONE (`web/` Vite scaffold, `Badge.tsx` stub, `schemas/`).
- For real wiring: P4 DONE and `web/src/api/openapi.json` committed. Until then, use the mock server in P6-1.

## Scope
**In:** everything under `web/`; a mock API; generated TS client; the ten panels of §14; offline basemap; e2e smoke with Playwright.
**Out:** any risk computation in the browser (the UI never derives a number; it displays `Number.value` with its badge). Styling beyond a clean, legible default.

## Stack (pinned in `web/package.json`)
Node ≥ 20 (CI pins 20). React 18, Vite 5 (both pinned at the P0 scaffold because `create-vite@latest` now produces React 19, D-008), TypeScript strict, TanStack Query 5, `react-leaflet` 4 + Leaflet 1.9, Cytoscape 3 + `react-cytoscapejs`, Recharts 2, Tailwind 3, `openapi-typescript` (client types), `msw` (mock server), Playwright (e2e), `eslint` + `prettier`.

## Steps

### P6-1 Mock API first (`web/mock/`)
- `msw` handlers for every §13 route returning fixtures generated from `tests/fixtures/mini_city/` **plus** a hand-written 90-asset `demo` fixture whose numbers are obviously fake (`value: 1.0`, badge `SYNTHETIC`, detail `"mock"`). The mock is only for layout; the e2e tests run against the real API later.
- `VITE_API_MODE=mock|real` switch; `npm run dev:mock`.

### P6-2 Typed client (`web/src/api/`)
- `npm run gen:api` → `openapi-typescript web/src/api/openapi.json -o web/src/api/types.ts`. Until P4 exists, check in a hand-maintained `types.ts` mirroring §13 and replace it when the real file lands (`tests/test_api_smoke.py::test_openapi_in_sync` on the backend side keeps them honest).
- `client.ts`: one function per route, TanStack Query hooks (`useCity`, `useAssets`, `useAsset(id)`, `usePaths(id)`, `useCascade(id)`, `useWhatIf()`, `usePlan()`, `useTimeline()`, `useUncertainty()`, `useAssumptions()`, `useModelCard()`), SSE hook `useReplayStream(replayId)`.

### P6-3 `Badge` and `Num` primitives (`web/src/components/`)
- `Badge{kind, detail}` renders a small chip with colour by kind and `title=detail`; `data-badge={kind}` for tests.
- `Num{n: Number, format}` renders `value` + `Badge`. **No component renders a raw number from the API**; the lint rule `no-restricted-syntax` forbids `{asset.P.value}` outside `Num`. `web/tests/badges.spec.ts` (Playwright) asserts that every element with `data-number` has a sibling `data-badge`.

### P6-4 Layout and panels (§14)
```
<Header>   CityRisk P50 (P10–P90 when present) · trend arrow · threat level pill · profile · seed · feed dates (from /health manifest)
<Main>
  <MapPanel>        react-leaflet; nodes coloured by G decile (10-step sequential scale); click → drawer; offline basemap (see P6-5)
  <PriorityList>    top 10 by G: name, sector, P, G, urgency (24h/7d/30d), confidence, badges; click → drawer
  <GraphPanel>      Cytoscape; toggle dependency|network; highlight the cascade of the selected asset; edge width ∝ f
  <WhatIfPanel>     action picker (from /assumptions + actions), target picker, "Apply" → live Δ% with before/after Num
  <PlanChart>       Recharts line: risk removed vs effort hours, two series "CVSS-first" and "CityRisk"; OT refusals listed below
  <ThreatTimeline>  Recharts area: city_risk over ticks; KEV markers as reference lines; replay controls (source, file, speed, start/stop)
<Drawer tabs>  Overview · Vulnerabilities (CVE, CVSS src, EPSS, KEV, p_source — all with FEED/MODEL badges) · Paths (hops with ATT&CK IDs) · Cascade (24 h down-node timeline) · Why (LikelihoodTrace rendered as a waterfall: vuln_p, floors, EDR, entry weight, reach, downstream PHE) · Fixes (actions for this asset with Δ city risk each; OT-rule refusals shown with alternatives) · Explain (P7 fills; show template text now)
<Footer>   "Synthetic data. No real infrastructure scanned." · model card link · assumptions panel link
```
`AssumptionsPanel` (read-only table of `assumptions.yaml` with badge keys; sliders that call `PUT /assumptions` and refetch `/city`). `ModelCardPanel` renders the markdown from `/model-card`.

### P6-5 Offline basemap
Default: no tile server. Render a vector outline from `web/public/geo/mumbai_outline.geojson` (hand-drawn simplified polygon in the same bbox the generator uses) plus a light grid. Optional `VITE_TILES=carto` switches to CARTO tiles with attribution; OSM/CARTO terms are not re-verified (§14), so default off. Venue internet is assumed absent (§21).

### P6-6 Waterfall for "Why" (the judge question)
Build the waterfall from `LikelihoodTrace` + `R` decomposition returned by `/assets/{id}`: bars for `vuln_p` (per CVE), `weakness floor`, `EDR factor`, `entry weight`, `reach via parents`, then `impact` components (hours_lost × loss_rate by sector of downstream nodes). Each bar is a `Num`. Caption line: "P = p_local × Reach; Risk view R = P × Impact({a}); ranked by G" so the arithmetic is on screen.

### P6-7 What-if UX rules
- Before/after shown as two `Num`s and a Δ% pill; colour only by sign.
- Applying an action that the OT rule refuses shows the refusal text and the alternatives inline; clicking an alternative applies it.
- "Reset" clears session what-ifs (they are client-side lists sent with each `/whatif` call; nothing is persisted server-side).
- Target < 1.5 s round-trip for a what-if (§17.5 P6 acceptance); show a skeleton, not a spinner.

### P6-8 e2e smoke (Playwright, real API)
With `make run` up: loads `/`, header shows a `GRAPH` badge on city risk; clicking the top asset opens the drawer with ≥ 1 `FEED` badge on a CVE row; applying the narrative `segment` action yields a negative Δ; starting a `hai` replay changes the threat timeline within 5 s; every `data-number` has a `data-badge`.

## Acceptance
- `npm run lint && npm run build` clean; bundle < 2 MB gzipped.
- `npm run dev:mock` renders all panels with mock data; `npm run dev` against `make run` renders real data.
- Playwright suite green against the real API (P4+P5).
- No raw numeric from the API is rendered outside `Num` (lint rule + e2e badge walker).
- Works with Wi-Fi off (no tile, font or CDN requests; verify in the network tab).

## Handoff → P7, P8
Record: the `Explain` tab's expected JSON shape (`{summary, why[], fix, grounding: {stripped: n, template_used: bool}}`) so P7 matches it; the build command and env vars for P8's Docker image; the Playwright command for the P8 runbook. Update `defects.md`.
