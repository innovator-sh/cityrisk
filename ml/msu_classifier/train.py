"""P3-2 — MSU/ORNL grid attack-vs-fault classifier (§8.2, §9.3, D-014, D-023).

Run on Kaggle with the MSU power-system mirror attached::

    python -m ml.msu_classifier.train --data /kaggle/input/power-system

The 15 three-class CSVs hold 116 PMU measurements (``R1-PA1:VH`` ...), 12 log
columns and a ``marker`` column. The raw ``marker`` strings are read from the
files rather than assumed, then mapped to ``Attack / Natural / NoEvent``
(roughly 71 / 23 / 6 %, §8.2) and the mapping is recorded in
``models/splits.json`` so the drop is auditable.

Three rules this script exists to keep:

* **Split by file.** Rows are autocorrelated, so a random row split leaks;
  ``tests/test_ml_splits.py::test_msu_group_split`` asserts no file appears on
  both sides.
* **Trailing smoothing.** P(Attack) is smoothed with a *trailing* 10-row mean
  within each file in time order. A centred window reads the future (D-023).
* **Calibration disjoint from replay.** The LR table is built from
  out-of-fold scores on the 12 train files; the 3 held-out files are what P5
  replays. Never calibrate on the replayed rows (D-014).

**Gate (proposed, D-023; §9 defines none for MSU):** on the held-out files the
PR-AUC of the smoothed score for Attack-vs-rest must exceed the Attack
positive rate.

Licence: the MSU licence is unverified — never redistribute, never commit the
raw data (§8.2). Only derived scores leave the notebook.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np

from ml.common.splits import check_msu_group_split

#: Trailing rolling-mean window for P(Attack) (§9.3).
SMOOTH_ROWS = 10

#: Canonical three classes.
CLASSES = ("Attack", "Natural", "NoEvent")

#: Substrings used to map the raw `marker` strings onto the canonical classes.
MARKER_HINTS = {
    "Attack": ("attack",),
    "Natural": ("natural", "fault"),
    "NoEvent": ("noevent", "no event", "normal"),
}


def map_marker(raw: Any) -> str:
    """Map one raw ``marker`` value onto ``Attack`` / ``Natural`` / ``NoEvent``.

    The raw strings differ between mirrors of this dataset, so match on
    lowercase substrings and fail loudly on anything unrecognised rather than
    silently dropping rows into the wrong class.
    """
    text = str(raw).strip().lower()
    for canonical, hints in MARKER_HINTS.items():
        if any(hint in text for hint in hints):
            return canonical
    raise SystemExit(
        f"unrecognised marker value {raw!r}; read the marker strings from the files "
        "and extend MARKER_HINTS, then record the mapping in models/splits.json"
    )


def load_files(data_dir: Path) -> Any:
    """Load every CSV in ``data_dir``, tagging each row with its ``file_id``."""
    import pandas as pd

    paths = sorted(p for p in data_dir.rglob("*.csv") if p.is_file())
    if not paths:
        raise SystemExit(f"no CSV files under {data_dir}")
    frames = []
    for path in paths:
        frame = pd.read_csv(path)
        frame.columns = [str(c).strip() for c in frame.columns]
        if "marker" not in frame.columns:
            head = list(frame.columns)[:6]
            raise SystemExit(f"{path.name}: no 'marker' column (columns start: {head})")
        frame["file_id"] = path.stem
        frame["row"] = np.arange(len(frame), dtype=int)
        frames.append(frame)
        print(f"loaded {path.name}: {len(frame):,} rows")
    return pd.concat(frames, ignore_index=True)


def feature_columns(frame: Any) -> list[str]:
    """Every numeric measurement column, excluding labels and bookkeeping."""
    skip = {"marker", "file_id", "row", "label", "klass"}
    return [c for c in frame.columns if c not in skip]


def clean_features(train: Any, other: Any, columns: list[str]) -> tuple[Any, Any, Any]:
    """Replace ``inf`` with NaN, cap at the **train** 99.9th percentile, impute medians.

    The cap and the imputer are both fitted on the training files only, so no
    statistic from the held-out files reaches the model.
    """
    from sklearn.impute import SimpleImputer

    train_x = train[columns].replace([np.inf, -np.inf], np.nan).astype(float)
    other_x = other[columns].replace([np.inf, -np.inf], np.nan).astype(float)

    caps = train_x.quantile(0.999)
    train_x = train_x.clip(upper=caps, axis=1)
    other_x = other_x.clip(upper=caps, axis=1)

    imputer = SimpleImputer(strategy="median").fit(train_x)
    return imputer.transform(train_x), imputer.transform(other_x), imputer


def smooth_trailing(frame: Any, column: str = "p_attack_raw", out: str = "score") -> Any:
    """Trailing ``SMOOTH_ROWS``-row mean of ``column``, within each file, in time order.

    Trailing, never centred: a centred window would average in later rows and
    leak the future into the score P5 replays (D-023).
    """
    ordered = frame.sort_values(["file_id", "row"]).copy()
    ordered[out] = (
        ordered.groupby("file_id", sort=False)[column]
        .transform(lambda s: s.rolling(SMOOTH_ROWS, min_periods=1).mean())
    )
    return ordered


def pr_auc(labels: Any, scores: Any) -> float:
    from sklearn.metrics import average_precision_score

    return float(average_precision_score(labels, scores))


def main(argv: list[str] | None = None) -> int:
    import joblib
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.metrics import classification_report, f1_score
    from sklearn.model_selection import StratifiedGroupKFold

    parser = argparse.ArgumentParser(prog="ml.msu_classifier.train", description=__doc__)
    parser.add_argument("--data", type=Path, required=True, help="directory of the 15 CSVs")
    parser.add_argument("--n-test-files", type=int, default=3, help="held-out files (§8.2)")
    parser.add_argument("--folds", type=int, default=4, help="OOF folds over the train files")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--models-out", type=Path, default=Path("models"))
    parser.add_argument("--ml-out", type=Path, default=Path("ml/out"))
    parser.add_argument("--replay-out", type=Path, default=Path("data/city/replay"))
    args = parser.parse_args(argv)

    for directory in (args.models_out, args.ml_out, args.replay_out):
        directory.mkdir(parents=True, exist_ok=True)

    data = load_files(args.data)
    marker_values = sorted(str(m) for m in data["marker"].unique())
    data["klass"] = [map_marker(m) for m in data["marker"]]
    data["label"] = (data["klass"] == "Attack").astype(int)
    shares = data["klass"].value_counts(normalize=True)
    print("class shares: " + ", ".join(f"{k} {shares.get(k, 0.0):.1%}" for k in CLASSES))

    # --- split BY FILE (§8.2 step 3) ------------------------------------------
    files = sorted(data["file_id"].unique())
    if len(files) <= args.n_test_files:
        raise SystemExit(f"need more than {args.n_test_files} files, found {len(files)}")
    rng = np.random.default_rng(args.seed)
    held_out = sorted(rng.choice(files, size=args.n_test_files, replace=False).tolist())
    train_files = [f for f in files if f not in held_out]
    check_msu_group_split(train_files, held_out)  # raises on any overlap
    print(f"{len(train_files)} train files, {len(held_out)} held out: {held_out}")

    train = data[data["file_id"].isin(train_files)].reset_index(drop=True)
    test = data[data["file_id"].isin(held_out)].reset_index(drop=True)

    columns = feature_columns(data)
    train_x, test_x, imputer = clean_features(train, test, columns)
    print(f"{len(columns)} feature columns after cleaning")

    # --- fit and score the held-out files -------------------------------------
    forest = RandomForestClassifier(
        n_estimators=500, class_weight="balanced", random_state=args.seed, n_jobs=-1
    ).fit(train_x, train["klass"])

    attack_col = list(forest.classes_).index("Attack")
    test = test.assign(p_attack_raw=forest.predict_proba(test_x)[:, attack_col])
    test = smooth_trailing(test)

    macro_f1 = float(f1_score(test["klass"], forest.predict(test_x), average="macro"))
    attack_rate = float(test["label"].mean())
    attack_pr_auc = pr_auc(test["label"], test["score"])
    gate_passed = bool(attack_pr_auc > attack_rate)
    print(classification_report(test["klass"], forest.predict(test_x), zero_division=0))
    print(
        f"held-out: macro-F1 {macro_f1:.4f}; smoothed Attack PR-AUC {attack_pr_auc:.4f}"
        f" vs rate {attack_rate:.4f} -> gate {'PASSED' if gate_passed else 'FAILED'}"
    )

    # --- out-of-fold scores on the TRAIN files, for the LR table (D-014) ------
    oof = np.zeros(len(train), dtype=float)
    splitter = StratifiedGroupKFold(n_splits=args.folds, shuffle=True, random_state=args.seed)
    for fold, (fit_idx, val_idx) in enumerate(
        splitter.split(train_x, train["klass"], groups=train["file_id"]), start=1
    ):
        fold_model = RandomForestClassifier(
            n_estimators=500, class_weight="balanced", random_state=args.seed, n_jobs=-1
        ).fit(train_x[fit_idx], train["klass"].iloc[fit_idx])
        col = list(fold_model.classes_).index("Attack")
        oof[val_idx] = fold_model.predict_proba(train_x[val_idx])[:, col]
        fit_files = set(train["file_id"].iloc[fit_idx])
        val_files = set(train["file_id"].iloc[val_idx])
        assert not (fit_files & val_files), f"fold {fold} leaked a file across the split"
        print(f"fold {fold}: {len(fit_files)} fit files, {len(val_files)} validation files")

    calib = smooth_trailing(train.assign(p_attack_raw=oof))
    calib[["score", "label"]].to_parquet(args.ml_out / "msu_calib.parquet", index=False)

    # --- replay series for P5: one file per held-out file ---------------------
    for file_id, group in test.groupby("file_id", sort=True):
        ordered = group.sort_values("row")
        ordered[["row", "p_attack_raw", "score", "marker", "label"]].to_parquet(
            args.replay_out / f"msu_{file_id}.parquet", index=False
        )
        print(f"wrote msu_{file_id}.parquet ({len(ordered):,} rows)")

    joblib.dump(forest, args.models_out / "msu_rf.joblib")
    joblib.dump(imputer, args.models_out / "msu_imputer.joblib")

    (args.ml_out / "msu_metrics.json").write_text(
        json.dumps(
            {
                "metric": "macro-F1",
                "value": round(macro_f1, 6),
                "split": f"held-out files {', '.join(held_out)}",
                "attack_pr_auc": round(attack_pr_auc, 6),
                "attack_positive_rate": round(attack_rate, 6),
                "gate_passed": gate_passed,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (args.ml_out / "msu_splits.json").write_text(
        json.dumps(
            {
                "train_files": train_files,
                "test_files": held_out,
                "marker_values": marker_values,
                "marker_map": {m: map_marker(m) for m in marker_values},
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    if not gate_passed:
        print(
            "GATE FAILED: record 'MODEL unavailable' for msu_rf in MODEL_CARD.md and do NOT"
            " build an lr_table.json entry for it."
        )
        return 1

    print(
        "next: python -m ml.lr_table build --calib ml/out/msu_calib.parquet"
        " --model msu_rf --split 'OOF on 12 train files' --out models/lr_table.json"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
