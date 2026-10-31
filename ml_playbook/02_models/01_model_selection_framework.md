# Model selection: a framework, not a favourite

Choose the model **last**, after the metric, the data facts, the validation and the compute budget are
known. Then choose a *system* of models, not one model.

## The five questions
1. **What is the unit of prediction and its structure?** A row, a pair, a set per query, a sequence, a
   pixel, a graph edge? This decides the model *family* more than the data type does.
2. **What does the metric reward?** Ranking (needs scores), thresholded decisions (needs calibrated
   probabilities + a decision layer), sets (needs expected-metric maths), regression (needs the right loss).
3. **How much labelled data, and how noisy?** < 10k rows → linear / GBDT / pretrained embeddings + simple
   head; 100k+ → GBDT with rich features, fine-tuned deep models; noisy labels → robust losses, cross-fitted
   stacking, error analysis on the label side.
4. **What are the hard constraints?** Licence (MIT / Apache only), parameter cap (≤ 8B), no external data,
   offline inference, latency, memory, deadline, GPU hours. Write the approved list before exploring.
5. **What is the cost to *score* every unit?** At 69M pairs, a model that takes 1 ms per pair costs 19 hours.
   The scoring cost decides the cascade design.

## The cascade pattern (default at scale)
```
cheap retrieval / blocking   -> keeps recall, cuts the space by 10^5–10^6
   |
tabular model on features    -> scores everything that survived (fast, calibrated, interpretable)
   |
expensive model on the band  -> re-scores only where the tabular model is uncertain, or vetoes
   |
decision layer               -> converts probabilities into the metric-optimal output
```
Each stage is measured on its own (recall ceiling, AUC-PR, band size) **and** end-to-end.

## Family selection table
| Unit / data | First choice | Second | Deep option | Notes |
|---|---|---|---|---|
| tabular rows | LightGBM / CatBoost | logistic regression (baseline, calibration) | MLP / FT-Transformer only with lots of data | trees win by default |
| pairs (matching, dedup, ranking) | features + GBDT | logistic ranker for blocking | cross-encoder for the uncertain band, bi-encoder for retrieval | the population features matter most |
| text classification | fine-tuned small encoder (e5 / MiniLM / DeBERTa-class) | TF-IDF + linear | LLM zero / few-shot as a judge on a band | measure the encoder before reaching for an LLM |
| text generation / extraction | instruction-tuned LLM ≤ 8B (4-bit on T4) | rule-based extraction | fine-tune with LoRA when labels exist | constrain outputs (JSON schema) |
| images | fine-tuned pretrained backbone | embeddings + GBDT | ViT-class | licence and size check on the checkpoint |
| audio | pretrained encoder + head | log-mel + CNN | – | group by speaker / device |
| video | frame embeddings + temporal pooling | 3-D CNN / video transformer | – | precompute embeddings |
| time series | GBDT on lags (global model) | classical (ETS / ARIMA) | TCN / transformer | time splits only |
| graphs | structural features + GBDT | node2vec + cosine | GNN with sampling | split by component |
| sequential decisions (RL) | contextual bandit / offline RL on logged data | supervised imitation | policy gradient / PPO only with a simulator | see `06_reinforcement_learning.md` |
| unsupervised (clustering, anomaly) | k-means / HDBSCAN on good features, isolation forest | PCA reconstruction | autoencoders | validate with proxy labels |

## How to compare candidates fairly
Same folds, same features, same decision layer, same seed; report the competition metric ± paired noise and
the cost (train time, score time, memory). Prefer the simpler model when within noise. Keep the loser's
result in `experiments.md`.

## Signals to switch model
- Validation metric plateaus while error analysis shows a *kind* of error the model cannot express
  (semantics of names → add a text model; population competition → add reverse-view features).
- The model is over-confident in a band → add calibration or a veto, not a bigger model.
- Scoring cost is the bottleneck → a cheaper model on the easy majority, the expensive one on the band.
