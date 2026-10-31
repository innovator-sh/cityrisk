# Calibration

A calibrated model's "0.8" is right 80% of the time. Decision layers, expected-metric maths, cost
thresholds and vetoes all assume this. Uncalibrated tree ensembles and neural nets are over-confident in
the middle range.

## Procedure
1. Produce **out-of-fold** raw scores for every training unit (K-fold).
2. Fit the calibrator on OOF scores → labels: **isotonic regression** (≥ 10k rows, non-parametric) or
   **Platt / logistic** (fewer rows or when monotone smoothness is needed). Temperature scaling for neural
   logits.
3. **Cross-fit** to report: calibrate fold f on the other folds' OOF, evaluate reliability on f.
4. Save the calibrator; apply the full-data calibrator to test.
5. Report the reliability table (decile, n, mean predicted, observed) before and after.

## Reading the reliability table
- Predicted 0.75, observed 0.66 → over-confident; decisions at 0.7 will produce more false positives than
  expected → calibrate or the decision layer under-abstains.
- Tiny n in the middle deciles is normal for well-separated problems; the tails carry the volume.
- Per-segment reliability matters when a segment is unseen (France): compare kept-probability
  distributions across segments as a label-free proxy.

## After stacking or a veto
Re-check calibration: a veto that replaces p with another model's probability in a zone changes the
distribution; the case study confirmed the veto's replacement values were themselves calibrated scores
before using them directly.

## Multi-class and regression
Multi-class: temperature scaling or per-class isotonic with normalisation. Regression: calibrate
*intervals* (conformal prediction) when the decision needs uncertainty.

## Do not
- Fit the calibrator on the training rows the model saw (it will look perfect and be wrong).
- Calibrate after choosing thresholds; calibrate first, then derive thresholds from the metric.
- Trust a neural model's softmax as a probability without checking.
