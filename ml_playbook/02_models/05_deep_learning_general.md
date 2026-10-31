# Deep learning: general practice

## When deep learning is the right tool
- The input is raw perception (text, images, audio, video) and pretrained representations exist.
- The interactions are too complex for hand-made features and there are ≥ 10^4–10^5 labelled examples
  (or strong pretraining to transfer from).
- Otherwise: GBDT on good features, with deep models as *feature providers* (embeddings, re-ranker scores).

## Training recipe (defaults that rarely fail)
- Pretrained backbone whenever one exists; head initialised fresh.
- AdamW; lr 1e-5–5e-5 for fine-tuning transformers, 1e-3 for fresh heads; weight decay 0.01.
- Linear warm-up (5–10% of steps) then linear or cosine decay.
- Batch size as large as memory allows; gradient accumulation to reach an effective 32–128.
- Mixed precision (fp16 / bf16); gradient clipping at 1.0; gradient checkpointing for large models.
- Validate every N steps on the **task metric proxy** (AUC-PR, F-beta at the decision layer if cheap);
  keep the best checkpoint; early stop on the plateau.
- Seeds fixed; log loss, lr, throughput, validation metric per step to a JSON history.
- Save the model *before* long inference jobs; support resume.

## Data pipeline
- Tokenise / decode on the fly with multiple workers, or pre-cache tensors when decoding dominates.
- Sort by length for inference (less padding); bucket by length for training.
- Balanced sampling only when the metric is macro over classes; otherwise natural distribution + loss choice.

## Losses by task
| Task | Loss |
|---|---|
| binary / multi-label | BCE with logits (pos_weight only if the decision layer cannot compensate) |
| multi-class | cross-entropy with label smoothing 0.05–0.1 |
| ranking / retrieval | contrastive (InfoNCE) with in-batch + hard negatives; margin / triplet as alternative |
| regression | Huber / MSE on a standardised target |
| noisy labels | symmetric CE, bootstrapping, or simply cross-fitted stacking on top |

## Regularisation
Pretraining is the strongest regulariser; then augmentation from the domain; dropout already in the
backbone; weight decay; early stopping; mixup for images / audio; freeze early layers when data is small.

## Diagnostics
- Training loss falls but validation metric does not → over-fitting or a validation leak / mismatch.
- Both flat → lr too small, frozen layers, data bug (check a batch by hand).
- Loss NaN → lr too high, fp16 overflow (use bf16 or the GradScaler), bad inputs.
- Validation metric noisy → validation set too small; enlarge or average checkpoints.

## Leak-free stacking with deep models
Train on units disjoint from the ones whose scores feed a downstream model; or K fold-models. Store the
scores per pair / row with the split id; never re-score training rows with a model that saw them.

## Compute discipline
Estimate `steps × seconds/step` before launching; run a 200-step smoke test on the CPU path
(`--cpu --sample`); shard inference across GPUs; keep outputs small.
