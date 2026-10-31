# Missing values

"Missing" is information. The first question is never "how do I fill it?" but "**why** is it missing, and
does the missingness itself predict the target?"

## 1. Diagnose before imputing
| Question | How to answer | Consequence |
|---|---|---|
| How much is missing, per field, per segment, per source? | null share table | fields > 60–70% missing are usually indicator-only |
| Is it *really* missing or a placeholder? | value counts of the top 20 values; look for `NULL`, `N/A`, `-`, `0`, `9999`, empty string, 1970-01-01 | convert placeholders to null first |
| Is missingness correlated with the target? | target rate for missing vs present | if yes, add an `is_missing` flag as a feature |
| Is missingness correlated with other fields? | crosstab missingness × segment | MAR vs MCAR; segment-wise imputation may be needed |
| Does the missing pattern differ between train and test? | compare null shares | a test-only missing field breaks a model that relied on it |
| Is the field missing in *one* of a pair? | for matching problems: `one_missing` vs `both_present` vs `conflict` | a three-state feature, not an imputed value |

## 2. Strategy by situation
| Situation | Do this |
|---|---|
| Tree models (GBDT) | leave nulls as null; LightGBM / XGBoost / CatBoost handle them natively and learn the best direction. Add an explicit flag only when the missingness is meaningful and you want interpretability. |
| Linear / distance-based models, neural nets | impute + indicator flag. Median for skewed numeric, mean for symmetric, mode or a dedicated `"<missing>"` category for categoricals. |
| Missingness carries the signal (e.g. vendor address empty) | keep a flag; do not fabricate an address; in pair features use `one_missing` states so the model can treat "unknown" differently from "conflict". |
| Strong structure among features | iterative / model-based imputation (KNN, MICE, a GBDT per column) — only when the gain is measured; often not worth it for tree models. |
| Time series | forward-fill for state-like variables, interpolation for continuous signals, and *always* a gap-length feature; never fill across regime boundaries or long gaps without a flag. |
| Images / audio with missing regions | mask + a mask channel; inpainting only when the downstream model needs a full input and the artefact is measured. |
| Target missing | never impute the target; drop or treat as unlabeled (semi-supervised). |
| Field > 70% missing | keep only the indicator unless the present values are very informative. |

## 3. Rules that prevent leakage
- Fit imputers (medians, modes, KNN) on training folds only; apply to validation / test.
- Group-wise imputation (per country, per device) uses the group's *training* statistics.
- Do not impute with a value derived from the target (target-mean imputation is target encoding; cross-fit it).

## 4. Distinguish three states, not two
For any comparison feature (matching, dedup, change detection), encode:
`both_present & equal`, `both_present & different`, `one_missing`, `both_missing`.
Collapsing `one_missing` into `different` was a real error mode in the case study: an empty vendor address is
*no evidence*, not *contradicting evidence*.

## 5. Measure it
- Report the metric with and without imputation / flags on the validation folds.
- Report the share of errors where a missing field was involved (error analysis slice).
