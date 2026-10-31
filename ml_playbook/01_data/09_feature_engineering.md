# Feature engineering

Features are how domain knowledge enters a model. The best features in the case study were not string
similarities but **relations to the rest of the population**. Think in layers.

## Layer 1: the unit itself (row-level)
- Numeric transforms, ratios, differences, logs, bins (see `07_normalization_standardization.md`).
- Text: lengths, token counts, share of digits / capitals / non-ASCII, presence flags (has legal form, has
  domain, has landmark), rare-token indicators via IDF.
- Datetime, geographic and categorical encodings (see `08_encoding_categoricals.md`).
- Counts of the unit in the data (frequency encoding): how common is this name, this address, this user.

## Layer 2: the pair (for matching, ranking, recommendation, change detection)
For each field, compute several **families** of comparison; models like redundancy here:
- Exact / normalised equality, one-missing / both-missing states (3–4-state, see `04_missing_values.md`).
- Edit-based: Levenshtein (normalised), Jaro-Winkler, longest common substring.
- Token-based: Jaccard, overlap coefficient, token-set / token-sort ratios, IDF-weighted overlap,
  rarest-missing-token IDF, first / last token agreement, initials agreement.
- Numeric: absolute and relative difference, "close within k", sign of the difference, sets of numbers
  (Jaccard of all numbers appearing in both strings; conflict flag).
- Structural: component-level agreement (house number, street, city-or-alt-city, state), containment
  (one string inside the other), prefix agreement.
- Semantic: cosine of TF-IDF vectors, cosine of neural embeddings, cross-encoder score (stacked, out-of-fold).
- Retrieval evidence: which blocking channels found the pair, ranks and scores per channel, number of
  channels (strong and cheap).
- Aliases: best similarity against alternative names (former name, DBA).

## Layer 3: the group (all candidates of the same query / entity)
- Rank of this candidate within its group by the cheap score; gap to the best; gap to the second best;
  share of the group's total score ("softmax-like" normalisation).
- Group size; number of candidates above a threshold; whether the top two are near-ties.
- Agreement counts inside the group (how many kept candidates share this house number / name).
- "Triangle" evidence: similarity of the candidate to the group's *top other* candidate (O(n) version of
  all-pairs consistency).

## Layer 4: the population (the reverse view)
Look at the candidate from the *other* side: for a vendor record, how many queries list it, its best score
elsewhere, whether this query is its best, `this_score − best_elsewhere`. In the case study these were the
two most important features of 114. General form: for any many-to-one or one-to-one structure, compute the
competition each item faces. Requirements:
- compute on the **full population**, blocked like the test population (a sample shrinks the counts);
- exclude training-only extras (e.g. injected positives) so counts cannot leak labels;
- reproduce the test's density in validation (hide a share of training queries) when train and test differ.

## Layer 5: stacked model outputs
Out-of-fold scores from a stronger or different model (cross-encoder, bi-encoder cosine, an LLM verdict)
as features. Rules: strictly out-of-sample for the rows they score; keep the raw score and let the GBDT
combine; measure end-to-end, because a better pair-AUC can still lower the final metric.

## Selection and pruning
- Start wide (100+ features is fine for GBDT), then drop **zero-gain** features after CV and re-run to
  confirm nothing changed.
- Do not drop correlated features for trees; do for linear models (or regularise).
- Feature importance by gain, plus permutation importance on validation for the top features; check the
  top features make causal sense (a top feature that "cannot know that" is a leak).
- Ablate by *family*, not one at a time: remove all reverse-view features and measure the end-to-end drop.

## Per-modality feature ideas (see `13_by_modality/`)
- Time series: lags, rolling mean / std / min / max, differences, time since last event, Fourier terms,
  calendar, exponentially weighted stats, target encoding of periods (cross-fitted).
- Images: pretrained embeddings (CNN / ViT), colour histograms, edge density, aspect ratio, EXIF, OCR text.
- Audio: log-mel spectrogram, MFCC, pitch, loudness curves, pretrained embeddings (wav2vec, CLAP).
- Video: per-frame image embeddings pooled over time, motion vectors, scene-cut counts, audio features.
- Graphs: degree, PageRank, community id, neighbour aggregates, shared-neighbour counts for pairs.

## Documentation
Every feature: name, formula in one line, family, the reason it exists (which rulebook pattern or fact),
and its measured gain. Keep it in `reports/features_report.md` next to the importance table.
