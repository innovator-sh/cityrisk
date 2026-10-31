# Vision, audio and video models

The same ladder as text applies: pretrained embeddings + cheap head first; fine-tune when labels justify
it; specialised architectures last.

## Vision
| Task | Start | Then |
|---|---|---|
| classification | pretrained ViT / ConvNeXt / EfficientNet embeddings + logistic / GBDT | fine-tune backbone with small lr, layer-wise lr decay, mixup / cutmix |
| retrieval / dedup | CLIP-style or DINO-style embeddings + cosine + ANN index | fine-tune with contrastive loss on hard negatives |
| detection | pretrained detector (YOLO-class / DETR-class; check licence) fine-tuned | – |
| segmentation | U-Net / SegFormer-class pretrained encoders | – |
| OCR / documents | OCR → text model + layout features | layout-aware transformers |

Fine-tuning recipe: resize / crop policy fixed; checkpoint's normalisation constants; augmentation from the
domain; AdamW, lr 1e-4 head / 1e-5 backbone, cosine schedule, 5–20 epochs with early stopping on the
metric; mixed precision; EMA of weights often helps; test-time augmentation only if measured.

## Audio
| Task | Start | Then |
|---|---|---|
| speech recognition / content | Whisper-class encoder (check licence) → transcripts → text models | fine-tune for domain vocabulary |
| sound-event / music classification | log-mel + pretrained audio CNN / AST; CLAP-style embeddings + head | fine-tune with SpecAugment, mixup |
| speaker / device | speaker-embedding model + cosine | – |
| anomaly | reconstruction error on log-mel | – |

## Video
Frame sampling → per-frame image embeddings → temporal pooling / small sequence model → head. Fine-tune a
video transformer only when motion is the signal and data is large. Fuse audio late.

## Shared rules
- **Group splits** by subject / camera / speaker / session; no near-duplicates across folds.
- **Precompute embeddings once** and iterate on the head; that is where most tuning happens.
- **Calibrate** the head's probabilities when decisions are thresholded.
- **Licence and size** of every checkpoint recorded; prefer MIT / Apache-2.0 families.
- **Error analysis with the media** (grids, spectrograms, frame strips) alongside slice metrics.
- **Shortcut checks:** does the model use borders, watermarks, background noise, static backgrounds? Test by
  masking them.
