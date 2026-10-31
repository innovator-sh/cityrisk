# The improvement loop

Once a valid end-to-end pipeline exists, every further gain comes from the same loop. Run it deliberately;
do not "try things".

```
   ┌──────────────────────────────────────────────────────────────┐
   │ 1. Decompose the LOSS  (where, how much, which error type)   │
   │ 2. Pick the biggest addressable bar; form ONE hypothesis     │
   │ 3. Estimate the ceiling of the fix (oracle experiment)       │
   │ 4. Implement the cheapest test of the hypothesis             │
   │ 5. Evaluate PAIRED on the fixed folds; per-segment too       │
   │ 6. Keep (gain > noise, positive in most folds) or REJECT     │
   │ 7. Log it (experiments.md), back up artifacts, update config │
   └──────────────────────────────────────────────────────────────┘
```

## 1. Decompose the loss (see `02_error_analysis.md`)
Total loss = 1 − metric. Split it by: pipeline stage (recall ceiling vs model vs decision), error type
(false positive vs false negative vs all-missed vs singleton merged), segment, probability bucket, and
"reason" from the decision layer. Case study, final state: 0.0177 = 0.0051 blocking + ≈ 0.0100 rejected
true candidates + ≈ 0.0026 false merges.

## 2. One hypothesis at a time
Write it as: "Errors of type T (≈ X of loss) are caused by C; doing D should recover up to Y." If you
cannot state X and Y, measure more before building.

## 3. Oracle experiments (the ceiling)
Before building a fix, compute what a *perfect* version would give:
- perfect decision over the current candidates → 0.9949 (so the decision layer had ≤ 0.013 to gain);
- perfect recall in blocking → +0.005;
- perfect handling of a specific error family → sum of its loss share.
If the ceiling is below the noise, do not build it.

## 4. Cheapest test first
Simulate on OOF artifacts before retraining anything: a veto or a blend can be tested on saved scores in
seconds; a new feature family in minutes on the 60k-unit training set; a retrained cross-encoder in hours.
Order experiments by (expected gain × probability) / cost.

## 5. Paired evaluation
Same folds, same seed, same decision layer. Report mean ± std of per-fold differences, positive-fold count,
per-segment deltas, secondary metrics (recall ceiling, precision, singleton accuracy, kept per unit).

## 6. Decision rule
Keep if `mean(diff) > std(diff)` and positive in ≥ 4/5 folds; otherwise reject and prefer the simpler
system. Small but consistent gains (+0.0012 in 5/5 folds, t ≈ 9) are real; large noisy gains are not.

## 7. Log and protect
`reports/experiments.md`: date, change, metric ± std, secondary metric, verdict and why. Back up the
previous artifacts before retraining. Store the winning knob in `configs/default.yaml` with its measurement.

## What each turn of the loop looked like in the case study
| Turn | Loss bar | Hypothesis | Test | Result |
|---|---|---|---|---|
| 1 | naive threshold wastes the probabilities | metric-exact selection + constraints | decision layer on OOF | +0.003 |
| 2 | uncertain band [0.15, 0.85] holds most errors | a cross-encoder can read what features cannot | fine-tune, stack OOF | +0.004 local, +0.008 public |
| 3 | public < local | test has more distractors | test-like validation; re-tune | no public change; validation honest |
| 4 | errors at 0.01–0.15 and 0.85–0.99 | widen the band | retrain CE, stack | **−0.0015** (rejected) |
| 5 | confident false merges | use the CE only to *veto* | grid on OOF scores | +0.0012 (5/5), +0.007 public |
| 6 | remaining: rejected true candidates with empty addresses | softer assignment / blends | OOF simulations | noise → stop |

## When the loop stops (see `08_when_to_stop.md`)
When the remaining bars are below noise, unaddressable (no evidence in the data), or cost more than the
time left. Then package.
