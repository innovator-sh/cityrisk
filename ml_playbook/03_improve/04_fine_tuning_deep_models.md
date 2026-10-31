# Fine-tuning deep models: the retrain loop

## Before the first run
- Estimate steps × seconds/step; run a 200-step CPU / small-GPU smoke test with `--sample`.
- Decide the band the model will score and the validation set it will be judged on; write the metrics
  JSON schema.
- Make sure training entities are disjoint from those the model will score for stacking.

## The retrain loop
```
run k:  data mix -> train -> validate (AUC-PR / task proxy) -> score band -> stack / veto -> END-TO-END metric
        -> error analysis on the band -> change ONE of {data mix, steps, lr, length, base model} -> run k+1
```
Each run is a row in `experiments.md` with: base model, pairs (by type), steps, best validation proxy,
band size, end-to-end metric ± paired noise, verdict.

## What to change, and what it usually does
| Change | Typical effect |
|---|---|
| more hard negatives from your own retrieval | + precision on look-alikes (largest effect) |
| rulebook augmentation of positives | + recall on the noise types it imitates; too much → over-confidence |
| synthetic identity-changing negatives (perturb the decisive field) | teaches the model what *not* to forgive |
| longer training (1 → 2 epochs) | + while validation proxy still rises at the last step; else over-fit |
| longer max length | + only if truncation cut informative text (check the length distribution) |
| bigger base model | + but cost × 2–4; only if the smaller one is clearly saturated |
| dropping optional tokens | + robustness to unseen segments |
| both-order averaging at inference | + small, cost × 2; drop it when sharding time matters |

## Reading the validation curve
- Rising at the last evaluation → train longer (case study: AUC-PR still rising at 1 epoch → 7k steps in
  run 2).
- Peak then decline → keep the best checkpoint, reduce lr or add regularisation.
- Flat from the start → lr too low, frozen layers, or a data bug.

## Judge by the end-to-end metric, not the proxy
Run 2 of the cross-encoder had a slightly lower validation AUC-PR (0.9953 vs 0.9959) and a better pair AP on
the band, yet stacking it lowered macro-F0.5; used as a veto it raised it. The proxy tells you the model is
good; only the end-to-end metric tells you how to *use* it.

## Save and shard
Save the model right after training (`--no-infer`), then run inference as separate sharded jobs
(`--load --shard i --num-shards n`) so an OOM or a timeout does not lose the training.

## Budget rule
Never start a run that cannot finish, be scored and be evaluated end-to-end before the deadline with
margin for one failure.
