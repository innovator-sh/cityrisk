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
import timelineJson from '../../mock/fixtures/timeline.json'
import replayStartJson from '../../mock/fixtures/replay_start.json'
import planJson from '../../mock/fixtures/baseline/plan.json'
import uncertaintyJson from '../../mock/fixtures/baseline/uncertainty.json'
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
  adaptReplayStarted,
  adaptTimeline,
  adaptUncertainty,
  adaptWhatIf,
} from './adapters'
import { isNum } from './contract'
import type { components } from './types.gen'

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

describe('plan, uncertainty and the P5 band', () => {
  it('plan: steps carry the risk after each fix and the OT-rule refusals keep alternatives', () => {
    const p = adaptPlan(planJson as unknown as W['PlanOut'])
    expect(p.ours.length).toBeGreaterThan(0)
    expect(isNum(p.before) && isNum(p.ours[0].city_risk_after)).toBe(true)
    expect(p.ours[0].delta.value).toBeLessThan(0)
    const last = (c: typeof p.ours_curve) => c[c.length - 1].city_risk.value
    expect(last(p.ours_curve)).toBeLessThan(last(p.baseline_curve))
    expect(p.ot_refusals.length).toBeGreaterThan(0)
    expect(p.ot_refusals[0].alternatives[0]).toHaveProperty('compensating_for')
  })

  it('uncertainty and the city band are ordered P10 <= P50 <= P90', () => {
    const u = adaptUncertainty(uncertaintyJson as unknown as W['UncertaintyOut'])
    expect(u.city_risk.p10.value).toBeLessThanOrEqual(u.city_risk.p50.value)
    expect(u.city_risk.p50.value).toBeLessThanOrEqual(u.city_risk.p90.value)
    const c = adaptCity(cityJson as unknown as W['CityOut'])
    expect(c.band?.p90.value).toBeGreaterThan(c.band?.p10.value ?? Infinity)
  })

  it('timeline: points keep their badges and the replay status is carried', () => {
    const t = adaptTimeline(timelineJson as unknown as W['TimelineOut'])
    expect(t.points.length).toBeGreaterThan(50)
    expect(t.points.every((p) => isNum(p.city_risk) && isNum(p.lr))).toBe(true)
    expect(t.replays[0].done).toBe(true)
    expect(t.kev_markers.length).toBeGreaterThan(0)
  })

  it('replay start says which source was really played', () => {
    const r = adaptReplayStarted(replayStartJson as unknown as W['ReplayStartOut'])
    expect(r.replay_id).toBeTruthy()
    expect(['hai', 'synthetic']).toContain(r.source)
    if (r.source === 'synthetic') expect(r.fallback).toBeTruthy()
  })
})
