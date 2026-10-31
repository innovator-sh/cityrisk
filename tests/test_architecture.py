"""P2: engine/ is pure (research.md §4.2). Neither engine/ nor anything it imports transitively
from the repo's own packages may import api/, web/, llm/, ml/, or the dev-time feeds/ and
generator/ packages. Relative imports are resolved; modules are located with importlib."""

from __future__ import annotations

import ast
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN = {"api", "web", "llm", "ml", "feeds", "generator"}
FIRST_PARTY = {"engine", "cityrisk"}
ALLOWED_THIRD_PARTY = {"numpy", "scipy", "networkx", "pydantic", "yaml"}


def _module_file(name: str) -> Path | None:
    spec = importlib.util.find_spec(name)
    return Path(spec.origin) if spec and spec.origin and spec.origin.endswith(".py") else None


def _imports(name: str, path: Path) -> set[str]:
    package = name if path.name == "__init__.py" else name.rpartition(".")[0]
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package.rsplit(".", node.level - 1)[0] if node.level > 1 else package
                found.add(f"{base}.{node.module}" if node.module else base)
            elif node.module:
                found.add(node.module)
    return found


def _closure() -> dict[str, set[str]]:
    """First-party module -> its imports, for engine/ and everything it reaches in the repo."""
    todo = [f"engine.{p.stem}" for p in (ROOT / "engine").glob("*.py") if p.stem != "__init__"]
    seen: dict[str, set[str]] = {}
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        path = _module_file(name)
        if path is None:
            continue
        seen[name] = _imports(name, path)
        todo += [m for m in seen[name] if m.split(".")[0] in FIRST_PARTY]
    return seen


def test_engine_imports_nothing_forbidden_transitively() -> None:
    bad = {
        f"{mod}: {imp}"
        for mod, imps in _closure().items()
        for imp in imps
        if imp.split(".")[0] in FORBIDDEN
    }
    assert not bad


def test_engine_third_party_imports_are_allowed() -> None:
    allowed = set(sys.stdlib_module_names) | ALLOWED_THIRD_PARTY | FIRST_PARTY | {"__future__"}
    bad = {
        f"{mod}: {imp}"
        for mod, imps in _closure().items()
        for imp in imps
        if imp.split(".")[0] not in allowed
    }
    assert not bad


def test_closure_reaches_cityrisk() -> None:
    assert any(m.startswith("cityrisk.") for m in _closure())


API_FORBIDDEN = {"generator", "feeds", "ml"}  # dev-time code and model training (D-025)
API_ALLOWED_ML = {"ml.replay"}  # reads pre-scored parquet only: no model is loaded (P5-1, D-025)


def test_api_imports_no_dev_time_or_training_code() -> None:
    """P4: api/ wraps engine/ and cityrisk/; never the generator, the feed fetchers or ml/,
    except ml.replay (replay over pre-scored files, P5-1)."""
    bad, seen = [], set()
    for path in sorted((ROOT / "api").rglob("*.py")):
        rel = path.relative_to(ROOT).with_suffix("")
        name = ".".join(rel.parts).removesuffix(".__init__")
        seen |= {imp.split(".")[0] for imp in _imports(name, path)}
        bad += [
            f"{name}: {imp}"
            for imp in _imports(name, path)
            if imp.split(".")[0] in API_FORBIDDEN and imp not in API_ALLOWED_ML
        ]
    assert not bad
    assert {"engine", "cityrisk", "fastapi"} <= seen  # the scan really read the API


def test_replay_module_loads_no_model_libraries() -> None:
    """The one ml/ module the API may import must not pull in scikit-learn, xgboost or joblib."""
    path = ROOT / "ml" / "replay.py"
    imports = {imp.split(".")[0] for imp in _imports("ml.replay", path)}
    assert not imports & {"sklearn", "xgboost", "joblib", "shap", "torch"}
    assert not {i for i in _imports("ml.replay", path) if i.startswith("ml.") and i != "ml.replay"}
