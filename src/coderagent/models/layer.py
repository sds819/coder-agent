"""The configurations of the model layer: the ones that are there, and the one in effect.

The layer keeps its configurations in a file of its own: the name of a model,
the address, the key and the parameters of the call. The agent writes no
configuration of a model: it chooses among the ones the layer already has, and
the choice goes into the file of the layer.
"""

from pathlib import Path
from typing import Any

from models_access import config as layer_config
from models_access.diagnose import effective, models_view
from models_access.provider import provider_of
from models_access.settings import effective_for

CARRIED_FIELDS = ("litellm_config", "reasoning_effort", "max_retries", "set_cache_control")
"""The fields of a configuration that the layer writes as they are."""

SECRET_FIELDS = ("api_key", "api_base")
"""The fields that have a name of their own: they are not parameters of the call."""


def configurations(model) -> list[dict[str, Any]]:
    """Every configuration of the layer: what it is, and whether it is the one in effect.

    The model in effect comes first, then the ones of the registry of the layer.
    A key is never in here: only whether there is one, and where it comes from.

    When no configuration of the registry is the one in effect, the model of the
    session is: it is the one the file of the layer names.
    """
    default = effective(model)
    active = _active(model, default)
    return [
        {**view, "active": view["name"] == active or (not active and view.get("source") == "session")}
        for view in models_view(model, default)
    ]


def _active(model, default: dict) -> str:
    """The name of the configuration that is in effect: the one the file of the layer names."""
    wanted = str(default.get("requested") or "")
    for name, entry in (model.models or {}).items():
        if effective_for(name, model, entry).get("requested") == wanted:
            return name
    return ""


def active_of(model) -> str:
    """The name of the configuration that is in effect, empty when the file names none."""
    return _active(model, effective(model))


def activate(name: str, model=None) -> Path:
    """Make the configuration `name` the one in effect: the file of the layer says so.

    The file belongs to the layer: it is written with the words of the layer,
    and the settings of the user stay as they are. A configuration says what it
    is; what it does not say, the session says.

    The model of the session is not a configuration: it is the model itself.
    Making it the one in effect writes it into the file of the layer, so that
    the next session uses it even when this one was started with another one.
    """
    entry = layer_config.models().get(name) or _entry_of_the_session(name, model)
    if entry is None:
        raise ValueError(f"there is no configuration named '{name}'")
    current = layer_config.read()
    payload: dict[str, Any] = {"model_kwargs": _kwargs(entry)}
    if entry.get("model_name"):
        payload["model_name"] = entry["model_name"]
    payload["api_base"] = entry.get("api_base") or current.get("api_base", "")
    payload["api_key"] = entry.get("api_key") or _key_that_fits(entry, current)
    for field in CARRIED_FIELDS:
        if field in entry:
            payload[field] = entry[field]
    return layer_config.write(payload)


def _entry_of_the_session(name: str, model) -> dict[str, Any] | None:
    """The model of the session, as an entry: the model itself, not a configuration.

    It has no name of its own: the file of the layer may name it, and then it
    is the model in effect.
    """
    if model is None:
        return None
    default = effective(model)
    if name not in {str(default.get("requested") or ""), str(default.get("model_name") or "")}:
        return None
    return {"model_name": name, "api_base": str(model.api_base or "")}


def _key_that_fits(entry: dict, current: dict) -> str:
    """The key of the user, when it is the key of the vendor of the configuration too.

    A key belongs to its vendor: the key of one vendor is never sent to
    another one. The key of the environment of the new vendor is then the one
    that is used.
    """
    key = str(current.get("api_key") or "")
    if not key:
        return ""
    vendor = provider_of(str(entry.get("model_name") or ""), str(entry.get("api_base") or ""))
    other = provider_of(str(current.get("model_name") or ""), str(current.get("api_base") or ""))
    if vendor == other:
        return key
    address = str(current.get("api_base") or "")
    """A relay has one key for every model it serves: the address says so."""
    served = str(entry.get("api_base") or "") or address
    return key if address and served == address else ""


def _kwargs(entry: dict) -> dict[str, Any]:
    """The parameters of the call: the ones of the user, and the ones of the configuration.

    The key and the address have fields of their own: a key that hides in the
    parameters belongs to a vendor, and the vendor of a model is not the vendor
    of another one.
    """
    kwargs = {
        key: value for key, value in (layer_config.read().get("model_kwargs") or {}).items() if key not in SECRET_FIELDS
    }
    kwargs.update(entry.get("model_kwargs") or {})
    return kwargs
