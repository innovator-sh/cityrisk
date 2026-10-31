"""Download NVD CVE records and the CISA KEV catalogue for P3-3 (dev time only).

    python -m ml.cve_model.download_nvd --out nvd_json --years 2019 2024

The legacy ``nvd-1.1`` bulk JSON feeds were retired and now answer **403
Forbidden**, so this pulls from the NVD 2.0 REST API instead, the same source
P1's ``feeds/fetch_nvd.py`` uses.

Two API constraints shape the loop:

* ``pubStartDate``/``pubEndDate`` may span at most **120 days**, so each year is
  requested in windows;
* rate limits are 5 requests per 30 s without a key and 50 with one, so each
  request is followed by a pause. Set ``NVD_API_KEY`` (free, instant) to run
  about ten times faster.

Output is one file per year in the **2.0** layout
(``{"vulnerabilities": [...]}``), which ``ml.cve_model.train`` reads directly.
Partial years are saved as they complete, so an interrupted run resumes
instead of starting over.

This is dev-time only: the runtime never makes network calls (§0.2).
"""

from __future__ import annotations

import argparse
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

NVD_URL = "https://services.nvd.nist.gov/rest/json/cves/2.0"
KEV_URL = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"

#: The API rejects a published-date range wider than 120 days.
MAX_WINDOW_DAYS = 120

#: Results per page; 2000 is the documented maximum.
PAGE_SIZE = 2000

#: Pause between requests: 30 s / 5 req with no key, 30 s / 50 with one, plus headroom.
PAUSE_NO_KEY = 6.5
PAUSE_WITH_KEY = 0.8

USER_AGENT = "CityRisk-P3/1.0 (research; dev-time fetch)"


def _headers() -> dict[str, str]:
    headers = {"User-Agent": USER_AGENT}
    key = os.environ.get("NVD_API_KEY", "").strip()
    if key:
        headers["apiKey"] = key
    return headers


def _pause() -> float:
    return PAUSE_WITH_KEY if os.environ.get("NVD_API_KEY", "").strip() else PAUSE_NO_KEY


def get_json(url: str, retries: int = 5, timeout: int = 120) -> Any:
    """GET with retries. NVD answers 403/503 under load, so back off and retry."""
    request = urllib.request.Request(url, headers=_headers())
    last = ""
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            last = f"HTTP {exc.code} {exc.reason}"
            if exc.code in (403, 429, 503, 504):
                wait = _pause() * (attempt + 2)
                print(f"    {last}; retrying in {wait:.0f}s")
                time.sleep(wait)
                continue
            raise
        except (urllib.error.URLError, TimeoutError) as exc:
            last = str(exc)
            wait = _pause() * (attempt + 2)
            print(f"    {last}; retrying in {wait:.0f}s")
            time.sleep(wait)
    raise SystemExit(f"giving up on {url}: {last}")


def windows(start: date, end: date, span_days: int = MAX_WINDOW_DAYS) -> list[tuple[date, date]]:
    """Split ``[start, end]`` into spans the API will accept."""
    out: list[tuple[date, date]] = []
    cursor = start
    while cursor <= end:
        stop = min(cursor + timedelta(days=span_days - 1), end)
        out.append((cursor, stop))
        cursor = stop + timedelta(days=1)
    return out


def fetch_window(start: date, stop: date) -> list[dict[str, Any]]:
    """Every CVE published within one window, following pagination."""
    collected: list[dict[str, Any]] = []
    index = 0
    while True:
        query = urllib.parse.urlencode({
            "pubStartDate": f"{start.isoformat()}T00:00:00.000",
            "pubEndDate": f"{stop.isoformat()}T23:59:59.999",
            "resultsPerPage": str(PAGE_SIZE),
            "startIndex": str(index),
        })
        payload = get_json(f"{NVD_URL}?{query}")
        page = payload.get("vulnerabilities", [])
        collected.extend(page)
        total = int(payload.get("totalResults", 0))
        index += int(payload.get("resultsPerPage", 0) or len(page))
        print(f"    {start} .. {stop}: {len(collected):,}/{total:,}")
        if index >= total or not page:
            return collected
        time.sleep(_pause())


def fetch_year(year: int, out_dir: Path) -> int:
    """Fetch one year into ``out_dir``, resuming window by window.

    Each 120-day window is written as its own part file as soon as it lands, so
    a run interrupted by a Kaggle session timeout resumes from the next window
    instead of re-downloading the year. Completed years are merged into
    ``nvdcve-2.0-<year>.json`` and the parts removed.
    """
    target = out_dir / f"nvdcve-2.0-{year}.json"
    if target.exists():
        existing = len(json.loads(target.read_text(encoding="utf-8")).get("vulnerabilities", []))
        print(f"  {year}: already complete ({existing:,} records), skipping")
        return existing

    spans = windows(date(year, 1, 1), date(year, 12, 31))
    records: list[dict[str, Any]] = []
    for start, stop in spans:
        part = out_dir / f".part-{year}-{start.isoformat()}.json"
        if part.exists():
            chunk = json.loads(part.read_text(encoding="utf-8"))
            print(f"    {start} .. {stop}: {len(chunk):,} from cache")
        else:
            chunk = fetch_window(start, stop)
            part.write_text(json.dumps(chunk), encoding="utf-8")
            time.sleep(_pause())
        records.extend(chunk)

    target.write_text(json.dumps({"vulnerabilities": records}), encoding="utf-8")
    for start, _ in spans:
        (out_dir / f".part-{year}-{start.isoformat()}.json").unlink(missing_ok=True)
    print(f"  {year}: wrote {len(records):,} records to {target.name}")
    return len(records)


def fetch_kev(path: Path) -> int:
    """Download the KEV catalogue (a single small JSON file, no rate limit)."""
    if path.exists():
        existing = len(json.loads(path.read_text(encoding="utf-8")).get("vulnerabilities", []))
        print(f"KEV: already have {existing:,} entries, skipping")
        return existing
    request = urllib.request.Request(KEV_URL, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=120) as response:
        payload = json.loads(response.read().decode("utf-8"))
    path.write_text(json.dumps(payload), encoding="utf-8")
    count = len(payload.get("vulnerabilities", []))
    print(f"KEV: wrote {count:,} entries to {path}")
    return count


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ml.cve_model.download_nvd", description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("nvd_json"))
    parser.add_argument("--kev", type=Path, default=Path("kev.json"))
    parser.add_argument("--years", type=int, nargs=2, default=[2019, 2024],
                        metavar=("FIRST", "LAST"))
    args = parser.parse_args(argv)

    args.out.mkdir(parents=True, exist_ok=True)
    keyed = bool(os.environ.get("NVD_API_KEY", "").strip())
    print(
        f"NVD 2.0 REST API, {'with' if keyed else 'WITHOUT'} an API key "
        f"({_pause():.1f}s between requests). "
        + ("" if keyed else "Set NVD_API_KEY for a ~10x speed-up: "
                            "https://nvd.nist.gov/developers/request-an-api-key")
    )
    started = datetime.now()

    fetch_kev(args.kev)
    total = 0
    for year in range(args.years[0], args.years[1] + 1):
        total += fetch_year(year, args.out)

    elapsed = (datetime.now() - started).total_seconds() / 60
    print(f"\n{total:,} CVE records across {args.years[0]}-{args.years[1]} in {elapsed:.1f} min")
    if total == 0:
        raise SystemExit("downloaded nothing; check connectivity and the date range")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
