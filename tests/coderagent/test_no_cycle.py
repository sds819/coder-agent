"""The models and the core of the agent do not import each other.

The two used to: the gateway of the models wanted the protocol of a backend,
and the protocol wanted the event of a stream. The event lives in
`coderagent_models` now, so neither side has to reach the other.

The asymmetry that kept it from blowing up was a matter of luck. This test
makes it a rule.
"""

import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src" / "coderagent"


def _imports(package: str) -> list[str]:
    """Every module the package imports, in every form of the import."""
    names = []
    for path in sorted((SRC / package).rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                names.append(node.module)
                # `from coderagent import models` reaches the models as well.
                names.extend(f"{node.module}.{alias.name}" for alias in node.names)
    return names


def test_the_models_do_not_import_the_core():
    assert [name for name in _imports("models") if name.startswith("coderagent.core")] == []


def test_the_core_does_not_import_the_models():
    assert [name for name in _imports("core") if name.startswith("coderagent.models")] == []
