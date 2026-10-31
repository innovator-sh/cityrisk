"""P3 — the results record must not drift from the drop it describes.

`docs/RESULTS_P3_ML.md` is what the demo and the write-up quote, so a number
there that no longer matches the artefacts is worse than no record at all.
These tests re-derive the headline figures from whichever drop is present and
assert the document still states them.

The drop itself is git-ignored (dataset-derived, D-033), so these tests skip
when it is absent — in CI, and for anyone who has not unpacked it.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
DOC_PATH = REPO_ROOT / "docs/RESULTS_P3_ML.md"

#: Where an unpacked drop may sit: the repo root after a swap-in, or the kept copy.
DROP_CANDIDATES = (
    REPO_ROOT,
    REPO_ROOT / "data/external/p3_drop_20261031",
)


def _drop_dir() -> Path:
    for candidate in DROP_CANDIDATES:
        if (candidate / "ml/out/hai_metrics.json").exists():
            return candidate
    pytest.skip("no unpacked ML drop present (it is git-ignored)")


@pytest.fixture(scope="module")
def doc() -> str:
    if not DOC_PATH.exists():
        pytest.skip("docs/RESULTS_P3_ML.md is absent")
    return DOC_PATH.read_text(encoding="utf-8")


def _load(name: str) -> Any:
    return json.loads((_drop_dir() / name).read_text(encoding="utf-8"))


def test_document_exists(doc: str) -> None:
    assert "P3 — ML results record" in doc


def test_not_for_operational_use(doc: str) -> None:
    """The record is quoted in a presentation; the limit must travel with it."""
    assert "Not for operational use" in doc


@pytest.mark.parametrize(
    "key", ["value", "positive_rate", "recall_at_precision_0.5"]
)
def test_hai_metrics_are_quoted(doc: str, key: str) -> None:
    metrics = _load("ml/out/hai_metrics.json")
    assert str(metrics[key]) in doc, f"hai {key} = {metrics[key]} is not in the document"


@pytest.mark.parametrize(
    "key", ["value", "attack_pr_auc", "attack_positive_rate"]
)
def test_msu_metrics_are_quoted(doc: str, key: str) -> None:
    metrics = _load("ml/out/msu_metrics.json")
    assert str(metrics[key]) in doc, f"msu {key} = {metrics[key]} is not in the document"


@pytest.mark.parametrize("key", ["value", "base_rate", "recall_at_precision_0.5"])
def test_cve_metrics_are_quoted(doc: str, key: str) -> None:
    path = _drop_dir() / "ml/out/cve_metrics.json"
    if not path.exists():
        pytest.skip("drop carries no CVE model")
    metrics = json.loads(path.read_text(encoding="utf-8"))
    assert str(metrics[key]) in doc, f"cve {key} = {metrics[key]} is not in the document"


def test_cve_has_no_post_publication_feature(doc: str) -> None:
    """The record must state the feature count, and the features must be clean."""
    path = _drop_dir() / "ml/out/cve_splits.json"
    if not path.exists():
        pytest.skip("drop carries no CVE model")
    splits = json.loads(path.read_text(encoding="utf-8"))
    leaky = [f for f in splits["features"] if "epss" in f.lower() or "kev" in f.lower()]
    assert not leaky, f"CVE features leak a post-publication signal: {leaky}"
    assert str(len(splits["features"])) in doc
    assert splits["train_published_max"] in doc
    assert splits["test_published_min"] in doc


def test_gate_results_are_stated(doc: str) -> None:
    """A passed gate must be recorded as PASSED, and a failed one never as passed."""
    for name in ("hai", "msu"):
        metrics = _load(f"ml/out/{name}_metrics.json")
        if metrics["gate_passed"]:
            assert "PASSED" in doc
        else:
            assert "FAILED" in doc, f"{name} failed its gate; the document must say so"


def test_hai_lift_is_arithmetically_right(doc: str) -> None:
    """The headline "27.3x" must be the real ratio, not a rounded-up claim."""
    metrics = _load("ml/out/hai_metrics.json")
    lift = metrics["value"] / metrics["positive_rate"]
    assert f"{lift:.1f}×" in doc, f"stated lift does not match {lift:.1f}x"


def test_feature_tags_are_listed(doc: str) -> None:
    splits = _load("ml/out/hai_splits.json")
    for tag in splits["feature_tags"]:
        assert tag in doc, f"feature tag {tag} is not recorded"
    assert str(splits["n_tags_loaded"]) in doc


def test_held_out_files_are_listed(doc: str) -> None:
    splits = _load("ml/out/msu_splits.json")
    for file_id in splits["test_files"]:
        assert file_id in doc, f"held-out file {file_id} is not recorded"


def test_marker_classes_match_the_data(doc: str) -> None:
    """The missing NoEvent class is a limitation that must be disclosed."""
    splits = _load("ml/out/msu_splits.json")
    if "NoEvent" not in splits["marker_values"]:
        assert "no `NoEvent`" in doc or "No `NoEvent`" in doc, (
            "the mirror has no NoEvent rows; the document must disclose it"
        )


def test_lr_table_figures_are_quoted(doc: str) -> None:
    table = _load("models/lr_table.json")
    for model, entry in table.items():
        assert entry["built_at"] in doc, f"{model} built_at is not recorded"
        assert f"{round(entry['lr'][-1], 2)}" in doc, f"{model} top LR is not recorded"


def test_environment_is_recorded(doc: str) -> None:
    env = _load("models/ENV.json")
    for key in ("python", "numpy", "pandas", "scikit_learn", "xgboost"):
        assert str(env[key]) in doc, f"{key} {env[key]} is not recorded"


def test_quoted_hashes_match_the_live_files(doc: str) -> None:
    """Every sha256 the record lists must still be the file's actual hash.

    The record's provenance table is what identifies *which* artefacts produced
    the quoted numbers, so a stale hash there makes the whole table untrustworthy.
    Rows naming a file that is not present (the git-ignored parquet, in a clean
    clone) are skipped rather than failed.
    """
    import hashlib
    import re

    checked = 0
    for match in re.finditer(r"\| `([^`]+)` \| `([0-9a-f]{16})…` \| ([\d,]+) \|", doc):
        rel, quoted_hash, quoted_size = match.group(1), match.group(2), match.group(3)
        path = REPO_ROOT / rel
        if not path.exists():
            continue
        actual = hashlib.sha256(path.read_bytes()).hexdigest()[:16]
        assert actual == quoted_hash, f"{rel}: record says {quoted_hash}, file is {actual}"
        assert f"{path.stat().st_size:,}" == quoted_size, (
            f"{rel}: record says {quoted_size} bytes, file is {path.stat().st_size:,}"
        )
        checked += 1
    if checked == 0:
        pytest.skip("no artefacts from the record are present in this checkout")


def test_limitations_section_is_present(doc: str) -> None:
    """Honest limits are part of the record, not an optional extra."""
    assert "Known limitations" in doc
    for expected in ("Korean testbed", "novelty", "P4 feeders", "licence"):
        assert expected in doc, f"limitation {expected!r} is not stated"
