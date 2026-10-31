# Replay series (pre-scored telemetry)

Pre-scored held-out segments of public ICS datasets, read by `ml/replay.py` for the threat
timeline (research.md §10.4, phase_5 P5-1). No model runs at playback: the scores were computed
once by the ML drop (P3) and verified by `make ml-verify` (sha256 in `models/README.md`).

## In this repository

| File | Rows | Columns | Derived from |
|---|---|---|---|
| `hai_test4.parquet` | 3,955 | `ts, score, label, label_any` | HAI 21.03 `test4` |
| `hai_test5.parquet` | 9,235 | `ts, score, label, label_any` | HAI 21.03 `test5` |

**Source and licence.** HAI Security Dataset (HIL-based Augmented ICS), version 21.03:
Hyeok-Ki Shin, Woomyo Lee, Jeong-Han Yun, Byung-Gi Min, "Two ICS Security Datasets and Anomaly
Detection Contest on the HIL-Based Augmented ICS Testbed", CSET '21, ACM, 2021,
DOI [10.1145/3474718.3474719](https://doi.org/10.1145/3474718.3474719);
data at <https://github.com/icsdataset/hai> and on Kaggle (`icsdataset/hai-security-dataset`).
Licensed under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).

**What was changed.** The raw process tags were windowed (60 s windows, 10 s stride, process P3
water-treatment tags), scored with this project's IsolationForest (`hai_if`, trained on HAI 21.03
train1-3 only), and reduced to one row per window: the anomaly score (`-score_samples`, higher is
more anomalous), the window's P3 attack label and the any-process attack label. No raw tag values
are included.

**Licence of these derived files:** CC BY-SA 4.0, as the source requires (share-alike). The rest of
the repository is Apache-2.0 (see `NOTICE`).

## Not in this repository

MSU/ORNL Power System Attack Datasets (Adhikari, Pan, Morris, with Oak Ridge National Laboratory):
the scored `msu_*.parquet` series stay local (`.gitignore`) because no redistribution licence is
published (the Kaggle mirror lists "unknown"). With the drop archive, `make replay-data
DROP_ZIP=<archive>` unpacks them; without them the grid-relay replay falls back to the labelled
synthetic stream (defects.md D-033, D-524).
