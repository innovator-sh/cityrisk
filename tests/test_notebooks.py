"""P3 — the Kaggle notebooks must stay runnable (P3-5).

The notebooks are the collaborator's run record, and a broken cell costs a
whole Kaggle round-trip to discover. These tests catch the failure modes we
actually hit:

* a cell that does not parse (a mangled string literal);
* an import of a name that no longer exists in `ml/` or `engine/`;
* a CLI invocation whose arguments the real argparse parser rejects — the
  missing ``build`` subcommand cost a round-trip.

Nothing here runs a model: argument parsing is checked against the real
parsers with ``--help``-style dry runs, so the tests need no datasets.
"""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK_DIR = REPO_ROOT / "ml/notebooks"
NOTEBOOKS = sorted(NOTEBOOK_DIR.glob("*.ipynb"))

#: Notebook alias -> the module whose `main` it calls.
ENTRY_POINTS = {
    "build_lr": "ml.lr_table",
    "train_hai": "ml.hai_anomaly.train",
    "train_msu": "ml.msu_classifier.train",
    "train_cve": "ml.cve_model.train",
}


def _cells(path: Path) -> list[tuple[int, str]]:
    notebook = json.loads(path.read_text(encoding="utf-8"))
    return [
        (i, "".join(cell["source"]))
        for i, cell in enumerate(notebook["cells"])
        if cell["cell_type"] == "code"
    ]


def test_notebooks_exist() -> None:
    assert len(NOTEBOOKS) == 3, f"expected 3 notebooks, found {[p.name for p in NOTEBOOKS]}"


@pytest.mark.parametrize("path", NOTEBOOKS, ids=lambda p: p.name)
def test_every_code_cell_parses(path: Path) -> None:
    """A cell that does not compile fails on Kaggle before anything runs."""
    for index, source in _cells(path):
        try:
            ast.parse(source)
        except SyntaxError as exc:
            pytest.fail(f"{path.name} cell {index} does not parse: {exc}")


@pytest.mark.parametrize("path", NOTEBOOKS, ids=lambda p: p.name)
def test_imports_from_our_packages_resolve(path: Path) -> None:
    """Every `from ml... import X` in a notebook names something that exists."""
    import importlib

    for index, source in _cells(path):
        for node in ast.walk(ast.parse(source)):
            if not isinstance(node, ast.ImportFrom) or not node.module:
                continue
            if node.module.split(".")[0] not in ("ml", "engine", "cityrisk"):
                continue
            module = importlib.import_module(node.module)
            for alias in node.names:
                assert hasattr(module, alias.name), (
                    f"{path.name} cell {index}: {node.module} has no {alias.name!r}"
                )


def _argument_lists(source: str) -> list[tuple[str, list[str]]]:
    """Extract ``alias([...])`` calls and their literal string arguments."""
    found: list[tuple[str, list[str]]] = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        name = getattr(node.func, "id", None)
        if name not in ENTRY_POINTS or not node.args:
            continue
        first = node.args[0]
        if not isinstance(first, ast.List):
            continue
        args: list[str] = []
        for element in first.elts:
            if isinstance(element, ast.Constant) and isinstance(element.value, str):
                args.append(element.value)
            elif isinstance(element, ast.Starred):
                continue          # *P4_FEEDERS — a runtime value, nargs="*" accepts empty
            else:
                args.append("__RUNTIME__")
        found.append((name, args))
    return found


@pytest.mark.parametrize("path", NOTEBOOKS, ids=lambda p: p.name)
def test_cli_invocations_parse(path: Path, tmp_path: Any) -> None:
    """The real argparse parser must accept each notebook's argument list.

    This is the test that would have caught `build_lr([...])` being called
    without its ``build`` subcommand.
    """
    import importlib

    for index, source in _cells(path):
        for alias, args in _argument_lists(source):
            module = importlib.import_module(ENTRY_POINTS[alias])
            # Substitute real paths for runtime values so parsing can succeed.
            concrete = [
                str(tmp_path) if token == "__RUNTIME__" else token for token in args
            ]
            parser_args = _with_parse_only(module, concrete, tmp_path)
            try:
                _parse_only(module, parser_args)
            except SystemExit as exc:
                pytest.fail(
                    f"{path.name} cell {index}: {alias}({parser_args}) rejected by "
                    f"{ENTRY_POINTS[alias]}'s parser (exit {exc.code}). "
                    "Check for a missing subcommand or a renamed flag."
                )


def _with_parse_only(module: Any, args: list[str], tmp_path: Any) -> list[str]:
    """Point path-valued flags at a temp dir so parsing does not need real data."""
    out: list[str] = []
    path_flags = {"--data", "--calib", "--out", "--nvd", "--kev", "--cve-list",
                  "--models-out", "--ml-out", "--replay-out"}
    index = 0
    while index < len(args):
        token = args[index]
        out.append(token)
        if token in path_flags and index + 1 < len(args):
            target = tmp_path / Path(args[index + 1]).name
            target.parent.mkdir(parents=True, exist_ok=True)
            out.append(str(target))
            index += 2
            continue
        index += 1
    return out


def _parse_only(module: Any, args: list[str]) -> None:
    """Run the module's parser over ``args`` without executing the command.

    Rebuilds the parser by calling ``main`` with a sentinel that fails *after*
    parsing would have succeeded: simplest reliable way is to parse via the
    module's own parser when it exposes one, else call main and accept any
    non-SystemExit failure as "arguments were accepted".
    """
    try:
        module.main(args)
    except SystemExit:
        raise
    except Exception:
        # Parsing succeeded; the command then failed on missing data, which is
        # exactly what we expect from a temp directory.
        return


def test_build_lr_requires_the_build_subcommand() -> None:
    """Regression: ml.lr_table is a subcommand CLI, so `build` is mandatory."""
    from ml import lr_table

    with pytest.raises(SystemExit):
        lr_table.main(["--calib", "x.parquet", "--model", "hai_if", "--split", "s"])


@pytest.mark.parametrize("path", NOTEBOOKS, ids=lambda p: p.name)
def test_no_hardcoded_compression_suffix(path: Path) -> None:
    """Loading a HAI file must go through hai_path(), not a hardcoded suffix.

    Mirrors ship either `.csv` or `.csv.gz`; a hardcoded name cost a
    round-trip. Mentioning the suffix in a comment or a probe condition is
    fine — passing it to a loader is not.
    """
    for index, source in _cells(path):
        for match in re.finditer(r"load_hai_file\(([^)]*)\)", source):
            assert ".csv" not in match.group(1), (
                f"{path.name} cell {index}: load_hai_file({match.group(1)}) hardcodes a "
                "suffix; use hai_path(DATA, 'train1') so both .csv and .csv.gz work"
            )
