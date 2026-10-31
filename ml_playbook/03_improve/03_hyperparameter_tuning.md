# Hyper-parameter tuning

Tuning is the *last* 10% of the gain and the first thing people over-do. Order of value: data facts >
validation design > features > model family > decision layer > hyper-parameters.

## What to tune, in order
| Layer | Knobs that matter | Knobs that rarely matter |
|---|---|---|
| retrieval / blocking | cap k, per-channel top-n, partition size limit, ranker features | hashing width beyond 2^18, n-gram range beyond 3–4 |
| GBDT | learning rate × trees (early stopping), num_leaves, min_child_samples, feature / bagging fraction | l1 / l2 beyond small values, max_bin |
| neural fine-tuning | learning rate, steps / epochs, batch size (effective), max length, negative mix | warm-up ratio, weight decay, dropout |
| calibration | method (isotonic vs Platt), cross-fitting | – |
| decision layer | shrink gamma, margin, veto zone / threshold, floor, cap | – |

## How
1. **Coarse grid or random search** on the important knobs with early stopping; log every run.
2. **Coordinate descent** for the decision layer (two sweeps over each knob's grid), because the knobs
   interact weakly and the evaluation is cheap.
3. **Bayesian optimisation (Optuna)** when a run is expensive and there are 4–8 continuous knobs; budget
   20–50 trials; prune with the validation metric.
4. Always **the paired rule**: a knob value wins only if it beats the default by more than the std of the
   per-fold differences; otherwise keep the default (simplicity is a tie-breaker).
5. Choose the **middle of a plateau**, not the best point; plateaus transfer, corners do not.
6. **Re-tune the decision layer after any change upstream** (a new feature shifts the probabilities).

## Early stopping done right
Early stop on a fold's validation set, then refit on all training data with the median (or mean) best
iteration; never report the metric from the fold that chose the iteration without cross-fitting.

## Anti-patterns
- Tuning on the leaderboard.
- Grid-searching class weights when the decision layer already optimises the metric.
- Reporting a +0.0003 tuning gain as progress when the paired std is 0.0006.
- Tuning a neural model's lr on a 1-epoch budget with a validation set of 500 rows.
- Changing two things at once.

## Record
`reports/decision_report.md` (tuning trace), `configs/default.yaml` (chosen value + reason), and one line
in `experiments.md` per sweep.
