# Encoding categorical and structured fields

## Decision table
| Cardinality / situation | Tree models | Linear / NN |
|---|---|---|
| Low (< 20 values), closed set | native categorical (LightGBM `categorical_feature`) or integer codes | one-hot |
| Medium (20–1,000) | native categorical or target encoding (cross-fitted) | embeddings (NN) or target encoding |
| High (> 1,000; ids, tokens, names) | frequency encoding, target encoding (cross-fitted), hashing | embeddings; hashing trick |
| **Open set** (test has unseen values) | never one-hot; use frequency, hashing or *no* direct use; use only as a partition or a string feature | same |
| Ordinal (small, medium, large) | integer codes in order | integer codes, or one-hot if the spacing is unknown |
| Multi-valued (tags, tokens) | multi-hot for small vocab; TF-IDF / hashing for large | same, or embeddings pooled |
| Hierarchical (city ⊂ state ⊂ country) | encode each level; add "level agreement" features for pairs | same |

## Rules
- **Open-set categories** (a country present only in test) must not be branched on. In the case study the
  rule was: no literal country names in code; country used only to *partition* search (by the observed
  values) and never as a model feature. That is how the model generalised to France unseen.
- **Target encoding must be cross-fitted** (out-of-fold means with smoothing) or it leaks the label.
- **Frequency encoding** is safe and often strong (`name_chain_count`, `address_frequency`: a mall address
  hosts many businesses).
- Hashing collisions are fine for retrieval features (hashed TF-IDF), risky for interpretable features.
- Record the mapping (`artifacts/encoders/*.json`) so inference uses exactly the training mapping.

## Datetime
Derive: year, month, day-of-week, hour, is-weekend, holiday flag (from a hand table), elapsed time since a
reference, cyclic encodings (sin / cos of hour and day-of-year) for NN / linear models. Trees do well with
plain integers plus elapsed time.

## Geographic
Never geocode via an API when external lookups are forbidden. From general knowledge you may map
administrative regions; from the data you may compute string-level agreement of components (city, state)
and numeric closeness of house numbers.

## Free text used as a category
Normalise (see `07_normalization_standardization.md`), then treat as high-cardinality: frequency, hashed
n-grams, or similarity features against a reference. Do not one-hot names.
