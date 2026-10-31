# NLP models: encoders, cross-encoders, bi-encoders, LLMs

## The ladder, and where each rung earns its cost
| Rung | What it does | Cost | When it pays |
|---|---|---|---|
| TF-IDF / hashed n-grams + linear | lexical similarity / classification | trivial | always as a baseline and as a retrieval channel |
| Bi-encoder (sentence embedding; e5-small 118M, MiniLM) | one vector per text; cosine similarity | one GPU pass per text | dense retrieval when lexical retrieval misses paraphrases / scripts; a cosine feature |
| Cross-encoder (reranker; bge-reranker-v2-m3 568M) | reads both texts jointly, outputs a match score | one GPU pass **per pair** | the uncertain band of a cheaper model; the veto; the biggest single gain in the case study |
| Small encoder fine-tuned for classification (DeBERTa / XLM-R class) | label per text | one pass per text | text classification / extraction with ≥ 1k labels |
| LLM ≤ 8B (Qwen / Mistral class), zero / few-shot or LoRA | judgement, extraction, generation | 100–1000× a cross-encoder | small bands (≤ ~50k prompts on a T4), tasks needing world knowledge or reasoning; **measure against the cross-encoder first** |

## Fine-tuning a cross-encoder (recipe that worked)
- Base: a multilingual reranker with a permissive licence; one logit head; BCE loss.
- Data: 80k real positives, 40k rulebook-augmented positives, 135k hard negatives (top-ranked non-matches
  from your own blocking), 135k random negatives, 20k synthetic hard negatives (identity-changing
  perturbations: house number, distinctive token). ~380k pairs; 40k validation pairs.
- Symmetry: random (A, B) swap in training; average both orders at inference when affordable.
- Robustness: drop optional tokens (country) in 10% of pairs.
- Training: fp16 autocast, gradient checkpointing, batch 32, lr 2e-5, linear warm-up 6%, max length 128,
  1 epoch ≈ 7k steps ≈ 2.5 h on a T4; validate every 2k steps on AUC-PR; keep the best checkpoint; **save
  the model before inference**.
- Inference: sort pairs by length to reduce padding; batch 256; shard across GPUs; write
  `(query_id, cand_id, split, score, logit)` only.
- Leak-freedom: train on entities disjoint from those whose scores feed the next model.

## Fine-tuning a bi-encoder
Contrastive loss (in-batch negatives + mined hard negatives), mean pooling, temperature 0.05, 300k
triples, 1–2 h on a T4. Encode only the records that appear in candidate pairs; compute cosines on the GPU;
return scalars. In the case study its cosine had AP 0.975 alone but added +0.0001 after the cross-encoder
→ off. Always measure *incremental* value.

## Using an LLM responsibly on a budget
- Band selection: only pairs the cheaper models cannot settle; estimate `n_prompts / throughput` first.
- Prompt: serialise both records, ask for a single token verdict or a JSON with a confidence; few-shot with
  rulebook examples; fix the output format; parse defensively.
- Use as a **veto or a stacked feature**, cross-fitted on validation; never overwrite calibrated
  probabilities with raw LLM confidence.
- 4-bit loading (bitsandbytes), batch prompts, cache the tokenizer, checkpoint outputs every N prompts.
- Keep the gate: ship only if the end-to-end metric gain beats paired noise.

## Serialisation and normalisation for neural text models
Light normalisation; consistent field order and separators; truncation keeps the discriminative fields;
transliteration only if the base model handles the script poorly (measure on a sample).

## Licence and size hygiene
Record model id, licence, parameter count and the URL of the licence in the README; keep an approved list
in `CLAUDE.md`; refuse anything outside it without a human decision.
