"""Time-stepped dependency cascade over 24 h (P2-5; research.md §10.5, errata E2, D-016).

For each compromised set (rows of ``down0``), step t = 0, step, ..., horizon - step:
- a compromised node is down while t < restore_time_hours;
- a redundancy group is lost at t when all its providers are down at t;
- a consumer is down while any of its groups has been lost for at least its tolerance
  (``t - lost_since >= tolerance``; tolerance 0 = same step, resolved by the fixed point);
- iterate to a fixed point within each step (handles cycles). A group's timer resets when it
  recovers. hours_lost = step x number of steps a node is down.
Vectorised across all rows; a Python loop over the time steps.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
import numpy.typing as npt

if TYPE_CHECKING:
    from engine.state import CityState

FloatArray = npt.NDArray[np.float64]
BoolArray = npt.NDArray[np.bool_]


def cascade(state: CityState, down0: BoolArray) -> FloatArray:
    """hours_lost [U, V] for the compromised sets ``down0`` [U, V]."""
    assert state.groups is not None
    g = state.groups
    a = state.assumptions
    step = a.cascade_step_hours
    n_steps = int(round(a.horizon_hours / step))
    n_sets = down0.shape[0]
    hours = np.zeros(down0.shape, dtype=np.float64)
    since = np.full((n_sets, len(g.group_ids)), np.inf)
    prov_t = g.providers.T.tocsr()  # [V, G]
    has_providers = g.size > 0
    for k in range(n_steps):
        t = k * step
        comp = down0 & (t < state.restore_h)[None, :]
        since_eff = np.where(np.isfinite(since), since, t)
        timed_out = (t - since_eff) >= g.tolerance[None, :]
        down = comp
        while True:
            n_down = np.asarray(down.astype(np.float64) @ prov_t)  # [U, G]
            lost = (n_down >= g.size[None, :]) & has_providers[None, :]
            failing = lost & timed_out
            dep_down = np.asarray(failing.astype(np.float64) @ g.consumers) > 0  # [U, V]
            new_down = comp | dep_down
            if np.array_equal(new_down, down):
                break
            down = new_down
        since = np.where(lost, since_eff, np.inf)
        hours += down * step
    return hours
