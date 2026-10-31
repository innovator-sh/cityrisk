# Phase 7 — Explainer (template first, LLM behind a flag) and compliance chips

**Goal:** a per-asset plain-English "why" and "fix" that is correct by construction: a Jinja2 template renders from engine JSON and is always available; an optional LLM adds prose behind an env flag and a validator strips any sentence containing a number not present in the input. Compliance references come only from `config/controls.json`.

**Owner:** F (with B for the routes). **Budget:** 2 hours. **Spec:** §15, §12.2, §13 (`/explain`, `/compliance`, `/report/incident-draft`), §0.2 ("an LLM never produces numbers").

## Prerequisites
- P4 DONE (`/assets/{id}` returns `LikelihoodTrace`, paths, `G`, actions with Δ). P5 DONE for the "best action and Δ" field; if P5 is late, use the top what-if from P4's actions list.

## Scope
**In:** `engine/explain.py` (facts bundle); `llm/templates/brief.j2, render.py, validator.py, provider.py, compliance.py`; routes `/explain/{id}`, `/compliance/{id}`, `/report/incident-draft/{id}`; tests. Split (D-030): research.md §1 and §5 put explain in `engine/`, while this guide originally put the facts in `llm/`. Pure fact extraction from engine results goes in `engine/explain.py`; text rendering, validation and the optional LLM stay in `llm/`. The route calls `engine.explain.build_facts` and then `llm.render`, so `engine/` still imports nothing from `llm/`.
**Out:** RAG over PDFs (decision §2 row 20: compliance uses `controls.json`, not RAG). Runtime LLM by default (off).

## Steps

### P7-1 Facts bundle (`engine/explain.py`)
`build_facts(asset_id, state, results) → dict` containing **only** numbers already in API responses: `P` (p50, band if cached), `G`, rank, top path (hops, ATT&CK IDs), KEV CVEs (ids, kev dates), weaknesses, cascade victims (counts by sector, hospitals under their tolerance), best action and its Δ (from plan or what-if), confidence, urgency, badges. Also a `numbers: set[str]` of every numeric value rendered in the canonical formats the template uses (e.g. `0.43`, `43%`, `107.4`, `75.6`, `70.4%`). The validator uses this set.

### P7-2 Template (`llm/templates/brief.j2`) — always available
≤ 200 words. Sections: `summary` (one sentence with P, G rank, urgency), `why[]` (3–5 bullets: exposure/weakness, KEV CVE with date, path to OT with hops, cascade victims, confidence), `fix` (best action, Δ city risk, effort hours; if an OT refusal exists, name the compensating alternative). Every number in the template is a Jinja variable formatted with the same filters that built `numbers` (`|pct`, `|f1`). Output JSON `{summary, why, fix, grounding: {stripped: 0, template_used: true}}`.

### P7-3 Validator (`llm/validator.py`, §15)
`validate(text_or_json, numbers, ids) → (cleaned, stripped_count)`. First, **mask identifiers** before extracting numbers, because the digits inside them are not quantities (D-031). The patterns: CVE IDs `CVE-\d{4}-\d{4,}`, ATT&CK IDs `T\d{4}(\.\d{3})?`, asset IDs `[A-Z]{2,4}-\d{3,4}`, section refs `§\d+(\.\d+)*`, advisory IDs `ICSA-\d{2}-\d{3}-\d{2}`, `AA\d{2}-\d{3}A`, ISO dates, and percentile labels `P10|P50|P90`. Without masking, a true sentence naming `CVE-2023-6448` or `T0883` would be stripped. Each masked identifier must appear in `ids` (the facts bundle's ID set); a sentence with an unknown identifier is dropped. Then apply regex `\d[\d,]*\.?\d*%?` to what remains of each sentence; a sentence containing any number not in `numbers` is dropped. If `stripped_count > 1`, return the template output instead and set `template_used: true`. Unit test: inject a fake `"12,000 beds"` sentence → it is stripped; inject a true `"P 0.43"` → kept; a true sentence citing the asset's KEV CVE ID and an ATT&CK ID → kept; a sentence citing a CVE ID absent from the facts → stripped.

### P7-4 Optional LLM (`llm/provider.py`)
- Enabled only if `CITYRISK_LLM=1` and an API key env var is set; otherwise `provider.generate` raises `Disabled` and the route falls through to the template. A Claude Pro/Max subscription is not an API key (§15); budget a key separately or ship template-only.
- Prompt: system = "Use only facts in CONTEXT. Every number you write must appear verbatim in CONTEXT. Output JSON `{summary, why[], fix}` ≤ 200 words. Temperature 0." User = `facts` JSON. JSON mode on.
- Output → `validate()` → if `template_used` becomes true, log it. The `Explain` tab shows `grounded ✓ (n stripped)` or `template`.
- Sovereign option: `CITYRISK_LLM_BASE_URL` pointing at a local OpenAI-compatible server; no behaviour change.

### P7-5 Compliance (`llm/compliance.py`)
`refs_for(asset_id, actions) → [{action, refs: [...]}]` from `config/controls.json` only (`actions` section; vendor and inventory refs from `topics`, D-004). A ref with `verified: false` is returned with `tag: "UNVERIFIED"`. Power-sector assets add the CEA Regulations 2026 entry from `topics.incident_draft` (6 h / 24 h reporting; OT isolation). `tests/test_controls_refs_whitelisted.py` (from P0) covers the data; add `test_compliance_only_from_config` asserting no string in the response is absent from `controls.json`.

### P7-6 Incident draft (`/report/incident-draft/{id}`)
Returns the CERT-In/CSIRT-Power report fields pre-filled from `facts` (asset, sector, suspected vector from the top path, affected services from the cascade, first-observed from the timeline if any) and a `clock: {reporting_window_hours: 6, elapsed: null}`. Footer string: "Not legal advice." The field list and the 6-hour figure come from `controls.json` `topics.incident_draft` (`fields`, `reporting_window_hours`), not from code.

### P7-7 Routes
`GET /api/explain/{id}` → template or validated LLM JSON; `GET /api/compliance/{id}`; `GET /api/report/incident-draft/{id}`. Add to the P4 app; extend `make smoke`.

## Tests
- `test_explain_numbers_grounded`: every number in `/explain/{id}` output ∈ `facts.numbers` for the narrative asset and for the decoy.
- `test_explain_template_when_llm_off`: with the flag unset, `template_used == true` and `stripped == 0`.
- `test_fake_number_stripped` (unit).
- `test_compliance_only_from_config`.
- `test_incident_draft_fields_from_config`.

## Acceptance
- Works with `CITYRISK_LLM` unset (default). With it set and a key present, output is validated and the badge shows the stripped count.
- `make smoke` green with the three new routes.
- The `Explain` tab in P6 renders both the template and the LLM variant without code changes.

## Handoff → P8
Record: whether the demo will run LLM-on or template-only (decision §21 default: off); the env vars; any `UNVERIFIED` refs still present in `controls.json`. Update `defects.md`.
