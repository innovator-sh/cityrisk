"""Regression tests for the phase-2 gate review (defects.md D-201…D-212)."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from cityrisk.config import load_assumptions, load_profile
from cityrisk.models import Asset, Dependency
from engine import risk
from engine.attack_mc import percolate, run
from engine.cascade import cascade
from engine.impact import impact
from engine.state import CityState
from engine.whatif import ActionInstance, apply, run_whatif

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "mini_city"
CITY = ROOT / "data" / "city" / "baseline"
A, B, M = "VHMI-001", "PLC-001", "MAIL-001"


@pytest.fixture(scope="module")
def mini() -> CityState:
    return CityState.from_dir(FIXTURE, load_assumptions(FIXTURE / "assumptions.yaml"))


@pytest.fixture(scope="module")
def demo() -> CityState:
    return CityState.from_dir(CITY, load_assumptions())


def test_cache_eviction_never_loses_a_value(
    mini: CityState, monkeypatch: pytest.MonkeyPatch
) -> None:
    """D-201: eviction used to clear the cache and then read keys that had been hits."""
    monkeypatch.setattr(risk, "_MAX_SETS_PER_SIGNATURE", 3)
    risk._IMPACT_CACHE.clear()
    eye = np.eye(mini.V, dtype=bool)
    first = risk.set_impacts(mini, eye)  # 5 sets > limit
    mixed = np.vstack([eye[1], np.ones(mini.V, dtype=bool)])  # one hit, one new
    second = risk.set_impacts(mini, mixed)
    assert second[0] == first[1]
    assert second[1] == pytest.approx(float(impact(mini, cascade(mini, mixed[1:]))[0]))


def test_segment_never_undoes_a_stronger_control(mini: CityState) -> None:
    """D-202: segment on a unidirectional edge used to raise f from 0 to 0.1."""
    uni = ActionInstance("unidirectional_gateway", f"{A}->{B}")
    seg = ActionInstance("segment", f"{A}->{B}")
    a = run_whatif(mini, [uni]).after
    assert run_whatif(mini, [uni, seg]).after == a
    assert run_whatif(mini, [seg, uni]).after == a
    stronger, _ = apply(mini, [uni])
    assert run_whatif(stronger, [seg]).delta == 0.0


def test_apply_keeps_array_overrides(mini: CityState) -> None:
    """D-204: apply() used to refresh() away array-level edits, so a patch could raise risk."""
    cut = mini.copy()
    cut.override_edge_factor(0, 0.0)
    cut.override_p_local(A, 0.5)
    after, _ = apply(cut, [ActionInstance("patch_cve", f"{M}:CVE-2015-9280")])
    assert after.f[0] == 0.0 and after.p_local[after.index[A]] == 0.5
    assert run_whatif(cut, [ActionInstance("patch_cve", f"{M}:CVE-2015-9280")]).delta <= 0.0
    cut.refresh()
    assert cut.f[0] == 0.0
    with pytest.raises(ValueError):
        cut.override_edge_factor(0, 1.5)


def test_copy_does_not_share_dependency_arrays(mini: CityState) -> None:
    """D-205: copy() used to share DepGroups, so jittering a copy corrupted the original."""
    assert mini.groups is not None
    before = mini.groups.tolerance.copy()
    c = mini.copy()
    assert c.groups is not None
    c.groups.tolerance[:] = 99.0
    assert np.array_equal(mini.groups.tolerance, before)


def test_recovery_when_no_group_is_failing() -> None:
    """D-208 pins the cascade's recovery rule: a consumer is up again as soon as no group is lost
    for >= its tolerance (research.md §10.5 says "when all its groups are back"). Power (tolerance
    0, provider restores at 2 h) + water (tolerance 8 h, provider restores at 6 h): H loses 2 h."""
    rec = json.loads((ROOT / "schemas" / "examples" / "asset.example.json").read_text())

    def asset(aid: str, restore: float) -> Asset:
        return Asset.model_validate({**rec, "asset_id": aid, "restore_time_hours": restore})

    assets = [asset("PWR-001", 2.0), asset("WTR-001", 6.0), asset("HLT-001", 24.0)]
    deps = [
        Dependency.model_validate(
            {
                "src": "PWR-001",
                "dst": "HLT-001",
                "dep_type": "power",
                "redundancy_group": "HLT-001:power",
                "tolerance_hours": 0.0,
            }
        ),
        Dependency.model_validate(
            {
                "src": "WTR-001",
                "dst": "HLT-001",
                "dep_type": "water",
                "redundancy_group": "HLT-001:water",
                "tolerance_hours": 8.0,
            }
        ),
    ]
    st = CityState.from_records(assets, [], [], deps, load_assumptions())
    down0 = np.array([[a in ("PWR-001", "WTR-001") for a in st.ids]])
    hours = cascade(st, down0)[0]
    assert hours[st.index["HLT-001"]] == 2.0


@pytest.mark.parametrize("role", ["vpn_gateway", "unitronics_plc", "jump_host"])
def test_gateway_value_from_row_subsets_equals_full_rerun(demo: CityState, role: str) -> None:
    """D-203: G re-runs only the trials where the asset was compromised; that is exact."""
    aid = json.loads((CITY / "narrative.json").read_text())["roles"][role]
    i = demo.index[aid]
    gv = risk.gateway_values(demo, assets=[aid])
    p_local = demo.p_local.copy()
    p_local[i] = 0.0
    full = percolate(
        p_local,
        demo.entry_w,
        demo.edge_src,
        demo.edge_dst,
        demo.f,
        demo.mc_trials,
        demo.seed,
        demo.assumptions.max_hops,
    )
    base = risk.trial_impacts(demo, run(demo).compromised)
    assert gv.G[i] == pytest.approx((base - risk.trial_impacts(demo, full)).mean(), rel=1e-12)


def test_trials_come_from_the_profile(demo: CityState) -> None:
    """D-210: profiles.yaml mc_trials, not only assumptions.mc_trials."""
    assert demo.mc_trials == load_profile(demo.assumptions.profile).mc_trials
    mc = run(demo)
    assert mc.trials == demo.mc_trials
    assert mc.badges["trials"].detail == f"profiles.{demo.assumptions.profile}.mc_trials"
    assert run(demo, trials=200).badges["trials"].detail == "mc_trials override (200)"


def test_impact_is_batch_independent(demo: CityState) -> None:
    """D-209: a set's impact is bit-identical alone or in a batch (cache order cannot matter)."""
    sets = np.unique(run(demo, trials=300).compromised, axis=0)
    batch = impact(demo, cascade(demo, sets))
    single = np.array([impact(demo, cascade(demo, sets[i : i + 1]))[0] for i in range(len(sets))])
    assert np.array_equal(batch, single)


def test_ranked_fallback_marks_approximate_values(demo: CityState) -> None:
    r = risk.evaluate(demo)
    gv = risk.ranked_gateway_values(demo, r, top_n=3)
    assert gv.exact_mask.sum() == 3 and not gv.exact
    approx = ~gv.exact_mask
    assert np.array_equal(gv.G[approx], r.R[approx])
    assert "G_approx" in gv.badges["G"].detail


def test_override_values_are_validated(mini: CityState) -> None:
    c = mini.copy()
    with pytest.raises(ValueError):
        c.override_p_local(A, -0.1)


def test_tolerance_fast_path_equals_full_recompute(demo: CityState) -> None:
    """D-211: the backup_upgrade fast path re-cascades only reachable sets; it must be exact."""
    narrative = json.loads((CITY / "narrative.json").read_text())
    for group in (
        f"{narrative['path1']['dependency']['hospitals'][0]}:water",
        f"{narrative['test_anchors']['diesel_hospital']}:power",
    ):
        act = ActionInstance("backup_upgrade", group)
        fast = run_whatif(demo, [act])
        after, _ = apply(demo, [act])
        comp = run(demo).compromised
        full_before = risk.trial_impacts(demo, comp).mean()
        full_after = risk.trial_impacts(after, comp).mean()
        assert fast.before == full_before and fast.after == full_after
