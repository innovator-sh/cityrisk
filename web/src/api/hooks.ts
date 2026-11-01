import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, type AssetQuery } from './client'
import { setScenario, useScenario } from './scenario'
import type { WhatIfRequest } from './types'

/**
 * Server state that depends on the scenario carries it in the query key, so switching scenario
 * fetches the new data and keeps the old in cache (switching back is instant).
 */
export const useHealth = () => useQuery({ queryKey: ['health'], queryFn: api.health })
export const useCity = () => {
  const sc = useScenario()
  return useQuery({ queryKey: ['city', sc], queryFn: api.city })
}
export const useAssets = (q: AssetQuery = {}) => {
  const sc = useScenario()
  return useQuery({ queryKey: ['assets', sc, q], queryFn: () => api.assets(q) })
}
export const useAsset = (id: string | null) => {
  const sc = useScenario()
  return useQuery({
    queryKey: ['asset', sc, id],
    queryFn: () => api.asset(id as string),
    enabled: !!id,
  })
}
export const useGraph = (kind: 'network' | 'dependency') => {
  const sc = useScenario()
  return useQuery({ queryKey: ['graph', sc, kind], queryFn: () => api.graph(kind) })
}
export const usePaths = (id: string | null, k = 3) => {
  const sc = useScenario()
  return useQuery({
    queryKey: ['paths', sc, id, k],
    queryFn: () => api.paths(id as string, k),
    enabled: !!id,
  })
}
export const useCascade = (id: string | null) => {
  const sc = useScenario()
  return useQuery({
    queryKey: ['cascade', sc, id],
    queryFn: () => api.cascade(id as string),
    enabled: !!id,
  })
}
export const useActions = () =>
  useQuery({ queryKey: ['actions'], queryFn: api.actions, staleTime: Infinity })
export const usePlan = (budgetHours = 40) => {
  const sc = useScenario()
  return useQuery({ queryKey: ['plan', sc, budgetHours], queryFn: () => api.plan(budgetHours) })
}
export const useTimeline = () => useQuery({ queryKey: ['timeline'], queryFn: api.timeline })
export const useReplaySources = () =>
  useQuery({ queryKey: ['replay-sources'], queryFn: api.replaySources, staleTime: Infinity })
export const useUncertainty = () => {
  const sc = useScenario()
  return useQuery({ queryKey: ['uncertainty', sc], queryFn: api.uncertainty })
}
export const useAssumptions = () =>
  useQuery({ queryKey: ['assumptions'], queryFn: api.assumptions })
export const useModelCard = () => useQuery({ queryKey: ['model-card'], queryFn: api.modelCard })
export const useExplain = (id: string | null) => {
  const sc = useScenario()
  return useQuery({
    queryKey: ['explain', sc, id],
    queryFn: () => api.explain(id as string),
    enabled: !!id,
  })
}
export const useCompliance = (id: string | null) => {
  const sc = useScenario()
  return useQuery({
    queryKey: ['compliance', sc, id],
    queryFn: () => api.compliance(id as string),
    enabled: !!id,
  })
}
export const useIncidentDraft = (id: string | null) => {
  const sc = useScenario()
  return useQuery({
    queryKey: ['incident-draft', sc, id],
    queryFn: () => api.incidentDraft(id as string),
    enabled: !!id,
  })
}

/** What-if requests are POSTs but read-only on the server; nothing is persisted. */
export const useLab = () => {
  const sc = useScenario()
  return useQuery({ queryKey: ['lab', sc], queryFn: api.lab })
}
export const useTwin = () => useMutation({ mutationFn: (assetId: string) => api.twin(assetId) })
export const useWhatIf = () =>
  useMutation({ mutationFn: (body: WhatIfRequest) => api.whatif(body) })

/** Pick a scenario. The API has no server-side switch, so this only changes what the client asks for. */
export const useSwitchScenario = () => setScenario

export function usePutAssumptions() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (values: Record<string, number>) => api.putAssumptions(values),
    onSuccess: () => qc.invalidateQueries(),
  })
}

export function useResetAssumptions() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api.resetAssumptions(),
    onSuccess: () => qc.invalidateQueries(),
  })
}
