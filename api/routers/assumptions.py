"""GET/PUT/DELETE /api/assumptions: the assumption table and per-session overrides (P4-4; D-402).

PUT merges the given keys into this session's overrides (a value equal to the default removes
that override); DELETE clears them. The YAML file is never written. Sessions are identified by an
HttpOnly cookie; a request without one sees the defaults.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Body, HTTPException, Request, Response

from api.deps import SESSION_COOKIE, get_overrides, get_sessions, get_store
from api.overrides import (
    API_HEADROOM,
    LOCKED,
    OverrideError,
    apply_overrides,
    effective_bound,
    flatten,
    note,
)
from api.schemas import AssumptionRow, AssumptionsIn, AssumptionsOut, Number, num
from api.views import assumption_number
from cityrisk.config import Assumptions
from engine.provenance import Badge as EngineBadge

router = APIRouter(tags=["assumptions"])


def _bound_number(value: float | None, key: str, api: bool = False) -> Number | None:
    if value is None:
        return None
    detail = (
        f"API bound: {API_HEADROOM:g} x configured {key} (api/overrides.py)"
        if api
        else f"validation bound of {key} (cityrisk/config.py)"
    )
    return num(value, EngineBadge("ASSUMPTION", detail))


def table(base: Assumptions, overrides: dict[str, Any]) -> AssumptionsOut:
    current = flatten(apply_overrides(base, overrides))
    default = flatten(base)
    rows = []
    for key, value in current.items():
        b = effective_bound(key, default[key])
        overridden = key in overrides
        rows.append(
            AssumptionRow(
                key=key,
                value=num(
                    value,
                    EngineBadge("ASSUMPTION", f"{key} (session override)" if overridden else key),
                ),
                default=assumption_number(default[key], key),
                minimum=_bound_number(b.minimum, key),
                maximum=_bound_number(b.maximum, key, api=b.api_max),
                min_exclusive=b.min_exclusive,
                max_exclusive=b.max_exclusive,
                editable=key not in LOCKED,
                overridden=overridden,
                note=note(key),
            )
        )
    return AssumptionsOut(rows=rows, overridden=sorted(overrides))


@router.get("/assumptions", response_model=AssumptionsOut)
def get_assumptions_table(request: Request) -> AssumptionsOut:
    return table(get_store(request).assumptions, get_overrides(request))


@router.put("/assumptions", response_model=AssumptionsOut)
def put_assumptions(
    request: Request, response: Response, body: Annotated[AssumptionsIn, Body()]
) -> AssumptionsOut:
    base = get_store(request).assumptions
    merged = {**get_overrides(request), **body}
    try:
        apply_overrides(base, merged)
    except OverrideError as exc:
        raise HTTPException(422, str(exc)) from None
    defaults = flatten(base)
    merged = {k: v for k, v in merged.items() if v != defaults[k]}
    out = table(base, merged)  # build the response before storing anything (D-411)
    sessions = get_sessions(request)
    token = request.cookies.get(SESSION_COOKIE)
    if not merged:  # back to the defaults: no session needed
        sessions.clear(token)
        return out
    settings = request.app.state.settings
    response.set_cookie(
        SESSION_COOKIE,
        sessions.put(token, merged),
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path="/",
    )
    return out


@router.delete("/assumptions", response_model=AssumptionsOut)
def reset_assumptions(request: Request) -> AssumptionsOut:
    get_sessions(request).clear(request.cookies.get(SESSION_COOKIE))
    return table(get_store(request).assumptions, {})
