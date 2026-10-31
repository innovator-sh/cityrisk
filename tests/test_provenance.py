"""P2-9: every number the engine returns carries a provenance badge (research.md §0.2)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pytest

from cityrisk.config import load_assumptions
from engine.attack_mc import run, top_paths
from engine.provenance import Badge, feed_badge, model_badge, unbadged_numeric_fields
from engine.risk import evaluate, gateway_values
from engine.state import CityState
from engine.whatif import ActionInstance, run_whatif

ROOT = Path(__file__).resolve().parents[1]
CITY = ROOT / "data" / "city" / "baseline"
ROLES = json.loads((CITY / "narrative.json").read_text())["roles"]
KINDS = {"FEED", "MODEL", "GRAPH", "ASSUMPTION", "SYNTHETIC"}


@pytest.fixture(scope="module")
def demo() -> CityState:
    return CityState.from_dir(CITY, load_assumptions())


def test_no_numeric_field_without_badge(demo: CityState) -> None:
    results = [
        run(demo),
        evaluate(demo),
        gateway_values(demo, assets=[ROLES["vpn_gateway"]]),
        run_whatif(
            demo, [ActionInstance("segment", f"{ROLES['jump_host']}->{ROLES['water_hmi']}")]
        ),
        *top_paths(demo, ROLES["unitronics_plc"]),
        *demo.traces,
    ]
    for r in results:
        assert unbadged_numeric_fields(r) == [], type(r).__name__


def test_badges_are_well_formed(demo: CityState) -> None:
    for t in demo.traces:
        for b in list(t.badges.values()) + [b for c in t.contributions for b in c.badges.values()]:
            assert b.kind in KINDS and b.detail
    epss = next(c for t in demo.traces for c in t.contributions if c.source == "EPSS")
    assert epss.badges["p_v"].kind == "FEED" and "fetched" in epss.badges["p_v"].detail


def test_feed_badge_reads_manifest() -> None:
    assert feed_badge("kev").detail.startswith("kev fetched 20")
    with pytest.raises(KeyError):
        feed_badge("no_such_feed")


def test_model_badge_needs_a_passed_gate(tmp_path: Path) -> None:
    metrics = tmp_path / "metrics.json"
    metrics.write_text(
        json.dumps(
            {
                "hai_if": {
                    "metric": "PR-AUC",
                    "value": 0.42,
                    "split": "test4-5",
                    "gate_passed": True,
                },
                "msu_rf": {
                    "metric": "macro-F1",
                    "value": 0.5,
                    "split": "held-out",
                    "gate_passed": False,
                },
            }
        )
    )
    assert model_badge("hai_if", metrics) == Badge("MODEL", "hai_if: PR-AUC 0.42 on test4-5")
    assert model_badge("msu_rf", metrics) is None
    assert model_badge("cve_xgb", tmp_path / "missing.json") is None


def test_walker_catches_a_missing_badge() -> None:
    @dataclass
    class Bad:
        value: float
        arr: np.ndarray
        badges: dict[str, Badge] = field(default_factory=dict)

    bad = Bad(1.0, np.zeros(3), {"value": Badge("GRAPH", "x")})
    assert unbadged_numeric_fields(bad) == ["arr"]
