"""Lab attack replay: an LR timeline for one asset (P9-B; research.md 10.4; defects D-902).

A recording (data/lab/lab_attack.json, made by scripts/lab) lists victim-side events per lab tick.
Each tick takes the largest event likelihood ratio (config/lab_events.yaml, an ASSUMPTION table,
not a learned model), then the rolling max over ``lr_window_ticks`` (10.4). The asset's prior
becomes ``odds' = odds(p_local) x LR`` and city risk is recomputed with common random numbers by
the same engine call as everywhere else. Replayed, never live; pure Python, no network.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

from cityrisk.config import LabConfig, load_lab
from engine.provenance import Badge, assumption_badge, graph_badge, synthetic_badge
from engine.risk import RISK_KEYS, evaluate
from engine.state import CityState

LAB_DIR = Path(__file__).resolve().parents[1] / "data" / "lab"


class LabRecordingError(ValueError):
    """The recording is missing, malformed or does not match its manifest."""


@dataclass(frozen=True)
class LabEvent:
    tick: int
    event: str


@dataclass(frozen=True)
class LabRecording:
    source: str
    events: tuple[LabEvent, ...]
    sha256: str


@dataclass(frozen=True)
class LabPoint:
    tick: int
    t_s: float  # lab clock seconds (tick x tick_seconds)
    event: str | None  # the event that set this tick's LR; None when the tick had none
    lr: float  # rolling-max likelihood ratio in force at this tick
    p_entry: float  # the device's own exploit chance after the LR update (p_local, odds x LR)
    p: float  # P(a) = p_local x Reach(a) from the Monte Carlo: what the rest of the dashboard shows
    city_risk: float


@dataclass
class LabTimeline:
    asset_id: str
    tick_seconds: float
    source: str
    points: list[LabPoint]
    badges: dict[str, Badge] = field(default_factory=dict)


def load_recording(directory: Path = LAB_DIR) -> LabRecording:
    """Load ``lab_attack.json`` and refuse it unless its sha256 matches ``manifest.json``."""
    try:
        text = (directory / "lab_attack.json").read_text(encoding="utf-8")
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        doc = json.loads(text)
    except (OSError, json.JSONDecodeError) as exc:
        raise LabRecordingError(f"cannot read the lab recording in {directory}: {exc}") from None
    sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
    if sha != manifest.get("sha256"):
        raise LabRecordingError(f"lab_attack.json sha256 {sha} does not match the manifest")
    events = tuple(LabEvent(int(e["tick"]), str(e["event"])) for e in doc["events"])
    if any(b.tick < a.tick for a, b in zip(events, events[1:], strict=False)):
        raise LabRecordingError("lab events are not in tick order")
    return LabRecording(str(doc["source"]), events, sha)


def lab_timeline(state: CityState, rec: LabRecording, cfg: LabConfig | None = None) -> LabTimeline:
    """Per-tick p_entry, p and city risk for ``cfg.asset_id`` as the recorded attack unfolds.

    Runs to ``window`` ticks past the last event so the rolling max can forget it. ``state`` is
    not changed: each distinct p is evaluated on a copy.
    """
    cfg = cfg or load_lab()
    i = state.index[cfg.asset_id]  # KeyError for an unknown asset
    a = state.assumptions
    lo, hi = a.lr_clip
    window = a.lr_window_ticks
    unknown = {e.event for e in rec.events} - set(cfg.events)
    if unknown:
        raise LabRecordingError(f"no likelihood ratio configured for {sorted(unknown)}")
    bad = {k: v for k, v in cfg.events.items() if not lo <= v <= hi}
    if bad:
        raise ValueError(f"lab event LRs {bad} fall outside lr_clip [{lo}, {hi}]")

    last = max((e.tick for e in rec.events), default=0)
    per_tick: dict[int, list[str]] = {}
    for e in rec.events:
        per_tick.setdefault(e.tick, []).append(e.event)
    tick_lr = [
        max((cfg.events[x] for x in per_tick.get(k, [])), default=1.0)
        for k in range(last + window + 1)
    ]

    prior = float(state.p_local[i])
    cache: dict[float, tuple[float, float]] = {}

    def risk_at(p_entry: float) -> tuple[float, float]:
        """(P(a), city risk) from one Monte Carlo evaluation per distinct p_entry."""
        if p_entry not in cache:
            copy = state.copy()
            copy.override_p_local(cfg.asset_id, p_entry)
            r = evaluate(copy)
            cache[p_entry] = (float(r.P[i]), r.city_risk)
        return cache[p_entry]

    points: list[LabPoint] = []
    for k, _ in enumerate(tick_lr):
        lr = min(max(max(tick_lr[max(0, k - window + 1) : k + 1]), lo), hi)
        if 0.0 < prior < 1.0:
            odds = prior / (1.0 - prior) * lr
            p_entry = odds / (1.0 + odds)
        else:
            p_entry = prior  # certain or impossible stays so
        names = per_tick.get(k, [])
        top = max(names, key=lambda n: cfg.events[n]) if names else None
        p, risk = risk_at(p_entry)
        points.append(LabPoint(k, k * cfg.tick_seconds, top, lr, p_entry, p, risk))

    badges = {
        "t_s": synthetic_badge("lab clock; recorded attack, replayed"),
        "tick_seconds": assumption_badge("config/lab_events.yaml: tick_seconds"),
        "lr": assumption_badge("config/lab_events.yaml: events (rolling max over lr_window_ticks)"),
        "p_entry": Badge(
            "GRAPH",
            "p_local x LR odds update (device's own exploit chance); lr_window_ticks, lr_clip",
        ),
        "p": Badge(
            "GRAPH", "P(a) = p_local x Reach, Monte Carlo; same quantity as the asset sheet"
        ),
        "city_risk": graph_badge(RISK_KEYS),
    }
    return LabTimeline(cfg.asset_id, cfg.tick_seconds, rec.source, points, badges)
