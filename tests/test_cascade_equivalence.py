"""The optimised cascade (gathers + event skipping, D-212) equals the original stepper."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from _cascade_reference import cascade_reference

from cityrisk.config import load_assumptions
from cityrisk.models import Asset, Dependency
from engine import cascade as cascade_mod
from engine.attack_mc import run
from engine.cascade import cascade
from engine.state import CityState

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = json.loads((ROOT / "schemas" / "examples" / "asset.example.json").read_text())
RESTORES = [0.5, 1.0, 2.25, 3.7, 6.0, 12.0, 30.0]
TOLERANCES = [0.0, 0.0, 0.25, 1.0, 2.5, 3.3, 8.0, 24.0]


def _random_state(seed: int, n_nodes: int, n_groups: int, step: float = 0.25) -> CityState:
    rng = np.random.default_rng(seed)
    assets = [
        Asset.model_validate({**TEMPLATE, "asset_id": f"WTR-{i:03d}",
                              "restore_time_hours": float(rng.choice(RESTORES))})
        for i in range(n_nodes)
    ]
    deps = []
    for gi in range(n_groups):
        consumer = int(rng.integers(n_nodes))
        others = [i for i in range(n_nodes) if i != consumer]
        k = int(rng.integers(1, 4))
        providers = rng.choice(others, size=min(k, len(others)), replace=False)
        tol = float(rng.choice(TOLERANCES))
        for p in providers:
            deps.append(Dependency.model_validate({
                "src": f"WTR-{int(p):03d}", "dst": f"WTR-{consumer:03d}", "dep_type": "power",
                "redundancy_group": f"g{gi}", "tolerance_hours": tol}))
    a = load_assumptions()
    if step != a.cascade_step_hours:
        a = a.model_copy(update={"cascade_step_hours": step})
    return CityState.from_records(assets, [], [], deps, a)


@pytest.mark.parametrize("seed", range(100))
def test_matches_reference_on_random_graphs(seed: int) -> None:
    rng = np.random.default_rng(1000 + seed)
    n_nodes = int(rng.integers(3, 40))
    st = _random_state(seed, n_nodes, int(rng.integers(1, 3 * n_nodes)))
    down0 = rng.random((int(rng.integers(1, 60)), n_nodes)) < rng.uniform(0.05, 0.5)
    assert np.array_equal(cascade(st, down0), cascade_reference(st, down0))


def test_matches_reference_on_demo_sets() -> None:
    st = CityState.from_dir(ROOT / "data" / "city" / "baseline", load_assumptions())
    sets = np.unique(run(st).compromised, axis=0)
    assert np.array_equal(cascade(st, sets), cascade_reference(st, sets))


def test_matches_reference_across_chunks(monkeypatch: pytest.MonkeyPatch) -> None:
    st = _random_state(7, 30, 70)
    down0 = np.random.default_rng(7).random((50, 30)) < 0.3
    monkeypatch.setattr(cascade_mod, "CHUNK", 7)
    assert np.array_equal(cascade(st, down0), cascade_reference(st, down0))


def test_non_binary_step_matches_to_rounding() -> None:
    st = _random_state(11, 25, 60, step=0.1)
    down0 = np.random.default_rng(11).random((40, 25)) < 0.3
    np.testing.assert_allclose(cascade(st, down0), cascade_reference(st, down0), atol=1e-9)


def test_no_dependencies_is_restore_time_only() -> None:
    st = _random_state(3, 10, 0)
    down0 = np.eye(10, dtype=bool)
    assert np.array_equal(cascade(st, down0), cascade_reference(st, down0))
