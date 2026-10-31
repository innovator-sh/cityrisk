/**
 * msw handlers: the mock API (defects.md D-601). Serves the recorded engine snapshot under
 * mock/fixtures (see record_snapshot.py). Fixtures load lazily, one file per request, so the mock
 * costs nothing in a real-mode build. Limits of the mock are stated in the response where a
 * number would otherwise look live (multi-action what-ifs, assumption edits).
 */
import { delay, http, HttpResponse } from 'msw'
import type {
  AssetDetail,
  AssetSummary,
  AssumptionsOut,
  City,
  Num,
  Plan,
  ReplayStartRequest,
  Timeline,
  WhatIfOut,
  WhatIfRequest,
} from '../src/api/types'
import { explainFor } from './explain'

const files = import.meta.glob('./fixtures/**/*.json', { import: 'default' })

async function fixture<T>(path: string): Promise<T> {
  const load = files[`./fixtures/${path}`]
  if (!load) throw new HttpResponse(null, { status: 404 })
  return (await load()) as T
}

// ---- session state of the mock server ----------------------------------------------------------
let scenario = 'baseline'
let overrides: Record<string, number> = {}
const replays = new Map<string, ReplayStartRequest>()

const mockNum = (value: number, detail: string): Num => ({
  value,
  badge: { kind: 'GRAPH', detail },
})

async function scenarioFile<T>(name: 'city' | 'assets'): Promise<T> {
  const path = `${scenario}/${name}.json`
  return (await fixture<T>(files[`./fixtures/${path}`] ? path : `baseline/${name}.json`)) as T
}

const SORT_KEYS: Record<string, (a: AssetSummary) => number> = {
  gateway_value: (a) => a.G.value,
  p: (a) => a.P.value,
  impact: (a) => a.R.value,
}

export const handlers = [
  http.get('/api/health', async () => {
    const h = await fixture<Record<string, unknown>>('health.json')
    return HttpResponse.json({ ...h, scenario })
  }),

  http.get('/api/city', async () => HttpResponse.json(await scenarioFile<City>('city'))),

  http.get('/api/scenario/:name', async ({ params }) => {
    const name = String(params.name)
    if (!files[`./fixtures/${name}/city.json`]) {
      return HttpResponse.json({ detail: `unknown scenario ${name}` }, { status: 404 })
    }
    scenario = name
    return HttpResponse.json(await scenarioFile<City>('city'))
  }),

  http.get('/api/assets', async ({ request }) => {
    const q = new URL(request.url).searchParams
    let rows = await scenarioFile<AssetSummary[]>('assets')
    const sector = q.get('sector')
    if (sector) rows = rows.filter((a) => a.sector === sector)
    const key = SORT_KEYS[q.get('sort') ?? 'gateway_value'] ?? SORT_KEYS.gateway_value
    rows = [...rows].sort((a, b) => key(b) - key(a))
    const limit = Number(q.get('limit') ?? 0)
    return HttpResponse.json(limit > 0 ? rows.slice(0, limit) : rows)
  }),

  http.get('/api/assets/:id', async ({ params }) => {
    const id = String(params.id)
    if (!files[`./fixtures/assets/${id}.json`]) {
      return HttpResponse.json({ detail: `unknown asset ${id}` }, { status: 404 })
    }
    const detail = await fixture<AssetDetail>(`assets/${id}.json`)
    const live = (await scenarioFile<AssetSummary[]>('assets')).find((a) => a.asset_id === id)
    return HttpResponse.json(live ? { ...detail, ...live } : detail)
  }),

  http.get('/api/graph', async ({ request }) => {
    const kind = new URL(request.url).searchParams.get('kind') ?? 'network'
    if (kind !== 'network' && kind !== 'dependency') {
      return HttpResponse.json({ detail: 'kind must be network or dependency' }, { status: 422 })
    }
    return HttpResponse.json(await fixture(`graph_${kind}.json`))
  }),

  http.get('/api/paths/:id', async ({ params, request }) => {
    const id = String(params.id)
    const k = Number(new URL(request.url).searchParams.get('k') ?? 3)
    const detail = await fixture<AssetDetail>(`assets/${id}.json`)
    return HttpResponse.json({ asset_id: id, paths: detail.paths.slice(0, k) })
  }),

  http.get('/api/cascade/:id', async ({ params }) =>
    HttpResponse.json(await fixture(`cascade/${String(params.id)}.json`)),
  ),

  http.post('/api/whatif', async ({ request }) => {
    const body = (await request.json()) as WhatIfRequest
    const city = await scenarioFile<City>('city')
    const before = city.city_risk
    await delay(150)
    const table = await fixture<Record<string, WhatIfOut>>('whatifs.json')
    const found = body.actions.map((a) => table[`${a.id}|${a.target}`])
    if (body.actions.length === 1 && found[0]) return HttpResponse.json(found[0])
    // Mock limit: combinations are the sum of the recorded single-action deltas (no interactions).
    const note = 'mock: sum of recorded single-action deltas, interactions not modelled'
    const delta = found.reduce((s, w) => s + (w ? w.delta.value : 0), 0)
    const out: WhatIfOut = {
      before,
      after: mockNum(before.value + delta, note),
      delta: mockNum(delta, note),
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

  http.get('/api/assumptions', async () => {
    const a = await fixture<AssumptionsOut>('assumptions.json')
    const items = a.items.map((it) =>
      it.key in overrides ? { ...it, value: { ...it.value, value: overrides[it.key] } } : it,
    )
    return HttpResponse.json({ ...a, items })
  }),

  http.put('/api/assumptions', async ({ request }) => {
    overrides = { ...overrides, ...((await request.json()) as Record<string, number>) }
    // Mock limit: values are stored for the session but results are not recomputed.
    return HttpResponse.json({ ok: true, session_overrides: overrides })
  }),

  http.get('/api/model-card', async () => HttpResponse.json(await fixture('model_card.json'))),

  http.get('/api/timeline', async () =>
    HttpResponse.json(await fixture<Timeline>('timeline.json')),
  ),

  http.get('/api/uncertainty', async () => HttpResponse.json(await fixture('uncertainty.json'))),

  http.post('/api/plan', async () => HttpResponse.json(await fixture<Plan>('plan.json'))),

  http.post('/api/replay/start', async ({ request }) => {
    const body = (await request.json()) as ReplayStartRequest
    const id = `mock-${replays.size + 1}`
    replays.set(id, body)
    return HttpResponse.json({ replay_id: id })
  }),

  http.get('/api/replay/stream', async ({ request }) => {
    const id = new URL(request.url).searchParams.get('replay_id') ?? ''
    const speed = replays.get(id)?.speed ?? 50
    const tl = await fixture<Timeline>('timeline.json')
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

  http.post('/api/replay/stop', async () => HttpResponse.json({ ok: true })),

  http.get('/api/explain/:id', async ({ params }) => {
    const detail = await fixture<AssetDetail>(`assets/${String(params.id)}.json`)
    return HttpResponse.json(explainFor(detail))
  }),
]
