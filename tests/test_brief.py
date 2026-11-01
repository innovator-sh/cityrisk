"""P7-2: the template brief (llm/templates/brief.j2; research.md §15; D-705)."""

from __future__ import annotations

from pathlib import Path

import pytest

from cityrisk.config import load_assumptions
from engine.attack_mc import top_paths
from engine.explain import Facts, build_facts, mask_ids, tokens
from engine.likelihood import confidence
from engine.risk import evaluate, gateway_values, urgency_bands
from engine.state import CityState
from llm.render import MAX_WORDS, render_template

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def all_facts() -> dict[str, Facts]:
    s = CityState.from_dir(ROOT / "data" / "city" / "baseline", load_assumptions())
    risk = evaluate(s)
    g = gateway_values(s, risk.trials, risk.seed)
    u = urgency_bands(g.G, s.assumptions)
    c = [confidence(a, s.vulns[a.asset_id], s.traces[i]) for i, a in enumerate(s.assets)]
    return {aid: build_facts(s, risk, g, u, c, aid, top_paths(s, aid, 3)) for aid in s.ids}


def _texts(brief: dict[str, object]) -> list[str]:
    return [str(brief["summary"]), *brief["why"], str(brief["fix"])]  # type: ignore[misc]


def test_every_asset_brief_is_grounded(all_facts: dict[str, Facts]) -> None:
    """Every number and identifier in every brief comes from the facts (D-705)."""
    for aid, f in all_facts.items():
        brief = render_template(f)
        for text in _texts(brief):
            assert tokens(text) <= f.numbers, (aid, text, tokens(text) - f.numbers)
            assert set(mask_ids(text)[1]) <= f.ids, (aid, text)


def test_brief_shape(all_facts: dict[str, Facts]) -> None:
    for aid, f in all_facts.items():
        brief = render_template(f)
        assert set(brief) == {"summary", "why", "fix", "grounding"}
        assert brief["grounding"] == {"stripped": 0, "template_used": True}
        assert 3 <= len(brief["why"]) <= 5, aid  # type: ignore[arg-type]
        assert all(t and "  " not in t and t == t.strip() for t in _texts(brief)), aid
        words = sum(len(t.split()) for t in _texts(brief))
        assert words <= MAX_WORDS, (aid, words)


def test_narrative_assets(all_facts: dict[str, Facts]) -> None:
    gw = render_template(all_facts["PWR-001"])
    assert "PWR-001" in gw["summary"] and "47.9%" in gw["summary"]  # type: ignore[operator]
    assert "entry point" in " ".join(gw["why"])  # type: ignore[arg-type]
    plc = render_template(all_facts["WTR-004"])
    why = " ".join(plc["why"])  # type: ignore[arg-type]
    assert "CVE-2023-6448 (since 2023-12-11)" in why
    assert "PWR-001 → PWR-002 → WTR-002 → WTR-004" in why
    assert "hospitals" in why
    assert str(plc["fix"]).startswith("Cannot patch CVE-2023-6448 on WTR-004 (OT rule")
    assert "Compensate instead: require multi-factor sign-in" in str(plc["fix"])


def test_decoy_brief_says_it_can_wait(all_facts: dict[str, Facts]) -> None:
    """The CVSS-10 mail server: a high score, not on the exploited list, little city risk."""
    f = all_facts["ITS-001"]
    brief = render_template(f)
    assert "CVSS 10.0" in " ".join(brief["why"])  # type: ignore[arg-type]
    assert "0.0%" in str(brief["summary"])


def test_unreachable_asset(all_facts: dict[str, Facts]) -> None:
    brief = render_template(all_facts["HLT-002"])
    assert "would not lower city risk" in str(brief["summary"])
    assert "No attack path reaches it" in " ".join(brief["why"])  # type: ignore[arg-type]


def test_band_brief_is_grounded_for_every_asset() -> None:
    """D-710: with a cached band, every brief still validates, and the band is labelled as the
    uncertainty run's own numbers."""
    from engine.provenance import Badge
    from engine.uncertainty import uncertainty
    from llm.validator import validate

    s = CityState.from_dir(ROOT / "data" / "city" / "baseline", load_assumptions())
    risk = evaluate(s)
    g = gateway_values(s, risk.trials, risk.seed)
    u = urgency_bands(g.G, s.assumptions)
    c = [confidence(a, s.vulns[a.asset_id], s.traces[i]) for i, a in enumerate(s.assets)]
    band = uncertainty(s)
    for i, aid in enumerate(s.ids):
        lo, mid, hi = (float(v) for v in band.P[:, i])
        f = build_facts(
            s, risk, g, u, c, aid, top_paths(s, aid, 3), ((lo, mid, hi), Badge("GRAPH", "b"))
        )
        brief = render_template(f)
        body = {k: brief[k] for k in ("summary", "why", "fix")}
        assert validate(body, f.numbers, f.ids) == (body, 0), aid
        assert "(uncertainty run: P10 " in str(brief["summary"]), aid
