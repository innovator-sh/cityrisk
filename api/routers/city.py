"""GET /api/city: sector counts, city risk, top 5 gateways by G (P4-4)."""

from __future__ import annotations

from fastapi import APIRouter, Request

from api.deps import OverridesDep, ResultsDep
from api.schemas import CityOut
from api.views import city_payload

router = APIRouter(tags=["city"])


@router.get("/city", response_model=CityOut)
def city(request: Request, res: ResultsDep, overrides: OverridesDep) -> CityOut:
    return city_payload(res, request.app.state.settings.profile, overrides)
