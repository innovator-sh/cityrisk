"""GET /api/paths/{id}?k=3: most likely entry -> asset paths with ATT&CK tags (P4-4)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request

from api.deps import DEFAULT_PATHS_K, ENGINE_LOCK, ResultsDep
from api.schemas import PathsOut
from api.views import path_out
from engine.attack_mc import top_paths

router = APIRouter(tags=["paths"])


@router.get("/paths/{asset_id}", response_model=PathsOut)
def paths(
    asset_id: str,
    request: Request,
    res: ResultsDep,
    k: Annotated[int, Query(ge=1, description="paths to return (max CITYRISK_MAX_PATHS_K)")] = (
        DEFAULT_PATHS_K
    ),
) -> PathsOut:
    res.index(asset_id)
    max_k = request.app.state.settings.max_paths_k
    if k > max_k:
        raise HTTPException(422, f"k must be <= {max_k} (CITYRISK_MAX_PATHS_K)")
    if k == DEFAULT_PATHS_K:
        found = res.paths(asset_id)
    else:
        with ENGINE_LOCK:
            found = top_paths(res.state, asset_id, k)
    return PathsOut(
        asset_id=asset_id,
        count=len(found),
        paths=[path_out(res, p, r + 1) for r, p in enumerate(found)],
    )
