"""City risk, per-asset risk view, gateway value G and urgency (P2-7; research.md §10.7, §10.9).

- city_risk = mean over trials of Impact(cascade(compromised set of the trial)); compromised sets
  are de-duplicated before the cascade and impacts are cached per (cascade inputs, set).
- R[a] = P[a] x Impact({a}): a drawer view only, never summed (the array is read-only).
- G[a] = city_risk - city_risk(a uncompromisable), with common random numbers; the ranking uses G.
- Urgency from G rank: top 5 % -> 24h, next 15 % -> 7d, rest -> 30d; G <= 0 is always 30d.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import numpy.typing as npt

from cityrisk.config import Assumptions
from engine.attack_mc import MC_KEYS, percolate, run
from engine.cascade import cascade
from engine.impact import impact
from engine.provenance import Badge, assumption_badge, graph_badge
from engine.state import CityState

FloatArray = npt.NDArray[np.float64]
BoolArray = npt.NDArray[np.bool_]
RISK_KEYS = MC_KEYS + [
    "horizon_hours",
    "cascade_step_hours",
    "life_safety_multiplier",
    "icu_weight",
    "econ_weight",
]
_IMPACT_CACHE: dict[tuple[str, bytes], float] = {}
_CACHE_LIMIT = 500_000


def set_impacts(state: CityState, sets: BoolArray) -> FloatArray:
    """Impact of each row of ``sets`` [U, V]; cached by cascade inputs and the set itself."""
    sig = state.cascade_signature()
    packed = np.packbits(sets, axis=1)
    keys = [(sig, row.tobytes()) for row in packed]
    out = np.empty(len(keys))
    missing = [i for i, key in enumerate(keys) if key not in _IMPACT_CACHE]
    if missing:
        values = impact(state, cascade(state, sets[missing]))
        if len(_IMPACT_CACHE) > _CACHE_LIMIT:
            _IMPACT_CACHE.clear()
        for i, value in zip(missing, values, strict=True):
            _IMPACT_CACHE[keys[i]] = float(value)
    for i, key in enumerate(keys):
        out[i] = _IMPACT_CACHE[key]
    return out


def trial_impacts(state: CityState, compromised: BoolArray) -> FloatArray:
    """Impact per trial [T] (unique compromised sets go through the cascade once)."""
    unique, inverse = np.unique(compromised, axis=0, return_inverse=True)
    result: FloatArray = set_impacts(state, unique)[inverse.ravel()]
    return result


def single_impacts(state: CityState) -> FloatArray:
    """Impact({a}) for every asset a."""
    return set_impacts(state, np.eye(state.V, dtype=bool))


@dataclass
class RiskResult:
    city_risk: float
    city_risk_se: float
    P: FloatArray
    impact_single: FloatArray
    R: FloatArray  # read-only drawer view; never sum
    trials: int
    seed: int
    badges: dict[str, Badge] = field(default_factory=dict)


def evaluate(state: CityState, trials: int | None = None, seed: int | None = None) -> RiskResult:
    mc = run(state, trials, seed)
    per_trial = trial_impacts(state, mc.compromised)
    single = single_impacts(state)
    r = mc.P * single
    r.setflags(write=False)
    se = float(per_trial.std(ddof=1) / math.sqrt(mc.trials)) if mc.trials > 1 else 0.0
    badges = {
        "city_risk": graph_badge(RISK_KEYS),
        "city_risk_se": graph_badge(["mc_trials"]),
        "P": graph_badge(MC_KEYS),
        "impact_single": graph_badge(RISK_KEYS[len(MC_KEYS) :]),
        "R": Badge("GRAPH", "P x Impact({a}); drawer view, never summed"),
        "trials": assumption_badge("mc_trials"),
        "seed": assumption_badge("seed"),
    }
    return RiskResult(float(per_trial.mean()), se, mc.P, single, r, mc.trials, mc.seed, badges)


def city_risk(state: CityState, trials: int | None = None, seed: int | None = None) -> float:
    """Expected PHE lost within the horizon (convenience wrapper around ``evaluate``)."""
    return evaluate(state, trials, seed).city_risk


@dataclass
class GatewayResult:
    G: FloatArray
    G_se: FloatArray
    exact: bool  # False when only a subset of assets was computed (rest marked approximate)
    computed: list[str]
    badges: dict[str, Badge] = field(default_factory=dict)


def gateway_values(
    state: CityState,
    trials: int | None = None,
    seed: int | None = None,
    assets: list[str] | None = None,
) -> GatewayResult:
    """G[a] for ``assets`` (default: every asset), paired over the same uniforms."""
    trials = trials or state.assumptions.mc_trials
    seed = state.seed if seed is None else seed
    hops = state.assumptions.max_hops
    base = trial_impacts(state, run(state, trials, seed).compromised)
    g = np.zeros(state.V)
    g_se = np.zeros(state.V)
    wanted = assets if assets is not None else state.ids
    for aid in wanted:
        i = state.index[aid]
        if state.p_local[i] <= 0.0:
            continue  # cannot be compromised: making it uncompromisable changes nothing
        p_local = state.p_local.copy()
        p_local[i] = 0.0
        comp = percolate(
            p_local, state.entry_w, state.edge_src, state.edge_dst, state.f, trials, seed, hops
        )
        diff = base - trial_impacts(state, comp)
        g[i] = diff.mean()
        g_se[i] = diff.std(ddof=1) / math.sqrt(trials) if trials > 1 else 0.0
    badges = {
        "G": Badge(
            "GRAPH",
            "CityRisk - CityRisk(a uncompromisable), common random numbers; "
            + ", ".join(sorted(RISK_KEYS)),
        ),
        "G_se": graph_badge(["mc_trials"]),
    }
    return GatewayResult(g, g_se, assets is None, list(wanted), badges)


def urgency_bands(g: FloatArray, a: Assumptions) -> list[str]:
    n = len(g)
    order = np.argsort(-g, kind="stable")
    top24 = math.ceil(a.urgency_bands.h24 * n)
    top7 = math.ceil(a.urgency_bands.d7 * n)
    bands = ["30d"] * n
    for rank, i in enumerate(order):
        if g[i] <= 0.0:
            continue
        if rank < top24:
            bands[i] = "24h"
        elif rank < top7:
            bands[i] = "7d"
    return bands
