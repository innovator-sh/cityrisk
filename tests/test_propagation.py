"""P2-1: array-level propagation checks (research.md §16.1; defects.md D-017).

Built directly from arrays, bypassing likelihood and schemas: the two-parent node needs an M→X edge
that would change mini_city, and E1 needs a parent with P·f = 1, which no schema edge can have.
"""

from __future__ import annotations

import numpy as np
import pytest

from engine.attack_mc import percolate, tree_check_arrays

TRIALS_REPORT = 20000
SEED = 42
MAX_HOPS = 12


def test_two_parent_node() -> None:
    # A (e=1, p=0.9) -f 0.8-> X <-f 0.5- M (e=1, p=0.3); X: e=0, p_local 0.5.
    p_local = np.array([0.9, 0.3, 0.5])
    entry_w = np.array([1.0, 1.0, 0.0])
    src, dst, f = np.array([0, 1]), np.array([2, 2]), np.array([0.8, 0.5])
    p_tree = tree_check_arrays(p_local, entry_w, src, dst, f)
    assert p_tree[2] == pytest.approx(0.381, abs=1e-9)  # 0.5 x (1 - 0.28 x 0.85)
    comp = percolate(p_local, entry_w, src, dst, f, TRIALS_REPORT, SEED, MAX_HOPS)
    assert abs(comp[:, 2].mean() - 0.381) <= 0.015


def test_e1_regression_exploit_sampled_once() -> None:
    # Entry node V (e=1, p_local 0.5) with a parent U that always reaches it (P·f = 1): P(V) = 0.5,
    # not 0.75 (erratum E1: p_local must not be drawn twice).
    p_local = np.array([1.0, 0.5])
    entry_w = np.array([1.0, 1.0])
    src, dst, f = np.array([0]), np.array([1]), np.array([1.0])
    assert tree_check_arrays(p_local, entry_w, src, dst, f)[1] == pytest.approx(0.5, abs=1e-9)
    comp = percolate(p_local, entry_w, src, dst, f, TRIALS_REPORT, SEED, MAX_HOPS)
    se = np.sqrt(0.25 / TRIALS_REPORT)
    assert abs(comp[:, 1].mean() - 0.5) <= 3 * se


def test_percolation_respects_max_hops() -> None:
    # A chain of 4 certain hops with max_hops 2 reaches only the first 3 nodes.
    p_local = np.ones(4)
    entry_w = np.array([1.0, 0.0, 0.0, 0.0])
    src, dst, f = np.array([0, 1, 2]), np.array([1, 2, 3]), np.ones(3)
    comp = percolate(p_local, entry_w, src, dst, f, 100, SEED, 2)
    assert comp[:, :3].all() and not comp[:, 3].any()


def test_cycles_terminate() -> None:
    p_local = np.ones(3)
    entry_w = np.array([1.0, 0.0, 0.0])
    src, dst, f = np.array([0, 1, 2]), np.array([1, 2, 0]), np.ones(3)
    comp = percolate(p_local, entry_w, src, dst, f, 50, SEED, 12)
    assert comp.all()
