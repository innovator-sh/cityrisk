"""P3-INT-2 — verify an ML drop against the Phase 3 delivery contract.

    make ml-verify DROP=<unpacked drop>
    python scripts/verify_ml_artifacts.py <drop_dir> [--cve-list feeds/cve_list.yaml]

Prints PASS or FAIL per check and exits non-zero if any check fails. The
checks are the ones listed in `docs/phases/phase_3_ml_kaggle.md`, P3-INT step 2:

1. every required file present, every JSON matching the contract schema;
2. sha256 values matching ``models/README.md``;
3. ``len(edges) == 9``, ``len(lr) == 10``, LRs within clip, and a rebuild from
   ``ml/out/*_calib.parquet`` matching ``lr_table.json`` to 1e-9;
4. replay parquet columns and dtypes;
5. every CVE in ``feeds/cve_list.yaml`` has a prediction;
6. ``splits.json`` sides disjoint, ``max(train) < min(test)`` for CVEs, and no
   feature name containing ``epss`` or ``kev``;
7. gate consistency: a model in ``lr_table.json`` must have passed its gate.

A failed check goes into ``docs/phases/defects.md`` and back to the
collaborator; we keep running on ``tests/fixtures/ml_stub/`` until it is fixed.

The verifier reads only the drop. It never imports the collaborator's training
code and never loads a joblib model (D-025).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from engine.lr import (  # noqa: E402  (after sys.path fix)
    MODEL_KEYS,
    N_BINS,
    N_EDGES,
    LRTableError,
    validate_entry,
)

#: Files the contract marks "Required: yes".
REQUIRED_FILES = (
    "models/lr_table.json",
    "models/metrics.json",
    "models/MODEL_CARD.md",
    "models/splits.json",
    "models/ENV.json",
    "models/README.md",
)

#: Replay parquet columns and dtype kinds, per the contract.
HAI_REPLAY_COLUMNS = {"ts": "M", "score": "f", "label": "i", "label_any": "i"}
MSU_REPLAY_COLUMNS = {"row": "i", "p_attack_raw": "f", "score": "f", "marker": "O", "label": "i"}

#: Keys every metrics.json entry carries, plus the per-model extras.
METRICS_COMMON = ("metric", "value", "split", "gate_passed")
METRICS_EXTRA = {
    "hai_if": ("positive_rate", "recall_at_precision_0.5"),
    "msu_rf": ("attack_pr_auc", "attack_positive_rate"),
    "cve_xgb": ("base_rate", "recall_at_precision_0.5"),
}

ENV_KEYS = (
    "python", "numpy", "pandas", "scikit_learn", "xgboost", "joblib", "shap", "platform", "seed",
)

REBUILD_TOLERANCE = 1e-9


class Report:
    """Collects PASS/FAIL lines and the overall verdict."""

    def __init__(self) -> None:
        self.failed = 0
        self.passed = 0
        self.skipped = 0

    def ok(self, check: str, detail: str = "") -> None:
        self.passed += 1
        print(f"PASS  {check}" + (f" — {detail}" if detail else ""))

    def fail(self, check: str, detail: str) -> None:
        self.failed += 1
        print(f"FAIL  {check} — {detail}")

    def skip(self, check: str, detail: str) -> None:
        self.skipped += 1
        print(f"SKIP  {check} — {detail}")


def read_text(path: Path) -> str:
    """Read a text file without ever raising on encoding.

    A drop is produced on someone else's machine; a file written in cp1252
    rather than UTF-8 is a finding to report, not a reason for the verifier to
    die with a traceback before it has checked anything else.
    """
    return path.read_text(encoding="utf-8", errors="replace")


def load_json(path: Path) -> Any:
    return json.loads(read_text(path))


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_required_files(drop: Path, report: Report) -> None:
    missing = [name for name in REQUIRED_FILES if not (drop / name).exists()]
    unavailable = drop / "models/UNAVAILABLE"
    if unavailable.exists():
        report.ok(
            "required files",
            f"models/UNAVAILABLE present: {unavailable.read_text(encoding='utf-8').strip()[:80]}",
        )
        return
    if missing:
        report.fail("required files", f"missing {', '.join(missing)}")
    else:
        report.ok("required files", f"all {len(REQUIRED_FILES)} present")


def check_readme_hashes(drop: Path, report: Report) -> None:
    """Every sha256 in models/README.md must match the file it names."""
    readme = drop / "models/README.md"
    if not readme.exists():
        report.fail("README sha256", "models/README.md is missing")
        return
    text = read_text(readme)
    pairs = re.findall(r"`([^`]+?)`[^`\n]*`([0-9a-f]{64})`", text)
    if not pairs:
        report.fail("README sha256", "no `path` + `sha256` pairs found in models/README.md")
        return
    mismatched: list[str] = []
    absent: list[str] = []
    for rel, digest in pairs:
        target = drop / rel
        if not target.exists():
            absent.append(rel)
        elif sha256_of(target) != digest:
            mismatched.append(rel)
    if mismatched or absent:
        parts = []
        if mismatched:
            parts.append(f"{len(mismatched)} hash mismatch: {mismatched[:3]}")
        if absent:
            parts.append(f"{len(absent)} listed but absent: {absent[:3]}")
        report.fail("README sha256", "; ".join(parts))
    else:
        report.ok("README sha256", f"{len(pairs)} file(s) match")


def check_lr_table(drop: Path, report: Report) -> Any:
    path = drop / "models/lr_table.json"
    if not path.exists():
        report.fail("lr_table schema", "models/lr_table.json is missing")
        return None
    try:
        table = load_json(path)
    except json.JSONDecodeError as exc:
        report.fail("lr_table schema", f"invalid JSON: {exc}")
        return None

    unknown = sorted(set(table) - set(MODEL_KEYS))
    if unknown:
        report.fail("lr_table schema", f"unknown model key(s): {unknown}")
        return table
    if not table:
        report.ok("lr_table schema", "empty table (no model passed its gate)")
        return table

    problems: list[str] = []
    for model, entry in table.items():
        try:
            validate_entry(entry, model)
        except LRTableError as exc:
            problems.append(str(exc))
    if problems:
        report.fail("lr_table schema", "; ".join(problems[:3]))
    else:
        report.ok(
            "lr_table schema",
            f"{sorted(table)}: {N_EDGES} edges, {N_BINS} bins, LRs within clip",
        )
    return table


def check_lr_rebuild(drop: Path, table: Any, report: Report) -> None:
    """Rebuild the LR table from the calibration parquet and compare to 1e-9."""
    if not table:
        report.skip("lr_table rebuild", "no table entries to rebuild")
        return
    try:
        import pandas as pd

        from ml.lr_table import build_entry
    except ImportError as exc:  # pragma: no cover - pandas is a runtime dependency
        report.skip("lr_table rebuild", f"cannot import the builder: {exc}")
        return

    checked = 0
    for model, entry in table.items():
        stem = model.split("_")[0]
        calib = drop / f"ml/out/{stem}_calib.parquet"
        if not calib.exists():
            report.skip("lr_table rebuild", f"{model}: {calib.relative_to(drop)} not in the drop")
            continue
        frame = pd.read_parquet(calib)
        if not {"score", "label"} <= set(frame.columns):
            report.fail("lr_table rebuild", f"{model}: calib file lacks score/label columns")
            continue
        rebuilt = build_entry(
            frame["score"].to_numpy(dtype=float),
            frame["label"].to_numpy(dtype=int),
            model=model,
            split=entry["split"],
            bins=int(entry["n_bins"]),
            clip=(float(entry["clip"][0]), float(entry["clip"][1])),
            built_at=entry["built_at"],
        )
        drift = [
            abs(a - b) for a, b in zip(rebuilt["lr"], entry["lr"], strict=True)
        ]
        edge_drift = [
            abs(a - b) for a, b in zip(rebuilt["edges"], entry["edges"], strict=True)
        ]
        worst = max(drift + edge_drift)
        if worst > REBUILD_TOLERANCE:
            report.fail(
                "lr_table rebuild",
                f"{model}: rebuild differs by {worst:.3g} (> {REBUILD_TOLERANCE:g})",
            )
        elif rebuilt["counts"] != entry["counts"]:
            report.fail("lr_table rebuild", f"{model}: bin counts differ from the calib file")
        else:
            report.ok("lr_table rebuild", f"{model}: matches to {worst:.1g}")
        checked += 1
    if checked == 0:
        report.skip("lr_table rebuild", "no calibration files present (optional, not in git)")


def check_metrics(drop: Path, report: Report) -> Any:
    path = drop / "models/metrics.json"
    if not path.exists():
        report.fail("metrics schema", "models/metrics.json is missing")
        return None
    metrics = load_json(path)
    problems: list[str] = []
    for model, entry in metrics.items():
        for key in METRICS_COMMON + METRICS_EXTRA.get(model, ()):
            if key not in entry:
                problems.append(f"{model}: missing {key}")
        if "gate_passed" in entry and not isinstance(entry["gate_passed"], bool):
            problems.append(f"{model}: gate_passed must be a bool")
    if problems:
        report.fail("metrics schema", "; ".join(problems[:3]))
    else:
        gates = {m: e.get("gate_passed") for m, e in metrics.items()}
        report.ok("metrics schema", f"gates {gates}")
    return metrics


def check_gate_consistency(table: Any, metrics: Any, report: Report,
                           synthetic: bool = False) -> None:
    """A model present in lr_table.json must be recorded as having passed its gate.

    The SYNTHETIC stub is the one exception (D-042): it must ship a table so P5
    can exercise the lookup, yet must report ``gate_passed: false`` so no MODEL
    badge can appear from fixture data. A drop that declares itself synthetic
    gets the inverse check — no gate may be true.
    """
    if table is None or metrics is None:
        report.skip("gate consistency", "lr_table.json or metrics.json unreadable")
        return
    if synthetic:
        claimed = [m for m, e in metrics.items() if e.get("gate_passed")]
        if claimed:
            report.fail(
                "gate consistency",
                f"SYNTHETIC stub claims gate_passed for {claimed}; a stub may never "
                "pass a gate or it would raise a MODEL badge on fixture data",
            )
        else:
            report.ok("gate consistency", "SYNTHETIC stub: no gate passed, as required")
        return
    wrong = [
        model for model in table
        if not metrics.get(model, {}).get("gate_passed", False)
    ]
    if wrong:
        report.fail(
            "gate consistency",
            f"{wrong} in lr_table.json but gate_passed is not true "
            "(a failed model is left out of the file)",
        )
    else:
        report.ok("gate consistency", "every table entry passed its gate")


def check_splits(drop: Path, report: Report) -> None:
    path = drop / "models/splits.json"
    if not path.exists():
        report.fail("splits", "models/splits.json is missing")
        return
    splits = load_json(path)
    problems: list[str] = []
    notes: list[str] = []

    hai = splits.get("hai")
    if hai:
        sides = {k: set(hai.get(k, [])) for k in ("fit", "calib", "test")}
        for a, b in (("fit", "calib"), ("fit", "test"), ("calib", "test")):
            shared = sides[a] & sides[b]
            if shared:
                problems.append(f"hai {a}/{b} share {sorted(shared)}")
        # E14's real signal is 86 tags, which is HAI 22.04/23.05 — a different
        # process layout whose P3 is not this P3. A count merely near the
        # documented 78 is a mirror packaging difference (one observed mirror
        # exposes 79), so it is noted, not failed. This matches
        # ml.hai_anomaly.train.assert_hai_2103, which warns and continues;
        # the two must agree or a good drop fails verification (D-303).
        n_tags = hai.get("n_tags_loaded")
        if n_tags is not None and int(n_tags) >= 86:
            problems.append(
                f"hai n_tags_loaded is {n_tags}: that is HAI 22.04/23.05, not 21.03 (E14)"
            )
        elif n_tags is not None and int(n_tags) != 78:
            notes.append(f"hai n_tags_loaded is {n_tags}, documented 78 (mirror packaging)")

    msu = splits.get("msu")
    if msu:
        shared = set(msu.get("train_files", [])) & set(msu.get("test_files", []))
        if shared:
            problems.append(f"msu train/test share {sorted(shared)}")

    cve = splits.get("cve")
    if cve:
        train_max, test_min = cve.get("train_published_max"), cve.get("test_published_min")
        if not (train_max and test_min and str(train_max) < str(test_min)):
            problems.append(f"cve time split leaks: train_max {train_max} >= test_min {test_min}")
        leaky = [
            f for f in cve.get("features", [])
            if "epss" in str(f).lower() or "kev" in str(f).lower()
        ]
        if leaky:
            problems.append(f"cve features use post-publication signals: {leaky[:3]}")

    if problems:
        report.fail("splits", "; ".join(problems[:3]))
    else:
        detail = "sides disjoint, CVE time split ordered, no EPSS/KEV feature"
        if notes:
            detail += " (note: " + "; ".join(notes) + ")"
        report.ok("splits", detail)


def check_replay(drop: Path, report: Report) -> None:
    replay_dir = drop / "data/city/replay"
    files = sorted(replay_dir.glob("*.parquet")) if replay_dir.exists() else []
    if not files:
        report.skip("replay parquet", "no replay files in the drop (not in git, D-033)")
        return
    try:
        import pandas as pd
    except ImportError:  # pragma: no cover
        report.skip("replay parquet", "pandas unavailable")
        return

    problems: list[str] = []
    for path in files:
        expected = HAI_REPLAY_COLUMNS if path.name.startswith("hai") else MSU_REPLAY_COLUMNS
        frame = pd.read_parquet(path)
        missing = [c for c in expected if c not in frame.columns]
        if missing:
            problems.append(f"{path.name}: missing {missing}")
            continue
        for column, kind in expected.items():
            actual = frame[column].dtype.kind
            # pandas 3 reads str columns as kind 'T'/'O' depending on backend.
            if kind == "O" and actual in ("O", "T", "U"):
                continue
            if actual != kind:
                problems.append(f"{path.name}: {column} is {frame[column].dtype}, expected {kind}")
        order_column = "ts" if path.name.startswith("hai") else "row"
        if order_column in frame.columns and not frame[order_column].is_monotonic_increasing:
            problems.append(f"{path.name}: {order_column} is not in increasing order")

    if problems:
        report.fail("replay parquet", "; ".join(problems[:3]))
    else:
        report.ok("replay parquet", f"{len(files)} file(s): columns, dtypes and order correct")


def read_cve_list(path: Path) -> list[str]:
    import yaml

    payload = yaml.safe_load(read_text(path))
    if isinstance(payload, dict):
        for key in ("cves", "cve_list", "ids"):
            if key in payload:
                payload = payload[key]
                break
    ids: list[str] = []
    for item in payload or []:
        value = item.get("id", item.get("cve_id")) if isinstance(item, dict) else item
        if value and re.fullmatch(r"CVE-\d{4}-\d{4,}", str(value)):
            ids.append(str(value))
    return ids


def check_predictions(drop: Path, cve_list: Path, report: Report) -> None:
    path = drop / "models/cve_model_predictions.json"
    if not cve_list.exists():
        report.skip("cve predictions", f"{cve_list} not present yet (arrives with P1-A6)")
        return
    if not path.exists():
        report.fail("cve predictions", "models/cve_model_predictions.json is missing")
        return
    predictions = load_json(path)
    wanted = read_cve_list(cve_list)
    missing = [c for c in wanted if c not in predictions]
    out_of_range = [
        c for c, p in predictions.items()
        if not isinstance(p, int | float) or isinstance(p, bool) or not 0.0 <= float(p) <= 1.0
    ]
    if missing or out_of_range:
        parts = []
        if missing:
            parts.append(f"{len(missing)} CVE(s) without a prediction: {missing[:3]}")
        if out_of_range:
            parts.append(f"{len(out_of_range)} value(s) outside [0, 1]: {out_of_range[:3]}")
        report.fail("cve predictions", "; ".join(parts))
    else:
        report.ok("cve predictions", f"all {len(wanted)} CVE(s) covered, values in [0, 1]")


def check_env_and_card(drop: Path, report: Report) -> None:
    env_path = drop / "models/ENV.json"
    if env_path.exists():
        env = load_json(env_path)
        missing = [k for k in ENV_KEYS if k not in env]
        if missing:
            report.fail("ENV.json", f"missing {missing}")
        else:
            report.ok("ENV.json", f"all {len(ENV_KEYS)} keys recorded")
    else:
        report.fail("ENV.json", "models/ENV.json is missing")

    card = drop / "models/MODEL_CARD.md"
    if card.exists():
        text = read_text(card)
        if "Not for operational use." not in text:
            report.fail("MODEL_CARD", "the line 'Not for operational use.' is absent (§9.5)")
        else:
            report.ok("MODEL_CARD", "present, with the required line")
    else:
        report.fail("MODEL_CARD", "models/MODEL_CARD.md is missing")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="verify_ml_artifacts", description=__doc__)
    parser.add_argument("drop", type=Path, nargs="?", default=Path("."),
                        help="unpacked drop directory (mirrors the repo root)")
    parser.add_argument("--cve-list", type=Path, default=REPO_ROOT / "feeds/cve_list.yaml")
    args = parser.parse_args(argv)

    drop = args.drop.resolve()
    if not drop.is_dir():
        print(f"FAIL  drop directory — {drop} is not a directory")
        return 2

    # A stub must *declare* itself: SYNTHETIC in its ENV.json platform field.
    # Never inferred, so a real drop cannot drift into the stub's exemption (D-042).
    synthetic = False
    env_path = drop / "models/ENV.json"
    if env_path.exists():
        try:
            synthetic = "SYNTHETIC" in str(load_json(env_path).get("platform", ""))
        except json.JSONDecodeError:
            synthetic = False

    print(f"verifying {'SYNTHETIC stub' if synthetic else 'ML drop'} at {drop}\n")
    report = Report()

    check_required_files(drop, report)
    check_readme_hashes(drop, report)
    table = check_lr_table(drop, report)
    check_lr_rebuild(drop, table, report)
    metrics = check_metrics(drop, report)
    check_gate_consistency(table, metrics, report, synthetic=synthetic)
    check_splits(drop, report)
    check_replay(drop, report)
    check_predictions(drop, args.cve_list, report)
    check_env_and_card(drop, report)

    total = report.passed + report.failed
    print(
        f"\n{report.passed}/{total} checks passed"
        + (f", {report.skipped} skipped" if report.skipped else "")
    )
    if report.failed:
        print(
            f"{report.failed} check(s) FAILED — record this in docs/phases/defects.md and send it "
            "back to the collaborator; keep running on tests/fixtures/ml_stub/."
        )
        return 1
    print("drop matches the delivery contract.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
