"""Build ``models/lr_table.json`` from a scored, labelled calibration split (§9.4, D-022).

CLI (Phase 3 step P3-4)::

    python -m ml.lr_table build --calib ml/out/hai_calib.parquet \
        --model hai_if --bins 10 --clip 0.5 20 --out models/lr_table.json

Every detail of the binning is fixed by the delivery contract so that this
build and `engine.lr.lookup` agree exactly:

* ``edges = numpy.quantile(normal_calib_scores, [0.1, ..., 0.9])`` -- **9
  interior cut points**, non-decreasing, defining **10 bins**;
* bin index = ``numpy.searchsorted(edges, score, side="right")`` -> 0..9;
* ``LR_b = ((n_att,b + 1)/(N_att + 10)) / ((n_norm,b + 1)/(N_norm + 10))`` (Laplace);
* clip to ``[0.5, 20]``.

Quantile edges come from the **normal** scores only. A model that fails its
gate is left out of the file, never written with a warning: pass only the
models that passed.

This module is collaborator-side tooling. The engine never imports it
(architecture invariant); the shared binning constants live in `engine.lr`.
"""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

# Build-time and lookup-time binning must be the same code, not two copies.
from engine.lr import N_BINS, N_EDGES, bin_indices, validate_entry

#: Score-convention strings recorded in the table, per the contract.
SCORE_CONVENTION = {
    "hai_if": "-score_samples (higher = more anomalous)",
    "msu_rf": "P(Attack) smoothed with a trailing 10-row mean",
}


def quantile_edges(normal_scores: Any, n_bins: int = N_BINS) -> list[float]:
    """Return the ``n_bins - 1`` interior quantile cut points of ``normal_scores``.

    For the contract default of 10 bins this is ``[0.1, 0.2, ..., 0.9]``:
    9 cut points. numpy may emit equal neighbours on a degenerate score
    distribution; that is allowed (non-decreasing) and simply leaves a bin
    empty.
    """
    scores = np.asarray(normal_scores, dtype=float)
    if scores.size == 0:
        raise ValueError("cannot build quantile edges from an empty normal split")
    probs = np.arange(1, n_bins) / n_bins
    edges = np.quantile(scores, probs)
    return [float(e) for e in np.maximum.accumulate(edges)]


def bin_counts(edges: Any, scores: Any, n_bins: int = N_BINS) -> list[int]:
    """Count how many ``scores`` fall in each of the ``n_bins`` contract bins."""
    idx = bin_indices(edges, scores)
    counts = np.bincount(np.asarray(idx, dtype=int), minlength=n_bins)
    return [int(c) for c in counts]


def likelihood_ratios(
    n_attack: list[int],
    n_normal: list[int],
    clip: tuple[float, float] = (0.5, 20.0),
    n_bins: int = N_BINS,
) -> list[float]:
    """Laplace-smoothed, clipped likelihood ratio per bin (§9.4).

    ``LR_b = ((n_att,b + 1)/(N_att + n_bins)) / ((n_norm,b + 1)/(N_norm + n_bins))``
    """
    att = np.asarray(n_attack, dtype=float)
    norm = np.asarray(n_normal, dtype=float)
    p_att = (att + 1.0) / (att.sum() + n_bins)
    p_norm = (norm + 1.0) / (norm.sum() + n_bins)
    lr = np.clip(p_att / p_norm, clip[0], clip[1])
    return [float(v) for v in lr]


def build_entry(
    scores: Any,
    labels: Any,
    model: str,
    split: str,
    bins: int = N_BINS,
    clip: tuple[float, float] = (0.5, 20.0),
    built_at: str | None = None,
) -> dict[str, Any]:
    """Build one contract-conformant ``lr_table.json`` entry.

    ``labels`` is 1 for the positive (attack) class and 0 for the negative
    class. For MSU the positive class is ``Attack`` and the negative class is
    ``Natural + NoEvent``.
    """
    score_arr = np.asarray(scores, dtype=float)
    label_arr = np.asarray(labels).astype(int)
    if score_arr.shape != label_arr.shape:
        raise ValueError(f"scores {score_arr.shape} and labels {label_arr.shape} differ in shape")
    if score_arr.size == 0:
        raise ValueError("calibration split is empty")
    bad = set(np.unique(label_arr)) - {0, 1}
    if bad:
        raise ValueError(f"labels must be 0/1, found {sorted(bad)}")

    normal = score_arr[label_arr == 0]
    attack = score_arr[label_arr == 1]
    if normal.size == 0:
        raise ValueError("calibration split has no normal rows; cannot form quantile edges")

    edges = quantile_edges(normal, bins)
    counts_attack = bin_counts(edges, attack, bins)
    counts_normal = bin_counts(edges, normal, bins)

    entry: dict[str, Any] = {
        "model": model,
        "score": SCORE_CONVENTION.get(model, "model score"),
        "split": split,
        "n_bins": bins,
        "clip": [float(clip[0]), float(clip[1])],
        "edges": edges,
        "lr": likelihood_ratios(counts_attack, counts_normal, clip, bins),
        "counts": {"attack": counts_attack, "normal": counts_normal},
        "built_at": built_at or datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    validate_entry(entry, model)  # fail here, not in our verifier
    return entry


def load_calib(path: Path) -> tuple[Any, Any]:
    """Read ``score`` and ``label`` columns from a calibration parquet file."""
    import pandas as pd

    frame = pd.read_parquet(path)
    missing = {"score", "label"} - set(frame.columns)
    if missing:
        raise ValueError(f"{path}: calibration file needs columns {sorted(missing)}")
    return frame["score"].to_numpy(dtype=float), frame["label"].to_numpy(dtype=int)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ml.lr_table", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    build = sub.add_parser("build", help="build or update models/lr_table.json")
    build.add_argument("--calib", type=Path, required=True, help="scored, labelled parquet")
    build.add_argument("--model", required=True, choices=sorted(SCORE_CONVENTION))
    build.add_argument("--split", required=True, help="split name recorded in the table")
    build.add_argument("--bins", type=int, default=N_BINS)
    build.add_argument("--clip", type=float, nargs=2, default=[0.5, 20.0], metavar=("LO", "HI"))
    build.add_argument("--out", type=Path, default=Path("models/lr_table.json"))
    args = parser.parse_args(argv)

    scores, labels = load_calib(args.calib)
    entry = build_entry(
        scores, labels, model=args.model, split=args.split,
        bins=args.bins, clip=(args.clip[0], args.clip[1]),
    )

    # Merge, so building hai_if then msu_rf leaves both in the file.
    table: dict[str, Any] = {}
    if args.out.exists():
        table = json.loads(args.out.read_text(encoding="utf-8"))
    table[args.model] = entry
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(table, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    n_att = sum(entry["counts"]["attack"])
    n_norm = sum(entry["counts"]["normal"])
    print(f"{args.model}: wrote {args.out} ({n_att} attack / {n_norm} normal rows, "
          f"{N_EDGES} edges, {args.bins} bins)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
