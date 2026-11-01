"""Engine helpers the API reads through (P4; defects.md D-401, D-403, D-405, D-402).

Each helper is additive: the P2 functions they sit beside are unchanged.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from _cascade_reference import cascade_reference
from test_cascade_equivalence import _random_state

from cityrisk.config import load_actions, load_assumptions
from cityrisk.models import Asset, Vulnerability
from engine.cascade import cascade, cascade_series
from engine.likelihood import confidence, local_probability
from engine.risk import gateway_deciles
from engine.state import CityState
from engine.whatif import ActionInstance, apply, candidate_actions

ROOT = Path(__file__).resolve().parents[1]
CITY = ROOT / "data" / "city" / "baseline"
ASSET = json.loads((ROOT / "schemas" / "examples" / "asset.example.json").read_text())
VULN = json.loads((ROOT / "schemas" / "examples" / "vulnerability.example.json").read_text())


@pytest.fixture(scope="module")
def demo() -> CityState:
    return CityState.from_dir(CITY, load_assumptions())


# ---- D-401: cascade time series ---------------------------------------------------------------


def test_cascade_series_sums_to_hours_lost(demo: CityState) -> None:
    step = demo.assumptions.cascade_step_hours
    singles = np.eye(demo.V, dtype=bool)
    hours = cascade(demo, singles)
    for i in range(demo.V):
        series = cascade_series(demo, singles[i])
        assert series.shape == (round(demo.assumptions.horizon_hours / step), demo.V)
        np.testing.assert_array_equal(series.sum(axis=0) * step, hours[i])


def _per_step_reference(st: CityState, down0: np.ndarray) -> np.ndarray:
    """Down state per step from the verbatim reference stepper: hours over the first k steps,
    differenced (a series that is right in total but shifted in time fails this)."""
    a = st.assumptions
    step = a.cascade_step_hours
    n = round(a.horizon_hours / step)
    prev = np.zeros(down0.shape)
    rows = []
    for k in range(1, n + 1):
        st_k = st.with_assumptions(a.model_copy(update={"horizon_hours": k * step}))
        cum = cascade_reference(st_k, down0)
        rows.append((cum - prev) / step > 0.5)
        prev = cum
    return np.stack(rows, axis=1)  # [sets, steps, V]


def test_cascade_series_matches_reference_step_by_step(demo: CityState) -> None:
    singles = np.eye(demo.V, dtype=bool)
    ref = _per_step_reference(demo, singles)
    for i in range(demo.V):
        np.testing.assert_array_equal(cascade_series(demo, singles[i]), ref[i])
    for seed in range(5):
        rng = np.random.default_rng(900 + seed)
        n = int(rng.integers(5, 25))
        st = _random_state(seed, n, int(rng.integers(1, 3 * n)))
        sets = rng.random((4, n)) < 0.3
        ref = _per_step_reference(st, sets)
        for j in range(len(sets)):
            np.testing.assert_array_equal(cascade_series(st, sets[j]), ref[j])


@pytest.mark.parametrize("seed", range(20))
def test_cascade_series_matches_on_random_graphs(seed: int) -> None:
    rng = np.random.default_rng(500 + seed)
    n = int(rng.integers(3, 30))
    st = _random_state(seed, n, int(rng.integers(1, 3 * n)))
    down0 = rng.random(n) < 0.3
    series = cascade_series(st, down0)
    hours = cascade(st, down0[None, :])[0]
    np.testing.assert_array_equal(series.sum(axis=0) * st.assumptions.cascade_step_hours, hours)


def test_cascade_series_starts_with_the_compromised_asset(demo: CityState) -> None:
    i = demo.index["PWR-003"]
    series = cascade_series(demo, np.eye(demo.V, dtype=bool)[i])
    assert series[0, i]
    assert not series[-1].any() or demo.restore_h.max() >= demo.assumptions.horizon_hours


def test_cascade_series_rejects_a_batch(demo: CityState) -> None:
    with pytest.raises(ValueError):
        cascade_series(demo, np.zeros((2, demo.V), dtype=bool))


# ---- gateway deciles --------------------------------------------------------------------------


def test_gateway_deciles() -> None:
    g = np.array([0.0, -1.0, 5.0, 1.0, 1.0, 3.0, 0.0, 10.0])
    d = gateway_deciles(g)
    assert d[0] == d[1] == d[6] == 0.0  # no gateway value
    assert d[7] == 10.0  # the largest G is always decile 10
    assert d[3] == d[4]  # ties share a decile
    pos = g > 0
    order = np.argsort(g[pos])
    assert np.all(np.diff(d[pos][order]) >= 0)  # monotone in G
    assert set(d[pos]) <= set(range(1, 11))


def test_gateway_deciles_all_zero() -> None:
    assert not gateway_deciles(np.zeros(5)).any()


# ---- D-403: confidence ------------------------------------------------------------------------


def _asset(**kw: object) -> Asset:
    return Asset.model_validate({**ASSET, **kw})


def _vuln(**kw: object) -> Vulnerability:
    return Vulnerability.model_validate({**VULN, "asset_id": ASSET["asset_id"], **kw})


def _conf(asset: Asset, vulns: list[Vulnerability]) -> str:
    a = load_assumptions()
    return confidence(asset, vulns, local_probability(asset, vulns, a, {}))


def test_confidence_rule() -> None:
    kev = _vuln(
        in_kev=True, kev_date_added="2024-01-01", kev_ransomware="Unknown", p_source="KEV_FLOOR"
    )
    epss = _vuln(
        in_kev=False,
        kev_date_added=None,
        kev_ransomware=None,
        epss=0.3,
        epss_percentile=0.9,
        epss_date="2026-10-30",
        epss_model="v2026.06.15",
        p_source="EPSS",
    )
    assert _conf(_asset(exposure_class="internet", weaknesses=[]), [kev]) == "High"
    assert _conf(_asset(exposure_class="vendor", weaknesses=[]), [kev]) == "High"
    # KEV on an internal asset: feed-backed, but not exposed (D-403)
    assert _conf(_asset(exposure_class="ot", weaknesses=[]), [kev]) == "Medium"
    assert _conf(_asset(exposure_class="internet", weaknesses=[]), [epss]) == "Medium"
    # p_local from a config floor on a synthetic weakness, or no exploit path at all
    assert _conf(_asset(exposure_class="internet", weaknesses=["default_creds"]), []) == "Low"
    assert _conf(_asset(exposure_class="internet", weaknesses=[]), []) == "Low"


def test_confidence_on_demo_is_total(demo: CityState) -> None:
    labels = {confidence(x, demo.vulns[x.asset_id], demo.trace(x.asset_id)) for x in demo.assets}
    assert labels <= {"High", "Medium", "Low"}
    assert "Low" in labels and "Medium" in labels


# ---- D-405: candidate actions -----------------------------------------------------------------


def test_candidate_actions_each_change_something(demo: CityState) -> None:
    known = {a.id for a in load_actions()}
    for aid in ("PWR-001", "PWR-002", "WTR-002", "WTR-004", "HLT-002", "ITS-001"):
        cands = candidate_actions(demo, aid)
        assert cands, aid
        for c in cands:
            assert c.action.id in known
            if c.refused:
                continue
            after, refusals = apply(demo, [c.action])
            assert not refusals
            changed = (
                after.assets != demo.assets
                or after.edges != demo.edges
                or after.deps != demo.deps
                or after.vulns != demo.vulns
            )
            assert changed, c


def test_candidate_patch_on_plc_is_refused(demo: CityState) -> None:
    patches = [c for c in candidate_actions(demo, "WTR-004") if c.action.id == "patch_cve"]
    assert patches and all(c.refused and c.refused.startswith("OT rule") for c in patches)
    _, refusals = apply(demo, [patches[0].action])
    assert refusals and refusals[0].reason == patches[0].refused


def test_candidate_actions_skip_controls_already_in_place(demo: CityState) -> None:
    for c in candidate_actions(demo, "WTR-002"):
        if c.action.id == "enable_mfa":
            src, _, dst = c.action.target.partition("->")
            assert any(e.src == src and e.dst == dst and not e.mfa for e in demo.edges)


def test_candidate_actions_unknown_asset(demo: CityState) -> None:
    with pytest.raises(KeyError):
        candidate_actions(demo, "NOPE-001")


# ---- D-402: re-deriving a state under other assumptions --------------------------------------


def test_with_assumptions_rederives_and_keeps_overrides(demo: CityState) -> None:
    st = demo.copy()
    st.override_p_local("PWR-001", 0.5)
    a2 = st.assumptions.model_copy(update={"mfa_factor": 0.1})
    new = st.with_assumptions(a2)
    mfa = np.array([e.mfa for e in st.edges])
    assert mfa.any()
    np.testing.assert_allclose(new.f[mfa], st.f[mfa] * 0.1 / st.assumptions.mfa_factor)
    np.testing.assert_array_equal(new.f[~mfa], st.f[~mfa])
    assert new.p_local[new.index["PWR-001"]] == 0.5
    assert st.assumptions.mfa_factor != 0.1  # the original is untouched


@pytest.mark.parametrize("key", ["seed", "profile"])
def test_with_assumptions_refuses_seed_or_profile(demo: CityState, key: str) -> None:
    value = 7 if key == "seed" else "city"
    with pytest.raises(ValueError):
        demo.with_assumptions(demo.assumptions.model_copy(update={key: value}))


def test_candidate_action_instances_are_hashable(demo: CityState) -> None:
    assert len({c.action for c in candidate_actions(demo, "PWR-002")}) == len(
        candidate_actions(demo, "PWR-002")
    )
    assert isinstance(candidate_actions(demo, "PWR-002")[0].action, ActionInstance)


# ---- D-517: the Why chain (reach, impact by sector) ---------------------------------------------


def test_reach_is_p_over_p_local(demo: CityState) -> None:
    from engine.attack_mc import run
    from engine.risk import reach

    mc = run(demo)
    r = reach(mc.P, demo.p_local)
    has_p = demo.p_local > 0
    np.testing.assert_allclose(r[has_p] * demo.p_local[has_p], mc.P[has_p])
    assert np.all(r[~has_p] == 0.0) and np.all((r >= 0) & (r <= 1 + 1e-12))


def test_impact_by_sector_sums_to_single_impact(demo: CityState) -> None:
    from engine.risk import impact_by_sector, single_impacts

    single = single_impacts(demo)
    for aid in ("PWR-003", "PWR-018", "WTR-002", "HLT-002"):
        i = demo.index[aid]
        parts = impact_by_sector(demo, i)
        assert sum(parts.values()) == pytest.approx(single[i], rel=1e-12)
        assert all(v > 0 for v in parts.values())
        assert set(parts) <= {a.sector for a in demo.assets}
    assert len(impact_by_sector(demo, demo.index["PWR-018"])) >= 2  # a provider: loss spreads
