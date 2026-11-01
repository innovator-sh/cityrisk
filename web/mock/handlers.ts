/**
 * msw handlers: the mock API (defects.md D-601, D-612). Serves what `record_snapshot.py` recorded
 * from the real API (P4 and P5 routes, one replay run included), in the wire shapes of
 * `src/api/types.gen.ts`, plus a hand-written explain (P7, not built yet). Fixtures
 * load lazily, one file per request, so the mock costs nothing in a real-mode build. Where the
 * mock cannot reproduce the engine (multi-action what-ifs, edits to assumptions, non-baseline
 * graphs and details) the limit is stated in the response or in the README.
 */
import { delay, http, HttpResponse } from 'msw'
import type { components } from '../src/api/types.gen'
import type { LabOut, Num, ReplayStartRequest, TwinOut } from '../src/api/types'

type W = components['schemas']

const files = import.meta.glob('./fixtures/**/*.json', { import: 'default' })

async function fixture<T>(path: string): Promise<T> {
  const load = files[`./fixtures/${path}`]
  if (!load) throw new HttpResponse(null, { status: 404 })
  return (await load()) as T
}

const notFound = (detail: string) => HttpResponse.json({ detail }, { status: 404 })

// ---- session state of the mock server ----------------------------------------------------------
let overrides: Record<string, number> = {}
const replays = new Map<string, ReplayStartRequest>()

const mockNum = (value: number, detail: string): W['Number'] => ({
  value,
  badge: { kind: 'GRAPH', detail },
})

/** `?scenario=` as P4 reads it; no parameter means the served (baseline) scenario. */
const scenarioOf = (url: string) => new URL(url).searchParams.get('scenario') ?? 'baseline'

async function city(scenario: string): Promise<W['CityOut'] | null> {
  const path = `${scenario}/city.json`
  return files[`./fixtures/${path}`] ? await fixture<W['CityOut']>(path) : null
}

const SORT_KEYS: Record<string, (a: W['AssetOut']) => number> = {
  gateway_value: (a) => a.G.value,
  p: (a) => a.P.value,
  impact: (a) => a.impact.value,
}

export const handlers = [
  http.get('/api/health', async () =>
    HttpResponse.json(await fixture<W['HealthOut']>('health.json')),
  ),

  http.get('/api/city', async ({ request }) => {
    const sc = scenarioOf(request.url)
    const c = await city(sc)
    return c ? HttpResponse.json(c) : notFound(`unknown scenario ${sc}`)
  }),

  // P4: a stateless read of one scenario; it does not switch anything.
  http.get('/api/scenario/:name', async ({ params }) => {
    const c = await city(String(params.name))
    return c ? HttpResponse.json(c) : notFound(`unknown scenario ${String(params.name)}`)
  }),

  http.get('/api/assets', async ({ request }) => {
    const q = new URL(request.url).searchParams
    const sc = scenarioOf(request.url)
    if (!files[`./fixtures/${sc}/assets.json`]) return notFound(`unknown scenario ${sc}`)
    let rows = await fixture<W['AssetOut'][]>(`${sc}/assets.json`)
    const sector = q.get('sector')
    if (sector) rows = rows.filter((a) => a.sector === sector)
    const key = SORT_KEYS[q.get('sort') ?? 'gateway_value'] ?? SORT_KEYS.gateway_value
    rows = [...rows].sort((a, b) => key(b) - key(a))
    const limit = Number(q.get('limit') ?? 0)
    if (limit > 0) rows = rows.slice(0, limit)
    // `rank` is the position in this response (P4 schema), so it is renumbered here too.
    return HttpResponse.json(rows.map((a, i) => ({ ...a, rank: i + 1 })))
  }),

  http.get('/api/assets/:id', async ({ params, request }) => {
    const id = String(params.id)
    if (!files[`./fixtures/assets/${id}.json`]) return notFound(`unknown asset ${id}`)
    const detail = await fixture<W['AssetDetailOut']>(`assets/${id}.json`)
    const sc = scenarioOf(request.url)
    if (sc === 'baseline' || !files[`./fixtures/${sc}/assets.json`])
      return HttpResponse.json(detail)
    // Mock limit: only the ranking figures follow the scenario; flaws, paths and controls are baseline.
    const row = (await fixture<W['AssetOut'][]>(`${sc}/assets.json`)).find((a) => a.asset_id === id)
    return HttpResponse.json(
      row
        ? {
            ...detail,
            P: row.P,
            G: row.G,
            G_share: row.G_share,
            R: row.R,
            impact: row.impact,
            urgency: row.urgency,
            confidence: row.confidence,
            top_driver: row.top_driver,
          }
        : detail,
    )
  }),

  // Mock limit: the graph is recorded for the baseline scenario only.
  http.get('/api/graph', async ({ request }) => {
    const kind = new URL(request.url).searchParams.get('kind') ?? 'network'
    if (kind !== 'network' && kind !== 'dependency') {
      return HttpResponse.json({ detail: 'kind must be network or dependency' }, { status: 422 })
    }
    return HttpResponse.json(await fixture(`graph_${kind}.json`))
  }),

  http.get('/api/paths/:id', async ({ params, request }) => {
    const id = String(params.id)
    if (!files[`./fixtures/assets/${id}.json`]) return notFound(`unknown asset ${id}`)
    const k = Number(new URL(request.url).searchParams.get('k') ?? 3)
    const detail = await fixture<W['AssetDetailOut']>(`assets/${id}.json`)
    const paths = detail.paths.slice(0, k)
    return HttpResponse.json({ asset_id: id, count: paths.length, paths })
  }),

  http.get('/api/cascade/:id', async ({ params }) => {
    const id = String(params.id)
    if (!files[`./fixtures/cascade/${id}.json`]) return notFound(`unknown asset ${id}`)
    return HttpResponse.json(await fixture(`cascade/${id}.json`))
  }),

  http.get('/api/lab', async () => {
    await delay(150)
    // Mock limit: recorded on the baseline city; other scenarios reuse it.
    return HttpResponse.json(await fixture<LabOut>('lab.json'))
  }),

  http.post('/api/twin', async ({ request }) => {
    const body = (await request.json()) as { asset_id: string }
    await delay(150)
    // Mock limit: recorded from the real engine on the baseline city; other scenarios reuse it.
    const table = await fixture<Record<string, TwinOut>>('twins.json')
    const found = table[body.asset_id]
    return found ? HttpResponse.json(found) : notFound(`unknown asset ${body.asset_id}`)
  }),

  http.post('/api/whatif', async ({ request }) => {
    const body = (await request.json()) as {
      actions: { id: string; target: string }[]
      scenario?: string | null
    }
    const sc = body.scenario ?? 'baseline'
    const c = await city(sc)
    if (!c) return notFound(`unknown scenario ${sc}`)
    await delay(150)
    const table = await fixture<Record<string, W['WhatIfOut']>>('whatifs.json')
    const found = body.actions.map((a) => table[`${a.id}|${a.target}`])
    if (sc === 'baseline' && body.actions.length === 1 && found[0]) {
      return HttpResponse.json(found[0])
    }
    // Mock limit: combinations (and non-baseline scenarios) are the sum of the recorded
    // single-action deltas from the baseline run; interactions are not modelled.
    const note = 'mock: sum of recorded single-action deltas, interactions not modelled'
    const before = c.city_risk
    const delta = found.reduce((s, w) => s + (w ? w.delta.value : 0), 0)
    const health = await fixture<W['HealthOut']>('health.json')
    const out: W['WhatIfOut'] = {
      scenario: sc,
      seed: health.seed,
      trials: health.trials,
      assumptions_overridden: Object.keys(overrides).sort(),
      before,
      after: mockNum(before.value + delta, note),
      delta: mockNum(delta, note),
      delta_se: mockNum(0, note),
      delta_pct: mockNum((100 * delta) / before.value, note),
      changed_assets: found.flatMap((w) => w?.changed_assets ?? []).slice(0, 12),
      refusals: [
        ...found.flatMap((w) => w?.refusals ?? []),
        ...body.actions
          .filter((_, i) => !found[i])
          .map((action) => ({
            action,
            reason: 'mock: this action was not recorded in the snapshot',
            alternatives: [],
          })),
      ],
    }
    return HttpResponse.json(out)
  }),

  http.get('/api/actions', async () => HttpResponse.json(await fixture('actions.json'))),

  http.get('/api/assumptions', async () => HttpResponse.json(await assumptions())),

  // Mock limit: values are stored for the session but results are not recomputed.
  http.put('/api/assumptions', async ({ request }) => {
    overrides = { ...overrides, ...((await request.json()) as Record<string, number>) }
    return HttpResponse.json(await assumptions())
  }),

  http.delete('/api/assumptions', async () => {
    overrides = {}
    return HttpResponse.json(await assumptions())
  }),

  http.get('/api/model-card', async () => HttpResponse.json(await fixture('model_card.json'))),

  // Before a replay the real API answers with no points and the live state (D-527).
  http.get('/api/timeline', async () =>
    HttpResponse.json(await fixture<W['TimelineOut']>('timeline_idle.json')),
  ),

  http.get('/api/uncertainty', async ({ request }) => {
    const sc = scenarioOf(request.url)
    if (!files[`./fixtures/${sc}/uncertainty.json`]) return notFound(`unknown scenario ${sc}`)
    return HttpResponse.json(await fixture<W['UncertaintyOut']>(`${sc}/uncertainty.json`))
  }),

  // Mock limit: the plan is recorded once per scenario at the default budget; the budget is ignored.
  http.post('/api/plan', async ({ request }) => {
    const body = (await request.json().catch(() => ({}))) as { scenario?: string | null }
    const sc = body.scenario ?? 'baseline'
    if (!files[`./fixtures/${sc}/plan.json`]) return notFound(`unknown scenario ${sc}`)
    return HttpResponse.json(await fixture<W['PlanOut']>(`${sc}/plan.json`))
  }),

  http.post('/api/replay/start', async ({ request }) => {
    const body = (await request.json()) as ReplayStartRequest
    const id = `mock-${replays.size + 1}`
    replays.set(id, body)
    // The recorded start reply says which source this machine really played (fallback included).
    const started = await fixture<W['ReplayStartOut']>('replay_start.json')
    return HttpResponse.json({ ...started, replay_id: id })
  }),

  http.get('/api/replay/stream', async ({ request }) => {
    const id = new URL(request.url).searchParams.get('replay_id') ?? ''
    const speed = replays.get(id)?.speed ?? 50
    const tl = await fixture<W['TimelineOut']>('timeline.json')
    const interval = Math.max(120, 6000 / speed)
    const enc = new TextEncoder()
    let i = 0
    let timer: ReturnType<typeof setInterval> | undefined
    const stream = new ReadableStream({
      start(ctrl) {
        timer = setInterval(() => {
          if (i >= tl.points.length) {
            ctrl.enqueue(enc.encode('event: end\ndata: {}\n\n'))
            clearInterval(timer)
            ctrl.close()
            return
          }
          ctrl.enqueue(enc.encode(`data: ${JSON.stringify(tl.points[i++])}\n\n`))
        }, interval)
      },
      cancel() {
        clearInterval(timer)
      },
    })
    return new HttpResponse(stream, {
      headers: { 'Content-Type': 'text/event-stream', 'Cache-Control': 'no-cache' },
    })
  }),

  http.post('/api/replay/stop', async ({ request }) => {
    const body = (await request.json()) as { replay_id: string }
    return HttpResponse.json({ replay_id: body.replay_id, stopped: true })
  }),

  // P7 routes: recorded from the real API for every asset (record_snapshot.py, record_p7).
  http.get('/api/explain/:id', async ({ params }) => {
    const id = String(params.id)
    if (!files[`./fixtures/explain/${id}.json`]) return notFound(`unknown asset ${id}`)
    return HttpResponse.json(await fixture(`explain/${id}.json`))
  }),

  http.get('/api/compliance/:id', async ({ params }) => {
    const id = String(params.id)
    if (!files[`./fixtures/compliance/${id}.json`]) return notFound(`unknown asset ${id}`)
    return HttpResponse.json(await fixture(`compliance/${id}.json`))
  }),

  http.get('/api/report/incident-draft/:id', async ({ params }) => {
    const id = String(params.id)
    if (!files[`./fixtures/incident/${id}.json`]) return notFound(`unknown asset ${id}`)
    return HttpResponse.json(await fixture(`incident/${id}.json`))
  }),

  http.get('/api/replay/sources', async () =>
    HttpResponse.json(await fixture('replay_sources.json')),
  ),
]

async function assumptions(): Promise<W['AssumptionsOut']> {
  const a = await fixture<W['AssumptionsOut']>('assumptions.json')
  const rows = a.rows.map((r) =>
    r.key in overrides
      ? { ...r, overridden: true, value: { ...r.value, value: overrides[r.key] } as Num }
      : r,
  )
  return { overridden: Object.keys(overrides).sort(), rows }
}
