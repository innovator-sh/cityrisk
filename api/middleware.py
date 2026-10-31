"""Provenance headers, request IDs, access logging and the rate limit (P4-2).

Every response carries ``X-Data-Provenance: synthetic``, ``X-CityRisk-Profile``,
``X-CityRisk-Seed`` and ``X-Request-ID``, including 4xx/5xx, 429 and CORS preflights. One log line
per request: id, method, path, status, duration. Query strings and bodies are never logged.
"""

from __future__ import annotations

import json
import logging
import re
import time
import uuid
from typing import Any

from limits import parse
from limits.storage import MemoryStorage
from limits.strategies import MovingWindowRateLimiter
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

log = logging.getLogger("cityrisk.api")

_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


class ProvenanceMiddleware:
    def __init__(self, app: ASGIApp, profile: str, seed: int) -> None:
        self.app = app
        self.static = {
            "X-Data-Provenance": "synthetic",
            "X-CityRisk-Profile": profile,
            "X-CityRisk-Seed": str(seed),
        }

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        incoming = Headers(scope=scope).get("x-request-id")
        rid = incoming if incoming and _REQUEST_ID.match(incoming) else uuid.uuid4().hex
        scope.setdefault("state", {})["request_id"] = rid
        info: dict[str, Any] = {"status": 500, "started": False}
        start = time.perf_counter()

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                info["status"] = message["status"]
                info["started"] = True
                headers = MutableHeaders(scope=message)
                for k, v in self.static.items():
                    headers[k] = v
                headers["X-Request-ID"] = rid
            await send(message)

        try:
            await self.app(scope, receive, send_with_headers)
        except Exception:
            if not info["started"]:  # still answer with the headers, then let it propagate
                body = json.dumps({"detail": "internal error", "request_id": rid}).encode()
                await send_with_headers(
                    {
                        "type": "http.response.start",
                        "status": 500,
                        "headers": [(b"content-type", b"application/json")],
                    }
                )
                await send({"type": "http.response.body", "body": body})
            raise
        finally:
            log.info(
                "request_id=%s method=%s path=%s status=%s ms=%.1f",
                rid,
                scope.get("method"),
                scope.get("path"),
                info["status"],
                1000 * (time.perf_counter() - start),
            )


class RateLimitMiddleware:
    """One moving-window budget per client IP across all routes (``CITYRISK_RATE_LIMIT``).

    Pure ASGI on ``limits``, so it does not depend on how FastAPI stores routes: slowapi's
    middleware silently exempted every route under FastAPI 0.162 (defects.md D-409). Paths in
    ``exempt`` (health checks) are never limited. Behind a proxy, run uvicorn with
    ``--proxy-headers`` so the client IP is the caller's, not the proxy's.
    """

    def __init__(self, app: ASGIApp, rate: str, exempt: frozenset[str]) -> None:
        self.app = app
        self.rate = rate
        self.item = parse(rate)
        self.exempt = exempt
        self.limiter = MovingWindowRateLimiter(MemoryStorage())

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] in self.exempt:
            await self.app(scope, receive, send)
            return
        client = scope.get("client")
        key = client[0] if client else "unknown"
        if not self.limiter.hit(self.item, "cityrisk", key):
            reset_at, _ = self.limiter.get_window_stats(self.item, "cityrisk", key)
            retry = max(1, int(reset_at - time.time()) + 1)
            response = JSONResponse(
                {"detail": f"rate limit exceeded: {self.rate} per client"},
                status_code=429,
                headers={"Retry-After": str(retry)},
            )
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)
