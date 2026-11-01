"""P5-1/P5-2: replay sources and the anomaly LR timeline (research.md §10.4; phase_5 tests)."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from cityrisk.config import load_assumptions
from engine.provenance import Badge
from engine.state import CityState
from engine.timeline import ThreatTimeline, kev_markers, posterior, threat_level
from ml.replay import HAIReplay, MSUReplay, SyntheticReplay, available, open_replay

ROOT = Path(__file__).resolve().parents[1]
STUB = ROOT / "tests" / "fixtures" / "ml_stub"
STUB_REPLAY = STUB / "data" / "city" / "replay"
REAL_REPLAY = ROOT / "data" / "city" / "replay"
TARGETS = json.loads((ROOT / "data" / "city" / "baseline" / "narrative.json").read_text())[
    "replay_targets"
]
BADGE = Badge("SYNTHETIC", "test")


@pytest.fixture(scope="module")
def demo() -> CityState:
    return CityState.from_dir(ROOT / "data" / "city" / "baseline", load_assumptions())


def _table(path: Path) -> dict[str, object]:
    return json.loads(path.read_text())


# ---- pure rules --------------------------------------------------------------------------------


@pytest.mark.parametrize("p", [0.001, 0.0098, 0.3, 0.6, 0.97])
def test_lr_update_monotone_odds(p: float) -> None:
    """LR > 1 never lowers the prior; LR < 1 never raises it; LR 1 leaves it."""
    for lr in (0.5, 0.9, 1.0, 2.0, 20.0):
        q = posterior(p, lr)
        assert (q >= p if lr >= 1 else q <= p) and 0.0 < q < 1.0
    assert posterior(p, 1.0) == pytest.approx(p)
    assert posterior(0.0, 20.0) == 0.0 and posterior(1.0, 0.5) == 1.0  # certainties stay


def test_threat_level_thresholds(demo: CityState) -> None:
    r = demo.assumptions.threat_level_ratios
    assert threat_level(1.0, r) == "baseline"
    assert threat_level(r.elevated, r) == "elevated"
    assert threat_level(r.high - 1e-9, r) == "elevated"
    assert threat_level(r.high, r) == "high"


def test_kev_markers_are_the_citys_kev_cves(demo: CityState) -> None:
    marks = kev_markers(demo)
    kev = {(v.cve_id, v.asset_id) for vs in demo.vulns.values() for v in vs if v.in_kev}
    assert {(m.cve_id, m.asset_id) for m in marks} == kev and marks
    assert [m.date_added for m in marks] == sorted(m.date_added for m in marks)


# ---- the timeline (common random numbers, D-019) -----------------------------------------------


def test_lr_update_monotone(demo: CityState) -> None:
    """With common random numbers, LR > 1 strictly raises the target's P and LR < 1 strictly
    lowers it (the HAI target has reach > 0); city risk never moves the other way (D-526)."""
    aid = TARGETS["hai"]
    for lr, direction in ((20.0, 1), (0.5, -1)):
        tl = ThreatTimeline(demo, None, 100)
        tl.lr_for = lambda model, score, lr=lr: lr  # type: ignore[method-assign]
        pt = tl.step("t0", aid, 0.0, "hai_if", 0, "test", BADGE)
        assert direction * (pt.p_after - pt.p_before) > 0
        assert direction * (pt.city_risk - tl.baseline) >= 0


def test_p_after_is_a_fresh_monte_carlo(demo: CityState) -> None:
    """p_after and city risk come from a Monte Carlo run with the updated prior, not from
    applying the LR to P (D-526)."""
    from engine.attack_mc import run
    from engine.risk import trial_impacts

    aid = "PWR-003"
    tl = ThreatTimeline(demo, None, 100)
    tl.lr_for = lambda model, score: 20.0  # type: ignore[method-assign]
    pt = tl.step("t0", aid, 0.0, "x", 1, "t", BADGE)
    st = demo.copy()
    st.override_p_local(aid, posterior(float(demo.p_local[demo.index[aid]]), 20.0))
    mc = run(st)
    assert (
        pt.p_after == float(mc.P[demo.index[aid]])
        and pt.p_before == float(tl.base_p[demo.index[aid]])
        and pt.p_after != pt.p_before
    )
    assert pt.city_risk == float(trial_impacts(st, mc.compromised).mean())


def test_threat_level_escalates_when_city_risk_rises(demo: CityState) -> None:
    """The level machinery reaches high: evidence on the power SCADA (reach > 0, downstream
    impact) lifts city risk about 5x with the default thresholds (D-519 option (e), D-526)."""
    tl = ThreatTimeline(demo, None, 100)
    tl.lr_for = lambda model, score: 20.0  # type: ignore[method-assign]
    pt = tl.step("t0", "PWR-003", 0.0, "x", 1, "t", BADGE)
    assert pt.city_risk / tl.baseline >= demo.assumptions.threat_level_ratios.high
    assert pt.threat_level == "high" == tl.level


def test_evidence_on_two_assets_combines(demo: CityState) -> None:
    tl = ThreatTimeline(demo, None, 100)
    lrs = iter([20.0, 1.0])
    tl.lr_for = lambda model, score: next(lrs)  # type: ignore[method-assign]
    a = tl.step("t0", "PWR-003", 0.0, "x", 1, "t", BADGE)
    b = tl.step("t1", TARGETS["hai"], 0.0, "x", 0, "t", BADGE)  # neutral evidence elsewhere
    assert b.city_risk == a.city_risk > tl.baseline  # the SCADA evidence is still applied


def test_clear_recomputes_from_remaining_evidence(demo: CityState) -> None:
    tl = ThreatTimeline(demo, None, 100)
    tl.lr_for = lambda model, score: 20.0  # type: ignore[method-assign]
    only_scada = tl.step("t0", "PWR-003", 0.0, "x", 1, "t", BADGE).city_risk
    tl.step("t1", "WTR-002", 0.0, "x", 1, "t", BADGE)
    tl.clear("WTR-002")
    assert tl.city_risk == only_scada and tl.level == "high" and set(tl.priors) == {"PWR-003"}
    assert "WTR-002" not in tl.recent


def test_lr_badge_follows_the_evidence_badge(demo: CityState) -> None:
    tl = ThreatTimeline(demo, None, 100)
    model_badge = Badge("MODEL", "hai_if: PR-AUC 0.217184 on test4-5")
    pt = tl.step("t0", TARGETS["hai"], 0.5, "hai_if", 0, "hai", model_badge)
    assert pt.badges["score"] == model_badge and pt.badges["lr"].kind == "MODEL"
    assert pt.badges["p_after"].kind == "GRAPH" and pt.badges["city_risk"].kind == "GRAPH"


def test_non_finite_score_is_refused(demo: CityState) -> None:
    tl = ThreatTimeline(demo, _table(ROOT / "models" / "lr_table.json"), 100)
    for bad in (float("nan"), float("inf")):
        with pytest.raises(ValueError, match="non-finite"):
            tl.step("t0", TARGETS["hai"], bad, "hai_if", 0, "hai", BADGE)
    assert not tl.priors


def test_rolling_max_window(demo: CityState) -> None:
    tl = ThreatTimeline(demo, None, 100)
    lrs = iter([20.0, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5])
    tl.lr_for = lambda model, score: next(lrs)  # type: ignore[method-assign]
    applied = [tl.step(f"t{k}", TARGETS["hai"], 0.0, "x", 0, "t", BADGE).lr for k in range(7)]
    window = demo.assumptions.lr_window_ticks
    assert applied[:window] == [20.0] * window and applied[window] == 0.5


def test_clear_restores_baseline(demo: CityState) -> None:
    tl = ThreatTimeline(demo, None, 100)
    tl.lr_for = lambda model, score: 20.0  # type: ignore[method-assign]
    tl.step("t0", TARGETS["msu"], 0.0, "msu_rf", 1, "t", BADGE)
    tl.clear(TARGETS["msu"])
    assert tl.level == "baseline" and tl.city_risk == tl.baseline and not tl.priors


def _attack_vs_normal(
    demo: CityState, replay_dir: Path, table: dict[str, object], normal_near_baseline: bool
) -> None:
    """research.md row Obj 6, stated per window (D-518): over a replay, the attack window's mean
    P for the mapped asset exceeds the normal window's by more than 2 SE, and the normal window's
    mean stays within 2 SE of the baseline (the rolling-max LR lifts some normal ticks)."""
    rep = open_replay(replay_dir, "hai", available(replay_dir, "hai")[0], TARGETS, table, 42)
    recs = list(rep.records())
    tl = ThreatTimeline(demo, table, len(recs) + 1)
    pts = [tl.step(r.ts, r.asset_id, r.score, r.model, r.label, "hai", BADGE) for r in recs]
    labels = np.array([r.label for r in recs])
    p_after = np.array([p.p_after for p in pts])
    p0 = float(tl.base_p[demo.index[TARGETS["hai"]]])
    se = float(np.sqrt(p0 * (1 - p0) / tl.trials))
    attack, normal = p_after[labels == 1].mean(), p_after[labels == 0].mean()
    assert labels.any() and attack > normal + 2 * se, (attack, normal, se)
    if normal_near_baseline:  # a claim about real calibration; the stub's table is synthetic
        assert normal <= p0 + 2 * se, (normal, p0, se)


def test_hai_attack_raises_p(demo: CityState) -> None:
    """Always on the contract stub (its own LR table)."""
    _attack_vs_normal(demo, STUB_REPLAY, _table(STUB / "models" / "lr_table.json"), False)


@pytest.mark.skipif(
    not list(REAL_REPLAY.glob("hai_*.parquet")),
    reason="real HAI replay files are local only (D-033): run make replay-data",
)
def test_hai_attack_raises_p_on_the_real_drop(demo: CityState) -> None:
    _attack_vs_normal(demo, REAL_REPLAY, _table(ROOT / "models" / "lr_table.json"), True)


# ---- replay sources ----------------------------------------------------------------------------


def test_replay_sources_read_the_contract_columns() -> None:
    hai = HAIReplay(STUB_REPLAY / "hai_test4.parquet", TARGETS["hai"])
    msu_file = sorted(STUB_REPLAY.glob("msu_*.parquet"))[0]
    msu = MSUReplay(msu_file, TARGETS["msu"])
    for rep, model in ((hai, "hai_if"), (msu, "msu_rf")):
        recs = list(rep.records())
        assert len(recs) == len(rep) > 0 and {r.model for r in recs} == {model}
        assert {r.label for r in recs} <= {0, 1} and recs[0].asset_id == rep.asset_id
        assert rep.badge().kind == "SYNTHETIC"  # the stub says so in its provenance column


def test_unknown_replay_file_lists_what_exists() -> None:
    with pytest.raises(FileNotFoundError, match="available"):
        open_replay(STUB_REPLAY, "hai", "nope", TARGETS, None, 42)


def test_synthetic_replay_is_labelled_and_synthetic() -> None:
    table = _table(ROOT / "models" / "lr_table.json")
    rep = open_replay(STUB_REPLAY, "synthetic", "", TARGETS, table, 42)  # type: ignore[arg-type]
    assert isinstance(rep, SyntheticReplay) and rep.badge().kind == "SYNTHETIC"
    recs = list(rep.records())
    assert any(r.label for r in recs) and not all(r.label for r in recs)
    again = [
        r.score
        for r in open_replay(
            STUB_REPLAY,
            "synthetic",
            "",
            TARGETS,
            table,  # type: ignore[arg-type]
            42,
        ).records()
    ]
    assert again == [r.score for r in recs]  # seeded


def test_failed_gate_gives_synthetic_badge(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A real (non-stub) file shows MODEL only while its model's gate passed (D-526)."""
    import pandas as pd

    import ml.replay as replay_mod

    frame = pd.read_parquet(STUB_REPLAY / "hai_test4.parquet").drop(columns=["provenance"])
    path = tmp_path / "hai_real.parquet"
    frame.to_parquet(path)
    rep = HAIReplay(path, TARGETS["hai"])
    monkeypatch.setattr(replay_mod, "model_badge", lambda name: Badge("MODEL", f"{name}: ok"))
    assert rep.badge().kind == "MODEL"
    monkeypatch.setattr(replay_mod, "model_badge", lambda name: None)
    assert rep.badge().kind == "SYNTHETIC" and "no passed gate" in rep.badge().detail


def test_non_finite_scores_rejected_at_open(tmp_path: Path) -> None:
    import pandas as pd

    frame = pd.read_parquet(STUB_REPLAY / "hai_test4.parquet")
    frame.loc[5, "score"] = float("nan")
    path = tmp_path / "hai_bad.parquet"
    frame.to_parquet(path)
    with pytest.raises(ValueError, match="non-finite"):
        HAIReplay(path, TARGETS["hai"])


@pytest.mark.skipif(
    not list(REAL_REPLAY.glob("msu_*.parquet")),
    reason="real MSU replay files are local only (D-033): run make replay-data",
)
def test_msu_attack_above_normal_on_the_real_drop(demo: CityState) -> None:
    """MSU evidence is directional only (gap 1.2-1.5 SE, D-518): attack rows raise the MSU
    target's P above normal rows on average, on every held-out file."""
    table = _table(ROOT / "models" / "lr_table.json")
    for file in available(REAL_REPLAY, "msu"):
        rep = open_replay(REAL_REPLAY, "msu", file, TARGETS, table, 42)
        recs = list(rep.records())
        tl = ThreatTimeline(demo, table, len(recs) + 1)
        pts = [tl.step(r.ts, r.asset_id, r.score, r.model, r.label, "msu", BADGE) for r in recs]
        labels = np.array([r.label for r in recs])
        p_after = np.array([p.p_after for p in pts])
        assert p_after[labels == 1].mean() > p_after[labels == 0].mean(), file


def test_committed_replay_matches_the_drop_and_carries_attribution() -> None:
    """D-528, D-529: the committed HAI and MSU series are byte-identical to the verified drop
    (sha256 in models/README.md) and the replay README credits both datasets."""
    import hashlib
    import subprocess

    readme = (ROOT / "models" / "README.md").read_text()
    tracked = subprocess.run(
        ["git", "ls-files", "data/city/replay"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    parquet = sorted(Path(t).name for t in tracked if t.endswith(".parquet"))
    assert parquet == [
        "hai_test4.parquet",
        "hai_test5.parquet",
        "msu_data10.parquet",
        "msu_data4.parquet",
        "msu_data5.parquet",
    ]
    for name in parquet:
        digest = hashlib.sha256((REAL_REPLAY / name).read_bytes()).hexdigest()
        assert digest in readme, f"{name} differs from the verified drop"
    credits = (REAL_REPLAY / "README.md").read_text()
    assert "CC BY-SA 4.0" in credits and "10.1145/3474718.3474719" in credits  # HAI
    assert "10.1109/TII.2015.2420951" in credits and "10.1109/TSG.2015.2409775" in credits  # MSU
