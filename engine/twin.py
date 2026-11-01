"""Failover twin: an isolated standby that takes over when its asset is compromised (P9-A).

Modelled as a what-if action outside ``config/actions.json`` (defects D-901): the planner and
the research.md 12.1 action set are unchanged. The twin only lowers the asset's restore time to
``twin.failover_restore_hours`` (an ASSUMPTION); it adds no edge, no entry weight and no
vulnerability, so draw shapes are unchanged (D-019) and risk can only fall.
"""

from __future__ import annotations

from cityrisk.config import load_twin
from cityrisk.models import Asset
from engine.provenance import assumption_badge
from engine.state import CityState
from engine.whatif import WhatIfResult, compare_states


def apply_twin(state: CityState, asset_id: str) -> CityState:
    """Copy of ``state`` with ``asset_id`` backed by a failover twin (never raises restore time)."""
    i = state.index[asset_id]  # KeyError for an unknown asset
    hours = load_twin().failover_restore_hours
    new = state.copy()
    asset = new.assets[i]
    if hours < asset.restore_time_hours:
        new.assets[i] = Asset.model_validate({**asset.model_dump(), "restore_time_hours": hours})
    new.refresh()
    return new


def run_twin_whatif(
    state: CityState, asset_id: str, trials: int | None = None, seed: int | None = None
) -> WhatIfResult:
    """City risk before/after giving ``asset_id`` a failover twin, with common random numbers."""
    result = compare_states(state, apply_twin(state, asset_id), [], trials, seed)
    result.badges["twin_restore_hours"] = assumption_badge(
        "config/twin.json: failover_restore_hours"
    )
    return result
