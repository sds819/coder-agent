"""The state of a model: whether the last try-out of it answered.

The state is not a setting: it is the answer of the last call, and it changes
on its own. It lives in a file of the layer of its own, so that the file of
the settings stays about settings.

A model that was never tried out has no state: it is not known whether it
works.
"""

from pathlib import Path

import yaml

from models_access.paths import model_home

FILE_NAME = "states.yaml"
"""The name of the file of the states, in the home of the layer."""


def states_path() -> Path:
    """The file of the states of the models."""
    return model_home() / FILE_NAME


def states() -> dict[str, bool]:
    """The state of every model that was tried out: its name, and whether it answered."""
    path = states_path()
    if not path.exists():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        return {}
    return {str(name): bool(value) for name, value in data.items()}


def set_state(name: str, ok: bool) -> Path:
    """The state of a model, after a try-out.

    It is written down, so that the page of tomorrow still knows how the model
    answered today.
    """
    if not name:
        """A model without a name has no state of its own."""
        return states_path()
    data = states()
    data[name] = ok
    path = states_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=True, allow_unicode=True), encoding="utf-8")
    return path


def state_of(name: str, known: dict[str, bool] | None = None) -> str:
    """The state of a model: "ok", "fail", or "" when nobody tried it out."""
    states_known = states() if known is None else known
    if name not in states_known:
        return ""
    return "ok" if states_known[name] else "fail"
