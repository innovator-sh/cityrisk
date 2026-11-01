"""Process-wide engine results, the session override store, and FastAPI dependencies (P4).

- ``ResultStore`` holds one ``CityState`` and its precomputed results per scenario, built at
  startup (P2 handoff: one process-wide state per scenario). Results under a session's assumption
  overrides are computed on first use and kept in a small LRU.
- ``SessionStore`` maps a cookie to that session's overrides (``PUT /assumptions``); it never
  touches ``config/assumptions.yaml``.
- ``ENGINE_LOCK`` serialises every engine call: the engine's memo caches are not thread-safe and
  FastAPI runs sync routes in a thread pool (defects.md D-404).
"""

from __future__ import annotations

import json
import logging
import secrets
import threading
import time
from collections import OrderedDict
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Any

import numpy as np
import numpy.typing as npt
from fastapi import Depends, HTTPException, Query, Request

from api.overrides import apply_overrides
from api.schemas import Badge
from cityrisk.config import Assumptions, load_profile, load_scenarios
from engine.attack_mc import AttackPath, top_paths
from engine.likelihood import Confidence, confidence
from engine.provenance import Badge as EngineBadge
from engine.risk import (
    GatewayResult,
    RiskResult,
    evaluate,
    gateway_deciles,
    gateway_values,
    urgency_bands,
)
from engine.state import CityState

log = logging.getLogger("cityrisk.api")

ENGINE_LOCK = threading.RLock()
SESSION_COOKIE = "cityrisk_session"
DEFAULT_PATHS_K = 3  # research.md §13: /paths/{id}?k=3


class ScenarioNotFound(KeyError):
    pass


@dataclass(frozen=True)
class Results:
    """Everything the read routes serve for one (scenario, assumptions) pair."""

    scenario: str
    state: CityState
    risk: RiskResult
    gateway: GatewayResult
    urgency: list[str]
    deciles: npt.NDArray[np.float64]
    confidence: list[Confidence]
    timings_ms: dict[str, float]
    overridden: tuple[str, ...] = ()  # session assumption overrides behind these numbers
    _paths: dict[str, list[AttackPath]] = field(default_factory=dict)  # top DEFAULT_PATHS_K
    _explain: dict[str, Any] = field(default_factory=dict)  # facts and brief per asset (P7)

    def index(self, asset_id: str) -> int:
        try:
            return self.state.index[asset_id]
        except KeyError:
            raise HTTPException(404, f"unknown asset {asset_id!r}") from None

    def paths(self, asset_id: str) -> list[AttackPath]:
        """Top paths to ``asset_id``: precomputed for the served scenarios, else on first use."""
        found = self._paths.get(asset_id)
        if found is None:
            with ENGINE_LOCK:
                found = self._paths.get(asset_id)
                if found is None:
                    found = top_paths(self.state, asset_id, DEFAULT_PATHS_K)
                    self._paths[asset_id] = found
        return found

    def b(self, eb: EngineBadge) -> Badge:
        return annotate(eb, self.overridden, "session")


def annotate(eb: EngineBadge, overridden: tuple[str, ...] | list[str], who: str) -> Badge:
    """An engine badge, saying which assumption overrides the number was computed under (D-415).

    GRAPH numbers list every override; an ASSUMPTION number is marked when its own key is one.
    """
    detail = eb.detail
    if overridden and eb.kind == "GRAPH":
        detail += f"; {who} overrides: {', '.join(sorted(overridden))}"
    elif eb.kind == "ASSUMPTION" and eb.detail in overridden:
        detail += f" ({who} override)"
    return Badge(kind=eb.kind, detail=detail)


def compute_results(
    scenario: str, state: CityState, overridden: tuple[str, ...] = (), all_paths: bool = True
) -> Results:
    """Run the P2 engine on ``state``: MC + cascade (evaluate), exact G, bands, and attack paths
    for every asset when ``all_paths`` (startup; under session overrides they are lazy, D-412)."""
    timings: dict[str, float] = {}
    with ENGINE_LOCK:
        t = time.perf_counter()
        risk = evaluate(state)
        timings["mc_cascade_ms"] = 1000 * (time.perf_counter() - t)
        t = time.perf_counter()
        gateway = gateway_values(state, risk.trials, risk.seed)
        timings["gateway_ms"] = 1000 * (time.perf_counter() - t)
        t = time.perf_counter()
        paths = (
            {aid: top_paths(state, aid, DEFAULT_PATHS_K) for aid in state.ids} if all_paths else {}
        )
        timings["paths_ms"] = 1000 * (time.perf_counter() - t)
        conf = [
            confidence(a, state.vulns[a.asset_id], state.traces[i])
            for i, a in enumerate(state.assets)
        ]
    return Results(
        scenario=scenario,
        state=state,
        risk=risk,
        gateway=gateway,
        urgency=urgency_bands(gateway.G, state.assumptions),
        deciles=gateway_deciles(gateway.G),
        confidence=conf,
        timings_ms=timings,
        overridden=overridden,
        _paths=paths,
    )


def overrides_key(overrides: Mapping[str, Any]) -> str:
    return json.dumps(sorted(overrides.items()))


class ResultStore:
    def __init__(
        self, data_dir: Path, assumptions: Assumptions, default: str, cache_size: int
    ) -> None:
        self.data_dir = data_dir
        self.assumptions = assumptions
        self.default = default
        self.cache_size = cache_size
        self.scenarios = self._available()
        if default not in self.scenarios:
            raise RuntimeError(
                f"scenario {default!r} has no city directory under {data_dir}; "
                f"build it with `make seed SCENARIO={default}`"
            )
        self.base: dict[str, Results] = {}
        self._cache: OrderedDict[tuple[str, str], Results] = OrderedDict()
        self._states: OrderedDict[tuple[str, str], CityState] = OrderedDict()
        self._lock = threading.Lock()

    def _available(self) -> list[str]:
        names = ["baseline", *load_scenarios()]
        return [n for n in names if (self.data_dir / n / "assets.json").exists()]

    def load_all(self) -> dict[str, dict[str, float]]:
        """Build every scenario's state and results; returns per-scenario timings."""
        expected = load_profile(self.assumptions.profile).assets
        timings: dict[str, dict[str, float]] = {}
        for name in self.scenarios:
            t = time.perf_counter()
            state = CityState.from_dir(self.data_dir / name, self.assumptions)
            if state.V != expected:
                raise RuntimeError(
                    f"{self.data_dir / name} has {state.V} assets but profile "
                    f"{self.assumptions.profile!r} expects {expected}; build it with "
                    f"`make seed PROFILE={self.assumptions.profile} SCENARIO={name}`"
                )
            load_ms = 1000 * (time.perf_counter() - t)
            res = compute_results(name, state)
            self.base[name] = res
            timings[name] = {"load_ms": load_ms, **res.timings_ms}
        return timings

    def _check(self, scenario: str) -> None:
        if scenario not in self.base:
            raise ScenarioNotFound(scenario)

    def state(self, scenario: str, overrides: Mapping[str, Any]) -> CityState:
        """The scenario's state under ``overrides`` (no G or paths computed)."""
        self._check(scenario)
        if not overrides:
            return self.base[scenario].state
        key = (scenario, overrides_key(overrides))
        with self._lock:
            hit = self._states.get(key)
            if hit is not None:
                self._states.move_to_end(key)
                return hit
        assumptions = apply_overrides(self.assumptions, overrides)
        with ENGINE_LOCK:
            st = self.base[scenario].state.with_assumptions(assumptions)
        with self._lock:
            self._states[key] = st
            while len(self._states) > self.cache_size:
                self._states.popitem(last=False)
        return st

    def results(self, scenario: str, overrides: Mapping[str, Any]) -> Results:
        self._check(scenario)
        if not overrides:
            return self.base[scenario]
        key = (scenario, overrides_key(overrides))
        hit = self._lookup(key)
        if hit is not None:
            return hit
        with ENGINE_LOCK:  # re-check under the lock: identical misses compute once (D-412)
            hit = self._lookup(key)
            if hit is not None:
                return hit
            res = compute_results(
                scenario, self.state(scenario, overrides), tuple(sorted(overrides)), False
            )
            with self._lock:
                self._cache[key] = res
                while len(self._cache) > self.cache_size:
                    self._cache.popitem(last=False)
        return res

    def _lookup(self, key: tuple[str, str]) -> Results | None:
        with self._lock:
            hit = self._cache.get(key)
            if hit is not None:
                self._cache.move_to_end(key)
            return hit


class SessionStore:
    """Cookie token -> assumption overrides, in memory, least-recently-used first out."""

    def __init__(self, cap: int) -> None:
        self.cap = cap
        self._data: OrderedDict[str, dict[str, Any]] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, token: str | None) -> dict[str, Any]:
        if not token:
            return {}
        with self._lock:
            found = self._data.get(token)
            if found is None:
                return {}
            self._data.move_to_end(token)
            return dict(found)

    def put(self, token: str | None, overrides: Mapping[str, Any]) -> str:
        """Store overrides; returns the token (a new one if ``token`` is unknown)."""
        with self._lock:
            if not token or token not in self._data:
                token = secrets.token_urlsafe(24)  # not an output: never seeded (D-402)
            self._data[token] = dict(overrides)
            self._data.move_to_end(token)
            while len(self._data) > self.cap:
                self._data.popitem(last=False)
            return token

    def clear(self, token: str | None) -> None:
        if token:
            with self._lock:
                self._data.pop(token, None)


# ---- FastAPI dependencies ----------------------------------------------------------------------


def get_store(request: Request) -> ResultStore:
    store: ResultStore = request.app.state.store
    return store


def get_sessions(request: Request) -> SessionStore:
    sessions: SessionStore = request.app.state.sessions
    return sessions


def get_overrides(request: Request) -> dict[str, Any]:
    """This session's assumption overrides ({} for a new or unknown session)."""
    return get_sessions(request).get(request.cookies.get(SESSION_COOKIE))


def resolve_scenario(store: ResultStore, scenario: str | None) -> str:
    name = scenario or store.default
    if name not in store.base:
        raise HTTPException(
            404, f"unknown scenario {name[:64]!r}; available: {', '.join(store.scenarios)}"
        )
    return name


ScenarioParam = Annotated[
    str | None,
    Query(description="Scenario to read (a directory under data/city/); default: the served one"),
]


def get_results(request: Request, scenario: ScenarioParam = None) -> Results:
    store = get_store(request)
    return store.results(resolve_scenario(store, scenario), get_overrides(request))


def get_state(request: Request, scenario: ScenarioParam = None) -> CityState:
    store = get_store(request)
    return store.state(resolve_scenario(store, scenario), get_overrides(request))


def get_assumptions(request: Request) -> Assumptions:
    """The assumptions this session sees: the YAML values plus its overrides."""
    return apply_overrides(get_store(request).assumptions, get_overrides(request))


ResultsDep = Annotated[Results, Depends(get_results)]
OverridesDep = Annotated[dict[str, Any], Depends(get_overrides)]
