import { describe, expect, it } from 'vitest'
import { adaptAsset, adaptAssumptions, adaptCity, adaptPlan, adaptTimeline } from './adapters'
import type { AssetDetail, AssumptionsOut, City, Plan, Timeline } from './types'

describe('adapters absorb optional or missing fields', () => {
  it('fills the lists the UI iterates over', () => {
    const bare = { asset_id: 'A', why: {} } as unknown as AssetDetail
    const a = adaptAsset(bare)
    expect(a.vulns).toEqual([])
    expect(a.fixes).toEqual([])
    expect(a.refusals).toEqual([])
    expect(a.why.contributions).toEqual([])
    expect(a.cvss_max).toBeNull()
  })

  it('treats a missing uncertainty band as null and a missing level as baseline', () => {
    const c = adaptCity({ top: [] } as unknown as City)
    expect(c.band).toBeNull()
    expect(c.threat_level.level).toBe('baseline')
  })

  it('never changes a value it was given', () => {
    const n = { value: 3, badge: { kind: 'GRAPH', detail: 'd' } } as const
    const c = adaptCity({
      city_risk: n,
      top: [],
      band: null,
      threat_level: { level: 'high', ratio: n },
    } as unknown as City)
    expect(c.city_risk).toBe(n)
    expect(c.threat_level.level).toBe('high')
  })

  it('defaults actions, plan curves and timeline lists', () => {
    expect(adaptAssumptions({ items: [] } as unknown as AssumptionsOut).actions).toEqual([])
    expect(adaptPlan({} as unknown as Plan).ours_curve).toEqual([])
    expect(adaptTimeline({} as unknown as Timeline).kev_markers).toEqual([])
  })
})
