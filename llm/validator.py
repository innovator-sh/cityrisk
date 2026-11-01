"""The validator every generated brief passes through (P7-3; research.md §15, §0.2).

An LLM never produces numbers: a sentence survives only if every identifier in it is one the
facts name and every number in it is one the facts print. Identifiers are masked first, so the
digits in ``CVE-2023-6448`` or ``T0883`` are not read as quantities (D-031). The tokenizer is
``engine.explain``'s, the same one that built ``numbers`` (D-705).
"""

from __future__ import annotations

import re
from collections.abc import Set
from typing import Any

from engine.explain import mask_ids, tokens

# A sentence ends at . ! or ? followed by whitespace: "4.1 M" and "T0866.001" do not split.
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def split_sentences(text: str) -> list[str]:
    return [s for s in SENTENCE_END.split(text.strip()) if s]


def grounded(sentence: str, numbers: Set[str], ids: Set[str]) -> bool:
    """True when every identifier and every number in ``sentence`` comes from the facts."""
    _, found = mask_ids(sentence)
    return all(x in ids for x in found) and tokens(sentence) <= numbers


def validate(obj: Any, numbers: Set[str], ids: Set[str]) -> tuple[Any, int]:
    """(cleaned, stripped_count). Strings lose their ungrounded sentences; lists and dicts are
    cleaned item by item and lose items left empty; a bare number is dropped (an LLM is not
    trusted with numbers outside text either). Booleans and None pass through."""
    if isinstance(obj, str):
        parts = split_sentences(obj)
        kept = [s for s in parts if grounded(s, numbers, ids)]
        return " ".join(kept), len(parts) - len(kept)
    if isinstance(obj, bool) or obj is None:
        return obj, 0
    if isinstance(obj, int | float):
        return None, 1
    if isinstance(obj, list):
        out_list: list[Any] = []
        stripped = 0
        for item in obj:
            clean, n = validate(item, numbers, ids)
            stripped += n
            if not _empty(clean, item):
                out_list.append(clean)
        return out_list, stripped
    if isinstance(obj, dict):
        out_dict: dict[str, Any] = {}
        stripped = 0
        for key, item in obj.items():
            clean, n = validate(item, numbers, ids)
            stripped += n
            if not _empty(clean, item) or isinstance(item, str | list):
                out_dict[key] = clean  # a text or list field stays, possibly empty
        return out_dict, stripped
    raise TypeError(f"cannot validate {type(obj).__name__}")


def _empty(clean: Any, original: Any) -> bool:
    """An item the validator emptied (a list item left with no sentence, a dropped number)."""
    if original is None:
        return False
    return clean is None or clean == "" or clean == [] or clean == {}
