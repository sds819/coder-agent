"""The keys of the models, from the files of the user and from cc-switch.

The layer stands on its own: it does not import the coding agent. It does know
where the coding agent keeps its files, though, and a user who put a key
there expects the layer to find it.

The order is the one of the coding agent: the shell of the user comes first,
then the files of the user, and last cc-switch — the program that switches the
relay of a client. What cc-switch has selected fills the gaps and overwrites
nothing.
"""

import os
from pathlib import Path

from models_access.paths import config_home, model_home
from models_access.switcher import apply as apply_switcher


def _entries(path: Path) -> dict[str, str]:
    """The name and the value of every line of a file of the environment."""
    if not path.is_file():
        return {}
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, _, value = line.partition("=")
        values[name.strip()] = value.strip().strip('"').strip("'")
    return values


def load_env() -> None:
    """Put the keys of the models into the environment."""
    for path in (model_home() / ".env", config_home() / ".env"):
        for name, value in _entries(path).items():
            if value:
                os.environ.setdefault(name, value)
    apply_switcher()
