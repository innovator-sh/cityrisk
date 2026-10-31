# Linking preprocessing to the domain and to the model

Preprocessing is not one fixed recipe. The right steps depend on **three things at once**: what the data
means in its domain, what the chosen model can and cannot do, and what the metric rewards. Decide them
together.

## The three-way table
| Decision | Ask the domain | Ask the model | Ask the metric |
|---|---|---|---|
| Normalise a text field? | which variations are noise vs signal in *this* industry? | does the model see raw text (transformer) or only my features (GBDT)? | does the metric punish false merges or misses more? |
| Impute a missing value? | does absence mean something here (an unlisted phone number)? | trees handle nulls; NNs need a value + flag | – |
| Remove an outlier? | is it physically possible? is it a rare real case? | trees are robust, linear / NN are not | macro metrics weigh rare units equally |
| Scale numerics? | are units consistent? | trees: no; NN / linear / kNN: yes | – |
| Encode a category? | is the set open (new countries later)? | trees: native categorical; NN: embeddings | – |
| Reduce dimensions? | is there a known low-dimensional structure? | GBDT: no; kNN / linear: maybe | speed budget |
| Augment training data? | what perturbations really occur (the rulebook)? | deep models benefit most | precision-heavy metrics want *hard negatives* in augmentation |
| Partition the search? | is there a field with 0 cross-partition positives? | retrieval models need partitions to scale | recall ceiling must stay above target |

## Domain → preprocessing examples
| Domain | What the domain tells you | Preprocessing consequence |
|---|---|---|
| Business records (case study) | vendors garble names in known ways; addresses follow country grammars; names collide | rulebook-driven cleaning, address parsing per grammar, name never a key alone |
| E-commerce products | titles carry brand / model / size in free text; units vary | structured extraction, unit canonicalisation, brand vocabulary |
| Healthcare tabular | missingness is informative (tests ordered only when suspected) | keep missing flags; never impute silently |
| Finance time series | non-stationary, regime shifts, look-ahead is fatal | time-based splits, returns not prices, no future rolling windows |
| Sensors / IoT | glitches, drift, calibration differences per device | per-device scaling, spike removal by physical limits, drift correction |
| Medical / satellite images | intensity has physical meaning; orientation may be arbitrary | keep intensity scale; augment with rotations / flips |
| Natural photos | orientation matters (upright), colour matters | augment with crops / colour jitter, not vertical flips |
| Speech audio | speaker and channel vary; content matters | loudness normalisation, SpecAugment, speed perturbation |
| Environmental audio | events are sparse; background dominates | energy-based trimming, mixup, background augmentation |
| Video | temporal redundancy is huge | sample frames, pool over time, model motion separately |
| Recommendation logs | popularity bias, position bias, implicit negatives | de-bias exposures, sample negatives carefully, time splits |

## Model → preprocessing examples
| Model | Needs | Does not need |
|---|---|---|
| GBDT (LightGBM / XGBoost / CatBoost) | good features; nulls allowed; categoricals as native or codes | scaling, one-hot, decorrelation, imputation |
| Logistic / linear / SVM | scaling, one-hot / embeddings, handled outliers, imputation | – |
| kNN / clustering | scaling, dimensionality reduction, distance-appropriate features | – |
| Transformers on text (cross- / bi-encoders, LLMs) | consistent serialisation of the record to text (`name | address | country`), truncation policy, light normalisation only (they handle case / punctuation), augmentation from the rulebook, hard negatives | heavy hand-normalisation (it can *remove* signal the model would use) |
| CNN / ViT on images | resize / crop policy, channel normalisation with the checkpoint's constants, augmentation | hand-crafted features |
| Audio models (wav2vec, CLAP, CNN on mel) | one sample rate, loudness normalisation, fixed window / padding policy | – |
| Sequence models (LSTM / TCN / transformers on series) | regular grid, scaling per series, masking for gaps, window construction | – |
| Graph models (GNN) | node features scaled, edges deduplicated, self-loops policy, neighbourhood sampling | – |

## The serialisation decision for text models
When a structured record is fed to a language model, the *serialisation* is a preprocessing choice:
- Include field names or separators consistently (`name: X | address: Y`).
- Decide which fields, in which order, with which truncation (keep the discriminative part; addresses were
  cut at 128 tokens after the name).
- Randomly drop optional fields (the country token in 10% of pairs) to force robustness to unseen values.
- Random A/B order swapping for symmetric tasks so the model learns symmetry.

## Two-track preprocessing
It is normal to run **two preprocessing tracks in parallel**: heavy normalisation for keys, hashes and
hand-crafted features (GBDT track) and light normalisation with raw text for neural models. Keep both in
the record table as separate columns and document which model consumes which.

## Checklist before freezing the preprocessing
- [ ] Every rule cites a measured pattern and reports its before / after effect.
- [ ] Raw columns preserved; derived columns named by view.
- [ ] Fitted objects (scalers, encoders, vocabularies) fitted on train only and saved.
- [ ] Idempotent; deterministic; runs in chunks within the memory budget.
- [ ] The modality file's specific checks passed (`13_by_modality/`).
- [ ] The model's input contract is written (columns, dtypes, serialisation).
