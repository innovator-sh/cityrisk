"""GET /api/assets and /api/assets/{id} (P4-4)."""

from __future__ import annotations

from typing import Annotated, Literal

import numpy as np
from fastapi import APIRouter, Query

from api.deps import ENGINE_LOCK, Results, ResultsDep
from api.schemas import (
    AssetDetailOut,
    AssetOut,
    ControlOut,
    ControlTarget,
    RefOut,
    SectorImpact,
    num,
)
from api.views import (
    asset_out,
    cvss_max,
    g_share,
    path_out,
    record_out,
    top_driver,
    trace_out,
    vuln_out,
)
from cityrisk.config import load_actions, load_controls
from cityrisk.models import Sector
from engine.provenance import Badge as EngineBadge
from engine.risk import impact_by_sector, reach
from engine.whatif import candidate_actions

router = APIRouter(tags=["assets"])
REACH_BADGE = EngineBadge(
    "GRAPH", "P / p_local (errata E1: P = p_local x Reach); entry_weight, seg_base, mfa_factor"
)
SECTOR_BADGE = EngineBadge(
    "GRAPH", "Impact({a}) by sector of the assets that lose service; cascade_step_hours"
)

SortKey = Literal["gateway_value", "p", "impact"]


@router.get("/assets", response_model=list[AssetOut])
def assets(
    res: ResultsDep,
    sector: Sector | None = None,
    sort: SortKey = "gateway_value",
    limit: Annotated[int | None, Query(ge=1)] = None,
) -> list[AssetOut]:
    key = {"gateway_value": res.gateway.G, "p": res.risk.P, "impact": res.risk.impact_single}[sort]
    order = [int(i) for i in np.argsort(-key, kind="stable")]
    if sector is not None:
        order = [i for i in order if res.state.assets[i].sector == sector]
    if limit is not None:
        order = order[:limit]
    return [asset_out(res, i, rank + 1) for rank, i in enumerate(order)]


def controls_for(res: Results, asset_id: str) -> list[ControlOut]:
    """Actions that would change something on this asset, with their references (D-405)."""
    with ENGINE_LOCK:
        cands = candidate_actions(res.state, asset_id)
    specs = {a.id: a for a in load_actions()}
    refs = load_controls().actions
    by_action: dict[str, list[ControlTarget]] = {}
    for c in cands:
        by_action.setdefault(c.action.id, []).append(
            ControlTarget(target=c.action.target, refused=c.refused)
        )
    return [
        ControlOut(
            action_id=aid,
            description=specs[aid].description,
            effort_hours=num(
                specs[aid].effort_hours,
                EngineBadge("ASSUMPTION", f"config/actions.json: {aid}.effort_hours"),
            ),
            targets=targets,
            refs=[RefOut.model_validate(r.model_dump()) for r in refs.get(aid, [])],
        )
        for aid, targets in by_action.items()
    ]


@router.get("/assets/{asset_id}", response_model=AssetDetailOut)
def asset_detail(asset_id: str, res: ResultsDep) -> AssetDetailOut:
    i = res.index(asset_id)
    st = res.state
    a = st.assets[i]
    trace = st.traces[i]
    vulns = sorted(st.vulns[asset_id], key=lambda v: v.cve_id)
    return AssetDetailOut(
        asset=record_out(a),
        vulns=[vuln_out(v, trace, res) for v in vulns],
        weaknesses=list(a.weaknesses),
        P=num(res.risk.P[i], res.b(res.risk.badges["P"])),
        G=num(res.gateway.G[i], res.b(res.gateway.badges["G"])),
        G_se=num(res.gateway.G_se[i], res.b(res.gateway.badges["G_se"])),
        G_share=g_share(res, i),
        R=num(res.risk.R[i], res.b(res.risk.badges["R"])),
        impact=num(res.risk.impact_single[i], res.b(res.risk.badges["impact_single"])),
        urgency=res.urgency[i],
        confidence=res.confidence[i],
        top_driver=top_driver(trace),
        cvss_max=cvss_max(st.vulns[asset_id]),
        reach=num(reach(res.risk.P, st.p_local)[i], res.b(REACH_BADGE)),
        entry_weight=num(
            st.entry_w[i], res.b(EngineBadge("ASSUMPTION", f"entry_weight.{a.exposure_class}"))
        ),
        impact_by_sector=[
            SectorImpact(sector=sec, impact=num(v, res.b(SECTOR_BADGE)))
            for sec, v in impact_by_sector(st, i).items()
        ],
        trace=trace_out(trace, res),
        paths=[path_out(res, p, r + 1) for r, p in enumerate(res.paths(asset_id))],
        controls=controls_for(res, asset_id),
    )
