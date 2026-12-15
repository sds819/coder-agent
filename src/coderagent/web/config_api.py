"""The permission settings, as the browser sees them.

The settings of the model have their own modules now: `models_access.settings`
holds them, `coderagent.config.writer` writes them and `models_access.check`
tries them out. The state of that layer is `models_access.diagnose`.
"""

from pathlib import Path
from typing import Any

from models_access.config import settings_path
from models_access.diagnose import status
from models_access.provider import PROVIDERS

from coderagent.config.loader import config_layers, load_config
from coderagent.config.writer import NETWORK_POLICIES, PERMISSION_FIELDS, PERMISSION_MODES

ENV_KEYS = PROVIDERS
"""The environment variable of the key of a provider. The name of the model says which provider it is."""


def _permission_of(layer: dict) -> dict:
    permissions = layer.get("permissions")
    return permissions if isinstance(permissions, dict) else {}


def _permission_source(layers: list[tuple[str, dict]], field: str) -> str:
    """The layer the setting comes from, the last one that defines it."""
    source = "defaults"
    for name, layer in layers:
        if field in _permission_of(layer):
            source = name
    return source


def model_status_view(cwd: Path) -> dict[str, Any]:
    """The state of the model layer, as the browser sees it.

    The layer knows its own version, the version of litellm under it and where
    the key of the model comes from. The key itself is not in there.
    """
    return status(load_config([], cwd=cwd).model)


def _active(model, configurations: list[dict[str, Any]]) -> str:
    """The name of the configuration in effect: the one the file of the agent names."""
    from coderagent.models import layer

    return layer.active_of(model) or (configurations[0]["name"] if configurations else "")


def models_view(cwd: Path) -> dict[str, Any]:
    """The configurations of the model layer, as the browser sees them.

    The layer keeps them in a file of its own: the model in effect, and the
    ones of its registry. The key of a model is never in here.
    """
    from coderagent.models import layer

    model = load_config([], cwd=cwd).model
    configurations = layer.configurations(model)
    return {
        "models": configurations,
        "active": _active(model, configurations),
        "path": str(settings_path()),
    }


def routing_view(cwd: Path) -> dict[str, Any]:
    """The routing of the purposes, and the models the page offers.

    The routing is the business of the agent, and it lives in the file of the
    user. The page offers the configurations of the model layer: a name that is
    in the file and is not one of them is shown as unknown, and the layer
    resolves it when the model is called.

    The `main` of the routing is the model in effect: it is not a purpose to
    route. A file that names one anyway is kept working, but the page says
    that it is not used.
    """
    from coderagent.config.schema import PURPOSES
    from coderagent.config.writer import user_config_path
    from coderagent.models import layer

    model = load_config([], cwd=cwd).model
    configurations = layer.configurations(model)
    known = [entry["name"] for entry in configurations if entry["source"] != "agent"]
    """The configurations the page offers: the name the agent has for itself is
    not one of them."""
    used = {str(name) for purpose, name in model.routing.items() if purpose != "main"}
    if model.review_model:
        used.add(model.review_model)
    return {
        "purposes": list(PURPOSES),
        "routing": {purpose: name for purpose, name in model.routing.items() if purpose != "main"},
        "active": _active(model, configurations),
        "ignored_main": model.routing.get("main", ""),
        "review_model": model.review_model,
        "models": known,
        "unknown": sorted(name for name in used if name not in known),
        "path": str(user_config_path()),
    }


def permissions_view(cwd: Path, *, server_mode: str = "") -> dict[str, Any]:
    """The permission settings, as the browser sees them.

    `server_mode` is the mode the server was started with. It wins over the
    files, so it is what the page shows and what the user has to be told about.
    """
    layers = config_layers(cwd)
    permissions = load_config([], cwd=cwd).permissions
    source = {field: _permission_source(layers, field) for field in PERMISSION_FIELDS}
    if server_mode:
        source["mode"] = "server"
    return {
        "mode": server_mode or permissions.mode,
        "modes": list(PERMISSION_MODES),
        "deny_paths": list(permissions.deny_paths),
        "include_dirs": list(permissions.include_dirs),
        "network": permissions.network,
        "networks": list(NETWORK_POLICIES),
        "source": source,
        "server_mode": server_mode,
    }
