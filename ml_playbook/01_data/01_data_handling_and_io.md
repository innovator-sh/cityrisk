# Data handling and I/O

Getting the data in correctly is a stage, not a formality. Silent parsing errors are the most expensive
bugs in ML because every later number is wrong and nothing crashes.

## 1. Read the format contract first
- Delimiter (tab vs comma), quoting rules, escape characters, encoding (UTF-8? BOM?), line endings.
- Header present? Column order guaranteed? Types stated?
- Output contract: exact header, separator, list encoding, empty-value convention, one row per unit.
  Write the output writer and its **test** before anything else.

## 2. Verify the parse, always
| Check | How | Why |
|---|---|---|
| row count | parsed rows == `wc -l` − header (or the organiser's stated count) for **every** file | a quoting bug drops or merges rows silently |
| id uniqueness | `n_unique(id) == n_rows` | duplicated ids break joins and outputs |
| id format | regex on prefix / length | the source of a record may live in its id |
| dtype sanity | numeric columns parse without coercion to null; dates parse | a stray string turns a column into object |
| null pattern | null share per column, per source, per segment | tells you whether "missing" means absent or placeholder (`NULL`, `N/A`, `-`, `0`, `9999`) |
| encoding | count non-ASCII share, detect scripts | reveals transliteration needs, fake accents, mojibake |
| a visual sample | print 20 random rows per file | catches things counts do not |

In the case study the TSV used CSV-style quoting (`"""x"` = `"x`); a naive reader lost rows. The fix was a
quote-aware reader plus a row-count check against `wc -l` for all six files.

## 3. Choose the engine by size
| Rows | Engine | Notes |
|---|---|---|
| < 1M | pandas is fine | still avoid object dtype for repeated strings |
| 1M – 100M | Polars (lazy), DuckDB | columnar, multi-threaded, streaming joins |
| > 100M or > RAM | DuckDB over Parquet, Spark, or chunked Polars | partition on disk by a key you will filter on |
| images / audio / video | never load everything; index the files in a table (path, size, duration, shape) and stream | decode on the fly in the data loader |

## 4. Store intermediates as Parquet with a documented schema
- One folder per stage: `artifacts/<stage>/part-*.parquet`.
- Stable column names and dtypes; categoricals for low-cardinality strings; ids as compact ints where joins
  are hot.
- Every stage's spec has an **Outputs** section listing columns; the next stage reads that, not the code.
- Never pass data through notebook state.

## 5. Sampling for fast iteration
- Every script takes `--sample N`. Sample by the **scored unit** (entities, users, sessions), stratified by
  the strata that matter, with a fixed seed, and persist the sampled ids so every stage uses the same sample.
- Keep a "population" view where a feature needs it (e.g. reverse-view counts must be computed on the full
  population, not on the sample, or their scale is wrong).

## 6. Provenance
- Keep the raw files read-only (`student_resource/` was never modified).
- Log the input file hashes and row counts in PROGRESS.md.
- Archive every submitted output with the config and git hash that produced it.

## 7. Non-tabular inputs (see `13_by_modality/`)
- Images: build a manifest table (path, width, height, channels, bytes, label, group); verify every file
  decodes; check duplicates by perceptual hash.
- Audio: manifest with sample rate, duration, channels, loudness; resample to one rate once, cache as arrays.
- Video: manifest with fps, frames, resolution, duration; decode keyframes or fixed-rate frames to a cache.
- Time series: one table with (series_id, timestamp, value…); check monotone timestamps, gaps, duplicates,
  timezone.
