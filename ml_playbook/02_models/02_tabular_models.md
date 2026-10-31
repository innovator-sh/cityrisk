# Tabular models: GBDT, linear, and friends

## Why gradient-boosted trees are the default
- Handle mixed dtypes, nulls, unscaled features, monotone transforms, interactions, and 100+ redundant
  features without preprocessing.
- Train in minutes on millions of rows on a CPU; score at 10^5 rows/s.
- Give feature importance for error analysis and a direct hook for early stopping on the validation metric.
- Are the best consumer of *stacked* scores from expensive models.

## LightGBM setup that worked (binary classification, imbalanced, 2.4M rows × 114 features)
```
objective: binary        metric: average_precision (AUC-PR)   # early stopping on the imbalanced-friendly metric
learning_rate: 0.03      n_estimators: 3000 (early stop ~1,300–1,800)
num_leaves: 63           min_child_samples: 50
feature_fraction: 0.8    bagging_fraction: 0.8   bagging_freq: 1
lambda_l2: 1.0           deterministic: true     seed: 42     num_threads: all
```
Full fit after CV with the **median best iteration** of the folds. Save the fold models and the full model.

## Tuning order (see `03_improve/03_hyperparameter_tuning.md`)
1. learning rate × number of trees (with early stopping): the only knob that changes a lot;
2. num_leaves / max_depth and min_child_samples (capacity vs over-fitting);
3. feature_fraction, bagging (regularisation, speed);
4. lambda_l1 / l2, min_gain_to_split (small effects);
5. class weights / `scale_pos_weight` only if the *decision layer* cannot fix the imbalance (usually it can).

## Calibration
Tree ensembles are over-confident in the middle range. Fit **isotonic regression** (or Platt with little
data) on **out-of-fold** scores; cross-fit it to report an honest reliability table; save the calibrator.
Decisions computed from probabilities (expected F-beta, cost thresholds) require this.

## Linear models
- Logistic regression with standardised inputs: a sanity baseline, a fast ranker for blocking (fit on half,
  evaluate on the other half), and an interpretable model when coefficients must be explained.
- L1 for selection, L2 for stability; class weights when the decision layer is fixed.

## Other choices
- CatBoost: strong with many categoricals and ordered target statistics; check the licence rules of the
  competition (it was dropped in the case study by an explicit rule).
- XGBoost: similar to LightGBM; `hist` tree method; handles sparse well.
- Random forest: robust baseline, poor calibration, slower.
- kNN: a similarity baseline on scaled features; needs dimensionality reduction at scale.
- Neural nets on tabular: only with ≥ 1M rows and dense numeric features; still usually a blend partner, not
  a replacement.

## Feature management with GBDT
Start wide; drop zero-gain features after CV and confirm the metric is unchanged; keep families together;
inspect the top-10 by gain for leakage; measure family ablations end-to-end.

## Scoring at scale
Build features per Parquet part and score in the same pass (never materialise all features); keep the
feature order identical to training (`cv_summary.json` stores the list); log throughput and memory.
