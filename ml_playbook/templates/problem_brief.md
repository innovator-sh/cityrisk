# Problem brief (fill this before any code; the agent reads it first)

## Task in one paragraph
<what is predicted, for which unit, from which inputs; zero / one / many outputs per unit?>

## Metric (copy the organiser's formula verbatim; note the edge cases)
```
<formula>
```
Unit of averaging: <row / entity / query / class>. Error-cost asymmetry: <e.g. FP ≈ 2× FN>.
Special cases: <empty truth / empty prediction / ties>. Operating principle in one sentence: <...>.

## Data
| File | Rows | Columns | Notes |
|---|---|---|---|
Modalities: <tabular / text / images / audio / video / time series / graph>.
Known noise (from the statement): <...>. Unseen segments in test: <...>.

## Hard rules
- External data: <forbidden / allowed with conditions>
- Models: <licences, size cap, approved list>
- Output contract: <header, separator, one row per unit, id rules, subset relations>
- Determinism / seeds: <...>
- Anything that must never appear in code: <e.g. literal segment names>

## Compute and time
Laptop: <cores, RAM, disk>. GPU: <none / Kaggle T4 hours / other>. Deadline: <date time TZ>.
Uploads per day: <n>. Secondary judging criteria: <e.g. candidate-set size, reproducibility>.

## Plan of phases (with the playbook file to read for each)
00 EDA and facts (`01_data/02_eda.md`) → 01 cleaning (`01_data/03`, `07`, modality file) →
02 retrieval / structure (`02_models/08`) → 03 features + main model (`01_data/09`, `02_models/02`) →
04 decision layer (`02_models/09`) → 05 expensive model on the band (`02_models/03`) →
06 improvement loop (`03_improve/*`) → 07 packaging (`02_models/10`, `03_improve/08`).

## Assumptions to test on day 1 (each becomes an EDA query)
- <assumption 1> → <query>
- <assumption 2> → <query>
