import { describe, expect, it } from 'vitest'
import openapi from '../src/api/openapi.json'
import { badBadges, bareNumbers, isNum, validateSchema, type OpenApiDoc } from '../src/api/contract'

const doc = openapi as unknown as OpenApiDoc

const fixtures = import.meta.glob('./fixtures/**/*.json', {
  eager: true,
  import: 'default',
}) as Record<string, never>
const one = (path: string) => fixtures[`./fixtures/${path}`]
const SCENARIOS = ['baseline', 'vendor_compromise', 'iot_botnet', 'insider_sldc']

/** Every fixture that P4 serves is checked against the response schema in openapi.json. */
function check(name: string, value: unknown, label: string) {
  expect(validateSchema(value, name, doc), label).toEqual([])
}

describe('mock fixtures satisfy the Phase 4 contract (D-601, D-604)', () => {
  it('loads the recorded API responses', () => {
    expect(Object.keys(fixtures).length).toBeGreaterThan(190)
  })

  it('has no bare numeric leaf anywhere: every number is {value, badge}', () => {
    const bare = Object.entries(fixtures).flatMap(([path, v]) =>
      bareNumbers(v).map((p) => `${path} ${p}`),
    )
    expect(bare.slice(0, 10)).toEqual([])
  })

  it('has only valid badges', () => {
    for (const [path, v] of Object.entries(fixtures)) expect(badBadges(v), path).toEqual([])
  })

  it('health, actions, assumptions and the model card match their schemas', () => {
    check('HealthOut', one('health.json'), 'health')
    check('AssumptionsOut', one('assumptions.json'), 'assumptions')
    check('ModelCardOut', one('model_card.json'), 'model card')
    for (const [i, a] of (one('actions.json') as unknown[]).entries())
      check('ActionSpecOut', a, `actions[${i}]`)
  })

  it('every scenario has a city and an asset list that match their schemas', () => {
    for (const s of SCENARIOS) {
      check('CityOut', one(`${s}/city.json`), `${s}/city`)
      const rows = one(`${s}/assets.json`) as unknown[]
      expect(rows).toHaveLength(90)
      for (const [i, r] of rows.entries()) check('AssetOut', r, `${s}/assets[${i}]`)
    }
  })

  it('has a full detail and cascade for each baseline asset', () => {
    const rows = one('baseline/assets.json') as { asset_id: string }[]
    for (const r of rows) {
      check('AssetDetailOut', one(`assets/${r.asset_id}.json`), `assets/${r.asset_id}`)
      check('CascadeOut', one(`cascade/${r.asset_id}.json`), `cascade/${r.asset_id}`)
    }
  })

  it('has the explainer, compliance and incident draft for each baseline asset (P7)', () => {
    const rows = one('baseline/assets.json') as { asset_id: string }[]
    for (const r of rows) {
      check('ExplainOut', one(`explain/${r.asset_id}.json`), `explain/${r.asset_id}`)
      check('ComplianceOut', one(`compliance/${r.asset_id}.json`), `compliance/${r.asset_id}`)
      check('IncidentDraftOut', one(`incident/${r.asset_id}.json`), `incident/${r.asset_id}`)
    }
    check('ReplaySourcesOut', one('replay_sources.json'), 'replay sources')
  })

  it('has both graphs and a what-if for every candidate fix', () => {
    check('GraphOut', one('graph_network.json'), 'network graph')
    check('GraphOut', one('graph_dependency.json'), 'dependency graph')
    const wi = one('whatifs.json') as Record<string, unknown>
    expect(Object.keys(wi).length).toBeGreaterThan(300)
    for (const [k, w] of Object.entries(wi)) check('WhatIfOut', w, k)
  })

  it('keeps the headline facts of the engine run (D-101, 0.0 OT entry weight)', () => {
    const rows = one('baseline/assets.json') as {
      name: string
      G_share: { value: number }
    }[]
    expect(rows[0].name).toBe('Vendor Remote Access Gateway 1')
    expect(rows[0].G_share.value).toBeGreaterThan(45)
    const seg = (one('whatifs.json') as Record<string, { delta_pct: { value: number } }>)[
      'segment|PWR-002->WTR-002'
    ]
    expect(seg.delta_pct.value).toBeCloseTo(-20.4, 1)
  })

  it('shows the CVSS-first trap: the highest-CVSS asset carries almost no city risk', () => {
    const rows = one('baseline/assets.json') as {
      rank: number
      cvss_max: { value: number } | null
      G_share: { value: number }
    }[]
    const top = [...rows].sort((a, b) => (b.cvss_max?.value ?? 0) - (a.cvss_max?.value ?? 0))[0]
    expect(top.cvss_max?.value).toBeGreaterThanOrEqual(9.8)
    expect(top.rank).toBeGreaterThan(10)
    expect(top.G_share.value).toBeLessThan(0.1)
  })

  it('every scenario has a plan and an uncertainty band that match their schemas (P5)', () => {
    for (const s of SCENARIOS) {
      check('PlanOut', one(`${s}/plan.json`), `${s}/plan`)
      check('UncertaintyOut', one(`${s}/uncertainty.json`), `${s}/uncertainty`)
      const c = one(`${s}/city.json`) as { band: unknown }
      expect(c.band, `${s} city band`).not.toBeNull()
    }
  })

  it('the recorded timeline, idle state and replay start match their schemas (P5)', () => {
    check('TimelineOut', one('timeline.json'), 'timeline')
    check('TimelineOut', one('timeline_idle.json'), 'timeline idle')
    check('ReplayStartOut', one('replay_start.json'), 'replay start')
    const idle = one('timeline_idle.json') as { points: unknown[] }
    expect(idle.points).toHaveLength(0)
    const tl = one('timeline.json') as {
      points: { lr: { value: number }; attack: boolean; city_risk: { value: number } }[]
    }
    expect(tl.points.length).toBeGreaterThan(50)
    expect(tl.points.some((p) => p.lr.value > 1)).toBe(true)
  })

  it('shows the planner result: impact order beats CVSS order inside the budget', () => {
    const p = one('baseline/plan.json') as {
      ours_curve: { city_risk: { value: number } }[]
      baseline_curve: { city_risk: { value: number } }[]
    }
    const last = (c: { city_risk: { value: number } }[]) => c[c.length - 1].city_risk.value
    expect(last(p.ours_curve)).toBeLessThan(last(p.baseline_curve))
  })
})

describe('contract helpers', () => {
  it('isNum rejects a number without a valid badge', () => {
    expect(isNum({ value: 1, badge: { kind: 'GRAPH', detail: 'x' } })).toBe(true)
    expect(isNum({ value: 1 })).toBe(false)
    expect(isNum({ value: 1, badge: { kind: 'OTHER', detail: 'x' } })).toBe(false)
    expect(bareNumbers({ a: { b: 1 }, lat: 3, seen_at: 5 })).toEqual(['$.a.b'])
  })

  it('validateSchema reports a missing field and a wrong type', () => {
    const bad = { status: 'ok', seed: 'forty-two' }
    const problems = validateSchema(bad, 'HealthOut', doc)
    expect(problems.some((p) => p.includes('feeds') && p.includes('missing'))).toBe(true)
    expect(problems.some((p) => p.includes('seed') && p.includes('expected integer'))).toBe(true)
  })
})
