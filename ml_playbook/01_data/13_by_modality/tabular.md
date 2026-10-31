# Modality: tabular (numeric + categorical rows)

## EDA specific to tabular
- Per column: dtype, null share, cardinality, quantiles, top values, sentinel spikes, unit consistency.
- Target: balance / distribution; per-segment rates; relationship of each feature to the target (binned rate
  or Spearman); leakage suspects (single-feature AUC > 0.99).
- Row structure: is a row an independent unit, or grouped (user, session, entity)? This decides the split.
- Duplicates and near-duplicates; train / test overlap.

## Preprocessing by model
| Step | GBDT | Linear / NN |
|---|---|---|
| nulls | leave | impute + flag |
| scaling | none | standardise / robust / quantile |
| categoricals | native or codes; target-encode high-cardinality (cross-fit) | one-hot (low) / embeddings (high) |
| outliers | leave (flag if meaningful) | winsorise / transform |
| interactions | trees learn them; add ratios / differences when domain suggests | must be added by hand |
| monotone constraints | available (LightGBM `monotone_constraints`) when domain says so | via feature design |

## Feature engineering that usually pays
Ratios and differences between related columns; counts / frequencies of keys; group aggregates (mean of
the target's *proxy* per group, cross-fitted if it uses labels); time since / until events; rank within
group; distance to the group's best; flags for missing / sentinel / out-of-range.

## Model defaults
- Start with LightGBM: `num_leaves 31–127`, `learning_rate 0.03–0.1`, `n_estimators` large with early
  stopping on the validation metric's proxy (AUC-PR for imbalanced binary), `feature_fraction 0.7–0.9`,
  `bagging_fraction 0.7–0.9`, `min_child_samples 20–100`, `lambda_l2 0–10`, deterministic mode, fixed seed.
- Grouped stratified K-fold; out-of-fold predictions saved; isotonic or Platt calibration cross-fitted.
- Then: CatBoost (often best with many categoricals; check licence rules), XGBoost; logistic regression as
  a sanity baseline; a small MLP only when data is large and features are dense.
- Tabular deep learning (TabNet, FT-Transformer, TabPFN for small data) rarely beats tuned GBDT; try last.

## Validation traps
Random row splits on grouped data; target encoding without cross-fitting; early stopping on the same fold
used for reporting; tuning on the test-like public score.
