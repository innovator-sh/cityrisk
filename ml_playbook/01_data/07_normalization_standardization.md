# Normalisation and standardisation

The two words mean different things in different sub-fields. Both meanings matter.

## A. Numeric scaling (the statistics meaning)

| Method | Formula | Use when | Do not use when |
|---|---|---|---|
| Standardisation (z-score) | (x − mean) / std | linear models, SVM, neural nets, PCA, kNN; roughly symmetric features | heavy tails (mean / std are dominated by outliers) |
| Min-max normalisation | (x − min) / (max − min) | bounded inputs needed (some NN activations, image pixels 0–1) | outliers (they squash everything else) |
| Robust scaling | (x − median) / IQR | heavy tails, outliers present | – |
| Log / log1p | log(1 + x) | counts, money, durations, anything spanning orders of magnitude | negatives (use signed log or Box-Cox / Yeo-Johnson) |
| Quantile / rank transform | map to uniform or normal via empirical CDF | very skewed, multi-modal; neural nets on tabular | when you need to interpret the scale |
| Per-group scaling | scale within a segment (per user, per sensor, per image) | the *relative* value inside the group is what matters | when absolute level is the signal |
| None | – | **tree models (GBDT, random forest)**: splits are invariant to monotone transforms | – |

Rules:
- Fit the scaler on **training folds only**; save it; apply to validation / test.
- Scale *after* imputation and outlier handling (otherwise placeholders define the range).
- Keep a copy of the unscaled feature for interpretation and error analysis.
- For neural networks, standardise inputs even if the architecture has normalisation layers; it stabilises
  the first layers and the learning rate.
- For images: per-channel mean / std of the *training* set (or the pretrained model's constants when
  fine-tuning; use the ones the checkpoint was trained with).
- For audio: peak or loudness normalisation per clip; then log-mel features are standardised per band.
- For time series: scale per series (or per window) when levels differ; keep the level as a feature.

## B. Text and identifier normalisation (the data-cleaning meaning)

Purpose: make equivalent strings identical so exact keys, hashes and similarity measures work.

Standard ladder (apply in this order; each step is idempotent):
1. Unicode NFKC, case fold, strip control characters, collapse whitespace.
2. Script transliteration to one script (generic library + a small hand table on the transliterated form).
3. Punctuation policy: replace with space (not delete: `A&B` → `a b`, not `ab`) except inside tokens you
   want to keep (`l.l.c.` → `llc` via a dotted-acronym rule).
4. Placeholder / junk removal (`NULL`, `--`, `##`).
5. Visual-typo decoding inside alphabetic tokens only.
6. Domain / handle segmentation.
7. Abbreviation expansion or contraction to one canonical form (choose one direction per table).
8. Role extraction: legal form, honorific, alias, components of an address.
9. Derived views: sorted tokens, initials, consonant skeleton, accent-stripped, first / last token.

Validate with three numbers on labelled pairs: agreement of true pairs (should rise), agreement of false
pairs (should not rise much), idempotency (100%).

## C. Canonicalisation tables
- State / region codes → full names (both directions handled), administrative subdivisions mapped upward
  (départements → régions) when the sources use different levels.
- Street types, unit designators, ordinals (`3rd` ↔ `third`), roman numerals.
- Company legal forms per country; product units (`kg`, `kgs`, `kilogram`).
- Build tables from general knowledge and from the rulebook's mined pairs, **then curate by hand**: mined
  tables contain spurious pairs (`care → ce`).

## D. Label / target normalisation
- Regression: log-transform skewed targets, then invert predictions (mind the bias correction for the mean).
- Classification: canonical class names; merge classes only with a documented reason.
- Ranking / scores: within-query normalisation when the metric is per query.

## E. When normalisation destroys signal
- Case can be signal (all-caps names in one source). Keep a `is_all_caps` flag before folding.
- Accents can be signal (fake accents are a vendor trick). Keep an accented copy.
- Legal form presence is signal. Keep it as a separate column.
- Number formatting (`00166` vs `166`) may encode the source. Keep the raw string.
Rule: normalise into **new** columns, never in place.
