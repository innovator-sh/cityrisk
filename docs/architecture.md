# Architecture

CityRisk is an offline-first pipeline. Feeds are fetched once at development time; a seeded
generator builds the city; a pure-Python engine scores it; a FastAPI layer serves every number with
a provenance badge; a React dashboard only displays what the API returns. The full design is
[`research.md` §4](../research.md#4-architecture); this page maps it onto the code.

## Diagram (research.md §4.1, with the real module paths)

```
DEV TIME (network allowed)                         RUNTIME (no network)
--------------------------                         --------------------
feeds/fetch_kev.py, fetch_epss.py,
      fetch_nvd.py, fetch_attack_ics.py ──▶ data/feeds/* + manifest.json (url, sha256, fetched_at)
                                                  │
generator/build_city.py (seed, profile) ──▶ data/city/<scenario>/
      (vulns.py joins the feed cache)              assets.json, network_edges.csv,
                                                   dependencies.csv, vulnerabilities.csv,
                                                   vendors.csv, narrative.json
                                                   (schemas/ v1, cityrisk/models.py)
ml/ (training, offline) ──▶ models/lr_table.json, metrics.json, MODEL_CARD.md,
                            cve_model_predictions.json; data/city/replay/*.parquet (pre-scored)
                                                  │
                                                  ▼
                 engine/state.py  CityState.from_dir / from_records   (asset + vuln seam)
                 ml/replay.py     HAIReplay | MSUReplay | SyntheticReplay (telemetry seam)
                                                  │
                                                  ▼
engine/ (pure Python, imports nothing from api/, web/, llm/, ml/)
   likelihood ─▶ attack_mc ─▶ cascade ─▶ impact ─▶ risk (city risk, G, R)
   uncertainty (P10/P50/P90) · whatif (common random numbers) · planner · timeline + lr
   explain (facts bundle) · provenance (badges) · precompute (make precompute)
                                                  │
                                                  ▼
api/ FastAPI (pydantic v2): routers/, deps.py (results), dynamics.py (plans, bands),
     replay.py (replay runs → engine.timeline), middleware (CORS allow-list, rate limit,
     body limit, X-Data-Provenance)                       llm/ template briefs, validator,
                                                  │         optional LLM (off by default)
                                                  ▼
web/ React + Vite + TypeScript, TanStack Query, Recharts; the city map is drawn in SVG
     (no map tiles); hash routes #/start, #/, #/priorities, #/live, #/model, #/activity
```

## Where data enters (the adapter seams)

research.md §4.1 names three adapter roles: `AssetSource`, `VulnSource` and `TelemetrySource`. The
code has no classes with those names. The seams are these, and a new source plugs in at one of them
without an engine change:

| Role (research.md) | Seam in the code | What a new source must provide |
|---|---|---|
| Assets and topology (`AssetSource`) | `engine/state.py`: `CityState.from_records(assets, vulns, edges, deps, assumptions, model_p)`; `CityState.from_dir(path, assumptions)` reads the files of `data/city/<scenario>/` | `Asset`, `NetworkEdge` and `Dependency` records (`cityrisk/models.py`, schemas in `schemas/`), or files in that layout. Today: the synthetic generator (`generator/build_city.py`). |
| Vulnerabilities (`VulnSource`) | The same `from_records` call takes `Vulnerability` records; `generator/vulns.py` builds them from the feed cache (`feeds/`, `data/feeds/`); `engine/likelihood.py` `load_model_predictions` adds the CVE model's scores | `Vulnerability` records with CVSS, EPSS, KEV and fix fields. Today: cached KEV, EPSS and NVD. A scanner export would map into the same records. |
| Telemetry (`TelemetrySource`) | `ml/replay.py`: `HAIReplay`, `MSUReplay`, `SyntheticReplay`, opened by `open_replay(...)`; each yields `TelemetryRecord(ts, asset_id, score, label, source, model)`. `api/replay.py` feeds the records to `engine/timeline.py` `ThreatTimeline.step` (the engine never imports `ml/`, D-029). | Scored readings for one asset, plus an LR table entry for the score's model (`models/lr_table.json`). Today: pre-scored HAI and MSU parquet files. A Kafka or MQTT consumer would yield the same records. |

## Scale path (research.md §4.2, documented, not built)

- **Profiles.** `config/profiles.yaml` defines `demo`, `city` and `state`; every size comes from
  there. The API serves `demo`. Measured limits are in [`PERFORMANCE.md`](PERFORMANCE.md).
- **Inventory.** A Postgres or Neo4j adapter in place of the file reader, producing the same records.
- **Monte Carlo workers.** RQ or Celery workers run trial batches; common random numbers survive
  because every draw comes from a named stream (`engine/rng.py`) with fixed shapes.
- **Telemetry.** Redis Streams or Kafka consumers in place of the parquet replays.
- **Large graphs.** numba or sparse-matrix Monte Carlo above about 2,000 nodes.

## Deploy shape (defects.md D-801, D-802)

One container. The root `Dockerfile` builds the dashboard in a Node stage, installs the runtime
dependencies, runs `make precompute` at build time, and starts one uvicorn process that serves the
dashboard at `/` and the API at `/api` on one port. One origin means no CORS and one process.
`docker compose up --build` runs the same image on a laptop at `http://localhost:8000`, with no
network (`tests/test_offline_boot.py`).

The public demo runs the same app on a Hugging Face Gradio Space (defects.md D-802; Docker Spaces
need a paid plan). `deploy/gradio-space/app.py` clones the private repository at start-up, runs
`make precompute`, and serves the API, the prebuilt dashboard (`deploy/dashboard-build/`, rebuilt by
`make dashboard-bundle`) and a small Gradio page at `/gradio` from one uvicorn process. On a paid
plan, `deploy/hf-space/Dockerfile` builds the root image as a Docker Space instead. Operations:
[`RUNBOOK.md`](RUNBOOK.md).

## Sovereign and offline

- No runtime external calls. Feeds are cached with checksums (`data/feeds/manifest.json`); the
  container boots and serves with `--network none`.
- The explainer is template-only by default. The optional LLM is the one runtime network call when
  turned on (D-702), and it can point at a local model instead.
- Same seed, same output: all randomness comes from `engine.rng.stream(seed, name)`.
- research.md §4.2: the CEA (Cyber Security in Power Sector) Regulations, 2026, notified under
  Section 177 of the Electricity Act, 2003, require operational data, cloud hosting and system
  backups to stay within India (Energetica India, 19 Aug 2026). An offline, self-hosted deployment
  fits that rule.
- Code is Apache-2.0, and every data source is an adapter, so an operator such as C-DAC could
  connect its own OT asset inventory or SCADA testbed (research.md §18).
