import { describe, expect, it } from 'vitest'
import type { Num, Plan, Timeline } from './api/types'
import { planRows, threatRows } from './chartData'

const n = (value: number): Num => ({ value, badge: { kind: 'GRAPH', detail: 'test' } })
const curve = (pts: [number, number][]) => pts.map(([h, r]) => ({ hours: n(h), city_risk: n(r) }))

describe('planRows', () => {
  const plan = {
    ours_curve: curve([
      [0, 100],
      [6, 40],
      [14, 30],
    ]),
    baseline_curve: curve([
      [0, 100],
      [8, 95],
    ]),
  } as unknown as Plan

  it('merges both stepped curves on one hours axis', () => {
    const rows = planRows(plan)
    expect(rows.map((r) => r.hours)).toEqual([0, 6, 8, 14])
    expect(rows.map((r) => r.ours)).toEqual([100, 40, 40, 30])
    expect(rows.map((r) => r.baseline)).toEqual([100, 100, 95, 95])
  })

  it('keeps the API Num beside every plotted value', () => {
    const row = planRows(plan)[1]
    expect(row.oursNum.value).toBe(row.ours)
    expect(row.baselineNum.badge.kind).toBe('GRAPH')
  })
})

describe('threatRows', () => {
  const tl = (level: 'baseline' | 'elevated', v: number) => ({
    ts: 't',
    asset_id: 'A',
    score: n(0),
    lr: n(1),
    p_before: n(0),
    p_after: n(0),
    city_risk: n(v),
    threat_level: level,
    attack: false,
    source: 'synthetic',
  })
  const timeline = {
    points: [tl('baseline', 1), tl('elevated', 2)],
    kev_markers: [],
  } as unknown as Timeline

  it('marks where the threat level changes and appends live replay points', () => {
    const rows = threatRows(timeline, [tl('elevated', 3)])
    expect(rows.map((r) => r.changed)).toEqual([false, true, false])
    expect(rows.map((r) => r.risk)).toEqual([1, 2, 3])
  })
})
