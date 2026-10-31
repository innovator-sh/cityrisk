# CLAUDE.md — CityRisk repository rules

You are working in the CityRisk repository (D3COY 1.0, PS 03). `research.md` at the repo root is the specification of record. `docs/phases/` holds one implementation guide per phase. `docs/PHASE_STATUS.md` records what is done. `docs/phases/defects.md` logs every spec discrepancy (`D-<phase><nn>`) and how it was resolved. ML (P3) comes from an external collaborator as a drop that must pass `make ml-verify`; until then use `tests/fixtures/ml_stub/`.

## Before doing anything
1. Read `docs/PHASE_STATUS.md`. Identify the first phase not marked DONE whose prerequisites are DONE.
2. Open `docs/phases/phase_<n>_*.md` for that phase and follow it step by step.
3. If a prerequisite is missing, switch to that phase. Do not improvise around a gate.

## Hard rules (research.md §0.2)
- Every number exposed by the API or UI carries a provenance badge: `FEED` (name + fetch date), `MODEL` (name + held-out metric), `GRAPH` (assumptions used), `ASSUMPTION` (config key), `SYNTHETIC`.
- An LLM never produces numbers. The explainer validator strips any number not present in its input JSON.
- Never train a model on labels produced by our own generator.
- No network calls at runtime. Feeds are fetched by `feeds/` scripts at dev time and cached under `data/feeds/` with a manifest (url, sha256, fetched_at).
- Synthetic RFC1918 IPs only. No Shodan/Censys. No scanning of anything.
- One seed from `config/assumptions.yaml` (`seed: 42`). Same seed → byte-identical outputs. All randomness via `engine.rng.stream(seed, name)`; never `hash()` for seeding.
- All sizes come from `config/profiles.yaml`. No magic numbers in code.
- Engine tests first. `tests/fixtures/mini_city/` and research.md §16 are the oracle.
- Never invent CVE IDs, ATT&CK technique IDs, CERT-In section numbers or citations. Load IDs from the cache or `config/controls.json`; a missing ID fails the test.

## Architecture invariants (§4)
- `engine/` is pure Python and imports nothing from `api/`, `web/`, `llm/` or `ml/`. Engine functions operate on a `CityState`.
- Data enters through adapters: `AssetSource`, `VulnSource`, `TelemetrySource` (§4.2). Adding a source is one adapter class, never an engine change.
- Risk ranking uses gateway value `G(a) = CityRisk − CityRisk(a uncompromisable)` with common random numbers. Per-asset `R(a) = P(a) × Impact({a})` is a drawer view and is never summed (§10.7).
- Exploit probability is sampled once per node: `P(v) = p_local(v) × Reach(v)`. Never put `p_local` in both the entry prior and the edge transition (errata E1).
- All edge and node factors are ≤ 1. There is no ×1.5 "unmonitored" multiplier (E19).
- Impact is a time-stepped 24 h cascade (§10.5), not `pop × (restore − backup)` (E2). A consumer fails when a group has been lost for `>=` its tolerance (D-016).
- Common random numbers: fixed draw shapes; actions change values, never shapes (a removed edge gets `f = 0`, D-019).

## Working style
- Small, verifiable steps. Run `make test` after each step. One commit per step, message `P<n>-<step>: <what>`.
- Prefer editing an existing file over creating a parallel one.
- When a guide says "write the test first", the test must fail before the implementation exists, then pass.
- When blocked by an upstream defect, record it under `Blocked` in `docs/PHASE_STATUS.md` and stop. Do not patch around it.
- When a guide, `research.md` and reality disagree, add a `D-<phase><nn>` entry (e.g. D-101 in P1) to `docs/phases/defects.md` before acting on your resolution.
- Never edit the §16 oracle (`tests/fixtures/mini_city/`, `tests/test_fixture.py`) to make a test pass.
- Do not add dependencies beyond those listed in the phase guide without noting it in the handoff block.

## Make targets (P0 creates them)
`make setup` · `make lint` · `make test` · `make seed` · `make feeds` · `make run` · `make web` · `make precompute` · `make bench` · `make smoke` · `make ml-verify`

`make setup` creates `.venv/` (override the interpreter with `PYTHON=...`); every other target runs through `.venv/bin/python`. Single test: `.venv/bin/python -m pytest tests/<file>.py::<test> -q`.

## Branches and merging (three people work in parallel)
- One branch per phase (`phase-<n>-<name>`). P3 belongs to the ML collaborator, P6 to the frontend collaborator, the rest to the core team.
- Before writing code on a phase branch, bring it up to date with `git merge main`; repeat whenever `main` moves.
- Merge a phase into `main` through a pull request as soon as its acceptance passes and CI is green. Do not hold merges until the end.
- Critical-path phases land in order: P1 → P2 → P4 → P5 → P8. P3 and P6 merge when their own acceptance passes (P6 in mock mode first, real API after P4).
- Stay inside your phase's folders. In shared files (`docs/PHASE_STATUS.md`, `docs/phases/defects.md`, `Makefile`, `pyproject.toml`, `NOTICE`, `.gitignore`) only append or edit your own section; list dependency changes in the handoff block.
- Commit per numbered step, message `P<n>-<step>: <what>`.

## Handoff
Finish a phase by appending the handoff block from `docs/phases/00_MASTER_PLAN.md §5` to `docs/PHASE_STATUS.md` and updating `docs/phases/defects.md`, then stop.

## Deeper docs (read when relevant; not imported)
- Agentic workflow, context, hooks, subagents: `claude_usage_docs/SKILL.md`, then only the topic file needed.
- ML method (for reviewing the ML drop): `ml_playbook/README.md`.
