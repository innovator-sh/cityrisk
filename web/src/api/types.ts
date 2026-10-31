/**
 * API wire types (phase 6 proposal, defects.md D-604).
 *
 * Derived from phase_4_api.md (§13 routes, the `Number` wrapper) and the P2 engine result classes
 * (RiskResult, GatewayResult, WhatIfResult, LikelihoodTrace, AttackPath). Phase 4 defines the exact
 * fields; until `openapi.json` exists this file is the contract the mock serves. Components never
 * import these types directly for rendering: they go through `adapters.ts`, so a difference found
 * when P4 lands is a local change. Optional fields (`?`) are the ones P4 may not provide.
 */

export type BadgeKind = 'FEED' | 'MODEL' | 'GRAPH' | 'ASSUMPTION' | 'SYNTHETIC'

export interface Badge {
  kind: BadgeKind
  detail: string
}

/** The guide's `Number`: every engine- or data-derived numeric field carries a badge. */
export interface Num {
  value: number
  badge: Badge
}

export type Sector =
  'power' | 'water' | 'telecom' | 'health' | 'transport' | 'iccc_iot' | 'it_support' | 'finance'
export type Zone = 'internet' | 'dmz' | 'corp_it' | 'ot_l3' | 'ot_l2' | 'ot_l1'
export type ExposureClass = 'internet' | 'vendor' | 'corp_it' | 'ot'
export type Weakness =
  | 'default_creds'
  | 'snmp_misconfig'
  | 'remote_access_unrestricted'
  | 'legacy_os'
  | 'shared_vendor_creds'
  | 'flat_it_ot'
export type Segmentation = 'flat' | 'vlan' | 'firewalled' | 'unidirectional'
export type DepType = 'power' | 'water' | 'telecom' | 'control' | 'data'
export type Urgency = '24h' | '7d' | '30d'
export type Confidence = 'High' | 'Medium' | 'Low'
export type ThreatLevel = 'baseline' | 'elevated' | 'high'
export type PSource = 'EPSS' | 'KEV_FLOOR' | 'MODEL' | 'WEAKNESS_FLOOR'
export type ActionId =
  | 'patch_cve'
  | 'enable_mfa'
  | 'remove_default_creds'
  | 'remove_exposure'
  | 'segment'
  | 'unidirectional_gateway'
  | 'disable_service'
  | 'monitor'
  | 'backup_upgrade'

// ---- /api/health -------------------------------------------------------------------------------

export interface FeedInfo {
  name: string
  fetched_at: string
}

export interface Health {
  status: 'ok'
  version: string
  profile: string
  scenario: string
  seed: number
  manifest_sha: string
  models_loaded: string[]
  startup_ms: number
  /** Feed names and fetch dates for the header (P6 guide: "feed dates from /health manifest"). */
  feeds: FeedInfo[]
}

// ---- /api/city, /api/scenario/{name} -----------------------------------------------------------

export interface Band {
  p10: Num
  p50: Num
  p90: Num
}

export interface City {
  profile: string
  scenario: string
  asset_count: number
  sector_counts: Partial<Record<Sector, number>>
  city_risk: Num
  city_risk_se?: Num | null
  band: Band | null
  threat_level: { level: ThreatLevel; ratio: Num | null }
  top: AssetSummary[]
}

// ---- /api/assets -------------------------------------------------------------------------------

export interface AssetSummary {
  asset_id: string
  name: string
  sector: Sector
  asset_type: string
  zone: Zone
  exposure_class: ExposureClass
  lat: number
  lon: number
  rank: number
  P: Num
  G: Num
  /** G as a percentage of city risk (0-100, same units as `delta_pct`). Optional: the UI must not
   *  divide, so it asks the API (D-604). */
  G_share?: Num
  R: Num
  /** Highest CVSS base score among the asset's CVEs (FEED); null when it has none. */
  cvss_max?: Num | null
  urgency: Urgency
  confidence: Confidence
  top_driver: string
  patchable: boolean
  weaknesses: Weakness[]
}

// ---- /api/assets/{id} --------------------------------------------------------------------------

export interface VulnOut {
  cve_id: string
  cvss: Num
  cvss_source: 'NVD' | 'CNA' | 'CISA'
  epss: Num | null
  in_kev: boolean
  kev_date_added: string | null
  kev_ransomware: 'Known' | 'Unknown' | null
  fix_available: boolean
  fix_type: 'patch' | 'config' | 'upgrade' | 'none'
  p_source: PSource
}

/** LikelihoodTrace plus the reach and impact the "Why" waterfall needs. */
export interface WhyOut {
  contributions: { cve_id: string; p_v: Num; source: string }[]
  vuln_p: Num
  weakness_floor: Num
  floor_weakness: Weakness | null
  edr_factor: Num
  p_local: Num
  p_source: PSource | null
  entry_weight: Num
  reach: Num
  impact_single: Num
  impact_by_sector?: { sector: Sector; phe: Num }[]
  warnings: string[]
}

export interface HopOut {
  asset_id: string
  name?: string
  p_local: Num
  f_in: Num
  attack_ids: string[]
}

export interface PathOut {
  hops: HopOut[]
  prob: Num
}

export interface ControlRef {
  action: string
  ref: string
  title: string | null
  url: string | null
  verified: boolean
}

export interface ActionRef {
  id: ActionId
  target: string
}

export interface Refusal {
  action: ActionRef
  reason: string
  alternatives: ActionRef[]
}

/** One what-if per candidate action for this asset (optional: the UI can fall back to /whatif). */
export interface FixOption {
  action: ActionRef
  effort_hours: Num
  delta: Num
  delta_pct: Num
}

export interface AssetDetail extends AssetSummary {
  vulns: VulnOut[]
  why: WhyOut
  paths: PathOut[]
  controls: ControlRef[]
  fixes?: FixOption[]
  refusals?: Refusal[]
}

// ---- /api/graph?kind=dependency|network (Cytoscape JSON) ---------------------------------------

export interface GraphNode {
  data: {
    id: string
    label: string
    sector: Sector
    zone: Zone
    asset_type: string
    lat: number
    lon: number
    g_decile: Num
    G_share?: Num
  }
}

export interface GraphEdge {
  data: {
    id: string
    source: string
    target: string
    kind: 'network' | 'dependency'
    f?: Num
    segmentation?: Segmentation
    mfa?: boolean
    monitored?: boolean
    protocol?: string
    crosses_zone?: boolean
    dep_type?: DepType
    tolerance_hours?: Num
    redundancy_group?: string
  }
}

export interface Graph {
  kind: 'network' | 'dependency'
  elements: { nodes: GraphNode[]; edges: GraphEdge[] }
}

// ---- /api/paths/{id}, /api/cascade/{id} --------------------------------------------------------

export interface PathsOut {
  asset_id: string
  paths: PathOut[]
}

export interface CascadeOut {
  asset_id: string
  impact: Num
  /** Down-node sets at each step over the 24 h horizon. `t` is hours from the compromise. */
  steps: { t: Num; down: string[] }[]
  hours_lost: { asset_id: string; hours: Num }[]
}

// ---- /api/whatif -------------------------------------------------------------------------------

export interface WhatIfRequest {
  actions: ActionRef[]
  assumption_overrides?: Record<string, number>
}

export interface ChangedAsset {
  asset_id: string
  p_before: Num
  p_after: Num
}

export interface WhatIfOut {
  before: Num
  after: Num
  /** after - before; negative means risk removed. */
  delta: Num
  /** Percent points (-20.4 means a 20.4 % drop), as the engine's `delta_pct`. */
  delta_pct: Num
  changed_assets: ChangedAsset[]
  refusals: Refusal[]
}

// ---- /api/assumptions, /api/model-card ---------------------------------------------------------

export interface ActionSpec {
  id: ActionId
  target: 'vuln' | 'edge' | 'asset' | 'dependency'
  effort_hours: Num
  ot_rule_applies: boolean
  description: string
}

export interface AssumptionItem {
  /** Flattened key, e.g. `mfa_factor` or `entry_weight.vendor`. */
  key: string
  value: Num
  default: Num
  min: Num | null
  max: Num | null
}

/** `actions` is where the what-if picker gets config/actions.json: no P4 route exposes it (D-604). */
export interface AssumptionsOut {
  items: AssumptionItem[]
  actions: ActionSpec[]
}

export interface ModelMetric {
  metric: string
  value: Num
  split: string
  gate_passed: boolean
}

export interface ModelCard {
  markdown: string
  metrics: Record<string, ModelMetric>
}

// ---- P5 routes: /api/timeline, /api/replay/*, /api/plan, /api/uncertainty -----------------------

export type ReplaySource = 'hai' | 'msu' | 'synthetic'

export interface TimelinePoint {
  ts: string
  asset_id: string
  score: Num
  lr: Num
  p_before: Num
  p_after: Num
  city_risk: Num
  threat_level: ThreatLevel
}

export interface KevMarker {
  cve_id: string
  asset_id: string
  date_added: string
}

export interface Timeline {
  points: TimelinePoint[]
  kev_markers: KevMarker[]
}

export interface ReplayStartRequest {
  source: ReplaySource
  file: string
  speed: number
}

export interface ReplayStarted {
  replay_id: string
}

export interface PlanStep {
  action: ActionRef
  asset_id: string | null
  effort_hours: Num
  delta: Num
  cumulative_hours: Num
  cumulative_removed: Num
  compensating_for: string | null
}

export interface PlanPoint {
  hours: Num
  city_risk: Num
}

export interface Plan {
  budget_hours: Num
  ours: PlanStep[]
  baseline: PlanStep[]
  ours_curve: PlanPoint[]
  baseline_curve: PlanPoint[]
  ot_refusals: Refusal[]
}

export interface UncertaintyBand {
  p10: Num
  p50: Num
  p90: Num
}

export interface Uncertainty {
  computed_at: string
  city_risk: UncertaintyBand
  assets: { asset_id: string; P: UncertaintyBand; impact: UncertaintyBand }[]
}

// ---- P7 routes: /api/explain/{id} --------------------------------------------------------------

export interface Explain {
  summary: string
  why: string[]
  fix: string
  grounding: { stripped: number; template_used: boolean }
}
