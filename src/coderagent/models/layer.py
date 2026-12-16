"""The configurations of the model layer: the ones that are there, and the one in effect.

The layer keeps its configurations in a file of its own: the name of a model,
the address, the key and the parameters of the call. The agent writes no
configuration of a model: it chooses among the ones the layer already has, and
the choice goes into the file of the agent, which names a configuration of the
layer. The layer resolves the name when the model is called.
"""

from pathlib import Path
from typing import Any

from models_access import config as layer_config
from models_access.diagnose import state_of, states, view
from models_access.settings import effective_for


def missing(cwd: Path) -> bool:
    """Whether the model of the session cannot be called yet.

    A model needs an address or a key: without one of them there is nothing
    to call, and the settings of the model have to be written first.
    """
    from coderagent.models.settings import model_view

    view_of_the_model = model_view(cwd)
    return not (view_of_the_model["api_base"] or view_of_the_model["api_key_set"])


def configurations(model) -> list[dict[str, Any]]:
    """Every configuration of the layer: what it is, and whether it is the one in effect.

    The model of the layer comes first, then the ones of its registry. A key is
    never in here: only whether there is one, and where it comes from.

    The one in effect is the one the file of the agent names. A name that the
    layer does not know is shown all the same: it is the model the agent calls,
    and it is not lost silently.
    """
    choice = str(model.model_name or "")
    known = states()
    plain = _layer_name()
    rows = [_row(model, plain, "session", known)] if plain else []
    rows += [_row(model, name, "registry", known) for name in sorted(model.models or {}) if name != plain]
    if choice and not any(row["name"] == choice for row in rows):
        rows.append(_row(model, choice, "agent", known))
    return [{**row, "active": row["name"] == choice} for row in rows]


def active_of(model) -> str:
    """The name of the configuration that is in effect: the one the file of the agent names."""
    return str(model.model_name or "")


def _row(model, name: str, source: str, known: dict[str, bool]) -> dict[str, Any]:
    """One configuration of the table: what it is, and whether it answered the last time."""
    entry = (model.models or {}).get(name) or {}
    row = view(name, effective_for(name, model, entry), source)
    row["state"] = state_of(name, known)
    return row


def _layer_name() -> str:
    """The name of the model of the layer: the file of the layer says it."""
    return str(layer_config.read().get("model_name") or "")
