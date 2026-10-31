"""Vulnerability likelihood, local exploit probability, edge factors, entry weights (P2-3).

research.md §10.1–10.3:
- p_v = EPSS, else the CVE model's prediction (MODEL), else 0.0 with a warning;
  KEV -> max(p_v, kev_floor); KEV with known ransomware use -> max(p_v, kev_ransomware_floor).
- vuln_p = 1 - prod(1 - p_v); p_local = max(vuln_p, weakness floors), x edr_factor with EDR,
  capped at 1.
- f = seg_base[segmentation] x (mfa_factor if MFA) x (monitored_factor if monitored);
  0 <= f <= 1 (E19).
- entry weight = entry_weight[exposure_class].
Each asset gets a ``LikelihoodTrace`` (the "why" input for the explainer, P7).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from cityrisk.config import Assumptions
from cityrisk.models import Asset, NetworkEdge, Vulnerability, Weakness
from engine.provenance import Badge, assumption_badge, feed_badge, model_badge


@dataclass(frozen=True)
class VulnContribution:
    cve_id: str
    p_v: float
    source: str  # EPSS | MODEL | KEV_FLOOR | KEV_RANSOMWARE_FLOOR | NONE
    badges: dict[str, Badge] = field(default_factory=dict)


@dataclass(frozen=True)
class LikelihoodTrace:
    asset_id: str
    contributions: tuple[VulnContribution, ...]
    vuln_p: float
    weakness_floor: float
    floor_weakness: str | None
    edr_factor: float  # 1.0 when the asset has no EDR
    p_local: float
    p_source: str | None  # EPSS | KEV_FLOOR | MODEL | WEAKNESS_FLOOR | None (p_local = 0)
    warnings: tuple[str, ...]
    badges: dict[str, Badge] = field(default_factory=dict)


def load_model_predictions(path: Path) -> dict[str, float]:
    """``models/cve_model_predictions.json`` ({cve_id: p_model}); empty when absent (D-020)."""
    if not path.exists():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {str(k): float(v) for k, v in raw.items()}


def vuln_probability(
    v: Vulnerability, a: Assumptions, model_p: dict[str, float]
) -> tuple[VulnContribution, str | None]:
    warning = None
    if v.epss is not None:
        p, source, badge = v.epss, "EPSS", feed_badge("epss")
    elif v.cve_id in model_p and (gate := model_badge("cve_xgb")) is not None:
        p, source, badge = model_p[v.cve_id], "MODEL", gate
    else:
        # No EPSS, and no prediction from a CVE model that passed its gate (D-021, D-206).
        p, source = 0.0, "NONE"
        badge = Badge("GRAPH", "no EPSS score and no gated model prediction: p_v = 0 (§10.1)")
        warning = f"{v.cve_id}: no EPSS score and no gated model prediction; p_v = 0"
    if v.in_kev and p < a.kev_floor:
        p, source, badge = a.kev_floor, "KEV_FLOOR", assumption_badge("kev_floor")
    if v.in_kev and v.kev_ransomware == "Known" and p < a.kev_ransomware_floor:
        p, source = a.kev_ransomware_floor, "KEV_RANSOMWARE_FLOOR"
        badge = assumption_badge("kev_ransomware_floor")
    return VulnContribution(v.cve_id, float(p), source, {"p_v": badge}), warning


def local_probability(
    asset: Asset, vulns: list[Vulnerability], a: Assumptions, model_p: dict[str, float]
) -> LikelihoodTrace:
    contributions: list[VulnContribution] = []
    warnings: list[str] = []
    miss = 1.0
    for v in sorted(vulns, key=lambda x: x.cve_id):
        c, warning = vuln_probability(v, a, model_p)
        contributions.append(c)
        miss *= 1.0 - c.p_v
        if warning:
            warnings.append(warning)
    vuln_p = 1.0 - miss
    floors = {w: a.weakness_floor[w] for w in asset.weaknesses if w in a.weakness_floor}
    floor_weakness: Weakness | None = None
    floor = 0.0
    for w in sorted(floors):
        if floors[w] > floor:
            floor_weakness, floor = w, floors[w]
    edr = a.edr_factor if asset.edr else 1.0
    p_local = min(max(vuln_p, floor) * edr, 1.0)
    if p_local == 0.0:
        p_source = None
    elif floor > vuln_p:
        p_source = "WEAKNESS_FLOOR"
    else:
        top = max(contributions, key=lambda c: c.p_v).source
        p_source = "KEV_FLOOR" if top.startswith("KEV") else top
    keys = ["kev_floor", "kev_ransomware_floor", "weakness_floor", "edr_factor"]
    badges = {
        "vuln_p": Badge("GRAPH", "1 - prod(1 - p_v) over the asset's CVEs"),
        "weakness_floor": assumption_badge(f"weakness_floor.{floor_weakness}")
        if floor_weakness
        else Badge("GRAPH", "no weakness with a floor: 0.0"),
        "edr_factor": assumption_badge("edr_factor")
        if asset.edr
        else Badge("SYNTHETIC", "asset has no EDR: factor 1.0"),
        "p_local": Badge("GRAPH", "max(vuln_p, weakness floor) x EDR factor; " + ", ".join(keys)),
    }
    return LikelihoodTrace(
        asset.asset_id,
        tuple(contributions),
        vuln_p,
        floor,
        floor_weakness,
        edr,
        p_local,
        p_source,
        tuple(warnings),
        badges,
    )


def edge_factor(edge: NetworkEdge, a: Assumptions) -> float:
    f = a.seg_base[edge.segmentation]
    if edge.mfa:
        f *= a.mfa_factor
    if edge.monitored:
        f *= a.monitored_factor
    if not 0.0 <= f <= 1.0:
        raise ValueError(f"edge factor {f} outside [0, 1] for {edge.src}->{edge.dst} (E19)")
    return float(f)


def entry_weight(asset: Asset, a: Assumptions) -> float:
    return float(a.entry_weight[asset.exposure_class])


Confidence = Literal["High", "Medium", "Low"]
EXPOSED_CLASSES = ("internet", "vendor")
FEED_SOURCES = ("EPSS", "KEV_FLOOR")


def confidence(asset: Asset, vulns: list[Vulnerability], trace: LikelihoodTrace) -> Confidence:
    """How much evidence backs an asset's P (research.md §10.8; D-403).

    High: a KEV CVE on an internet- or vendor-exposed asset. Medium: p_local comes from a feed
    (EPSS or a KEV floor) but not High. Low: from a model, a config floor on a synthetic weakness,
    or no exploit path at all.
    """
    if asset.exposure_class in EXPOSED_CLASSES and any(v.in_kev for v in vulns):
        return "High"
    if trace.p_source in FEED_SOURCES:
        return "Medium"
    return "Low"
