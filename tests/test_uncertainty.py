"""P5-3: P10/P50/P90 bands (research.md §10.8; defects.md D-503)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from cityrisk.config import load_assumptions
from engine.state import CityState
from engine.uncertainty import UncertaintyResult, cache_key, load_cached, save_cached, uncertainty

ROOT = Path(__file__).resolve().parents[1]
DRAWS, INNER = 12, 400  # a small configuration keeps the unit tests fast; P50 uses the YAML values


@pytest.fixture(scope="module")
def demo() -> CityState:
    return CityState.from_dir(ROOT / "data" / "city" / "baseline", load_assumptions())


@pytest.fixture(scope="module")
def result(demo: CityState) -> UncertaintyResult:
    return uncertainty(demo, outer_draws=DRAWS, inner_trials=INNER)


def test_uncertainty_order(result: UncertaintyResult) -> None:
    lo, mid, hi = result.city_risk
    assert lo <= mid <= hi and lo < hi
    assert np.all(result.P[0] <= result.P[1]) and np.all(result.P[1] <= result.P[2])
    assert np.all(result.impact[0] <= result.impact[1])
    assert np.all(result.impact[1] <= result.impact[2])


def test_band_brackets_the_point_estimate(demo: CityState, result: UncertaintyResult) -> None:
    from engine.risk import evaluate

    point = evaluate(demo, trials=INNER).city_risk
    lo, _, hi = result.city_risk
    assert lo <= point <= hi


def test_lower_concentration_widens_the_band(demo: CityState, result: UncertaintyResult) -> None:
    wide = uncertainty(demo, outer_draws=DRAWS, inner_trials=INNER, concentration=5.0)
    assert wide.city_risk[2] - wide.city_risk[0] > result.city_risk[2] - result.city_risk[0]


def test_certain_values_stay_certain(demo: CityState, result: UncertaintyResult) -> None:
    """D-503: Beta is undefined at 0 and 1; an asset with no exploit path stays at P = 0."""
    zero = demo.p_local == 0.0
    unreachable = zero & (result.P[2] == 0.0)
    assert zero.any() and unreachable.sum() == zero.sum()


def test_uncertainty_is_deterministic(demo: CityState, result: UncertaintyResult) -> None:
    again = uncertainty(demo, outer_draws=DRAWS, inner_trials=INNER)
    assert again.city_risk == result.city_risk
    assert np.array_equal(again.P, result.P) and np.array_equal(again.impact, result.impact)


def test_uncertainty_leaves_the_state_unchanged(demo: CityState) -> None:
    before = (demo.p_local.copy(), demo.f.copy(), demo.groups.tolerance.copy())  # type: ignore[union-attr]
    uncertainty(demo, outer_draws=3, inner_trials=100)
    assert np.array_equal(demo.p_local, before[0]) and np.array_equal(demo.f, before[1])
    assert np.array_equal(demo.groups.tolerance, before[2])  # type: ignore[union-attr]


def test_badges_cover_every_number(result: UncertaintyResult) -> None:
    from engine.provenance import unbadged_numeric_fields

    assert unbadged_numeric_fields(result) == []
    assert result.badges["city_risk"].kind == "GRAPH"


def test_cache_round_trip_and_invalidation(
    demo: CityState, result: UncertaintyResult, tmp_path: Path
) -> None:
    path = tmp_path / "baseline" / "uncertainty.json"
    key = cache_key(demo, DRAWS, INNER)
    save_cached(result, path, key)
    loaded = load_cached(path, key)
    assert loaded is not None and loaded.city_risk == result.city_risk
    assert np.array_equal(loaded.P, result.P)
    assert load_cached(path, cache_key(demo, DRAWS + 1, INNER)) is None  # other settings
    changed = demo.with_assumptions(demo.assumptions.model_copy(update={"mfa_factor": 0.1}))
    assert load_cached(path, cache_key(changed, DRAWS, INNER)) is None  # other inputs
    assert load_cached(tmp_path / "missing.json", key) is None


def test_malformed_cache_is_ignored(demo: CityState, tmp_path: Path) -> None:
    """D-512: a cache file that is valid JSON but malformed is a miss, never a crash."""
    key = cache_key(demo, DRAWS, INNER)
    path = tmp_path / "uncertainty.json"
    for text in (
        "[1, 2, 3]",
        "{}",
        f'{{"key": "{key}", "city_risk": [1, 2]}}',
        f'{{"key": "{key}", "city_risk": [1, 2, 3], "P": "x"}}',
        "not json",
    ):
        path.write_text(text)
        assert load_cached(path, key) is None, text


def test_draws_are_coupled_across_inputs(demo: CityState) -> None:
    """D-503: one fixed block of uniforms per draw, so changing one asset's p_local leaves every
    other node's and edge's draw exactly as it was (rejection sampling would shift them)."""
    from engine.rng import stream
    from engine.uncertainty import _draw

    changed = demo.copy()
    i = int(np.flatnonzero((demo.p_local > 0) & (demo.p_local < 1))[0])
    changed.p_local = demo.p_local.copy()
    changed.p_local[i] = demo.p_local[i] / 2
    lo, hi = demo.assumptions.uncertainty.backup_jitter
    ra, rb = stream(42, "uncertainty"), stream(42, "uncertainty")
    for _ in range(5):
        a = _draw(demo, ra, 20.0, lo, hi)
        b = _draw(changed, rb, 20.0, lo, hi)
        others = np.arange(demo.V) != i
        assert np.array_equal(a.p_local[others], b.p_local[others])
        assert np.array_equal(a.f, b.f)
        assert np.array_equal(a.groups.tolerance, b.groups.tolerance)  # type: ignore[union-attr]
