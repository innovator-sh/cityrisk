/**
 * Anti-corruption layer (defects.md D-604). Every response goes through one of these before the UI
 * sees it, so a field that phase 4 omits or names differently is absorbed here and in types.ts.
 * Today they only fill the optional fields the UI relies on with safe empty values; when
 * `openapi.json` lands, renames and reshapes go here too. Nothing in these functions invents or
 * derives a number.
 */
import type {
  AssetDetail,
  AssetSummary,
  AssumptionsOut,
  City,
  Graph,
  Plan,
  Timeline,
} from './types'

export const adaptSummary = (a: AssetSummary): AssetSummary => ({
  ...a,
  weaknesses: a.weaknesses ?? [],
  cvss_max: a.cvss_max ?? null,
})

export const adaptCity = (c: City): City => ({
  ...c,
  band: c.band ?? null,
  threat_level: c.threat_level ?? { level: 'baseline', ratio: null },
  top: (c.top ?? []).map(adaptSummary),
})

export const adaptAsset = (a: AssetDetail): AssetDetail => ({
  ...adaptSummary(a),
  vulns: a.vulns ?? [],
  paths: a.paths ?? [],
  controls: a.controls ?? [],
  fixes: a.fixes ?? [],
  refusals: a.refusals ?? [],
  why: { ...a.why, contributions: a.why?.contributions ?? [], warnings: a.why?.warnings ?? [] },
})

export const adaptGraph = (g: Graph): Graph => ({
  ...g,
  elements: { nodes: g.elements?.nodes ?? [], edges: g.elements?.edges ?? [] },
})

export const adaptAssumptions = (a: AssumptionsOut): AssumptionsOut => ({
  items: a.items ?? [],
  actions: a.actions ?? [],
})

export const adaptPlan = (p: Plan): Plan => ({
  ...p,
  ours: p.ours ?? [],
  baseline: p.baseline ?? [],
  ours_curve: p.ours_curve ?? [],
  baseline_curve: p.baseline_curve ?? [],
  ot_refusals: p.ot_refusals ?? [],
})

export const adaptTimeline = (t: Timeline): Timeline => ({
  points: t.points ?? [],
  kev_markers: t.kev_markers ?? [],
})
