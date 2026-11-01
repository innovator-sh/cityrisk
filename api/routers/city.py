"""GET /api/city: sector counts, city risk, top 5 gateways by G (P4-4)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

from api.deps import OverridesDep, Results, ResultsDep, get_assumptions
from api.schemas import Band, CityOut
from api.views import band_out, city_payload
from engine.timeline import threat_level

router = APIRouter(tags=["city"])


@router.get("/city", response_model=CityOut)
def city(request: Request, res: ResultsDep, overrides: OverridesDep) -> CityOut:
    return city_payload(
        res,
        request.app.state.settings.profile,
        overrides,
        cached_band(request, res, overrides),
        live_threat_level(request, res.scenario),
    )


def live_threat_level(request: Request, scenario: str) -> str:
    """The timeline's level on the served scenario (telemetry describes the real city, not a
    hypothetical scenario); "baseline" elsewhere. Uses this session's threat thresholds (D-525)."""
    if scenario != request.app.state.store.default:
        return "baseline"
    tl = request.app.state.replays.timeline
    ratios = get_assumptions(request).threat_level_ratios
    return threat_level(tl.city_risk / tl.baseline, ratios)


def cached_band(request: Request, res: Results, overrides: dict[str, Any]) -> Band | None:
    """The city P10/P50/P90 if /uncertainty has been computed for this scenario and session."""
    hit = request.app.state.dynamics.cached_band(res.scenario, overrides)
    if hit is None:
        return None
    result, _ = hit
    return band_out(result.city_risk, res.b(result.badges["city_risk"]))
