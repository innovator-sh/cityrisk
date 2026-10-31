# Phase 8 — Ship: precompute, Docker, runbook, limitations, backup video

**Goal:** the demo survives no internet, a cold laptop, and a dead cloud. Everything heavy is precomputed; one command brings the whole stack up locally; the cloud deploy is a fallback that serves cached results; the runbook and limitations slide exist and have been rehearsed.

**Owner:** all (B leads). **Budget:** 2 hours after the H19 freeze. **Spec:** §17.2 (H17–H20), §18, §20, §21, §4.2 scale path, §10.10 runtime budget.

## Prerequisites
- P2, P4, P5, P6 DONE and green. P7 at least template-only. P3 artefacts present locally (or `models/UNAVAILABLE`).
- `docs/PHASE_STATUS.md` has handoff blocks for every earlier phase.

## Scope
**In:** `engine/precompute.py`, caches, Dockerfiles + compose, Render fallback, `docs/RUNBOOK.md`, `docs/LIMITATIONS.md`, `docs/DEMO_SCRIPT.md`, backup video, final `README.md`, release tag.
**Out:** new features. Anything not green at the start of P8 goes to the cut-list (master plan §6), not into this phase.

## Steps

### P8-1 Precompute (`make precompute`)
`python -m engine.precompute --profile demo --scenarios baseline,vendor_compromise,iot_botnet,insider_sldc`:
- builds each scenario's `data/city/<scenario>/`;
- runs MC (5,000 and the 20,000 "report" trials), cascade, `G`, top paths, planner (both curves), uncertainty (40 × 1,000);
- checks that the replay parquet files from the ML drop are present in `data/city/replay/` (they are pre-scored by the collaborator; nothing is inferred here), and falls back to `SyntheticReplay` with a warning if they are absent;
- writes everything to `data/city/cache/<scenario>/*.json|parquet` with a `cache_meta.json` (git sha, seed, assumptions sha256, built_at).
The API's lifespan loads the cache when `cache_meta.assumptions_sha == current` and recomputes otherwise. Target: first render < 10 s locally from cache (§17.5 P8).

### P8-2 Docker and compose
- `api/Dockerfile`: python:3.11-slim, non-root user, `pip install .` (no dev deps), copies `data/city/cache`, `data/feeds`, `models/lr_table.json`, `models/metrics.json`, `models/MODEL_CARD.md`, `config/`, `schemas/`. **Does not copy** `data/external/` or joblib binaries (the runtime never loads them, D-025). Copies `data/city/replay/*.parquet` from the local build context: these files are git-ignored, so the demo laptops need the ML drop unpacked before `docker compose build`. Healthcheck on `/api/health`. Image < 400 MB: numpy + scipy + pandas + pyarrow on python:3.11-slim is close to that, so measure after the first build and record the size (D-034).
- `tests/test_offline_boot.py` needs Docker: mark it `@pytest.mark.docker` and exclude that marker from `make test` and CI (`-m "not docker"`); the runbook runs it explicitly (D-032).
- `web/Dockerfile`: multi-stage node build → nginx:alpine serving `dist/` with `VITE_API_URL` injected at build.
- `docker-compose.yml`: `api` (8000) + `web` (5173→80), `network_mode: bridge`, no outbound network required. `docker compose up` on the demo laptop is the **primary** demo path (§2 row 21).
- `tests/test_offline_boot.py`: starts the api container with `--network none` and asserts `/api/health` is 200 and `/api/city` matches the cache.

### P8-3 Render fallback (serve the cache)
- Render free web service from `api/Dockerfile`, env `CITYRISK_PROFILE=demo`, `CITYRISK_CORS_ORIGINS=<vercel url>`, `CITYRISK_SERVE_CACHE_ONLY=1` (disables uncertainty/plan recompute; `/whatif` still runs — it is < 1 s even at 0.1 CPU? Measure; if not, cap `mc_trials` to 2,000 under this flag and badge the result `GRAPH (reduced trials)`).
- Vercel static for `web/dist`. Record both URLs in the runbook. Render sleeps after 15 min: the runbook's T-5 warm loop handles it.
- Before deploying, resolve D-033: a public Render image would redistribute dataset-derived replay series (HAI is CC BY-SA 4.0, MSU's licence is unverified). Default: the Render image ships `SyntheticReplay` only, and the dataset replays run on local compose.

### P8-4 Runbook (`docs/RUNBOOK.md`, §18 timing)
```
T-60  git checkout v1.0-demo; docker compose up -d; open http://localhost:5173; confirm GRAPH badge on city risk
T-45  run Playwright smoke against localhost; run `make smoke`
T-30  curl <render>/api/health; start `watch -n 240 curl -s <render>/api/health` on a second terminal
T-20  load /scenario/vendor_compromise; click narrative VPN asset; confirm Explain tab renders (template or grounded ✓)
T-10  start HAI replay once to warm parquet reads; stop it
T-5   switch Wi-Fi off; reload; everything must still render (local compose)
T-0   follow docs/DEMO_SCRIPT.md
Fallback 1: Render down → already on local compose, nothing to do
Fallback 2: laptop dies → second laptop with same tag + `docker compose up`; or Vercel + Render URLs
Fallback 3: everything down → docs/demo.mp4
```

### P8-5 Demo script (`docs/DEMO_SCRIPT.md`, §18 verbatim)
Copy §18 as the script, with the exact asset IDs from `narrative.json`, the exact numbers from the cache (`city_risk`, Δ for `segment`, Δ for the decoy patch, 40 h plan totals), and the **Do NOT say** list. Every number in the script is read from `data/city/cache/baseline/city.json` by `scripts/fill_demo_script.py`, not typed.

### P8-6 Limitations and verified-facts slide (`docs/LIMITATIONS.md`, §20; `docs/FACTS.md`, §19)
Paste §20 as the limitations slide. Build `docs/FACTS.md` from §19 with only rows marked Verified or Reported, each with its source link; rows marked Unverified or Removed are excluded. The pitch deck links to both.

### P8-7 README and release
- `README.md`: what it is (two paragraphs), the badge rule, `make setup && make feeds && make seed && make precompute && docker compose up`, architecture pointer to `research.md §4`, licence (Apache-2.0), data licences (HAI CC BY-SA 4.0 cited; MSU not redistributed), limitations link.
- `docs/architecture.md`: one page: the §4.1 diagram, the `DataSource` adapter interface, the scale path (Postgres/Neo4j adapter, RQ/Celery MC workers, Redis Streams/Kafka telemetry, numba/sparse above ~2,000 nodes), and the sovereign/offline note (CEA 2026 data-residency fit).
- `git tag v1.0-demo`; `make test && make smoke && npm run build` must be green at the tag.

### P8-8 Backup video
Record the full §18 script once against local compose at 1080p (`docs/demo.mp4`, ≤ 4 min). Also record a 2-minute cut (§21). Store both on two laptops and a phone.

## Acceptance
- `docker compose up` on a clean machine with Wi-Fi off: UI renders cached city in < 10 s; what-if, drawer, plan chart, replay all work.
- `make test && make smoke` green at `v1.0-demo`; Playwright green against compose.
- Render + Vercel URLs respond; warm loop documented.
- `docs/RUNBOOK.md`, `DEMO_SCRIPT.md` (numbers filled from cache), `LIMITATIONS.md`, `FACTS.md`, `architecture.md`, `README.md` exist; `demo.mp4` exists.
- `docs/PHASE_STATUS.md` shows P0–P8 DONE with handoff blocks, plus a final `## Demo-ready` block listing cut-list items that were cut and why.
- `defects.md` has no OPEN item marked `blocks-demo`; every other OPEN item is listed in `docs/LIMITATIONS.md` or the post-demo issues.

## After the demo
Open issues for: AND-preconditions in the attack model, partial degradation in the cascade, eTaPR for HAI, Postgres adapter, and the organiser questions in §21 that were never answered.
