# Phase 3 — ML on Kaggle: anomaly detector, grid classifier, CVE model, LR table, model card

**Goal:** two anomaly/attack models trained on public labelled ICS data (HAI 21.03, MSU/ORNL), one CVE exploitability fallback model trained on KEV labels with a time split, a likelihood-ratio table the engine can consume, and a model card. Nothing here trains on labels our generator made.

**Owner:** M. **Budget:** 6–8 hours, runs in parallel with P1–P2. **Spec:** §8, §9, §10.4, errata E3, E4, E7, E14, E15.

## Prerequisites
- P0 DONE (for `config/assumptions.yaml` keys `lr_bins`, `lr_clip`, and the `models/` layout). Nothing from P1/P2 is required to start.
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
Large binaries are git-ignored; `lr_table.json`, `cve_model_predictions.json` and `MODEL_CARD.md` are committed (small, needed at runtime).

## Step P3-1 HAI 21.03 anomaly detector (§8.1, §9.2, E4)
1. Load `hai-21.03/train1..3.csv.gz`, `test1..5.csv.gz` with `pd.read_csv(parse_dates=['time'])`. Label columns: `attack, attack_P1, attack_P2, attack_P3`. Assert 78 tag columns (E14: 86 means you loaded 22.04/23.05 — stop).
2. **Process mapping is P3 = water treatment (Siemens S7-300).** P1 is the boiler. Features: all `P3_*` tags plus `P4_*` tags that feed P3 (list them in the notebook from the HAI README). Window label = `max(attack_P3)` over the window.
3. Windows: 60 s, stride 10 s; per tag mean/std/min/max/(last−first). `StandardScaler` fit on train only. Optional PCA keeping 95 % variance.
4. `IsolationForest(n_estimators=300, contamination="auto", random_state=42)` fit on **normal train windows only**.
5. Split (§8.1): train1–3 → fit; test1–3 → LR-table calibration split; test4–5 → held-out test. Never mix.
6. Metrics on test4–5: PR-AUC, recall at precision 0.5, positive rate. **Gate:** held-out PR-AUC must exceed the positive rate; otherwise write `MODEL unavailable` in the card and do not export `lr_table.json` for HAI.
7. Export scaler, PCA, model with `joblib`. Save scored test1–3 windows (`score, label`) to `ml/out/hai_calib.parquet` for P3-4.

## Step P3-2 MSU/ORNL grid attack-vs-fault classifier (§8.2, §9.3)
1. Load the 15 three-class CSVs. Columns: 116 PMU (`R1-PA1:VH` …) + 12 log columns + `marker`. Read the exact `marker` strings from the files; map to `Attack / Natural / NoEvent`. Expect roughly 71 / 23 / 6 % (§8.2).
2. Impedance columns contain `inf` → NaN → cap at the **train** 99.9th percentile; `SimpleImputer(median)` fit on train.
3. **Split by file:** 12 train / 3 test, or `StratifiedGroupKFold(groups=file_id)`. Rows are autocorrelated; a random split is a leak and `tests/test_ml_splits.py::test_msu_group_split` asserts no file appears in both sides.
4. `RandomForestClassifier(n_estimators=500, class_weight="balanced", random_state=42)`; XGBoost GPU only if time remains.
5. Metric: macro-F1 on held-out files; also P(Attack) smoothed with a 10-row rolling mean (§9.3) — this smoothed probability is what P5 replays as "Substation-07 relay".
6. Export model + imputer; save scored held-out rows to `ml/out/msu_calib.parquet`.

## Step P3-3 CVE exploitability fallback (§9.1, E3, E7)
1. Data: NVD CVE records published 2019–2024 (bulk JSON feeds downloaded in the notebook; this is dev-time, allowed) joined to KEV (`dateAdded`).
2. **Label:** added to KEV within 365 days of publication. Base rate ≈ 0.55 % (E7). Report the measured rate.
3. Features: CVSS vector components, base score, top-30 CWE one-hot, vendor family (top-50 + other), ICS-advisory flag, reference count, exploit-reference tag, age capped at 365 days. **Never:** EPSS, KEV dates, any post-publication signal.
4. **Split:** train 2019–2022, validate 2023, test 2024. No k-fold (E3). `tests/test_ml_splits.py::test_time_split_no_leak` asserts `max(train.published) < min(test.published)` and that EPSS is not in the feature list.
5. Models: `LogisticRegression(class_weight="balanced")` baseline, then `XGBClassifier(scale_pos_weight=..., tree_method="hist", device="cuda")`. SHAP `TreeExplainer` summary saved as `ml/out/cve_shap.png`.
6. Metrics: PR-AUC vs base rate, recall at precision 0.5, calibration plot.
7. Export `cve_xgb.json` and `cve_model_predictions.json` = `{cve_id: p_model}` for every CVE in `feeds/cve_list.yaml` (P2's `likelihood.py` reads this when EPSS is null).

## Step P3-4 Likelihood-ratio table (§9.4)
`ml/lr_table.py build --calib ml/out/hai_calib.parquet --bins 10 --clip 0.5 20 --out models/lr_table.json`:
- 10 quantile bin edges from **normal** validation scores;
- `LR_b = ((n_att,b + 1)/(N_att + 10)) / ((n_norm,b + 1)/(N_norm + 10))` (Laplace);
- clip to `[0.5, 20]`;
- write `{model: "hai_if", split: "test1-3", edges: [...], lr: [...], counts: {...}, built_at}`. Repeat for MSU with P(Attack) as the score, under key `msu_rf`.
`tests/test_lr_table.py`: edges monotonic, 10 bins, every LR within clip, counts sum to split sizes.

## Step P3-5 Model card (§9.5)
`models/MODEL_CARD.md`, one section per model: data + licence + version, split strategy, metrics (with the gate result), failure modes (e.g. "trained on a Korean testbed; not calibrated to Indian water utilities"), and the line **"Not for operational use."** The API's `/model-card` (P4) serves this file; the `MODEL` badge detail string is `"<model>: <metric name> <value> on <split>"` read from a small `models/metrics.json` you also write.

## Interlink with other phases
- P2 reads `models/cve_model_predictions.json` if present; absent → `p_v=None` path. Commit this file first so P2 can test the `MODEL` branch.
- P5 reads `models/lr_table.json` and the joblib models for replay. Commit `lr_table.json` as soon as P3-4 passes, even if the model card is still a stub.
- If Kaggle download of HAI via GitHub LFS fails, use the Kaggle mirror (§8.3). If no dataset loads at all, write `models/UNAVAILABLE` and tell P5 to label telemetry `SYNTHETIC` and hide `MODEL` badges (§8.3).

## Acceptance
- `pytest tests/test_ml_splits.py tests/test_lr_table.py` green.
- `models/lr_table.json`, `models/cve_model_predictions.json`, `models/metrics.json`, `models/MODEL_CARD.md` committed; binaries present locally and listed in `models/README.md` with sha256 and how to regenerate.
- HAI held-out PR-AUC > positive rate (or `MODEL unavailable` recorded).
- MSU macro-F1 reported on held-out files; no file leakage.
- CVE model PR-AUC > base rate on the 2024 test year; feature list contains no EPSS/KEV field.

## Handoff → P5
Record in `docs/PHASE_STATUS.md`: metric values, which models passed their gate, the HAI tag list used, the `marker` strings found in MSU, and the exact `score → bin` function signature P5 must call (`ml.lr_table.lookup(model, score) → lr`).
