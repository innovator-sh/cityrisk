"""P3 — split-leakage tests (§8.1, §8.2, §9.1; E3, E14, D-014, D-024).

These assert the claims ``models/splits.json`` makes, so a drop is checkable
in CI without ever shipping the HAI, MSU or NVD datasets (D-024). They run
against the SYNTHETIC stub until the real drop lands.

The two tests the Phase 3 guide names by path are
:func:`test_msu_group_split` and :func:`test_time_split_no_leak`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from ml.common.splits import (
    FORBIDDEN_CVE_FEATURE_SUBSTRINGS,
    HAI_ROLES,
    assert_disjoint,
    check_cve_features,
    check_cve_time_split,
    check_hai_roles,
    check_msu_group_split,
    group_split_is_clean,
)
from ml.common.windows import make_windows, window_bounds

REPO_ROOT = Path(__file__).resolve().parents[1]
STUB_DIR = REPO_ROOT / "tests/fixtures/ml_stub"

CANDIDATE_SPLITS = (
    REPO_ROOT / "models/splits.json",
    STUB_DIR / "models/splits.json",
)


def _splits_path() -> Path:
    for path in CANDIDATE_SPLITS:
        if path.exists():
            return path
    pytest.skip("no splits.json: run scripts/make_ml_stub.py")


@pytest.fixture(scope="module")
def splits() -> Any:
    return json.loads(_splits_path().read_text(encoding="utf-8"))


# --------------------------------------------------------------------------
# HAI — fixed file roles, never mixed (§8.1)
# --------------------------------------------------------------------------

def test_hai_roles_are_the_fixed_split(splits: Any) -> None:
    hai = splits.get("hai")
    if hai is None:
        pytest.skip("drop carries no hai split")
    check_hai_roles(hai)


def test_hai_sides_are_disjoint(splits: Any) -> None:
    """The LR calibration files must never overlap the held-out test files."""
    hai = splits.get("hai")
    if hai is None:
        pytest.skip("drop carries no hai split")
    assert_disjoint(fit=hai["fit"], calib=hai["calib"], test=hai["test"])


def test_hai_tag_count_is_2103(splits: Any) -> None:
    """Reject the wrong HAI release: 86 process tags is 22.04/23.05, not 21.03 (E14).

    The documented 21.03 count is 78, but mirrors package the bookkeeping
    columns differently and one delivered drop reported 79 while being
    unmistakably 21.03 (no `attack_P4`, and `time` plus four attack labels as
    the only non-tag columns). E14's purpose is catching the *wrong release*,
    whose process layout differs and whose P3 is not this P3, so the assertion
    is on that signal rather than on an exact count (D-303). The feature list
    actually used is recorded in `splits.json` either way.
    """
    hai = splits.get("hai")
    if hai is None or "n_tags_loaded" not in hai:
        pytest.skip("drop records no tag count")
    n_tags = int(hai["n_tags_loaded"])
    assert n_tags < 86, (
        f"{n_tags} process tags: that is HAI 22.04/23.05, whose P3 is a different "
        "process. Attach hai-21.03 (E14)."
    )
    assert n_tags >= 70, (
        f"only {n_tags} process tags: too few for HAI 21.03 (documented 78); "
        "check the loader and the attached release"
    )


def test_hai_features_come_from_p3_and_p4(splits: Any) -> None:
    """Features are the P3 process tags plus named P4 feeders (§8.1 step 2)."""
    hai = splits.get("hai")
    if hai is None or not hai.get("feature_tags"):
        pytest.skip("drop records no feature tags")
    tags = hai["feature_tags"]
    assert all(t.startswith(("P3_", "P4_")) for t in tags), (
        f"unexpected tags: {[t for t in tags if not t.startswith(('P3_', 'P4_'))][:5]}"
    )
    assert any(t.startswith("P3_") for t in tags), "no P3 tags: P3 is the water-treatment process"


# --------------------------------------------------------------------------
# MSU — split by file, never by row (§8.2, D-014)
# --------------------------------------------------------------------------

def test_msu_group_split(splits: Any) -> None:
    """No file appears on both sides of the MSU split.

    Named by the Phase 3 guide. Rows are autocorrelated, so a random row split
    would leak; and the LR calibration files must be disjoint from the files
    P5 replays (D-014).
    """
    msu = splits.get("msu")
    if msu is None:
        pytest.skip("drop carries no msu split")
    check_msu_group_split(msu["train_files"], msu["test_files"])
    assert not set(msu["train_files"]) & set(msu["test_files"])


def test_msu_marker_map_covers_every_value(splits: Any) -> None:
    """Every raw marker string maps to one of the three canonical classes."""
    msu = splits.get("msu")
    if msu is None:
        pytest.skip("drop carries no msu split")
    mapping = msu.get("marker_map", {})
    for raw in msu.get("marker_values", []):
        assert raw in mapping, f"marker {raw!r} has no mapping"
        assert mapping[raw] in {"Attack", "Natural", "NoEvent"}, mapping[raw]


def test_msu_replay_files_are_the_held_out_ones(splits: Any) -> None:
    """The replayed files are the held-out files, not the calibration ones (D-014)."""
    msu = splits.get("msu")
    if msu is None:
        pytest.skip("drop carries no msu split")
    replay_dir = _splits_path().parent.parent / "data/city/replay"
    if not replay_dir.exists():
        pytest.skip("drop carries no replay files (not in git, D-033)")
    replayed = {p.stem.removeprefix("msu_") for p in replay_dir.glob("msu_*.parquet")}
    if not replayed:
        pytest.skip("no MSU replay files in the drop")
    assert not replayed & set(msu["train_files"]), (
        f"replayed files {sorted(replayed & set(msu['train_files']))} are also calibration files"
    )


# --------------------------------------------------------------------------
# CVE — strict time split, no post-publication signal (§9.1, E3)
# --------------------------------------------------------------------------

def test_time_split_no_leak(splits: Any) -> None:
    """max(train.published) < min(test.published), and EPSS is not a feature.

    Named by the Phase 3 guide. A k-fold here would train on the future (E3).
    """
    cve = splits.get("cve")
    if cve is None:
        pytest.skip("drop carries no cve split")
    check_cve_time_split(cve["train_published_max"], cve["test_published_min"])
    assert cve["train_published_max"] < cve["test_published_min"]
    check_cve_features(cve.get("features", []))
    for feature in cve.get("features", []):
        assert "epss" not in feature.lower(), f"EPSS feature leaked: {feature}"
        assert "kev" not in feature.lower(), f"KEV feature leaked: {feature}"


def test_cve_label_is_the_365_day_rule(splits: Any) -> None:
    cve = splits.get("cve")
    if cve is None:
        pytest.skip("drop carries no cve split")
    assert "365" in str(cve.get("label", "")), cve.get("label")


def test_cve_base_rate_is_plausible(splits: Any) -> None:
    """E7 expects roughly 0.55%; flag anything wildly off as a label bug."""
    cve = splits.get("cve")
    if cve is None or "base_rate" not in cve:
        pytest.skip("drop records no base rate")
    assert 0.0 < cve["base_rate"] < 0.1, (
        f"base rate {cve['base_rate']} is implausible for the KEV-within-365-days label (E7)"
    )


# --------------------------------------------------------------------------
# The guards themselves
# --------------------------------------------------------------------------

def test_assert_disjoint_catches_overlap() -> None:
    with pytest.raises(ValueError, match="share"):
        assert_disjoint(a=["f1", "f2"], b=["f2"])


def test_group_split_is_clean() -> None:
    assert group_split_is_clean(["a", "b"], ["c"])
    assert not group_split_is_clean(["a", "b"], ["b"])


def test_check_hai_roles_rejects_a_mixed_split() -> None:
    with pytest.raises(ValueError):
        check_hai_roles({
            "fit": list(HAI_ROLES["fit"]),
            "calib": ["test1", "test2", "test3"],
            "test": ["test3", "test5"],  # test3 is also a calibration file
        })


def test_check_msu_group_split_rejects_a_shared_file() -> None:
    with pytest.raises(ValueError, match="share"):
        check_msu_group_split(["f1", "f2"], ["f2"])


def test_check_cve_time_split_rejects_overlap() -> None:
    with pytest.raises(ValueError, match="leaks"):
        check_cve_time_split("2024-06-01", "2024-01-01")


@pytest.mark.parametrize("feature", ["epss_score", "EPSS", "kev_dateAdded", "in_kev"])
def test_check_cve_features_rejects_post_publication_signals(feature: str) -> None:
    with pytest.raises(ValueError, match="post-publication"):
        check_cve_features(["cvss_base", feature])


def test_forbidden_substrings_are_lowercase() -> None:
    """The guard lowercases its input, so the tokens must be lowercase to match."""
    assert all(t == t.lower() for t in FORBIDDEN_CVE_FEATURE_SUBSTRINGS)


# --------------------------------------------------------------------------
# Windows must not straddle a file boundary
# --------------------------------------------------------------------------

def test_windows_never_straddle_a_file() -> None:
    """Every window lies inside the series it was built from."""
    bounds = window_bounds(300, 60, 10)
    assert bounds[0] == (0, 60)
    assert bounds[-1] == (240, 300)
    assert all(end <= 300 for _, end in bounds)


def test_window_label_is_the_max_over_the_window() -> None:
    """A window containing any attack sample is positive (§8.1 step 2)."""
    import numpy as np

    values = np.zeros((120, 2))
    labels = np.zeros(120, dtype=int)
    labels[65] = 1  # a single attack sample inside the second window
    out = make_windows(values, labels, size=60, stride=10)
    positive = [i for i, v in enumerate(out["labels"]) if v == 1]
    assert positive, "a window containing an attack sample must be labelled 1"
    for index in positive:
        start = index * 10
        assert start <= 65 < start + 60


def test_window_timestamp_is_the_window_end() -> None:
    import numpy as np

    values = np.zeros((120, 1))
    stamps = np.arange(120)
    out = make_windows(values, size=60, stride=10, timestamps=stamps)
    assert out["ts"][0] == 59
    assert out["ts"][-1] == 119
