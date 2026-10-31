/**
 * Shapes API series for Recharts. Rows keep the original `Num` next to the plotted number so a
 * tooltip can render it through <Num> (with its provenance mark). Nothing is derived: the plotted
 * values are the API's values, merged on a shared x axis.
 */
import type { Num, Plan, PlanPoint, ThreatLevel, Timeline } from './api/types'

export interface PlanRow {
  hours: number
  ours: number
  baseline: number
  oursNum: Num
  baselineNum: Num
}

/** The value of a stepped curve at `hours`: the last point at or before it. */
function stepValue(curve: PlanPoint[], hours: number): PlanPoint {
  let hit = curve[0]
  for (const p of curve) if (p.hours.value <= hours) hit = p
  return hit
}

export function planRows(plan: Plan): PlanRow[] {
  const xs = [
    ...new Set([...plan.ours_curve, ...plan.baseline_curve].map((p) => p.hours.value)),
  ].sort((a, b) => a - b)
  return xs.map((hours) => {
    const o = stepValue(plan.ours_curve, hours)
    const b = stepValue(plan.baseline_curve, hours)
    return {
      hours,
      ours: o.city_risk.value,
      baseline: b.city_risk.value,
      oursNum: o.city_risk,
      baselineNum: b.city_risk,
    }
  })
}

export interface ThreatRow {
  index: number
  ts: string
  risk: number
  level: ThreatLevel
  riskNum: Num
  /** True where the threat level changes from the previous point (marked on the chart). */
  changed: boolean
}

export function threatRows(timeline: Timeline, live: Timeline['points'] = []): ThreatRow[] {
  const points = [...timeline.points, ...live]
  return points.map((p, i) => ({
    index: i,
    ts: p.ts,
    risk: p.city_risk.value,
    level: p.threat_level,
    riskNum: p.city_risk,
    changed: i > 0 && points[i - 1].threat_level !== p.threat_level,
  }))
}
