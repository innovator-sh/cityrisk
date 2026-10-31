"""P4-5: write the OpenAPI schema for P6's TypeScript client (``python -m api.openapi_export``).

The output is deterministic (sorted keys, fixed indent), so ``tests/test_api_smoke.py::
test_openapi_in_sync`` can fail whenever the committed file differs from the live app. Building the
schema does not run the lifespan, so this needs no data and no network.
"""

from __future__ import annotations

import json
import sys

from api.main import create_app
from api.settings import ROOT

OUT = ROOT / "web" / "src" / "api" / "openapi.json"


def render() -> str:
    schema = create_app(rate_limit="off").openapi()
    return json.dumps(schema, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main() -> int:
    text = render()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    if OUT.exists() and OUT.read_text(encoding="utf-8") == text:
        print(f"{OUT.relative_to(ROOT)} up to date")
        return 0
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
