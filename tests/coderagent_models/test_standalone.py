"""The model access layer stands on its own.

The point of the package is that another system can take it. That only works
as long as the package does not reach back into the coding agent: the moment
it imports `coderagent`, it needs the whole agent to work, and that is the
thing this package is meant to avoid.
"""

import ast
from pathlib import Path

import coderagent_models

PACKAGE = Path(coderagent_models.__file__).parent
"""The package as it was installed: the source tree, or a wheel."""
TESTS = Path(__file__).resolve().parent
FORBIDDEN = "coderagent"
"""The package of the coding agent. The access layer must not need it."""


def _imported(path: Path) -> list[str]:
    """The modules the file imports, whatever the form of the import."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.append(node.module)
    return names


def test_the_package_does_not_import_the_coding_agent():
    assert [
        f"{path.name}: {name}"
        for path in sorted(PACKAGE.rglob("*.py"))
        for name in _imported(path)
        if name.split(".")[0] == FORBIDDEN
    ] == []


def test_the_package_is_not_empty():
    assert [path.name for path in PACKAGE.rglob("*.py")] != []


def test_the_tests_of_the_package_do_not_need_the_coding_agent():
    """The tests of a package that stands on its own do not need the agent either."""
    assert [
        f"{path.name}: {name}"
        for path in sorted(TESTS.rglob("*.py"))
        for name in _imported(path)
        if name.split(".")[0] == FORBIDDEN
    ] == []
