"""POST /api/whatif: apply actions and compare with common random numbers (P4-4)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from api.deps import ENGINE_LOCK, annotate, get_overrides, get_store, resolve_scenario
from api.overrides import OverrideError
from api.schemas import (
    ActionOut,
    Badge,
    ChangedAssetOut,
    RefusalOut,
    WhatIfIn,
    WhatIfOut,
    num,
)
from engine.provenance import Badge as EngineBadge
from engine.whatif import ActionInstance, run_whatif

router = APIRouter(tags=["whatif"])


def _action(a: ActionInstance) -> ActionOut:
    return ActionOut(id=a.id, target=a.target)


@router.post("/whatif", response_model=WhatIfOut)
def whatif(body: WhatIfIn, request: Request) -> WhatIfOut:
    store = get_store(request)
    scenario = resolve_scenario(store, body.scenario)
    overrides = {**get_overrides(request), **(body.assumption_overrides or {})}
    try:
        state = store.state(scenario, overrides)
    except OverrideError as exc:
        raise HTTPException(422, str(exc)) from None
    cap = state.assumptions.planner.candidate_cap
    if len(body.actions) > cap:
        raise HTTPException(422, f"at most {cap} actions per what-if (planner.candidate_cap)")
    actions = [ActionInstance(a.id, a.target) for a in body.actions]
    with ENGINE_LOCK:
        try:
            r = run_whatif(state, actions)
        except ValueError as exc:  # unknown action, malformed or unknown target
            raise HTTPException(422, str(exc)) from None
    session = sorted(get_overrides(request))
    request_keys = sorted(body.assumption_overrides or {})

    def badge(eb: EngineBadge) -> Badge:
        """Name the overrides this what-if ran under, session and request (D-415)."""
        out = annotate(eb, session, "session")
        if request_keys:
            out = annotate(EngineBadge(out.kind, out.detail), request_keys, "request")
        return out

    b = {k: badge(v) for k, v in r.badges.items()}
    return WhatIfOut(
        scenario=scenario,
        before=num(r.before, b["before"]),
        after=num(r.after, b["after"]),
        delta=num(r.delta, b["delta"]),
        delta_se=num(r.delta_se, b["delta_se"]),
        delta_pct=num(r.delta_pct, b["delta_pct"]),
        changed_assets=[
            ChangedAssetOut(
                asset_id=c.asset_id,
                p_before=num(c.p_before, badge(c.badges["p_before"])),
                p_after=num(c.p_after, badge(c.badges["p_after"])),
            )
            for c in r.changed_assets
        ],
        refusals=[
            RefusalOut(
                action=_action(f.action),
                reason=f.reason,
                alternatives=[_action(x) for x in f.alternatives],
            )
            for f in r.refusals
        ],
        trials=store.base[scenario].risk.trials,
        seed=state.seed,
        assumptions_overridden=sorted(overrides),
    )
