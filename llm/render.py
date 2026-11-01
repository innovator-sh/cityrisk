"""The per-asset brief: the template, always available, and the optional LLM behind it (P7-2, P7-4).

``render_template`` fills ``templates/brief.j2`` from a facts bundle (``engine.explain``). The
template prints only the bundle's display strings, so its numbers are grounded by construction
(D-705). ``explain`` tries the LLM when one is enabled, validates what it returns, and falls back
to the template when the LLM is off, fails, or needed more than one sentence stripped (§15).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from engine.explain import Facts
from llm import provider
from llm.validator import validate

log = logging.getLogger("cityrisk.llm")

TEMPLATES = Path(__file__).resolve().parent / "templates"
MAX_WORDS = 200  # research.md §15: the brief is at most 200 words
WHY_MIN, WHY_MAX = 3, 5  # research.md §15: three to five reasons

Brief = dict[str, Any]


_env = Environment(
    loader=FileSystemLoader(TEMPLATES),
    autoescape=False,  # plain text inside JSON; the dashboard renders it as text, never HTML
    trim_blocks=True,
    lstrip_blocks=True,
    undefined=StrictUndefined,
)


def render_template(facts: Facts) -> Brief:
    """``{summary, why, fix, grounding}`` from the template; ``grounding`` says nothing was cut."""
    out = _env.get_template("brief.j2").render(t=facts.text, d=facts.data)
    fields: dict[str, list[str]] = {"summary": [], "why": [], "fix": []}
    for line in out.splitlines():
        key, sep, body = line.partition(":")
        text = " ".join(body.split())
        if sep and key in fields and text:
            fields[key].append(text)
    return {
        "summary": " ".join(fields["summary"]),
        "why": fields["why"],
        "fix": " ".join(fields["fix"]),
        "grounding": {"stripped": 0, "template_used": True},
    }


def _shape(raw: Any) -> dict[str, Any] | None:
    """``{summary, why, fix}`` with the right types, or None."""
    if not isinstance(raw, dict) or set(raw) != {"summary", "why", "fix"}:
        return None
    s, why, fix = raw["summary"], raw["why"], raw["fix"]
    if not (isinstance(s, str) and isinstance(fix, str) and isinstance(why, list)):
        return None
    if not all(isinstance(w, str) for w in why):
        return None
    return {"summary": s.strip(), "why": [w.strip() for w in why], "fix": fix.strip()}


def _usable(brief: dict[str, Any]) -> bool:
    texts = [brief["summary"], *brief["why"], brief["fix"]]
    words = sum(len(t.split()) for t in texts)
    return (
        bool(brief["summary"] and brief["fix"])
        and WHY_MIN <= len(brief["why"]) <= WHY_MAX
        and (words <= MAX_WORDS)
    )


def explain(facts: Facts, generate: Callable[[dict[str, Any]], Any] | None = None) -> Brief:
    """The brief for one asset: the LLM's, validated, when it is on and stays grounded; else the
    template (§15). More than one stripped sentence, a failure, a refusal or a reply of the wrong
    shape or length all give the template; ``grounding`` says which was served."""
    template = render_template(facts)
    gen = generate or provider.generate
    try:
        raw = gen(facts.text)  # the display strings only (D-705)
    except provider.Disabled:
        return template
    except Exception as exc:  # an optional feature never breaks the route (D-708)
        log.warning("LLM explainer failed for %s, template used: %s", facts.asset_id, exc)
        return template
    shape = _shape(raw)
    if shape is None:
        log.warning("LLM explainer reply for %s has the wrong shape, template used", facts.asset_id)
        return template
    cleaned, stripped = validate(shape, facts.numbers, facts.ids)
    if stripped > 1:
        log.info("LLM brief for %s lost %d sentences, template used", facts.asset_id, stripped)
        return {**template, "grounding": {"stripped": stripped, "template_used": True}}
    if not _usable(cleaned):
        log.warning("LLM brief for %s is empty or out of bounds, template used", facts.asset_id)
        return template
    return {**cleaned, "grounding": {"stripped": stripped, "template_used": False}}
