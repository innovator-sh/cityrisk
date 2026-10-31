"""The per-asset brief: the template, always available, and the optional LLM behind it (P7-2, P7-4).

``render_template`` fills ``templates/brief.j2`` from a facts bundle (``engine.explain``). The
template prints only the bundle's display strings, so its numbers are grounded by construction
(D-705). ``explain`` tries the LLM when one is enabled, validates what it returns, and falls back
to the template when the LLM is off, fails, or needed more than one sentence stripped (§15).
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from engine.explain import Facts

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
