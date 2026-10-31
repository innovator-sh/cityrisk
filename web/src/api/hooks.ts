import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, type AssetQuery } from './client'
import type { WhatIfRequest } from './types'

/** All server state is scoped to the active scenario: switching it invalidates everything. */
export const useHealth = () => useQuery({ queryKey: ['health'], queryFn: api.health })
export const useCity = () => useQuery({ queryKey: ['city'], queryFn: api.city })
export const useAssets = (q: AssetQuery = {}) =>
  useQuery({ queryKey: ['assets', q], queryFn: () => api.assets(q) })
export const useAsset = (id: string | null) =>
  useQuery({ queryKey: ['asset', id], queryFn: () => api.asset(id as string), enabled: !!id })
export const useGraph = (kind: 'network' | 'dependency') =>
  useQuery({ queryKey: ['graph', kind], queryFn: () => api.graph(kind) })
export const usePaths = (id: string | null, k = 3) =>
  useQuery({ queryKey: ['paths', id, k], queryFn: () => api.paths(id as string, k), enabled: !!id })
export const useCascade = (id: string | null) =>
  useQuery({ queryKey: ['cascade', id], queryFn: () => api.cascade(id as string), enabled: !!id })
export const usePlan = (budgetHours = 40) =>
  useQuery({ queryKey: ['plan', budgetHours], queryFn: () => api.plan(budgetHours) })
export const useTimeline = () => useQuery({ queryKey: ['timeline'], queryFn: api.timeline })
export const useUncertainty = () =>
  useQuery({ queryKey: ['uncertainty'], queryFn: api.uncertainty })
export const useAssumptions = () =>
  useQuery({ queryKey: ['assumptions'], queryFn: api.assumptions })
export const useModelCard = () => useQuery({ queryKey: ['model-card'], queryFn: api.modelCard })
export const useExplain = (id: string | null) =>
  useQuery({ queryKey: ['explain', id], queryFn: () => api.explain(id as string), enabled: !!id })

/** What-if requests are POSTs but read-only on the server; nothing is persisted. */
export const useWhatIf = () =>
  useMutation({ mutationFn: (body: WhatIfRequest) => api.whatif(body) })

export function useSwitchScenario() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (name: string) => api.scenario(name),
    onSuccess: () => qc.invalidateQueries(),
  })
}

export function usePutAssumptions() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (values: Record<string, number>) => api.putAssumptions(values),
    onSuccess: () => qc.invalidateQueries(),
  })
}
