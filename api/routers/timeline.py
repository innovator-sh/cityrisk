"""GET /api/timeline: anomaly-driven threat timeline and KEV markers (P5-2, P5-5)."""

from __future__ import annotations

from fastapi import APIRouter, Request

from api.schemas import KevMarkerOut, ReplayStatusOut, TimelineOut, TimelinePointOut, num
from engine.timeline import TimelinePoint, kev_markers

router = APIRouter(tags=["timeline"])


def point_out(p: TimelinePoint) -> TimelinePointOut:
    b = p.badges
    return TimelinePointOut(
        ts=p.ts,
        asset_id=p.asset_id,
        score=num(p.score, b["score"]),
        lr=num(p.lr, b["lr"]),
        p_before=num(p.p_before, b["p_before"]),
        p_after=num(p.p_after, b["p_after"]),
        city_risk=num(p.city_risk, b["city_risk"]),
        threat_level=p.threat_level,
        attack=bool(p.label),
        source=p.source,
    )


def status_out(run: object) -> ReplayStatusOut:
    return ReplayStatusOut.model_validate(
        {
            k: getattr(run, k)
            for k in ("replay_id", "source", "file", "asset_id", "done", "stopped", "error")
        }
        | {"count": run.produced}  # type: ignore[attr-defined]
    )


@router.get("/timeline", response_model=TimelineOut)
async def get_timeline(request: Request, since_ts: str | None = None) -> TimelineOut:
    """All buffered points, or only those recorded after the point whose ``ts`` is ``since_ts``.

    Async: it runs on the event loop with replay start/stop, so the run list never changes
    under it; the point buffer is copied in one step (D-522)."""
    replays = request.app.state.replays
    tl = replays.timeline
    points = list(tuple(tl.points))
    if since_ts:
        last = max((k for k, p in enumerate(points) if p.ts == since_ts), default=-1)
        points = points[last + 1 :]
    return TimelineOut(
        points=[point_out(p) for p in points],
        kev_markers=[
            KevMarkerOut(cve_id=m.cve_id, asset_id=m.asset_id, date_added=m.date_added)
            for m in kev_markers(tl.state)
        ],
        threat_level=tl.level,
        city_risk=num(tl.city_risk, tl.badges["baseline"]),
        baseline=num(tl.baseline, tl.badges["baseline"]),
        replays=[status_out(r) for r in list(replays.runs.values())],
    )
