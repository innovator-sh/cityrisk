"""The optional LLM behind the explainer, off by default (P7-4; research.md §15; D-702, D-708).

``generate(context)`` returns the model's JSON ``{summary, why, fix}`` for a facts bundle's
display strings, or raises ``Disabled`` (the LLM is off or not configured) or ``ProviderError``
(it was on and the call failed). Whatever it returns still goes through ``llm.validator``.

Two backends, chosen by environment:

- Claude (default): ``CITYRISK_LLM=1`` and ``ANTHROPIC_API_KEY``; model ``CITYRISK_LLM_MODEL``
  (default ``claude-opus-5-5``), effort ``CITYRISK_LLM_EFFORT`` (default ``medium``). Calls go
  through the official ``anthropic`` SDK, an optional extra (``pip install -e .[llm]``) imported
  only here, only when the LLM is on. No temperature: current Claude models reject it (D-708);
  JSON comes from structured outputs.
- Local, OpenAI-compatible (§15 sovereign option): ``CITYRISK_LLM=1``, ``CITYRISK_LLM_BASE_URL``
  and ``CITYRISK_LLM_MODEL`` (``CITYRISK_LLM_API_KEY`` if the server wants one). Temperature 0,
  JSON mode. Nothing leaves the machine.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal, cast
from urllib.request import Request, urlopen

if TYPE_CHECKING:
    import anthropic

Effort = Literal["low", "medium", "high", "xhigh", "max"]
EFFORTS = ("low", "medium", "high", "xhigh", "max")

DEFAULT_MODEL = "claude-opus-5-5"
DEFAULT_EFFORT = "medium"
DEFAULT_TIMEOUT_S = 30.0  # the brief is a page request: fail over to the template, do not hang
MAX_RETRIES = 1
MAX_TOKENS = 16000  # room for adaptive thinking plus a 200-word reply
# Models that accept the server-side refusal fallback; a decline is otherwise a ProviderError.
SERVER_FALLBACK_MODELS = frozenset(
    {"claude-fable-5-1", "claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5"}
)
SERVER_FALLBACK_BETA = "server-side-fallback-2026-07-01"

SYSTEM = (
    "You write a short risk brief about one asset of a city's infrastructure for the city's "
    "operations officer, in plain English. Use only facts in CONTEXT. Every number you write must "
    "appear verbatim in CONTEXT, written exactly as it is there, and so must every identifier "
    "(asset IDs, CVE IDs, ATT&CK technique IDs, dates). Do not compute, round or convert any "
    "number. Output JSON {summary, why, fix}: summary is one sentence with the chance of "
    "compromise, the rank and when to act; why is a list of 3 to 5 short reasons (exposure or "
    "weakness, exploited flaws with their dates, the way in, what fails if it fails, confidence); "
    "fix names the best next step with what it removes and its effort, and if a patch is refused, "
    "says why and names the compensating step. At most 200 words in all."
)
BRIEF_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "why": {"type": "array", "items": {"type": "string"}},
        "fix": {"type": "string"},
    },
    "required": ["summary", "why", "fix"],
    "additionalProperties": False,
}


class Disabled(RuntimeError):
    """The LLM is off or not configured: use the template."""


class ProviderError(RuntimeError):
    """The LLM was on and the call failed, was declined, or returned no usable JSON."""


@dataclass(frozen=True)
class LLMConfig:
    backend: Literal["claude", "local"]
    model: str
    api_key: str | None
    base_url: str | None
    effort: Effort
    timeout_s: float

    @classmethod
    def from_env(cls) -> LLMConfig:
        if os.environ.get("CITYRISK_LLM") != "1":
            raise Disabled("the LLM explainer is off (set CITYRISK_LLM=1 to turn it on)")
        base_url = os.environ.get("CITYRISK_LLM_BASE_URL") or None
        model = os.environ.get("CITYRISK_LLM_MODEL") or None
        effort = os.environ.get("CITYRISK_LLM_EFFORT") or DEFAULT_EFFORT
        if effort not in EFFORTS:
            raise Disabled(f"CITYRISK_LLM_EFFORT must be one of {', '.join(EFFORTS)}")
        if base_url:
            if not model:
                raise Disabled("CITYRISK_LLM_BASE_URL is set but CITYRISK_LLM_MODEL is not")
            key = os.environ.get("CITYRISK_LLM_API_KEY") or None
            return cls("local", model, key, base_url, cast(Effort, effort), DEFAULT_TIMEOUT_S)
        key = os.environ.get("ANTHROPIC_API_KEY") or None
        if not key:
            raise Disabled("CITYRISK_LLM=1 but ANTHROPIC_API_KEY is not set")
        return cls(
            "claude", model or DEFAULT_MODEL, key, None, cast(Effort, effort), DEFAULT_TIMEOUT_S
        )


def generate(context: dict[str, Any], config: LLMConfig | None = None) -> Any:
    """The model's JSON reply for ``context``; raises Disabled or ProviderError."""
    cfg = config or LLMConfig.from_env()
    user = "CONTEXT:\n" + json.dumps(context, ensure_ascii=False, sort_keys=True)
    text = _claude(cfg, user) if cfg.backend == "claude" else _local(cfg, user)
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise ProviderError(f"the model did not return JSON: {exc}") from None


def _claude_client(cfg: LLMConfig) -> anthropic.Anthropic:
    try:
        import anthropic
    except ImportError:
        raise Disabled("the anthropic SDK is not installed (pip install -e .[llm])") from None
    return anthropic.Anthropic(api_key=cfg.api_key, timeout=cfg.timeout_s, max_retries=MAX_RETRIES)


def _claude(cfg: LLMConfig, user: str) -> str:
    client = _claude_client(cfg)
    extra: dict[str, Any] = {}
    if cfg.model in SERVER_FALLBACK_MODELS:
        extra = {"betas": [SERVER_FALLBACK_BETA], "fallbacks": "default"}
    try:
        reply = client.beta.messages.create(
            model=cfg.model,
            max_tokens=MAX_TOKENS,
            system=SYSTEM,
            messages=[{"role": "user", "content": user}],
            output_config={
                "effort": cfg.effort,
                "format": {"type": "json_schema", "schema": BRIEF_SCHEMA},
            },
            **extra,
        )
    except Exception as exc:  # any SDK or network error: the route falls back to the template
        raise ProviderError(f"{type(exc).__name__}: {exc}") from None
    if reply.stop_reason != "end_turn":
        raise ProviderError(f"the model stopped with {reply.stop_reason!r}")
    text = next((b.text for b in reply.content if b.type == "text"), None)
    if not text:
        raise ProviderError("the reply has no text block")
    return str(text)


def _local(cfg: LLMConfig, user: str) -> str:
    assert cfg.base_url is not None
    body = {
        "model": cfg.model,
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}],
    }
    headers = {"Content-Type": "application/json"}
    if cfg.api_key:
        headers["Authorization"] = f"Bearer {cfg.api_key}"
    url = cfg.base_url.rstrip("/") + "/chat/completions"
    req = Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
    try:
        with urlopen(req, timeout=cfg.timeout_s) as resp:  # noqa: S310 - configured local server
            reply = json.loads(resp.read())
        return str(reply["choices"][0]["message"]["content"])
    except Exception as exc:  # unreachable server, bad status, unexpected body
        raise ProviderError(f"{type(exc).__name__}: {exc}") from None
