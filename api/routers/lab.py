"""GET /api/lab: the recorded lab attack replayed through the LR update (P9-B; defects D-902).

A recording made at dev time by scripts/lab, checked against its sha256 manifest. Replayed, never
live: the route makes no network call. Event likelihood ratios are ASSUMPTIONs
(config/lab_events.yaml).
"""

from __future__ import annotations

from collections import OrderedDict

from fastapi import APIRouter, HTTPException, Request

from api.deps import ENGINE_LOCK, ResultsDep, get_overrides, overrides_key
from api.schemas import LabOut, LabPointOut, num
from engine.lab import LabRecordingError, LabTimeline, lab_timeline, load_recording

router = APIRouter(tags=["lab"])

_MEMO: OrderedDict[tuple[str, str, str], LabTimeline] = OrderedDict()
_MEMO_SIZE = 8  # one entry per (scenario, session override VALUES, recording sha256)


@router.get("/lab", response_model=LabOut)
def lab(request: Request, res: ResultsDep) -> LabOut:
    try:
        rec = load_recording()  # small file; re-checked against its manifest on every call
    except LabRecordingError as exc:
        raise HTTPException(503, str(exc)) from None
    sha = rec.sha256
    # Key on override VALUES, not just names: lr_window_ticks=3 and =9 give different timelines.
    key = (res.scenario, overrides_key(get_overrides(request)), sha)
    with ENGINE_LOCK:
        t = _MEMO.get(key)
        if t is None:
            try:
                t = lab_timeline(res.state, rec)
            except LabRecordingError as exc:
                raise HTTPException(503, str(exc)) from None
            except ValueError as exc:  # an LR outside lr_clip, e.g. after a session narrowed it
                raise HTTPException(422, str(exc)) from None
            except KeyError:
                raise HTTPException(404, "the lab asset is not in this scenario") from None
            _MEMO[key] = t
            while len(_MEMO) > _MEMO_SIZE:
                _MEMO.popitem(last=False)
        else:
            _MEMO.move_to_end(key)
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
                p_entry=num(x.p_entry, b["p_entry"]),
                p=num(x.p, b["p"]),
                city_risk=num(x.city_risk, b["city_risk"]),
            )
            for x in t.points
        ],
        trials=res.risk.trials,
        seed=res.risk.seed,
        assumptions_overridden=list(res.overridden),
    )
