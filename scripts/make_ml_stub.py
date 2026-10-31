"""P3-INT-1 — write a contract-conformant *fake* ML drop to tests/fixtures/ml_stub/.

    python scripts/make_ml_stub.py [--out tests/fixtures/ml_stub]

P5 builds and tests against this until the real drop lands, so the stub matches
the delivery contract exactly in *shape* while being unmistakably synthetic in
*content*:

* ``metrics.json`` carries ``gate_passed: false`` for every model, so no
  ``MODEL`` badge can ever appear from stub data (research.md §0.2);
* replay parquet is badged ``SYNTHETIC`` in a ``provenance`` column;
* ``lr_table.json`` is built by the real :mod:`ml.lr_table` code from synthetic
  scores, so the file P5 reads is exercised by the same builder the
  collaborator runs.

Scores come from a seeded generator here rather than from P5's
``SyntheticReplay``: P3 must not depend forward on P5, and the architecture
rule keeps ``engine/`` free of ``ml/`` imports anyway. P5 may later swap its
own generator in; the contract is the file, not the generator.

The seed is read from ``config/assumptions.yaml`` so the stub is byte-identical
on every machine (§0.2).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ml.lr_table import build_entry  # noqa: E402  (after sys.path fix)

#: Fixed build timestamp: the stub must be byte-identical across runs (§0.2).
STUB_BUILT_AT = "2026-01-01T00:00:00Z"

#: Held-out file names the contract expects, mirrored by the stub.
HAI_REPLAY_FILES = ("hai_test4", "hai_test5")
MSU_REPLAY_FILES = ("msu_stub01", "msu_stub02", "msu_stub03")

#: Sizes big enough to fill 10 bins, small enough to stay a test fixture.
N_CALIB_NORMAL = 2000
N_CALIB_ATTACK = 200
N_REPLAY_ROWS = 600


def stream(seed: int, name: str) -> np.random.Generator:
    """Named RNG stream, mirroring the ``engine.rng.stream(seed, name)`` contract.

    Derives the child seed from a stable hash of ``name`` — never Python's
    ``hash()``, which is salted per process (§0.2).
    """
    digest = hashlib.sha256(name.encode("utf-8")).digest()
    return np.random.default_rng([seed, int.from_bytes(digest[:8], "big")])


def write_lf(path: Path, text: str) -> None:
    """Write ``text`` with LF line endings on every platform.

    `.gitattributes` stores these files as LF, and `models/README.md` records a
    sha256 of each. Writing CRLF on Windows would make a fresh clone's bytes
    differ from the manifest and fail the verifier's hash check in CI.
    """
    path.write_bytes(text.encode("utf-8"))


def read_cve_ids(path: Path) -> list[str]:
    """CVE IDs from ``feeds/cve_list.yaml`` (P1-A6 writes ``cve_id:`` keys)."""
    import re

    import yaml

    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    rows = payload.get("cves", payload) if isinstance(payload, dict) else payload
    ids: list[str] = []
    for row in rows or []:
        value = row.get("cve_id", row.get("id")) if isinstance(row, dict) else row
        if value and re.fullmatch(r"CVE-\d{4}-\d{4,}", str(value)):
            ids.append(str(value))
    return ids


def load_seed() -> int:
    """Read ``seed`` from ``config/assumptions.yaml`` (falling back to 42)."""
    try:
        from cityrisk.config import load_assumptions

        return int(load_assumptions().seed)
    except Exception:  # pragma: no cover - config is P0's, present in practice
        return 42


def synthetic_scores(rng: np.random.Generator, n_normal: int, n_attack: int,
                     separation: float = 1.6) -> tuple[Any, Any]:
    """Two overlapping score populations: normal, and a shifted attack set.

    Deliberately only partly separable, so a stub LR table spans its clip range
    instead of collapsing onto the bounds.
    """
    normal = rng.normal(0.0, 1.0, n_normal)
    attack = rng.normal(separation, 1.0, n_attack)
    scores = np.concatenate([normal, attack])
    labels = np.concatenate([np.zeros(n_normal, dtype=int), np.ones(n_attack, dtype=int)])
    return scores, labels


def write_calib(path: Path, scores: Any, labels: Any) -> None:
    import pandas as pd

    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"score": scores, "label": labels.astype(int)}).to_parquet(path, index=False)


def write_hai_replay(path: Path, rng: np.random.Generator) -> int:
    """Write one HAI-shaped replay file: ts, score, label, label_any (+ provenance)."""
    import pandas as pd

    labels = np.zeros(N_REPLAY_ROWS, dtype=int)
    for start in (120, 400):
        labels[start:start + 60] = 1
    scores = rng.normal(0.0, 1.0, N_REPLAY_ROWS) + 1.6 * labels
    frame = pd.DataFrame(
        {
            "ts": pd.date_range("2026-01-01", periods=N_REPLAY_ROWS, freq="10s"),
            "score": scores,
            "label": labels,
            "label_any": labels,
            "provenance": "SYNTHETIC",
        }
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(path, index=False)
    return int(labels.sum())


def write_msu_replay(path: Path, rng: np.random.Generator) -> int:
    """Write one MSU-shaped replay file: row, p_attack_raw, score, marker, label."""
    import pandas as pd

    labels = np.zeros(N_REPLAY_ROWS, dtype=int)
    labels[150:330] = 1
    raw = np.clip(rng.normal(0.25, 0.12, N_REPLAY_ROWS) + 0.45 * labels, 0.0, 1.0)
    frame = pd.DataFrame(
        {
            "row": np.arange(N_REPLAY_ROWS, dtype=int),
            "p_attack_raw": raw,
            # Trailing 10-row mean, as the contract's score convention requires.
            "score": pd.Series(raw).rolling(10, min_periods=1).mean().to_numpy(),
            "marker": np.where(labels == 1, "Attack", "NoEvent"),
            "label": labels,
            "provenance": "SYNTHETIC",
        }
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(path, index=False)
    return int(labels.sum())


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    digest.update(path.read_bytes())
    return digest.hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="make_ml_stub", description=__doc__)
    parser.add_argument("--out", type=Path, default=REPO_ROOT / "tests/fixtures/ml_stub")
    args = parser.parse_args(argv)

    seed = load_seed()
    out = args.out
    models = out / "models"
    ml_out = out / "ml/out"
    replay = out / "data/city/replay"
    for directory in (models, ml_out, replay):
        directory.mkdir(parents=True, exist_ok=True)

    # --- calibration files and the LR table, via the real builder -------------
    table: dict[str, Any] = {}
    for model, split in (("hai_if", "test1-3 (SYNTHETIC)"), ("msu_rf", "OOF (SYNTHETIC)")):
        rng = stream(seed, f"ml_stub/{model}/calib")
        scores, labels = synthetic_scores(rng, N_CALIB_NORMAL, N_CALIB_ATTACK)
        write_calib(ml_out / f"{model.split('_')[0]}_calib.parquet", scores, labels)
        table[model] = build_entry(
            scores, labels, model=model, split=split, built_at=STUB_BUILT_AT
        )
    write_lf(
        models / "lr_table.json",
        json.dumps(table, indent=2, sort_keys=True) + "\n",
    )

    # --- replay series, every one badged SYNTHETIC ---------------------------
    for name in HAI_REPLAY_FILES:
        n = write_hai_replay(replay / f"{name}.parquet", stream(seed, f"ml_stub/{name}"))
        print(f"wrote {name}.parquet ({N_REPLAY_ROWS} rows, {n} attack)")
    for name in MSU_REPLAY_FILES:
        n = write_msu_replay(replay / f"{name}.parquet", stream(seed, f"ml_stub/{name}"))
        print(f"wrote {name}.parquet ({N_REPLAY_ROWS} rows, {n} attack)")

    # --- metrics: gate_passed FALSE everywhere, so no MODEL badge can show ----
    write_lf(models / "metrics.json", json.dumps(
            {
                "hai_if": {
                    "metric": "PR-AUC", "value": 0.0, "split": "SYNTHETIC stub",
                    "positive_rate": 0.0, "recall_at_precision_0.5": 0.0,
                    "gate_passed": False,
                },
                "msu_rf": {
                    "metric": "macro-F1", "value": 0.0, "split": "SYNTHETIC stub",
                    "attack_pr_auc": 0.0, "attack_positive_rate": 0.0,
                    "gate_passed": False,
                },
                "cve_xgb": {
                    "metric": "PR-AUC", "value": 0.0, "split": "SYNTHETIC stub",
                    "base_rate": 0.0, "recall_at_precision_0.5": 0.0,
                    "gate_passed": False,
                },
            },
            indent=2,
        )
        + "\n",
    )

    # --- splits.json: contract-shaped, and disjoint where it must be ----------
    write_lf(models / "splits.json", json.dumps(
            {
                "hai": {
                    "fit": ["train1", "train2", "train3"],
                    "calib": ["test1", "test2", "test3"],
                    "test": ["test4", "test5"],
                    "n_tags_loaded": 78,
                    "feature_tags": ["P3_STUB_01", "P3_STUB_02", "P4_STUB_01"],
                },
                "msu": {
                    "train_files": [f"stub{i:02d}" for i in range(4, 16)],
                    "test_files": ["stub01", "stub02", "stub03"],
                    "marker_values": ["Attack", "Natural", "NoEvent"],
                    "marker_map": {
                        "Attack": "Attack", "Natural": "Natural", "NoEvent": "NoEvent",
                    },
                },
                "cve": {
                    "train_published_max": "2022-12-31",
                    "val_years": [2023],
                    "test_published_min": "2024-01-01",
                    "label": "in KEV within 365 days of publication",
                    "base_rate": 0.0055,
                    "features": ["cvss_AV_N", "base_score", "age_days", "vendor_other"],
                },
            },
            indent=2,
        )
        + "\n",
    )

    write_lf(models / "ENV.json", json.dumps(
            {
                "python": "SYNTHETIC stub", "numpy": np.__version__, "pandas": "SYNTHETIC stub",
                "scikit_learn": "not used by the stub", "xgboost": "not used by the stub",
                "joblib": "not used by the stub", "shap": "not used by the stub",
                "platform": "SYNTHETIC stub", "seed": seed,
            },
            indent=2,
        )
        + "\n",
    )

    # A prediction for every CVE in feeds/cve_list.yaml, so the stub satisfies the
    # same completeness check the real drop must pass. Values are seeded noise, and
    # metrics.json records cve_xgb as having failed its gate, so nothing here can
    # raise a MODEL badge. Before P1-A6 lands the list is absent and the file is
    # empty, which the verifier skips.
    predictions: dict[str, float] = {}
    cve_list = REPO_ROOT / "feeds/cve_list.yaml"
    if cve_list.exists():
        rng = stream(seed, "ml_stub/cve_predictions")
        for cve_id in sorted(read_cve_ids(cve_list)):
            predictions[cve_id] = round(float(rng.uniform(0.001, 0.05)), 6)
    write_lf(
        models / "cve_model_predictions.json",
        json.dumps(predictions, indent=2, sort_keys=True) + "\n",
    )
    print(f"cve_model_predictions.json: {len(predictions)} SYNTHETIC prediction(s)")

    write_lf(models / "MODEL_CARD.md", "# Model card — SYNTHETIC STUB\n\n"
        "**This is not a model card.** `scripts/make_ml_stub.py` generated it so P5 can "
        "build and test before the real ML drop arrives. Every number here is synthetic and "
        "every model is recorded as having failed its gate, so no `MODEL` badge can appear "
        "from this fixture.\n\n"
        "## hai_if — SYNTHETIC\nData: none (seeded generator). Split: stub. "
        "Metrics: gate_passed = false.\n"
        "Failure modes: it predicts nothing; it exists to exercise file plumbing.\n\n"
        "## msu_rf — SYNTHETIC\nData: none (seeded generator). Split: stub. "
        "Metrics: gate_passed = false.\n"
        "Failure modes: as above.\n\n"
        "## cve_xgb — SYNTHETIC\nData: none. No predictions are emitted.\n"
        "Failure modes: as above.\n\n"
        "**Not for operational use.**\n",
    )

    # --- models/README.md: sha256 and size of every file, per the contract ---
    readme_path = models / "README.md"
    listed = sorted(
        (p for p in out.rglob("*") if p.is_file() and p != readme_path),
        key=lambda p: p.relative_to(out).as_posix(),
    )
    lines = [
        "# SYNTHETIC ML stub — file manifest",
        "",
        "Generated by `scripts/make_ml_stub.py` (P3-INT-1); **not** a real drop.",
        f"Seed {load_seed()}, fixed build timestamp {STUB_BUILT_AT}, so the output is",
        "byte-identical on every machine.",
        "",
        "Regenerate: `python scripts/make_ml_stub.py`",
        "",
        "| Path | sha256 | bytes |",
        "|---|---|---|",
    ]
    for path in listed:
        rel = path.relative_to(out).as_posix()
        lines.append(f"| `{rel}` | `{sha256_of(path)}` | {path.stat().st_size} |")
    write_lf(readme_path, "\n".join(lines) + "\n")

    print(f"stub written to {out} ({len(listed) + 1} files); every gate_passed is false")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
