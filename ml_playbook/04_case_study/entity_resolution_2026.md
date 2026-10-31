# Case study: Amazon ML Challenge 2026, business entity resolution

How every principle in this playbook was applied, with the numbers. Use it as a worked example when
briefing an agent on a new problem: "do for problem X what was done here for entity resolution".

## The problem
Three record sources (1 clean, 2 noisy vendors; name + address + country only). For each of 1.73M clean
entities, output the set of vendor records that are the same business. Metric: macro F0.5 per entity;
singletons score 1.0 for an empty list, 0.0 otherwise. Rules: no external data, open-licence models ≤ 8B,
country is an open set (France only in test), candidate set audited, 5 uploads per day, 72 hours.

## Stage by stage
| Stage | Principle | What was done | Number that justified it |
|---|---|---|---|
| Setup | `00/05` | CLAUDE.md contract, numbered specs with acceptance checks, PROGRESS.md, experiments.md, private repo, Kaggle dataset | – |
| Data handling | `01/01`, `00/04` | quote-aware TSV reader, row counts vs `wc -l`; Polars + Parquet parts; 50k-entity chunks; peak RSS logged | 24.2M records; peak 16.8 GB on a 24 GB laptop |
| EDA | `00/01`, `01/02`, `01/10` | full-data facts; rulebook on 200k known pairs; collision analysis; script inventory; country grammar; train/test shift | singletons 5.6%; 3.46 matches per entity; 0 cross-country pairs; 0 vendor records under > 1 entity; postal < 1%; names collide 47%; house numbers perturbed 20–28% |
| Cleaning / normalisation | `01/03`, `01/07`, `13/text` | 9 Indic scripts transliterated + hand table; leet decoding; junk / honorifics; domain segmentation; legal-form split; alias split (fka / dba); address parser per grammar; abbreviation and region tables; alt-city; idempotency 100% | true-pair exact name agreement 3–6% → 58–67%; city-or-alt agreement 78–90% |
| Blocking | `02/08`, `01/11`, `13/graphs` | partition by observed country (then state for TF-IDF); key joins + MinHash; hashed TF-IDF name / address / combined; union; logistic ranker fit on half, evaluated on the other half; cap 40 | recall@40 0.9851 held-out / 0.9844 full train; uncapped 0.9896; combined view 0.9668 alone; ranker vs hand score +3–4 pts; reduction 0.999996 |
| Features | `01/09` | 114 features: string, component, IDF, numeric-in-text, retrieval evidence, group context, **reverse view** on the full population, O(n) triangle, stacked cross-encoder score | top-2 by gain are reverse-view features; 5 zero-gain features dropped |
| Matcher | `02/02`, `03/05` | LightGBM, 5-fold stratified group CV on 60k entities (2.4M pairs + 3,180 missed positives), early stopping on AUC-PR, median-iteration full fit, cross-fitted isotonic calibration | OOF AUC-PR 0.9979; reliability within 1–2 pts per decile; naive-threshold macro-F0.5 0.9749 |
| Decision layer | `02/09` | shrink p^0.9; vendor-side assignment (margin 0.4, shared candidates only); exact expected-F0.5 prefix per entity (Poisson-binomial, vectorised); triangle rule tested and rejected; knobs by coordinate descent with the paired rule | 0.9749 → 0.97759; singleton accuracy 93.8% → 95.8%; plug-in approximation equal to 4 decimals |
| Submission 1 | `00/02` | CPU pipeline | local 0.9776, public **0.963** |
| Shift diagnosis | `03/07` | label-free: test has 24% more vendor records per entity, 30–60% more uncertain pairs; France not less confident | gap 0.015 explained by distractor density |
| Cross-encoder | `02/03`, `03/04` | bge-reranker-v2-m3 fine-tuned on Kaggle T4: 380k pairs (real + rulebook-augmented positives, own hard negatives, synthetic identity-changing negatives), symmetric swaps, country-drop 10%; trained on entities outside the 60k; scores the band p ∈ [0.15, 0.85] | val AUC-PR 0.9959; band AP 0.85 vs GBDT 0.68; stacked: 0.97759 → 0.98190 local, public **0.971** |
| Bi-encoder | `03/06` | e5-small contrastive; cosine per pair computed on GPU | AP 0.975 alone; +0.0001 end-to-end → off |
| Test-like validation | `00/03`, `03/07` | hide 20% of train entities from reverse view and assignment competitors; retrain; re-tune | validation 0.98190 → 0.98110 (harder, honest); public 0.971 (unchanged) |
| Wide band, stacked | `03/06` | CE retrained (7k steps) on p ∈ [0.01, 0.99], scored on 2 T4s in shards, stacked | pair AP up, macro-F0.5 **down** 0.98110 → 0.97959 → rejected |
| Veto | `02/08`, `03/06` | same scores used only to lower p when GBDT ∈ [0.3, 0.99] and CE < 0.05; 15-point grid, all positive in 5/5 folds; middle setting chosen | 0.98110 → **0.98232** (+0.0012, t ≈ 9); singleton accuracy 96.6% → 98.3%; public **0.978** |
| Saturation checks | `03/01` | CE blends / promote / stricter vetoes; soft assignment; smaller caps | all ≤ +0.0001 (noise); cap 20 would cost −0.0016 |
| Loss decomposition | `03/02` | oracle within candidates 0.9949 | 0.0177 = 0.0051 blocking + ≈ 0.0100 rejected true candidates (mostly empty-address shared-name vendors) + ≈ 0.0026 false merges |
| Packaging | `02/10`, `03/08` | validators PASS; `--skip-gpu` bug fixed (veto also disabled) + test; reports snapshot in the zip; write-up with negatives; 71 tests | zip 418 MB, 109 files |

## Decisions the human made
Team name and platforms; approving adaptations when facts contradicted specs; holding the candidate-set
shrink ("note it, do not do it"); approving the test-like fix and the wide-band run; choosing to lock in
submission 4 rather than train a second cross-encoder; the final team line.

## What we would do with one more day
Second cross-encoder seed for a veto ensemble (+0.0005–0.001 est.); a learned "alias at identical
address" signal (largest false-merge type); self-training on confident test predictions for France; an
adaptive candidate cap measured against the audit criterion.

## Reusable assets from this project
- `code/business_entity_resolution/src/eval/metrics.py` — exact macro F-beta with the singleton rule.
- `src/decision/expected_f.py` — vectorised exact expected-F-beta prefix selection.
- `src/decision/steps.py` — veto, shrink, vendor-side assignment, selection, reasons.
- `src/blocking/` — partitioned hashed TF-IDF with top-n, MinHash, key joins, logistic ranker, cap.
- `src/normalize/` — Indic transliteration + hand table, leet, domain segmentation, legal-form and alias
  split, address parser, region tables, idempotency test.
- `scripts/train_cross_encoder.py` — symmetric BCE fine-tuning, best-checkpoint, sharded inference.
- `scripts/make_submission_zip.py` — package with validation and a reports snapshot.
