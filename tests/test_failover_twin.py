"""Failover twin (P9-A; plan.md; defects D-901).

A twin is an isolated standby that takes over when its asset is compromised. It only shortens the
asset's restore time, adds no edge or entry weight, and is a what-if action outside
``config/actions.json`` so the planner and the research.md §12.1 action set are unchanged.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from cityrisk.config import load_actions, load_assumptions, load_twin
from engine.state import CityState
from engine.twin import apply_twin, run_twin_whatif

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "mini_city"
PLC = "PLC-001"


@pytest.fixture(scope="module")
def mini() -> CityState:
    return CityState.from_dir(FIXTURE, load_assumptions(FIXTURE / "assumptions.yaml"))


def test_twin_config_is_positive_and_not_a_planner_action() -> None:
    twin = load_twin()
    assert twin.failover_restore_hours > 0
    assert twin.effort_hours > 0
    assert twin.id not in {a.id for a in load_actions()}  # planner and §12.1 stay untouched


def test_apply_changes_only_that_restore_time(mini: CityState) -> None:
    after = apply_twin(mini, PLC)
    hours = load_twin().failover_restore_hours
    i = mini.index[PLC]
    assert after.restore_h[i] == min(mini.restore_h[i], hours)
    assert np.array_equal(np.delete(after.restore_h, i), np.delete(mini.restore_h, i))
    # the twin is isolated: no new edges, no change to edge factors or entry weights (D-019)
    assert after.edges == mini.edges
    assert np.array_equal(after.f, mini.f)
    assert np.array_equal(after.entry_w, mini.entry_w)
    assert np.array_equal(after.p_local, mini.p_local)
    assert mini.restore_h[i] == 48  # the input state is not mutated


def test_never_raises_restore_time(mini: CityState) -> None:
    quick = apply_twin(mini, PLC)  # restore is now at most the failover time
    again = apply_twin(quick, PLC)
    assert np.array_equal(again.restore_h, quick.restore_h)


def test_whatif_never_raises_risk_and_is_deterministic(mini: CityState) -> None:
    a = run_twin_whatif(mini, PLC)
    b = run_twin_whatif(mini, PLC)
    assert a.delta <= 0.0
    assert a.after < a.before  # the fixture's 48 h restore makes the twin matter
    assert (a.before, a.after, a.delta) == (b.before, b.after, b.delta)
    assert a.refusals == []


def test_whatif_is_zero_when_asset_already_restores_faster(mini: CityState) -> None:
    fast = apply_twin(mini, PLC)
    assert run_twin_whatif(fast, PLC).delta == 0.0


def test_badges_cover_every_number(mini: CityState) -> None:
    r = run_twin_whatif(mini, PLC)
    assert r.badges["twin_restore_hours"].kind == "ASSUMPTION"
    assert r.badges["twin_restore_hours"].detail == "config/twin.json: failover_restore_hours"
    assert {"before", "after", "delta"} <= set(r.badges)


def test_unknown_asset_is_rejected(mini: CityState) -> None:
    with pytest.raises(KeyError):
        apply_twin(mini, "NOPE-999")
