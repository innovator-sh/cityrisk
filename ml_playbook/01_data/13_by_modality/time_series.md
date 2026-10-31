# Modality: time series and sequences

## EDA specific to time series
- Sampling: regular or irregular? Gap distribution; duplicate timestamps; timezone and DST issues.
- Per series: length, start / end, level, variance, trend, seasonality (ACF, periodogram), stationarity
  (rolling mean / std), regime changes, spikes.
- Across series: alignment, cross-correlation with lags (does feature X lead the target by k steps?).
- Target: horizon(s), whether the target is a level, a change or an event; base rate of events per period.
- Leakage inventory: any feature computed with future values (centred rolling windows, global stats).

## Cleaning
Duplicate timestamps (rule: keep last / mean, documented); resample to a grid with an explicit fill rule;
mark gaps and their lengths; remove physically impossible spikes; correct drift per sensor; align
timezones once.

## Splits
**Time-based only.** Train on the past, validate on the future, with a gap equal to the horizon when the
features use lags. Use rolling-origin (expanding-window) CV with 3–5 folds. Never shuffle.

## Features
- Lags (1, 2, 3, 7, 14, 28 …) chosen from the ACF and the domain calendar.
- Rolling statistics over several windows (mean, std, min, max, slope, count of events).
- Differences and ratios to lags; exponentially weighted means.
- Calendar: hour, day-of-week, month, holidays (hand table), cyclic encodings.
- Time since last event / until next known event; counts in the last k periods.
- Cross-series aggregates (group mean at the same timestamp) when series are related.
- For the target: encode past target statistics only up to the cut-off (no future).

## Models by situation
| Situation | Start with | Then |
|---|---|---|
| many related short series, tabular covariates | GBDT on lag / rolling features (global model) | LightGBM with per-series ids as categorical |
| one long series, strong seasonality | classical (ETS, SARIMA, Prophet-style) as baseline | GBDT with Fourier terms |
| long sequences, rich patterns, lots of data | 1-D CNN / TCN, LSTM / GRU, transformer (PatchTST-style) | ensembles with GBDT |
| event detection / classification in windows | window features + GBDT; CNN on spectrogram-like inputs | – |
| anomaly detection | robust rolling statistics, isolation forest, reconstruction error | – |

## Scaling and windows for neural models
Scale per series (or per window) with training statistics; build fixed-length windows with stride; mask
padded steps; standardise the target and invert predictions.

## Metric-specific notes
Horizon-weighted errors; pinball loss for quantiles; event metrics need a tolerance window; macro over
series means small series count as much as big ones.
