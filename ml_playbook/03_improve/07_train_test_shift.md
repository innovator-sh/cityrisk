# Train / test shift: diagnosing a leaderboard gap

Local 0.978, public 0.963. The gap is information. Diagnose it with label-free measurements before
changing anything.

## 1. Confirm it is not a bug
Re-run the validator; check the uploaded file's hash equals the archived one; check id coverage (every
test unit present); check the output writer on a tiny example; check that test features are computed with
the same code path and the same fitted objects as validation.

## 2. Measure the shift, label-free
| Measurement | Train (OOF) vs Test | What a difference means |
|---|---|---|
| units per query (records per entity, items per user) | 4.7 vs 5.8 | more distractors → more false positives |
| share of uncertain scores (p in the band) per segment | 0.13 vs 0.21 | test is harder in the model's own eyes |
| implied positive rate (p ≥ 0.5 share) | 8.4% vs 8.7% | roughly consistent → the model is not collapsing |
| top-candidate confidence per segment | 93% ≥ 0.99 in all countries | the unseen segment is not the problem |
| kept-set sizes and kept probabilities per segment | France ≈ US ≈ India | no segment-specific floor needed |
| unseen categories, vocabulary overlap, length distributions | France tokens | need content-based rules, not segment rules |

## 3. Reshape the validation to match
- Reproduce the density (hide a share of training units from population views so they become distractors).
- Reproduce the missingness or length profile (subsample train rows to the test profile).
- Reproduce the segment mix (weight validation units to the test mix).
Then re-tune the decision layer under the new validation and check that the *direction* of public changes
matches local changes.

## 4. Address the shift in the model
- Population features computed at the test's density.
- Precision-oriented combination rules (vetoes) when the shift adds distractors.
- Robustness training for unseen segments (drop the segment token; content-based rules).
- Self-training on confident test predictions when the shift is a new segment (validate on real labels only).
- Never: hand-label test, tune on the public score, add segment-specific branches.

## 5. Interpret the public/local slope
Gains larger on public than local (+0.008 vs +0.004; +0.007 vs +0.0012) mean the change targets exactly
the shift; keep pushing in that direction. Gains that vanish on public mean the validation still does not
reflect the test.

## 6. Record
A "Local vs public" section in PROGRESS.md and in the write-up with the measurements, the hypothesis, the
fix, and the before/after public scores.
