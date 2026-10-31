"""P2: engine/ is pure: it imports nothing from api/, web/, llm/, ml/ (research.md §4.2), nor from
the dev-time feeds/ and generator/ packages."""

from __future__ import annotations

import ast
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[1] / "engine"
FORBIDDEN = ("api", "web", "llm", "ml", "feeds", "generator")
ALLOWED_THIRD_PARTY = {"numpy", "scipy", "networkx", "pydantic"}


def _imports(path: Path) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module)
    return names


def test_engine_imports_nothing_forbidden() -> None:
    bad = {
        f"{p.name}: {m}"
        for p in ENGINE.glob("*.py")
        for m in _imports(p)
        if m.split(".")[0] in FORBIDDEN
    }
    assert not bad


def test_engine_third_party_imports_are_allowed() -> None:
    import sys

    stdlib = set(sys.stdlib_module_names)
    for p in ENGINE.glob("*.py"):
        for m in _imports(p):
            root = m.split(".")[0]
            assert root in stdlib | ALLOWED_THIRD_PARTY | {"engine", "cityrisk", "__future__"}, (
                f"{p.name} imports {m}"
            )
