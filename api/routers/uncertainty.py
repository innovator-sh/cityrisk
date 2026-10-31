"""GET /api/uncertainty: P10/P50/P90 bands, computed on demand and cached (P5-3, P5-5)."""

from __future__ import annotations

from fastapi import APIRouter, Request

from api.deps import OverridesDep, ScenarioParam, annotate, get_store, resolve_scenario
from api.schemas import AssetBand, UncertaintyOut, num
from api.views import band_out

router = APIRouter(tags=["uncertainty"])


@router.get("/uncertainty", response_model=UncertaintyOut)
def get_uncertainty(
    request: Request, overrides: OverridesDep, scenario: ScenarioParam = None
) -> UncertaintyOut:
    store = get_store(request)
    name = resolve_scenario(store, scenario)
    result, computed_at, cached = request.app.state.dynamics.band(name, overrides)
    keys = sorted(overrides)
    b = {k: annotate(v, keys, "session") for k, v in result.badges.items()}
    st = store.state(name, overrides)
    return UncertaintyOut(
        scenario=name,
        city_risk=band_out(result.city_risk, b["city_risk"]),
        assets=[
            AssetBand(
                asset_id=aid,
                P=band_out(result.P[:, i], b["P"]),
                impact=band_out(result.impact[:, i], b["impact"]),
            )
            for i, aid in enumerate(st.ids)
        ],
        outer_draws=num(result.outer_draws, b["outer_draws"]),
        inner_trials=num(result.inner_trials, b["inner_trials"]),
        concentration=num(result.concentration, b["concentration"]),
        seed=result.seed,
        computed_at=computed_at,
        cached=cached,
        assumptions_overridden=keys,
    )
