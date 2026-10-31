"""GET /api/actions: the what-if action catalogue from config/actions.json (P4 follow-up)."""

from __future__ import annotations

from fastapi import APIRouter

from api.schemas import ActionSpecOut, num
from cityrisk.config import load_actions
from engine.provenance import Badge as EngineBadge

router = APIRouter(tags=["actions"])


@router.get("/actions", response_model=list[ActionSpecOut])
def actions() -> list[ActionSpecOut]:
    return [
        ActionSpecOut(
            id=a.id,
            target=a.target,
            effort_hours=num(
                a.effort_hours,
                EngineBadge("ASSUMPTION", f"config/actions.json: {a.id}.effort_hours"),
            ),
            ot_rule_applies=a.ot_rule_applies,
            description=a.description,
        )
        for a in load_actions()
    ]
