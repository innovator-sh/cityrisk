/**
 * Anti-corruption layer (defects.md D-604). Phase 4's responses are typed by `types.gen.ts`, which
 * `npm run gen:api` generates from `openapi.json`. Every response goes through one of these before
 * a component sees it, so a rename or regrouping on the API side is a change here and nowhere else.
 * Nothing in this file invents or derives a number: values are moved, renamed or left out. Plan,
 * timeline, replay, uncertainty and explain (P5, P7) have no wire type yet and pass through.
 */
import type { components } from './types.gen'
import type {
  ActionSpec,
  AssetDetail,
  AssetSummary,
  AssumptionsOut,
  CascadeOut,
  City,
  Control,
  Graph,
  GatewayRow,
  Health,
  HopOut,
  ModelCard,
  Num,
  PathOut,
  PathsOut,
  OtRefusal,
  Plan,
  PlanPoint,
  ReplayStarted,
  PlanStep,
  Timeline,
  TimelinePoint,
  TopDriver,
  Uncertainty,
  VulnOut,
  WhatIfOut,
} from './types'

type W = components['schemas']

/** The generated `Number` types the badge kind as a string; the API only sends the five kinds. */
const num = (n: W['Number']): Num => n as Num
const numOrNull = (n: W['Number'] | null | undefined): Num | null => (n ? num(n) : null)

export const adaptHealth = (h: W['HealthOut']): Health => ({
  status: 'ok',
  version: h.version,
  profile: h.profile,
  scenario: h.scenario,
  seed: h.seed,
  trials: h.trials,
  manifest_sha: h.manifest_sha256,
  models_loaded: h.models_loaded,
  startup_ms: h.startup_ms,
  scenarios: h.scenarios,
  feeds: h.feeds.map((f) => ({ name: f.name, fetched_at: f.fetched_at })),
})

const adaptDriver = (d: W['TopDriver'] | null | undefined): TopDriver | null =>
  d ? { kind: d.kind as TopDriver['kind'], id: d.id, source: d.source } : null

const adaptGateway = (g: W['TopGateway']): GatewayRow => ({
  asset_id: g.asset_id,
  name: g.name,
  sector: g.sector as GatewayRow['sector'],
  rank: g.rank,
  G: num(g.G),
  G_share: num(g.G_share),
  urgency: g.urgency,
})

export const adaptCity = (c: W['CityOut']): City => ({
  profile: c.profile,
  scenario: c.scenario,
  asset_count: c.count,
  sector_counts: Object.fromEntries(c.sectors.map((s) => [s.sector, s.count])),
  city_risk: num(c.city_risk),
  city_risk_se: num(c.city_risk_se),
  band: c.band ? { p10: num(c.band.p10), p50: num(c.band.p50), p90: num(c.band.p90) } : null,
  // P4 serves the level only; the ratio arrives with P5's timeline.
  threat_level: { level: c.threat_level as City['threat_level']['level'], ratio: null },
  top: c.top_gateways.map(adaptGateway),
  assumptions_overridden: c.assumptions_overridden,
})

export const adaptSummary = (a: W['AssetOut']): AssetSummary => ({
  asset_id: a.asset_id,
  name: a.name,
  sector: a.sector as AssetSummary['sector'],
  zone: a.zone as AssetSummary['zone'],
  lat: a.lat,
  lon: a.lon,
  rank: a.rank,
  P: num(a.P),
  G: num(a.G),
  G_share: num(a.G_share),
  R: num(a.R),
  impact: num(a.impact),
  cvss_max: numOrNull(a.cvss_max),
  urgency: a.urgency,
  confidence: a.confidence,
  top_driver: adaptDriver(a.top_driver),
})

const adaptHop = (h: W['HopOut']): HopOut => ({
  asset_id: h.asset_id,
  name: h.name,
  p_local: num(h.p_local),
  f_in: num(h.f_in),
  attack_ids: h.attack_ids,
  techniques: h.techniques.map((t) => ({
    technique_id: t.technique_id,
    name: t.name,
    url: t.url ?? null,
  })),
})

const adaptPath = (p: W['PathOut']): PathOut => ({ hops: p.hops.map(adaptHop), prob: num(p.prob) })

const adaptVuln = (v: W['VulnOut']): VulnOut => ({
  cve_id: v.cve_id,
  cvss: num(v.cvss_base),
  cvss_source: v.cvss_source,
  epss: numOrNull(v.epss),
  in_kev: v.in_kev,
  kev_date_added: v.kev_date_added ?? null,
  kev_ransomware: v.kev_ransomware ?? null,
  fix_available: v.fix_available,
  fix_type: v.fix_type,
  p_source: v.p_source,
  p_v: num(v.p_v),
})

const adaptControl = (c: W['ControlOut']): Control => ({
  action_id: c.action_id as Control['action_id'],
  description: c.description,
  effort_hours: num(c.effort_hours),
  refs: c.refs.map((r) => ({
    ref: r.ref,
    title: r.title ?? null,
    url: r.url ?? null,
    verified: r.verified,
  })),
  targets: c.targets.map((t) => ({ target: t.target, refused: t.refused ?? null })),
})

export const adaptAsset = (d: W['AssetDetailOut']): AssetDetail => ({
  asset_id: d.asset.asset_id,
  name: d.asset.name,
  sector: d.asset.sector as AssetDetail['sector'],
  zone: d.asset.zone as AssetDetail['zone'],
  lat: d.asset.lat,
  lon: d.asset.lon,
  P: num(d.P),
  G: num(d.G),
  G_share: num(d.G_share),
  R: num(d.R),
  impact: num(d.impact),
  cvss_max: numOrNull(d.cvss_max),
  urgency: d.urgency,
  confidence: d.confidence,
  top_driver: adaptDriver(d.top_driver),
  record: {
    asset_type: d.asset.asset_type,
    exposure_class: d.asset.exposure_class as AssetDetail['record']['exposure_class'],
    patchable: d.asset.patchable,
    weaknesses: d.weaknesses as AssetDetail['record']['weaknesses'],
  },
  vulns: d.vulns.map(adaptVuln),
  why: {
    contributions: d.trace.contributions.map((c) => ({
      cve_id: c.cve_id,
      p_v: num(c.p_v),
      source: c.source,
    })),
    vuln_p: num(d.trace.vuln_p),
    weakness_floor: num(d.trace.weakness_floor),
    floor_weakness: (d.trace.floor_weakness ?? null) as AssetDetail['why']['floor_weakness'],
    edr_factor: num(d.trace.edr_factor),
    p_local: num(d.trace.p_local),
    p_source: (d.trace.p_source ?? null) as AssetDetail['why']['p_source'],
    warnings: d.trace.warnings,
    entry_weight: num(d.entry_weight),
    reach: num(d.reach),
    impact_by_sector: d.impact_by_sector.map((s) => ({
      sector: s.sector as AssetDetail['sector'],
      impact: num(s.impact),
    })),
  },
  paths: d.paths.map(adaptPath),
  controls: d.controls.map(adaptControl),
})

export const adaptGraph = (g: W['GraphOut']): Graph => ({
  kind: g.kind as Graph['kind'],
  elements: {
    nodes: g.elements.nodes.map(({ data: n }) => ({
      data: {
        id: n.id,
        label: n.label,
        sector: n.sector as Graph['elements']['nodes'][number]['data']['sector'],
        zone: n.zone as Graph['elements']['nodes'][number]['data']['zone'],
        asset_type: n.asset_type,
        lat: n.lat,
        lon: n.lon,
        g_decile: num(n.G_decile),
        G: num(n.G),
        P: num(n.P),
        urgency: n.urgency as Graph['elements']['nodes'][number]['data']['urgency'],
      },
    })),
    edges: g.elements.edges.map(({ data: e }) => ({
      data: {
        id: e.id,
        source: e.source,
        target: e.target,
        kind: e.kind as Graph['kind'],
        f: numOrNull(e.f) ?? undefined,
        segmentation: (e.segmentation ?? undefined) as
          Graph['elements']['edges'][number]['data']['segmentation'] | undefined,
        mfa: e.mfa ?? undefined,
        monitored: e.monitored ?? undefined,
        protocol: e.protocol ?? undefined,
        crosses_zone: e.crosses_zone ?? undefined,
        dep_type: (e.dep_type ?? undefined) as
          Graph['elements']['edges'][number]['data']['dep_type'] | undefined,
        tolerance_hours: numOrNull(e.tolerance_hours) ?? undefined,
        redundancy_group: e.redundancy_group ?? undefined,
      },
    })),
  },
})

export const adaptPaths = (p: W['PathsOut']): PathsOut => ({
  asset_id: p.asset_id,
  paths: p.paths.map(adaptPath),
})

export const adaptCascade = (c: W['CascadeOut']): CascadeOut => ({
  asset_id: c.asset_id,
  impact: num(c.impact),
  steps: c.steps.map((s) => ({ t: num(s.t), down: s.down })),
  hours_lost: c.hours_lost.map((h) => ({ asset_id: h.asset_id, hours: num(h.hours) })),
})

export const adaptWhatIf = (w: W['WhatIfOut']): WhatIfOut => ({
  before: num(w.before),
  after: num(w.after),
  delta: num(w.delta),
  delta_pct: num(w.delta_pct),
  changed_assets: w.changed_assets.map((c) => ({
    asset_id: c.asset_id,
    p_before: num(c.p_before),
    p_after: num(c.p_after),
  })),
  refusals: w.refusals.map((r) => ({
    action: r.action as WhatIfOut['refusals'][number]['action'],
    reason: r.reason,
    alternatives: r.alternatives as WhatIfOut['refusals'][number]['alternatives'],
  })),
})

export const adaptAssumptions = (a: W['AssumptionsOut']): AssumptionsOut => ({
  overridden: a.overridden,
  items: a.rows.map((r) => ({
    key: r.key,
    value: num(r.value),
    default: num(r.default),
    min: numOrNull(r.minimum),
    max: numOrNull(r.maximum),
    editable: r.editable,
    overridden: r.overridden,
    note: r.note ?? null,
  })),
})

export const adaptActions = (list: W['ActionSpecOut'][]): ActionSpec[] =>
  list.map((a) => ({
    id: a.id as ActionSpec['id'],
    target: a.target as ActionSpec['target'],
    effort_hours: num(a.effort_hours),
    ot_rule_applies: a.ot_rule_applies,
    description: a.description,
  }))

export const adaptModelCard = (m: W['ModelCardOut']): ModelCard => ({
  markdown: m.markdown,
  status: m.status,
  metrics: m.metrics.map((x) => ({
    model: x.model,
    metric: x.metric,
    value: num(x.value),
    split: x.split,
    gate_passed: x.gate_passed,
  })),
})

// ---- routes without a wire type yet (replay and timeline: P5, explain: P7) ---------------------

const adaptStep = (s: W['PlanStepOut']): PlanStep => ({
  action: s.action as PlanStep['action'],
  rank: s.rank,
  effort_hours: num(s.effort_hours),
  delta: num(s.delta),
  cumulative_hours: num(s.cumulative_hours),
  city_risk_after: num(s.city_risk_after),
  compensating_for: s.compensating_for,
})

const adaptCurve = (c: W['CurvePoint'][]): PlanPoint[] =>
  c.map((p) => ({ hours: num(p.hours), city_risk: num(p.city_risk) }))

export const adaptPlan = (p: W['PlanOut']): Plan => ({
  budget_hours: num(p.budget_hours),
  before: num(p.before),
  candidates_considered: num(p.candidates_considered),
  ours: p.ours.map(adaptStep),
  baseline: p.baseline.map(adaptStep),
  ours_curve: adaptCurve(p.ours_curve),
  baseline_curve: adaptCurve(p.baseline_curve),
  ot_refusals: p.ot_refusals.map((r) => ({
    action: r.action as OtRefusal['action'],
    reason: r.reason,
    alternatives: r.alternatives as OtRefusal['alternatives'],
  })),
})

const adaptBand = (b: W['Band']) => ({ p10: num(b.p10), p50: num(b.p50), p90: num(b.p90) })

export const adaptUncertainty = (u: W['UncertaintyOut']): Uncertainty => ({
  computed_at: u.computed_at,
  cached: u.cached,
  city_risk: adaptBand(u.city_risk),
  assets: u.assets.map((a) => ({
    asset_id: a.asset_id,
    P: adaptBand(a.P),
    impact: adaptBand(a.impact),
  })),
})

export const adaptTimelinePoint = (p: W['TimelinePointOut']): TimelinePoint => ({
  ts: p.ts,
  asset_id: p.asset_id,
  score: num(p.score),
  lr: num(p.lr),
  p_before: num(p.p_before),
  p_after: num(p.p_after),
  city_risk: num(p.city_risk),
  threat_level: p.threat_level,
  attack: p.attack,
  source: p.source,
})

export const adaptTimeline = (t: W['TimelineOut']): Timeline => ({
  points: t.points.map(adaptTimelinePoint),
  kev_markers: t.kev_markers.map((k) => ({
    cve_id: k.cve_id,
    asset_id: k.asset_id,
    date_added: k.date_added,
  })),
  city_risk: num(t.city_risk),
  baseline: num(t.baseline),
  threat_level: t.threat_level,
  replays: t.replays.map((r) => ({
    replay_id: r.replay_id,
    source: r.source,
    file: r.file,
    asset_id: r.asset_id,
    count: r.count,
    done: r.done,
    stopped: r.stopped,
    error: r.error ?? null,
  })),
})

export const adaptReplayStarted = (r: W['ReplayStartOut']): ReplayStarted => ({
  replay_id: r.replay_id,
  source: r.source,
  file: r.file,
  asset_id: r.asset_id,
  fallback: r.fallback ?? null,
})
