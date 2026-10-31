"""P5 results the API serves: uncertainty bands and mitigation plans, cached per scenario and
session overrides (P5-3, P5-4, P5-5).

- Uncertainty is computed on demand (about 3 s at demo scale) and kept in memory. For the
  defaults it is also written to ``<cache_dir>/<scenario>/uncertainty.json``, keyed by a hash of
  every input, so ``make precompute`` (P8) can build it ahead of the demo and a restart reuses it.
  ``/city`` shows the band only when one has been computed; it never triggers the computation.
- The plan for the served scenario's default budget is computed at startup (about 6 s). Other
  scenarios, budgets and override sets are computed on first request and kept in an LRU.
Every engine call holds ``ENGINE_LOCK`` (D-404); identical misses compute once (D-412).
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
from collections import OrderedDict
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt

from api.deps import ENGINE_LOCK, ResultStore, overrides_key
from cityrisk.config import load_actions
from engine.planner import PlanResult, plan
from engine.state import CityState
from engine.uncertainty import UncertaintyResult, cache_key, load_cached, save_cached, uncertainty

UNCERTAINTY_FILE = "uncertainty.json"
_PLAN_MEMO: OrderedDict[str, PlanResult] = OrderedDict()  # process-wide; hold ENGINE_LOCK
_PLAN_MEMO_SIZE = 8


def plan_fingerprint(
    state: CityState, gateway: npt.NDArray[np.float64], budget: float | None
) -> str:
    """Hash of every input a plan depends on: all records, assumptions, pinned overrides,
    actions.json, G and the budget. Identical inputs give the identical plan (deterministic)."""
    h = hashlib.sha256()
    for records in (
        state.assets,
        [v for vs in state.vulns.values() for v in vs],
        state.edges,
        state.deps,
        load_actions(),
    ):
        h.update(json.dumps([r.model_dump(mode="json") for r in records]).encode())
    h.update(state.assumptions.model_dump_json().encode())
    h.update(
        json.dumps(
            [
                sorted(state.p_override.items()),
                sorted(state.f_override.items()),
                state.seed,
                state.mc_trials,
                budget,
            ]
        ).encode()
    )
    h.update(np.ascontiguousarray(gateway).tobytes())
    return h.hexdigest()


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class DynamicsStore:
    def __init__(self, store: ResultStore, cache_dir: Path, cache_size: int) -> None:
        self.store = store
        self.cache_dir = cache_dir
        self.cache_size = cache_size
        self._bands: OrderedDict[tuple[str, str], tuple[UncertaintyResult, str]] = OrderedDict()
        self._plans: OrderedDict[tuple[str, str, float], PlanResult] = OrderedDict()
        self._lock = threading.Lock()

    # ---- startup -------------------------------------------------------------------------------

    def warm(self) -> dict[str, float]:
        """Load any valid uncertainty cache files; precompute the default plan. Returns timings."""
        t = time.perf_counter()
        for name in self.store.base:
            path = self.cache_dir / name / UNCERTAINTY_FILE
            state = self.store.base[name].state
            found = load_cached(path, cache_key(state))
            if found is not None:
                stamp = datetime.fromtimestamp(path.stat().st_mtime, UTC)
                self._bands[(name, "[]")] = (found, stamp.strftime("%Y-%m-%dT%H:%M:%SZ"))
        load_ms = 1000 * (time.perf_counter() - t)
        t = time.perf_counter()
        self.plan(self.store.default, {}, None)
        return {"uncertainty_cache_ms": load_ms, "plan_ms": 1000 * (time.perf_counter() - t)}

    # ---- uncertainty ---------------------------------------------------------------------------

    def cached_band(
        self, scenario: str, overrides: Mapping[str, Any]
    ) -> tuple[UncertaintyResult, str] | None:
        with self._lock:
            return self._bands.get((scenario, overrides_key(overrides)))

    def band(
        self, scenario: str, overrides: Mapping[str, Any]
    ) -> tuple[UncertaintyResult, str, bool]:
        """(result, computed_at, was_cached), computing it if needed."""
        key = (scenario, overrides_key(overrides))
        hit = self.cached_band(scenario, overrides)
        if hit is not None:
            return hit[0], hit[1], True
        state = self.store.state(scenario, overrides)
        with ENGINE_LOCK:
            hit = self.cached_band(scenario, overrides)
            if hit is not None:
                return hit[0], hit[1], True
            result = uncertainty(state)
            stamp = _now()
            if not overrides:
                save_cached(result, self.cache_dir / scenario / UNCERTAINTY_FILE, cache_key(state))
            with self._lock:
                self._bands[key] = (result, stamp)
                while len(self._bands) > self.cache_size + len(self.store.base):
                    self._bands.popitem(last=False)
        return result, stamp, False

    # ---- plan ----------------------------------------------------------------------------------

    def plan(
        self, scenario: str, overrides: Mapping[str, Any], budget_hours: float | None
    ) -> PlanResult:
        state = self.store.state(scenario, overrides)
        budget = state.assumptions.planner.budget_hours if budget_hours is None else budget_hours
        key = (scenario, overrides_key(overrides), float(budget))
        with self._lock:
            hit = self._plans.get(key)
            if hit is not None:
                self._plans.move_to_end(key)
                return hit
        gateway = self.store.results(scenario, overrides).gateway.G
        with ENGINE_LOCK:
            with self._lock:
                hit = self._plans.get(key)
            if hit is not None:
                return hit
            memo_key = plan_fingerprint(state, gateway, budget_hours)
            result = _PLAN_MEMO.get(memo_key) or plan(
                state, budget_hours=budget_hours, gateway=gateway
            )
            _PLAN_MEMO[memo_key] = result
            _PLAN_MEMO.move_to_end(memo_key)
            while len(_PLAN_MEMO) > _PLAN_MEMO_SIZE:
                _PLAN_MEMO.popitem(last=False)
            with self._lock:
                self._plans[key] = result
                while len(self._plans) > self.cache_size:
                    self._plans.popitem(last=False)
        return result
