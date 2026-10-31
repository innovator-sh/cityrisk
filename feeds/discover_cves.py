"""Dev-time helper that prints the candidates behind ``feeds/cve_list.yaml`` (P1-A6).

It re-runs the NVD keyword searches used for the 2026-10-31 selection and ranks eligible ICS
candidates (published 2019+, CPE vendor matches the family) by CVSS then recency. Mail-server
products are searched for an NVD CVSS 10.0 decoy. Output is advisory: a human edits the YAML.
Needs ``CITYRISK_ALLOW_NET=1``; nothing is written to the repo.
"""

from __future__ import annotations

import time

from feeds.fetch_nvd import search

ICS_QUERIES = {
    "Unitronics": "unitronics",
    "SIPROTEC": "siemens",
    "SICAM": "siemens",
    "SIMATIC S7-1500": "siemens",
    "WinCC": "siemens",
    "ControlLogix": "rockwell",
    "FactoryTalk": "rockwell",
    "Modicon": "schneider",
    "EcoStruxure": "schneider",
    "Easergy": "schneider",
}
MAIL_PRODUCTS = (
    "Exim", "Exchange Server", "Zimbra", "SmarterMail", "OpenSMTPD", "MDaemon", "FortiMail",
    "Email Security Gateway", "Postfix", "Sendmail", "IceWarp", "Axigen", "MailEnable",
)


def main() -> None:
    for i, (keyword, vendor) in enumerate(ICS_QUERIES.items()):
        if i:
            time.sleep(6.5)
        recs = [
            r for r in search({"keywordSearch": keyword})
            if r["cvss"] and r["published"] >= "2019"
            and any(p.startswith(vendor) for p in r["cpe_products"])
        ]
        recs.sort(key=lambda r: (r["cvss"]["cvss_base"], r["published"]), reverse=True)
        print(f"== {keyword}: {len(recs)} eligible")
        for r in recs[:8]:
            score = r["cvss"]["cvss_base"]
            print(f"  {r['cve_id']:16} {score:4} {r['published']}  {r['description'][:70]}")
    print("== mail-server CVSS 10.0 candidates")
    for product in MAIL_PRODUCTS:
        time.sleep(6.5)
        for r in search({"keywordSearch": product, "cvssV3Severity": "CRITICAL"}):
            if (r["cvss"] or {}).get("cvss_base") == 10.0:
                print(f"  {r['cve_id']:16} {product}: {r['description'][:70]}")


if __name__ == "__main__":
    main()
