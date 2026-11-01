"""POST /api/plan: greedy plan vs CVSS-first baseline under a budget (P5-4, P5-5)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from api.deps import annotate, get_overrides, get_store, resolve_scenario
from api.overrides import API_HEADROOM, OverrideError, effective_bound
from api.schemas import (
    ActionOut,
    AlternativeOut,
    Badge,
    CurvePoint,
    OTRefusalOut,
    PlanIn,
    PlanOut,
    PlanStepOut,
    num,
)
from engine.planner import PlanStep
from engine.provenance import Badge as EngineBadge

router = APIRouter(tags=["plan"])

HOURS = EngineBadge("ASSUMPTION", "config/actions.json: sum of effort_hours")


@router.post("/plan", response_model=PlanOut)
def post_plan(body: PlanIn, request: Request) -> PlanOut:
    store = get_store(request)
    name = resolve_scenario(store, body.scenario)
    overrides = get_overrides(request)
    try:
        store.state(name, overrides)  # validates the session's overrides
    except OverrideError as exc:
        raise HTTPException(422, str(exc)) from None
    cap = effective_bound("planner.budget_hours", store.assumptions.planner.budget_hours).maximum
    if body.budget_hours is not None and cap is not None and body.budget_hours > cap:
        raise HTTPException(
            422, f"budget_hours must be <= {cap:g} ({API_HEADROOM:g} x planner.budget_hours)"
        )
    dynamics = request.app.state.dynamics
    p = dynamics.plan(name, overrides, body.budget_hours)
    _, rounded = dynamics.resolve_budget(body.budget_hours, p.budget_hours)
    keys = sorted(overrides)

    def b(eb: EngineBadge) -> Badge:
        return annotate(eb, keys, "session")

    def steps(items: list[PlanStep]) -> list[PlanStepOut]:
        return [
            PlanStepOut(
                rank=r + 1,
                action=ActionOut(id=s.action.id, target=s.action.target),
                asset_id=s.asset_id,
                effort_hours=num(s.effort_hours, b(s.badges["effort_hours"])),
                delta=num(s.delta, b(s.badges["delta"])),
                city_risk_after=num(s.city_risk_after, b(s.badges["city_risk_after"])),
                cumulative_hours=num(s.cumulative_hours, b(s.badges["cumulative_hours"])),
                cumulative_removed=num(s.cumulative_removed, b(s.badges["cumulative_removed"])),
                compensating_for=list(s.compensating_for),
            )
            for r, s in enumerate(items)
        ]

    risk_badge = b(p.badges["before"])

    def curve(points: list[tuple[float, float]]) -> list[CurvePoint]:
        return [CurvePoint(hours=num(h, HOURS), city_risk=num(c, risk_badge)) for h, c in points]

    return PlanOut(
        scenario=name,
        before=num(p.before, risk_badge),
        budget_hours=num(
            p.budget_hours,
            Badge(
                kind="ASSUMPTION",
                detail="planner.budget_hours (request value rounded down to whole hours, "
                "which buys the same actions: every effort is whole hours)",
            )
            if rounded
            else b(p.badges["budget_hours"]),
        ),
        ours=steps(p.ours),
        baseline=steps(p.baseline),
        ours_curve=curve(p.ours_curve),
        baseline_curve=curve(p.baseline_curve),
        ot_refusals=[
            OTRefusalOut(
                action=ActionOut(id=r.action.id, target=r.action.target),
                reason=r.reason,
                alternatives=[
                    AlternativeOut(
                        id=a.id, target=a.target, compensating_for=r.action.target.split(":")[1]
                    )
                    for a in r.alternatives
                ],
            )
            for r in p.ot_refusals
        ],
        candidates_considered=num(p.candidates_considered, b(p.badges["candidates_considered"])),
        trials=p.trials,
        seed=p.seed,
        assumptions_overridden=keys,
    )
