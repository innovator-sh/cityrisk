# Duplicates

Duplicates are either **noise** (the same row twice, an artefact of collection) or **structure** (the same
entity legitimately appearing many times). Decide which before touching anything.

## 1. Kinds of duplicate
| Kind | Detect | Typical action |
|---|---|---|
| Exact duplicate rows | hash of all columns | drop, keep one; log the count |
| Duplicate ids with different content | `n_unique(id) < n_rows` | investigate; usually a parsing bug or an append error |
| Near-duplicates (same entity, noisy fields) | normalised keys, MinHash / LSH on shingles, embedding cosine, perceptual hash (images), audio fingerprint | **do not drop** if the task is to resolve them; they are the data |
| Cross-split duplicates (same item in train and test) | hash join train ↔ test on normalised content | remove from train or group-split; they inflate validation |
| Within-group near-duplicates (vendors listing the same business twice) | count per entity of records with the same normalised key | a fact for the decision layer: "several matches from the same source are normal" (76.8% in the case study) |

## 2. Collision analysis: the other side of duplicates
A key that collapses duplicates can also collapse *different* things. For every candidate key measure:
- **duplicate rate**: share of rows sharing the key with another row;
- **precision of the key**: among pairs sharing the key, share that are truly the same entity (needs labels
  or a trusted key);
- **block size distribution**: max / p99 rows per key value (giant blocks are useless and slow).

Case study: 47% of entities shared an exact name with another entity, and same-name pairs were 96% *not*
matches → name-only keys need a maximum block size and can never decide alone.

## 3. Deduplication inside the pipeline
- Dedupe **inputs** only for exact duplicates and cross-split leaks.
- Dedupe **candidate pairs** (the same pair found by several channels): union with a record of *which
  channels* found it; "found by k channels" is a strong feature.
- Dedupe **outputs**: the output contract usually forbids duplicate ids in a list; enforce it in the writer
  and test it.

## 4. Non-tabular
- Images: pHash / dHash for near-duplicates; embedding cosine > 0.95 for semantic duplicates; check for the
  same image under different crops or compression across train / test (a classic leak).
- Audio: chromaprint-style fingerprints; the same recording at different bitrates.
- Text: MinHash on character shingles; exact match after normalisation; cross-split contamination of
  documents is common in scraped corpora.
- Time series: duplicate timestamps (keep last, or average, and document), the same sensor logged twice.
