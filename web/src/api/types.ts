/**
 * View-model types: what the components render (defects.md D-604).
 *
 * The wire shapes are generated from Phase 4's `openapi.json` into `types.gen.ts`. `adapters.ts`
 * renames and regroups them into these types, so a later API change stays local to the adapters.
 * Routes that do not exist yet (plan, timeline, replay, uncertainty, explain: P5 and P7) are typed
 * here directly and pass through unchanged.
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
  trials: number
  /** Scenario names the API can serve (`?scenario=`). */
  scenarios: string[]
  /** Feed names and fetch dates for the header (P6 guide: "feed dates from /health manifest"). */
  feeds: FeedInfo[]
}

// ---- /api/city, /api/scenario/{name} -----------------------------------------------------------

export interface Band {
  p10: Num
  p50: Num
  p90: Num
}

/** One of the top gateways in `/city` (a short row; the full row comes from `/assets`). */
export interface GatewayRow {
  asset_id: string
  name: string
  sector: Sector
  rank: number
  G: Num
  /** G as a percentage of city risk (0-100), from the API. The browser never divides. */
  G_share: Num
  urgency: Urgency
}

export interface City {
  profile: string
  scenario: string
  asset_count: number
  sector_counts: Partial<Record<Sector, number>>
  city_risk: Num
  city_risk_se: Num | null
  band: Band | null
  threat_level: { level: ThreatLevel; ratio: Num | null }
  top: GatewayRow[]
  assumptions_overridden: string[]
}

// ---- /api/assets -------------------------------------------------------------------------------

/** What makes the asset's own probability what it is: a CVE, or a weakness that sets a floor. */
export interface TopDriver {
  kind: 'cve' | 'weakness'
  id: string
  source: string
}

export interface AssetSummary {
  asset_id: string
  name: string
  sector: Sector
  zone: Zone
  lat: number
  lon: number
  /** Position in the response (after the sector filter and sort), as P4 defines it. */
  rank: number
  P: Num
  G: Num
  G_share: Num
  R: Num
  impact: Num
  /** Highest CVSS base score among the asset's CVEs (FEED); null when it has none. */
  cvss_max: Num | null
  urgency: Urgency
  confidence: Confidence
  top_driver: TopDriver | null
}

// ---- /api/assets/{id} --------------------------------------------------------------------------

export interface VulnOut {
  cve_id: string
  cvss: Num
  cvss_source: string
  epss: Num | null
  in_kev: boolean
  kev_date_added: string | null
  kev_ransomware: string | null
  fix_available: boolean
  fix_type: string
  p_source: string
  /** This CVE's contribution to the asset's local probability. */
  p_v: Num
}

/** The likelihood trace (research.md §10.1) as P4 serves it. */
export interface WhyOut {
  contributions: { cve_id: string; p_v: Num; source: string }[]
  vuln_p: Num
  weakness_floor: Num
  floor_weakness: Weakness | null
  edr_factor: Num
  p_local: Num
  p_source: PSource | null
  warnings: string[]
  /** How the local chance becomes the final chance: P = p_local x reach (D-517). */
  entry_weight: Num
  reach: Num
  /** Where the loss lands if only this asset falls, by sector (empty when no service stops). */
  impact_by_sector: { sector: Sector; impact: Num }[]
}

export interface Technique {
  technique_id: string
  name: string
  url: string | null
}

export interface HopOut {
  asset_id: string
  name?: string
  p_local: Num
  f_in: Num
  attack_ids: string[]
  techniques: Technique[]
}

export interface PathOut {
  hops: HopOut[]
  prob: Num
}

export interface ControlRef {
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

/** An action that would change something on this asset, with every target it can take. */
export interface Control {
  action_id: ActionId
  description: string
  effort_hours: Num
  refs: ControlRef[]
  /** `refused` is the OT-rule reason when the target is not allowed. */
  targets: { target: string; refused: string | null }[]
}

/** The asset record fields the drawer shows. */
export interface AssetRecord {
  asset_type: string
  exposure_class: ExposureClass
  patchable: boolean
  weaknesses: Weakness[]
}

/** The detail route has no list position, so `rank` is left out. */
export interface AssetDetail extends Omit<AssetSummary, 'rank'> {
  record: AssetRecord
  vulns: VulnOut[]
  why: WhyOut
  paths: PathOut[]
  controls: Control[]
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
    G: Num
    P: Num
    urgency: Urgency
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

// ---- /api/twin (P9; no generated wire type yet, like the P5 routes, defects.md D-604) -----------

/** `POST /api/twin`: city risk when one asset has a failover twin (config/twin.json). */
export interface TwinOut {
  scenario: string
  asset_id: string
  /** False when the asset already restores within the twin's failover time. */
  applies: boolean
  restore_hours_before: Num
  restore_hours_after: Num
  effort_hours: Num
  before: Num
  after: Num
  delta: Num
  delta_se: Num
  /** Percent points, as the engine's `delta_pct` (negative means risk removed). */
  delta_pct: Num
  trials: number
  seed: number
  assumptions_overridden: string[]
}

// ---- /api/lab (P9; no generated wire type yet, like the P5 routes, defects.md D-604) -----------

export interface LabPoint {
  /** Lab clock seconds since the first tick (SYNTHETIC: a recording, not a live clock). */
  t_s: Num
  /** The recorded victim-side event that set this tick's likelihood ratio, if any. */
  event: string | null
  lr: Num
  /** The chance this asset is compromised at this tick, counting the route to it (the asset sheet's P). */
  p: Num
  /** The device's own exploit chance after the evidence, before the route to it is counted. */
  p_entry: Num
  city_risk: Num
}

/** `GET /api/lab`: a recorded lab attack replayed through the likelihood-ratio update. */
export interface LabOut {
  scenario: string
  asset_id: string
  /** How the recording was made. Always a recording, never live. */
  source: string
  sha256: string
  tick_seconds: Num
  points: LabPoint[]
  trials: number
  seed: number
  assumptions_overridden: string[]
}

// ---- /api/assumptions, /api/model-card ---------------------------------------------------------

/** One entry of `GET /api/actions` (config/actions.json). */
export interface ActionSpec {
  id: ActionId
  /** What the action is applied to: a CVE on an asset, a network edge, an asset or a dependency. */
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
  /** The API refuses PUT for keys that size the computation (D-402). */
  editable: boolean
  overridden: boolean
  note: string | null
}

export interface AssumptionsOut {
  items: AssumptionItem[]
  overridden: string[]
}

export interface ModelMetric {
  model: string
  metric: string
  value: Num
  split: string
  gate_passed: boolean
}

export interface ModelCard {
  markdown: string
  status: string
  metrics: ModelMetric[]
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
  /** True on ticks the replay labels as an attack. */
  attack: boolean
  /** `hai`, `msu` or `synthetic`: the badge on the numbers says which. */
  source: string
}

export interface KevMarker {
  cve_id: string
  asset_id: string
  date_added: string
}

export interface Timeline {
  points: TimelinePoint[]
  kev_markers: KevMarker[]
  /** Live city risk, its no-evidence baseline and level (P5-2). */
  city_risk: Num
  baseline: Num
  threat_level: ThreatLevel
  replays: ReplayStatus[]
}

export interface ReplayStatus {
  replay_id: string
  source: string
  file: string
  asset_id: string
  count: number
  done: boolean
  stopped: boolean
  error: string | null
}

export interface ReplayStartRequest {
  source: ReplaySource
  /** Omit to play the first replay file the API has for the source (P5-1). */
  file?: string
  speed: number
}

export interface ReplayStarted {
  replay_id: string
  source: string
  file: string
  /** The asset whose probability the replay moves. */
  asset_id: string
  /** Why the requested source was replaced (no replay files here), or null. */
  fallback: string | null
}

export interface PlanStep {
  action: ActionRef
  rank: number
  effort_hours: Num
  /** Change in city risk from this step alone (negative removes risk). */
  delta: Num
  cumulative_hours: Num
  /** City risk once this step and every earlier one are applied. */
  city_risk_after: Num
  /** Set on a step that replaces a refused action (the OT rule). */
  compensating_for: string[]
}

export interface PlanPoint {
  hours: Num
  city_risk: Num
}

/** A refused action with the alternatives the planner offers instead. */
export interface OtRefusal {
  action: ActionRef
  reason: string
  alternatives: (ActionRef & { compensating_for: string })[]
}

export interface Plan {
  budget_hours: Num
  /** City risk before any step. */
  before: Num
  candidates_considered: Num
  ours: PlanStep[]
  baseline: PlanStep[]
  ours_curve: PlanPoint[]
  baseline_curve: PlanPoint[]
  ot_refusals: OtRefusal[]
}

export interface UncertaintyBand {
  p10: Num
  p50: Num
  p90: Num
}

export interface Uncertainty {
  computed_at: string
  /** True when the bands were read from the cache instead of computed for this request. */
  cached: boolean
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
