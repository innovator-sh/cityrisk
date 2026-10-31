"""The original phase-2 cascade stepper (commit 4ef8316), kept verbatim as the reference that the
optimised engine/cascade.py must reproduce exactly (D-212). Not used by the product."""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
import numpy.typing as npt

if TYPE_CHECKING:
    from engine.state import CityState


def cascade_reference(state: CityState, down0: npt.NDArray[np.bool_]) -> npt.NDArray[np.float64]:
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
