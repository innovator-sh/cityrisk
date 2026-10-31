# P3 — ML results record

Measured results from the Kaggle runs, kept for the demo and the write-up. Every number here is
read from the drop's own `metrics.json` / `splits.json`, not retyped from a console, and the file
hashes below identify exactly which artefacts produced them.

**Drop date:** 2026-10-31 · **Seed:** 42 · **Status:** all three models delivered and verified — `make ml-verify` reports **12/12 checks passed**.

**Every model here is a decision-support signal on public research telemetry.**
**Not for operational use.** No model is trained on labels our own generator produced (§0.2).

---

## 1. Headline results

| Model | What it detects | Metric | Value | Baseline | Lift | Gate |
|---|---|---|---|---|---|---|
| `hai_if` | Anomaly in water treatment (HAI process P3) | PR-AUC on `test4-5` | **0.2172** | positive rate 0.00796 | **27.3×** | **PASSED** |
| `msu_rf` | Attack vs natural fault on a power grid | macro-F1 on 3 held-out files | **0.5949** | — | — | **PASSED** |
| `msu_rf` | (same, Attack-vs-rest) | PR-AUC | **0.8283** | Attack rate 0.6906 | 1.20× | **PASSED** |
| `cve_xgb` | CVE exploitation within 365 days | PR-AUC on 2024 | **0.348142** | base rate 0.002678 | **130×** | **PASSED** |

**The one-line version for a slide:** the water-treatment detector is **27× better than chance** at
finding attack windows in held-out data, the grid classifier separates attack from fault at
**0.83 PR-AUC** against a 0.69 base rate, and the CVE model is **130× better than its base rate**
at picking which vulnerabilities get exploited within a year.

Each model's gate is a precommitted rule, not a number chosen after seeing the result: a model
only earns a `MODEL` badge if it beats its own baseline on data it never saw. A model that fails
is left out of `lr_table.json` entirely, so the system shows nothing rather than a hedged number.

---

## 2. `hai_if` — HAI 21.03 anomaly detector

**Data.** HAI 21.03 ICS testbed, process **P3 = water treatment** (Siemens S7-300).
Licence CC BY-SA 4.0, DOI 10.1145/3474718.3474719. Raw data never redistributed or committed.

**Rows loaded** (8 files, 1.32 M samples at 1 Hz):

| Role | Files | Rows |
|---|---|---|
| fit | `train1`, `train2`, `train3` | 216,001 + 226,801 + 478,801 = **921,603** |
| LR calibration | `test1`, `test2`, `test3` | 43,201 + 118,801 + 108,001 = **270,003** |
| held-out test | `test4`, `test5` | 39,601 + 92,401 = **132,002** |

The three roles are never mixed (§8.1). The detector is fitted on **normal `train1-3` windows
only** — 92,145 windows, all normal.

**Features.** 7 process tags, all `P3_*`:
`P3_FIT01` (flow), `P3_LCP01D` / `P3_LCV01D` (level-control pump / valve), `P3_LH` / `P3_LL`
(level high / low), `P3_LIT01` (level), `P3_PIT01` (pressure) — the real P3 water loop.
Windowed 60 s with a 10 s stride, summarised per tag by mean, std, min, max and (last − first).
`StandardScaler` fitted on the training split only. `P4_FEEDERS` was left empty for this run, so
no P4 feeder tags were added (see §6, Known limitations).

**Model.** `IsolationForest(n_estimators=300, contamination="auto", random_state=42)`.
Score = `-score_samples(X)`, so **higher = more anomalous**. One scoring function produces the
calibration scores, the LR table and the replay series.

**Results on `test4-5`** (never seen in fitting or calibration):

| | Value |
|---|---|
| PR-AUC | **0.217184** |
| Positive (attack-window) rate | 0.007961 |
| Lift over the base rate | **27.3×** |
| Recall at precision 0.5 | 0.171429 |
| Gate (PR-AUC > positive rate, §9.2) | **PASSED** |

**Note on the tag count.** The attached mirror exposes 79 `P1_`–`P4_` columns where HAI 21.03 is
documented as 78; the five non-tag columns (`time`, `attack`, `attack_P1..P3`) are exactly as
expected and no `attack_P4` is present, so this is a mirror packaging difference, not the wrong
release. The E14 hard stop (86 tags = 22.04/23.05) was not triggered.

---

## 3. `msu_rf` — MSU/ORNL grid attack-vs-fault classifier

**Data.** MSU/ORNL three-class power-system dataset, 15 files of 116 PMU measurements + 12 log
columns + `marker`. **Licence unverified → never redistributed, never committed** (§8.2).

**Split by file**, never by row — rows are autocorrelated, so a random row split would leak:

| Role | Files |
|---|---|
| train (and OOF LR calibration) | `data1`, `data2`, `data3`, `data6`, `data7`, `data8`, `data9`, `data11`, `data12`, `data13`, `data14`, `data15` (12) |
| held-out test (replayed by P5) | `data4`, `data5`, `data10` (3) |

The LR table is calibrated on **out-of-fold** scores over the 12 train files, so it never sees the
3 files P5 replays (D-014). `StratifiedGroupKFold` asserted per fold that no file crossed its own
split.

**Classes found.** `Attack` and `Natural` only — this mirror carries **no `NoEvent` rows**
(§6, Known limitations). Held-out mix: **69.1 % Attack / 30.9 % Natural**.

**Model.** `RandomForestClassifier(n_estimators=500, class_weight="balanced", random_state=42)`.
Impedance `inf` → NaN → capped at the **train** 99.9th percentile → median imputation, all fitted
on the training files only. P(Attack) smoothed with a **trailing** 10-row mean within each file in
time order — never centred, which would read the future (D-023).

**Results on the 3 held-out files:**

| | Value |
|---|---|
| macro-F1 | **0.594942** |
| Attack-vs-rest PR-AUC (smoothed score) | **0.828287** |
| Attack positive rate | 0.690623 |
| Gate (Attack PR-AUC > Attack rate, D-023) | **PASSED** |

macro-F1 of 0.59 is a three-class metric computed where only two classes exist; the Attack-vs-rest
PR-AUC of 0.83 is the figure that reflects what the model is used for.

---

## 4. `cve_xgb` — CVE exploitability fallback

**Data.** NVD CVE records published 2019–2024 (fetched from the NVD 2.0 REST API; the legacy 1.1
bulk feeds were retired and return HTTP 403) joined to the CISA KEV catalogue. Public-domain US
government data. Used **only when EPSS is unavailable** for a CVE — P2's `likelihood.py` prefers
EPSS when present.

**Label.** Added to KEV within 365 days of publication. Measured base rate across the whole
period: **0.002864** (0.286 %), against the ≈0.55 % that
erratum E7 anticipated.

**Split (E3), strictly by time — no k-fold, because a random fold trains on the future:**

| Role | Period | Boundary |
|---|---|---|
| train | 2019–2022 | latest published 2022-12-31 |
| validate | 2023 | model selection only |
| test | 2024 | earliest published 2024-01-01 |

`2022-12-31 < 2024-01-01` — every training row predates
every test row, asserted by `tests/test_ml_splits.py::test_time_split_no_leak`.

**Features: 108 columns, none of them a post-publication signal.**

| Family | Count |
|---|---|
| CVSS vector components (one-hot) | 22 |
| CWE (top 30, one-hot) | 30 |
| Vendor family (top 50 + other) | 51 |
| base score, age (capped 365 d), reference count, exploit-ref tag, ICS-advisory flag | 5 |

**No EPSS. No KEV dates. No other post-publication signal.** `check_cve_features()` rejects any
feature name containing `epss` or `kev` before training starts, and the CWE and vendor
vocabularies are built from the **training years only**, so the test years cannot shape the
feature space. Age is capped at the label horizon so it cannot encode "survived this long
unexploited".

**Model.** `LogisticRegression(class_weight="balanced")` baseline, then
`XGBClassifier(scale_pos_weight=…, tree_method="hist")`. **XGBoost was selected** on the 2023
validation year. SHAP summary saved to `ml/out/cve_shap.png`.

**Results on the 2024 test year:**

| | Value |
|---|---|
| PR-AUC | **0.348142** |
| Base rate (2024) | 0.002678 |
| Lift over the base rate | **130×** |
| Recall at precision 0.5 | 0.174312 |
| Gate (PR-AUC > base rate, §9.1) | **PASSED** |

**Sanity check on the output.** `models/cve_model_predictions.json` covers all 43 CVEs in
`feeds/cve_list.yaml`. The five highest-scoring are CVE-2021-22681 (0.990, Rockwell Logix),
CVE-2023-4966 (0.973, "Citrix Bleed"), CVE-2023-6448 (0.966, Unitronics default password),
CVE-2023-46805 (0.960, Ivanti) and CVE-2022-42475 (0.939, Fortinet) — all genuinely
KEV-listed, which is the behaviour we want from a model that never saw KEV membership as a
feature.

At a ~0.3 % base rate, precision stays low at any useful recall: this is a **ranking signal for
triage**, not a probability to act on alone. Recall at precision 0.5 is
0.174312, i.e. the model finds about
17 % of the CVEs that will be exploited while being
right half the time it fires.

## 5. Likelihood-ratio tables (what the engine actually consumes)

The engine does not consume a model's raw score. It consumes a **likelihood ratio** per score bin,
looked up by `engine.lr.lookup(table, model, score)`: 9 interior quantile edges from the normal
calibration scores define 10 bins, `LR_b` is Laplace-smoothed and clipped to `[0.5, 20]` (§9.4,
D-022).

| Model | Calibration split | Attack / normal rows | LR lowest bin | LR top bin | Built |
|---|---|---|---|---|---|
| `hai_if` | `test1-3` | 36 / 26,949 | 0.50 | **5.43** | 2026-10-31T14:57:49Z |
| `msu_rf` | OOF over 12 train files | 44,660 / 17,785 | 0.50 | **3.18** | 2026-10-31T15:18:32Z |

**Separation on the replayed held-out files** — mean LR the engine would apply to attack rows
versus normal rows:

| Replay file | Rows | Attack rows | Mean LR, attack | Mean LR, normal | Ratio |
|---|---|---|---|---|---|
| `hai_test4` | 3,955 | 53 (1.3 %) | 3.18 | 1.23 | **2.6×** |
| `hai_test5` | 9,235 | 52 (0.6 %) | 4.04 | 1.18 | **3.4×** |
| `msu_data4` | 5,202 | 3,402 (65.4 %) | 1.62 | 1.03 | 1.6× |
| `msu_data5` | 5,161 | 3,680 (71.3 %) | 1.72 | 1.05 | 1.6× |
| `msu_data10` | 5,569 | 3,921 (70.4 %) | 1.78 | 1.02 | **1.8×** |

A ratio above 1 means the table raises risk on attack rows and leaves it near neutral otherwise,
which is the behaviour P5 depends on.

**Independently checked:** rebuilding each table from its own calibration parquet reproduces
`lr`, `edges` and the bin counts **to 0.0** — build time and lookup time agree exactly, which is
what D-022 exists to guarantee.

---

## 6. Known limitations — state these before anyone asks

1. **Korean testbed, not an Indian utility.** HAI is a research testbed; its tag set, control
   logic and normal operating envelope differ from any real water utility. The detector is not
   calibrated to Indian infrastructure.
2. **An unsupervised detector flags novelty, not attack.** Maintenance, seasonal change or a new
   setpoint reads as anomalous to `hai_if`.
3. **No `NoEvent` class in the MSU mirror.** §8.2 expects ~71/23/6 Attack/Natural/NoEvent; this
   mirror has only Attack and Natural, so macro-F1 is computed over two classes. The 69 % Attack
   share confirms the dataset is right; the no-event rows are simply absent.
4. **`hai_if` used 7 P3 tags and no P4 feeders.** `P4_FEEDERS` was left empty, so the spec's "P3
   tags plus the P4 tags that feed P3" is only partly satisfied. The exact list is recorded in
   `splits.json`, and adding feeders is the obvious next improvement.
5. **MSU's licence is unverified.** Raw data is never redistributed; only derived scores leave the
   notebook, and the replay series stay git-ignored (D-033 is still open).
6. **Trailing smoothing costs latency.** `msu_rf` delays detection by up to 10 rows by
   construction — the deliberate price of never reading the future.
7. **Two models, one city.** These score public research telemetry that P5 replays *as though* it
   were city telemetry. That telemetry is badged accordingly and is never presented as live
   measurement of real infrastructure.

---

## 7. Provenance — the exact artefacts behind these numbers

Produced on Kaggle, 2026-10-31:

```
python 3.13.15 · numpy 2.1.3 · pandas 2.3.3 · scikit-learn 1.6.1
xgboost 3.4.1 · joblib 1.6.0 · shap 0.52.0
Linux-6.18.55+-x86_64-with-glibc2.39 · seed 42
```

sha256 (first 16 hex) and size of each delivered file:

| Path | sha256 | bytes |
|---|---|---|
| `models/lr_table.json` | `0f1cde15e89fe7a7…` | 2,028 |
| `models/metrics.json` | `25bc76f94af648f6…` | 615 |
| `models/splits.json` | `5d9898aad22b13fc…` | 3,302 |
| `models/ENV.json` | `a694db73aaf94471…` | 225 |
| `models/MODEL_CARD.md` | `7688cd62005e740f…` | 6,688 |
| `models/README.md` | `51e45f222b2b9436…` | 2,736 |
| `models/cve_model_predictions.json` | `34cee39e964bb0a8…` | 1,226 |
| `ml/out/hai_metrics.json` | `76e19371bf555857…` | 159 |
| `ml/out/hai_splits.json` | `73db07e7760965b1…` | 313 |
| `ml/out/hai_calib.parquet` | `6ab9fa1d19646e69…` | 268,021 |
| `ml/out/msu_metrics.json` | `132bf38f0afe38e6…` | 186 |
| `ml/out/msu_splits.json` | `8c273f6c58219e12…` | 375 |
| `ml/out/msu_calib.parquet` | `bd67373828f8a548…` | 148,746 |
| `ml/out/cve_metrics.json` | `ef66c44e9df5acb0…` | 183 |
| `ml/out/cve_splits.json` | `64906bcacf6f3f7a…` | 2,239 |
| `ml/out/cve_shap.png` | `e2cf7c14009d596c…` | 128,418 |
| `data/city/replay/hai_test4.parquet` | `53156b7371b9d782…` | 74,147 |
| `data/city/replay/hai_test5.parquet` | `661f23068729b26a…` | 173,890 |
| `data/city/replay/msu_data4.parquet` | `50189f00b2b0ca31…` | 67,125 |
| `data/city/replay/msu_data5.parquet` | `31af016662bfa4a5…` | 66,538 |
| `data/city/replay/msu_data10.parquet` | `445667c63a0a00ac…` | 70,841 |

Reproduce with `ml/notebooks/p3_1_hai_anomaly.ipynb` and `p3_2_msu_classifier.ipynb` (attach
HAI 21.03 and the MSU mirror; seed 42), then `python -m ml.lr_table build …` per model.

---

## 8. How these numbers reach the UI

1. `engine.lr.lookup(table, model, score)` turns a replayed score into a likelihood ratio.
2. P5 applies that ratio to the affected asset's risk and labels the change `MODEL`.
3. The badge detail string comes from `models/metrics.json` verbatim —
   e.g. `"hai_if: PR-AUC 0.217184 on test4-5"`. Nothing is retyped.
4. A model absent from `lr_table.json` failed its gate, so `lookup` raises and no badge appears.
5. Until a verified drop lands, the runtime reads `tests/fixtures/ml_stub/`, where every
   `gate_passed` is `false` and every replay row is badged `SYNTHETIC` — so a demo can never show
   a `MODEL` number that no model earned.
