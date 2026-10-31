/**
 * Pure layout for the graph views (no DOM, unit-tested). Positions are fractions of the canvas
 * (0..1) so the same layout fits any container size. The UI never computes a risk number here:
 * only where a dot goes.
 */
import type { Sector, Zone } from '../api/types'

export interface LaneNode {
  id: string
  zone: Zone
  sector: Sector
}

export interface Pos {
  x: number
  y: number
}

/** Attack-path lanes, left to right: where an attacker enters, then deeper towards the field. */
export const LANES: { key: string; label: string; zones: Zone[] }[] = [
  { key: 'perimeter', label: 'Perimeter', zones: ['internet', 'dmz'] },
  { key: 'it', label: 'IT network', zones: ['corp_it'] },
  { key: 'control', label: 'Control systems', zones: ['ot_l3', 'ot_l2'] },
  { key: 'field', label: 'Field devices', zones: ['ot_l1'] },
]

const SECTOR_ORDER: Sector[] = [
  'power',
  'water',
  'telecom',
  'health',
  'transport',
  'iccc_iot',
  'it_support',
  'finance',
]

export const laneIndex = (zone: Zone): number =>
  Math.max(
    0,
    LANES.findIndex((l) => l.zones.includes(zone)),
  )

const TOP = 0.16 // room for the lane headings
const BOTTOM = 0.94
const PAD = 0.018

/** Dots per column in a lane's grid before it wraps into another column. */
const PER_COLUMN = 8
/** Highlighted assets (the attack path) sit on their own rows above each lane's grid. */
const PATH_TOP = 0.26
const PATH_STEP = 0.1
const GRID_TOP = 0.52

export function layoutLanes(
  nodes: LaneNode[],
  highlight: ReadonlySet<string> = new Set(),
): {
  pos: Record<string, Pos>
  counts: number[]
} {
  const width = 1 / LANES.length
  const pos: Record<string, Pos> = {}
  const counts = LANES.map(() => 0)
  LANES.forEach((_, li) => {
    const inLane = nodes
      .filter((n) => laneIndex(n.zone) === li)
      .sort(
        (a, b) =>
          SECTOR_ORDER.indexOf(a.sector) - SECTOR_ORDER.indexOf(b.sector) ||
          a.id.localeCompare(b.id),
      )
    counts[li] = inLane.length
    const path = inLane.filter((n) => highlight.has(n.id))
    const rest = inLane.filter((n) => !highlight.has(n.id))
    path.forEach((n, i) => {
      pos[n.id] = { x: li * width + width / 2, y: PATH_TOP + i * PATH_STEP }
    })
    // The grid starts below the highlighted rows; with no highlight it uses the whole lane.
    const top = path.length ? Math.max(GRID_TOP, PATH_TOP + path.length * PATH_STEP) : TOP
    const cols = Math.min(5, Math.max(1, Math.ceil(rest.length / PER_COLUMN)))
    const rows = Math.ceil(rest.length / cols)
    rest.forEach((n, i) => {
      const col = Math.floor(i / rows)
      const row = i % rows
      pos[n.id] = {
        x: li * width + PAD + ((col + 0.5) / cols) * (width - 2 * PAD),
        y: top + ((row + 0.5) / Math.max(rows, 1)) * (BOTTOM - top),
      }
    })
  })
  return { pos, counts }
}

export interface DepEdge {
  source: string
  target: string
}

/** Most assets one dependency column draws; the heading still counts the rest. */
export const COLUMN_CAP = 12

/**
 * Columns by dependency distance from the compromised asset (0 = the asset itself, then the
 * assets that depend on it, and so on). Only assets in `reach` are placed; depth beyond `maxDepth`
 * shares the last column. Each column draws at most `cap` assets, chosen by `priority` (lower
 * first), and `total` keeps the real count so the view can say how many are not drawn.
 */
export function layoutDepth(
  root: string,
  edges: DepEdge[],
  nodes: LaneNode[],
  reach: ReadonlySet<string>,
  maxDepth = 3,
  priority: (id: string) => number = () => 0,
  cap = COLUMN_CAP,
): { pos: Record<string, Pos>; depth: Record<string, number>; total: number[] } {
  const next = new Map<string, string[]>()
  for (const e of edges) next.set(e.source, [...(next.get(e.source) ?? []), e.target])
  const depth: Record<string, number> = { [root]: 0 }
  let frontier = [root]
  while (frontier.length) {
    const following: string[] = []
    for (const id of frontier) {
      for (const t of next.get(id) ?? []) {
        if (!(t in depth) && reach.has(t)) {
          depth[t] = Math.min(depth[id] + 1, maxDepth)
          following.push(t)
        }
      }
    }
    frontier = following
  }
  // Assets that failed but are not connected to the root through the dependency edges we have.
  for (const id of reach) if (!(id in depth)) depth[id] = maxDepth

  const cols = maxDepth + 1
  const byCol: string[][] = Array.from({ length: cols }, () => [])
  const info = new Map(nodes.map((n) => [n.id, n]))
  for (const id of Object.keys(depth)) byCol[depth[id]].push(id)
  const total = byCol.map((ids) => ids.length)
  const pos: Record<string, Pos> = {}
  byCol.forEach((ids, c) => {
    ids.sort((a, b) => priority(a) - priority(b) || a.localeCompare(b))
    const shown = ids
      .slice(0, cap)
      .sort(
        (a, b) =>
          SECTOR_ORDER.indexOf(info.get(a)?.sector ?? 'finance') -
            SECTOR_ORDER.indexOf(info.get(b)?.sector ?? 'finance') || a.localeCompare(b),
      )
    shown.forEach((id, i) => {
      pos[id] = { x: (c + 0.5) / cols, y: TOP + ((i + 0.5) / shown.length) * (BOTTOM - TOP) }
    })
  })
  return { pos, depth, total }
}
