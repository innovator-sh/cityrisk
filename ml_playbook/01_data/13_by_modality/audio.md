# Modality: audio (speech, music, environmental sound)

## EDA specific to audio
- Manifest: path, sample rate, channels, duration, bit depth, loudness (RMS / LUFS), peak (clipping),
  silence share, label, speaker / device / session group.
- Distributions: duration (fixed vs variable windows), loudness, noise floor, sample-rate mix.
- Label alignment: are labels per clip, per segment (timestamps) or per frame? Check timestamp validity.
- Duplicates by fingerprint; the same recording across train / test.
- Listen to and look at (spectrogram) random and extreme samples per class.

## Cleaning
Resample to one rate; convert to mono unless channels are signal; remove DC offset; trim silence at the
ends (energy threshold); normalise loudness; drop empty / corrupt clips; detect clipping and flag.

## Preprocessing for models
- Fixed-length windows with padding / masking, or random crops in training and full-clip pooling at test.
- Features: log-mel spectrogram (n_mels 64–128), MFCC for classical models, chroma / pitch for music,
  per-band standardisation with training statistics.
- Augmentation: time shift, speed / pitch perturbation, additive background noise, SpecAugment
  (time / frequency masking), mixup; never alter what defines the label.

## Representations
| Need | Use |
|---|---|
| speech content | pretrained speech encoders (wav2vec2 / HuBERT / Whisper-encoder, check licence) → fine-tune or embed |
| sound events / music tags | CNN on log-mel (PANNs / AST-style) or pretrained audio-text encoders (CLAP-style) |
| speaker / device | speaker embeddings (ECAPA-style); group splits by speaker |
| small data | embeddings + GBDT / logistic |

## Splits
Group by speaker / device / session; stratify by class; time-based if recordings are longitudinal.

## Error analysis
Worst-loss clips per class with their spectrograms; slice by loudness / duration / device; confusion
between acoustically similar classes; check the model is not keying on background noise.
