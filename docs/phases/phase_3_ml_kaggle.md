# Phase 3 — ML on Kaggle: anomaly detector, grid classifier, CVE model, LR table, model card

**Goal:** two anomaly/attack models trained on public labelled ICS data (HAI 21.03, MSU/ORNL), one CVE exploitability fallback model trained on KEV labels with a time split, a likelihood-ratio table the engine can consume, and a model card. Nothing here trains on labels our generator made.

**Owner:** external ML collaborator (Steps P3-1…P3-5 are their work order). **Our side:** P3-INT only: stub, verifier, swap-in. **Budget:** 6–8 hours, runs in parallel with P1–P2. **Spec:** §8, §9, §10.4, errata E3, E4, E7, E14, E15.

> **The interface is the [Delivery contract](#delivery-contract-ml-collaborator--us) below.** Anything the collaborator sends must match it; anything not in it is optional. Changing a field needs agreement on both sides and a `defects.md` entry (D-001).

## Prerequisites
- P0 DONE (for `config/assumptions.yaml` keys `seed`, `lr_bins`, `lr_clip`, and the `models/` layout). Nothing from P1/P2 is required to start, except that P3-3's predictions file needs `feeds/cve_list.yaml`, which we send after P1-A6.
- Kaggle account with GPU quota. Datasets attached: `icsdataset/hai-security-dataset` (HAI), `bachirbarika/power-system` (MSU mirror) or the UAH `.7z` archives uploaded as a private dataset. Licence note: HAI CC BY-SA 4.0 (cite DOI 10.1145/3474718.3474719); MSU licence unverified → never redistribute, never commit (§8.2).

## Scope
**In:** three Kaggle notebooks exported to `ml/notebooks/`, reusable Python under `ml/`, exported artefacts under `models/`, `models/lr_table.json`, `models/MODEL_CARD.md`, split-leakage tests.
**Out:** deep autoencoders, GNNs, city-breach classifiers (§9.6). Runtime replay/SSE (P5).

## Deliverables
```
ml/
  common/windows.py        sliding windows + per-tag stats (mean,std,min,max,last−first)
  common/splits.py         file-grouped split helpers; time-split helper for CVEs
  hai_anomaly/train.py     IsolationForest (+ optional PCA 95 %) on HAI 21.03 P3
  msu_classifier/train.py  RandomForest three-class, leave-files-out
  cve_model/train.py       LogReg → XGBoost, time split 2019–22 / 2023 / 2024
  lr_table.py              build lr_table.json from a scored, labelled validation split
  notebooks/*.ipynb        the Kaggle notebooks as run (outputs kept)
models/
  hai_if.joblib  hai_scaler.joblib  hai_pca.joblib (optional)
  msu_rf.joblib  msu_imputer.joblib
  cve_xgb.json   cve_model_predictions.json  (per CVE in feeds/cve_list.yaml: p_model)
  lr_table.json  MODEL_CARD.md
tests/test_ml_splits.py  tests/test_lr_table.py
```
Large binaries are git-ignored; `lr_table.json`, `metrics.json`, `cve_model_predictions.json`, `splits.json`, `ENV.json`, `README.md` and `MODEL_CARD.md` are committed (small; needed at runtime or by tests). Scored replay series go to `data/city/replay/` and stay local (D-033).

## Step P3-1 HAI 21.03 anomaly detector (§8.1, §9.2, E4)
1. Load `hai-21.03/train1..3.csv.gz`, `test1..5.csv.gz` with `pd.read_csv(parse_dates=['time'])`. Label columns: `attack, attack_P1, attack_P2, attack_P3`. Assert 78 tag columns (E14: 86 means you loaded 22.04/23.05 — stop).
2. **Process mapping is P3 = water treatment (Siemens S7-300).** P1 is the boiler. Features: all `P3_*` tags plus `P4_*` tags that feed P3 (list them in the notebook from the HAI README). Window label = `max(attack_P3)` over the window.
3. Windows: 60 s, stride 10 s; per tag mean/std/min/max/(last−first). `StandardScaler` fit on train only. Optional PCA keeping 95 % variance.
4. `IsolationForest(n_estimators=300, contamination="auto", random_state=42)` fit on **normal train windows only**.
5. Split (§8.1): train1–3 → fit; test1–3 → LR-table calibration split; test4–5 → held-out test. Never mix.
6. Metrics on test4–5: PR-AUC, recall at precision 0.5, positive rate. **Gate:** held-out PR-AUC must exceed the positive rate; otherwise write `MODEL unavailable` in the card and do not export `lr_table.json` for HAI.
7. Export scaler, PCA, model with `joblib`. Score = `-IsolationForest.score_samples(X)` (higher = more anomalous; contract). Save scored test1–3 windows (`score, label`) to `ml/out/hai_calib.parquet` for P3-4, and scored test4 and test5 windows to `data/city/replay/hai_test4.parquet` / `hai_test5.parquet` (contract schema). Because P5 replays these pre-scored files, our runtime never loads the joblib models (D-025).

## Step P3-2 MSU/ORNL grid attack-vs-fault classifier (§8.2, §9.3)
1. Load the 15 three-class CSVs. Columns: 116 PMU (`R1-PA1:VH` …) + 12 log columns + `marker`. Read the exact `marker` strings from the files; map to `Attack / Natural / NoEvent`. Expect roughly 71 / 23 / 6 % (§8.2).
2. Impedance columns contain `inf` → NaN → cap at the **train** 99.9th percentile; `SimpleImputer(median)` fit on train.
3. **Split by file:** 12 train / 3 test, or `StratifiedGroupKFold(groups=file_id)`. Rows are autocorrelated; a random split is a leak and `tests/test_ml_splits.py::test_msu_group_split` asserts no file appears in both sides.
4. `RandomForestClassifier(n_estimators=500, class_weight="balanced", random_state=42)`; XGBoost GPU only if time remains.
5. Metric: macro-F1 on held-out files; also P(Attack) smoothed with a **trailing** 10-row rolling mean (§9.3; `rolling(10, min_periods=1).mean()` in time order within each file; never centred, because a centred window reads the future, D-023). This smoothed probability is the MSU score and is what P5 replays as "Substation-07 relay". Gate (proposed, D-023; §9 defines none for MSU): on held-out files, the PR-AUC of the smoothed score for Attack-vs-rest must exceed the Attack positive rate.
6. Export model + imputer. The LR table needs a calibration split that is disjoint from the replayed files: use `StratifiedGroupKFold` out-of-fold scores on the 12 train files → `ml/out/msu_calib.parquet`, and the 3 held-out files → `data/city/replay/msu_<file_id>.parquet` (contract schema). Never build the LR table from the files that are replayed (D-014; HAI already separates them as test1–3 vs test4–5).

## Step P3-3 CVE exploitability fallback (§9.1, E3, E7)
1. Data: NVD CVE records published 2019–2024 (bulk JSON feeds downloaded in the notebook; this is dev-time, allowed) joined to KEV (`dateAdded`).
2. **Label:** added to KEV within 365 days of publication. Base rate ≈ 0.55 % (E7). Report the measured rate.
3. Features: CVSS vector components, base score, top-30 CWE one-hot, vendor family (top-50 + other), ICS-advisory flag, reference count, exploit-reference tag, age capped at 365 days. **Never:** EPSS, KEV dates, any post-publication signal.
4. **Split:** train 2019–2022, validate 2023, test 2024. No k-fold (E3). `tests/test_ml_splits.py::test_time_split_no_leak` asserts `max(train.published) < min(test.published)` and that EPSS is not in the feature list.
5. Models: `LogisticRegression(class_weight="balanced")` baseline, then `XGBClassifier(scale_pos_weight=..., tree_method="hist", device="cuda")`. SHAP `TreeExplainer` summary saved as `ml/out/cve_shap.png`.
6. Metrics: PR-AUC vs base rate, recall at precision 0.5, calibration plot.
7. Export `cve_xgb.json` and `cve_model_predictions.json` = `{cve_id: p_model}` for every CVE in `feeds/cve_list.yaml` (P2's `likelihood.py` reads this when EPSS is null).

## Step P3-4 Likelihood-ratio table (§9.4)
`ml/lr_table.py build --calib ml/out/hai_calib.parquet --bins 10 --clip 0.5 20 --out models/lr_table.json`. Every detail below is fixed so that their build and our lookup agree exactly (D-022):
- `edges = numpy.quantile(normal_calib_scores, [0.1, 0.2, …, 0.9])`: **9 interior cut points** (non-decreasing) define **10 bins**;
- bin index of any score = `numpy.searchsorted(edges, score, side="right")` → 0…9, used at build time **and** lookup time; ties just leave a bin empty;
- `LR_b = ((n_att,b + 1)/(N_att + 10)) / ((n_norm,b + 1)/(N_norm + 10))` (Laplace);
- clip to `[0.5, 20]`;
- write the contract schema under key `hai_if`. Repeat for MSU with the smoothed P(Attack) as the score, under key `msu_rf`; positive class = Attack, negative = Natural + NoEvent;
- a model that fails its gate is left out of the file, not written with a warning.
`tests/test_lr_table.py` (ours, runs on the drop or on the stub): `len(edges) == 9`, `len(lr) == 10`, edges non-decreasing, every LR within clip, counts sum to split sizes, and rebuilding from `ml/out/*_calib.parquet` reproduces `lr` to 1e-9 when that file is present.

## Step P3-5 Model card (§9.5)
`models/MODEL_CARD.md`, one section per model: data + licence + version, split strategy, metrics (with the gate result), failure modes (e.g. "trained on a Korean testbed; not calibrated to Indian water utilities"), and the line **"Not for operational use."** The API's `/model-card` (P4) serves this file; the `MODEL` badge detail string is `"<model>: <metric name> <value> on <split>"` read from a small `models/metrics.json` you also write.

## Delivery contract (ML collaborator → us)

### Package
One zip, `cityrisk_ml_drop_<YYYYMMDD>.zip`, with paths that mirror the repo root so it can be unpacked in place after review. Never include raw HAI, MSU or NVD files.

| Path | Required | In git | Content |
|---|---|---|---|
| `models/lr_table.json` | yes, for each model that passed its gate | yes | schema below |
| `models/metrics.json` | yes | yes | schema below; the single source of `MODEL` badge text |
| `models/MODEL_CARD.md` | yes | yes | §9.5: data + licence + version, split, metrics with gate result, failure modes, **"Not for operational use."** |
| `models/splits.json` | yes | yes | schema below; lets our split tests run in CI without the datasets (D-024) |
| `models/ENV.json` | yes | yes | `{python, numpy, pandas, scikit_learn, xgboost, joblib, shap, platform, seed}` as actually run |
| `models/cve_model_predictions.json` | yes, after we send `feeds/cve_list.yaml` | yes | `{cve_id: p_model}` for every ID in our list, floats in [0, 1] |
| `models/README.md` | yes | yes | sha256 and size of every file in the drop; how to regenerate each |
| `data/city/replay/hai_test4.parquet`, `hai_test5.parquet` | yes | no (D-033) | scored held-out windows |
| `data/city/replay/msu_<file_id>.parquet` (×3 held-out files) | yes | no | scored held-out rows |
| `ml/out/hai_calib.parquet`, `ml/out/msu_calib.parquet` | yes | no | calibration scores, so we can rebuild and check `lr_table.json` |
| `ml/notebooks/*.ipynb`, `ml/**/*.py` | yes | yes | as run, outputs kept |
| `models/*.joblib`, `models/cve_xgb.json` | optional | no | audit only; our runtime never loads them (D-025) |
| `models/UNAVAILABLE` | only if no model passed | yes | one line per model with the reason; P5 then uses `SyntheticReplay` |

### Score convention
- `hai_if`: `-IsolationForest.score_samples(window_features)`, so **higher = more anomalous**.
- `msu_rf`: P(Attack) smoothed with a **trailing** 10-row mean.
- The same function produces the calibration scores, the LR table and the replay files.

### `models/lr_table.json`
```json
{
  "hai_if": {
    "model": "hai_if", "score": "-score_samples (higher = more anomalous)",
    "split": "test1-3", "n_bins": 10, "clip": [0.5, 20],
    "edges": [9 floats], "lr": [10 floats],
    "counts": {"attack": [10 ints], "normal": [10 ints]},
    "built_at": "<ISO 8601 UTC>"
  },
  "msu_rf": {"...": "same fields; split = OOF on 12 train files; attack = Attack, normal = Natural + NoEvent"}
}
```

### `models/metrics.json`
```json
{
  "hai_if":  {"metric": "PR-AUC", "value": 0.0, "split": "test4-5", "positive_rate": 0.0, "recall_at_precision_0.5": 0.0, "gate_passed": true},
  "msu_rf":  {"metric": "macro-F1", "value": 0.0, "split": "held-out files <ids>", "attack_pr_auc": 0.0, "attack_positive_rate": 0.0, "gate_passed": true},
  "cve_xgb": {"metric": "PR-AUC", "value": 0.0, "split": "2024", "base_rate": 0.0, "recall_at_precision_0.5": 0.0, "gate_passed": true}
}
```
Gates: HAI PR-AUC > positive rate (§9.2); CVE PR-AUC > base rate (§9.1); MSU Attack-vs-rest PR-AUC > Attack positive rate (proposed, D-023). The `MODEL` badge detail is `"<model>: <metric> <value> on <split>"`.

### `models/splits.json`
```json
{
  "hai": {"fit": ["train1", "train2", "train3"], "calib": ["test1", "test2", "test3"], "test": ["test4", "test5"], "n_tags_loaded": 78, "feature_tags": ["P3_...", "P4_..."]},
  "msu": {"train_files": ["..."], "test_files": ["..."], "marker_values": ["..."], "marker_map": {"<raw>": "Attack|Natural|NoEvent"}},
  "cve": {"train_published_max": "YYYY-MM-DD", "val_years": [2023], "test_published_min": "YYYY-MM-DD", "label": "in KEV within 365 days of publication", "base_rate": 0.0, "features": ["..."]}
}
```

### Replay files (parquet, rows in time order, one file per source file)
- HAI: `ts` (window end timestamp), `score` (float), `label` (int, max `attack_P3` over the window), `label_any` (int, max `attack`).
- MSU: `row` (int), `p_attack_raw` (float), `score` (smoothed, float), `marker` (string exactly as in the file), `label` (int, 1 = Attack).

### What we send the collaborator
`config/assumptions.yaml` (`seed`, `lr_bins`, `lr_clip`) after P0; `feeds/cve_list.yaml` after P1-A6. If either changes, we resend it.

## P3-INT — Integration (our side, owner B)
Never blocks the critical path; runs whenever a drop arrives.
1. **Stub first (during P2/P4):** `scripts/make_ml_stub.py` writes a contract-conformant fake drop to `tests/fixtures/ml_stub/`: an `lr_table.json` built from `SyntheticReplay` scores; `metrics.json` with `gate_passed: false`, so no `MODEL` badge can appear; replay parquet badged `SYNTHETIC`. P5 builds and tests against it.
2. **Verifier:** `scripts/verify_ml_artifacts.py <drop_dir>` (`make ml-verify DROP=…`). It checks:
   - every required file is present and every JSON matches the schemas above;
   - sha256 values match `models/README.md`;
   - `len(edges) == 9`, `len(lr) == 10`, LRs within clip, and a rebuild from `ml/out/*_calib.parquet` matches `lr_table.json` to 1e-9;
   - replay parquet columns and dtypes;
   - every CVE in `feeds/cve_list.yaml` has a prediction;
   - `splits.json` sides are disjoint, `max(train) < min(test)` for CVEs, and no feature name contains `epss` or `kev`.

   It prints PASS/FAIL per check.
3. **Swap:** on a branch, unpack the drop at the repo root, run `make ml-verify && make test && make smoke`, then commit only the "In git = yes" files as `P3-INT: ML drop <date>`.
4. **Failure:** a failed check goes into `defects.md` and back to the collaborator; we keep running on the stub.

## Interlink with other phases
- P2 reads `models/cve_model_predictions.json` if present; absent → `p_v=None` path. P2 tests the `MODEL` branch with its own fixture file and never waits for the drop (D-020).
- P5 reads `models/lr_table.json` through `engine.lr` and replays the pre-scored parquet files, never the joblib models (D-025, D-029). Until the drop lands, P5 uses `tests/fixtures/ml_stub/`.
- If Kaggle download of HAI via GitHub LFS fails, use the Kaggle mirror (§8.3). If no dataset loads at all, the collaborator sends `models/UNAVAILABLE`; P5 labels telemetry `SYNTHETIC` and hides `MODEL` badges (§8.3).

## Acceptance
Collaborator side (proved by their drop):
- HAI held-out PR-AUC > positive rate (or `MODEL unavailable` recorded).
- MSU macro-F1 reported on held-out files; no file leakage; MSU gate result recorded.
- CVE model PR-AUC > base rate on the 2024 test year; feature list contains no EPSS/KEV field.
- `models/README.md` lists every file with sha256 and how to regenerate it.

Our side (P3-INT):
- `make ml-verify DROP=<unpacked drop>` prints PASS for every check.
- `pytest tests/test_ml_splits.py tests/test_lr_table.py` green against the committed `models/` files (against the stub before the drop).
- `make test && make smoke` still green after the swap.

## Handoff → P5
Record in `docs/PHASE_STATUS.md` (from the drop): metric values, which models passed their gate, the HAI tag list used, the `marker` strings found in MSU, the drop date and its `models/README.md` hashes. The lookup P5 calls is ours: `engine.lr.lookup(table, model, score) → lr`, implementing the contract's `searchsorted` rule. Update `defects.md`.
