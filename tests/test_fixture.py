"""P2-1: the research.md §16.1 mini_city oracle (written before the engine; never edit the values).

Analytic values are asserted exactly (tree check + deterministic cascade); Monte Carlo values within
3 standard errors (paired errors for what-ifs and G, which use common random numbers).
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from cityrisk.config import load_assumptions
from engine.attack_mc import run, tree_check
from engine.cascade import cascade
from engine.impact import impact
from engine.risk import evaluate, gateway_values
from engine.state import CityState
from engine.whatif import ActionInstance, apply, run_whatif

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "mini_city"
A, B, C, H, M = "VHMI-001", "PLC-001", "PUMP-001", "HOSP-001", "MAIL-001"
EXACT = 1e-9


@pytest.fixture(scope="module")
def state() -> CityState:
    return CityState.from_dir(FIXTURE, load_assumptions(FIXTURE / "assumptions.yaml"))


def _single_impact(st: CityState, asset_id: str) -> float:
    down0 = np.zeros((1, st.V), dtype=bool)
    down0[0, st.index[asset_id]] = True
    return float(impact(st, cascade(st, down0))[0])


def _analytic_city_risk(st: CityState) -> float:
    """Σ P(a)·Impact({a}); valid only because mini_city's downstream sets are disjoint."""
    p = tree_check(st)
    return sum(float(p[st.index[a]]) * _single_impact(st, a) for a in st.ids)


def test_fixture_assumptions_differ_only_in_entry_weight() -> None:
    main, fx = load_assumptions(), load_assumptions(FIXTURE / "assumptions.yaml")
    assert fx.model_dump(exclude={"entry_weight"}) == main.model_dump(exclude={"entry_weight"})
    assert dict(fx.entry_weight) == {"internet": 1.0, "vendor": 1.0, "corp_it": 0.0, "ot": 0.0}


def test_p_values_analytic(state: CityState) -> None:
    p = tree_check(state)
    assert p[state.index[A]] == pytest.approx(0.9, abs=EXACT)
    assert p[state.index[B]] == pytest.approx(0.432, abs=EXACT)  # 0.9 x 0.8 x 0.6
    assert p[state.index[M]] == pytest.approx(0.3, abs=EXACT)
    assert p[state.index[C]] == 0.0 and p[state.index[H]] == 0.0


def test_p_values_monte_carlo(state: CityState) -> None:
    mc = run(state)
    trials = mc.compromised.shape[0]
    for asset_id, expected in ((A, 0.9), (B, 0.432), (M, 0.3)):
        se = np.sqrt(expected * (1 - expected) / trials)
        assert abs(mc.P[state.index[asset_id]] - expected) <= 3 * se, asset_id


def test_impact_of_b_is_200(state: CityState) -> None:
    assert _single_impact(state, B) == pytest.approx(200.0, abs=EXACT)
    assert _single_impact(state, A) == pytest.approx(20.0, abs=EXACT)
    assert _single_impact(state, M) == pytest.approx(10.0, abs=EXACT)


def test_city_risk(state: CityState) -> None:
    assert _analytic_city_risk(state) == pytest.approx(107.4, abs=EXACT)
    result = evaluate(state)
    assert abs(result.city_risk - 107.4) <= 3 * result.city_risk_se


def test_chain_only_city_risk(state: CityState) -> None:
    patched, _ = apply(state, [ActionInstance("patch_cve", f"{M}:CVE-2015-9280")])
    assert _analytic_city_risk(patched) == pytest.approx(104.4, abs=EXACT)


@pytest.mark.parametrize(
    ("action", "after", "delta", "delta_pct"),
    [
        (ActionInstance("segment", f"{A}->{B}"), 31.8, -75.6, -70.4),
        (ActionInstance("patch_cve", f"{M}:CVE-2015-9280"), 104.4, -3.0, -2.8),
        (ActionInstance("unidirectional_gateway", f"{A}->{B}"), 21.0, -86.4, -80.4),
    ],
    ids=["segment_A_B", "patch_M", "unidirectional_A_B"],
)
def test_whatif_rows(
    state: CityState, action: ActionInstance, after: float, delta: float, delta_pct: float
) -> None:
    changed, refusals = apply(state, [action])
    assert not refusals
    assert _analytic_city_risk(changed) == pytest.approx(after, abs=EXACT)
    assert round(100 * delta / 107.4, 1) == delta_pct
    result = run_whatif(state, [action])
    assert abs(result.delta - delta) <= 3 * result.delta_se + EXACT
    assert result.after == pytest.approx(result.before + result.delta, abs=EXACT)
    assert result.delta_pct == pytest.approx(100 * result.delta / result.before, abs=EXACT)


def test_gateway_values(state: CityState) -> None:
    gv = gateway_values(state)
    for asset_id, expected in ((A, 104.4), (B, 86.4), (M, 3.0)):
        i = state.index[asset_id]
        assert abs(gv.G[i] - expected) <= 3 * gv.G_se[i] + EXACT, asset_id
    assert gv.G[state.index[C]] == 0.0 and gv.G[state.index[H]] == 0.0


def test_gateway_values_analytic(state: CityState) -> None:
    base = _analytic_city_risk(state)
    for asset_id, expected in ((A, 104.4), (B, 86.4), (M, 3.0)):
        st = state.copy()
        st.p_local[st.index[asset_id]] = 0.0
        assert base - _analytic_city_risk(st) == pytest.approx(expected, abs=EXACT)


def test_same_seed_identical(state: CityState) -> None:
    a, b = run(state), run(state)
    assert np.array_equal(a.compromised, b.compromised)
    assert evaluate(state).city_risk == evaluate(state).city_risk
