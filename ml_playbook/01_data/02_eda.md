# EDA: exploratory data analysis that changes the plan

EDA has one goal: **produce facts that decide what to build**. A notebook of pretty plots that changes
nothing is wasted time. Run it on the full data (or the largest stratified sample that fits), write every
number down, and finish with a list of "findings that changed the plan".

## The universal checklist (any modality)
1. **Shape and scale:** rows, columns, bytes, units of prediction, ratio of units between tables, train vs test.
2. **Target / label structure:**
   - class balance, per segment;
   - for set-valued or multi-label targets: size distribution (0, 1, 2, …, max, p99);
   - constraints (one-to-one? many-to-one? transitive?) — count exceptions, not just examples;
   - label integrity: every referenced id exists, no duplicates, no self-references.
3. **Field usefulness:** completeness per field per segment; cardinality; share of placeholder values;
   share of records where the field is *informative* (a postal code present in 1% of records is not a key).
4. **Collisions / identifiability:** how often does a candidate key (name, email, image hash) map to *more
   than one* true entity? What is the precision of "same key ⇒ same entity"? (47% of names collided; same
   name was 96% *not* a match).
5. **Noise structure between paired records** (the rulebook): per-field agreement after each cleaning step;
   catalogue of edit types with rates; which perturbations are deliberate (house numbers) vs accidental.
6. **Segments:** everything above per source, per country / region, per class, per device, per time period.
   Unseen segments in test (a new country) get their own inventory (token vocabulary, format grammar).
7. **Train / test shift:** all label-free statistics computed on both; note every difference (records per
   entity, uncertain-share, length distributions, unseen categories).
8. **Scale of the candidate space:** how many comparisons / windows / patches would the naive method create?
9. **Leak checks:** any feature that is a function of the label or of the future; any id that encodes the
   answer; duplicate rows across train and test.
10. **Facts file:** `reports/eda/facts.json` with every number, cited by later phases.

## Per-modality additions
- **Text:** length distributions, script inventory (Unicode blocks), case patterns, token IDF table, top
  tokens per segment, share of digits / punctuation / URLs / emails, language detection when relevant.
- **Tabular numeric:** histograms with log scale, quantiles, zeros and sentinels (−1, 9999), skew, kurtosis,
  units consistency (cm vs m), monotone relations with the target (binned target rate).
- **Categorical:** cardinality, frequency curve (head vs long tail), unseen-in-train share for test,
  target rate per category with counts (beware tiny categories).
- **Time series:** sampling regularity, gaps, seasonality (autocorrelation, spectral peaks), trend,
  stationarity, regime changes, alignment across series, lead/lag between features and target.
- **Images:** resolution and aspect distribution, channel statistics, brightness / contrast, blur, duplicates
  and near-duplicates (pHash), class balance per source, label noise sample, artefacts (borders, watermarks).
- **Audio:** sample rate, duration, silence share, loudness (RMS), clipping, noise floor, speaker / device
  distribution, label alignment.
- **Video:** fps, duration, resolution, scene cuts, motion statistics, frame duplicates, sync of audio/labels.
- **Graphs / relational:** degree distributions, connected components, density, self-loops, bipartite
  structure, how many nodes are isolated.

## Statistical tools to reach for
- Rates with denominators, always ("2,585 of 173,024 = 1.49%"), never a bare percentage.
- Quantiles (p50, p90, p99, max) rather than means for anything skewed.
- Crosstabs of two categoricals with row-normalisation.
- Binned target rate against a numeric feature (monotone? U-shaped? threshold?).
- Correlation / mutual information for feature–target and feature–feature (see `10_correlation_and_statistical_analysis.md`).
- Two-sample comparisons train vs test (KS statistic, PSI, or just quantile tables).

## How to write the EDA report
- One markdown file per topic (`basic_stats.md`, `ground_truth_stats.md`, `noise_rulebook.md`,
  `collision_analysis.md`, `country_grammar.md`, `script_inventory.md`) plus `facts.json`.
- Every table has counts and rates; every section ends with "**Implication:** …".
- A separate list "**Findings that changed the plan**" with date, fact, and the adaptation, copied into
  PROGRESS.md.

## Signs of a good EDA
- At least three planned components were dropped or redesigned because of a number.
- The cleaning spec cites rulebook rates ("suffix dropped 17–33% → split suffix from core name").
- The validation design cites a shift measurement.
- A later phase never has to re-run a basic count.
