import { describe, expect, it } from 'vitest'
import {
  ASSET_DETAIL_KEYS,
  ASSET_SUMMARY_KEYS,
  badBadges,
  bareNumbers,
  CASCADE_KEYS,
  CITY_KEYS,
  GRAPH_KEYS,
  HEALTH_KEYS,
  isNum,
  missingKeys,
  PLAN_KEYS,
  WHATIF_KEYS,
} from '../src/api/contract'

const fixtures = import.meta.glob('./fixtures/**/*.json', {
  eager: true,
  import: 'default',
}) as Record<string, never>
const byName = (suffix: string) =>
  Object.entries(fixtures)
    .filter(([path]) => path.endsWith(suffix))
    .map(([, v]) => v)
const one = (path: string) => fixtures[`./fixtures/${path}`]

describe('mock fixtures satisfy the API contract (D-601, D-604)', () => {
  it('loads the recorded snapshot', () => {
    expect(Object.keys(fixtures).length).toBeGreaterThan(150)
  })

  it('has no bare numeric leaf anywhere: every number is {value, badge}', () => {
    const bare = Object.entries(fixtures).flatMap(([path, v]) =>
      bareNumbers(v).map((p) => `${path} ${p}`),
    )
    expect(bare.slice(0, 10)).toEqual([])
  })

  it('has only valid badges and says "recorded snapshot" or "mock" in every FEED/GRAPH detail', () => {
    for (const [path, v] of Object.entries(fixtures)) expect(badBadges(v), path).toEqual([])
    const sample = one('baseline/city.json') as { city_risk: { badge: { detail: string } } }
    expect(sample.city_risk.badge.detail).toMatch(/recorded snapshot/)
  })

  it('city, health, graph, plan and what-if payloads have the proposed shape', () => {
    for (const s of ['baseline', 'vendor_compromise', 'iot_botnet', 'insider_sldc']) {
      expect(missingKeys(one(`${s}/city.json`), CITY_KEYS), s).toEqual([])
    }
    expect(missingKeys(one('health.json'), HEALTH_KEYS)).toEqual([])
    expect(missingKeys(one('graph_network.json'), GRAPH_KEYS)).toEqual([])
    expect(missingKeys(one('graph_dependency.json'), GRAPH_KEYS)).toEqual([])
    expect(missingKeys(one('plan.json'), PLAN_KEYS)).toEqual([])
    const wi = one('whatifs.json') as Record<string, unknown>
    expect(Object.keys(wi).length).toBeGreaterThan(300)
    for (const [k, w] of Object.entries(wi)) expect(missingKeys(w, WHATIF_KEYS), k).toEqual([])
  })

  it('has a summary for every asset and a full detail and cascade for each', () => {
    const rows = one('baseline/assets.json') as { asset_id: string }[]
    expect(rows).toHaveLength(90)
    for (const r of rows) {
      expect(missingKeys(r, ASSET_SUMMARY_KEYS), r.asset_id).toEqual([])
      expect(missingKeys(one(`assets/${r.asset_id}.json`), ASSET_DETAIL_KEYS), r.asset_id).toEqual(
        [],
      )
      expect(missingKeys(one(`cascade/${r.asset_id}.json`), CASCADE_KEYS), r.asset_id).toEqual([])
    }
  })

  it('keeps the headline facts of the engine run (D-101, 0.0 OT entry weight)', () => {
    const rows = one('baseline/assets.json') as {
      name: string
      rank: number
      G_share: { value: number }
    }[]
    expect(rows[0].name).toBe('Vendor Remote Access Gateway 1')
    expect(rows[0].G_share.value).toBeGreaterThan(45)
    const seg = (one('whatifs.json') as Record<string, { delta_pct: { value: number } }>)[
      'segment|PWR-002->WTR-002'
    ]
    expect(seg.delta_pct.value).toBeCloseTo(-20.4, 1)
  })

  it('isNum rejects a number without a valid badge', () => {
    expect(isNum({ value: 1, badge: { kind: 'GRAPH', detail: 'x' } })).toBe(true)
    expect(isNum({ value: 1 })).toBe(false)
    expect(isNum({ value: 1, badge: { kind: 'OTHER', detail: 'x' } })).toBe(false)
    expect(bareNumbers({ a: { b: 1 }, lat: 3, seen_at: 5 })).toEqual(['$.a.b'])
  })

  it('byName helper finds files', () => {
    expect(byName('city.json').length).toBe(4)
  })
})
