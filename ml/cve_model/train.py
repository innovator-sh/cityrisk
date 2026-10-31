"""P3-3 — CVE exploitability fallback model (§9.1, E3, E7).

Run in the Kaggle notebook after downloading the NVD bulk JSON feeds and the
CISA KEV catalogue (dev-time downloads are allowed; the *runtime* never makes
network calls)::

    python -m ml.cve_model.train --nvd nvd_json/ --kev known_exploited.json \
        --cve-list feeds/cve_list.yaml

**Label:** added to KEV within 365 days of publication. Base rate about 0.55 %
(E7) — report the measured rate, never the assumed one.

**Features (§9.1):** CVSS vector components, base score, top-30 CWE one-hot,
vendor family (top-50 + other), ICS-advisory flag, reference count,
exploit-reference tag, age capped at 365 days.

**Never:** EPSS, KEV dates, or any other post-publication signal. Feature
names are checked against :func:`ml.common.splits.check_cve_features` before
training, and ``tests/test_ml_splits.py::test_time_split_no_leak`` re-checks
the exported feature list.

**Split (E3):** train 2019-2022, validate 2023, test 2024. No k-fold — a
random fold would train on the future.

**Gate:** PR-AUC on the 2024 test year must exceed the base rate.

Output ``models/cve_model_predictions.json`` is ``{cve_id: p_model}`` for every
CVE in ``feeds/cve_list.yaml``; P2's ``likelihood.py`` reads it when EPSS is
null. That list arrives from P1-A6, so this step can run without it and emit
predictions later.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

from ml.common.splits import check_cve_features, check_cve_time_split, time_split

#: KEV horizon for the label (§9.1).
LABEL_HORIZON_DAYS = 365

#: Age feature is capped at the label horizon so it cannot encode "survived".
MAX_AGE_DAYS = 365

TOP_CWE = 30
TOP_VENDORS = 50

#: CVSS v3 vector components we one-hot, with their allowed values.
CVSS_COMPONENTS = {
    "AV": ("N", "A", "L", "P"),
    "AC": ("L", "H"),
    "PR": ("N", "L", "H"),
    "UI": ("N", "R"),
    "S": ("U", "C"),
    "C": ("H", "L", "N"),
    "I": ("H", "L", "N"),
    "A": ("H", "L", "N"),
}

#: References whose URL or tags suggest a public exploit (pre-publication signal:
#: it is attached to the CVE record itself, not derived from KEV).
EXPLOIT_REFERENCE_TOKENS = ("exploit", "metasploit", "poc", "proof-of-concept", "packetstorm")

ICS_ADVISORY_TOKENS = ("ics-cert", "icsa-", "ics-advisory", "cisa.gov/ics")


def parse_cvss_vector(vector: str) -> dict[str, str]:
    """Split a CVSS v3 vector string into its component letters."""
    parts: dict[str, str] = {}
    for chunk in str(vector).split("/"):
        if ":" in chunk:
            key, _, value = chunk.partition(":")
            if key in CVSS_COMPONENTS:
                parts[key] = value
    return parts


def cvss_features(vector: str) -> dict[str, int]:
    """One-hot the CVSS vector components (§9.1)."""
    parsed = parse_cvss_vector(vector)
    return {
        f"cvss_{key}_{value}": int(parsed.get(key) == value)
        for key, values in CVSS_COMPONENTS.items()
        for value in values
    }


def reference_features(references: Any) -> dict[str, Any]:
    """Reference count, exploit-reference tag and ICS-advisory flag."""
    refs = [str(r).lower() for r in (references or [])]
    joined = " ".join(refs)
    return {
        "reference_count": len(refs),
        "has_exploit_reference": int(any(t in joined for t in EXPLOIT_REFERENCE_TOKENS)),
        "is_ics_advisory": int(any(t in joined for t in ICS_ADVISORY_TOKENS)),
    }


def load_kev(path: Path) -> dict[str, str]:
    """Return ``{cve_id: dateAdded}`` from the CISA KEV catalogue.

    ``dateAdded`` is used **only** to build the label; it never becomes a
    feature (§9.1).
    """
    payload = json.loads(path.read_text(encoding="utf-8"))
    rows = payload.get("vulnerabilities", payload) if isinstance(payload, dict) else payload
    return {
        str(row["cveID"]): str(row["dateAdded"])
        for row in rows
        if row.get("cveID") and row.get("dateAdded")
    }


def iter_nvd_records(nvd_dir: Path) -> Any:
    """Yield ``(cve_id, published, cvss_vector, base_score, cwes, vendors, refs)`` tuples.

    Accepts either the NVD 2.0 (``vulnerabilities[].cve``) or 1.1
    (``CVE_Items[]``) bulk layout, so whichever feed the notebook downloaded
    works.
    """
    paths = sorted(p for p in nvd_dir.rglob("*.json") if p.is_file())
    if not paths:
        raise SystemExit(f"no NVD JSON files under {nvd_dir}")
    total = 0
    for path in paths:
        payload = json.loads(path.read_text(encoding="utf-8"))
        items = payload.get("vulnerabilities") or payload.get("CVE_Items") or []
        for item in items:
            parsed = _parse_nvd_record(item)
            if parsed is not None:
                total += 1
                yield parsed
    if total == 0:
        raise SystemExit(
            f"parsed 0 usable CVE records from {len(paths)} file(s) under {nvd_dir}. "
            "Expected the NVD 2.0 layout (vulnerabilities[].cve) or 1.1 (CVE_Items[]); "
            "check that the download completed and the files are not HTML error pages."
        )


def _parse_nvd_record(item: Any) -> dict[str, Any] | None:
    """Pull the fields we need out of one NVD item, tolerating both bulk layouts.

    The two layouts put things at different levels, which is the whole reason
    this function takes the *item* rather than the inner ``cve`` object:

    * **2.0** — everything hangs off ``item["cve"]``: ``id``, ``published``,
      ``metrics``, ``weaknesses``, ``references``, ``configurations``.
    * **1.1** — ``item["cve"]`` holds only ``CVE_data_meta``, ``problemtype``
      and ``references``; ``publishedDate``, ``impact`` and ``configurations``
      sit on the **item**. Reading them off ``cve`` silently yields nothing.
    """
    if not isinstance(item, dict):
        return None
    cve = item.get("cve", item)
    if not isinstance(cve, dict):
        return None

    cve_id = cve.get("id") or cve.get("CVE_data_meta", {}).get("ID")
    # published: 2.0 on cve; 1.1 on the item.
    published = cve.get("published") or item.get("publishedDate") or cve.get("publishedDate")
    if not cve_id or not published:
        return None

    vector, base_score = "", float("nan")
    metrics = cve.get("metrics") or item.get("metrics") or {}
    for key in ("cvssMetricV31", "cvssMetricV30", "cvssMetricV2"):
        entries = metrics.get(key) or []
        if entries:
            data = entries[0].get("cvssData", {})
            vector = str(data.get("vectorString", ""))
            base_score = float(data.get("baseScore", float("nan")) or float("nan"))
            break
    if not vector:  # 1.1: impact.baseMetricV3.cvssV3 (or V2), on the item
        impact = item.get("impact") or cve.get("impact") or {}
        for outer, inner in (("baseMetricV3", "cvssV3"), ("baseMetricV2", "cvssV2")):
            data = impact.get(outer, {}).get(inner, {})
            if data:
                vector = str(data.get("vectorString", ""))
                base_score = float(data.get("baseScore", float("nan")) or float("nan"))
                break

    # weaknesses (2.0) or problemtype.problemtype_data (1.1); both nest `description`.
    weaknesses = cve.get("weaknesses")
    if not weaknesses:
        weaknesses = (cve.get("problemtype") or {}).get("problemtype_data", [])
    cwes = [
        str(desc.get("value", ""))
        for weakness in (weaknesses or [])
        for desc in (weakness.get("description") or [])
        if str(desc.get("value", "")).startswith("CWE-")
    ]

    # references: a list (2.0) or {"reference_data": [...]} (1.1).
    raw_refs = cve.get("references") or item.get("references") or []
    if isinstance(raw_refs, dict):
        raw_refs = raw_refs.get("reference_data", [])
    refs = [str(ref.get("url", "")) for ref in raw_refs if isinstance(ref, dict)]

    # configurations: a list (2.0) or {"nodes": [...]} (1.1); on either level.
    configurations = cve.get("configurations") or item.get("configurations") or []
    vendors = sorted({
        parts[3]
        for node in (configurations if isinstance(configurations, list) else [configurations])
        for cpe in _iter_cpes(node)
        for parts in [str(cpe.get("criteria") or cpe.get("cpe23Uri") or "").split(":")]
        if len(parts) > 4 and parts[3]
    })

    return {
        "cve_id": str(cve_id),
        "published": str(published),
        "cvss_vector": vector,
        "base_score": base_score,
        "cwes": cwes,
        "vendors": vendors,
        "references": refs,
    }


def _iter_cpes(node: Any) -> Any:
    """Walk the nested NVD configuration nodes yielding CPE match dicts.

    ``cpeMatch`` is the 2.0 spelling, ``cpe_match`` the 1.1 one; nodes nest
    arbitrarily deep under ``nodes`` and ``children`` in both.
    """
    if isinstance(node, dict):
        yield from node.get("cpeMatch", []) or []
        yield from node.get("cpe_match", []) or []
        for key in ("nodes", "children"):
            for child in node.get(key, []) or []:
                yield from _iter_cpes(child)
    elif isinstance(node, list):
        for child in node:
            yield from _iter_cpes(child)


def build_frame(records: Any, kev: dict[str, str]) -> Any:
    """Assemble the feature frame and the KEV-within-365-days label."""
    import pandas as pd

    rows = list(records)
    if not rows:
        raise SystemExit("no usable NVD records parsed")
    frame = pd.DataFrame(rows)
    frame["published"] = pd.to_datetime(frame["published"], format="mixed", utc=True)

    # Label: in KEV within 365 days of publication. dateAdded is label-only.
    added = pd.to_datetime(
        frame["cve_id"].map(kev), format="mixed", utc=True, errors="coerce"
    )
    within = (added - frame["published"]).dt.days
    frame["label"] = ((within >= 0) & (within <= LABEL_HORIZON_DAYS)).fillna(False).astype(int)

    # Age, capped so it cannot encode "has survived this long unexploited".
    newest = frame["published"].max()
    frame["age_days"] = (
        (newest - frame["published"]).dt.days.clip(lower=0, upper=MAX_AGE_DAYS)
    )
    return frame


def featurise(frame: Any, top_cwe: list[str], top_vendors: list[str]) -> Any:
    """Expand the frame into the numeric design matrix (§9.1)."""
    import pandas as pd

    blocks = [
        pd.DataFrame([cvss_features(v) for v in frame["cvss_vector"]], index=frame.index),
        pd.DataFrame([reference_features(r) for r in frame["references"]], index=frame.index),
        frame[["base_score", "age_days"]].astype(float),
    ]
    cwe_block = pd.DataFrame(
        {f"cwe_{c.replace('CWE-', '')}": [int(c in row) for row in frame["cwes"]]
         for c in top_cwe},
        index=frame.index,
    )
    vendor_block = pd.DataFrame(
        {f"vendor_{v}": [int(v in row) for row in frame["vendors"]] for v in top_vendors},
        index=frame.index,
    )
    vendor_block["vendor_other"] = [
        int(not any(v in top_vendors for v in row)) for row in frame["vendors"]
    ]
    design = pd.concat([*blocks, cwe_block, vendor_block], axis=1)
    design["base_score"] = design["base_score"].fillna(design["base_score"].median())
    check_cve_features(list(design.columns))  # no EPSS/KEV, ever
    return design


def read_cve_list(path: Path) -> list[str]:
    """Read the CVE IDs our engine needs predictions for (``feeds/cve_list.yaml``)."""
    import yaml

    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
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
    if not ids:
        raise SystemExit(f"{path}: no CVE IDs found")
    return ids


def pr_auc(labels: Any, scores: Any) -> float:
    from sklearn.metrics import average_precision_score

    return float(average_precision_score(labels, scores))


def recall_at_precision(labels: Any, scores: Any, min_precision: float = 0.5) -> float:
    from sklearn.metrics import precision_recall_curve

    precision, recall, _ = precision_recall_curve(labels, scores)
    ok = precision >= min_precision
    return float(recall[ok].max()) if bool(ok.any()) else 0.0


def main(argv: list[str] | None = None) -> int:  # noqa: C901 - a linear notebook pipeline
    import pandas as pd
    from sklearn.linear_model import LogisticRegression

    parser = argparse.ArgumentParser(prog="ml.cve_model.train", description=__doc__)
    parser.add_argument("--nvd", type=Path, required=True, help="directory of NVD bulk JSON")
    parser.add_argument("--kev", type=Path, required=True, help="CISA KEV catalogue JSON")
    parser.add_argument("--cve-list", type=Path, default=Path("feeds/cve_list.yaml"))
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--models-out", type=Path, default=Path("models"))
    parser.add_argument("--ml-out", type=Path, default=Path("ml/out"))
    args = parser.parse_args(argv)

    for directory in (args.models_out, args.ml_out):
        directory.mkdir(parents=True, exist_ok=True)

    kev = load_kev(args.kev)
    print(f"KEV catalogue: {len(kev):,} CVEs")
    frame = build_frame(iter_nvd_records(args.nvd), kev)
    base_rate = float(frame["label"].mean())
    print(f"{len(frame):,} CVEs parsed; measured base rate {base_rate:.4%} (E7 expects ~0.55%)")

    parts = time_split(frame, "published")  # raises if the split leaks in time
    train, val, test = parts["train"], parts["val"], parts["test"]
    print(f"train {len(train):,} (<=2022) | val {len(val):,} (2023) | test {len(test):,} (2024)")

    # Vocabularies are taken from the TRAIN years only: deriving them from the
    # whole frame would let the test years shape the feature space.
    cwe_counts = pd.Series([c for row in train["cwes"] for c in row]).value_counts()
    vendor_counts = pd.Series([v for row in train["vendors"] for v in row]).value_counts()
    top_cwe = list(cwe_counts.head(TOP_CWE).index)
    top_vendors = list(vendor_counts.head(TOP_VENDORS).index)

    design = {name: featurise(part, top_cwe, top_vendors)
              for name, part in (("train", train), ("val", val), ("test", test))}
    features = list(design["train"].columns)
    print(f"{len(features)} features; no EPSS/KEV field (checked)")

    # --- baseline, then the gradient-boosted model ----------------------------
    baseline = LogisticRegression(
        class_weight="balanced", max_iter=2000, random_state=args.seed
    ).fit(design["train"], train["label"])
    baseline_auc = pr_auc(val["label"], baseline.predict_proba(design["val"])[:, 1])
    print(f"LogisticRegression baseline: val PR-AUC {baseline_auc:.4f}")

    model: Any = baseline
    model_name = "logreg"
    try:
        from xgboost import XGBClassifier

        positives = max(1, int(train["label"].sum()))
        booster = XGBClassifier(
            n_estimators=400,
            max_depth=6,
            learning_rate=0.05,
            subsample=0.9,
            colsample_bytree=0.9,
            scale_pos_weight=float((len(train) - positives) / positives),
            tree_method="hist",
            eval_metric="aucpr",
            random_state=args.seed,
        )
        booster.fit(design["train"], train["label"])
        booster_auc = pr_auc(val["label"], booster.predict_proba(design["val"])[:, 1])
        print(f"XGBoost: val PR-AUC {booster_auc:.4f}")
        if booster_auc >= baseline_auc:
            model, model_name = booster, "xgboost"
        print(f"selected {model_name} on the 2023 validation year")
    except ImportError:
        print("xgboost unavailable; keeping the logistic-regression baseline")

    # --- held-out 2024 metrics and the gate -----------------------------------
    test_scores = model.predict_proba(design["test"])[:, 1]
    test_auc = pr_auc(test["label"], test_scores)
    test_base = float(test["label"].mean())
    gate_passed = bool(test_auc > test_base)
    print(
        f"2024 test: PR-AUC {test_auc:.4f} vs base rate {test_base:.4%}"
        f" -> gate {'PASSED' if gate_passed else 'FAILED'}"
    )

    if model_name == "xgboost":
        model.save_model(args.models_out / "cve_xgb.json")
        try:
            import matplotlib

            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            import shap

            explainer = shap.TreeExplainer(model)
            sample = design["test"].sample(min(2000, len(design["test"])), random_state=args.seed)
            shap.summary_plot(explainer.shap_values(sample), sample, show=False)
            plt.tight_layout()
            plt.savefig(args.ml_out / "cve_shap.png", dpi=140)
            plt.close()
            print(f"wrote {args.ml_out / 'cve_shap.png'}")
        except ImportError:
            print("shap/matplotlib unavailable; skipping the SHAP summary")

    # --- predictions for the engine's CVE list --------------------------------
    if args.cve_list.exists():
        wanted = read_cve_list(args.cve_list)
        known = frame.set_index("cve_id")
        rows = known.reindex([c for c in wanted if c in known.index])
        predictions: dict[str, float] = {}
        if len(rows):
            scored = model.predict_proba(featurise(rows, top_cwe, top_vendors))[:, 1]
            predictions = {cve: round(float(p), 6) for cve, p in zip(rows.index, scored,
                                                                     strict=True)}
        missing = [c for c in wanted if c not in predictions]
        if missing:
            # Every ID in the list must get a prediction; fall back to the base rate
            # and say so loudly rather than shipping an incomplete file.
            print(f"WARNING: {len(missing)} CVE(s) absent from the NVD dump: {missing[:5]}")
            for cve in missing:
                predictions[cve] = round(base_rate, 6)
        ordered = {cve: predictions[cve] for cve in wanted}
        (args.models_out / "cve_model_predictions.json").write_text(
            json.dumps(ordered, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        print(f"wrote predictions for {len(ordered)} CVEs")
    else:
        print(
            f"{args.cve_list} not present yet (arrives with P1-A6); "
            "re-run with --cve-list to emit cve_model_predictions.json"
        )

    train_max = str(pd.to_datetime(train["published"]).max().date())
    test_min = str(pd.to_datetime(test["published"]).min().date())
    check_cve_time_split(train_max, test_min)

    (args.ml_out / "cve_metrics.json").write_text(
        json.dumps(
            {
                "metric": "PR-AUC",
                "value": round(test_auc, 6),
                "split": "2024",
                "base_rate": round(test_base, 6),
                "recall_at_precision_0.5": round(
                    recall_at_precision(test["label"], test_scores), 6
                ),
                "gate_passed": gate_passed,
                "selected_model": model_name,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (args.ml_out / "cve_splits.json").write_text(
        json.dumps(
            {
                "train_published_max": train_max,
                "val_years": [2023],
                "test_published_min": test_min,
                "label": "in KEV within 365 days of publication",
                "base_rate": round(base_rate, 6),
                "features": features,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    if not gate_passed:
        print("GATE FAILED: record 'MODEL unavailable' for cve_xgb in MODEL_CARD.md.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
