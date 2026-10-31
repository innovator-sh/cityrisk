"""Anomaly-driven threat timeline (P5-2; research.md §10.4 "changing threat levels").

Per tick for asset a (research.md §10.4):
- ``lr = engine.lr.lookup(table, model, score)`` (P3 contract binning, D-022; neutral 1.0 when
  the score has no model or its model failed its gate and is absent from the table);
- ``lr_eff = max(lr over the last lr_window_ticks)`` for that asset;
- ``odds(p_local'[a]) = odds(p_local[a]) x lr_eff`` (p_local 0 or 1 stays put);
- P and city risk are recomputed with common random numbers (same seed and draw shapes,
  D-019), so the timeline moves only because the prior moved.
Threat level from ``ratio = city_risk / baseline``: ``baseline`` below
``threat_level_ratios.elevated``, ``elevated`` below ``.high``, else ``high``.

Pure engine: callers pass plain values (the replay adapters live in ``ml/replay.py``, which the
engine may not import, D-029). Every engine call here must hold the API's engine lock.
"""

from __future__ import annotations

import math
from collections import deque
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

from cityrisk.config import ThreatLevelRatios
from engine.attack_mc import MC_KEYS, run
from engine.lr import lookup
from engine.provenance import Badge, assumption_badge, graph_badge
from engine.risk import RISK_KEYS, trial_impacts
from engine.state import CityState

ThreatLevel = Literal["baseline", "elevated", "high"]


@dataclass(frozen=True)
class TimelinePoint:
    ts: str
    asset_id: str
    score: float
    lr: float  # the LR applied: rolling max over lr_window_ticks
    p_before: float  # P of the asset with no anomaly evidence
    p_after: float  # P of the asset under the LR-updated prior
    city_risk: float
    threat_level: ThreatLevel
    label: int
    source: str
    badges: dict[str, Badge] = field(default_factory=dict)


@dataclass(frozen=True)
class KevMarker:
    cve_id: str
    asset_id: str
    date_added: str


def posterior(p: float, lr: float) -> float:
    """``odds' = odds(p) x lr``; 0 and 1 are fixed points (no evidence moves a certainty)."""
    if p <= 0.0 or p >= 1.0 or lr == 1.0:  # exact: neutral evidence leaves p untouched
        return p
    odds = p / (1.0 - p) * lr
    return odds / (1.0 + odds)


def threat_level(ratio: float, thresholds: ThreatLevelRatios) -> ThreatLevel:
    if ratio >= thresholds.high:
        return "high"
    if ratio >= thresholds.elevated:
        return "elevated"
    return "baseline"


def kev_markers(state: CityState) -> list[KevMarker]:
    """KEV additions for the city's CVEs, oldest first (annotations for the threat chart)."""
    marks = {
        (v.cve_id, v.asset_id, v.kev_date_added)
        for vs in state.vulns.values()
        for v in vs
        if v.in_kev and v.kev_date_added
    }
    return [KevMarker(c, a, d) for c, a, d in sorted(marks, key=lambda m: (m[2], m[0], m[1]))]


class ThreatTimeline:
    """Running anomaly evidence on top of one ``CityState`` (the served scenario, defaults)."""

    def __init__(self, state: CityState, lr_table: Mapping[str, Any] | None, capacity: int) -> None:
        self.state = state
        self.table: Mapping[str, Any] = lr_table or {}
        a = state.assumptions
        self.window = a.lr_window_ticks
        self.ratios = a.threat_level_ratios
        mc = run(state)
        self.base_p = mc.P
        self.trials = mc.trials
        self.baseline = float(trial_impacts(state, mc.compromised).mean())
        self.priors: dict[str, float] = {}
        self.recent: dict[str, deque[float]] = {}
        self.points: deque[TimelinePoint] = deque(maxlen=capacity)
        self.level: ThreatLevel = "baseline"
        self.city_risk = self.baseline

    def lr_for(self, model: str | None, score: float) -> float:
        if model is None or model not in self.table:
            return 1.0
        return lookup(self.table, model, score)

    def step(
        self,
        ts: str,
        asset_id: str,
        score: float,
        model: str | None,
        label: int,
        source: str,
        evidence_badge: Badge,
    ) -> TimelinePoint:
        if not math.isfinite(score):  # NaN/inf would land in the top LR bin (D-523)
            raise ValueError(f"non-finite anomaly score {score!r} for {asset_id}")
        i = self.state.index[asset_id]
        window = self.recent.setdefault(asset_id, deque(maxlen=self.window))
        window.append(self.lr_for(model, score))
        lr_eff = max(window)
        self.priors[asset_id] = posterior(float(self.state.p_local[i]), lr_eff)
        mc = self._recompute()
        point = TimelinePoint(
            ts=ts,
            asset_id=asset_id,
            score=score,
            lr=lr_eff,
            p_before=float(self.base_p[i]),
            p_after=float(mc.P[i]),
            city_risk=self.city_risk,
            threat_level=self.level,
            label=label,
            source=source,
            badges={
                "score": evidence_badge,
                "lr": Badge(
                    evidence_badge.kind,
                    f"{evidence_badge.detail}; models/lr_table.json, rolling max over "
                    f"{self.window} ticks (lr_window_ticks)",
                ),
                "p_before": graph_badge(MC_KEYS),
                "p_after": Badge(
                    "GRAPH",
                    "P with p_local updated by odds x LR (research.md 10.4), common random "
                    "numbers; " + ", ".join(sorted(MC_KEYS)),
                ),
                "city_risk": Badge(
                    "GRAPH",
                    "city risk with the anomaly evidence applied; " + ", ".join(sorted(RISK_KEYS)),
                ),
                "label": Badge(evidence_badge.kind, "dataset attack label for this row"),
            },
        )
        self.points.append(point)
        return point

    def _recompute(self) -> Any:
        """City risk and level under every asset's current evidence (common random numbers)."""
        st = self.state.copy()
        for aid, p in self.priors.items():
            st.override_p_local(aid, p)
        mc = run(st)
        self.city_risk = float(trial_impacts(st, mc.compromised).mean())
        self.level = threat_level(self.city_risk / self.baseline, self.ratios)
        return mc

    def clear(self, asset_id: str) -> None:
        """Drop an asset's anomaly evidence (a replay ended or stopped) and recompute from the
        evidence that remains (D-525)."""
        self.priors.pop(asset_id, None)
        self.recent.pop(asset_id, None)
        if self.priors:
            self._recompute()
        else:
            self.level = "baseline"
            self.city_risk = self.baseline

    @property
    def badges(self) -> dict[str, Badge]:
        return {
            "baseline": graph_badge(RISK_KEYS),
            "elevated": assumption_badge("threat_level_ratios.elevated"),
            "high": assumption_badge("threat_level_ratios.high"),
        }
