"""P10/P50/P90 bands for P, Impact({a}) and city risk (P5-3; research.md §10.8; D-503).

Outer draws (``assumptions.uncertainty``): p_local and edge f ~ Beta(mean, concentration), and each
redundancy group's ``tolerance_hours`` x U(lo, hi) (§10.8's "backup"). Values of exactly 0 or 1
stay fixed (Beta is undefined there). Each outer draw consumes one fixed block of V + E + G
uniforms from ``rng.stream(seed, "uncertainty")`` and maps them by inverse CDF, so the same node
or edge gets the same uniform in every scenario (rejection sampling would not guarantee that,
D-503). Every inner Monte Carlo run uses the same seed: the band reflects parameter uncertainty
under common random numbers.

The result is cached as JSON keyed by a hash of every input (``cache_key``); P5's API and P8's
``make precompute`` read and write it under ``data/city/cache/<scenario>/`` (D-012).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import numpy.typing as npt
from scipy.special import betaincinv

from engine.attack_mc import run
from engine.provenance import Badge, assumption_badge
from engine.risk import single_impacts, trial_impacts
from engine.rng import stream
from engine.state import CityState

FloatArray = npt.NDArray[np.float64]
QUANTILES = (10, 50, 90)
CACHE_VERSION = 1


@dataclass
class UncertaintyResult:
    city_risk: tuple[float, float, float]  # P10, P50, P90
    P: FloatArray  # [3, V]
    impact: FloatArray  # [3, V]
    outer_draws: int
    inner_trials: int
    concentration: float
    seed: int
    badges: dict[str, Badge] = field(default_factory=dict)


def _beta_around(u: FloatArray, mean: FloatArray, kappa: float) -> FloatArray:
    """Inverse-CDF Beta(mean * kappa, (1 - mean) * kappa) at uniforms ``u`` where 0 < mean < 1;
    mean itself at 0 and 1."""
    inner = (mean > 0.0) & (mean < 1.0)
    a = np.where(inner, mean * kappa, 1.0)
    b = np.where(inner, (1.0 - mean) * kappa, 1.0)
    out: FloatArray = np.where(inner, betaincinv(a, b, u), mean)
    return out


def _draw(
    state: CityState, rng: np.random.Generator, kappa: float, lo: float, hi: float
) -> CityState:
    assert state.groups is not None
    n_v, n_e, n_g = state.V, state.E, len(state.groups.tolerance)
    u = rng.random(n_v + n_e + n_g)  # one fixed block per outer draw (D-503)
    st = state.copy()  # arrays and groups are copied (D-205); no refresh, so draws stick
    st.p_local = _beta_around(u[:n_v], state.p_local, kappa)
    st.f = _beta_around(u[n_v : n_v + n_e], state.f, kappa)
    assert st.groups is not None
    st.groups.tolerance = state.groups.tolerance * (lo + (hi - lo) * u[n_v + n_e :])
    return st


def uncertainty(
    state: CityState,
    outer_draws: int | None = None,
    inner_trials: int | None = None,
    concentration: float | None = None,
    seed: int | None = None,
) -> UncertaintyResult:
    u = state.assumptions.uncertainty
    draws = outer_draws or u.outer_draws
    inner = inner_trials or u.inner_trials
    kappa = concentration or u.beta_concentration
    lo, hi = u.backup_jitter
    seed = state.seed if seed is None else seed
    rng = stream(seed, "uncertainty")
    city = np.empty(draws)
    p_draws = np.empty((draws, state.V))
    imp_draws = np.empty((draws, state.V))
    for d in range(draws):
        st = _draw(state, rng, kappa, lo, hi)
        mc = run(st, inner, seed)
        city[d] = float(trial_impacts(st, mc.compromised).mean())
        p_draws[d] = mc.P
        imp_draws[d] = single_impacts(st)
    q = np.percentile(city, QUANTILES)
    method = (
        f"{draws} outer draws: p_local, f ~ Beta(mean, {kappa:g}), tolerance x U({lo:g}, {hi:g});"
        f" {inner} inner trials each; P10/P50/P90"
    )
    badges = {
        "city_risk": Badge("GRAPH", method),
        "P": Badge("GRAPH", method),
        "impact": Badge("GRAPH", method),
        "outer_draws": assumption_badge("uncertainty.outer_draws"),
        "inner_trials": assumption_badge("uncertainty.inner_trials"),
        "concentration": assumption_badge("uncertainty.beta_concentration"),
        "seed": assumption_badge("seed"),
    }
    return UncertaintyResult(
        city_risk=(float(q[0]), float(q[1]), float(q[2])),
        P=np.percentile(p_draws, QUANTILES, axis=0),
        impact=np.percentile(imp_draws, QUANTILES, axis=0),
        outer_draws=draws,
        inner_trials=inner,
        concentration=float(kappa),
        seed=seed,
        badges=badges,
    )


# ---- cache -------------------------------------------------------------------------------------


def cache_key(
    state: CityState, outer_draws: int | None = None, inner_trials: int | None = None
) -> str:
    """Hash of everything the bands depend on: model arrays, cascade inputs, settings, seed."""
    u = state.assumptions.uncertainty
    h = hashlib.sha256()
    h.update(f"v{CACHE_VERSION}".encode())
    for arr in (state.p_local, state.entry_w, state.f, state.edge_src, state.edge_dst):
        h.update(np.ascontiguousarray(arr).tobytes())
    h.update(state.cascade_signature().encode())
    h.update(
        json.dumps(
            [
                outer_draws or u.outer_draws,
                inner_trials or u.inner_trials,
                u.beta_concentration,
                list(u.backup_jitter),
                state.seed,
                state.assumptions.max_hops,
            ]
        ).encode()
    )
    return h.hexdigest()


def save_cached(result: UncertaintyResult, path: Path, key: str) -> None:
    data = {
        "key": key,
        "city_risk": list(result.city_risk),
        "P": result.P.tolist(),
        "impact": result.impact.tolist(),
        "outer_draws": result.outer_draws,
        "inner_trials": result.inner_trials,
        "concentration": result.concentration,
        "seed": result.seed,
        "badges": {k: [b.kind, b.detail] for k, b in result.badges.items()},
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    tmp.replace(path)  # atomic: a reader never sees a half-written cache


def load_cached(path: Path, key: str) -> UncertaintyResult | None:
    """The cached result if it exists and was computed from exactly these inputs."""
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("key") != key:
            return None
        lo, mid, hi = data["city_risk"]
        result = UncertaintyResult(
            city_risk=(float(lo), float(mid), float(hi)),
            P=np.array(data["P"], dtype=np.float64),
            impact=np.array(data["impact"], dtype=np.float64),
            outer_draws=int(data["outer_draws"]),
            inner_trials=int(data["inner_trials"]),
            concentration=float(data["concentration"]),
            seed=int(data["seed"]),
            badges={k: Badge(v[0], v[1]) for k, v in data["badges"].items()},
        )
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError):
        return None  # a malformed or foreign file is a miss, never a crash (D-512)
    if result.P.ndim != 2 or result.P.shape[0] != len(QUANTILES):
        return None
    return result
