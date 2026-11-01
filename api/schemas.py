"""Response models (P4-3). The badge rule: every numeric field is a ``Number {value, badge}``.

Bare numbers are allowed only for identifiers, ``lat``/``lon``, ``rank``, ``count``, ``*_at`` and
the run metadata ``seed``, ``*_ms``, ``version``, ``schema_version``, ``trials`` (D-028).
``tests/test_api_smoke.py::test_every_number_has_badge`` walks every response and enforces it.
"""

from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictFloat, StrictInt

from engine.provenance import Badge as EngineBadge

BadgeKind = Literal["FEED", "MODEL", "GRAPH", "ASSUMPTION", "SYNTHETIC"]
Urgency = Literal["24h", "7d", "30d"]
ConfidenceLabel = Literal["High", "Medium", "Low"]


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Badge(_Out):
    kind: BadgeKind
    detail: str


class Number(_Out):
    value: float
    badge: Badge


def badge(b: EngineBadge) -> Badge:
    return Badge(kind=b.kind, detail=b.detail)


def num(value: float, b: EngineBadge | Badge) -> Number:
    """A badged number; refuses NaN/inf, which JSON cannot carry."""
    v = float(value)
    if not math.isfinite(v):
        raise ValueError(f"non-finite value {v} cannot be served")
    return Number(value=v, badge=b if isinstance(b, Badge) else badge(b))


# ---- /health -----------------------------------------------------------------------------------


class FeedOut(_Out):
    name: str
    fetched_at: str
    sha256: str
    count: int


class HealthOut(_Out):
    status: Literal["ok"]
    version: str
    schema_version: str
    profile: str
    scenario: str
    scenarios: list[str]
    seed: int
    trials: int
    manifest_sha256: str
    feeds: list[FeedOut]
    models_loaded: list[str]
    startup_ms: float
    stage_ms: dict[str, dict[str, float]]


# ---- /city -------------------------------------------------------------------------------------


class SectorCount(_Out):
    sector: str
    count: int


class TopGateway(_Out):
    rank: int
    asset_id: str
    name: str
    sector: str
    G: Number
    G_se: Number
    G_share: Number = Field(description="100 x G / city risk, percent points (G is never summed)")
    urgency: Urgency


class Band(_Out):
    p10: Number
    p50: Number
    p90: Number


class CityOut(_Out):
    profile: str
    scenario: str
    seed: int
    trials: int
    count: int = Field(description="number of assets")
    sectors: list[SectorCount]
    city_risk: Number = Field(
        description="expected person-hour-equivalents lost in 24 h: the point estimate at the "
        "configured assumptions (mean over Monte Carlo trials), not a P50 (D-407)"
    )
    city_risk_se: Number
    band: Band | None = Field(description="P10/P50/P90 once P5's /uncertainty is cached")
    unit: Literal["PHE"]
    top_gateways: list[TopGateway]
    threat_level: Literal["baseline", "elevated", "high"]
    assumptions_overridden: list[str]


# ---- /assets -----------------------------------------------------------------------------------


class TopDriver(_Out):
    kind: Literal["cve", "weakness"]
    id: str
    source: str


class AssetOut(_Out):
    rank: int = Field(description="position in this response, after the sector filter and sort")
    asset_id: str
    name: str
    sector: str
    zone: str
    lat: float
    lon: float
    P: Number
    G: Number
    G_share: Number = Field(description="100 x G / city risk, percent points (G is never summed)")
    R: Number
    impact: Number
    urgency: Urgency
    confidence: ConfidenceLabel
    top_driver: TopDriver | None
    cvss_max: Number | None = Field(description="highest CVSS base among the asset's CVEs")


class AssetRecordOut(_Out):
    asset_id: str
    name: str
    sector: str
    asset_type: str
    zone: str
    purdue_level: Number
    lat: float
    lon: float
    exposure_class: str
    exposed_services: list[str]
    os_firmware: str | None
    vendor_id: str | None
    cpe_list: list[str]
    weaknesses: list[str]
    edr: bool
    patchable: bool
    patch_window_days: Number
    population_served: Number
    life_safety: Number
    icu_beds: Number
    txn_per_hr: Number
    restore_time_hours: Number
    owner: str | None
    provenance: dict[str, BadgeKind]


class VulnOut(_Out):
    cve_id: str
    cvss_base: Number
    cvss_vector: str | None
    cvss_source: str
    epss: Number | None
    epss_percentile: Number | None
    epss_date: str | None
    epss_model: str | None
    in_kev: bool
    kev_date_added: str | None
    kev_ransomware: str | None
    fix_available: bool
    fix_type: str
    p_source: str
    p_v: Number
    p_v_source: str


class ContributionOut(_Out):
    cve_id: str
    p_v: Number
    source: str


class TraceOut(_Out):
    contributions: list[ContributionOut]
    vuln_p: Number
    weakness_floor: Number
    floor_weakness: str | None
    edr_factor: Number
    p_local: Number
    p_source: str | None
    warnings: list[str]


class TechniqueOut(_Out):
    technique_id: str
    name: str
    url: str | None


class HopOut(_Out):
    asset_id: str
    name: str
    p_local: Number
    f_in: Number
    attack_ids: list[str]
    techniques: list[TechniqueOut]


class PathOut(_Out):
    rank: int
    prob: Number
    hops: list[HopOut]


class PathsOut(_Out):
    asset_id: str
    count: int
    paths: list[PathOut]


class RefOut(_Out):
    ref: str
    title: str | None
    note: str | None
    url: str | None
    verified: bool


class ControlTarget(_Out):
    target: str
    refused: str | None = Field(description="OT-rule reason when a patch would be refused")


class ControlOut(_Out):
    action_id: str
    description: str
    effort_hours: Number
    targets: list[ControlTarget]
    refs: list[RefOut]


class AssetDetailOut(_Out):
    asset: AssetRecordOut
    vulns: list[VulnOut]
    weaknesses: list[str]
    P: Number
    G: Number
    G_se: Number
    G_share: Number = Field(description="100 x G / city risk, percent points (G is never summed)")
    R: Number
    impact: Number
    urgency: Urgency
    confidence: ConfidenceLabel
    top_driver: TopDriver | None
    cvss_max: Number | None = Field(description="highest CVSS base among the asset's CVEs")
    trace: TraceOut
    paths: list[PathOut]
    controls: list[ControlOut]


# ---- /actions ----------------------------------------------------------------------------------


class ActionSpecOut(_Out):
    id: str
    target: Literal["vuln", "edge", "asset", "dependency"] = Field(
        description="what the action is applied to (config/actions.json)"
    )
    effort_hours: Number
    ot_rule_applies: bool
    description: str


# ---- /graph ------------------------------------------------------------------------------------


class NodeData(_Out):
    id: str
    label: str
    sector: str
    zone: str
    asset_type: str
    lat: float
    lon: float
    P: Number
    G: Number
    G_decile: Number
    urgency: Urgency


class Node(_Out):
    data: NodeData


class EdgeData(_Out):
    id: str
    source: str
    target: str
    kind: Literal["network", "dependency"]
    f: Number | None = None
    segmentation: str | None = None
    mfa: bool | None = None
    monitored: bool | None = None
    crosses_zone: bool | None = None
    protocol: str | None = None
    dep_type: str | None = None
    redundancy_group: str | None = None
    tolerance_hours: Number | None = None


class Edge(_Out):
    data: EdgeData


class Elements(_Out):
    nodes: list[Node]
    edges: list[Edge]


class GraphOut(_Out):
    kind: Literal["dependency", "network"]
    elements: Elements


# ---- /cascade ----------------------------------------------------------------------------------


class CascadeStep(_Out):
    t: Number
    down: list[str]


class HoursLost(_Out):
    asset_id: str
    hours: Number


class CascadeOut(_Out):
    asset_id: str
    horizon_hours: Number
    step_hours: Number
    steps: list[CascadeStep]
    impact: Number
    hours_lost: list[HoursLost]


# ---- /whatif -----------------------------------------------------------------------------------


class ActionIn(_Out):
    id: str = Field(pattern=r"^[a-z_]{1,64}$")
    target: str = Field(min_length=1, max_length=128)


class WhatIfIn(_Out):
    actions: list[ActionIn]
    assumption_overrides: dict[str, StrictFloat | StrictInt] | None = None
    scenario: str | None = None


class ActionOut(_Out):
    id: str
    target: str


class ChangedAssetOut(_Out):
    asset_id: str
    p_before: Number
    p_after: Number


class RefusalOut(_Out):
    action: ActionOut
    reason: str
    alternatives: list[ActionOut]


class WhatIfOut(_Out):
    scenario: str
    before: Number
    after: Number
    delta: Number
    delta_se: Number
    delta_pct: Number
    changed_assets: list[ChangedAssetOut]
    refusals: list[RefusalOut]
    trials: int
    seed: int
    assumptions_overridden: list[str] = Field(description="session and request override keys")


# ---- /twin (P9) --------------------------------------------------------------------------------


class TwinIn(_Out):
    asset_id: str
    assumption_overrides: dict[str, StrictFloat | StrictInt] | None = None
    scenario: str | None = None


class TwinOut(_Out):
    scenario: str
    asset_id: str
    applies: bool = Field(description="False when the asset already restores within the twin time")
    restore_hours_before: Number
    restore_hours_after: Number
    effort_hours: Number
    before: Number
    after: Number
    delta: Number
    delta_se: Number
    delta_pct: Number
    trials: int
    seed: int
    assumptions_overridden: list[str] = Field(description="session and request override keys")


# ---- /lab (P9) ---------------------------------------------------------------------------------


class LabPointOut(_Out):
    t_s: Number
    event: str | None = Field(description="the recorded event that set this tick's LR, if any")
    lr: Number
    p: Number
    city_risk: Number


class LabOut(_Out):
    scenario: str
    asset_id: str
    source: str = Field(description="how the recording was made; always a recording, never live")
    sha256: str = Field(description="checksum of the recording, as in data/lab/manifest.json")
    tick_seconds: Number
    points: list[LabPointOut]
    trials: int
    seed: int
    assumptions_overridden: list[str] = Field(description="session override keys")


# ---- /uncertainty, /plan (P5) -----------------------------------------------------------------


class AssetBand(_Out):
    asset_id: str
    P: Band
    impact: Band


class UncertaintyOut(_Out):
    scenario: str
    city_risk: Band
    assets: list[AssetBand]
    outer_draws: Number
    inner_trials: Number
    concentration: Number
    seed: int
    computed_at: str
    cached: bool
    assumptions_overridden: list[str]


class PlanIn(_Out):
    budget_hours: StrictFloat | StrictInt | None = Field(
        None, gt=0, allow_inf_nan=False, description="default planner.budget_hours (40 h)"
    )
    scenario: str | None = None


class AlternativeOut(_Out):
    id: str
    target: str
    compensating_for: str = Field(description="CVE whose OT-refused patch this replaces")


class OTRefusalOut(_Out):
    action: ActionOut
    reason: str
    alternatives: list[AlternativeOut]


class PlanStepOut(_Out):
    rank: int
    action: ActionOut
    effort_hours: Number
    delta: Number
    city_risk_after: Number
    cumulative_hours: Number
    compensating_for: list[str]


class CurvePoint(_Out):
    hours: Number
    city_risk: Number


class PlanOut(_Out):
    scenario: str
    before: Number
    budget_hours: Number
    ours: list[PlanStepOut]
    baseline: list[PlanStepOut] = Field(description="patch by descending CVSS, OT rule applied")
    ours_curve: list[CurvePoint]
    baseline_curve: list[CurvePoint]
    ot_refusals: list[OTRefusalOut]
    candidates_considered: Number
    trials: int
    seed: int
    assumptions_overridden: list[str]


# ---- /assumptions ------------------------------------------------------------------------------


class AssumptionRow(_Out):
    key: str
    value: Number
    default: Number
    minimum: Number | None
    maximum: Number | None
    min_exclusive: bool
    max_exclusive: bool
    editable: bool
    overridden: bool
    note: str | None


class AssumptionsOut(_Out):
    rows: list[AssumptionRow]
    overridden: list[str]


AssumptionsIn = dict[str, StrictFloat | StrictInt]


# ---- /model-card -------------------------------------------------------------------------------


class NamedNumber(_Out):
    name: str
    value: Number


class ModelMetric(_Out):
    model: str
    metric: str
    value: Number
    split: str
    gate_passed: bool
    context: list[NamedNumber] = Field(description="other numbers in metrics.json, e.g. base rate")


class ModelCardOut(_Out):
    status: Literal["stub", "loaded"]
    markdown: str
    metrics: list[ModelMetric]
