"""P7-3: the number and identifier validator (llm/validator.py; research.md §15; D-031, D-705)."""

from __future__ import annotations

from pathlib import Path

import pytest

from cityrisk.config import load_assumptions
from engine.attack_mc import top_paths
from engine.explain import Facts, build_facts
from engine.likelihood import confidence
from engine.risk import evaluate, gateway_values, urgency_bands
from engine.state import CityState
from llm.render import render_template
from llm.validator import split_sentences, validate

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def plc() -> Facts:
    """WTR-004, the unpatchable water PLC: a KEV CVE, a 4-hop path, hospitals downstream."""
    s = CityState.from_dir(ROOT / "data" / "city" / "baseline", load_assumptions())
    risk = evaluate(s)
    g = gateway_values(s, risk.trials, risk.seed)
    u = urgency_bands(g.G, s.assumptions)
    c = [confidence(a, s.vulns[a.asset_id], s.traces[i]) for i, a in enumerate(s.assets)]
    return build_facts(s, risk, g, u, c, "WTR-004", top_paths(s, "WTR-004", 3))


def _v(text: str, f: Facts) -> tuple[str, int]:
    out, n = validate(text, f.numbers, f.ids)
    assert isinstance(out, str)
    return out, n


def test_fake_number_stripped(plc: Facts) -> None:
    """research.md §15: a made-up "12,000 beds" sentence goes, a true one stays."""
    true = f"Its chance of compromise is {plc.text['p']}."
    out, n = _v(f"{true} It serves 12,000 beds.", plc)
    assert (out, n) == (true, 1)


def test_true_ids_kept(plc: Facts) -> None:
    """A true sentence citing the asset's KEV CVE and an ATT&CK ID on its path survives (D-031):
    the digits inside identifiers are not quantities."""
    text = "CVE-2023-6448 on WTR-004 has been on the CISA list since 2023-12-11, reached via T0886."
    assert _v(text, plc) == (text, 0)


def test_unknown_id_stripped(plc: Facts) -> None:
    out, n = _v("CVE-2021-44228 is also present on WTR-004. It needs a fix.", plc)
    assert (out, n) == ("It needs a fix.", 1)
    assert _v("It links to HLT-099.", plc) == ("", 1)
    assert _v("See §6.1 of the guidelines.", plc) == ("", 1)  # no section ref in the facts


def test_percentile_label_needs_a_band(plc: Facts) -> None:
    """P50 is an identifier: without a cached band the facts carry none, so it is stripped."""
    assert plc.text["p_band"] is None
    assert _v(f"Its P50 is {plc.text['p']}.", plc) == ("", 1)


def test_numbers_must_match_their_display_form(plc: Facts) -> None:
    g = plc.text["g"]  # e.g. "4.1 M"
    assert _v(f"Securing it removes {g} PHE.", plc)[1] == 0
    assert _v("Securing it removes 4,100,000 PHE.", plc)[1] == 1  # same quantity, other form
    assert _v(f"It ranks {plc.text['rank']}.", plc)[1] == 0  # trailing full stop is punctuation


def test_structured_output(plc: Facts) -> None:
    brief = {
        "summary": f"WTR-004 has a {plc.text['p']} chance. It costs 99 lives.",
        "why": ["It sits in the field-device layer.", "It has 7,777 users.", "Confidence Medium."],
        "fix": f"Compensate in {plc.text['fix']['hours']} h of work.",
    }
    out, n = validate(brief, plc.numbers, plc.ids)
    assert n == 2
    assert out == {
        "summary": f"WTR-004 has a {plc.text['p']} chance.",
        "why": ["It sits in the field-device layer.", "Confidence Medium."],
        "fix": brief["fix"],
    }


def test_bare_json_numbers_are_dropped(plc: Facts) -> None:
    """An LLM that returns a number outside text is not trusted with it either."""
    out, n = validate({"summary": "Fine.", "p": 0.43, "ok": True}, plc.numbers, plc.ids)
    assert (out, n) == ({"summary": "Fine.", "ok": True}, 1)


def test_template_passes_unchanged(plc: Facts) -> None:
    brief = render_template(plc)
    body = {k: brief[k] for k in ("summary", "why", "fix")}
    assert validate(body, plc.numbers, plc.ids) == (body, 0)


def test_sentence_split_keeps_decimals_and_ids() -> None:
    text = "It removes 4.1 M PHE. Its path uses T0866.001 and CVE-2023-6448! Done? Yes."
    assert split_sentences(text) == [
        "It removes 4.1 M PHE.",
        "Its path uses T0866.001 and CVE-2023-6448!",
        "Done?",
        "Yes.",
    ]


def test_validator_hardening(plc: Facts) -> None:
    """D-709: suffix, sign, number words, non-ASCII numerals and letter-glued digits."""
    g = plc.text["g"]  # "4.1 M"
    assert _v(f"Securing it removes {g} PHE.", plc)[1] == 0
    assert _v(f"Securing it removes {g.replace(' ', '')} PHE.", plc)[1] == 0  # "4.1M" reads alike
    assert _v(f"Securing it removes {g.replace('M', 'B')} PHE.", plc)[1] == 1  # other magnitude
    share = plc.text["g_share"]
    assert _v(f"City risk falls by {share}.", plc)[1] == 0
    assert _v(f"City risk rises by -{share}.", plc)[1] == 1  # a sign the facts do not carry
    assert _v("Twelve hospitals lose water within a day.", plc)[1] == 1
    assert _v("It affects 1 million people.", plc)[1] == 1
    assert _v("Half of the city loses water.", plc)[1] == 1
    assert _v("½ of the city loses water.", plc)[1] == 1
    assert _v("It runs iec104 and s7comm.", plc)[1] == 0  # digits inside words are not quantities
    assert _v("Pumps 5-10 stop.", plc)[1] == 1
