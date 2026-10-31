# Modality: images

## EDA specific to images
- Manifest: path, width, height, channels, bytes, format, EXIF orientation, label, group (patient, session,
  camera, object id).
- Distributions: resolution, aspect ratio, brightness / contrast, blur (Laplacian variance), colour vs
  greyscale, corrupt files.
- Duplicates / near-duplicates (pHash), especially across train / test.
- Class balance per source / camera; visual grids of random samples and of the hardest samples; label
  noise estimate (disagreement between a quick model and the labels).
- Artefacts that correlate with labels (borders, watermarks, scanner type) — the classic image leak.

## Cleaning
Drop corrupt and zero-variance files; fix orientation from EXIF; remove borders / watermarks when they leak;
convert to one colour space; de-duplicate; document every drop.

## Preprocessing for models
- Resize / crop policy consistent between train and inference (resize shorter side, centre / random crop).
- Channel normalisation with the **checkpoint's** mean / std when fine-tuning a pretrained model.
- Augmentation from the domain: flips (only if orientation is not signal), crops, colour jitter, blur,
  compression artefacts, cutout / mixup for robustness; never augment in a way that changes the label.
- Keep an unaugmented validation set.

## Representations
| Need | Use |
|---|---|
| few labels, generic content | pretrained embeddings (ViT / CNN / CLIP-style, check licence) + GBDT / logistic on top |
| enough labels (≥ 1k per class) | fine-tune a pretrained backbone (small learning rate, freeze early layers first) |
| retrieval / dedup | embeddings + cosine, ANN index, pHash for exact-ish duplicates |
| localisation / segmentation | detection / segmentation heads on pretrained backbones |
| OCR-heavy images (documents) | OCR to text → treat as text modality + layout features |

## Splits
Group by object / patient / session / camera; stratify by class; check no near-duplicate crosses folds.

## Compute
Cache decoded and resized tensors (or use fast loaders); mixed precision; batch size to fit the GPU;
gradient checkpointing for large backbones; test-time augmentation only if it pays on validation.

## Error analysis
Grids of worst-loss images per class; confusion matrix; slice metrics by resolution / brightness / source;
Grad-CAM to confirm the model looks at the object, not the border.
