"""Fetch every feed once, or verify the offline cache (``make feeds``; research.md §7).

- ``CITYRISK_ALLOW_NET=1 make feeds``: fetch the feeds that are missing
  (``--refresh``: all of them).
- ``make feeds`` without network: verify the cache (files present, sha256 matches the manifest,
  every listed CVE cached) and exit 0, or explain what is missing and exit 2.
"""

from __future__ import annotations

import argparse
import sys

from feeds import fetch_attack_ics, fetch_epss, fetch_kev, fetch_nvd
from feeds.cve_list import load_cve_list
from feeds.http import net_allowed
from feeds.manifest import read_manifest, verify_manifest

REQUIRED = ("kev", "epss", "nvd", "attack_ics")


def cache_problems() -> list[str]:
    problems = verify_manifest()
    feeds = read_manifest().get("feeds", {})
    problems += [f"{name}: not in manifest" for name in REQUIRED if name not in feeds]
    if not problems:
        listed = {e.cve_id for e in load_cve_list()}
        cached = set(fetch_nvd.load_nvd()) | set(fetch_kev.load_kev())
        problems += [f"{c}: listed but not cached" for c in sorted(listed - cached)]
        problems += [f"{c}: listed but missing from the EPSS cache"
                     for c in sorted(listed - set(fetch_epss.load_epss()["scores"]))]
    return problems


def stale_feeds(have: dict[str, object], listed: set[str]) -> set[str]:
    """Feeds to (re)fetch: missing from the manifest, or not covering every listed CVE."""
    stale = {name for name in REQUIRED if name not in have}
    if "nvd" not in stale and not listed <= set(fetch_nvd.load_nvd()):
        stale.add("nvd")
    if "epss" not in stale and not listed <= set(fetch_epss.load_epss()["scores"]):
        stale.add("epss")
    return stale


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="re-fetch every feed")
    parser.add_argument("--only", choices=REQUIRED, help="re-fetch just this feed")
    args = parser.parse_args(argv)

    if not net_allowed():
        problems = cache_problems()
        if problems:
            print("feed cache incomplete (run with CITYRISK_ALLOW_NET=1):", file=sys.stderr)
            for p in problems:
                print(f"  - {p}", file=sys.stderr)
            return 2
        print("feeds: offline, cache verified against manifest")
        return 0

    cve_ids = [e.cve_id for e in load_cve_list()]
    if args.refresh:
        todo = set(REQUIRED)
    else:
        todo = stale_feeds(read_manifest().get("feeds", {}), set(cve_ids))
    if args.only:
        todo = {args.only}
    if "kev" in todo:
        print("kev:", fetch_kev.fetch()["record_count"])
    if "attack_ics" in todo:
        print("attack_ics:", fetch_attack_ics.fetch()["record_count"])
    if "epss" in todo:
        print("epss:", fetch_epss.fetch(cve_ids)["record_count"])
    if "nvd" in todo:
        count = fetch_nvd.fetch(cve_ids)["record_count"]
        print("nvd:", count, "(rate-limited; minutes without a key)")
    problems = cache_problems()
    for p in problems:
        print(f"  - {p}", file=sys.stderr)
    return 2 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
