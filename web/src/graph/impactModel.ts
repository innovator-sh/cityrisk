/**
 * Data model of the service-impact diagram (no DOM, unit-tested). Given one compromised asset it
 * answers three plain questions with what the API returned: which assets depend on it directly
 * (grouped and counted, never anonymous), which services stop after that (named, hospitals first),
 * and what each service depends on, including how many hours its backup lasts. The browser picks
 * and groups; it computes no number.
 */
import type { DepType, GraphEdge, GraphNode, Num, Sector } from '../api/types'

/** Most services drawn by name; the rest are counted. */
export const ROW_CAP = 12

export interface Supply {
  type: DepType
  /** Suppliers of this kind feeding the service. */
  total: number
  /** How many of them are part of this failure. */
  failing: number
  /** Longest backup among the failing links, from the API. */
  backup: Num
}

export interface ServiceRow {
  id: string
  label: string
  sector: Sector
  supplies: Supply[]
}

export interface Group {
  key: string
  label: string
  ids: string[]
}

export interface ImpactModel {
  root: { id: string; label: string }
  groups: Group[]
  rows: ServiceRow[]
  /** Services affected but not drawn by name. */
  hiddenRows: number
  /** Every asset that fails in this scenario, with the root. */
  affected: number
  /** Lines to draw: from the root or a group to a group or a service. */
  links: { from: string; to: string }[]
}

const prettyType = (t: string) => t.replace(/_/g, ' ')
const plural = (n: number, word: string) => (n === 1 ? word : `${word}s`)

export function groupLabel(count: number, assetType: string, firstName: string): string {
  if (count === 1) return firstName
  return `${count} ${plural(count, prettyType(assetType))}`
}

export function buildImpactModel(
  focusId: string,
  reach: ReadonlySet<string>,
  nodes: GraphNode[],
  edges: GraphEdge[],
  rank: ReadonlyMap<string, number>,
  cap = ROW_CAP,
): ImpactModel | null {
  const info = new Map(nodes.map((n) => [n.data.id, n.data]))
  const root = info.get(focusId)
  if (!root) return null

  // Distance from the compromised asset along "supplies" links, inside the failing set.
  const next = new Map<string, string[]>()
  for (const e of edges)
    next.set(e.data.source, [...(next.get(e.data.source) ?? []), e.data.target])
  const depth = new Map<string, number>([[focusId, 0]])
  let frontier = [focusId]
  while (frontier.length) {
    const following: string[] = []
    for (const id of frontier)
      for (const t of next.get(id) ?? [])
        if (!depth.has(t) && reach.has(t)) {
          depth.set(t, (depth.get(id) ?? 0) + 1)
          following.push(t)
        }
    frontier = following
  }

  const affected = [...reach].filter((id) => id !== focusId && info.has(id))
  // Directly dependent assets that are not end services become counted groups.
  const direct = affected.filter((id) => depth.get(id) === 1 && info.get(id)?.sector !== 'health')
  const byGroup = new Map<string, string[]>()
  for (const id of direct) {
    const d = info.get(id)!
    const key = `${d.sector}|${d.asset_type}`
    byGroup.set(key, [...(byGroup.get(key) ?? []), id])
  }
  const groups: Group[] = [...byGroup.entries()]
    .map(([key, ids]) => {
      ids.sort((a, b) => (info.get(a)?.label ?? '').localeCompare(info.get(b)?.label ?? ''))
      const first = info.get(ids[0])!
      return { key, ids, label: groupLabel(ids.length, first.asset_type, first.label) }
    })
    .sort((a, b) => b.ids.length - a.ids.length || a.label.localeCompare(b.label))
  const grouped = new Set(direct)

  // Everything else that stops is a service: hospitals first, then the assets that matter most.
  const services = affected.filter((id) => !grouped.has(id))
  const priority = (id: string) => (info.get(id)?.sector === 'health' ? -1 : (rank.get(id) ?? 999))
  services.sort((a, b) => priority(a) - priority(b) || a.localeCompare(b))
  const shown = services.slice(0, cap)
  const shownSet = new Set(shown)

  const supplies = (id: string): Supply[] => {
    const incoming = edges.filter((e) => e.data.target === id && e.data.dep_type)
    const byType = new Map<DepType, GraphEdge[]>()
    for (const e of incoming) {
      const t = e.data.dep_type as DepType
      byType.set(t, [...(byType.get(t) ?? []), e])
    }
    const out: Supply[] = []
    for (const [type, list] of byType) {
      const failing = list.filter((e) => reach.has(e.data.source) || e.data.source === focusId)
      const pool = failing.length ? failing : list
      const best = pool.reduce((m, e) =>
        (e.data.tolerance_hours?.value ?? 0) > (m.data.tolerance_hours?.value ?? 0) ? e : m,
      )
      if (best.data.tolerance_hours)
        out.push({
          type,
          total: list.length,
          failing: failing.length,
          backup: best.data.tolerance_hours,
        })
    }
    return out.sort((a, b) => a.type.localeCompare(b.type))
  }

  const rows: ServiceRow[] = shown.map((id) => ({
    id,
    label: info.get(id)!.label,
    sector: info.get(id)!.sector as Sector,
    supplies: supplies(id),
  }))

  // Lines between what is drawn: root or group -> group or service.
  const groupOf = new Map<string, string>()
  for (const g of groups) for (const id of g.ids) groupOf.set(id, g.key)
  const anchor = (id: string) => (id === focusId ? 'root' : (groupOf.get(id) ?? id))
  const seen = new Set<string>()
  const links: { from: string; to: string }[] = []
  for (const e of edges) {
    const s = e.data.source
    const t = e.data.target
    const drawnS = s === focusId || groupOf.has(s) || shownSet.has(s)
    const drawnT = groupOf.has(t) || shownSet.has(t)
    if (!drawnS || !drawnT) continue
    const from = anchor(s)
    const to = anchor(t)
    const key = `${from}>${to}`
    if (from === to || seen.has(key)) continue
    seen.add(key)
    links.push({ from, to })
  }

  return {
    root: { id: focusId, label: root.label },
    groups,
    rows,
    hiddenRows: services.length - shown.length,
    affected: affected.length,
    links,
  }
}
