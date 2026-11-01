import type { ActionRef, CascadeOut, Num, PathOut, PlanStep, Sector } from '../api/types'
import { ACTION_LABEL } from '../format'

/**
 * A count the screen shows about an engine result (assets down at a cascade step, for example).
 * It is a length of a list the API returned, so it carries a GRAPH badge naming that route.
 */
export const countNum = (value: number, detail: string): Num => ({
  value,
  badge: { kind: 'GRAPH', detail },
})

export const fmtCount = (v: number): string => String(Math.round(v))

/** Hours from the compromise as a clock: 6.25 -> "6 h 15 min". */
export function fmtClock(h: number): string {
  const whole = Math.floor(h)
  const min = Math.round((h - whole) * 60)
  if (whole === 0) return `${min} min`
  return min ? `${whole} h ${min} min` : `${whole} h`
}

/** Assets down at a cascade step, by sector, largest first. */
export function downBySector(
  down: string[],
  sectorOf: (id: string) => Sector | undefined,
): { sector: Sector; ids: string[] }[] {
  const groups = new Map<Sector, string[]>()
  for (const id of down) {
    const s = sectorOf(id)
    if (!s) continue
    groups.set(s, [...(groups.get(s) ?? []), id])
  }
  return [...groups.entries()]
    .map(([sector, ids]) => ({ sector, ids }))
    .sort((a, b) => b.ids.length - a.ids.length || a.sector.localeCompare(b.sector))
}

export const stepsDown = (c: CascadeOut | null): number[] =>
  c?.steps.map((s) => s.down.length) ?? []

/**
 * Where an action meets the attack path, as the index of the path segment it hardens
 * (segment 0 runs from the internet to the first hop), or null when it does not touch the path.
 * Asset actions and patches harden the hop itself; link actions harden the link into a hop.
 */
export function pathSegmentOf(action: ActionRef, path: PathOut | null): number | null {
  if (!path) return null
  const hops = path.hops.map((h) => h.asset_id)
  if (action.id === 'backup_upgrade') return null // shortens the outage, does not stop the attack
  if (action.target.includes('->')) {
    const [src, dst] = action.target.split('->')
    for (let i = 1; i < hops.length; i++) if (hops[i - 1] === src && hops[i] === dst) return i
    return null
  }
  const asset = action.target.split(':')[0]
  const i = hops.indexOf(asset)
  return i >= 0 ? i : null
}

/** The CityRisk plan's first step that hardens this attack path, if any. */
export function planStepOnPath(steps: PlanStep[], path: PathOut | null): PlanStep | null {
  return steps.find((s) => pathSegmentOf(s.action, path) !== null) ?? null
}

/** "Require multi-factor sign-in on Engineering Jump Host 1 → Water HMI 1". */
export function describeAction(a: ActionRef, nameOf: (id: string) => string): string {
  const label = ACTION_LABEL[a.id] ?? a.id.replace(/_/g, ' ')
  if (a.target.includes('->')) {
    const [s, d] = a.target.split('->')
    return `${label}: ${nameOf(s)} → ${nameOf(d)}`
  }
  const [asset, rest] = a.target.split(':')
  if (a.id === 'patch_cve' && rest) return `${label} ${rest} on ${nameOf(asset)}`
  if (a.id === 'backup_upgrade' && rest) return `${label} (${rest}) at ${nameOf(asset)}`
  return `${label} on ${nameOf(asset)}`
}

/** Plain names for the network zones a hop sits in. */
export const ZONE_STEP: Record<string, string> = {
  internet: 'Internet',
  dmz: 'Perimeter',
  corp_it: 'IT network',
  ot_l3: 'Control centre',
  ot_l2: 'Control room',
  ot_l1: 'Field device',
}
