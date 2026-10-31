# Principle 4: Scale and compute, decided before coding

## 1. Size the problem in the first hour
Compute, from the raw files:
- rows per table, bytes on disk, rows × columns × dtype size in memory (pandas needs 5–10× the disk size;
  Polars / Arrow about 1–2×);
- the number of *pairs* or *windows* or *patches* the method would create (the quadratic term is what kills
  laptops: 1.7M × 10M records = 17 trillion pairs);
- the time per unit of the heaviest step, measured on a 1% sample, times the number of units.

Write the result down as a budget: "test scoring = 69M pairs × 114 features ≈ 45 min at 25k pairs/s".

## 2. The hardware ladder
| Hardware | Good for | Not for |
|---|---|---|
| Laptop CPU, 16–32 GB | everything columnar (joins, groupbys, string ops, TF-IDF, GBDT, decisions) | training transformers, scoring > 1M text pairs with a neural model |
| Free cloud GPU (Kaggle T4 ×1–2, Colab) | fine-tuning models ≤ 1B parameters in fp16, batch inference, 4-bit 7–8B models | multi-day jobs, jobs needing > 16 GB GPU RAM, anything interactive |
| Paid cloud (A100 / H100) | LLM fine-tuning, large-scale embedding, multi-GPU | when the free tier suffices |

Rules of thumb (T4, fp16):
- cross-encoder 568M params, 128 tokens: ≈ 2–3 k pairs/s inference, ≈ 3 steps/s training at batch 32;
- 7–8B LLM in 4-bit: ≈ 2–5 prompts/s → 300k prompts ≈ 20–40 h, usually infeasible on a deadline;
- sentence-embedding of 12M short texts with a 118M model: ≈ 1–2 h.

## 3. The memory rules that kept a 24M-record pipeline on a 24 GB laptop
1. **Never materialise "all pairs" or "all features".** Process the scored unit (entity) in chunks of
   ~50k; write each chunk as a Parquet part; downstream stages scan the parts lazily.
2. **Polars (lazy) or DuckDB for joins, groupbys and string ops; pandas only below ~1M rows.**
3. **Categoricals for repeated strings** (country, source, state); `u32` ids instead of strings in joins.
4. **Parquet between every stage** with a stable schema documented in the stage's "Outputs" section.
5. **Partition the search space** when a measured fact allows it (0 cross-country matches → search within
   country; further within state when a full-country index is too slow).
6. **Log peak RSS and wall time per script** and record them in PROGRESS.md; when a step exceeds the budget,
   redesign before it runs out of memory at 3 a.m.
7. **Sampling flags on every script** (`--sample N`) so the full pipeline can be smoke-tested in minutes.

## 4. When to move a step to the cloud
Move when the step needs a GPU or > 2 h / > 16 GB on the laptop. Keep the interface simple:
- the laptop **exports** exactly what the cloud job needs (inputs + a copy of the code) into one folder,
  zipped, uploaded as a *private dataset*;
- the cloud job is a **script with argparse** (no notebook state), reads from a folder, writes to a folder,
  saves the model *before* inference, supports sharding across GPUs (`--shard i --num-shards n`);
- outputs are small (scores per pair, not embeddings of everything) and are copied back into `artifacts/`;
- the CPU pipeline treats those outputs as **optional**: missing → warn and fall back, never crash.

Kaggle specifics that cost time in the case study: phone verification for GPU/Internet; dataset path is
`/kaggle/input/datasets/<user>/<slug>`; "Save & Run All" to run detached; a job that OOMs at the last step
must be restartable from the saved model; two T4s means two shards in parallel.

## 5. Determinism and reproducibility
- `--seed` on every script; set numpy, random, torch; GBDT deterministic mode; fixed hash seeds for sampling.
- One `configs/default.yaml` with every knob and, next to each tuned value, the measurement that chose it.
- A `run_pipeline.py` that runs every stage in order, resumable by `--start-at`, with a `--skip-gpu` path.
