"""GET /api/cascade/{id}: the 24 h cascade if this one asset is compromised (P4-4; D-401)."""

from __future__ import annotations

import numpy as np
from fastapi import APIRouter

from api.deps import ENGINE_LOCK, ResultsDep
from api.schemas import CascadeOut, CascadeStep, HoursLost, num
from api.views import assumption_number
from engine.cascade import cascade_series
from engine.provenance import Badge as EngineBadge

router = APIRouter(tags=["cascade"])


@router.get("/cascade/{asset_id}", response_model=CascadeOut)
def cascade(asset_id: str, res: ResultsDep) -> CascadeOut:
    i = res.index(asset_id)
    st = res.state
    a = st.assumptions
    down0 = np.zeros(st.V, dtype=bool)
    down0[i] = True
    with ENGINE_LOCK:
        series = cascade_series(st, down0)
    step = a.cascade_step_hours
    hours = series.sum(axis=0) * step
    hours_badge = EngineBadge(
        "GRAPH", "cascade: restore_time_hours, dependency tolerances; cascade_step_hours"
    )
    t_badge = EngineBadge("ASSUMPTION", "cascade_step_hours (t = step index x step)")
    return CascadeOut(
        asset_id=asset_id,
        horizon_hours=assumption_number(a.horizon_hours, "horizon_hours"),
        step_hours=assumption_number(step, "cascade_step_hours"),
        steps=[
            CascadeStep(t=num(k * step, t_badge), down=[st.ids[j] for j in np.flatnonzero(row)])
            for k, row in enumerate(series)
        ],
        impact=num(res.risk.impact_single[i], res.b(res.risk.badges["impact_single"])),
        hours_lost=[
            HoursLost(asset_id=st.ids[j], hours=num(hours[j], res.b(hours_badge)))
            for j in np.argsort(-hours, kind="stable")
            if hours[j] > 0
        ],
    )
