# Replay series (pre-scored telemetry)

Pre-scored held-out segments of public ICS datasets, read by `ml/replay.py` for the threat
timeline (research.md §10.4, phase_5 P5-1). No model runs at playback: the scores were computed
once by the ML drop (P3) and verified by `make ml-verify` (sha256 in `models/README.md`).
Only derived columns are included; no raw sensor, relay-log or network measurements.

| File | Rows | Columns | Derived from |
|---|---|---|---|
| `hai_test4.parquet` | 3,955 | `ts, score, label, label_any` | HAI 21.03 `test4` |
| `hai_test5.parquet` | 9,235 | `ts, score, label, label_any` | HAI 21.03 `test5` |
| `msu_data4.parquet` | 5,202 | `row, p_attack_raw, score, marker, label` | MSU/ORNL file `data4` |
| `msu_data5.parquet` | 5,161 | `row, p_attack_raw, score, marker, label` | MSU/ORNL file `data5` |
| `msu_data10.parquet` | 5,569 | `row, p_attack_raw, score, marker, label` | MSU/ORNL file `data10` |

## HAI series (water treatment)

**Source.** HAI Security Dataset (HIL-based Augmented ICS), version 21.03: Hyeok-Ki Shin, Woomyo
Lee, Jeong-Han Yun, Byung-Gi Min, "Two ICS Security Datasets and Anomaly Detection Contest on the
HIL-Based Augmented ICS Testbed", CSET '21, ACM, 2021,
DOI [10.1145/3474718.3474719](https://doi.org/10.1145/3474718.3474719); data at
<https://github.com/icsdataset/hai> and on Kaggle (`icsdataset/hai-security-dataset`).
Licensed [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).

**What was changed.** Process P3 (water treatment) tags were windowed (60 s windows, 10 s stride)
and scored with this project's IsolationForest (`hai_if`, trained on HAI 21.03 train1-3 only), one
row per window: the anomaly score (`-score_samples`, higher is more anomalous), the window's P3
attack label and the any-process attack label.

**Licence of these derived files:** CC BY-SA 4.0, as the source requires (share-alike). The rest of
the repository is Apache-2.0 (see `NOTICE`).

## MSU/ORNL series (power grid)

**Source.** Power System Attack Datasets, Mississippi State University and Oak Ridge National
Laboratory (2014), by Uttam Adhikari, Shengyi Pan and Thomas Morris: 37 power-system event
scenarios (natural events, no events, attack events) on a two-line, three-bus transmission system
with four relays (IEDs). Original page: <https://www.sites.google.com/a/uah.edu/tommy-morris-uah/ics-data-sets>;
Kaggle mirror: `bachirbarika/power-system`. Please cite:

- S. Pan, T. Morris, U. Adhikari, "Classification of Disturbances and Cyber-Attacks in Power
  Systems Using Heterogeneous Time-Synchronized Data", *IEEE Transactions on Industrial
  Informatics* 11(3):650-662, 2015, DOI [10.1109/TII.2015.2420951](https://doi.org/10.1109/TII.2015.2420951).
- S. Pan, T. Morris, U. Adhikari, "Developing a Hybrid Intrusion Detection System Using Data
  Mining for Power Systems", *IEEE Transactions on Smart Grid* 6(6):3104-3113, 2015,
  DOI [10.1109/TSG.2015.2409775](https://doi.org/10.1109/TSG.2015.2409775).

**What was changed.** The three files held out from training (`data4`, `data5`, `data10`) were
scored row by row with this project's RandomForest (`msu_rf`, trained on the other 12 files):
`p_attack_raw` is P(Attack), `score` its trailing 10-row mean (no future rows, defects.md D-023),
`marker` the dataset's event marker (Attack / Natural) and `label` 1 for Attack.

**Rights.** The authors have not published a licence for this dataset (the Kaggle mirror lists
"unknown"). These derived files are included for non-commercial research and demonstration, with
the attribution above. Written permission has been requested from the authors; the files will be
removed on their request (defects.md D-529).

## Removing a series

Delete the file and its `.gitignore` exception: the API then plays the labelled synthetic stream on
that source's asset (defects.md D-524), and the timeline badges it SYNTHETIC.
