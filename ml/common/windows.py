"""Sliding windows and per-tag summary statistics for ICS time series (§8.1, P3-1).

Used by the HAI anomaly detector: a 60 s window with a 10 s stride, summarised
per tag by mean / std / min / max / (last - first). The window label is the max
of the label column over the window, so a window containing any attack sample
is positive.

Keep this deterministic and free of model code: the same function produces the
features behind the calibration scores, the LR table and the replay files
(delivery contract, "Score convention").
"""

from __future__ import annotations

from typing import Any

import numpy as np

#: Per-tag statistics, in the fixed order used to name feature columns.
STATS = ("mean", "std", "min", "max", "delta")


def window_bounds(n_rows: int, size: int, stride: int) -> list[tuple[int, int]]:
    """Return ``[start, end)`` row ranges for every full window.

    Trailing rows that cannot fill a whole window are dropped, so every window
    summarises exactly ``size`` samples.
    """
    if size <= 0 or stride <= 0:
        raise ValueError(f"size and stride must be positive, got size={size}, stride={stride}")
    return [(s, s + size) for s in range(0, max(0, n_rows - size + 1), stride)]


def summarise(block: Any) -> Any:
    """Summarise one window block of shape ``(size, n_tags)`` into ``(n_tags * 5,)``.

    Statistics per tag, in :data:`STATS` order: mean, std, min, max and
    ``last - first`` (the within-window drift).
    """
    arr = np.asarray(block, dtype=float)
    if arr.ndim != 2:
        raise ValueError(f"window block must be 2-D (rows, tags), got shape {arr.shape}")
    parts = (
        arr.mean(axis=0),
        arr.std(axis=0),
        arr.min(axis=0),
        arr.max(axis=0),
        arr[-1, :] - arr[0, :],
    )
    # Interleave per tag so columns read tag0_mean, tag0_std, ... tag0_delta, tag1_mean, ...
    return np.stack(parts, axis=1).reshape(-1)


def feature_names(tags: list[str]) -> list[str]:
    """Column names matching :func:`summarise`'s interleaved layout."""
    return [f"{tag}_{stat}" for tag in tags for stat in STATS]


def make_windows(
    values: Any,
    labels: Any | None = None,
    size: int = 60,
    stride: int = 10,
    timestamps: Any | None = None,
) -> dict[str, Any]:
    """Build windowed features from a single contiguous time series.

    Call this **per source file**: windows must never straddle a file boundary,
    because the rows either side are not contiguous in time.

    Returns ``{"features", "labels", "ts"}``; ``labels`` is the max of the
    label column over each window and ``ts`` is the window-end timestamp
    (the contract's ``ts`` column for the HAI replay files).
    """
    arr = np.asarray(values, dtype=float)
    if arr.ndim != 2:
        raise ValueError(f"values must be 2-D (rows, tags), got shape {arr.shape}")
    bounds = window_bounds(arr.shape[0], size, stride)
    if not bounds:
        raise ValueError(f"series of {arr.shape[0]} rows is shorter than one {size}-row window")

    out: dict[str, Any] = {
        "features": np.stack([summarise(arr[s:e]) for s, e in bounds]),
    }
    if labels is not None:
        lab = np.asarray(labels)
        if lab.shape[0] != arr.shape[0]:
            raise ValueError(
                f"labels ({lab.shape[0]}) and values ({arr.shape[0]}) differ in length"
            )
        out["labels"] = np.array([int(lab[s:e].max()) for s, e in bounds], dtype=int)
    if timestamps is not None:
        ts = np.asarray(timestamps)
        if ts.shape[0] != arr.shape[0]:
            raise ValueError(f"timestamps ({ts.shape[0]}) and values ({arr.shape[0]}) differ")
        out["ts"] = np.array([ts[e - 1] for s, e in bounds])
    return out
