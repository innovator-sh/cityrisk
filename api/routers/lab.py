"""GET /api/lab: the recorded lab attack replayed through the LR update (P9-B; defects D-902).

A recording made at dev time by scripts/lab, checked against its sha256 manifest. Replayed, never
live: the route makes no network call. Event likelihood ratios are ASSUMPTIONs
(config/lab_events.yaml).
"""

from __future__ import annotations

from collections import OrderedDict

from fastapi import APIRouter, HTTPException

from api.deps import ENGINE_LOCK, ResultsDep
from api.schemas import LabOut, LabPointOut, num
from engine.lab import LabRecordingError, LabTimeline, lab_timeline, load_recording

router = APIRouter(tags=["lab"])

_MEMO: OrderedDict[tuple[str, tuple[str, ...]], tuple[str, LabTimeline]] = OrderedDict()
_MEMO_SIZE = 8  # one entry per (scenario, session overrides)


@router.get("/lab", response_model=LabOut)
def lab(res: ResultsDep) -> LabOut:
    key = (res.scenario, res.overridden)
    with ENGINE_LOCK:
        hit = _MEMO.get(key)
        if hit is None:
            try:
                rec = load_recording()
                hit = (rec.sha256, lab_timeline(res.state, rec))
            except LabRecordingError as exc:
                raise HTTPException(503, str(exc)) from None
            except KeyError:
                raise HTTPException(404, "the lab asset is not in this scenario") from None
            _MEMO[key] = hit
            while len(_MEMO) > _MEMO_SIZE:
                _MEMO.popitem(last=False)
        else:
            _MEMO.move_to_end(key)
    sha, t = hit
    b = {k: res.b(v) for k, v in t.badges.items()}
    return LabOut(
        scenario=res.scenario,
        asset_id=t.asset_id,
        source=t.source,
        sha256=sha,
        tick_seconds=num(t.tick_seconds, b["tick_seconds"]),
        points=[
            LabPointOut(
                t_s=num(x.t_s, b["t_s"]),
                event=x.event,
                lr=num(x.lr, b["lr"]),
                p=num(x.p, b["p"]),
                city_risk=num(x.city_risk, b["city_risk"]),
            )
            for x in t.points
        ],
        trials=res.risk.trials,
        seed=res.risk.seed,
        assumptions_overridden=list(res.overridden),
    )
