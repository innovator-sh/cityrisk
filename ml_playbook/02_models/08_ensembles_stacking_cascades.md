# Ensembles, stacking and cascades

Three different ideas that are often confused:
- **Ensemble:** average several models' predictions (same task) to reduce variance.
- **Stacking:** use one model's out-of-fold predictions as features of another.
- **Cascade:** route each item through progressively more expensive models only when needed.

## Cascade (the scale pattern)
```
Stage 0  partition       : by a field with 0 cross-partition positives (country / state / category)
Stage 1  retrieval       : keys + LSH + TF-IDF channels, union, learned ranker, cap k   -> recall ceiling
Stage 2  tabular scoring : GBDT on 100+ features for all N×k pairs                      -> calibrated p
Stage 3  expensive judge : cross-encoder / LLM on the band where p is uncertain          -> feature or veto
Stage 4  decision        : metric-optimal set selection with constraints
```
Design rules:
- Measure each stage alone (recall@k, AUC-PR, band size) and end-to-end.
- The band for stage 3 is chosen from the **loss decomposition** of stage 2 (where do false merges and
  misses live?). The case study widened the band from [0.15, 0.85] to [0.01, 0.99] after error analysis.
- Stage 3 as a **feature** improves ranking; as a **veto** it removes confident errors. Try both; in the case
  study stacking the wide band *hurt* (over-confident merges) while the veto *helped*.
- Every stage has a fallback: if stage 3's artifact is missing, stage 2 + 4 still produce a valid output.

## Stacking rules
- Out-of-fold only: a model never scores rows it trained on; deep models train on disjoint units.
- Keep the raw score as the feature; let the GBDT learn how to combine it with the rest.
- Cross-fit calibration after stacking.
- Watch for *distribution mismatch*: the stacked feature on test must come from the same model with the
  same band definition as on train.
- Report the incremental end-to-end gain (bi-encoder cosine: +0.0001 → dropped despite AP 0.975 alone).

## Ensembling rules
- Average probabilities (or logits) of models with different inductive biases (GBDT + NN + linear) or
  different seeds / folds; weight by validation performance only with a hold-out for the weights.
- Rank-average when calibration differs.
- Ensembles of the *same* model with different seeds give +small, reliable gains on GBDT; use the K fold
  models as a free ensemble for test scoring.
- Do not ensemble across a decision layer; ensemble the probabilities, then decide once.

## Vetoes and gates (asymmetric combinations)
When the metric punishes one error type more, combine models asymmetrically:
- `p_final = min(p_a, p_b)` in a zone → conservative (removes merges);
- `p_final = max(...)` in a zone → aggressive (adds matches);
- gate: use model B only when model A is in [lo, hi].
Grid the zone and threshold on validation; require the gain in every fold; choose the middle of the
positive plateau, not the grid corner.

## When *not* to add a model
- Its incremental gain is within paired noise.
- Its scoring cost breaks the time budget without a band to restrict it.
- It needs data the rules forbid, or a licence outside the approved list.
