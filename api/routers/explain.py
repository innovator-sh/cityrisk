"""GET /api/explain/{id}, /api/compliance/{id}, /api/report/incident-draft/{id} (P7-7).

The facts bundle (``engine.explain``) is built once per asset and result set under the engine
lock, with the P10/P50/P90 band when one is cached for the same assumptions. The brief is the
template, or the optional LLM's validated text (``llm.render.explain``); the LLM call runs outside
the engine lock and its brief is kept with the facts, so a reload shows the same text (D-708).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

from api.deps import ENGINE_LOCK, OverridesDep, Results, ResultsDep, get_store
from api.schemas import (
    Badge,
    ComplianceGroup,
    ComplianceOut,
    ExplainOut,
    IncidentClock,
    IncidentDraftOut,
    TaggedRefOut,
    num,
)
from cityrisk.config import load_controls
from engine.explain import Facts, build_facts
from engine.provenance import assumption_badge
from engine.whatif import candidate_actions
from llm.compliance import incident_draft, refs_for
from llm.render import Brief, explain

router = APIRouter(tags=["explain"])
CONTROLS_KEY = "config/controls.json: topics.incident_draft."


def _facts(
    request: Request, res: Results, overrides: dict[str, Any], asset_id: str
) -> tuple[str, Facts]:
    """(memo key, facts). Checked again under the lock, so concurrent first requests build the
    facts once (as ``Results.paths`` does)."""
    i = res.index(asset_id)  # 404 for an unknown asset
    hit = request.app.state.dynamics.cached_band(res.scenario, overrides)
    key = f"facts|{asset_id}|{hit[1] if hit else ''}"
    found: Facts | None = res._explain.get(key)
    if found is None:
        with ENGINE_LOCK:
            found = res._explain.get(key)
            if found is not None:
                return key, found
            band = None
            if hit is not None:
                result = hit[0]
                lo, mid, hi = (float(v) for v in result.P[:, i])
                band = ((lo, mid, hi), result.badges["P"])
            found = build_facts(
                res.state,
                res.risk,
                res.gateway,
                res.urgency,
                res.confidence,
                asset_id,
                res.paths(asset_id),
                band,
            )
            res._explain[key] = found
    return key, found


def _sources(res: Results, facts: Facts) -> dict[str, Badge]:
    return {k: res.b(v) for k, v in facts.badges.items()}


@router.get("/explain/{asset_id}", response_model=ExplainOut)
def get_explain(
    asset_id: str, request: Request, res: ResultsDep, overrides: OverridesDep
) -> ExplainOut:
    fkey, facts = _facts(request, res, overrides, asset_id)
    key = f"brief|{fkey}"  # a string key: an object id can be reused once it is freed
    brief: Brief | None = res._explain.get(key)
    if brief is None:
        brief = explain(facts)  # outside the engine lock: the optional LLM may take seconds
        res._explain.setdefault(key, brief)
        brief = res._explain[key]
    return ExplainOut(asset_id=asset_id, sources=_sources(res, facts), **brief)


@router.get("/compliance/{asset_id}", response_model=ComplianceOut)
def get_compliance(asset_id: str, res: ResultsDep) -> ComplianceOut:
    i = res.index(asset_id)
    with ENGINE_LOCK:
        actions = [c.action.id for c in candidate_actions(res.state, asset_id)]
    groups = refs_for(res.state.assets[i], actions, load_controls())
    return ComplianceOut(
        asset_id=asset_id, groups=[ComplianceGroup.model_validate(g) for g in groups]
    )


def _first_observed(request: Request, res: Results, asset_id: str) -> str | None:
    """D-706: the first attack-labelled timeline point for the asset, if the timeline runs on
    this scenario; else None."""
    if res.scenario != get_store(request).default or res.overridden:
        return None
    with ENGINE_LOCK:  # replay steps append under the engine lock
        points = tuple(request.app.state.replays.timeline.points)
    return next((p.ts for p in points if p.asset_id == asset_id and p.label), None)


@router.get("/report/incident-draft/{asset_id}", response_model=IncidentDraftOut)
def get_incident_draft(
    asset_id: str, request: Request, res: ResultsDep, overrides: OverridesDep
) -> IncidentDraftOut:
    _, facts = _facts(request, res, overrides, asset_id)
    draft = incident_draft(facts, load_controls(), _first_observed(request, res, asset_id))
    sabotage = draft["sabotage_window_hours"]
    return IncidentDraftOut(
        asset_id=asset_id,
        fields=draft["fields"],
        clock=IncidentClock(
            reporting_window_hours=num(
                draft["reporting_window_hours"],
                assumption_badge(CONTROLS_KEY + "reporting_window_hours"),
            ),
            sabotage_window_hours=(
                num(sabotage, assumption_badge(CONTROLS_KEY + "sabotage_window_hours"))
                if sabotage is not None
                else None
            ),
            elapsed=None,
        ),
        refs=[TaggedRefOut.model_validate(r) for r in draft["refs"]],
        footer=draft["footer"],
    )
