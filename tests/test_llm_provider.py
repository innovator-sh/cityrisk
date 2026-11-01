"""P7-4: the optional LLM behind CITYRISK_LLM, and the fallback to the template (D-702, D-708).

No test here touches the network: the Claude client and urlopen are replaced by fakes, and one
test forbids sockets outright.
"""

from __future__ import annotations

import io
import json
import socket
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from cityrisk.config import load_assumptions
from engine.attack_mc import top_paths
from engine.explain import Facts, build_facts
from engine.likelihood import confidence
from engine.risk import evaluate, gateway_values, urgency_bands
from engine.state import CityState
from llm import provider
from llm.provider import Disabled, LLMConfig, ProviderError, generate
from llm.render import explain, render_template

ROOT = Path(__file__).resolve().parents[1]
LLM_VARS = (
    "CITYRISK_LLM",
    "CITYRISK_LLM_BASE_URL",
    "CITYRISK_LLM_MODEL",
    "CITYRISK_LLM_API_KEY",
    "CITYRISK_LLM_EFFORT",
    "ANTHROPIC_API_KEY",
)


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in LLM_VARS:
        monkeypatch.delenv(var, raising=False)


@pytest.fixture(scope="module")
def plc() -> Facts:
    s = CityState.from_dir(ROOT / "data" / "city" / "baseline", load_assumptions())
    risk = evaluate(s)
    g = gateway_values(s, risk.trials, risk.seed)
    u = urgency_bands(g.G, s.assumptions)
    c = [confidence(a, s.vulns[a.asset_id], s.traces[i]) for i, a in enumerate(s.assets)]
    return build_facts(s, risk, g, u, c, "WTR-004", top_paths(s, "WTR-004", 3))


def _good(f: Facts) -> dict[str, Any]:
    t = f.text
    return {
        "summary": f"{t['asset_id']} has a {t['p']} chance of compromise; act {t['urgency']}.",
        "why": [
            f"It is reached through {t['path']['chain']}.",
            f"{t['kev'][0]['cve_id']} is on the CISA list since {t['kev'][0]['date_added']}.",
            f"If it fails, {t['cascade']['count']} other assets lose service.",
        ],
        "fix": f"Compensate: {t['fix']['action']}, removing {t['fix']['removes']} PHE.",
    }


# ---- configuration ------------------------------------------------------------------------------


def test_disabled_by_default() -> None:
    with pytest.raises(Disabled, match="CITYRISK_LLM"):
        generate({"asset_id": "WTR-004"})


def test_enabled_without_a_key_stays_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CITYRISK_LLM", "1")
    with pytest.raises(Disabled, match="ANTHROPIC_API_KEY"):
        generate({"asset_id": "WTR-004"})


def test_local_backend_needs_a_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CITYRISK_LLM", "1")
    monkeypatch.setenv("CITYRISK_LLM_BASE_URL", "http://127.0.0.1:8080/v1")
    with pytest.raises(Disabled, match="CITYRISK_LLM_MODEL"):
        generate({"asset_id": "WTR-004"})


def test_config_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CITYRISK_LLM", "1")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    cfg = LLMConfig.from_env()
    assert (cfg.backend, cfg.model, cfg.effort) == ("claude", "claude-opus-5-5", "medium")


# ---- the Claude backend (official SDK; no temperature, structured outputs; D-708) ---------------


class _FakeMessages:
    def __init__(self, reply: Any) -> None:
        self.reply = reply
        self.kwargs: dict[str, Any] = {}

    def create(self, **kwargs: Any) -> Any:
        self.kwargs = kwargs
        return self.reply


def _claude(monkeypatch: pytest.MonkeyPatch, reply: Any) -> _FakeMessages:
    msgs = _FakeMessages(reply)
    fake = SimpleNamespace(beta=SimpleNamespace(messages=msgs))
    monkeypatch.setattr(provider, "_claude_client", lambda cfg: fake)
    monkeypatch.setenv("CITYRISK_LLM", "1")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    return msgs


def _reply(text: str, stop: str = "end_turn") -> Any:
    return SimpleNamespace(stop_reason=stop, content=[SimpleNamespace(type="text", text=text)])


def test_claude_request_shape(monkeypatch: pytest.MonkeyPatch) -> None:
    body = {"summary": "s.", "why": ["a.", "b.", "c."], "fix": "f."}
    msgs = _claude(monkeypatch, _reply(json.dumps(body)))
    assert generate({"asset_id": "WTR-004", "p": "9%"}) == body
    kw = msgs.kwargs
    assert kw["model"] == "claude-opus-5-5"
    assert "temperature" not in kw and "top_p" not in kw  # rejected by current models (D-708)
    fmt = kw["output_config"]["format"]
    assert fmt["type"] == "json_schema"
    assert set(fmt["schema"]["required"]) == {"summary", "why", "fix"}
    assert fmt["schema"]["additionalProperties"] is False
    assert kw["output_config"]["effort"] == "medium"
    assert kw["fallbacks"] == "default" and kw["betas"] == ["server-side-fallback-2026-07-01"]
    assert "Every number you write must appear verbatim in CONTEXT" in kw["system"]
    content = kw["messages"][0]["content"]
    assert kw["messages"][0]["role"] == "user" and '"p": "9%"' in content


def test_claude_model_without_server_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    msgs = _claude(monkeypatch, _reply('{"summary": "s", "why": [], "fix": "f"}'))
    monkeypatch.setenv("CITYRISK_LLM_MODEL", "claude-haiku-5-5")
    generate({})
    assert msgs.kwargs["model"] == "claude-haiku-5-5"
    assert "fallbacks" not in msgs.kwargs and "betas" not in msgs.kwargs


def test_claude_refusal_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    _claude(monkeypatch, _reply("", stop="refusal"))
    with pytest.raises(ProviderError, match="refusal"):
        generate({})


def test_claude_bad_json_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    _claude(monkeypatch, _reply("not json"))
    with pytest.raises(ProviderError):
        generate({})


# ---- the local backend (OpenAI-compatible, §15 sovereign option) --------------------------------


def test_local_request_shape(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, Any] = {}
    body = {"summary": "s.", "why": ["a."], "fix": "f."}

    def fake_urlopen(req: Any, timeout: float) -> Any:
        seen["url"], seen["timeout"] = req.full_url, timeout
        seen["headers"] = dict(req.header_items())
        seen["body"] = json.loads(req.data)
        reply = {"choices": [{"message": {"content": json.dumps(body)}}]}
        return io.BytesIO(json.dumps(reply).encode())

    monkeypatch.setattr(provider, "urlopen", fake_urlopen)
    monkeypatch.setenv("CITYRISK_LLM", "1")
    monkeypatch.setenv("CITYRISK_LLM_BASE_URL", "http://127.0.0.1:8080/v1/")
    monkeypatch.setenv("CITYRISK_LLM_MODEL", "qwen2.5-7b-instruct")
    monkeypatch.setenv("CITYRISK_LLM_API_KEY", "local-key")
    assert generate({"asset_id": "WTR-004"}) == body
    assert seen["url"] == "http://127.0.0.1:8080/v1/chat/completions"
    assert seen["body"]["temperature"] == 0
    assert seen["body"]["response_format"] == {"type": "json_object"}
    assert seen["body"]["model"] == "qwen2.5-7b-instruct"
    assert seen["headers"]["Authorization"] == "Bearer local-key"
    assert seen["body"]["messages"][0]["role"] == "system"


# ---- explain(): validated LLM text or the template ----------------------------------------------


def test_llm_off_makes_no_network_call(plc: Facts, monkeypatch: pytest.MonkeyPatch) -> None:
    def no_network(*args: object, **kwargs: object) -> None:
        raise AssertionError("network call with the LLM off")

    monkeypatch.setattr(socket.socket, "connect", no_network)
    assert explain(plc) == render_template(plc)


def test_grounded_llm_text_is_used(plc: Facts) -> None:
    good = _good(plc)
    out = explain(plc, generate=lambda ctx: good)
    assert out == {**good, "grounding": {"stripped": 0, "template_used": False}}


def test_llm_sees_only_display_strings(plc: Facts) -> None:
    seen: list[Any] = []
    explain(plc, generate=lambda ctx: seen.append(ctx) or _good(plc))
    assert seen == [plc.text]


def test_one_stripped_sentence_is_tolerated(plc: Facts) -> None:
    brief = _good(plc)
    brief["why"] = [*brief["why"], "It serves 12,000 beds."]
    out = explain(plc, generate=lambda ctx: brief)
    assert out["grounding"] == {"stripped": 1, "template_used": False}
    assert "12,000" not in json.dumps(out)


def test_two_stripped_sentences_use_the_template(plc: Facts) -> None:
    brief = _good(plc)
    brief["summary"] += " It serves 12,000 beds."
    brief["fix"] += " It costs 99 lives."
    out = explain(plc, generate=lambda ctx: brief)
    assert out == {**render_template(plc), "grounding": {"stripped": 2, "template_used": True}}


def test_llm_failure_falls_back_to_template(plc: Facts) -> None:
    template = render_template(plc)

    def fails(ctx: Any) -> Any:
        raise ProviderError("timeout")

    def crashes(ctx: Any) -> Any:
        raise RuntimeError("bug")

    for gen in (fails, crashes, lambda ctx: "plain text", lambda ctx: {"summary": "x"}):
        assert explain(plc, generate=gen) == template
    too_few = {**_good(plc), "why": ["Only one reason."]}
    assert explain(plc, generate=lambda ctx: too_few) == template
    too_long = {**_good(plc), "fix": "word " * 250}
    assert explain(plc, generate=lambda ctx: too_long) == template
