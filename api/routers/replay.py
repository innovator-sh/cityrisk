"""Replay control and live stream (P5-1, P5-5): start, server-sent events, stop, sources."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from api.replay import AssetBusy
from api.routers.timeline import point_out
from api.schemas import ReplaySourcesOut, ReplayStartIn, ReplayStartOut, ReplayStopIn, ReplayStopOut

router = APIRouter(tags=["replay"])


@router.get("/replay/sources", response_model=ReplaySourcesOut)
def replay_sources(request: Request) -> ReplaySourcesOut:
    replays = request.app.state.replays
    return ReplaySourcesOut(**replays.sources(), targets=replays.targets)


@router.post("/replay/start", response_model=ReplayStartOut)
async def replay_start(body: ReplayStartIn, request: Request) -> ReplayStartOut:
    try:
        run = await request.app.state.replays.start(body.source, body.file, float(body.speed))
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from None
    except AssetBusy as exc:
        raise HTTPException(409, str(exc)) from None
    except RuntimeError as exc:
        raise HTTPException(429, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    return ReplayStartOut(
        replay_id=run.replay_id,
        source=run.source,
        file=run.file,
        asset_id=run.asset_id,
        fallback=run.fallback,
    )


@router.get("/replay/stream")
async def replay_stream(replay_id: str, request: Request) -> StreamingResponse:
    """``text/event-stream``: one ``TimelinePoint`` per message, then ``event: end``."""
    replays = request.app.state.replays
    run = replays.runs.get(replay_id)
    if run is None:
        raise HTTPException(404, f"unknown replay {replay_id[:64]!r}")
    return StreamingResponse(
        replays.events(run, lambda p: point_out(p).model_dump_json()),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/replay/stop", response_model=ReplayStopOut)
async def replay_stop(body: ReplayStopIn, request: Request) -> ReplayStopOut:
    try:
        run = await request.app.state.replays.stop(body.replay_id)
    except KeyError:
        raise HTTPException(404, f"unknown replay {body.replay_id!r}") from None
    return ReplayStopOut(replay_id=run.replay_id, stopped=run.stopped)
