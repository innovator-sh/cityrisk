# Data cleaning

Cleaning makes the *same real-world thing look the same* and removes what is not data. Every rule must be
justified by a measured pattern (the rulebook) and measured again after it is applied.

## 1. The order of operations
1. **Structural fixes** (parsing, encoding, dtype coercion, timezone) — see `01_data_handling_and_io.md`.
2. **Placeholder removal:** turn `NULL`, `N/A`, `-`, `none`, `9999`, `1900-01-01`, empty images, silent
   audio into proper missing values. Count them per field first; the placeholders are usually a fixed set.
3. **Deduplication** of exact and near-exact rows — see `05_duplicates.md`.
4. **Outlier handling** — see `06_outliers.md` (decide: error vs rare-but-real).
5. **Field-specific normalisation** — see `07_normalization_standardization.md` and the modality files.
6. **Missing-value strategy** — see `04_missing_values.md` (after normalisation, because normalisation
   creates and resolves missingness).
7. **Consistency checks** across fields (city ∈ state, end ≥ start, price ≥ 0, age plausible).
8. **Idempotency test:** cleaning applied twice must equal cleaning applied once. If not, rules interact;
   fix the order or add a fixed-point loop.

## 2. Decide *what to keep* from noisy fields
Cleaning is not "make it pretty". For each field ask:
- Which variations are **noise** (should be collapsed) and which are **signal** (should be kept)?
  - `Pvt Ltd` vs `Private Limited`: noise → normalise. But `Ltd` present vs absent was itself informative
    (vendors drop it), so the *suffix* was kept as a separate column and became a feature.
  - House numbers differing by 1–10: signal about perturbation, kept as a numeric distance feature.
- Keep the **raw** column too; never overwrite it. Derived columns get suffixes (`name_core`, `name_sorted`).
- Produce several **views** of the same field (normalised, accent-stripped, sorted tokens, initials,
  consonant skeleton): different matchers like different views.

## 3. Text cleaning rules (from general knowledge only, no external lookups)
- Unicode normalisation (NFKC), case folding, whitespace collapse.
- Script handling: detect blocks, transliterate to one script with a general library, then fix frequent
  mistakes with a small hand table keyed on the *transliterated* form (one entry fixes all scripts).
- Leet / visual typo decoding **inside alphabetic tokens only** (`sh4rma` → `sharma`; leave `4th`, house
  numbers, postal codes untouched).
- Junk prefixes / suffixes (`--`, `<<`, `##`), honorifics (`Smt`, `M/s`, `Dr`), decorations (`[Inc.]`).
- Domain / handle segmentation: `traderssharma.com` → `traders sharma` using a vocabulary built from the
  clean source's tokens (dynamic-programming word segmentation).
- Legal-form extraction at start, end and middle; keep the core and the form separately.
- Alias splitting: `X fka Y`, `X dba Y`, `X (formerly Y)` → both names indexed.
- Abbreviation tables per domain grammar (street types, states, départements → régions), curated by hand
  because automatically mined tables contain spurious entries.
- Accent handling: keep an accented copy and a stripped copy; fake accents are noise, real accents can be signal.

## 4. Structured parsing
Parse composite fields into components (address → house number, street, city, state, postal, landmark;
product title → brand, model, size; log line → timestamp, level, module). Measure component coverage and
component agreement on known pairs before and after each rule. Keep an **alternative** where the grammar is
ambiguous (`city_alt` = the segment next to the one chosen as city).

## 5. Numeric and datetime cleaning
- Units and scales: detect mixed units by bimodal histograms; convert once.
- Sentinels (−1, 0, 9999, 1e9) → missing, with a flag column.
- Impossible values (negative ages, future dates, 0 fps) → missing + flag; do not silently clip.
- Datetime: parse with explicit format, single timezone, derive calendar features later (not here).
- Precision artefacts (values rounded in one source, exact in another): compare at the coarser precision.

## 6. Measure the effect
For every cleaning rule, report on known-equal pairs (or on a labelled sample):
- agreement rate of the field before and after (`name exact-match on true pairs: raw 3–6% → cleaned 58–67%`);
- coverage (share of rows where the component was extracted);
- collisions introduced (does the rule make *different* things look the same? check on known-unequal pairs).
Keep a rule only if agreement rises more than collisions rise.

## 7. Cleaning for non-text modalities (details in `13_by_modality/`)
- Images: drop corrupt / zero-variance images, fix orientation (EXIF), remove borders, standardise colour
  space, de-duplicate by perceptual hash, flag label noise via model disagreement.
- Audio: remove DC offset, trim leading/trailing silence, resample to one rate, normalise loudness, detect
  clipping, de-duplicate by fingerprint.
- Video: drop broken files, fix variable fps by resampling, detect and skip black frames, align audio.
- Time series: fix duplicate timestamps, resample to a regular grid (document the rule), mark gaps, remove
  spikes that are sensor errors (not real events; decide with domain knowledge).
