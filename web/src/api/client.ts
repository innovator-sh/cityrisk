import {
  adaptActions,
  adaptAsset,
  adaptAssumptions,
  adaptCascade,
  adaptCity,
  adaptGraph,
  adaptHealth,
  adaptModelCard,
  adaptPaths,
  adaptPlan,
  adaptReplayStarted,
  adaptSummary,
  adaptTimeline,
  adaptUncertainty,
  adaptWhatIf,
} from './adapters'
import { getScenario } from './scenario'
import type { components } from './types.gen'
import type { Explain, LabOut, ReplayStartRequest, TwinOut, WhatIfRequest } from './types'

type W = components['schemas']

export const API_MODE: 'mock' | 'real' = import.meta.env.VITE_API_MODE === 'mock' ? 'mock' : 'real'

/** Mock mode is served by msw on the same origin; real mode calls the FastAPI app. */
export const API_BASE =
  API_MODE === 'mock' ? '/api' : `${import.meta.env.VITE_API_URL ?? 'http://localhost:8000'}/api`

export class ApiError extends Error {
  readonly status: number
  /** `X-Request-ID` of the failed call, so an error can be matched to the API log. */
  readonly requestId: string | null
  /** Seconds until the API accepts requests again (429 only). */
  readonly retryAfter: number | null
  constructor(status: number, detail: string, requestId: string | null, retryAfter: number | null) {
    super(detail)
    this.name = 'ApiError'
    this.status = status
    this.requestId = requestId
    this.retryAfter = retryAfter
  }
}

/** One sentence for an error banner: what failed, how long to wait on a 429, and the request ID. */
export function describeError(err: unknown, what: string): string {
  if (err instanceof ApiError) {
    if (err.status === 429)
      return `${what}: the API is rate limited. Try again${err.retryAfter ? ` in ${err.retryAfter} s` : ' shortly'}.`
    const id = err.requestId ? ` (request ${err.requestId})` : ''
    return `${what}: ${err.message}${id}.`
  }
  return `${what}. Check that the API is running and try again.`
}

/**
 * Retry a failed query once, and only when the server may recover: a 4xx (unknown route, rate
 * limit, bad request) is final, and retrying it would spend the API's per-minute request budget.
 */
export const shouldRetry = (failures: number, err: unknown): boolean =>
  failures < 2 && !(err instanceof ApiError && err.status >= 400 && err.status < 500)

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...init?.headers },
    credentials: 'include', // PUT /assumptions is cookie-scoped (phase_4 P4-4)
  })
  if (!res.ok) {
    let detail = res.statusText
    try {
      const body = (await res.json()) as { detail?: unknown }
      if (typeof body.detail === 'string') detail = body.detail
    } catch {
      /* keep the status text */
    }
    const retry = Number(res.headers.get('Retry-After'))
    throw new ApiError(
      res.status,
      detail,
      res.headers.get('X-Request-ID'),
      Number.isFinite(retry) && retry > 0 ? retry : null,
    )
  }
  return (await res.json()) as T
}

export interface AssetQuery {
  sector?: string
  sort?: 'gateway_value' | 'p' | 'impact'
  limit?: number
}

const qs = (params: Record<string, string | number | undefined>) => {
  const q = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) if (v !== undefined) q.set(k, String(v))
  const s = q.toString()
  return s ? `?${s}` : ''
}

/** Scenario-aware reads carry the scenario the browser chose (scenario.ts). */
const sc = () => ({ scenario: getScenario() })

export const api = {
  health: () => request<W['HealthOut']>('/health').then(adaptHealth),
  city: () => request<W['CityOut']>(`/city${qs(sc())}`).then(adaptCity),
  assets: (q: AssetQuery = {}) =>
    request<W['AssetOut'][]>(`/assets${qs({ ...q, ...sc() })}`).then((rows) =>
      rows.map(adaptSummary),
    ),
  asset: (id: string) =>
    request<W['AssetDetailOut']>(`/assets/${encodeURIComponent(id)}${qs(sc())}`).then(adaptAsset),
  graph: (kind: 'network' | 'dependency') =>
    request<W['GraphOut']>(`/graph${qs({ kind, ...sc() })}`).then(adaptGraph),
  paths: (id: string, k = 3) =>
    request<W['PathsOut']>(`/paths/${encodeURIComponent(id)}${qs({ k, ...sc() })}`).then(
      adaptPaths,
    ),
  cascade: (id: string) =>
    request<W['CascadeOut']>(`/cascade/${encodeURIComponent(id)}${qs(sc())}`).then(adaptCascade),
  whatif: (body: WhatIfRequest) =>
    request<W['WhatIfOut']>('/whatif', {
      method: 'POST',
      body: JSON.stringify({ ...body, ...sc() }),
    }).then(adaptWhatIf),
  lab: () => request<LabOut>(`/lab${qs(sc())}`),
  twin: (assetId: string) =>
    request<TwinOut>('/twin', {
      method: 'POST',
      body: JSON.stringify({ asset_id: assetId, ...sc() }),
    }),
  actions: () => request<W['ActionSpecOut'][]>('/actions').then(adaptActions),
  assumptions: () => request<W['AssumptionsOut']>('/assumptions').then(adaptAssumptions),
  putAssumptions: (values: Record<string, number>) =>
    request<W['AssumptionsOut']>('/assumptions', {
      method: 'PUT',
      body: JSON.stringify(values),
    }).then(adaptAssumptions),
  resetAssumptions: () =>
    request<W['AssumptionsOut']>('/assumptions', { method: 'DELETE' }).then(adaptAssumptions),
  modelCard: () => request<W['ModelCardOut']>('/model-card').then(adaptModelCard),
  // P5 routes are typed by the generated wire types; explain (P7) has none yet.
  timeline: () => request<W['TimelineOut']>('/timeline').then(adaptTimeline),
  uncertainty: () => request<W['UncertaintyOut']>(`/uncertainty${qs(sc())}`).then(adaptUncertainty),
  plan: (budgetHours = 40) =>
    request<W['PlanOut']>('/plan', {
      method: 'POST',
      body: JSON.stringify({ budget_hours: budgetHours, ...sc() }),
    }).then(adaptPlan),
  replaySources: () => request<W['ReplaySourcesOut']>('/replay/sources'),
  replayStart: (body: ReplayStartRequest) =>
    request<W['ReplayStartOut']>('/replay/start', {
      method: 'POST',
      body: JSON.stringify(body),
    }).then(adaptReplayStarted),
  replayStop: (replayId: string) =>
    request<W['ReplayStopOut']>('/replay/stop', {
      method: 'POST',
      body: JSON.stringify({ replay_id: replayId }),
    }),
  explain: (id: string) => request<Explain>(`/explain/${encodeURIComponent(id)}${qs(sc())}`),
  compliance: (id: string) =>
    request<W['ComplianceOut']>(`/compliance/${encodeURIComponent(id)}${qs(sc())}`),
  incidentDraft: (id: string) =>
    request<W['IncidentDraftOut']>(`/report/incident-draft/${encodeURIComponent(id)}${qs(sc())}`),
}
