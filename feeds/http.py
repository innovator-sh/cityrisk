"""Dev-time HTTP helper for the feed fetchers (research.md §0.2, §7).

Network access is refused unless ``CITYRISK_ALLOW_NET=1``: feeds are fetched once at dev time and
everything else runs from the cache under ``data/feeds/``.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
FEEDS_DIR = ROOT / "data" / "feeds"
USER_AGENT = "CityRisk-feeds/0.1 (research prototype; dev-time cache)"


class NetworkDisabled(RuntimeError):
    """Raised when a fetch is attempted without CITYRISK_ALLOW_NET=1."""


def net_allowed() -> bool:
    return os.environ.get("CITYRISK_ALLOW_NET") == "1"


def require_net() -> None:
    if not net_allowed():
        raise NetworkDisabled("network disabled; set CITYRISK_ALLOW_NET=1 for the one-time fetch")


def env_value(key: str) -> str | None:
    """Read ``key`` from the environment, else from the git-ignored ``.env`` at the repo root."""
    if os.environ.get(key):
        return os.environ[key]
    env_file = ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            name, sep, value = line.partition("=")
            if sep and name.strip() == key and value.strip():
                return value.strip().strip('"').strip("'")
    return None


def get_bytes(
    url: str,
    headers: dict[str, str] | None = None,
    retries: int = 4,
    timeout: float = 60.0,
    backoff_s: float = 8.0,
) -> bytes:
    """GET ``url`` with retries on 403/429/5xx and network errors (NVD rate limits answer 403)."""
    require_net()
    req_headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    req_headers.update(headers or {})
    last: Exception | None = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=req_headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data: bytes = resp.read()
                return data
        except urllib.error.HTTPError as exc:
            last = exc
            if exc.code not in (403, 429, 500, 502, 503, 504):
                raise
        except (urllib.error.URLError, TimeoutError) as exc:
            last = exc
        if attempt < retries:
            time.sleep(backoff_s * (attempt + 1))
    assert last is not None
    raise last


def get_json(url: str, headers: dict[str, str] | None = None, **kwargs: Any) -> Any:
    return json.loads(get_bytes(url, headers=headers, **kwargs))


def write_json(path: Path, obj: Any) -> None:
    """Deterministic JSON: sorted keys, 2-space indent, LF, trailing newline."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")
