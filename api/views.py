"""Engine results -> response models. Selection and formatting only; every number comes from the
engine, the city records or a feed, with its badge (P4-3)."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Mapping
from functools import lru_cache
from typing import Any

import numpy as np

from api.deps import Results
from api.schemas import (
    AssetOut,
    AssetRecordOut,
    Badge,
    Band,
    CityOut,
    ContributionOut,
    HopOut,
    Number,
    PathOut,
    SectorCount,
    TechniqueOut,
    TopDriver,
    TopGateway,
    TraceOut,
    VulnOut,
    num,
)
from cityrisk.models import Asset, Vulnerability
from engine.attack_mc import AttackPath
from engine.likelihood import LikelihoodTrace
from engine.provenance import ROOT as DATA_ROOT
from engine.provenance import Badge as EngineBadge
from engine.provenance import feed_badge
from engine.risk import RISK_KEYS

TOP_GATEWAYS = 5  # research.md §13: /city returns the top 5 by G
RECORD_NUMBERS = (
    "purdue_level",
    "patch_window_days",
    "population_served",
    "life_safety",
    "icu_beds",
    "txn_per_hr",
    "restore_time_hours",
)


def record_badge(asset: Asset, field: str) -> Badge:
    kind = asset.provenance.get(field, "SYNTHETIC")
    if kind == "SYNTHETIC":
        return Badge(kind="SYNTHETIC", detail=f"synthetic city (generator): {field}")
    return Badge(kind=kind, detail=f"asset record provenance: {field}")


def band_out(values: Any, b: Badge | EngineBadge) -> Band:
    """P10/P50/P90 from a length-3 sequence (UncertaintyResult rows)."""
    lo, mid, hi = (float(v) for v in values)
    return Band(p10=num(lo, b), p50=num(mid, b), p90=num(hi, b))


def city_payload(
    res: Results,
    profile: str,
    overrides: Mapping[str, Any],
    band: Band | None = None,
    threat_level: str = "baseline",
) -> CityOut:
    st = res.state
    counts = Counter(a.sector for a in st.assets)
    g = res.gateway
    order = [i for i in np.argsort(-g.G, kind="stable") if g.G[i] > 0][:TOP_GATEWAYS]
    return CityOut(
        profile=profile,
        scenario=res.scenario,
        seed=res.risk.seed,
        trials=res.risk.trials,
        count=st.V,
        sectors=[SectorCount(sector=s, count=n) for s, n in sorted(counts.items())],
        city_risk=num(res.risk.city_risk, res.b(res.risk.badges["city_risk"])),
        city_risk_se=num(res.risk.city_risk_se, res.b(res.risk.badges["city_risk_se"])),
        band=band,
        unit="PHE",
        top_gateways=[
            TopGateway(
                rank=r + 1,
                asset_id=st.ids[i],
                name=st.assets[i].name,
                sector=st.assets[i].sector,
                G=num(g.G[i], res.b(g.badges["G"])),
                G_se=num(g.G_se[i], res.b(g.badges["G_se"])),
                G_share=g_share(res, i),
                urgency=res.urgency[i],
            )
            for r, i in enumerate(order)
        ],
        threat_level=threat_level,  # live from the anomaly timeline (P5-2)
        assumptions_overridden=sorted(overrides),
    )


def g_share(res: Results, i: int) -> Number:
    """Percent of city risk this asset's removal would take away: 100 x G / city risk. Each share
    is read on its own; G is never summed (§10.7), so the shares need not total 100."""
    city = float(res.risk.city_risk)
    share = 100.0 * float(res.gateway.G[i]) / city if city else 0.0
    detail = "100 x G / city risk; " + ", ".join(sorted(RISK_KEYS))
    return num(share, res.b(EngineBadge("GRAPH", detail)))


def cvss_max(vulns: list[Vulnerability]) -> Number | None:
    """The highest CVSS base among the asset's CVEs, with the badge of the CVE it comes from."""
    if not vulns:
        return None
    top = max(vulns, key=lambda v: (v.cvss_base, v.cve_id))
    return vuln_cvss(top)


def vuln_cvss(v: Vulnerability) -> Number:
    nvd = feed_badge("nvd")
    return num(v.cvss_base, Badge(kind="FEED", detail=f"{nvd.detail}; {v.cvss_source}"))


def top_driver(trace: LikelihoodTrace) -> TopDriver | None:
    """What sets p_local: the weakness floor, or the CVE with the largest p_v."""
    if trace.p_source is None:
        return None
    if trace.p_source == "WEAKNESS_FLOOR" and trace.floor_weakness:
        return TopDriver(kind="weakness", id=trace.floor_weakness, source="WEAKNESS_FLOOR")
    top = max(trace.contributions, key=lambda c: c.p_v)
    return TopDriver(kind="cve", id=top.cve_id, source=top.source)


def asset_out(res: Results, i: int, rank: int) -> AssetOut:
    st, a = res.state, res.state.assets[i]
    return AssetOut(
        rank=rank,
        asset_id=a.asset_id,
        name=a.name,
        sector=a.sector,
        zone=a.zone,
        lat=a.lat,
        lon=a.lon,
        P=num(res.risk.P[i], res.b(res.risk.badges["P"])),
        G=num(res.gateway.G[i], res.b(res.gateway.badges["G"])),
        G_share=g_share(res, i),
        R=num(res.risk.R[i], res.b(res.risk.badges["R"])),
        impact=num(res.risk.impact_single[i], res.b(res.risk.badges["impact_single"])),
        urgency=res.urgency[i],
        confidence=res.confidence[i],
        top_driver=top_driver(st.traces[i]),
        cvss_max=cvss_max(st.vulns[a.asset_id]),
    )


def record_out(a: Asset) -> AssetRecordOut:
    data = a.model_dump()
    numbers = {f: num(data[f], record_badge(a, f)) for f in RECORD_NUMBERS}
    return AssetRecordOut.model_validate({**data, **numbers})


def vuln_out(v: Vulnerability, trace: LikelihoodTrace, res: Results) -> VulnOut:
    contrib = {c.cve_id: c for c in trace.contributions}[v.cve_id]
    epss = feed_badge("epss")
    epss_b = Badge(kind="FEED", detail=f"{epss.detail}; EPSS model {v.epss_model}")
    return VulnOut(
        cve_id=v.cve_id,
        cvss_base=vuln_cvss(v),
        cvss_vector=v.cvss_vector,
        cvss_source=v.cvss_source,
        epss=None if v.epss is None else num(v.epss, epss_b),
        epss_percentile=None if v.epss_percentile is None else num(v.epss_percentile, epss_b),
        epss_date=v.epss_date,
        epss_model=v.epss_model,
        in_kev=v.in_kev,
        kev_date_added=v.kev_date_added,
        kev_ransomware=v.kev_ransomware,
        fix_available=v.fix_available,
        fix_type=v.fix_type,
        p_source=v.p_source,
        p_v=num(contrib.p_v, res.b(contrib.badges["p_v"])),
        p_v_source=contrib.source,
    )


def trace_out(t: LikelihoodTrace, res: Results) -> TraceOut:
    b = {k: res.b(v) for k, v in t.badges.items()}
    return TraceOut(
        contributions=[
            ContributionOut(
                cve_id=c.cve_id, p_v=num(c.p_v, res.b(c.badges["p_v"])), source=c.source
            )
            for c in t.contributions
        ],
        vuln_p=num(t.vuln_p, b["vuln_p"]),
        weakness_floor=num(t.weakness_floor, b["weakness_floor"]),
        floor_weakness=t.floor_weakness,
        edr_factor=num(t.edr_factor, b["edr_factor"]),
        p_local=num(t.p_local, b["p_local"]),
        p_source=t.p_source,
        warnings=list(t.warnings),
    )


@lru_cache(maxsize=1)
def _techniques() -> dict[str, dict[str, str]]:
    data = json.loads((DATA_ROOT / "data" / "feeds" / "attack_ics.json").read_text("utf-8"))
    return {t["technique_id"]: t for t in data["techniques"]}


def technique(tid: str) -> TechniqueOut:
    t = _techniques()[tid]  # hop_techniques already guarantees every ID is in the cache
    return TechniqueOut(technique_id=tid, name=t["name"], url=t.get("url"))


def path_out(res: Results, path: AttackPath, rank: int) -> PathOut:
    st = res.state
    return PathOut(
        rank=rank,
        prob=num(path.prob, res.b(path.badges["prob"])),
        hops=[
            HopOut(
                asset_id=h.asset_id,
                name=st.assets[st.index[h.asset_id]].name,
                p_local=num(h.p_local, res.b(h.badges["p_local"])),
                f_in=num(h.f_in, res.b(h.badges["f_in"])),
                attack_ids=list(h.attack_ids),
                techniques=[technique(t) for t in h.attack_ids],
            )
            for h in path.hops
        ],
    )


def assumption_number(value: float, key: str) -> Number:
    return num(value, EngineBadge("ASSUMPTION", key))
