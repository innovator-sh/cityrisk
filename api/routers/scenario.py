"""GET /api/scenario/{name}: the /city payload for a prebuilt scenario directory (P4-4; D-012)."""

from __future__ import annotations

from fastapi import APIRouter, Request

from api.deps import OverridesDep, get_store, resolve_scenario
from api.routers.city import cached_band, live_threat_level
from api.schemas import CityOut
from api.views import city_payload

router = APIRouter(tags=["scenario"])


@router.get("/scenario/{name}", response_model=CityOut)
def scenario(name: str, request: Request, overrides: OverridesDep) -> CityOut:
    store = get_store(request)
    res = store.results(resolve_scenario(store, name), overrides)
    return city_payload(
        res,
        request.app.state.settings.profile,
        overrides,
        cached_band(request, res, overrides),
        live_threat_level(request, res.scenario),
    )
