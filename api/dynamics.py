"""P5 results the API serves: uncertainty bands and mitigation plans, cached per scenario and
session overrides (P5-3, P5-4, P5-5).

- Uncertainty is computed on demand (about 3 s at demo scale) and keyed by a hash of every input
  (``cache_key``), so sessions whose overrides do not touch it share one band. Bands for the
  served scenarios' defaults are pinned in memory and written to
  ``<cache_dir>/<scenario>/uncertainty.json`` (``make precompute`` in P8; a restart reuses it); a
  failed write is logged, never fatal. Other bands are an LRU. ``/city`` shows a band only when
  one exists; it never triggers the computation (D-508).
- Plans are keyed by a fingerprint of every input. The served scenario's default plan is computed
  at startup and pinned; other scenarios, budgets and sessions are computed on first request and
  kept in a process-wide LRU (D-514). Budgets are rounded down to whole hours, which is exact
  while every action's effort is a whole number of hours (D-509).
Every engine call holds ``ENGINE_LOCK`` (D-404); identical misses compute once (D-412).
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import threading
import time
from collections import OrderedDict
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt

from api.deps import ENGINE_LOCK, ResultStore
from cityrisk.config import load_actions
from engine.planner import PlanResult, plan
from engine.state import CityState
from engine.uncertainty import UncertaintyResult, cache_key, load_cached, save_cached, uncertainty

UNCERTAINTY_FILE = "uncertainty.json"
_PLAN_MEMO: OrderedDict[str, PlanResult] = OrderedDict()  # process-wide; hold ENGINE_LOCK
_PLAN_MEMO_SIZE = 16
log = logging.getLogger("cityrisk.api")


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


def whole_hours_exact() -> bool:
    """True when every action's effort is a whole number of hours, so rounding a budget down to
    whole hours buys exactly the same actions (D-509)."""
    return all(float(a.effort_hours).is_integer() for a in load_actions())


class DynamicsStore:
    def __init__(self, store: ResultStore, cache_dir: Path, cache_size: int) -> None:
        self.store = store
        self.cache_dir = cache_dir
        self.cache_size = cache_size
        # input hash of each served scenario's default state -> scenario name
        self._base_keys = {cache_key(r.state): name for name, r in store.base.items()}
        self._pinned_bands: dict[str, tuple[UncertaintyResult, str]] = {}
        self._bands: OrderedDict[str, tuple[UncertaintyResult, str]] = OrderedDict()
        self._pinned_plans: dict[str, PlanResult] = {}
        self._lock = threading.Lock()

    # ---- startup -------------------------------------------------------------------------------

    def warm(self) -> dict[str, float]:
        """Load valid uncertainty cache files; precompute and pin the default plan. Timings."""
        t = time.perf_counter()
        for key, name in self._base_keys.items():
            self._from_file(key, name)
        load_ms = 1000 * (time.perf_counter() - t)
        t = time.perf_counter()
        fp, result = self._plan(self.store.default, {}, None)
        with self._lock:
            self._pinned_plans[fp] = result
        return {"uncertainty_cache_ms": load_ms, "plan_ms": 1000 * (time.perf_counter() - t)}

    def warm_other_plans(self) -> None:
        """Pin the default plan of every other scenario (D-514 follow-up, P8). Runs in a
        background thread when ``CITYRISK_WARM_ALL=1`` so startup stays fast."""
        for name in self.store.scenarios:
            if name == self.store.default:
                continue
            t = time.perf_counter()
            try:
                fp, result = self._plan(name, {}, None)
            except Exception:  # a failed warm-up must never take the server down
                log.exception("plan warm-up failed scenario=%s", name)
                continue
            with self._lock:
                self._pinned_plans[fp] = result
            log.info("plan warmed scenario=%s ms=%.0f", name, 1000 * (time.perf_counter() - t))

    # ---- uncertainty ---------------------------------------------------------------------------

    def _path(self, scenario: str) -> Path:
        return self.cache_dir / scenario / UNCERTAINTY_FILE

    def _from_file(self, key: str, scenario: str) -> tuple[UncertaintyResult, str] | None:
        path = self._path(scenario)
        found = load_cached(path, key)
        if found is None:
            return None
        stamp = datetime.fromtimestamp(path.stat().st_mtime, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        with self._lock:
            self._pinned_bands[key] = (found, stamp)
        return found, stamp

    def _lookup_band(self, key: str) -> tuple[UncertaintyResult, str] | None:
        with self._lock:
            hit = self._pinned_bands.get(key)
            if hit is None:
                hit = self._bands.get(key)
                if hit is not None:
                    self._bands.move_to_end(key)
            return hit

    def cached_band(
        self, scenario: str, overrides: Mapping[str, Any]
    ) -> tuple[UncertaintyResult, str] | None:
        key = cache_key(self.store.state(scenario, overrides))
        hit = self._lookup_band(key)
        if hit is None and key in self._base_keys:  # pinned band missing: try the file again
            hit = self._from_file(key, self._base_keys[key])
        return hit

    def band(
        self, scenario: str, overrides: Mapping[str, Any]
    ) -> tuple[UncertaintyResult, str, bool]:
        """(result, computed_at, was_cached), computing it if needed."""
        state = self.store.state(scenario, overrides)
        key = cache_key(state)
        hit = self.cached_band(scenario, overrides)
        if hit is not None:
            return hit[0], hit[1], True
        with ENGINE_LOCK:
            hit = self._lookup_band(key)
            if hit is not None:
                return hit[0], hit[1], True
            result = uncertainty(state)
            stamp = _now()
            with self._lock:  # memory first: a failed file write must not lose the result
                if key in self._base_keys:
                    self._pinned_bands[key] = (result, stamp)
                else:
                    self._bands[key] = (result, stamp)
                    while len(self._bands) > self.cache_size:
                        self._bands.popitem(last=False)
        if key in self._base_keys:
            try:
                save_cached(result, self._path(self._base_keys[key]), key)
            except OSError as exc:
                log.warning("uncertainty cache not written (%s); serving from memory", exc)
        return result, stamp, False

    # ---- plan ----------------------------------------------------------------------------------

    def resolve_budget(self, requested: float | None, default: float) -> tuple[float, bool]:
        """(budget used, rounded?): whole hours when that is exact (D-509)."""
        budget = default if requested is None else float(requested)
        if whole_hours_exact() and not budget.is_integer():
            return float(math.floor(budget)), True
        return budget, False

    def _plan(
        self, scenario: str, overrides: Mapping[str, Any], budget_hours: float | None
    ) -> tuple[str, PlanResult]:
        state = self.store.state(scenario, overrides)
        default = state.assumptions.planner.budget_hours
        budget, _ = self.resolve_budget(budget_hours, default)
        engine_budget = None if budget == default else budget  # badge: config value or request
        gateway = self.store.results(scenario, overrides).gateway.G
        fp = plan_fingerprint(state, gateway, budget)
        with self._lock:
            hit = self._pinned_plans.get(fp)
        if hit is not None:
            return fp, hit
        with ENGINE_LOCK:
            hit = _PLAN_MEMO.get(fp)
            if hit is None:
                hit = plan(state, budget_hours=engine_budget, gateway=gateway)
            _PLAN_MEMO[fp] = hit
            _PLAN_MEMO.move_to_end(fp)
            while len(_PLAN_MEMO) > _PLAN_MEMO_SIZE:
                _PLAN_MEMO.popitem(last=False)
        return fp, hit

    def plan(
        self, scenario: str, overrides: Mapping[str, Any], budget_hours: float | None
    ) -> PlanResult:
        return self._plan(scenario, overrides, budget_hours)[1]
