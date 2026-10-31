# Principle 2: Understand the metric, then let it drive every decision

## Step 1: implement the scorer exactly
- Copy the organiser's formula into `src/eval/metrics.py` and unit-test it on the worked examples in the
  problem statement. Include the edge cases (empty truth, empty prediction, both empty).
- Never rely on a library's "similar" metric. `sklearn.metrics.fbeta_score` computes pair-level F-beta;
  the competition computed a *macro* average per entity with a special singleton rule. Those differ a lot.

## Step 2: translate the metric into decision rules
Ask, for the specific metric:
- **What is the unit of averaging?** Per row, per entity, per group, per class? Macro-averaging over entities
  means every entity counts equally, so rare and small entities matter as much as large ones.
- **What is the cost ratio of the two error types?** F0.5 weights precision ≈ 2× recall, so a false positive
  costs about twice a false negative. F2 is the opposite. Log-loss punishes confident mistakes. RMSE punishes
  outliers quadratically; MAE does not.
- **Are there special cases with disproportionate weight?** In the case study, an entity with no true match
  scored 1.0 for an empty list and 0.0 for anything else: binary, all or nothing.
- **Is the metric rank-based (AUC, NDCG, MAP) or threshold-based (F1, accuracy)?** Rank-based metrics do not
  need calibrated probabilities; threshold-based ones need a decision layer (see `02_models/09_decision_layer.md`).
- **Can it be optimised in closed form per unit?** Expected F-beta per entity can be computed exactly from
  calibrated probabilities (Poisson-binomial). Expected accuracy is a threshold at 0.5. Expected cost with
  asymmetric costs is a threshold at c_fp / (c_fp + c_fn).

## Step 3: derive the operating principle in one sentence
Examples:
- F0.5 per entity → "when unsure about a *pair*, do not merge, but empty lists are rare, so recall still matters".
- Log-loss → "never output 0 or 1; calibrate".
- MAP@K → "order matters; put the most certain first; fill K only if the tail is likely".
- RMSE on skewed targets → "predict the mean, not the median; consider log-transform then correct the bias".
- Business cost → "compute the cost matrix; optimise expected cost, not accuracy".

## Step 4: make the objective visible everywhere
- Every experiment row in `reports/experiments.md` reports the *competition metric on the validation split*.
  Pair-level AUC or loss are diagnostics, not the objective. In the case study, a change improved pair
  average-precision everywhere and still *lowered* macro-F0.5 because it added confident false merges.
- Report the metric per segment (per country, per class, per source) so a regression in one segment is
  visible even when the average improves.

## Step 5: know the leaderboard mechanics
- Public vs private split: never tune on the public score. Use it only to detect train/test shift.
- Submission limits per day: budget them; each upload should test one hypothesis.
- Secondary judging criteria (in the case study: a *smaller candidate set* ranked higher in the audit). These
  can trade off against the metric; record the trade-off numerically and decide explicitly.

## From the case study
The scorer was copied verbatim, tested, and then the whole decision layer was derived from it: an exact
expected-F0.5 prefix selection per entity, a one-to-one constraint (justified by a measured fact), and a veto
that can only remove merges. The word "accuracy" never appeared in the experiment log.
