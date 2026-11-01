---
title: CityRisk
emoji: 🏙️
colorFrom: indigo
colorTo: red
sdk: docker
app_port: 7860
pinned: false
short_description: Cyber-risk digital twin of a synthetic Mumbai (D3COY 1.0)
---

# CityRisk

AI-based cyber-risk prediction and prioritisation for a simulated city: which assets an attacker
can reach, what fails when they do, and which fixes remove the most risk.

Everything in this demo is synthetic: a generated city of 90 assets, private (RFC1918) addresses
only, no scanning of anything. Vulnerability data comes from cached public feeds (NVD, CISA KEV,
FIRST EPSS, MITRE ATT&CK for ICS). The live screen replays public industrial datasets (HAI, CC BY-SA 4.0;
MSU/ORNL power system attack dataset) through the anomaly models.

Every number on screen carries its source: a feed, a model with its held-out score, the attack
graph, a named assumption, or "synthetic".

Built for D3COY 1.0, problem statement 03.
