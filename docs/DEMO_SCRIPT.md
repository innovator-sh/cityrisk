# Demo script (4 minutes, for C-DAC scientists)

<!-- docs/DEMO_SCRIPT.md is generated from docs/DEMO_SCRIPT.template.md by
`.venv/bin/python scripts/fill_demo_script.py`. Edit the template, never the generated file. Never
type a number into the template: add a placeholder and fill it in the script, so every number comes
from the API with its badge. -->

This is research.md §18 as a timed script. Each beat says what is on the screen, what to click and
what to say. Every number below was read from the API by `scripts/fill_demo_script.py` (seed
42 [ASSUMPTION], profile `demo`, scenario `baseline`). The badge in brackets is the one the API gives the
number: `FEED`, `MODEL`, `GRAPH`, `ASSUMPTION` or `SYNTHETIC`. If a number on screen differs from
this page, see "If something goes wrong" at the end.

PHE means person-hours of essential service lost within the cascade horizon, 24 h [ASSUMPTION]. The
dashboard writes large values with a k or M suffix; this page uses the same rounding, so the text
matches the screen.

## Before you start

- Browser on `http://localhost:8000/#/` (local compose), or on `https://dvd1906-cityrisk.hf.space` if local is down.
  Window at least 1360 px wide, so the left navigation shows its labels.
- Top bar: "Scenario: Baseline". The Model page settings are at their defaults ("Reset all to the
  defaults" if anything was changed in this browser).
- Top bar: "Sources" switched on, so every number shows its badge word.
- Tab 2: `http://localhost:8000/#/live`, "Water treatment plant" selected, not started.
- You know your HAI lead time from RUNBOOK step T-10 (seconds from "Start the replay" to the first
  labelled attack, reading 626 [MODEL]).

## Assets in the story

| Role | ID | Name on screen |
|---|---|---|
| Vendor VPN (entry point) | PWR-001 | Vendor Remote Access Gateway 1 |
| Engineering jump host | PWR-002 | Engineering Jump Host 1 |
| Water HMI (HAI replay target) | WTR-002 | Water HMI 1 |
| Pump station (attack simulation target) | WTR-009 | Water Pump Stn-2 |
| Hospitals on the pump's supply | | Hospital 01 (HLT-001), Hospital 04 (HLT-004), Hospital 06 (HLT-006) |
| CVSS decoy (mail server) | ITS-001 | Corporate Mail Server 1 |
| Power SCADA (MSU replay target, India fit) | PWR-003 | Power SCADA Server 1 |

## 0:00-0:30 Hook (story only)

- **Screen:** City map (`#/`), nothing selected.
- **Click:** nothing.
- **Say** (research.md §18):
  - "On 12 Oct 2020, Mumbai's grid failed around 10 am. Suburban trains were held from 10:05.
    Power returned in most areas within about 3 to 3.5 hours."
    ([tribuneindia](https://www.tribuneindia.com/news/nation/major-power-cut-across-mumbai-due-to-grid-failure-154650/amp),
    [deccanherald](https://www.deccanherald.com/amp/story/india%2Fmaharashtra-cm-orders-probe-into-power-outage-in-mumbai-900799.html))
  - "A cyber cause was alleged but never officially established. We use it only to show how one
    failure cascades."

## 0:30-0:50 Problem

- **Screen:** City map.
- **Click:** nothing.
- **Say:** "CVSS ranks bugs. It does not say which bug leaves a hospital without water."

## 0:50-1:20 City

- **Screen:** City map, "Risk" layer.
- **Click:**
  1. "Sources" in the top bar, if it is not on yet.
  2. Hover the small mark after "City risk" in the header: the badge detail appears.
  3. Optional: "Supply lines" in "Show on the map", then back to "Risk".
- **On screen:** City risk 17.9 M PHE [GRAPH], "likely 9.8 M [GRAPH] to 30.1 M [GRAPH]". Threat level
  Normal.
- **Say:** "This is a synthetic Mumbai: 90 [SYNTHETIC] assets across the six PS sectors, plus
  IT support. Every number carries a badge. FEED is a cached feed with its fetch date.
  MODEL is a trained model with its held-out score. GRAPH is computed by the engine, with the
  assumptions it used. ASSUMPTION is a setting you can change. SYNTHETIC is generated. City risk is
  17.9 M PHE [GRAPH]: the person-hours of essential service the city is expected to lose within
  24 h [ASSUMPTION] if a capable attacker campaigns against it, over 5,000 [ASSUMPTION] simulated campaigns."
- **If asked** for the sectors: Power 20, Water 16, Telecom 10, Health 12, Transport 12, Smart city and IoT 14, IT support 6 [SYNTHETIC].

## 1:20-2:00 Why is this asset high risk?

- **Screen:** City map, then the attack simulation in the right panel.
- **Click:**
  1. On the map, click **Vendor Remote Access Gateway 1** (PWR-001). It is also first under "Where the risk is".
     The card shows "Chance of compromise" 70% [GRAPH], "Risk removed if secured" 47.9% [GRAPH],
     "Fix within" 24 h [ASSUMPTION], and the brief.
  2. Click **Full details**. Overview tab: the brief, marked "Written from the engine's results".
     Flaws tab: CVE-2018-13379 (KEV since 2021-11-03), CVE-2022-42475 (KEV since 2022-12-13), CVE-2023-27997 (KEV since 2023-06-13), each "Listed as exploited". Press Esc.
  3. In the address bar open `#/?simulate=WTR-009`: the attack on Water Pump Stn-2.
     Step 1 "Break-in" draws the path: Vendor Remote Access Gateway 1 (PWR-001) → Engineering Jump Host 1 (PWR-002) → Water HMI 1 (WTR-002) → Water PLC 1 (WTR-004) → Water Pump Stn-2 (WTR-009).
     Step 2 "Outage spreads for 24 hours": "Hospitals affected" peaks at 3 [GRAPH]
     (Hospital 01 (HLT-001), Hospital 04 (HLT-004), Hospital 06 (HLT-006)). At the end: "Expected loss if this attack succeeds: 3.1 M person-hours [GRAPH]".
- **Say:** "The riskiest asset is not the one with the highest CVSS. It is the vendor VPN. It has
  flaws on the CISA exploited list, a shared vendor login, and a flat path into the control
  network. Securing it removes 47.9% [GRAPH] of city risk. Watch the attack: VPN, jump host, water
  HMI, PLC, pump station. The pump stops, and 3 [GRAPH] hospitals lose water within the
  day. The brief is written from the engine's numbers. A validator removes any number that is not in
  the engine's output."

## 2:00-2:40 What-if

- **Screen:** asset drawer for the mail server, then the simulation panel again.
- **Click:**
  1. Top bar "Search assets": type "Corporate Mail Server 1", press Enter. Flaws tab: CVE-2015-9280,
     CVSS 10.0 [FEED], the highest in the city.
  2. Fixes tab: click "Patch the flaw" (ITS-001:CVE-2015-9280, 4 h [ASSUMPTION] of work). The result
     line reads City risk 17.9 M PHE [GRAPH] → 17.9 M PHE [GRAPH], change −0.0% [GRAPH].
  3. Press Esc. In the simulation panel, step 3 "Defend", on the row
     "Engineering Jump Host 1 → Water HMI 1", click **Firewall** (the `segment` action on
     `PWR-002->WTR-002`). The result reads "City risk falls by 20.4% [GRAPH], from 17.9 M PHE [GRAPH]
     to 14.2 M PHE [GRAPH]".
- **Say:** "This mail server has the worst CVSS score in the city, 10.0 [FEED]. A CVSS-first team
  patches it first. City risk barely moves: it falls by 28.7 PHE [GRAPH], 0.0% [GRAPH]. Now one
  firewall, 6 h [ASSUMPTION] of work, on the link from the jump host to the water HMI. City risk
  falls by 20.4% [GRAPH]: 3.7 M PHE [GRAPH] less. Both runs use the same simulated attacks, so the
  difference comes from the fix, not from noise."
- **If asked:** the paired standard error of that drop is 176 k PHE [GRAPH]. Securing the mail server
  completely would remove 0.0% [GRAPH] of city risk.
- **Fallback** if step 3 is not on screen: Priorities, card "Try your own fixes". Action "Segment
  the link", Link "Engineering Jump Host 1 → Water HMI 1", Apply. Fixes add up in that card: click Reset
  between two fixes.

## 2:40-3:00 Plan

- **Screen:** Priorities (`#/priorities`).
- **Click:**
  1. Tab 2: click "Start the replay" at the moment your T-10 lead time says, then come back to tab 1.
  2. Left navigation: "Priorities". The first card compares two strategies.
- **On screen:** Today 17.9 M PHE [GRAPH]. Patching by CVSS score 10.5 M PHE [GRAPH]. CityRisk plan
  9.1 k PHE [GRAPH].
- **Say:** "Same team, same 40 h [ASSUMPTION] of work. Patching by CVSS starts with that mail server. It
  runs out of patchable flaws after 28 h [ASSUMPTION], because the rest are refused by the OT patching
  rule or have no vendor fix, and it leaves 10.5 M PHE [GRAPH] at risk. The CityRisk plan orders the work
  by risk removed per hour. It leaves 9.1 k PHE [GRAPH] after 35 h [ASSUMPTION]."

## 3:00-3:30 Threat level

- **Screen:** tab 2, Live detection (`#/live`), "Water treatment plant", replay running.
- **Click:** switch to tab 2. Point at the banner ("Abnormal readings at Water HMI 1"), the
  two charts, and "City now" in the left navigation. Hover a point on the score chart to show its
  MODEL badge.
- **On screen:** during the first labelled attack (from reading 626 [MODEL]), the threat
  level reaches Elevated. The MODEL badge: PR-AUC 0.22 on test4-5 [MODEL].
- **Say:** "This is recorded data from the HAI water-treatment testbed, streamed through our anomaly
  model. The model's evidence raises the chance that the water control screen, Water HMI 1,
  is compromised. The engine re-scores the whole city on every reading. During the labelled attack
  the city threat level goes to Elevated. The MODEL badge shows the model's score on held-out
  data: PR-AUC 0.22 on test4-5 [MODEL]."
- **Do not say** "the pump-station P rises": the HAI replay feeds the water HMI (WTR-002),
  not the pump (defects.md D-519).
- **If asked:**
  - The HAI replay alone reaches Elevated, not High. Before the first labelled attack, the
    level already shows Elevated on 94 [GRAPH] readings: the model also raises false alarms,
    including on the first readings of the file. Say so plainly.
  - For High, play the grid replay: "Power grid relay" (`#/live?source=msu&start=1`, MSU/ORNL data,
    model msu_rf, macro-F1 0.59 on held-out files data10, data4, data5 [MODEL]). It feeds Power SCADA Server 1 (PWR-003). The first
    labelled attack is reading 327 [MODEL] of file `data10`; the level first shows
    High at reading 362 [GRAPH].
  - Replay files: HAI `test4` (model hai_if), MSU `data10`.

## 3:30-3:50 India fit

- **Screen:** asset drawer for Power SCADA Server 1 (PWR-003), Compliance tab.
- **Click:** top bar "Search assets": type "Power SCADA Server 1", Enter. Compliance tab.
- **On screen:** "Report to CERT-In within 6 h [ASSUMPTION]", the pre-filled incident report, and
  "Guidance that applies": CERT-In Smart City §9.4; CERT-In Smart City §18; CERT-In Smart City §6.1; CERT-In Smart City §4.4; CERT-In Smart City §5; CEA Regulations 2026; ACSC OT Principles 2024; CERT-In Smart City §8.5; CERT-In Smart City §16; CISA OT Asset Inventory 2025; CERT-In Smart City §17; CERT-In Smart City §15.
- **Say** (points from research.md §18):
  - "It maps to the CERT-In Smart City Guidelines, §4.4, §6.1, §9.4 and §15–18."
  - "The CEA Cyber Security in Power Sector Regulations, 2026 set a 6-hour incident clock. They
    are in force from 1 Apr 2027."
    ([powerpeakdigest](https://powerpeakdigest.com/cea-notifies-cyber-security-power-sector-rules/))
  - "It runs offline, it is Apache-2.0, and every data source is an adapter."
  - "A proposal: C-DAC's SCADA testbed and OT asset tool could feed it through an adapter."
    ([cdac](https://www.cdac.in/index.aspx?id=cyber_security))

## 3:50-4:00 Limits

- **Screen:** Model page (`#/model`), or the limitations slide (`docs/LIMITATIONS.md`).
- **Say:** "The limits: the city is synthetic, the probabilities are relative and conditional on a
  campaign, and every assumption is on screen and editable."

## Two-minute cut (research.md §21)

1. 0:00 Hook: the Mumbai sentence and its caveat only.
2. 0:15 Why: click Vendor Remote Access Gateway 1, read the card, then open `#/?simulate=WTR-009`. Skip the
   drawer.
3. 0:50 What-if: the mail server patch from the drawer's Fixes tab, then Firewall on
   "Engineering Jump Host 1 → Water HMI 1".
4. 1:30 Plan: the strategies card on Priorities.
5. 1:50 Limits.

## Do NOT say (research.md §18, verbatim)

- "China caused the blackout."
- "Calibrated forecasts."
- "Trained on Indian grid data."
- Any 18 h/24 h restoration figure.
- That Operation Sindoor attacks hit OT. ADGP Yadav said many of the 150 successful breaches
  targeted government and municipal websites (e.g., the Kulgaon Badlapur Municipal Council website
  was defaced).

Also avoid: "the pump-station P rises" (D-519), and "real-time at state or national scale" or any
speed claim without its hardware line (`docs/PERFORMANCE.md`).

## If something goes wrong

- **A number differs from this page.** Check "Scenario: Baseline" and the Model page settings
  ("Reset all to the defaults"), then reload. Settings changes stay with the browser's session
  cookie until reset.
- **Step 3 "Defend" is gone.** Open `#/?simulate=WTR-009` again and let the outage finish, or
  use the "Try your own fixes" fallback above.
- **"A replay is already running on ..."** Stop it in the other tab, or reload that tab.
- **The shared link is slow.** A sleeping Space needs a cold start. Switch to local compose.
- **Everything is down.** Play `docs/demo.mp4`.

## Numbers in this script

Every placeholder the script filled, with the value before rounding and the full badge.

| Key | What | Shown as | Exact value | Badge | Badge detail | From |
|---|---|---|---|---|---|---|
| `seed` | seed | 42 | 42 | ASSUMPTION | seed | `GET /api/assumptions` |
| `mc_trials` | Monte Carlo trials | 5,000 | 5,000 | ASSUMPTION | mc_trials | `GET /api/assumptions` |
| `horizon` | cascade horizon | 24 h | 24 | ASSUMPTION | horizon_hours | `GET /api/assumptions` |
| `city_risk` | city risk | 17.9 M PHE | 17,874,513.456792 | GRAPH | engine; assumptions: cascade_step_hours, econ_weight, edr_factor, entry_weight, horizon_hours, icu_weight, kev_floor, life_safety_multiplier, max_hops, mc_trials, mfa_factor, monitored_factor, seed, seg_base, weakness_floor | `GET /api/city` |
| `band_p10` | city risk P10 | 9.8 M | 9,753,652.12544 | GRAPH | 40 outer draws: p_local, f ~ Beta(mean, 20), tolerance x U(0.7, 1.3); 1000 inner trials each; P10/P50/P90 | `GET /api/city` |
| `band_p90` | city risk P90 | 30.1 M | 30,097,000.486891 | GRAPH | 40 outer draws: p_local, f ~ Beta(mean, 20), tolerance x U(0.7, 1.3); 1000 inner trials each; P10/P50/P90 | `GET /api/city` |
| `asset_count` | assets | 90 | 90 | SYNTHETIC | generated city (X-Data-Provenance: synthetic) | `GET /api/city` |
| `sector.power` | Power assets | 20 | 20 | SYNTHETIC | generated city (X-Data-Provenance: synthetic) | `GET /api/city` |
| `sector.water` | Water assets | 16 | 16 | SYNTHETIC | generated city (X-Data-Provenance: synthetic) | `GET /api/city` |
| `sector.telecom` | Telecom assets | 10 | 10 | SYNTHETIC | generated city (X-Data-Provenance: synthetic) | `GET /api/city` |
| `sector.health` | Health assets | 12 | 12 | SYNTHETIC | generated city (X-Data-Provenance: synthetic) | `GET /api/city` |
| `sector.transport` | Transport assets | 12 | 12 | SYNTHETIC | generated city (X-Data-Provenance: synthetic) | `GET /api/city` |
| `sector.iccc_iot` | Smart city and IoT assets | 14 | 14 | SYNTHETIC | generated city (X-Data-Provenance: synthetic) | `GET /api/city` |
| `sector.it_support` | IT support assets | 6 | 6 | SYNTHETIC | generated city (X-Data-Provenance: synthetic) | `GET /api/city` |
| `vpn_p` | VPN chance of compromise | 70% | 0.696 | GRAPH | engine; assumptions: edr_factor, entry_weight, kev_floor, max_hops, mc_trials, mfa_factor, monitored_factor, seed, seg_base, weakness_floor | `GET /api/assets/PWR-001` |
| `vpn_share` | VPN share of risk removed if secured | 47.9% | 47.94056 | GRAPH | 100 x G / city risk; cascade_step_hours, econ_weight, edr_factor, entry_weight, horizon_hours, icu_weight, kev_floor, life_safety_multiplier, max_hops, mc_trials, mfa_factor, monitored_factor, seed, seg_base, weakness_floor | `GET /api/assets/PWR-001` |
| `vpn_urgency` | VPN fix-within band | 24 h | 24h | ASSUMPTION | urgency_bands | `GET /api/explain/PWR-001` |
| `hospitals_peak` | hospitals out of service at the peak | 3 | 3 | GRAPH | health assets down at the peak step of the 24 h cascade (GET /api/cascade/WTR-009) | `GET /api/cascade/WTR-009` |
| `pump_impact` | expected loss if the pump attack succeeds | 3.1 M person-hours | 3,144,496 | GRAPH | engine; assumptions: cascade_step_hours, econ_weight, horizon_hours, icu_weight, life_safety_multiplier | `GET /api/cascade/WTR-009` |
| `decoy_cvss` | decoy CVSS | 10.0 | 10 | FEED | nvd fetched 2026-10-31; NVD | `GET /api/assets/ITS-001` |
| `decoy_share` | decoy share of risk removed if secured | 0.0% | 0.000161 | GRAPH | 100 x G / city risk; cascade_step_hours, econ_weight, edr_factor, entry_weight, horizon_hours, icu_weight, kev_floor, life_safety_multiplier, max_hops, mc_trials, mfa_factor, monitored_factor, seed, seg_base, weakness_floor | `GET /api/assets/ITS-001` |
| `patch_effort` | effort of patch_cve | 4 h | 4 | ASSUMPTION | config/actions.json: patch_cve.effort_hours | `GET /api/actions` |
| `segment_effort` | effort of segment | 6 h | 6 | ASSUMPTION | config/actions.json: segment.effort_hours | `GET /api/actions` |
| `decoy_delta` | risk removed by the decoy patch | 28.7 PHE | -28.7448 | GRAPH | after - before, common random numbers | `POST /api/whatif` |
| `decoy_pct` | decoy patch, change | 0.0% | -0.000161 | GRAPH | 100 x delta / before | `POST /api/whatif` |
| `decoy_after` | city risk after the decoy patch | 17.9 M PHE | 17,874,484.711992 | GRAPH | city risk after actions (common random numbers); cascade_step_hours, econ_weight, edr_factor, entry_weight, horizon_hours, icu_weight, kev_floor, life_safety_multiplier, max_hops, mc_trials, mfa_factor, monitored_factor, seed, seg_base, weakness_floor | `POST /api/whatif` |
| `segment_delta` | risk removed by the segment | 3.7 M PHE | -3,650,657.762 | GRAPH | after - before, common random numbers | `POST /api/whatif` |
| `segment_pct` | segment, change | 20.4% | -20.423816 | GRAPH | 100 x delta / before | `POST /api/whatif` |
| `segment_after` | city risk after the segment | 14.2 M PHE | 14,223,855.694792 | GRAPH | city risk after actions (common random numbers); cascade_step_hours, econ_weight, edr_factor, entry_weight, horizon_hours, icu_weight, kev_floor, life_safety_multiplier, max_hops, mc_trials, mfa_factor, monitored_factor, seed, seg_base, weakness_floor | `POST /api/whatif` |
| `segment_se` | paired standard error of the segment delta | 176 k PHE | 175,580.103879 | GRAPH | paired standard error over trials | `POST /api/whatif` |
| `budget` | planner budget | 40 h | 40 | ASSUMPTION | planner.budget_hours | `POST /api/plan` |
| `plan_before` | city risk before any work | 17.9 M PHE | 17,874,513.456792 | GRAPH | engine; assumptions: cascade_step_hours, econ_weight, edr_factor, entry_weight, horizon_hours, icu_weight, kev_floor, life_safety_multiplier, max_hops, mc_trials, mfa_factor, monitored_factor, seed, seg_base, weakness_floor | `POST /api/plan` |
| `ours_left` | risk left after the CityRisk plan | 9.1 k PHE | 9,102.4796 | GRAPH | engine; assumptions: cascade_step_hours, econ_weight, edr_factor, entry_weight, horizon_hours, icu_weight, kev_floor, life_safety_multiplier, max_hops, mc_trials, mfa_factor, monitored_factor, seed, seg_base, weakness_floor | `POST /api/plan` |
| `ours_hours` | hours the CityRisk plan uses | 35 h | 35 | ASSUMPTION | config/actions.json: sum of effort_hours | `POST /api/plan` |
| `base_left` | risk left after patching by CVSS | 10.5 M PHE | 10,481,066.806232 | GRAPH | engine; assumptions: cascade_step_hours, econ_weight, edr_factor, entry_weight, horizon_hours, icu_weight, kev_floor, life_safety_multiplier, max_hops, mc_trials, mfa_factor, monitored_factor, seed, seg_base, weakness_floor | `POST /api/plan` |
| `base_hours` | hours patching by CVSS uses | 28 h | 28 | ASSUMPTION | config/actions.json: sum of effort_hours | `POST /api/plan` |
| `hai_metric` | hai_if held-out PR-AUC | PR-AUC 0.22 on test4-5 | 0.217184 | MODEL | hai_if: PR-AUC 0.217184 on test4-5 | `GET /api/model-card` |
| `msu_metric` | msu_rf held-out macro-F1 | macro-F1 0.59 on held-out files data10, data4, data5 | 0.594942 | MODEL | msu_rf: macro-F1 0.594942 on held-out files data10, data4, data5 | `GET /api/model-card` |
| `hai_first_attack` | first labelled HAI attack, reading | 626 | 626 | MODEL | position in the test4 replay of the first reading labelled attack; score badge: hai_if: PR-AUC 0.217184 on test4-5 | `GET /api/timeline` |
| `hai_pre_alarms` | readings before the attack at Elevated | 94 | 94 | GRAPH | readings before the first labelled attack whose threat level is not baseline (city risk / baseline against threat_level_ratios) | `GET /api/timeline` |
| `msu_first_attack` | first labelled MSU attack, reading | 327 | 327 | MODEL | position in the data10 replay of the first reading labelled attack; score badge: msu_rf: macro-F1 0.594942 on held-out files data10, data4, data5 | `GET /api/timeline` |
| `msu_first_high` | first reading at High | 362 | 362 | GRAPH | position in the data10 replay of the first attack-labelled reading at threat level high (city risk / baseline against threat_level_ratios) | `GET /api/timeline` |
| `report_hours` | CERT-In reporting window | 6 h | 6 | ASSUMPTION | config/controls.json: topics.incident_draft.reporting_window_hours | `GET /api/report/incident-draft/PWR-003` |
