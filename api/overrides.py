"""Session assumption overrides: the editable table, its bounds, and applying a change (P4; D-402).

Keys are dotted paths to numeric leaves of ``config/assumptions.yaml`` (``mfa_factor``,
``entry_weight.ot``, ``lr_clip.1``). Bounds come from the pydantic model's JSON schema, so the
table can never disagree with validation. Keys with no upper bound in the schema get an API bound of
``API_HEADROOM`` x the configured value (D-411), which is also the slider range the table reports.
Keys that set the size of the computation, or that the response headers report, are read-only
(``LOCKED``). Values must be finite. Nothing here writes the YAML.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from pydantic import ValidationError

from cityrisk.config import Assumptions, load_assumption_notes

LOCKED = frozenset(
    {
        "seed",  # fixes every random stream; reported in X-CityRisk-Seed
        "profile",  # fixes the city size and trial count; reported in X-CityRisk-Profile
        "horizon_hours",
        "cascade_step_hours",
        "mc_trials",
        "mc_trials_report",
        "max_hops",
        "lr_bins",
        "lr_window_ticks",
        "uncertainty.outer_draws",
        "uncertainty.inner_trials",
        "planner.candidate_cap",
    }
)


API_HEADROOM = 10.0  # unbounded keys accept up to 10x their configured value (D-411)


class OverrideError(ValueError):
    """A rejected override; the message is safe to return to the client."""


@dataclass(frozen=True)
class Bound:
    minimum: float | None
    maximum: float | None
    min_exclusive: bool
    max_exclusive: bool
    api_max: bool = False  # maximum is the API headroom bound, not the schema's


def _is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def flatten(a: Assumptions) -> dict[str, int | float]:
    """Every numeric leaf of the assumptions, by dotted key, in file order."""
    out: dict[str, int | float] = {}

    def walk(prefix: str, value: Any) -> None:
        if isinstance(value, Mapping):
            for k, v in value.items():
                walk(f"{prefix}.{k}" if prefix else str(k), v)
        elif isinstance(value, list | tuple):
            for i, v in enumerate(value):
                walk(f"{prefix}.{i}", v)
        elif _is_number(value):
            out[prefix] = value

    walk("", a.model_dump())
    return out


@lru_cache(maxsize=1)
def _schema() -> dict[str, Any]:
    return Assumptions.model_json_schema()


def bound(key: str) -> Bound:
    """The schema bound for a dotted key (resolving $ref, dict values and tuple items)."""
    schema = _schema()
    node: dict[str, Any] = schema
    for part in key.split("."):
        if "$ref" in node:
            node = schema["$defs"][node["$ref"].rsplit("/", 1)[-1]]
        if "properties" in node and part in node["properties"]:
            node = node["properties"][part]
        elif "additionalProperties" in node:
            node = node["additionalProperties"]
        elif "prefixItems" in node:
            node = node["prefixItems"][int(part)]
        else:
            raise KeyError(key)
        if "$ref" in node:
            node = schema["$defs"][node["$ref"].rsplit("/", 1)[-1]]
    lo = node.get("minimum", node.get("exclusiveMinimum"))
    hi = node.get("maximum", node.get("exclusiveMaximum"))
    return Bound(lo, hi, "exclusiveMinimum" in node, "exclusiveMaximum" in node)


def effective_bound(key: str, default: float) -> Bound:
    """The schema bound, plus ``API_HEADROOM`` x default where the schema has no maximum."""
    b = bound(key)
    if b.maximum is None and default > 0:
        return Bound(b.minimum, API_HEADROOM * default, b.min_exclusive, False, api_max=True)
    return b


@lru_cache(maxsize=1)
def notes() -> dict[str, str]:
    return load_assumption_notes()


def note(key: str) -> str | None:
    """The badge text from assumptions.yaml; keys inside a flow mapping share the parent's note."""
    parts = key.split(".")
    for n in range(len(parts), 0, -1):
        text = notes().get(".".join(parts[:n]))
        if text:
            return text
    return None


def _set(data: dict[str, Any], key: str, value: int | float) -> None:
    parts = key.split(".")
    node: Any = data
    for part in parts[:-1]:
        child = node[int(part)] if isinstance(node, list) else node[part]
        if isinstance(child, tuple):
            child = list(child)
            if isinstance(node, list):
                node[int(part)] = child
            else:
                node[part] = child
        node = child
    last = parts[-1]
    if isinstance(node, list):
        node[int(last)] = value
    else:
        node[last] = value


def apply_overrides(base: Assumptions, overrides: Mapping[str, Any]) -> Assumptions:
    """``base`` with the overrides applied and re-validated; raises ``OverrideError``."""
    if not overrides:
        return base
    leaves = flatten(base)
    data = base.model_dump()
    for key, value in sorted(overrides.items()):
        if key in LOCKED:
            raise OverrideError(f"{key!r} is read-only through the API (defects.md D-402)")
        if key not in leaves:
            raise OverrideError(f"unknown assumption key {key!r}")
        if not _is_number(value):
            raise OverrideError(f"{key!r} must be a number, got {value!r}")
        try:
            as_float = float(value)
        except OverflowError:  # an int beyond float range, e.g. 10**400
            raise OverrideError(f"{key!r} must be a finite number") from None
        if not math.isfinite(as_float):
            raise OverrideError(f"{key!r} must be a finite number")
        if isinstance(leaves[key], int):
            if not as_float.is_integer():
                raise OverrideError(f"{key!r} must be a whole number, got {value!r}")
            value = int(as_float)
        else:
            value = as_float
        b = effective_bound(key, leaves[key])
        if b.api_max and b.maximum is not None and value > b.maximum:
            raise OverrideError(
                f"{key!r} must be <= {b.maximum:g} ({API_HEADROOM:g} x the configured value)"
            )
        _set(data, key, value)
    try:
        return Assumptions.model_validate(data)
    except ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(p) for p in first["loc"]) or "assumptions"
        raise OverrideError(f"{where}: {first['msg']}") from None
