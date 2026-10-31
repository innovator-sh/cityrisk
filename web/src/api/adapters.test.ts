import { describe, expect, it } from 'vitest'
import cityJson from '../../mock/fixtures/baseline/city.json'
import assetsJson from '../../mock/fixtures/baseline/assets.json'
import detailJson from '../../mock/fixtures/assets/PWR-001.json'
import graphJson from '../../mock/fixtures/graph_network.json'
import assumptionsJson from '../../mock/fixtures/assumptions.json'
import modelCardJson from '../../mock/fixtures/model_card.json'
import actionsJson from '../../mock/fixtures/actions.json'
import whatifJson from '../../mock/fixtures/whatifs.json'
import cascadeJson from '../../mock/fixtures/cascade/PWR-001.json'
import {
  adaptActions,
  adaptAsset,
  adaptAssumptions,
  adaptCascade,
  adaptCity,
  adaptGraph,
  adaptModelCard,
  adaptPlan,
  adaptSummary,
  adaptTimeline,
  adaptWhatIf,
} from './adapters'
import { isNum } from './contract'
import type { components } from './types.gen'
import type { Plan, Timeline } from './types'

type W = components['schemas']

/** The adapters run on real recorded P4 responses, so a renamed field fails here first. */
describe('adapters map the recorded Phase 4 responses onto the view models', () => {
  it('city: sector counts, top gateways and the percent share', () => {
    const c = adaptCity(cityJson as unknown as W['CityOut'])
    expect(c.asset_count).toBe(90)
    expect(Object.values(c.sector_counts).reduce((a, b) => a + (b ?? 0), 0)).toBe(90)
    expect(c.top).toHaveLength(5)
    expect(c.top[0].name).toBe('Vendor Remote Access Gateway 1')
    expect(c.top[0].G_share.value).toBeGreaterThan(45)
    expect(c.band).toBeNull()
    expect(c.threat_level.level).toBe('baseline')
  })

  it('assets: every list row keeps its numbers and flattens the driver', () => {
    const rows = (assetsJson as unknown as W['AssetOut'][]).map(adaptSummary)
    expect(rows).toHaveLength(90)
    expect(rows[0].top_driver).toMatchObject({ kind: expect.any(String), id: expect.any(String) })
    expect(rows.every((r) => isNum(r.P) && isNum(r.G) && isNum(r.G_share))).toBe(true)
  })

  it('asset detail: flaws, why trace, controls and the record fields', () => {
    const a = adaptAsset(detailJson as unknown as W['AssetDetailOut'])
    expect(a.asset_id).toBe('PWR-001')
    expect(a.vulns.length).toBeGreaterThan(0)
    expect(isNum(a.vulns[0].cvss)).toBe(true)
    expect(a.why.contributions.length).toBe(a.vulns.length)
    expect(a.controls.length).toBeGreaterThan(0)
    expect(a.record.exposure_class).toBeTruthy()
    expect(a.paths.length).toBeGreaterThan(0)
  })

  it('graph: node deciles and edge probabilities survive the rename', () => {
    const g = adaptGraph(graphJson as unknown as W['GraphOut'])
    expect(g.elements.nodes).toHaveLength(90)
    expect(isNum(g.elements.nodes[0].data.g_decile)).toBe(true)
    expect(g.elements.edges.every((e) => (e.data.f ? isNum(e.data.f) : true))).toBe(true)
  })

  it('assumptions: rows become items with bounds, editable and overridden flags', () => {
    const a = adaptAssumptions(assumptionsJson as unknown as W['AssumptionsOut'])
    expect(a.items.length).toBeGreaterThan(30)
    expect(a.items.some((i) => i.editable && i.min && i.max)).toBe(true)
    expect(a.overridden).toEqual([])
  })

  it('actions, model card, cascade and what-if keep their numbers', () => {
    expect(adaptActions(actionsJson as unknown as W['ActionSpecOut'][])).toHaveLength(9)
    expect(adaptModelCard(modelCardJson as unknown as W['ModelCardOut']).metrics).toBeInstanceOf(
      Array,
    )
    const c = adaptCascade(cascadeJson as unknown as W['CascadeOut'])
    expect(c.steps.length).toBeGreaterThan(0)
    expect(isNum(c.impact)).toBe(true)
    const w = adaptWhatIf(
      (whatifJson as unknown as Record<string, W['WhatIfOut']>)['segment|PWR-002->WTR-002'],
    )
    expect(w.delta_pct.value).toBeCloseTo(-20.4, 1)
  })

  it('never changes a value it was given', () => {
    const raw = cityJson as unknown as W['CityOut']
    expect(adaptCity(raw).city_risk.value).toBe(raw.city_risk.value)
  })
})

describe('adapters for routes without a wire type yet fill the lists the UI iterates', () => {
  it('plan and timeline', () => {
    expect(adaptPlan({} as unknown as Plan).ours_curve).toEqual([])
    expect(adaptTimeline({} as unknown as Timeline).kev_markers).toEqual([])
  })
})
