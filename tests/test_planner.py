"""P5-4: greedy planner vs CVSS-first baseline under a budget (research.md §10.9; D-502, D-504,
D-505)."""

from __future__ import annotations

import os
import time
from pathlib import Path

import numpy as np
import pytest

from cityrisk.config import load_actions, load_assumptions
from engine.planner import PlanResult, candidates, plan
from engine.risk import gateway_values
from engine.state import CityState
from engine.whatif import ActionInstance, run_whatif

ROOT = Path(__file__).resolve().parents[1]
EFFORT = {a.id: a.effort_hours for a in load_actions()}


@pytest.fixture(scope="module")
def demo() -> CityState:
    return CityState.from_dir(ROOT / "data" / "city" / "baseline", load_assumptions())


@pytest.fixture(scope="module")
def result(demo: CityState) -> PlanResult:
    return plan(demo)


def _asset_of(state: CityState, act: ActionInstance) -> str:
    if act.id == "patch_cve":
        return act.target.partition(":")[0]
    if "->" in act.target:
        return act.target.partition("->")[2]
    return act.target


def test_ot_no_patch_rule(demo: CityState, result: PlanResult) -> None:
    window = demo.assumptions.planner.ot_patch_window_max_days
    for step in result.ours + result.baseline:
        if step.action.id == "patch_cve":
            a = demo.assets[demo.index[_asset_of(demo, step.action)]]
            assert a.patchable and a.patch_window_days <= window, step.action
    blocked = {
        (a.asset_id, v.cve_id)
        for a in demo.assets
        if not a.patchable or a.patch_window_days > window
        for v in demo.vulns[a.asset_id]
    }
    refused = {tuple(r.action.target.split(":")) for r in result.ot_refusals}
    assert refused == blocked and blocked
    for r in result.ot_refusals:
        assert r.reason.startswith("OT rule") and r.alternatives  # every one has a way out


def test_greedy_beats_cvss_first(result: PlanResult) -> None:
    ours = result.before - result.ours[-1].city_risk_after
    base = result.before - result.baseline[-1].city_risk_after
    assert ours > base > 0
    assert result.ours[-1].cumulative_hours <= result.budget_hours


def test_plan_steps_equal_full_whatifs(demo: CityState, result: PlanResult) -> None:
    """D-502: the row-subset evaluation is exact: each step equals a full what-if of the
    actions chosen so far, on the original state, with common random numbers."""
    for steps in (result.ours, result.baseline):
        for k in range(1, len(steps) + 1):
            full = run_whatif(demo, [s.action for s in steps[:k]])
            assert steps[k - 1].city_risk_after == pytest.approx(full.after, rel=1e-12, abs=1e-6)
            assert full.before == pytest.approx(result.before, rel=1e-12)


def test_plan_respects_budget(demo: CityState, result: PlanResult) -> None:
    for steps in (result.ours, result.baseline):
        hours = [s.cumulative_hours for s in steps]
        assert hours == sorted(hours) and hours[-1] <= result.budget_hours
        assert all(s.effort_hours == EFFORT[s.action.id] for s in steps)
        assert hours == list(np.cumsum([s.effort_hours for s in steps]))
    assert all(s.delta < 0 for s in result.ours)  # ours never spends hours on nothing
    small = plan(demo, budget_hours=8)
    assert small.ours[-1].cumulative_hours <= 8 and len(small.ours) < len(result.ours)


def test_plan_is_deterministic(demo: CityState, result: PlanResult) -> None:
    again = plan(demo)
    assert [s.action for s in again.ours] == [s.action for s in result.ours]
    assert [s.city_risk_after for s in again.ours] == [s.city_risk_after for s in result.ours]


def test_first_step_is_the_best_ratio(demo: CityState) -> None:
    """Brute force over a small candidate set: the first pick maximises risk removed per hour."""
    small = plan(demo, cap=25)
    pool = candidates(demo, cap=25)
    ratios = {c.action: -run_whatif(demo, [c.action]).delta / c.effort_hours for c in pool}
    best = max(ratios.values())
    assert ratios[small.ours[0].action] == pytest.approx(best, rel=1e-9)


def test_candidates_capped_by_touched_asset_g(demo: CityState) -> None:
    g = gateway_values(demo).G
    cap = demo.assumptions.planner.candidate_cap
    pool = candidates(demo)
    assert 0 < len(pool) <= cap
    keys = [g[demo.index[c.touched]] for c in pool]
    assert keys == sorted(keys, reverse=True)
    for c in pool:
        assert c.touched == _asset_of(demo, c.action) or c.action.id == "backup_upgrade"
        assert c.action.id != "patch_cve" or not c.compensating_for
    refused = {r.action for r in plan(demo, cap=5).ot_refusals}
    assert not refused & {c.action for c in pool}


def test_compensating_alternatives_are_tagged(result: PlanResult) -> None:
    by_action: dict[ActionInstance, set[str]] = {}
    for r in result.ot_refusals:
        for alt in r.alternatives:
            by_action.setdefault(alt, set()).add(r.action.target.split(":")[1])
    for step in result.ours:
        assert set(step.compensating_for) == by_action.get(step.action, set())


def test_curves_start_at_before_and_fall(result: PlanResult) -> None:
    for curve in (result.ours_curve, result.baseline_curve):
        assert curve[0] == (0.0, result.before)
        assert [h for h, _ in curve] == sorted(h for h, _ in curve)
        risks = [r for _, r in curve]
        assert all(b <= a for a, b in zip(risks, risks[1:], strict=False))  # never raises risk


def test_plan_badges(result: PlanResult) -> None:
    from engine.provenance import unbadged_numeric_fields

    assert unbadged_numeric_fields(result) == []


@pytest.mark.skipif(os.environ.get("CITYRISK_SKIP_PERF") == "1", reason="CITYRISK_SKIP_PERF=1")
def test_plan_runtime(demo: CityState) -> None:
    """research.md §10.10: the planner runs in < 20 s on a laptop (demo, cap 200, 40 h)."""
    t = time.perf_counter()
    plan(demo.copy())
    assert time.perf_counter() - t < 20.0


def test_unique_rows_is_exact() -> None:
    """D-502: packed-row dedup gives the same sets as np.unique(axis=0) and rebuilds every row."""
    from engine.risk import unique_rows

    rng = np.random.default_rng(5)
    for shape in [(0, 7), (1, 7), (500, 9), (2000, 90), (300, 8)]:
        sets = rng.random(shape) < 0.3
        sets[: shape[0] // 3] = sets[0] if shape[0] else sets[: shape[0] // 3]  # duplicates
        uniq, inverse = unique_rows(sets)
        assert np.array_equal(uniq[inverse], sets)
        reference = np.unique(sets, axis=0) if shape[0] else sets
        assert len(uniq) == len(reference)
        assert {r.tobytes() for r in uniq} == {r.tobytes() for r in reference}
