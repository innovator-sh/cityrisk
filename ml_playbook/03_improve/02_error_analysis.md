# Error analysis

The goal is a **ranked list of loss sources with their sizes**, plus concrete examples that suggest a fix.
Do it on out-of-fold predictions with the *final* decision layer applied.

## 1. Loss decomposition table (do this first, every time)
```
unit-level results: id, n_pred, n_true, tp, metric_value, segment, fold
loss_i = 1 - metric_i
share(kind) = sum(loss_i for i in kind) / N
```
Kinds for set-valued outputs: `perfect`, `fn only`, `fp only`, `both`, `all missed (empty pred)`,
`singleton merged`. For classification: per confusion cell. For regression: residual buckets by target
range and by segment.

Add the **stage decomposition**: what an oracle over the current candidates / features would achieve
(blocking ceiling vs model vs decision).

## 2. Slice the loss
By segment (country, source, class, device), by probability bucket of the decisive score, by decision
reason, by field completeness (address missing?), by length, by script, by "how many competitors did this
candidate have". A slice with high loss and enough n is the next hypothesis.

## 3. Read examples, systematically
Sample 20 false positives and 20 false negatives at random (fixed seed), not the "interesting" ones. For
each, write the *type* in one phrase. Then count types. In the case study:
- FP: random alias at the identical address; same name one house number away; same name, empty address.
- FN: empty vendor address with a shared name (assignment ambiguity); native-script name + abbreviated
  address; alias + changed house number; not in the 40 candidates.

Save the table as `reports/error_examples.md` so the write-up and the next person have it.

## 4. Ask "what evidence would have fixed this?"
For each error type: is the evidence *in the data* (then a feature / model can use it) or *absent* (then
no model can; accept it or change the decision policy)? "Empty address + shared name" has no evidence →
the correct action is to abstain, which the metric rewards; no experiment needed.

## 5. Calibration of the errors
Reliability table restricted to errors: were the false merges confident (calibration / veto problem) or
borderline (decision-threshold problem)? Confident errors → a second opinion (veto); borderline → tune
the decision layer.

## 6. Label noise
Errors where the *label* looks wrong: estimate their share from the sample; if large, use robust losses,
cross-fitted stacking, or clean labels with model disagreement + manual review (training data only).

## 7. Turn analysis into experiments
Write each proposed fix with: loss share it targets, ceiling (oracle), cost, and the cheapest test.
Pick by expected gain per hour. Log the analysis date and the artifact it was computed on.

## Template
See `templates/error_analysis.md`.
