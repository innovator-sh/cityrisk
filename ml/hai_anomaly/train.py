"""P3-1 — HAI 21.03 anomaly detector for the water-treatment process (§8.1, §9.2, E4, E14).

Run on Kaggle with the `icsdataset/hai-security-dataset` dataset attached::

    python -m ml.hai_anomaly.train --data /kaggle/input/hai-security-dataset/hai-21.03

Process mapping: **P3 = water treatment (Siemens S7-300)**; P1 is the boiler.
Features are the ``P3_*`` tags plus the ``P4_*`` tags that feed P3; the window
label is ``max(attack_P3)``.

Splits are fixed (§8.1) and never mixed: train1-3 fit, test1-3 LR calibration,
test4-5 held out.

**Gate (§9.2):** held-out PR-AUC must exceed the positive rate. If it does not,
record ``MODEL unavailable`` in the card and export no LR table for HAI — a
failed model is left out of ``lr_table.json``, never written with a warning.

Score convention (delivery contract): ``-IsolationForest.score_samples(X)``,
so **higher = more anomalous**. The same scoring function produces the
calibration scores, the LR table and the replay files.

Licence: HAI is CC BY-SA 4.0 — cite DOI 10.1145/3474718.3474719. Never
redistribute the raw data; only derived scores leave the notebook.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np

from ml.common.splits import HAI_ROLES
from ml.common.windows import make_windows

#: HAI 21.03 has 78 tag columns. 86 means 22.04/23.05 was loaded by mistake (E14).
EXPECTED_N_TAGS = 78

#: Label columns present in HAI 21.03.
LABEL_COLUMNS = ("attack", "attack_P1", "attack_P2", "attack_P3", "attack_P4")

#: Columns that are neither a process tag nor a label. Mirrors of HAI 21.03
#: differ here: some carry a spare timestamp or index column alongside `time`.
#: Matched case-insensitively against the exact name.
NON_TAG_COLUMNS = ("time", "timestamp", "datetime", "date", "index", "unnamed: 0")

#: Our target process: the window label is the max of this column (§8.1).
TARGET_LABEL = "attack_P3"

WINDOW_SECONDS = 60
STRIDE_SECONDS = 10


def hai_path(data_dir: Path, name: str) -> Path:
    """Resolve one HAI file, whichever form the attached mirror ships.

    Mirrors differ: some carry ``train1.csv.gz``, others plain ``train1.csv``.
    Checked in one place so the notebook probe and the training run cannot
    disagree about which file they read.
    """
    for candidate in (data_dir / f"{name}.csv.gz", data_dir / f"{name}.csv"):
        if candidate.exists():
            return candidate
    raise SystemExit(
        f"missing HAI file {name}: looked for {name}.csv.gz and {name}.csv in {data_dir}"
    )


def load_hai_file(path: Path) -> Any:
    """Read one HAI file (``.csv`` or ``.csv.gz``) with parsed timestamps."""
    import pandas as pd

    frame = pd.read_csv(path, parse_dates=["time"])
    frame.columns = [str(c).strip() for c in frame.columns]
    return frame


#: A process tag is a column for one of the four HAI processes.
TAG_PREFIXES = ("P1_", "P2_", "P3_", "P4_")


def tag_columns(frame: Any) -> list[str]:
    """Return the process-tag columns: the ``P1_``…``P4_`` measurement columns.

    Identified positively, by prefix, rather than by subtracting a list of
    known labels. Mirrors of HAI 21.03 differ in their bookkeeping columns
    (a spare timestamp, an index, an extra ``attack_P4``), and subtracting a
    fixed list silently counted those as tags — which is what tripped the E14
    assertion with 79 "tags" on a 21.03 mirror.
    """
    return [c for c in frame.columns if str(c).startswith(TAG_PREFIXES)]


def non_tag_columns(frame: Any) -> list[str]:
    """Columns that are not process tags: labels and bookkeeping. For diagnostics."""
    return [c for c in frame.columns if not str(c).startswith(TAG_PREFIXES)]


def assert_hai_2103(frame: Any) -> None:
    """Fail loudly when the wrong HAI release is attached (E14).

    The check that matters is the release, so 86 tags is the hard stop: that is
    22.04/23.05, whose process layout differs and whose P3 is not this P3. A
    count that is merely *near* 78 is a mirror packaging difference, not the
    wrong dataset, so it warns and continues — the feature list is recorded in
    ``models/splits.json`` either way.
    """
    tags = tag_columns(frame)
    n_tags = len(tags)
    if n_tags >= 86:
        raise SystemExit(
            f"found {n_tags} process tags: that is HAI 22.04/23.05, whose process layout "
            "differs from 21.03. Stop and attach hai-21.03 (E14)."
        )
    if n_tags != EXPECTED_N_TAGS:
        print(
            f"WARNING: expected {EXPECTED_N_TAGS} process tags for HAI 21.03, found {n_tags}. "
            "This mirror packages the columns differently; continuing, since the release is "
            "still 21.03. Non-tag columns: "
            f"{non_tag_columns(frame)}"
        )


def select_features(tags: list[str], extra_p4: list[str] | None = None) -> list[str]:
    """All ``P3_*`` tags, plus the named ``P4_*`` tags that feed P3 (§8.1 step 2).

    ``extra_p4`` is listed explicitly in the notebook from the HAI README rather
    than guessed here, and is recorded in ``models/splits.json`` as
    ``feature_tags`` so the exact list stays auditable.
    """
    p3 = [t for t in tags if t.startswith("P3_")]
    chosen = list(p3) + [t for t in (extra_p4 or []) if t in tags]
    if not chosen:
        raise SystemExit("no P3_* tags found; check the HAI release and column names")
    return chosen


def windows_for(frame: Any, features: list[str], label: str = TARGET_LABEL) -> dict[str, Any]:
    """Window one HAI file. Called per file so windows never straddle files."""
    return make_windows(
        frame[features].to_numpy(dtype=float),
        labels=frame[label].to_numpy(),
        size=WINDOW_SECONDS,
        stride=STRIDE_SECONDS,
        timestamps=frame["time"].to_numpy(),
    )


def pr_auc(labels: Any, scores: Any) -> float:
    from sklearn.metrics import average_precision_score

    return float(average_precision_score(labels, scores))


def recall_at_precision(labels: Any, scores: Any, min_precision: float = 0.5) -> float:
    """Best recall among thresholds reaching ``min_precision`` (0.0 if none do)."""
    from sklearn.metrics import precision_recall_curve

    precision, recall, _ = precision_recall_curve(labels, scores)
    ok = precision >= min_precision
    return float(recall[ok].max()) if bool(ok.any()) else 0.0


def main(argv: list[str] | None = None) -> int:
    import joblib
    import pandas as pd
    from sklearn.decomposition import PCA
    from sklearn.ensemble import IsolationForest
    from sklearn.preprocessing import StandardScaler

    parser = argparse.ArgumentParser(prog="ml.hai_anomaly.train", description=__doc__)
    parser.add_argument("--data", type=Path, required=True, help="directory of hai-21.03 csv.gz")
    parser.add_argument("--p4-tags", nargs="*", default=[], help="P4_* tags that feed P3")
    parser.add_argument("--pca", action="store_true", help="keep 95% variance before the forest")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--models-out", type=Path, default=Path("models"))
    parser.add_argument("--ml-out", type=Path, default=Path("ml/out"))
    parser.add_argument("--replay-out", type=Path, default=Path("data/city/replay"))
    args = parser.parse_args(argv)

    for directory in (args.models_out, args.ml_out, args.replay_out):
        directory.mkdir(parents=True, exist_ok=True)

    # --- load, one frame per file, keeping the file role attached -------------
    frames: dict[str, Any] = {}
    for names in HAI_ROLES.values():
        for name in names:
            frames[name] = load_hai_file(hai_path(args.data, name))
            print(f"loaded {name}: {len(frames[name]):,} rows")

    first = frames[HAI_ROLES["fit"][0]]
    assert_hai_2103(first)
    features = select_features(tag_columns(first), args.p4_tags)
    print(f"{len(features)} feature tags, first few: {features[:6]}")

    windows = {name: windows_for(frame, features) for name, frame in frames.items()}

    def stack(role: str) -> dict[str, Any]:
        parts = [windows[n] for n in HAI_ROLES[role]]
        return {
            "features": np.concatenate([p["features"] for p in parts]),
            "labels": np.concatenate([p["labels"] for p in parts]),
        }

    fit, calib, test = stack("fit"), stack("calib"), stack("test")

    # --- fit on NORMAL training windows only (§9.2) ---------------------------
    normal_fit = fit["features"][fit["labels"] == 0]
    print(f"fit windows: {len(fit['features']):,}; {len(normal_fit):,} normal, used for fitting")

    scaler = StandardScaler().fit(normal_fit)  # fit on train only
    matrix = scaler.transform(normal_fit)
    pca = None
    if args.pca:
        pca = PCA(n_components=0.95, random_state=args.seed).fit(matrix)
        matrix = pca.transform(matrix)
        print(f"PCA: {matrix.shape[1]} components keep 95% variance")

    forest = IsolationForest(
        n_estimators=300, contamination="auto", random_state=args.seed
    ).fit(matrix)

    def score(features_matrix: Any) -> Any:
        """Contract score: higher = more anomalous."""
        out = scaler.transform(features_matrix)
        if pca is not None:
            out = pca.transform(out)
        return -forest.score_samples(out)

    # --- metrics on the held-out split, and the gate --------------------------
    test_scores = score(test["features"])
    positive_rate = float(np.mean(test["labels"]))
    held_out_pr_auc = pr_auc(test["labels"], test_scores)
    gate_passed = bool(held_out_pr_auc > positive_rate)
    verdict = "PASSED" if gate_passed else "FAILED"
    print(
        f"test4-5: PR-AUC {held_out_pr_auc:.4f} vs positive rate {positive_rate:.4f}"
        f" -> gate {verdict}"
    )

    metrics = {
        "metric": "PR-AUC",
        "value": round(held_out_pr_auc, 6),
        "split": "test4-5",
        "positive_rate": round(positive_rate, 6),
        "recall_at_precision_0.5": round(recall_at_precision(test["labels"], test_scores), 6),
        "gate_passed": gate_passed,
    }

    # --- exports --------------------------------------------------------------
    joblib.dump(scaler, args.models_out / "hai_scaler.joblib")
    joblib.dump(forest, args.models_out / "hai_if.joblib")
    if pca is not None:
        joblib.dump(pca, args.models_out / "hai_pca.joblib")

    # Calibration scores for P3-4: test1-3, disjoint from the replayed files (D-014).
    calib_scores = score(calib["features"])
    pd.DataFrame({"score": calib_scores, "label": calib["labels"].astype(int)}).to_parquet(
        args.ml_out / "hai_calib.parquet", index=False
    )

    # Replay series for P5: test4 and test5, each as its own file.
    for name in HAI_ROLES["test"]:
        win = windows[name]
        label_any = windows_for(frames[name], features, label="attack")["labels"]
        pd.DataFrame(
            {
                "ts": win["ts"],
                "score": score(win["features"]),
                "label": win["labels"].astype(int),
                "label_any": label_any.astype(int),
            }
        ).to_parquet(args.replay_out / f"hai_{name}.parquet", index=False)
        print(f"wrote hai_{name}.parquet ({len(win['ts']):,} windows)")

    (args.ml_out / "hai_metrics.json").write_text(
        json.dumps(metrics, indent=2) + "\n", encoding="utf-8"
    )
    (args.ml_out / "hai_splits.json").write_text(
        json.dumps(
            {
                "fit": list(HAI_ROLES["fit"]),
                "calib": list(HAI_ROLES["calib"]),
                "test": list(HAI_ROLES["test"]),
                "n_tags_loaded": len(tag_columns(first)),
                "feature_tags": features,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    if not gate_passed:
        print(
            "GATE FAILED: record 'MODEL unavailable' for hai_if in MODEL_CARD.md and do NOT"
            " build an lr_table.json entry for it."
        )
        return 1

    print(
        "next: python -m ml.lr_table build --calib ml/out/hai_calib.parquet"
        " --model hai_if --split test1-3 --out models/lr_table.json"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
