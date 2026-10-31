import { describe, expect, it } from 'vitest'
import type { GraphNode, Num, PathsOut } from '../api/types'
import { buildPathModel } from './pathModel'

const n = (value: number): Num => ({ value, badge: { kind: 'GRAPH', detail: 'test' } })

const node = (id: string, zone: string, label = id): GraphNode =>
  ({
    data: { id, label, zone, sector: 'power', asset_type: 'x', lat: 0, lon: 0, g_decile: n(5) },
  }) as unknown as GraphNode

const graph = [
  node('VPN', 'dmz', 'VPN gateway'),
  node('JUMP', 'corp_it', 'Jump host'),
  node('MAIL', 'corp_it', 'Mail server'),
  node('HMI', 'ot_l2', 'Operator screen'),
  node('PLC', 'ot_l1', 'Pump controller'),
  node('SENSOR', 'ot_l1', 'Level sensor'),
]

const hop = (id: string, tech?: string) => ({
  asset_id: id,
  name: id,
  p_local: n(0.5),
  f_in: n(0.6),
  attack_ids: tech ? ['T0001'] : [],
  techniques: tech ? [{ technique_id: 'T0001', name: tech, url: null }] : [],
})

const route = (...hops: ReturnType<typeof hop>[]): PathsOut => ({
  asset_id: hops[hops.length - 1].asset_id,
  paths: [{ hops, prob: n(0.4) }],
})

describe('buildPathModel', () => {
  const paths = [
    route(hop('VPN'), hop('JUMP', 'Remote Services'), hop('HMI', 'Valid Accounts')),
    route(
      hop('VPN'),
      hop('JUMP', 'Remote Services'),
      hop('HMI', 'Valid Accounts'),
      hop('PLC', 'Modify Parameter'),
    ),
  ]
  const m = buildPathModel(paths, graph)

  it('draws each asset and each step once even when routes share them', () => {
    expect(m.nodes.map((x) => x.id)).toEqual(['VPN', 'JUMP', 'HMI', 'PLC'])
    expect(m.edges.map((e) => `${e.from}->${e.to}`)).toEqual(['VPN->JUMP', 'JUMP->HMI', 'HMI->PLC'])
  })

  it('names every step in words and keeps the API chance', () => {
    expect(m.edges[0].technique).toBe('Remote Services')
    expect(m.edges[0].chance.value).toBe(0.6)
  })

  it('puts each asset in the column for its zone', () => {
    const lane = Object.fromEntries(m.nodes.map((x) => [x.id, x.lane]))
    expect(lane).toEqual({ VPN: 0, JUMP: 1, HMI: 2, PLC: 3 })
  })

  it('counts every other asset in its column instead of drawing it', () => {
    expect(m.lanes.map((l) => l.total)).toEqual([1, 2, 1, 2])
    expect(m.lanes[1].others.map((o) => o.label)).toEqual(['Mail server'])
    expect(m.lanes[3].others.map((o) => o.label)).toEqual(['Level sensor'])
    expect(m.lanes[0].others).toEqual([])
  })

  it('handles a route that has not loaded yet', () => {
    expect(buildPathModel([undefined], graph).nodes).toEqual([])
  })
})
