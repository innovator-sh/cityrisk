import { describe, expect, it } from 'vitest'
import { laneIndex, layoutDepth, layoutLanes, type LaneNode } from './layout'

const node = (
  id: string,
  zone: LaneNode['zone'],
  sector: LaneNode['sector'] = 'power',
): LaneNode => ({
  id,
  zone,
  sector,
})

describe('layoutLanes', () => {
  it('puts each zone in its lane, left to right', () => {
    expect(laneIndex('dmz')).toBe(0)
    expect(laneIndex('corp_it')).toBe(1)
    expect(laneIndex('ot_l3')).toBe(2)
    expect(laneIndex('ot_l2')).toBe(2)
    expect(laneIndex('ot_l1')).toBe(3)
  })

  it('keeps every dot inside its lane and inside the canvas', () => {
    const nodes = Array.from({ length: 45 }, (_, i) => node(`F-${i}`, 'ot_l1'))
    nodes.push(node('V-1', 'dmz'), node('J-1', 'corp_it'), node('H-1', 'ot_l2'))
    const { pos, counts } = layoutLanes(nodes)
    expect(counts).toEqual([1, 1, 1, 45])
    for (const n of nodes) {
      const p = pos[n.id]
      const lane = laneIndex(n.zone)
      expect(p.x).toBeGreaterThan(lane / 4)
      expect(p.x).toBeLessThan((lane + 1) / 4)
      expect(p.y).toBeGreaterThan(0)
      expect(p.y).toBeLessThan(1)
    }
  })

  it('never stacks two dots on the same spot', () => {
    const nodes = Array.from({ length: 45 }, (_, i) => node(`F-${i}`, 'ot_l1'))
    const { pos } = layoutLanes(nodes)
    const seen = new Set(Object.values(pos).map((p) => `${p.x.toFixed(4)},${p.y.toFixed(4)}`))
    expect(seen.size).toBe(45)
  })

  it('puts highlighted assets on their own rows above the lane grid', () => {
    const nodes = [
      ...Array.from({ length: 20 }, (_, i) => node(`F-${i}`, 'ot_l1')),
      node('P-1', 'ot_l1'),
      node('P-2', 'ot_l1'),
    ]
    const { pos } = layoutLanes(nodes, new Set(['P-1', 'P-2']))
    const lowestPath = Math.max(pos['P-1'].y, pos['P-2'].y)
    for (let i = 0; i < 20; i++) expect(pos[`F-${i}`].y).toBeGreaterThan(lowestPath)
    expect(pos['P-1'].x).toBeCloseTo(0.875, 3) // centre of the last lane
    expect(pos['P-1'].y).not.toBe(pos['P-2'].y)
  })

  it('is deterministic', () => {
    const nodes = [node('B', 'corp_it'), node('A', 'corp_it'), node('C', 'corp_it', 'water')]
    expect(layoutLanes(nodes)).toEqual(layoutLanes([...nodes].reverse()))
  })
})

describe('layoutDepth', () => {
  const nodes = ['A', 'B', 'C', 'D', 'X'].map((id) => node(id, 'ot_l1'))
  const edges = [
    { source: 'A', target: 'B' },
    { source: 'B', target: 'C' },
    { source: 'A', target: 'D' },
  ]

  it('assigns columns by distance from the compromised asset', () => {
    const { depth, pos } = layoutDepth('A', edges, nodes, new Set(['A', 'B', 'C', 'D']))
    expect(depth).toEqual({ A: 0, B: 1, D: 1, C: 2 })
    expect(pos.A.x).toBeLessThan(pos.B.x)
    expect(pos.B.x).toBeLessThan(pos.C.x)
  })

  it('draws at most `cap` assets per column but still counts every one', () => {
    const many = Array.from({ length: 30 }, (_, i) => node(`C-${i}`, 'ot_l1'))
    const all = [node('A', 'ot_l1'), ...many]
    const e = many.map((n) => ({ source: 'A', target: n.id }))
    const reach = new Set(all.map((n) => n.id))
    const { pos, total } = layoutDepth('A', e, all, reach, 3, (id) => (id === 'C-29' ? -1 : 0), 12)
    expect(total).toEqual([1, 30, 0, 0])
    expect(Object.keys(pos)).toHaveLength(13)
    expect('C-29' in pos).toBe(true) // the priority asset is always drawn
  })

  it('places only assets that failed, and parks unconnected ones in the last column', () => {
    const { depth } = layoutDepth('A', edges, nodes, new Set(['A', 'B', 'X']))
    expect(depth.X).toBe(3)
    expect('C' in depth).toBe(false)
  })
})
