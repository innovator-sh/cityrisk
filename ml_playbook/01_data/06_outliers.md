# Outliers

An outlier is a value far from the rest. Whether to remove it depends on **why** it is far and on **what the
model and the metric do with it**.

## 1. Classify first
| Cause | Example | Action |
|---|---|---|
| Measurement / entry error | age 250, price −5, 0 fps, sensor spike of 1e9 | set to missing + flag |
| Placeholder | 9999, −1, 1900-01-01 | set to missing + flag |
| Unit mix | heights in cm and m in one column (bimodal) | convert units |
| Rare but real | a genuine 11-match entity when the p99 is 8; a $10M transaction | **keep**; the metric probably cares about it |
| Adversarial / deliberate perturbation | house numbers changed by ±10 on true matches | keep; turn into a feature |
| Distribution tail from a different segment | one country with far longer addresses | keep; add the segment as context; check it is in test too |

## 2. Detect
- Univariate: quantiles (p0.1, p99.9), IQR rule (1.5×IQR), robust z-score using median / MAD, log-scale
  histograms for heavy tails.
- Multivariate: isolation forest, local outlier factor, Mahalanobis distance on standardised features,
  reconstruction error from PCA / autoencoders (also for images and audio).
- Model-based: residuals of a first model; rows with the largest loss are either label noise or outliers.
- For sequences: rolling median / MAD, change-point detection.
- Always inspect the top 20 by hand before deciding.

## 3. Handle by model type and metric
| Model / metric | Sensitivity | Typical handling |
|---|---|---|
| Tree models | robust to feature outliers (splits are rank-based) | usually leave them |
| Linear, SVM, kNN, neural nets | sensitive (scale and leverage) | robust scaling, winsorising at p1/p99, log transform |
| RMSE / MSE targets | very sensitive to target outliers | log-transform target, Huber loss, or clip after inspection |
| MAE / quantile losses | robust | leave |
| Macro-averaged metrics over units | a rare unit counts as much as a common one | never drop rare *units*; they are scored |

## 4. Winsorising vs removing vs transforming
- **Transform** (log1p, Box-Cox, rank / quantile transform) when the tail is real and the model needs scale.
- **Winsorise / clip** at measured quantiles when a few extreme values dominate a distance or a loss.
- **Remove rows** only for confirmed errors; log how many and why. Never remove from the *test* set.
- **Flag** whatever you change so the model can still use "this was extreme".

## 5. Outliers in non-tabular data
- Images: extreme brightness / contrast, tiny or huge resolution, near-uniform images, wrong aspect ratio;
  usually resize / normalise rather than drop; drop only corrupt ones.
- Audio: clipping, silence-only clips, extreme loudness; trim / normalise; drop empty.
- Time series: spikes (sensor glitches) vs real events; use domain rules (physical limits, rate of change).
- Text: extremely long documents (truncate with a length feature), empty documents, non-language garbage.

## 6. Record it
`reports/eda/outliers.md`: per field, the rule used, the count affected, and three examples each of
"kept as real" and "treated as error".
