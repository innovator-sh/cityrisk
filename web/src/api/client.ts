import {
  adaptAsset,
  adaptAssumptions,
  adaptCity,
  adaptGraph,
  adaptPlan,
  adaptSummary,
  adaptTimeline,
} from './adapters'
import type {
  AssetDetail,
  AssetSummary,
  AssumptionsOut,
  CascadeOut,
  City,
  Explain,
  Graph,
  Health,
  ModelCard,
  PathsOut,
  Plan,
  ReplayStarted,
  ReplayStartRequest,
  Timeline,
  Uncertainty,
  WhatIfOut,
  WhatIfRequest,
} from './types'

export const API_MODE: 'mock' | 'real' = import.meta.env.VITE_API_MODE === 'mock' ? 'mock' : 'real'

/** Mock mode is served by msw on the same origin; real mode calls the FastAPI app. */
export const API_BASE =
  API_MODE === 'mock' ? '/api' : `${import.meta.env.VITE_API_URL ?? 'http://localhost:8000'}/api`

export class ApiError extends Error {
  readonly status: number
  constructor(status: number, detail: string) {
    super(detail)
    this.name = 'ApiError'
    this.status = status
  }
}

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
    throw new ApiError(res.status, detail)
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

export const api = {
  health: () => request<Health>('/health'),
  city: () => request<City>('/city').then(adaptCity),
  scenario: (name: string) =>
    request<City>(`/scenario/${encodeURIComponent(name)}`).then(adaptCity),
  assets: (q: AssetQuery = {}) =>
    request<AssetSummary[]>(`/assets${qs({ ...q })}`).then((rows) => rows.map(adaptSummary)),
  asset: (id: string) => request<AssetDetail>(`/assets/${encodeURIComponent(id)}`).then(adaptAsset),
  graph: (kind: 'network' | 'dependency') =>
    request<Graph>(`/graph${qs({ kind })}`).then(adaptGraph),
  paths: (id: string, k = 3) => request<PathsOut>(`/paths/${encodeURIComponent(id)}${qs({ k })}`),
  cascade: (id: string) => request<CascadeOut>(`/cascade/${encodeURIComponent(id)}`),
  whatif: (body: WhatIfRequest) =>
    request<WhatIfOut>('/whatif', { method: 'POST', body: JSON.stringify(body) }),
  assumptions: () => request<AssumptionsOut>('/assumptions').then(adaptAssumptions),
  putAssumptions: (values: Record<string, number>) =>
    request<unknown>('/assumptions', { method: 'PUT', body: JSON.stringify(values) }),
  modelCard: () => request<ModelCard>('/model-card'),
  timeline: () => request<Timeline>('/timeline').then(adaptTimeline),
  uncertainty: () => request<Uncertainty>('/uncertainty'),
  plan: (budgetHours = 40) =>
    request<Plan>('/plan', {
      method: 'POST',
      body: JSON.stringify({ budget_hours: budgetHours }),
    }).then(adaptPlan),
  replayStart: (body: ReplayStartRequest) =>
    request<ReplayStarted>('/replay/start', { method: 'POST', body: JSON.stringify(body) }),
  replayStop: (replayId: string) =>
    request<unknown>('/replay/stop', {
      method: 'POST',
      body: JSON.stringify({ replay_id: replayId }),
    }),
  explain: (id: string) => request<Explain>(`/explain/${encodeURIComponent(id)}`),
}
