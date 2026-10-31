# Model card — CityRisk ML components

**Status: awaiting the drop.** The three models are produced by the external ML collaborator and
delivered as a drop that must pass `make ml-verify` (see `docs/phases/phase_3_ml_kaggle.md`,
Delivery contract). Until a drop lands, the runtime reads `tests/fixtures/ml_stub/`, every
`gate_passed` there is `false`, and **no `MODEL` badge is shown anywhere** (research.md §0.2).

The collaborator replaces this file wholesale. The structure below is what §9.5 requires of it:
one section per model, each with data + licence + version, split strategy, metrics with the gate
result, and failure modes. `models/metrics.json` is the single source of the `MODEL` badge detail
string, `"<model>: <metric name> <value> on <split>"`.

Never trained on labels our own generator produced (§0.2).

---

## `hai_if` — HAI 21.03 anomaly detector (water treatment, process P3)

- **Data:** HAI 21.03 testbed, process P3 (water treatment, Siemens S7-300). 78 tag columns;
  features are the `P3_*` tags plus the `P4_*` tags that feed P3, windowed at 60 s with a 10 s
  stride and summarised per tag (mean, std, min, max, last − first).
- **Licence:** CC BY-SA 4.0. Cite DOI 10.1145/3474718.3474719. Raw data is never redistributed or
  committed; only derived scores leave the notebook.
- **Version:** _to be filled from the drop_ (`models/ENV.json` records the exact library versions).
- **Split (§8.1), never mixed:** `train1-3` fit (normal windows only) · `test1-3` LR-table
  calibration · `test4-5` held out. Window label is `max(attack_P3)`.
- **Score convention:** `-IsolationForest.score_samples(X)` — higher = more anomalous. The same
  function produces the calibration scores, the LR table and the replay series.
- **Metrics:** _from the drop_ — PR-AUC on `test4-5` vs the positive rate, and recall at
  precision 0.5.
- **Gate (§9.2):** held-out PR-AUC must exceed the positive rate. A model that fails is recorded
  as `MODEL unavailable` here and left out of `models/lr_table.json` entirely.
- **Failure modes:**
  - Trained on a Korean research testbed; **not calibrated to Indian water utilities** — the tag
    set, control logic and normal operating envelope all differ.
  - An unsupervised detector fitted on normal data flags *novelty*, not *attack*: maintenance,
    seasonal change or a new setpoint reads as anomalous.
  - Scores are only comparable within this model and this feature pipeline.

## `msu_rf` — MSU/ORNL grid attack-vs-fault classifier

- **Data:** MSU/ORNL three-class power-system dataset, 15 files, 116 PMU measurements + 12 log
  columns + `marker`. Raw `marker` strings are read from the files and mapped to
  `Attack / Natural / NoEvent`; the mapping is recorded in `models/splits.json`.
- **Licence:** **unverified.** Never redistributed, never committed (§8.2).
- **Version:** _to be filled from the drop_.
- **Split (§8.2):** by **file**, 12 train / 3 held out. Rows are autocorrelated, so a random row
  split would leak. The LR table is calibrated on out-of-fold scores over the 12 train files,
  keeping it disjoint from the 3 files P5 replays (D-014).
- **Score convention:** P(Attack) smoothed with a **trailing** 10-row mean within each file in
  time order. Never centred — a centred window would read the future (D-023).
- **Metrics:** _from the drop_ — macro-F1 on the held-out files, plus the smoothed Attack-vs-rest
  PR-AUC against the Attack positive rate.
- **Gate (proposed, D-023; §9 defines none for MSU):** smoothed Attack-vs-rest PR-AUC must exceed
  the Attack positive rate.
- **Failure modes:**
  - Distinguishes *attack* from *natural fault* on one simulated transmission testbed; a real
    distribution network's fault signatures differ.
  - The three classes are imbalanced (roughly 71 / 23 / 6 %); macro-F1 hides per-class collapse,
    so the per-class report belongs in the drop.
  - Trailing smoothing delays detection by up to 10 rows by construction.

## `cve_xgb` — CVE exploitability fallback

- **Data:** NVD CVE records published 2019–2024 joined to the CISA KEV catalogue. Used only when
  EPSS is unavailable for a CVE; P2's `likelihood.py` prefers EPSS when present.
- **Licence:** NVD and KEV are US-government public-domain data.
- **Version:** _to be filled from the drop_.
- **Label:** added to KEV within 365 days of publication. Base rate ≈ 0.55 % (E7); the drop
  reports the **measured** rate.
- **Features:** CVSS vector components, base score, top-30 CWE one-hot, vendor family (top-50 +
  other), ICS-advisory flag, reference count, exploit-reference tag, age capped at 365 days.
  **Never** EPSS, KEV dates or any other post-publication signal; the CWE and vendor vocabularies
  are drawn from the training years only.
- **Split (E3):** train 2019–2022 · validate 2023 · test 2024. No k-fold — a random fold would
  train on the future.
- **Metrics:** _from the drop_ — PR-AUC on the 2024 test year vs the base rate, recall at
  precision 0.5, and a calibration plot.
- **Gate (§9.1):** 2024 PR-AUC must exceed the base rate.
- **Failure modes:**
  - Predicts *whether CISA adds a CVE to KEV*, which is a proxy for exploitation shaped by US
    federal reporting priorities — not a measurement of exploitation in an Indian city network.
  - At a ~0.55 % base rate, precision is low at any useful recall; outputs are a ranking signal,
    not a probability to act on alone.
  - Vendor and CWE vocabularies are frozen at training time; a CVE from an unseen vendor falls
    into `vendor_other`.

---

## Intended use and limits

Decision support for a demonstration of municipal cyber-risk aggregation. Every number these
models contribute carries a `MODEL` badge naming the model and its held-out metric, and a model
that failed its gate contributes nothing at all rather than a hedged number.

These models do not observe the modelled city. They score public research telemetry that P5
replays as though it were city telemetry; that telemetry is labelled `FEED` or `SYNTHETIC`
accordingly, never presented as live measurement of real infrastructure.

**Not for operational use.**
