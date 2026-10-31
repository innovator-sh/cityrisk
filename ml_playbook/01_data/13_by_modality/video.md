# Modality: video

Video = images over time + audio. Most of the work is deciding **how much temporal information the task
needs** and **how to afford it**.

## EDA specific to video
- Manifest: path, fps, frame count, duration, resolution, codec, audio present, label, group (camera,
  session, subject).
- Distributions: duration, fps mix, resolution mix, black / frozen frames, scene cuts per minute.
- Label granularity: per video, per segment, per frame; check timestamp alignment with frames.
- Redundancy: how similar are consecutive frames (motion statistics)? Decides the sampling rate.
- Duplicates across splits (same clip re-encoded).

## Cleaning
Drop broken files; resample fps to one rate; trim black leaders; align audio; de-duplicate.

## Preprocessing
- Frame sampling: uniform k frames per clip, or fixed rate (1–4 fps) with random temporal crops in training.
- Per-frame image preprocessing (resize, normalise) as in `images.md`.
- Cache sampled frames (or their embeddings) to disk; decoding is the bottleneck.
- Audio track processed as in `audio.md` when it carries signal.

## Model ladder
| Need | Use |
|---|---|
| clip-level label, appearance matters | per-frame pretrained image embeddings → temporal pooling (mean / max / attention) → GBDT or MLP |
| motion matters | 3-D CNN / video transformer on short clips (fine-tune pretrained; check licence and size) |
| temporal localisation | per-frame or per-segment scores + sequence model (TCN / transformer) + post-processing (smoothing, NMS) |
| multimodal | late fusion of video embeddings and audio embeddings; text (ASR / OCR) as a third stream |

## Splits and compute
Group by subject / camera / session; time-based when longitudinal. Budget: decoding time ≫ model time;
precompute embeddings once and iterate on the cheap head.

## Error analysis
Worst clips with sampled frame strips; confusion by class; slice by fps / resolution / camera; check for
static-background shortcuts.
