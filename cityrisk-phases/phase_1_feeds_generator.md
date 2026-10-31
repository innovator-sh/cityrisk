# Phase 1 — Feed cache and synthetic city generator

**Goal:** real, cached threat-intel for ~40 real CVEs, and a deterministic 90-asset synthetic Mumbai that validates against the P0 schemas and contains the two seeded narratives the demo depends on.

**Owner:** B (the CVE list is ours; the external ML collaborator only consumes it, D-001). **Budget:** 3 hours. **Spec:** §6.6, §7, §12.1, errata E8, E14, E15.

## Prerequisites
- `docs/PHASE_STATUS.md` shows P0 DONE. `schemas/` and `config/` exist and `make test` is green.
- Internet available for the one-time `make feeds` run (`CITYRISK_ALLOW_NET=1`). Everything after that is offline.

## Scope
**In:** `feeds/` fetchers + manifest; `generator/` producing all five entity files + `scenarios.yaml` overrides; `data/geo/` synthetic coordinates; validation; tests.
**Out:** any probability computation (P2); NVD backlog handling beyond "fall back to CNA CVSS" (§7).

## Part A — Feeds (`feeds/`)

### P1-A1 Manifest first
`feeds/manifest.py`: `write_entry(name, url, path, record_count, model_version=None)` computes sha256 and `fetched_at` (UTC ISO) and upserts `data/feeds/manifest.json`. `read_manifest()` returns it. Every `FEED` badge in later phases reads `name` and `fetched_at` from here and nowhere else.

### P1-A2 KEV
`feeds/fetch_kev.py`: GET `https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json` → `data/feeds/kev.json`. Validate presence of `vulnerabilities[].cveID, dateAdded, knownRansomwareCampaignUse`. Record `count` in the manifest. Do not hard-code the catalogue size; read it.

### P1-A3 EPSS
`feeds/fetch_epss.py`: batch the CVE list in groups of 100 against `https://api.first.org/data/v1/epss?cve=...` (no auth; §7). Store per CVE `epss, percentile, date` and the model version string reported by the API (expect `v5`; store whatever it says) → `data/feeds/epss.json`. Missing CVE → `null` (P2 falls back to `MODEL` or `KEV_FLOOR`).

### P1-A4 NVD (CVSS vectors)
`feeds/fetch_nvd.py`: `https://services.nvd.nist.gov/rest/json/cves/2.0?cveId=...`, 5 req/30 s without key, 50 with `apiKey` header from `.env` (§7). Store `cvss_base, cvss_vector, cvss_source="NVD"`. If NVD has no metrics for a CVE, leave `cvss_source` empty; the generator will fill from a hand-maintained `data/feeds/cna_cvss.json` with `cvss_source="CNA"` and a URL per entry.

### P1-A5 ATT&CK for ICS
`feeds/fetch_attack_ics.py`: download MITRE `attack-stix-data` `ics-attack` bundle; extract `{technique_id, name, url}` → `data/feeds/attack_ics.json`. P2 asserts every tag it uses exists here (§10.3).

### P1-A6 CVE list (`feeds/cve_list.yaml`)
About 40 real CVEs across the vendor families in §6.6 (Siemens, Rockwell, Schneider, Unitronics, Fortinet, Palo Alto, Ivanti, Citrix). Each entry: `cve_id, intended_asset_type, note`. **Must include `CVE-2023-6448`** (Unitronics, default admin password; CVSS 9.8; KEV 2023-12-11; ICSA-23-348-15) and **one CVSS 10.0 CVE for the decoy mail server with no OT path**. Choose IDs by looking them up in the fetched KEV/NVD data, not from memory; `tests/test_feeds.py` asserts every listed CVE exists in `kev.json` or `nvd.json`. When the list is final, send `feeds/cve_list.yaml` to the ML collaborator; they return `models/cve_model_predictions.json` for exactly these IDs (P3 delivery contract).

`feeds/fetch_all.py` runs A2–A5 and writes the manifest. `make feeds` calls it.

## Part B — Generator (`generator/`)

### P1-B1 Sector builders (`generator/sectors.py`)
One function per sector returning assets with the §6.6 `demo` counts (power 20, water 16, telecom 10, health 12, transport 12, iccc_iot 14, it_support 6 = 90). Counts for every profile are read from `profiles.yaml` `sector_counts`, never computed in code (D-005). Each builder is seeded from the profile's `rng`. Asset types per sector:
- power: scada_server, hmi, rtu, substation (×≥8), vendor vpn_gateway, jump_host, historian
- water: scada_server, hmi, plc (Unitronics, S7), pump_station (×≥4), treatment_plant
- telecom: core_exchange, tower_cluster (each with battery `tolerance_hours` 4–8)
- health: hospital (`icu_beds`, `life_safety=3`); some dual-fed with 24 h diesel, others single-fed with 4–12 h diesel (§6.6)
- transport: traction_substation, signal_controller, signalling_server
- iccc_iot: iccc_server, cctv_vms, traffic_controller, smart_meter_headend
- it_support: mail_server (the CVSS-10 decoy, `exposure_class=internet`, zero network edges into OT), ad_server, file_server

`finance` sector exists in the enum but is **off** in `demo` (§2 row 2).

### P1-B2 Weaknesses from CERT-In §2.3 (E8 wording)
Apply `remote_access_unrestricted` to a subset of iccc_iot/corp assets and `snmp_misconfig` to a subset of IoT/telecom assets; `default_creds` on the Unitronics PLC; `shared_vendor_creds` on the vendor VPN. Comment each with the §2.3 phrase: "allowing remote connections to unauthorized computers" and "SNMP misconfiguration".

### P1-B3 Graphs
- `dependencies.csv`: power → everything with battery/diesel tolerances; telecom → hospitals, ICCC, signalling; water pump stations → hospitals (dep_type water). Redundancy groups: dual-fed hospitals have two power providers in one group.
- `network_edges.csv`: zone-respecting edges. Rule: `crosses_zone=true` edges default to `firewalled`; the seeded narrative edges are `flat`. Internet → dmz only via vpn_gateway and mail_server. Mail server has no edge into `ot_*`.

### P1-B4 Seeded narratives (`generator/narrative.py`) — the demo depends on these exactly
- Path 1: vendor `vpn_gateway` (shared_vendor_creds, a KEV CVE) → `jump_host` (flat) → water SCADA `hmi` → Unitronics `plc` (CVE-2023-6448, default_creds) → `pump_station` → 3 single-fed hospitals.
- Path 2: same `vpn_gateway` → power `scada_server` → ≥ 6 substations → telecom exchanges + traffic signals.
`narrative.py` asserts these paths exist after generation and names the asset IDs in `data/city/narrative.json` so the UI and demo script can reference them.

### P1-B5 Coordinates (`data/geo/`)
Synthetic points inside a Mumbai-like bounding box (lat 18.90–19.30, lon 72.78–72.98), clustered by sector. If OSM is used for realism, points are renamed and jittered ≥ 300 m and the OSM attribution string is written to `data/geo/ATTRIBUTION.txt`. Default: no OSM.

### P1-B6 Vulnerability join
For each asset, pick CVEs from `cve_list.yaml` matching `intended_asset_type`; fill `epss*`, `in_kev*`, `cvss*` from the caches; set `p_source` = `KEV_FLOOR` if in KEV, else `EPSS` if present, else `MODEL`; `WEAKNESS_FLOOR` is set by the engine, not here. Assert each `cve_id` exists in cache (fail otherwise).

### P1-B7 Scenarios (`config/scenarios.yaml`)
Fill the three scenario overrides: `vendor_compromise` (vpn_gateway exposure → internet, shared creds on), `iot_botnet` (snmp_misconfig + remote_access_unrestricted on all cctv/traffic nodes), `insider_sldc` (jump_host → power scada edge becomes flat, mfa false). `build_city.py --scenario <name>` applies them after base generation.

### P1-B8 `generator/build_city.py`
`--profile demo|city|state --scenario <name> --out data/city/<scenario>/` (default scenario `baseline` = no overrides, D-012). Writes `assets.json, dependencies.csv, network_edges.csv, vulnerabilities.csv, vendors.csv, narrative.json, build_meta.json` (seed, profile, scenario, schema version, `git rev-parse HEAD` plus a `dirty` flag). Validates every record against `schemas/` and aborts on the first violation. Each asset's `provenance` map marks every field `SYNTHETIC` except CVE-derived fields (`FEED`).

Byte-identical output rules (D-013): no timestamps or wall-clock values in any generated file, including `build_meta.json`; JSON written with `sort_keys=True`, `indent=2`, a trailing newline and LF endings; floats rounded to a fixed number of decimals before writing; CSV rows sorted by their key columns. Dict and set iteration order must never decide output order.

## Tests (`tests/test_feeds.py`, `tests/test_generator.py`)
- Every CVE in `cve_list.yaml` exists in cache; `CVE-2023-6448` present with `in_kev=true`.
- Manifest has entries for kev, epss, nvd, attack_ics with sha256 and fetched_at.
- `demo` produces exactly 90 assets with the exact sector counts; `finance` count is 0.
- Both narrative paths exist as network-edge paths and dependency chains.
- The decoy mail server has `cvss_base == 10.0` and no path into any `ot_*` zone.
- Two runs with the same seed produce byte-identical outputs (`sha256` of each file).
- `city` profile generates 600 assets with the `profiles.yaml` sector counts in < 10 s (no narrative assertion required there).

## Acceptance
- `CITYRISK_ALLOW_NET=1 make feeds` populates `data/feeds/` and the manifest; a second run with net disabled succeeds from cache.
- `make seed` (offline) produces `data/city/baseline/` in < 3 s for `demo`; `make seed SCENARIO=<name>` produces each of the three scenario directories; `make test` green.
- `git diff --stat` after two consecutive `make seed` runs is empty.

## Handoff → P2
Record in `docs/PHASE_STATUS.md`: the narrative asset IDs, the decoy's `asset_id`, the KEV CVE on the vendor VPN, the exact number of network edges and dependency edges in `demo` (P2 uses them for the runtime budget §10.10), and the date `feeds/cve_list.yaml` was sent to the ML collaborator. Update `defects.md`.
