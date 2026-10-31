# Dimensionality reduction

Reduce dimensions for one of four reasons: **speed**, **noise removal**, **visualisation**, or **a model that
cannot handle many correlated inputs**. Name the reason before choosing the method.

## Methods
| Method | Linear? | Preserves | Use for | Avoid when |
|---|---|---|---|---|
| PCA | yes | global variance | numeric tabular, embeddings compression, whitening before kNN | features on wildly different scales without standardising; categorical data |
| Truncated SVD / LSA | yes | variance of sparse matrices | TF-IDF matrices, hashed features | interpretability needed |
| Random projection | yes | pairwise distances (approx.) | very high-dimensional sparse data at scale, LSH | small data (PCA is better) |
| Feature selection (gain, permutation, L1) | – | the original features | tabular with GBDT / linear models | when interactions matter and you select univariately |
| Feature hashing | – | nothing (collisions) | bounding the width of token / n-gram features at scale | interpretable models |
| Autoencoders | no | reconstruction | images / audio / sensors, anomaly detection | small data; when PCA suffices |
| Pretrained encoders (CNN / ViT / text transformers / wav2vec) | no | semantics | turning raw images / audio / text into a few hundred dense numbers | licence / size constraints forbid the checkpoint |
| UMAP / t-SNE | no | local neighbourhoods | **visualisation only** (clusters, label noise) | as model input (unstable, not invertible) |
| MinHash / SimHash | – | Jaccard / cosine similarity | near-duplicate search, blocking | exact similarity needed |
| Quantisation (fp16, int8, PQ) | – | approximate vectors | storing / searching millions of embeddings | tiny data |

## Practical rules
- Standardise before PCA; choose the number of components by explained variance (90–95%) **and** by the
  downstream metric, not by variance alone.
- For GBDT on tabular data, dimensionality reduction usually hurts; feature *selection* (drop zero-gain)
  is the right tool.
- For retrieval at scale, hash to a fixed width (2^20 features) and use sparse dot products with a top-n
  cutoff (`sparse_dot_topn`) instead of dense reduction.
- Keep embeddings in fp16; 12.8M × 384 × 2 bytes ≈ 9.8 GB, so compute cosines per pair on the GPU and
  return only the scalar rather than downloading all vectors (case study: 140 MB instead of 18 GB).
- UMAP plots of embeddings coloured by label are the fastest way to spot label noise and cluster structure;
  never feed them to the model.

## Reducing the *candidate* space (a form of dimensionality reduction)
Blocking / candidate generation is the dimensionality reduction of pairwise problems: from N×M to N×k.
Measure its **recall ceiling** (share of true pairs kept) and **reduction ratio** (1 − kept / all), and the
recall-vs-k curve; choose k where the curve flattens. This is in `02_models/08_ensembles_stacking_cascades.md`
and `04_case_study/`.
