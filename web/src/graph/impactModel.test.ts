import { describe, expect, it } from 'vitest'
import type { GraphEdge, GraphNode, Num } from '../api/types'
import { buildImpactModel, groupLabel } from './impactModel'

const n = (value: number): Num => ({ value, badge: { kind: 'SYNTHETIC', detail: 'test' } })

const node = (id: string, sector: string, asset_type: string, label = id): GraphNode =>
  ({
    data: { id, label, sector, asset_type, zone: 'ot_l2', g_decile: n(5) },
  }) as unknown as GraphNode

const dep = (source: string, target: string, dep_type: string, hours: number): GraphEdge =>
  ({
    data: {
      id: `${source}>${target}`,
      source,
      target,
      kind: 'dependency',
      dep_type,
      tolerance_hours: n(hours),
    },
  }) as unknown as GraphEdge

// SCADA feeds three substations; substations feed two hospitals and a traffic controller; one
// hospital also has a second water supply that is not part of the failure.
const nodes = [
  node('SCADA', 'power', 'scada_server', 'Power SCADA'),
  node('S1', 'power', 'substation', 'Substation 1'),
  node('S2', 'power', 'substation', 'Substation 2'),
  node('S3', 'power', 'substation', 'Substation 3'),
  node('H1', 'health', 'hospital', 'Hospital 01'),
  node('H2', 'health', 'hospital', 'Hospital 02'),
  node('TC', 'transport', 'traffic_controller', 'Traffic controller'),
  node('W2', 'water', 'pump_station', 'Second pump'),
]
const edges = [
  dep('SCADA', 'S1', 'control', 0),
  dep('SCADA', 'S2', 'control', 0),
  dep('SCADA', 'S3', 'control', 0),
  dep('S1', 'H1', 'power', 2),
  dep('S2', 'H2', 'power', 8),
  dep('S3', 'TC', 'power', 0),
  dep('W2', 'H1', 'water', 4),
]
const reach = new Set(['SCADA', 'S1', 'S2', 'S3', 'H1', 'H2', 'TC'])
const rank = new Map([['TC', 3]])

describe('buildImpactModel', () => {
  const m = buildImpactModel('SCADA', reach, nodes, edges, rank)!

  it('counts directly dependent assets as a named group instead of drawing anonymous dots', () => {
    expect(m.groups.map((g) => g.label)).toEqual(['3 substations'])
    expect(m.groups[0].ids).toEqual(['S1', 'S2', 'S3'])
    expect(groupLabel(1, 'substation', 'Substation 1')).toBe('Substation 1')
  })

  it('lists services by name, hospitals first', () => {
    expect(m.rows.map((r) => r.id)).toEqual(['H1', 'H2', 'TC'])
    expect(m.hiddenRows).toBe(0)
    expect(m.affected).toBe(6)
  })

  it('says what each service depends on and how long its backup lasts', () => {
    const h1 = m.rows[0]
    const power = h1.supplies.find((s) => s.type === 'power')!
    expect(power.backup.value).toBe(2)
    expect(power.failing).toBe(1)
    const water = h1.supplies.find((s) => s.type === 'water')!
    expect(water.total).toBe(1)
    expect(water.failing).toBe(0) // the second supply is not part of this failure
    expect(water.backup.value).toBe(4)
    expect(m.rows[2].supplies[0].backup.value).toBe(0)
  })

  it('draws lines only between things that are on screen', () => {
    const lines = m.links.map((l) => `${l.from}>${l.to}`)
    expect(lines).toContain('root>' + m.groups[0].key)
    expect(lines).toContain(m.groups[0].key + '>H1')
    expect(lines).not.toContain('W2>H1')
  })

  it('counts the services it does not draw', () => {
    const capped = buildImpactModel('SCADA', reach, nodes, edges, rank, 2)!
    expect(capped.rows).toHaveLength(2)
    expect(capped.hiddenRows).toBe(1)
  })

  it('returns nothing for an unknown asset', () => {
    expect(buildImpactModel('NOPE', reach, nodes, edges, rank)).toBeNull()
  })
})
