# Modality: text (names, addresses, titles, documents)

## EDA specific to text
- Length distributions (characters, tokens) per field and segment; empty share.
- Script inventory by Unicode block; share of non-ASCII; mixed-script tokens.
- Case patterns (all-caps share per source), punctuation density, digits share.
- Vocabulary: token counts, IDF table over the whole corpus (train + test text is allowed when labels are
  not used), head / tail split, unseen-token share in test.
- Structure detection: URLs, emails, handles, phone patterns, legal forms, honorifics, ordinals.
- For paired data: per-field agreement ladder (raw → lower → strip punct → each rule) on known pairs.

## Cleaning and normalisation
See `03_data_cleaning.md` §3 and `07_normalization_standardization.md` §B. Two tracks:
- **heavy** track for keys and hand-crafted features (transliterate, decode leet, strip junk, split roles,
  sorted tokens, initials, skeletons);
- **light** track for neural models (NFKC, whitespace, maybe transliteration; keep case and punctuation).

## Representations, from cheap to expensive
| Representation | Cost | Use |
|---|---|---|
| exact keys after normalisation | trivial | blocking joins |
| character n-gram hashed TF-IDF (3–4-grams) | low | typo-robust retrieval of names |
| word n-gram TF-IDF (1–2-grams) | low | addresses, documents |
| combined field TF-IDF (name + address) | low | the strongest single retrieval view in the case study |
| MinHash / LSH on shingles | low | near-duplicate candidates at scale |
| fine-tuned bi-encoder embeddings | medium (GPU) | dense retrieval, cosine feature |
| fine-tuned cross-encoder | high (GPU, per pair) | re-ranking the uncertain band; veto |
| LLM judge | very high | last resort on a small band; must be measured against the cross-encoder |

## Similarity features (pairs)
Edit-based, token-based, IDF-weighted, numeric-in-text, containment, alias-aware, plus the retrieval
evidence (which channels, ranks, cosines). See `09_feature_engineering.md` layer 2.

## Neural text models: preparation
- Serialise records consistently; decide the truncation (128 tokens covered name + most of the address).
- Symmetric tasks: random A/B swap in training; average both orders at inference if affordable.
- Augmentation from the rulebook: drop the legal form, swap script, inject leet typos, shuffle tokens
  into a domain, perturb the house number (as a *hard negative* when the perturbation changes identity).
- Hard negatives from your own blocking (top-ranked non-matches) are the most valuable training rows.
- Drop optional tokens (country) randomly so unseen values at test do not break the model.
- Train on entities disjoint from those the model will later score for stacking.

## Traps
- Language-specific stemming / stop-words on names (they remove signal).
- Over-normalising before a transformer (it sees less than it could).
- Treating one-missing as different.
- Building a country-wide index when 47% of names collide; partition by state / region.
- Trusting mined abbreviation tables without curation.
