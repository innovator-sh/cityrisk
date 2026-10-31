"""Deterministic read/write of city files (P1-B8; research.md §0.2 byte-identical outputs).

JSON: sorted keys, 2-space indent, LF, trailing newline. CSV: header from the model's field order,
``true``/``false`` for booleans, empty string for null, rows sorted by the caller. Floats are
rounded to ``FLOAT_DECIMALS`` before writing so repr noise never reaches a file. ``read_csv``
converts back to the exact types the strict pydantic models expect (models do not coerce).
"""

from __future__ import annotations

import csv
import io
import json
import types
import typing
from pathlib import Path
from typing import Any, get_args, get_origin

from pydantic import BaseModel

FLOAT_DECIMALS = 6


def _clean(value: Any) -> Any:
    if isinstance(value, float):
        rounded = round(value, FLOAT_DECIMALS)
        return 0.0 if rounded == 0 else rounded
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(v) for v in value]
    return value


def dumps_json(obj: Any) -> str:
    return json.dumps(_clean(obj), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dumps_json(obj), encoding="utf-8", newline="\n")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _cell(value: Any) -> str:
    value = _clean(value)
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def write_csv(path: Path, model: type[BaseModel], rows: list[dict[str, Any]]) -> None:
    fields = list(model.model_fields)
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(fields)
    for row in rows:
        writer.writerow([_cell(row.get(f)) for f in fields])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(buf.getvalue(), encoding="utf-8", newline="\n")


def _base_types(annotation: Any) -> tuple[Any, ...]:
    """Flatten Annotated/Optional/Union/Literal into the concrete Python types they allow."""
    origin = get_origin(annotation)
    if origin is typing.Annotated:
        return _base_types(get_args(annotation)[0])
    if origin in (typing.Union, types.UnionType):
        return tuple(t for a in get_args(annotation) for t in _base_types(a))
    if origin is typing.Literal:
        return tuple({type(a) for a in get_args(annotation)})
    return (annotation,)


def _convert(raw: str, annotation: Any) -> Any:
    allowed = _base_types(annotation)
    if raw == "" and type(None) in allowed:
        return None
    if bool in allowed:
        if raw not in ("true", "false"):
            raise ValueError(f"expected true/false, got {raw!r}")
        return raw == "true"
    if int in allowed and float not in allowed:
        return int(raw)
    if float in allowed:
        return float(raw)
    return raw


def read_csv(path: Path, model: type[BaseModel]) -> list[dict[str, Any]]:
    """Read rows typed for ``model`` (does not validate; call ``model.model_validate``)."""
    fields = model.model_fields
    with path.open(encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        return [
            {name: _convert(row[name], fields[name].annotation) for name in reader.fieldnames or []}
            for row in reader
        ]
