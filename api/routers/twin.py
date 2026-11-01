"""POST /api/twin: what a failover twin on one asset buys (P9-A3; defects D-901).

What-if only: the twin is not an `actions.json` action, so `/plan` and `/actions` are unchanged.
Every number carries a badge: the twin's restore time and effort are ASSUMPTIONs (config/twin.json).
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from api.deps import ENGINE_LOCK, annotate, get_overrides, get_store, resolve_scenario
from api.overrides import OverrideError
from api.schemas import TwinIn, TwinOut, num
from cityrisk.config import load_twin
from engine.provenance import Badge as EngineBadge
from engine.provenance import assumption_badge, synthetic_badge
from engine.twin import apply_twin, run_twin_whatif

router = APIRouter(tags=["twin"])


@router.post("/twin", response_model=TwinOut)
def twin(body: TwinIn, request: Request) -> TwinOut:
    store = get_store(request)
    scenario = resolve_scenario(store, body.scenario)
    overrides = {**get_overrides(request), **(body.assumption_overrides or {})}
    try:
        state = store.state(scenario, overrides)
    except OverrideError as exc:
        raise HTTPException(422, str(exc)) from None
    if body.asset_id not in state.index:
        raise HTTPException(404, f"unknown asset {body.asset_id!r}")
    with ENGINE_LOCK:
        r = run_twin_whatif(state, body.asset_id)
        after_state = apply_twin(state, body.asset_id)
    i = state.index[body.asset_id]
    before_h, after_h = float(state.restore_h[i]), float(after_state.restore_h[i])
    session = sorted(get_overrides(request))
    request_keys = sorted(body.assumption_overrides or {})

    def badge(eb: EngineBadge) -> EngineBadge:
        out = annotate(eb, session, "session")
        if request_keys:
            out = annotate(EngineBadge(out.kind, out.detail), request_keys, "request")
        return EngineBadge(out.kind, out.detail)

    b = {k: badge(v) for k, v in r.badges.items()}
    return TwinOut(
        scenario=scenario,
        asset_id=body.asset_id,
        applies=after_h < before_h,
        restore_hours_before=num(before_h, badge(synthetic_badge("asset restore_time_hours"))),
        restore_hours_after=num(after_h, b["twin_restore_hours"]),
        effort_hours=num(
            load_twin().effort_hours, badge(assumption_badge("config/twin.json: effort_hours"))
        ),
        before=num(r.before, b["before"]),
        after=num(r.after, b["after"]),
        delta=num(r.delta, b["delta"]),
        delta_se=num(r.delta_se, b["delta_se"]),
        delta_pct=num(r.delta_pct, b["delta_pct"]),
        trials=store.base[scenario].risk.trials,
        seed=state.seed,
        assumptions_overridden=sorted(overrides),
    )
