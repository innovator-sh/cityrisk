# Classical ML and unsupervised methods

## Supervised classics: where they still win
| Model | Use it for | Why |
|---|---|---|
| Logistic regression | baselines, blocking rankers, calibration layers, interpretable scoring | fast, convex, coefficients are readable |
| Linear / ridge / lasso regression | small tabular regression, feature selection | – |
| Naive Bayes | tiny text classification baselines | – |
| SVM (linear) | high-dimensional sparse text with few rows | – |
| kNN | similarity baselines, label-noise checks (disagreement with neighbours) | no training |
| Decision tree (single) | explaining a rule to humans, quick segmentation | – |
| Random forest | robust baseline when GBDT is not tuned yet | – |
| GBDT | see `02_tabular_models.md` | the default |

## Unsupervised: clustering
- Features must be scaled and meaningful for distance; reduce dimensions first when > 50.
- k-means for spherical clusters and speed; HDBSCAN when clusters vary in density and noise exists; GMM
  for soft assignments; agglomerative for small data with a dendrogram.
- Validate with proxy labels or downstream metric, plus silhouette / stability across seeds; inspect
  clusters by hand (top features, examples).
- Use in pipelines as features (cluster id, distance to centroid), for segmentation in EDA, and for
  transitive grouping in entity resolution (cluster then cut, measured on the metric).

## Unsupervised: anomaly / outlier detection
Isolation forest, local outlier factor, one-class SVM, robust covariance, PCA / autoencoder reconstruction
error, rolling robust statistics for series. Always inspect the top anomalies; calibrate the threshold on
the business cost.

## Unsupervised: representation
PCA / SVD, matrix factorisation (recommendation), word / node embeddings, pretrained encoders. Evaluate by
what they enable downstream.

## Semi-supervised and self-training
- Pseudo-label confident test predictions and retrain (self-training) when train and test differ; keep the
  confidence threshold strict, cap the pseudo-label share, and validate on real labels only.
- Consistency regularisation for deep models (augmentations must agree).
- In the case study a self-training round was planned but not run (deadline); it is the standard next step
  when a shift to an unseen segment (France) exists.

## Similarity search at scale (the unsupervised heart of matching)
Sparse: hashed TF-IDF with top-n sparse dot products per partition. Dense: FAISS / HNSW indexes on fp16
embeddings. Approximate: MinHash / SimHash LSH bands. Measure recall against a labelled sample at each cap.
