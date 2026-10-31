"""Likelihood-ratio table lookup (research.md §9.4, §10.4; D-022).

Pure Python + numpy. Imports nothing from `api/`, `web/`, `llm/` or `ml/`
(architecture invariant, D-029): P5 calls `lookup()` on a table loaded from
`models/lr_table.json`, and never loads a joblib model (D-025).

The binning rule is fixed by the Phase 3 delivery contract so that the
collaborator's build-time binning and our lookup-time binning agree exactly:

* ``edges`` holds **9 interior cut points** (non-decreasing) defining **10 bins**;
* the bin index of a score is ``numpy.searchsorted(edges, score, side="right")``,
  giving 0..9, used at build time *and* at lookup time.

research.md §9.4 says "10 quantile bin edges"; the contract's 9-edges/10-bins
reading is the resolved one (D-022). Ties simply leave a bin empty.
"""

from __future__ import annotations

from typing import Any, Final

import numpy as np

#: Number of bins in a contract-conformant table (``config/assumptions.yaml: lr_bins``).
N_BINS: Final = 10

#: Number of interior cut points: one fewer than the bin count.
N_EDGES: Final = N_BINS - 1

#: Models the contract may carry a table for.
MODEL_KEYS: Final = ("hai_if", "msu_rf")

#: Fields every per-model entry must define.
REQUIRED_FIELDS: Final = (
    "model",
    "score",
    "split",
    "n_bins",
    "clip",
    "edges",
    "lr",
    "counts",
    "built_at",
)


class LRTableError(ValueError):
    """A likelihood-ratio table does not match the delivery contract."""


def bin_index(edges: Any, score: float) -> int:
    """Return the contract bin index ``0..len(edges)`` of ``score``.

    Uses ``searchsorted(..., side="right")``, the rule fixed by the contract
    for both build time and lookup time (D-022).
    """
    return int(np.searchsorted(np.asarray(edges, dtype=float), float(score), side="right"))


def bin_indices(edges: Any, scores: Any) -> Any:
    """Vectorised :func:`bin_index` for an array of scores."""
    return np.searchsorted(np.asarray(edges, dtype=float), np.asarray(scores, dtype=float),
                           side="right")


def validate_entry(entry: Any, model: str) -> None:
    """Raise :class:`LRTableError` unless ``entry`` is a contract-conformant table.

    Checks the shape invariants our tests and `make ml-verify` both assert:
    9 non-decreasing edges, 10 LRs, every LR inside ``clip``, and counts that
    are 10 non-negative integers per class.
    """
    if not isinstance(entry, dict):
        raise LRTableError(f"{model}: entry must be an object, got {type(entry).__name__}")

    missing = [f for f in REQUIRED_FIELDS if f not in entry]
    if missing:
        raise LRTableError(f"{model}: missing field(s) {', '.join(missing)}")

    n_bins = entry["n_bins"]
    if n_bins != N_BINS:
        raise LRTableError(f"{model}: n_bins must be {N_BINS}, got {n_bins!r}")

    edges = entry["edges"]
    lr = entry["lr"]
    for field, value, want in (("edges", edges, N_EDGES), ("lr", lr, N_BINS)):
        if not isinstance(value, list) or len(value) != want:
            got = len(value) if isinstance(value, list) else type(value).__name__
            raise LRTableError(f"{model}: {field} must be {want} floats, got {got}")

    edge_vals = [float(e) for e in edges]
    if any(edge_vals[i + 1] < edge_vals[i] for i in range(len(edge_vals) - 1)):
        raise LRTableError(f"{model}: edges must be non-decreasing, got {edge_vals}")

    clip = entry["clip"]
    if not isinstance(clip, list) or len(clip) != 2:
        raise LRTableError(f"{model}: clip must be a [lo, hi] pair, got {clip!r}")
    lo, hi = float(clip[0]), float(clip[1])
    if not lo < hi:
        raise LRTableError(f"{model}: clip must be ordered lo < hi, got [{lo}, {hi}]")

    for i, value in enumerate(lr):
        v = float(value)
        if not lo <= v <= hi:
            raise LRTableError(f"{model}: lr[{i}] = {v} outside clip [{lo}, {hi}]")

    counts = entry["counts"]
    if not isinstance(counts, dict) or set(counts) != {"attack", "normal"}:
        raise LRTableError(f"{model}: counts must hold exactly 'attack' and 'normal'")
    for cls in ("attack", "normal"):
        series = counts[cls]
        if not isinstance(series, list) or len(series) != N_BINS:
            raise LRTableError(f"{model}: counts.{cls} must be {N_BINS} ints")
        for i, c in enumerate(series):
            if isinstance(c, bool) or not isinstance(c, int):
                raise LRTableError(f"{model}: counts.{cls}[{i}] must be an int, got {c!r}")
            if c < 0:
                raise LRTableError(f"{model}: counts.{cls}[{i}] must be >= 0, got {c}")


def validate_table(table: Any) -> None:
    """Validate every per-model entry in a loaded ``lr_table.json``.

    A model that failed its gate is *left out* of the file rather than written
    with a warning, so an absent key is valid; an unknown key is not.
    """
    if not isinstance(table, dict):
        raise LRTableError(f"lr_table must be an object, got {type(table).__name__}")
    unknown = sorted(set(table) - set(MODEL_KEYS))
    if unknown:
        raise LRTableError(f"unknown model key(s): {', '.join(unknown)}")
    for model, entry in table.items():
        validate_entry(entry, model)
        if entry["model"] != model:
            raise LRTableError(f"{model}: entry 'model' field says {entry['model']!r}")


def lookup(table: Any, model: str, score: float) -> float:
    """Return the clipped likelihood ratio for ``score`` under ``model``.

    This is the function P5 calls (`engine.lr.lookup(table, model, score) -> lr`).
    Raises :class:`KeyError` when the model has no table, which is the signal
    that it failed its gate and no `MODEL` badge may be shown.
    """
    if model not in table:
        raise KeyError(
            f"no likelihood-ratio table for {model!r}; it failed its gate "
            f"or the drop has not landed (available: {sorted(table) or 'none'})"
        )
    entry = table[model]
    idx = bin_index(entry["edges"], score)
    return float(entry["lr"][idx])
