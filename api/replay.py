"""Replays and the threat timeline the API serves (P5-1, P5-2, P5-5).

One ``ThreatTimeline`` runs on the served scenario's default state. ``POST /replay/start`` opens a
replay (``ml.replay``) and plays it as an asyncio task at ``speed`` x real time: each row goes
through ``ThreatTimeline.step`` in a worker thread under ``ENGINE_LOCK`` (D-404), lands in the
ring buffer behind ``GET /timeline``, and is pushed to every ``GET /replay/stream`` subscriber.
When a replay ends or is stopped, its asset's anomaly evidence is cleared, so the live threat
level falls back to what the remaining evidence supports.
"""

from __future__ import annotations

import asyncio
import json
import logging
import secrets
from collections import deque
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from starlette.concurrency import run_in_threadpool

from api.deps import ENGINE_LOCK
from engine.lr import validate_table
from engine.provenance import METRICS
from engine.timeline import ThreatTimeline, TimelinePoint
from ml.replay import Replay, Source, available, open_replay

log = logging.getLogger("cityrisk.api")
LR_TABLE = METRICS.parent / "lr_table.json"
UNAVAILABLE = METRICS.parent / "UNAVAILABLE"


def load_lr_table() -> dict[str, Any] | None:
    """The drop's LR table, or None when the drop is marked unavailable or absent (D-025)."""
    if UNAVAILABLE.exists() or not LR_TABLE.exists():
        return None
    table: dict[str, Any] = json.loads(LR_TABLE.read_text(encoding="utf-8"))
    validate_table(table)
    return table


class AssetBusy(RuntimeError):
    """Another replay is already feeding evidence for this asset (D-525)."""


@dataclass
class ReplayRun:
    replay_id: str
    source: Source
    file: str
    asset_id: str
    speed: float
    total: int
    capacity: int
    fallback: str | None = None  # why the synthetic stream replaced the requested one (D-524)
    points: deque[TimelinePoint] = field(default_factory=deque)
    produced: int = 0  # points ever produced; ``points`` keeps the last ``capacity`` (D-522)
    done: bool = False
    stopped: bool = False
    error: str | None = None
    changed: asyncio.Condition = field(default_factory=asyncio.Condition)
    task: asyncio.Task[None] | None = None

    def __post_init__(self) -> None:
        self.points = deque(maxlen=self.capacity)


class ReplayManager:
    def __init__(
        self,
        timeline: ThreatTimeline,
        replay_dir: Path,
        targets: dict[str, str],
        lr_table: dict[str, Any] | None,
        seed: int,
        max_active: int,
        capacity: int,
    ) -> None:
        self.timeline = timeline
        self.replay_dir = replay_dir
        self.targets = targets
        self.lr_table = lr_table
        self.seed = seed
        self.max_active = max_active
        self.capacity = capacity
        self.keep_finished = 2 * max_active
        self.runs: dict[str, ReplayRun] = {}

    def sources(self) -> dict[str, list[str]]:
        return {s: available(self.replay_dir, s) for s in ("hai", "msu", "synthetic")}

    def active(self) -> list[ReplayRun]:
        return [r for r in list(self.runs.values()) if not r.done]

    def _prune(self) -> None:
        """Keep every running replay and only the most recent finished ones (D-522)."""
        finished = [rid for rid, r in self.runs.items() if r.done]
        for rid in finished[: max(0, len(finished) - self.keep_finished)]:
            del self.runs[rid]

    def _choose(self, source: Source, file: str | None) -> tuple[Source, str, str | None]:
        """(source, file, fallback reason): the synthetic stream when the drop is unavailable or
        the source has no replay file and none was named (P5-1; D-524)."""
        if source == "synthetic":
            return source, "sine", None
        if self.lr_table is None:
            return (
                "synthetic",
                "sine",
                "the ML drop is unavailable (models/UNAVAILABLE or no table)",
            )
        files = available(self.replay_dir, source)
        if file:
            return source, file, None  # an explicitly named file must exist (404 otherwise)
        if not files:
            return "synthetic", "sine", f"no {source} replay files here (run make replay-data)"
        return source, files[0], None

    async def start(self, source: Source, file: str | None, speed: float) -> ReplayRun:
        """Open and start a replay; raises FileNotFoundError, ValueError or RuntimeError."""
        self._prune()
        if len(self.active()) >= self.max_active:
            raise RuntimeError(f"at most {self.max_active} replays at once (CITYRISK_MAX_REPLAYS)")
        chosen, name, fallback = self._choose(source, file)
        target_source = source if source != "synthetic" else "hai"
        replay = open_replay(
            self.replay_dir, chosen, name, self.targets, self.lr_table, self.seed, target_source
        )
        if any(r.asset_id == replay.asset_id for r in self.active()):
            raise AssetBusy(f"a replay is already running on {replay.asset_id}; stop it first")
        run = ReplayRun(
            replay_id=secrets.token_urlsafe(9),
            source=chosen,
            file=name,
            asset_id=replay.asset_id,
            speed=speed,
            total=len(replay),
            capacity=self.capacity,
            fallback=fallback,
        )
        self.runs[run.replay_id] = run
        run.task = asyncio.create_task(self._play(run, replay))
        return run

    def _step(
        self, run: ReplayRun, ts: str, score: float, model: str | None, label: int, replay: Replay
    ) -> TimelinePoint | None:
        with ENGINE_LOCK:
            if run.stopped:  # stopped while this step waited for the lock: add nothing (D-522)
                return None
            return self.timeline.step(
                ts, run.asset_id, score, model, label, run.source, replay.badge()
            )

    def _clear(self, asset_id: str) -> None:
        with ENGINE_LOCK:
            self.timeline.clear(asset_id)

    async def _play(self, run: ReplayRun, replay: Replay) -> None:
        delay = replay.interval_s / run.speed
        try:
            for rec in replay.records():
                if run.stopped:
                    break
                point = await run_in_threadpool(
                    self._step, run, rec.ts, rec.score, rec.model, rec.label, replay
                )
                if point is None:
                    break
                async with run.changed:
                    run.points.append(point)
                    run.produced += 1
                    run.changed.notify_all()
                await asyncio.sleep(delay)
        except asyncio.CancelledError:
            run.stopped = True
            raise
        except Exception as exc:  # a bad file must end its own replay, not the server
            run.error = str(exc)
            log.warning("replay %s failed: %s", run.replay_id, exc)
        finally:
            run.stopped = True
            # In a worker thread, shielded: the event loop never waits for the engine lock and a
            # cancellation cannot skip the cleanup (D-522).
            await asyncio.shield(run_in_threadpool(self._clear, run.asset_id))
            run.done = True
            async with run.changed:
                run.changed.notify_all()

    async def stop(self, replay_id: str) -> ReplayRun:
        run = self.runs[replay_id]  # KeyError for an unknown id
        if not run.done:
            run.stopped = True
            if run.task is not None and not run.task.done():
                run.task.cancel()
        return run

    async def events(self, run: ReplayRun, encode: Any) -> AsyncIterator[str]:
        """SSE frames: the buffered points, then each new one; ``event: end`` when the run ends.

        A subscriber that connects late gets what is still buffered (the last ``capacity``)."""
        sent = 0
        while True:
            async with run.changed:
                while sent >= run.produced and not run.done:
                    await run.changed.wait()
                buffered = list(run.points)
                first = run.produced - len(buffered)  # absolute index of buffered[0]
                fresh = buffered[max(0, sent - first) :]
                sent = run.produced
                finished = run.done
            for point in fresh:
                yield f"data: {encode(point)}\n\n"
            if finished:
                end = {"replay_id": run.replay_id, "count": run.produced, "error": run.error}
                yield f"event: end\ndata: {json.dumps(end)}\n\n"
                return

    async def shutdown(self) -> None:
        for run in self.active():
            run.stopped = True
            if run.task is not None:
                run.task.cancel()
        for run in list(self.runs.values()):
            if run.task is not None:
                try:
                    await run.task
                except (asyncio.CancelledError, Exception):  # noqa: BLE001 - shutting down
                    pass
