"""City risk, per-asset risk view, gateway value G and urgency (P2-7; research.md §10.7, §10.9).

- city_risk = mean over trials of Impact(cascade(compromised set of the trial)); compromised sets
  are de-duplicated before the cascade and impacts are cached per (cascade inputs, set).
- R[a] = P[a] x Impact({a}): a drawer view only, never summed (the array is read-only).
- G[a] = city_risk - city_risk(a uncompromisable), with common random numbers; the ranking uses G.
- Urgency from G rank: top 5 % -> 24h, next 15 % -> 7d, rest -> 30d; G <= 0 is always 30d.
"""

from __future__ import annotations

import math
from collections import OrderedDict
from dataclasses import dataclass, field

import numpy as np
import numpy.typing as npt

from cityrisk.config import Assumptions
from engine.attack_mc import MC_KEYS, percolate, run, trials_badge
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
# One impact cache per cascade signature (restore times, loss rates, groups, tolerances), LRU over
# signatures. Results are filled before anything is evicted, so eviction can never lose a value
# that is about to be read (D-201).
_IMPACT_CACHE: OrderedDict[str, dict[bytes, tuple[float, bytes]]] = OrderedDict()
_MAX_SIGNATURES = 32
_MAX_SETS_PER_SIGNATURE = 400_000


def _cached(state: CityState, sets: BoolArray) -> list[tuple[float, bytes]]:
    """(impact, packed ever-down mask) per row of ``sets``, cached per (cascade inputs, set)."""
    sig = state.cascade_signature()
    cache = _IMPACT_CACHE.get(sig)
    if cache is None:
        cache = {}
        _IMPACT_CACHE[sig] = cache
    _IMPACT_CACHE.move_to_end(sig)
    keys = [row.tobytes() for row in np.packbits(sets, axis=1)]
    out: list[tuple[float, bytes] | None] = [cache.get(k) for k in keys]
    missing = [i for i, v in enumerate(out) if v is None]
    if missing:
        hours = cascade(state, sets[missing])
        values = impact(state, hours)
        downs = np.packbits(hours > 0, axis=1)
        fresh = [(float(v), d.tobytes()) for v, d in zip(values, downs, strict=True)]
        for i, item in zip(missing, fresh, strict=True):
            out[i] = item
        if len(cache) + len(missing) > _MAX_SETS_PER_SIGNATURE:
            cache.clear()
        for i, item in zip(missing, fresh, strict=True):
            cache[keys[i]] = item
    while len(_IMPACT_CACHE) > _MAX_SIGNATURES:
        _IMPACT_CACHE.popitem(last=False)
    return [v for v in out if v is not None]


def set_impacts(state: CityState, sets: BoolArray) -> FloatArray:
    """Impact of each row of ``sets`` [U, V] (cached)."""
    return np.array([v for v, _ in _cached(state, sets)], dtype=np.float64)


def set_down_ever(state: CityState, sets: BoolArray) -> BoolArray:
    """Nodes that are down at any time in each set's cascade [U, V] (cached with the impact)."""
    packed = np.array([np.frombuffer(d, dtype=np.uint8) for _, d in _cached(state, sets)])
    result: BoolArray = np.unpackbits(packed, axis=1, count=state.V).astype(bool)
    return result


def unique_rows(sets: BoolArray) -> tuple[BoolArray, npt.NDArray[np.intp]]:
    """Unique rows of a boolean matrix and the inverse index: ``unique[inverse] == sets``.

    Rows are packed to bytes and deduplicated as 1-D keys: the same sets as
    ``np.unique(axis=0)`` (in another order) about 30x faster, because that lexsorts every
    column (D-502). Impacts are per set and batch-independent (D-209), so order never matters.
    """
    if sets.shape[0] == 0:
        return sets.copy(), np.zeros(0, dtype=np.intp)
    if sets.shape[1] == 0:  # a city with no assets: every row is the empty set (D-512)
        return sets[:1].copy(), np.zeros(sets.shape[0], dtype=np.intp)
    packed = np.ascontiguousarray(np.packbits(sets, axis=1))
    keys = packed.view(np.dtype((np.void, packed.shape[1])))[:, 0]
    _, first, inverse = np.unique(keys, return_index=True, return_inverse=True)
    return sets[first], inverse.ravel()


def trial_impacts(state: CityState, compromised: BoolArray) -> FloatArray:
    """Impact per trial [T] (unique compromised sets go through the cascade once)."""
    unique, inverse = unique_rows(compromised)
    result: FloatArray = set_impacts(state, unique)[inverse]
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
        "trials": trials_badge(state, mc.trials),
        "seed": assumption_badge("seed"),
    }
    return RiskResult(float(per_trial.mean()), se, mc.P, single, r, mc.trials, mc.seed, badges)


def city_risk(state: CityState, trials: int | None = None, seed: int | None = None) -> float:
    """Expected PHE lost within the horizon (convenience wrapper around ``evaluate``)."""
    return evaluate(state, trials, seed).city_risk


@dataclass
class GatewayResult:
    G: FloatArray  # exact where exact_mask, else the R = P x Impact({a}) proxy (G_approx)
    G_se: FloatArray
    exact_mask: npt.NDArray[np.bool_]
    computed: list[str]
    badges: dict[str, Badge] = field(default_factory=dict)

    @property
    def exact(self) -> bool:
        return bool(self.exact_mask.all())


def gateway_values(
    state: CityState,
    trials: int | None = None,
    seed: int | None = None,
    assets: list[str] | None = None,
) -> GatewayResult:
    """G[a] = city_risk - city_risk(a uncompromisable), common random numbers, paired SE.

    Exact and cheap: with the same uniforms, making ``a`` uncompromisable can only change the
    trials in which ``a`` was compromised, so only those rows are re-run (D-203). Assets with
    P[a] = 0 have G = 0 exactly. ``assets`` limits the computation (others keep G = 0 and are
    marked not computed); see ``ranked_gateway_values`` for the top-N fallback.
    """
    trials = trials or state.mc_trials or state.assumptions.mc_trials
    seed = state.seed if seed is None else seed
    base = run(state, trials, seed).compromised
    base_imp = trial_impacts(state, base)
    g = np.zeros(state.V)
    g_se = np.zeros(state.V)
    wanted = assets if assets is not None else list(state.ids)
    for aid in wanted:
        i = state.index[aid]
        rows = np.nonzero(base[:, i])[0]
        if rows.size == 0:
            continue  # never compromised: making it uncompromisable changes nothing
        p_local = state.p_local.copy()
        p_local[i] = 0.0
        sub = percolate(
            p_local,
            state.entry_w,
            state.edge_src,
            state.edge_dst,
            state.f,
            trials,
            seed,
            state.assumptions.max_hops,
            rows=rows,
        )
        diff = np.zeros(trials)
        diff[rows] = base_imp[rows] - trial_impacts(state, sub)
        g[i] = diff.mean()
        g_se[i] = diff.std(ddof=1) / math.sqrt(trials) if trials > 1 else 0.0
    mask = np.zeros(state.V, dtype=bool)
    mask[[state.index[a] for a in wanted]] = True
    badges = {
        "G": Badge(
            "GRAPH",
            "CityRisk - CityRisk(a uncompromisable), common random numbers; "
            + ", ".join(sorted(RISK_KEYS)),
        ),
        "G_se": graph_badge(["mc_trials"]),
    }
    return GatewayResult(g, g_se, mask, wanted, badges)


def ranked_gateway_values(
    state: CityState, risk: RiskResult, top_n: int, must_include: list[str] | None = None
) -> GatewayResult:
    """Exact G for the top_n assets by R plus ``must_include``; the rest get G_approx = R.

    The phase-2 fallback for profiles where exact G for every asset misses the startup budget.
    """
    order = [state.ids[i] for i in np.argsort(-risk.R, kind="stable") if risk.R[i] > 0]
    chosen = list(dict.fromkeys(order[:top_n] + list(must_include or [])))
    gv = gateway_values(state, risk.trials, risk.seed, assets=chosen)
    approx = ~gv.exact_mask
    gv.G[approx] = risk.R[approx]
    gv.badges["G"] = Badge(
        "GRAPH", gv.badges["G"].detail + f"; exact for top {top_n} by R, G_approx = R elsewhere"
    )
    return gv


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


def gateway_deciles(g: FloatArray) -> FloatArray:
    """Decile (1-10) of G among assets with G > 0, for sizing graph nodes; 0 where G <= 0.

    Ties share a decile (rank = number of positive values <= G); the largest G is decile 10.
    """
    out = np.zeros(len(g))
    pos = g > 0
    n = int(pos.sum())
    if n:
        ranks = np.searchsorted(np.sort(g[pos]), g[pos], side="right")
        out[pos] = np.ceil(10.0 * ranks / n)
    return out


def reach(p: FloatArray, p_local: FloatArray) -> FloatArray:
    """Reach(v) = P(v) / p_local(v): the chance an attacker gets to try v at all (errata E1:
    P = p_local x Reach, the exploit drawn once per node). 0 where p_local is 0 (D-517)."""
    out: FloatArray = np.divide(p, p_local, out=np.zeros_like(p), where=p_local > 0)
    return np.clip(out, 0.0, 1.0)


def impact_by_sector(state: CityState, i: int) -> dict[str, float]:
    """Impact({asset i}) split by the sector of each asset that loses service in the 24 h
    cascade: sum over assets j of hours_lost[j] x loss_rate[j], grouped by sector (D-517)."""
    down = np.zeros((1, state.V), dtype=bool)
    down[0, i] = True
    hours = cascade(state, down)[0]
    out: dict[str, float] = {}
    for j in np.flatnonzero(hours * state.loss_rate > 0):  # sectors that actually lose service
        sector = state.assets[j].sector
        out[sector] = out.get(sector, 0.0) + float(hours[j] * state.loss_rate[j])
    return {k: out[k] for k in sorted(out)}
