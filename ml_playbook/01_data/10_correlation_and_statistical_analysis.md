# Correlation and statistical analysis

"Correlation" in practice means three different questions. Answer each with the right tool and always with
counts, not just coefficients.

## Q1. Which fields carry information about the target?
| Feature type × target type | Measure | Notes |
|---|---|---|
| numeric × numeric | Pearson (linear), Spearman (monotone), mutual information (any) | plot binned means too; a U-shape has zero Pearson |
| numeric × binary | AUC of the feature alone, target rate per decile | "AUC 0.87 alone" is a clear statement |
| categorical × binary | target rate per category with counts; Cramér's V; information value | tiny categories look extreme; smooth or require n ≥ 50 |
| categorical × categorical | crosstab, chi-square, Cramér's V, mutual information | row-normalise the crosstab |
| set-valued target (matches per entity) | distribution of set sizes; base rates (singleton share) | these numbers define the decision layer |
| text × target | IDF-weighted token log-odds; best single-token AUC | reveals leakage tokens too |

Always ask "**what is the base rate?**" first. "Same name" sounded like a strong signal until measured:
same-name pairs were 96% non-matches because 47% of names collide.

## Q2. Which fields are redundant with each other?
- Numeric: Pearson / Spearman matrix, clustered heatmap; VIF for linear models.
- Categorical: Cramér's V matrix.
- Mixed: mutual information, or "predict feature A from the rest with a small model" (R² > 0.95 → redundant).
- Trees tolerate redundancy; linear models and distance methods do not. Keep redundancy for trees when the
  features fail differently (Jaro-Winkler and token-set ratio agree usually but not on reordered tokens).

## Q3. Is a field a leak?
- A feature with implausibly high single-feature AUC (> 0.99) that is not the answer itself.
- A feature computed from data that would not exist at prediction time (future rows, the label, the
  test set's labels, counts that include the row's own label).
- Ids that encode the answer (sequential ids assigned after matching).
- Check by removing the feature and confirming the validation score drops to a plausible level, and by
  reading its formula.

## Rates and denominators: the discipline
Every statistic in the report has the form `numerator / denominator = rate (segment)`. Examples that
changed the plan:
- `postal present: 12,306 / 2,206,821 = 0.56% (S1 train)` → drop postal keys.
- `house_no differs on true pairs: 21–28% by country; 62–82% of those within ±10` → soft feature.
- `S2/S3 ids under > 1 S1: 0 / 7,638,365` → one-to-one constraint is exact.
- `GT pairs crossing countries: 0.0000%` → partition by country.
- `uncertain pairs per S1: test 0.21 vs train-OOF 0.13 (US)` → test-like validation.

## Paired comparisons (before / after a rule)
For a cleaning rule, a feature or a model change, measure on the **same** items before and after:
agreement rates on known-equal pairs vs known-unequal pairs; metric per fold; per-fold differences with
their mean and std. Report both the gain and the cost (collisions introduced, recall lost).

## Distribution comparisons (train vs test, segment vs segment)
- Quantile tables side by side; KS statistic; population stability index for binned features.
- Vocabulary overlap for text; unseen-category share for categoricals.
- Score-distribution comparison from a model trained on train: share of uncertain predictions, implied
  positive rate per segment. This is label-free and the best early warning of a leaderboard gap.

## Significance without ceremony
- With K folds, report mean ± std of per-fold differences and "positive in k / K".
- For rates, a quick normal approximation `± 1.96·sqrt(p(1−p)/n)` is enough to know whether 0.9851 vs
  0.9844 means anything (it does not, at n = 173k pairs it is ~±0.0006).
- Bootstrap over *units* (entities, users), not rows, when rows are grouped.

## Visual companions (see `12_visualization.md`)
Binned target rate vs feature; clustered correlation heatmap; reliability diagram; per-segment bars with
counts; before / after agreement bars.
