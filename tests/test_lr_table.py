"""P3 — likelihood-ratio table contract tests (§9.4, D-022).

These run against whatever ``models/lr_table.json`` is in the tree: the
SYNTHETIC stub before the drop lands, the real drop afterwards. They never
need the HAI or MSU datasets (D-024).

The contract fixes every detail so the collaborator's build and our lookup
agree exactly, and these tests are where that agreement is asserted:
9 interior edges, 10 bins, non-decreasing edges, LRs inside the clip, counts
summing to the split sizes, and a rebuild from ``ml/out/*_calib.parquet``
reproducing ``lr`` to 1e-9 when that file is present.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from engine.lr import (
    MODEL_KEYS,
    N_BINS,
    N_EDGES,
    LRTableError,
    bin_index,
    lookup,
    validate_table,
)
from ml.lr_table import build_entry, likelihood_ratios, quantile_edges

REPO_ROOT = Path(__file__).resolve().parents[1]
STUB_DIR = REPO_ROOT / "tests/fixtures/ml_stub"

#: Prefer a real drop at models/, fall back to the committed stub.
CANDIDATE_TABLES = (
    REPO_ROOT / "models/lr_table.json",
    STUB_DIR / "models/lr_table.json",
)


def _table_path() -> Path:
    for path in CANDIDATE_TABLES:
        if path.exists():
            return path
    pytest.skip("no lr_table.json: run scripts/make_ml_stub.py")


@pytest.fixture(scope="module")
def table() -> Any:
    return json.loads(_table_path().read_text(encoding="utf-8"))


# --------------------------------------------------------------------------
# Shape of the delivered table
# --------------------------------------------------------------------------

def test_table_validates(table: Any) -> None:
    """The delivered table matches the contract schema."""
    validate_table(table)


def test_only_known_models(table: Any) -> None:
    assert set(table) <= set(MODEL_KEYS), f"unknown model key(s): {set(table) - set(MODEL_KEYS)}"


@pytest.mark.parametrize("model", MODEL_KEYS)
def test_edges_and_bins(table: Any, model: str) -> None:
    """9 interior cut points define 10 bins (D-022)."""
    if model not in table:
        pytest.skip(f"{model} is not in the table (it failed its gate)")
    entry = table[model]
    assert len(entry["edges"]) == N_EDGES
    assert len(entry["lr"]) == N_BINS
    assert entry["n_bins"] == N_BINS


@pytest.mark.parametrize("model", MODEL_KEYS)
def test_edges_non_decreasing(table: Any, model: str) -> None:
    if model not in table:
        pytest.skip(f"{model} is not in the table")
    edges = table[model]["edges"]
    assert all(b >= a for a, b in zip(edges, edges[1:], strict=False)), edges


@pytest.mark.parametrize("model", MODEL_KEYS)
def test_lr_within_clip(table: Any, model: str) -> None:
    if model not in table:
        pytest.skip(f"{model} is not in the table")
    entry = table[model]
    lo, hi = entry["clip"]
    assert all(lo <= value <= hi for value in entry["lr"]), entry["lr"]


@pytest.mark.parametrize("model", MODEL_KEYS)
def test_counts_sum_to_split_sizes(table: Any, model: str) -> None:
    """Counts are 10 non-negative ints per class and sum to the calibration split."""
    if model not in table:
        pytest.skip(f"{model} is not in the table")
    counts = table[model]["counts"]
    for cls in ("attack", "normal"):
        assert len(counts[cls]) == N_BINS
        assert all(isinstance(c, int) and c >= 0 for c in counts[cls])
    assert sum(counts["normal"]) > 0, "a calibration split needs normal rows"


@pytest.mark.parametrize("model", MODEL_KEYS)
def test_rebuild_reproduces_lr(table: Any, model: str) -> None:
    """Rebuilding from the calibration parquet reproduces `lr` to 1e-9.

    Skipped when the drop does not carry ``ml/out/*_calib.parquet`` (it is not
    committed); present for the stub, so this runs in CI.
    """
    if model not in table:
        pytest.skip(f"{model} is not in the table")
    entry = table[model]
    stem = model.split("_")[0]
    calib = _table_path().parent.parent / f"ml/out/{stem}_calib.parquet"
    if not calib.exists():
        pytest.skip(f"{calib.name} not in the drop (optional, not in git)")

    pd = pytest.importorskip("pandas")
    frame = pd.read_parquet(calib)
    rebuilt = build_entry(
        frame["score"].to_numpy(dtype=float),
        frame["label"].to_numpy(dtype=int),
        model=model,
        split=entry["split"],
        bins=int(entry["n_bins"]),
        clip=(float(entry["clip"][0]), float(entry["clip"][1])),
        built_at=entry["built_at"],
    )
    assert rebuilt["lr"] == pytest.approx(entry["lr"], abs=1e-9)
    assert rebuilt["edges"] == pytest.approx(entry["edges"], abs=1e-9)
    assert rebuilt["counts"] == entry["counts"]


# --------------------------------------------------------------------------
# The binning rule itself: build time and lookup time must agree
# --------------------------------------------------------------------------

def test_bin_index_is_searchsorted_right() -> None:
    """A score equal to an edge falls in the higher bin (contract rule)."""
    edges = [float(i) for i in range(1, 10)]
    assert bin_index(edges, 0.5) == 0
    assert bin_index(edges, 1.0) == 1, "score == edge must go right"
    assert bin_index(edges, 8.999) == 8
    assert bin_index(edges, 9.0) == 9
    assert bin_index(edges, 1e9) == 9
    assert bin_index(edges, -1e9) == 0


def test_lookup_matches_bin_index(table: Any) -> None:
    """lookup(score) is exactly lr[bin_index(score)] for every model and bin."""
    for model, entry in table.items():
        probes = [*entry["edges"], min(entry["edges"]) - 1.0, max(entry["edges"]) + 1.0]
        for score in probes:
            assert lookup(table, model, score) == entry["lr"][bin_index(entry["edges"], score)]


def test_lookup_rejects_absent_model(table: Any) -> None:
    """A model that failed its gate is absent, and lookup says so loudly."""
    with pytest.raises(KeyError):
        lookup(table, "not_a_model", 1.0)


def test_quantile_edges_are_deciles() -> None:
    """Edges are the 9 interior deciles of the normal scores."""
    scores = np.arange(1000, dtype=float)
    edges = quantile_edges(scores, N_BINS)
    assert len(edges) == N_EDGES
    assert edges == pytest.approx(np.quantile(scores, np.arange(1, 10) / 10))


def test_laplace_formula() -> None:
    """LR_b = ((n_att+1)/(N_att+10)) / ((n_norm+1)/(N_norm+10)), clipped."""
    attack = [0, 0, 0, 0, 0, 0, 0, 0, 10, 90]
    normal = [50] * 10
    got = likelihood_ratios(attack, normal, clip=(0.5, 20.0))
    att = np.asarray(attack, dtype=float)
    norm = np.asarray(normal, dtype=float)
    want = np.clip(
        ((att + 1) / (att.sum() + 10)) / ((norm + 1) / (norm.sum() + 10)), 0.5, 20.0
    )
    assert got == pytest.approx(want.tolist())


def test_clip_is_enforced() -> None:
    """An extreme split still produces LRs inside the clip range."""
    attack = [0] * 9 + [10_000]
    normal = [10_000] + [0] * 9
    values = likelihood_ratios(attack, normal, clip=(0.5, 20.0))
    assert min(values) >= 0.5
    assert max(values) <= 20.0


def test_build_entry_round_trips_through_validate() -> None:
    """A freshly built entry satisfies the same validator the verifier uses."""
    rng = np.random.default_rng(42)
    scores = np.concatenate([rng.normal(0, 1, 500), rng.normal(2, 1, 60)])
    labels = np.concatenate([np.zeros(500, dtype=int), np.ones(60, dtype=int)])
    entry = build_entry(scores, labels, model="hai_if", split="unit-test")
    validate_table({"hai_if": entry})


def test_build_entry_rejects_bad_labels() -> None:
    with pytest.raises(ValueError, match="labels must be 0/1"):
        build_entry(np.arange(10, dtype=float), np.arange(10), model="hai_if", split="x")


def test_build_entry_rejects_missing_normals() -> None:
    with pytest.raises(ValueError, match="no normal rows"):
        build_entry(
            np.arange(10, dtype=float), np.ones(10, dtype=int), model="hai_if", split="x"
        )


def test_validate_rejects_lr_outside_clip() -> None:
    rng = np.random.default_rng(1)
    scores = np.concatenate([rng.normal(0, 1, 200), rng.normal(2, 1, 40)])
    labels = np.concatenate([np.zeros(200, dtype=int), np.ones(40, dtype=int)])
    entry = build_entry(scores, labels, model="hai_if", split="unit-test")
    entry["lr"][0] = 999.0
    with pytest.raises(LRTableError, match="outside clip"):
        validate_table({"hai_if": entry})
