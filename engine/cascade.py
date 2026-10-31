"""Time-stepped dependency cascade over 24 h (P2-5; research.md §10.5, errata E2, D-016, D-208).

For each compromised set (rows of ``down0``), step t = 0, step, ..., horizon - step:
- a compromised node is down while t < restore_time_hours;
- a redundancy group is lost at t when all its providers are down at t;
- a consumer is down while any of its groups has been lost for at least its tolerance
  (``t - lost_since >= tolerance``; tolerance 0 = same step, resolved by the fixed point);
- iterate to a fixed point within each step (handles cycles). A group's timer resets when it
  recovers. hours_lost = step x number of steps a node is down.

Implementation (D-212; exact, checked against the original stepper in
``tests/test_cascade_equivalence.py``):
- group/consumer relations are padded index arrays, so "all providers down" and "any failing
  group" are boolean gathers rather than sparse matrix products;
- event skipping: the down state can only change at a step where a compromised node's restore
  ends or a lost group's tolerance runs out. Between such steps the fixed point is identical,
  so whole intervals are counted at once;
- hours are counted in whole steps and multiplied by the step once;
- sets are processed in chunks to bound memory.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
import numpy.typing as npt

if TYPE_CHECKING:
    from engine.state import CityState

FloatArray = npt.NDArray[np.float64]
IntArray = npt.NDArray[np.int64]
BoolArray = npt.NDArray[np.bool_]
CHUNK = 2048


def _padded_indices(state: CityState) -> tuple[IntArray, IntArray]:
    """providers [G, kmax] (pad = V, an always-down column) and groups-of-consumer [V, mmax]
    (pad = G, a never-failing column)."""
    assert state.groups is not None
    g = state.groups
    n_groups, n_nodes = len(g.group_ids), state.V
    prov = g.providers.tocsr()
    kmax = max(1, int(np.diff(prov.indptr).max(initial=0)))
    prov_idx = np.full((n_groups, kmax), n_nodes, dtype=np.int64)
    for i in range(n_groups):
        cols = prov.indices[prov.indptr[i] : prov.indptr[i + 1]]
        prov_idx[i, : len(cols)] = cols
    per_node: list[list[int]] = [[] for _ in range(n_nodes)]
    for gi, c in enumerate(g.consumer.tolist()):
        per_node[c].append(gi)
    mmax = max(1, max((len(x) for x in per_node), default=1))
    cons_idx = np.full((n_nodes, mmax), n_groups, dtype=np.int64)
    for v, gs in enumerate(per_node):
        cons_idx[v, : len(gs)] = gs
    return prov_idx, cons_idx


def _next_crossing(k: int, since: FloatArray, tol: FloatArray, step: float) -> int:
    """Smallest step k' > k with (k' * step - since) >= tol, for every pending (since, tol) pair,
    using the same float expression as the stepper's timed-out test."""
    base = np.ceil((since + tol) / step).astype(np.int64) - 1
    best = np.full(base.shape, np.iinfo(np.int64).max)
    for d in (2, 1, 0):  # descending, so the smallest satisfying candidate wins
        cand = base + d
        ok = (cand * step - since) >= tol
        best = np.where(ok, cand, best)
    return max(int(best.min()), k + 1)


def _settle(
    comp: BoolArray,
    timed_out: BoolArray,
    prov_idx: IntArray,
    cons_idx: IntArray,
    has_prov: BoolArray,
    ones: BoolArray,
    zeros: BoolArray,
) -> tuple[BoolArray, BoolArray]:
    """Fixed point within one step: (down, lost) from the compromised nodes and timed-out groups."""
    down = comp
    while True:
        lost = np.hstack([down, ones])[:, prov_idx].all(axis=2) & has_prov[None, :]
        failing = lost & timed_out
        dep_down = np.hstack([failing, zeros])[:, cons_idx].any(axis=2)
        new_down = comp | dep_down
        if np.array_equal(new_down, down):
            return down, lost
        down = new_down


def _cascade_chunk(
    down0: BoolArray,
    restore_steps: IntArray,
    prov_idx: IntArray,
    cons_idx: IntArray,
    has_prov: BoolArray,
    tol: FloatArray,
    n_steps: int,
    step: float,
) -> IntArray:
    n_sets, n_nodes = down0.shape
    n_groups = len(tol)
    counts = np.zeros((n_sets, n_nodes), dtype=np.int64)
    since = np.full((n_sets, n_groups), np.inf)
    restore_events = np.unique(restore_steps[down0.any(axis=0) & (restore_steps < n_steps)])
    ones = np.ones((n_sets, 1), dtype=bool)
    zeros = np.zeros((n_sets, 1), dtype=bool)
    k = 0
    while k < n_steps:
        t = k * step
        comp = down0 & (k < restore_steps)[None, :]
        since_eff = np.where(np.isfinite(since), since, t)
        timed_out = (t - since_eff) >= tol[None, :]
        down, lost = _settle(comp, timed_out, prov_idx, cons_idx, has_prov, ones, zeros)
        since = np.where(lost, since_eff, np.inf)
        later = restore_events[restore_events > k]
        k_next = int(later[0]) if later.size else n_steps
        pending = lost & ~timed_out
        if pending.any():
            tol_b = np.broadcast_to(tol[None, :], since.shape)
            k_next = min(k_next, _next_crossing(k, since[pending], tol_b[pending], step))
        k_next = min(max(k_next, k + 1), n_steps)
        counts += down * (k_next - k)
        k = k_next
    return counts


def cascade(state: CityState, down0: BoolArray) -> FloatArray:
    """hours_lost [U, V] for the compromised sets ``down0`` [U, V]."""
    assert state.groups is not None
    g = state.groups
    a = state.assumptions
    step = a.cascade_step_hours
    n_steps = int(round(a.horizon_hours / step))
    ks = np.arange(n_steps) * step
    restore_steps = (ks[None, :] < state.restore_h[:, None]).sum(axis=1).astype(np.int64)
    if len(g.group_ids) == 0 or down0.shape[0] == 0:
        only: FloatArray = (down0 * restore_steps[None, :]).astype(np.float64) * step
        return only
    prov_idx, cons_idx = _padded_indices(state)
    has_prov = g.size > 0
    out = np.empty(down0.shape, dtype=np.float64)
    for start in range(0, down0.shape[0], CHUNK):
        chunk = down0[start : start + CHUNK]
        counts = _cascade_chunk(
            chunk, restore_steps, prov_idx, cons_idx, has_prov, g.tolerance, n_steps, step
        )
        out[start : start + CHUNK] = counts.astype(np.float64) * step
    return out


def cascade_series(state: CityState, down0: BoolArray) -> BoolArray:
    """[steps, V] down state at t = k x step for ONE compromised set ``down0`` [V] (D-401).

    The plain per-step rule (no event skipping), sharing ``_settle`` with ``cascade``;
    ``series.sum(axis=0) x step`` equals ``cascade(state, down0[None])[0]``.
    """
    assert state.groups is not None
    row = np.asarray(down0, dtype=bool)
    if row.shape != (state.V,):
        raise ValueError(f"cascade_series takes one set of shape ({state.V},), got {row.shape}")
    g = state.groups
    a = state.assumptions
    step = a.cascade_step_hours
    n_steps = int(round(a.horizon_hours / step))
    ks = np.arange(n_steps) * step
    restore_steps = (ks[None, :] < state.restore_h[:, None]).sum(axis=1).astype(np.int64)
    out = np.zeros((n_steps, state.V), dtype=bool)
    if len(g.group_ids) == 0:
        for k in range(n_steps):
            out[k] = row & (k < restore_steps)
        return out
    prov_idx, cons_idx = _padded_indices(state)
    has_prov = g.size > 0
    since = np.full((1, len(g.group_ids)), np.inf)
    ones = np.ones((1, 1), dtype=bool)
    zeros = np.zeros((1, 1), dtype=bool)
    for k in range(n_steps):
        t = k * step
        comp = row[None, :] & (k < restore_steps)[None, :]
        since_eff = np.where(np.isfinite(since), since, t)
        timed_out = (t - since_eff) >= g.tolerance[None, :]
        down, lost = _settle(comp, timed_out, prov_idx, cons_idx, has_prov, ones, zeros)
        since = np.where(lost, since_eff, np.inf)
        out[k] = down[0]
    return out
