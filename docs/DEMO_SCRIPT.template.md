# Demo script (4 minutes, for C-DAC scientists)

<!-- docs/DEMO_SCRIPT.md is generated from docs/DEMO_SCRIPT.template.md by
`.venv/bin/python scripts/fill_demo_script.py`. Edit the template, never the generated file. Never
type a number into the template: add a placeholder and fill it in the script, so every number comes
from the API with its badge. -->

This is research.md §18 as a timed script. Each beat says what is on the screen, what to click and
what to say. Every number below was read from the API by `scripts/fill_demo_script.py` (seed
{{seed}}, profile `demo`, scenario `baseline`). The badge in brackets is the one the API gives the
number: `FEED`, `MODEL`, `GRAPH`, `ASSUMPTION` or `SYNTHETIC`. If a number on screen differs from
this page, see "If something goes wrong" at the end.

PHE means person-hours of essential service lost within the cascade horizon, {{horizon}}. The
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
  labelled attack, reading {{hai_first_attack}}).

## Assets in the story

| Role | ID | Name on screen |
|---|---|---|
| Vendor VPN (entry point) | {{vpn_id}} | {{vpn_name}} |
| Engineering jump host | {{jump_id}} | {{jump_name}} |
| Water HMI (HAI replay target) | {{hmi_id}} | {{hmi_name}} |
| Pump station (attack simulation target) | {{pump_id}} | {{pump_name}} |
| Hospitals on the pump's supply | | {{hospital_names}} |
| CVSS decoy (mail server) | {{decoy_id}} | {{decoy_name}} |
| Power SCADA (MSU replay target, India fit) | {{scada_id}} | {{scada_name}} |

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
- **On screen:** City risk {{city_risk}}, "likely {{band_p10}} to {{band_p90}}". Threat level
  Normal.
- **Say:** "This is a synthetic Mumbai: {{asset_count}} assets across the six PS sectors, plus
  {{support_sectors}}. Every number carries a badge. FEED is a cached feed with its fetch date.
  MODEL is a trained model with its held-out score. GRAPH is computed by the engine, with the
  assumptions it used. ASSUMPTION is a setting you can change. SYNTHETIC is generated. City risk is
  {{city_risk}}: the person-hours of essential service the city is expected to lose within
  {{horizon}} if a capable attacker campaigns against it, over {{mc_trials}} simulated campaigns."
- **If asked** for the sectors: {{sector_counts}}.

## 1:20-2:00 Why is this asset high risk?

- **Screen:** City map, then the attack simulation in the right panel.
- **Click:**
  1. On the map, click **{{vpn_name}}** ({{vpn_id}}). It is also first under "Where the risk is".
     The card shows "Chance of compromise" {{vpn_p}}, "Risk removed if secured" {{vpn_share}},
     "Fix within" {{vpn_urgency}}, and the brief.
  2. Click **Full details**. Overview tab: the brief, marked "Written from the engine's results".
     Flaws tab: {{vpn_kev}}, each "Listed as exploited". Press Esc.
  3. In the address bar open `#/?simulate={{pump_id}}`: the attack on {{pump_name}}.
     Step 1 "Break-in" draws the path: {{path_chain}}.
     Step 2 "Outage spreads for 24 hours": "Hospitals affected" peaks at {{hospitals_peak}}
     ({{hospital_names}}). At the end: "Expected loss if this attack succeeds: {{pump_impact}}".
- **Say:** "The riskiest asset is not the one with the highest CVSS. It is the vendor VPN. It has
  flaws on the CISA exploited list, a shared vendor login, and a flat path into the control
  network. Securing it removes {{vpn_share}} of city risk. Watch the attack: VPN, jump host, water
  HMI, PLC, pump station. The pump stops, and {{hospitals_peak}} hospitals lose water within the
  day. The brief is written from the engine's numbers. A validator removes any number that is not in
  the engine's output."

## 2:00-2:40 What-if

- **Screen:** asset drawer for the mail server, then the simulation panel again.
- **Click:**
  1. Top bar "Search assets": type "{{decoy_name}}", press Enter. Flaws tab: {{decoy_cve}},
     CVSS {{decoy_cvss}}, the highest in the city.
  2. Fixes tab: click "Patch the flaw" ({{decoy_target}}, {{patch_effort}} of work). The result
     line reads City risk {{city_risk}} → {{decoy_after}}, change −{{decoy_pct}}.
  3. Press Esc. In the simulation panel, step 3 "Defend", on the row
     "{{jump_name}} → {{hmi_name}}", click **Firewall** (the `segment` action on
     `{{segment_target}}`). The result reads "City risk falls by {{segment_pct}}, from {{city_risk}}
     to {{segment_after}}".
- **Say:** "This mail server has the worst CVSS score in the city, {{decoy_cvss}}. A CVSS-first team
  patches it first. City risk barely moves: it falls by {{decoy_delta}}, {{decoy_pct}}. Now one
  firewall, {{segment_effort}} of work, on the link from the jump host to the water HMI. City risk
  falls by {{segment_pct}}: {{segment_delta}} less. Both runs use the same simulated attacks, so the
  difference comes from the fix, not from noise."
- **If asked:** the paired standard error of that drop is {{segment_se}}. Securing the mail server
  completely would remove {{decoy_share}} of city risk.
- **Fallback** if step 3 is not on screen: Priorities, card "Try your own fixes". Action "Segment
  the link", Link "{{jump_name}} → {{hmi_name}}", Apply. Fixes add up in that card: click Reset
  between two fixes.

## 2:40-3:00 Plan

- **Screen:** Priorities (`#/priorities`).
- **Click:**
  1. Tab 2: click "Start the replay" at the moment your T-10 lead time says, then come back to tab 1.
  2. Left navigation: "Priorities". The first card compares two strategies.
- **On screen:** Today {{plan_before}}. Patching by CVSS score {{base_left}}. CityRisk plan
  {{ours_left}}.
- **Say:** "Same team, same {{budget}} of work. Patching by CVSS starts with that mail server. It
  runs out of patchable flaws after {{base_hours}}, because the rest are refused by the OT patching
  rule or have no vendor fix, and it leaves {{base_left}} at risk. The CityRisk plan orders the work
  by risk removed per hour. It leaves {{ours_left}} after {{ours_hours}}."

## 3:00-3:30 Threat level

- **Screen:** tab 2, Live detection (`#/live`), "Water treatment plant", replay running.
- **Click:** switch to tab 2. Point at the banner ("Abnormal readings at {{hai_target_name}}"), the
  two charts, and "City now" in the left navigation. Hover a point on the score chart to show its
  MODEL badge.
- **On screen:** during the first labelled attack (from reading {{hai_first_attack}}), the threat
  level reaches {{hai_peak}}. The MODEL badge: {{hai_metric}}.
- **Say:** "This is recorded data from the HAI water-treatment testbed, streamed through our anomaly
  model. The model's evidence raises the chance that the water control screen, {{hai_target_name}},
  is compromised. The engine re-scores the whole city on every reading. During the labelled attack
  the city threat level goes to {{hai_peak}}. The MODEL badge shows the model's score on held-out
  data: {{hai_metric}}."
- **Do not say** "the pump-station P rises": the HAI replay feeds the water HMI ({{hai_target}}),
  not the pump (defects.md D-519).
- **If asked:**
  - The HAI replay alone reaches {{hai_peak}}, not High. Before the first labelled attack, the
    level already shows Elevated on {{hai_pre_alarms}} readings: the model also raises false alarms,
    including on the first readings of the file. Say so plainly.
  - For High, play the grid replay: "Power grid relay" (`#/live?source=msu&start=1`, MSU/ORNL data,
    model {{msu_model}}, {{msu_metric}}). It feeds {{msu_target_name}} ({{msu_target}}). The first
    labelled attack is reading {{msu_first_attack}} of file `{{msu_file}}`; the level first shows
    High at reading {{msu_first_high}}.
  - Replay files: HAI `{{hai_file}}` (model {{hai_model}}), MSU `{{msu_file}}`.

## 3:30-3:50 India fit

- **Screen:** asset drawer for {{scada_name}} ({{scada_id}}), Compliance tab.
- **Click:** top bar "Search assets": type "{{scada_name}}", Enter. Compliance tab.
- **On screen:** "Report to CERT-In within {{report_hours}}", the pre-filled incident report, and
  "Guidance that applies": {{scada_refs}}.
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
2. 0:15 Why: click {{vpn_name}}, read the card, then open `#/?simulate={{pump_id}}`. Skip the
   drawer.
3. 0:50 What-if: the mail server patch from the drawer's Fixes tab, then Firewall on
   "{{jump_name}} → {{hmi_name}}".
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
- **Step 3 "Defend" is gone.** Open `#/?simulate={{pump_id}}` again and let the outage finish, or
  use the "Try your own fixes" fallback above.
- **"A replay is already running on ..."** Stop it in the other tab, or reload that tab.
- **The shared link is slow.** A sleeping Space needs a cold start. Switch to local compose.
- **Everything is down.** Play `docs/demo.mp4`.

## Numbers in this script

Every placeholder the script filled, with the value before rounding and the full badge.

{{numbers_table}}
