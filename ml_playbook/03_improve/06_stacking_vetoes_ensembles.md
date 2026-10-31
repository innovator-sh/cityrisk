# Improving with stacking, vetoes and ensembles

See `02_models/08_ensembles_stacking_cascades.md` for the definitions. This file is the *experimental
procedure* for deciding how a second model should be combined with the first.

## Candidate combination rules (simulate all on saved OOF scores before retraining anything)
| Rule | Formula | Character |
|---|---|---|
| stack | `p = GBDT(features + s)` | learns the combination; needs retraining; can over-trust s |
| veto | `p' = s if p ∈ [lo, hi] and s < t else p` | only removes; precision-oriented |
| promote | `p' = max(p, f(s)) if p < lo and s > t` | only adds; recall-oriented |
| linear blend | `p' = (1−w)·p + w·s` | symmetric; often hurts when s is calibrated differently |
| logit blend | sigmoid((1−w)·logit p + w·logit s) | symmetric; better tails than linear |
| gate | use s alone inside a band | replaces; needs s calibrated |

## Procedure
1. Save OOF `p` (calibrated) and out-of-sample `s` with the split id for every unit in the band.
2. For each rule, grid the parameters (zone lo/hi, threshold t, weight w) and evaluate the **end-to-end
   metric** with the final decision layer, paired on folds.
3. Require the gain in every fold (or ≥ 4/5) and choose the middle of the positive plateau.
4. Report the effect on error types: a veto should raise singleton accuracy and precision and cost a little
   recall; if recall falls more than the metric's trade-off, the threshold is too loose.
5. Only then decide whether a retrain (stacking) is worth its cost.

## Results from the case study (OOF macro-F0.5, base 0.98110)
| Rule | Best | Verdict |
|---|---|---|
| veto p ∈ [0.3, 0.99], s < 0.05 | 0.98232 (+0.0012, 5/5 folds) | shipped |
| veto with looser t (0.2, 0.3) | +0.0006, +0.0003 | worse; loses recall |
| linear blend w = 0.25 / 0.5 / 1.0 | +0.0008 / 0.0000 / −0.0039 | rejected |
| logit blend w = 0.5 | +0.0009 (negative in one fold) | rejected |
| veto + promote | +0.0013 | +0.0001 vs veto → noise; not worth the complexity |
| stack of the wide-band s into a retrained GBDT | −0.0015 | rejected (confident false merges) |

Lesson: the metric's asymmetry decides the combination rule. Under F0.5, "only remove" beats "blend".

## Ensembling for the last few thousandths
Fold-model averaging for test scoring (free), seed averaging of the GBDT (+small), rank averaging of
different families. Test each with the same paired procedure; stop when gains are within noise.
