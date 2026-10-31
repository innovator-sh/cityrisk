"""Provenance headers, request IDs, access logging and the rate limit (P4-2).

Every response carries ``X-Data-Provenance: synthetic``, ``X-CityRisk-Profile``,
``X-CityRisk-Seed`` and ``X-Request-ID``, including 4xx/5xx, 429 and CORS preflights. One log line
per request: id, method, raw path (percent-encoded, control characters escaped, D-413), status,
duration. Query strings and bodies are never logged.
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

_REQUEST_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def _log_path(scope: Scope) -> str:
    """The path as sent (still percent-encoded), so ``%0a`` cannot start a forged log line."""
    raw = scope.get("raw_path")
    text = raw.decode("latin-1") if isinstance(raw, bytes) else str(scope.get("path", ""))
    return _CONTROL.sub(lambda m: f"\\x{ord(m.group()):02x}", text)


def _error_body(rid: str) -> bytes:
    return json.dumps({"detail": "internal error", "request_id": rid}).encode()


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
        rid = incoming if incoming and _REQUEST_ID.fullmatch(incoming) else uuid.uuid4().hex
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
                body = _error_body(rid)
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
                _log_path(scope),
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


class ErrorJSONMiddleware:
    """Innermost: an unhandled exception becomes a JSON 500 with the request ID, sent through the
    CORS layer so the UI can read it (D-414). The exception still propagates to the server log."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = False

        async def tracking_send(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, receive, tracking_send)
        except Exception:
            if not started:
                rid = str(scope.get("state", {}).get("request_id", ""))
                response = JSONResponse({"detail": "internal error", "request_id": rid}, 500)
                await response(scope, receive, send)
            raise


class BodyLimitMiddleware:
    """Reject request bodies over ``max_bytes`` with 413 before any route reads them."""

    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def _too_large(self, scope: Scope, receive: Receive, send: Send) -> None:
        response = JSONResponse(
            {"detail": f"request body over {self.max_bytes} bytes"}, status_code=413
        )
        await response(scope, receive, send)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] not in ("POST", "PUT", "PATCH"):
            await self.app(scope, receive, send)
            return
        declared = Headers(scope=scope).get("content-length", "")
        if declared.isdigit() and int(declared) > self.max_bytes:
            await self._too_large(scope, receive, send)
            return
        chunks: list[bytes] = []
        size = 0
        while True:
            message = await receive()
            if message["type"] != "http.request":  # client went away
                return
            chunk = message.get("body", b"")
            size += len(chunk)
            if size > self.max_bytes:
                await self._too_large(scope, receive, send)
                return
            chunks.append(chunk)
            if not message.get("more_body", False):
                break
        replayed = False

        async def replay() -> Message:
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": b"".join(chunks), "more_body": False}
            return await receive()

        await self.app(scope, replay, send)
