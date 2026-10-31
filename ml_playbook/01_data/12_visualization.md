# Visualisation: plots that change decisions

Use a plot when a table cannot show the shape. Every plot in a report should answer one question and carry
the counts behind it. For an agent, most "plots" can be replaced by quantile tables and binned rates in
markdown; use images when a human needs to see a shape.

## The plots worth making, by question
| Question | Plot | What to look for |
|---|---|---|
| What does this field look like? | histogram (log-x for heavy tails), ECDF | multi-modality (unit mix), sentinels as spikes, bounds |
| Does this feature predict the target? | binned target rate vs feature with counts per bin | monotone? threshold? U-shape? tiny bins? |
| Are features redundant? | clustered correlation heatmap | blocks of near-1 correlation |
| How good is the model? | precision-recall curve; ROC only if classes are balanced | the operating region that the metric cares about |
| Are probabilities honest? | reliability diagram (predicted vs observed per decile) with counts | over-confidence in the 0.6–0.9 band is common before calibration |
| Where is the loss? | bar of metric loss by error type / segment / probability bucket | the biggest bar is the next experiment |
| Does blocking / retrieval keep enough? | recall vs cap (k) curve, per channel | the elbow decides k |
| Do train and test differ? | overlaid quantile tables / ECDFs; score-distribution histograms per split | shifts in uncertain-share, unseen categories |
| Is there structure in embeddings? | UMAP / t-SNE coloured by label or segment (samples of ≤ 50k) | label noise, clusters, segment separation |
| Is training healthy? | loss and validation metric vs step | divergence, plateau, over-fitting (val falls while train improves) |
| Images / audio / video | grids of random samples per class, worst-loss samples, augmentation previews, spectrograms | label noise, artefacts, augmentation realism |
| Time series | line plots per series with events marked, seasonal decomposition, autocorrelation | gaps, regime changes, lag between features and target |

## Rules
- Always print the counts (n per bin, n per bar). A 100% rate on 3 rows is nothing.
- Use the same axis limits across segments so shapes are comparable.
- Colour by segment only when the segment is the question; otherwise one colour.
- Prefer ECDFs over histograms for comparisons (no binning choice).
- Save every figure to `reports/figures/` with the query that produced it in the caption.
- Sample before plotting anything with > 100k points (scatter plots become smears; use hexbin or 2-D
  histograms instead).

## Tables that replace plots in agent workflows
- Quantile table: p1, p5, p25, p50, p75, p95, p99, max, per segment.
- Binned-rate table: bin, n, target rate, cumulative share.
- Reliability table: decile, n, mean predicted, observed.
- Recall-vs-cap table: cap, recall, average candidates.
- Confusion / error-type table: type, n, metric loss share.

## Communication plots (for the write-up)
A single pipeline diagram (Mermaid), the ablation table, the recall-vs-cap curve, the reliability diagram
and one figure showing where the remaining loss is. That is usually enough for judges.
