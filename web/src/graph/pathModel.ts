/**
 * Data model of the attack-path diagram (no DOM, unit-tested). Only the assets on the most likely
 * routes are drawn and named; every other asset is counted in a group under its column, so no
 * mark on the screen is anonymous. The browser computes no risk number here: it picks and orders
 * what the API returned.
 */
import type { GraphNode, Num, PathsOut, Zone } from '../api/types'
import { LANES, laneIndex } from './layout'

export interface PathNode {
  id: string
  label: string
  lane: number
  /** Row within its column, in order of first appearance on a route. */
  row: number
  /** Gateway-value decile (10 = top tenth), used for the dot size. */
  decile: Num
}

export interface PathEdge {
  from: string
  to: string
  /** How the attacker makes the step, in words (an ATT&CK name from the API). */
  technique: string
  techniqueId: string | null
  /** The API's chance that this step succeeds. */
  chance: Num
}

export interface LaneGroup {
  lane: number
  /** Assets in this column that are not on a drawn route. */
  others: { id: string; label: string }[]
  /** Every asset in the column, drawn or not. */
  total: number
}

export interface PathModel {
  nodes: PathNode[]
  edges: PathEdge[]
  lanes: LaneGroup[]
  /** The most rows any column needs, to size the diagram. */
  rows: number
}

/**
 * Builds the diagram from the first (most likely) path to each focus asset. A step shared by
 * several routes is drawn once.
 */
export function buildPathModel(paths: (PathsOut | undefined)[], graph: GraphNode[]): PathModel {
  const info = new Map(graph.map((n) => [n.data.id, n.data]))
  const nodes = new Map<string, PathNode>()
  const edges = new Map<string, PathEdge>()
  const rowsUsed = LANES.map(() => 0)

  const addNode = (id: string, fallbackName?: string) => {
    if (nodes.has(id)) return
    const d = info.get(id)
    if (!d) return
    const lane = laneIndex(d.zone as Zone)
    nodes.set(id, {
      id,
      label: d.label || fallbackName || id,
      lane,
      row: rowsUsed[lane]++,
      decile: d.g_decile,
    })
  }

  for (const p of paths) {
    const hops = p?.paths[0]?.hops ?? []
    hops.forEach((h, i) => {
      addNode(h.asset_id, h.name)
      if (i === 0) return
      const prev = hops[i - 1].asset_id
      const key = `${prev}->${h.asset_id}`
      if (edges.has(key) || !nodes.has(prev) || !nodes.has(h.asset_id)) return
      const t = h.techniques[0]
      edges.set(key, {
        from: prev,
        to: h.asset_id,
        technique: t?.name ?? 'Network connection',
        techniqueId: t?.technique_id ?? null,
        chance: h.f_in,
      })
    })
  }

  const lanes: LaneGroup[] = LANES.map((_, lane) => ({ lane, others: [], total: 0 }))
  for (const n of graph) {
    const lane = laneIndex(n.data.zone as Zone)
    lanes[lane].total += 1
    if (!nodes.has(n.data.id)) lanes[lane].others.push({ id: n.data.id, label: n.data.label })
  }
  for (const l of lanes) l.others.sort((a, b) => a.label.localeCompare(b.label))

  return {
    nodes: [...nodes.values()],
    edges: [...edges.values()],
    lanes,
    rows: Math.max(1, ...rowsUsed),
  }
}
