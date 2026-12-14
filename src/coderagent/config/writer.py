"""Writing the user level configuration file.

The project level file is never written: it is in the repository. The writing
never calls the model: a configuration that does not work yet is worth writing
down, to be fixed later.

The settings of a model do not live here: the model layer keeps them in a
file of its own, and the agent writes none of them. What is written here is
the name of the model the agent calls — a configuration of the layer, or the
name of a model — what the agent knows of a model — what it takes — and the
permissions.
"""

from pathlib import Path
from typing import Any

import yaml

from coderagent.config.schema import PURPOSES, PermissionConfig
from coderagent.paths import config_home
from coderagent.tools.permissions import NETWORK_POLICIES, PermissionMode

PERMISSION_MODES = [mode.value for mode in PermissionMode]
"""The permission modes the browser can choose from."""

PERMISSION_FIELDS = ("mode", "deny_paths", "include_dirs", "network")
"""The permission settings that live directly under `permissions:`."""


def user_config_path() -> Path:
    """The configuration file of the user."""
    return config_home() / "config.yaml"


def _keep(model: dict, key: str, value: Any, default: Any) -> None:
    """Write a setting, or drop it when it is the default."""
    if value == default:
        model.pop(key, None)
    else:
        model[key] = value


def write_user_capability(model: str, modality: str, supported: bool) -> Path:
    """Remember what a model takes, in the user level configuration file.

    A project does not say what the model of the user takes, so this is written
    to the file of the user: the next session reads it and does not ask again.
    """
    path = user_config_path()
    data = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}
    if not isinstance(data, dict):
        data = {}
    section = data.get("model")
    if not isinstance(section, dict):
        section = {}
    capabilities = section.get("capabilities")
    if not isinstance(capabilities, dict):
        capabilities = {}
    takes = capabilities.get(model)
    if not isinstance(takes, dict):
        takes = {}
    capabilities[model] = {**takes, modality: bool(supported)}
    section["capabilities"] = capabilities
    data["model"] = section
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return path


def write_user_model(name: str) -> Path:
    """The model of the session, named in the file of the user.

    The name may be a configuration of the model layer, or the name of a
    model: the layer resolves it when the model is called. The agent writes
    the name and nothing else: the settings of a model belong to the layer,
    and the file of the layer is never written here.
    """
    path = user_config_path()
    data = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}
    if not isinstance(data, dict):
        data = {}
    model = data.get("model")
    if not isinstance(model, dict):
        model = {}
    model["model_name"] = name.strip()
    data["model"] = model
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return path


def write_user_routing(routing: dict, review_model: str, known: list[str]) -> Path:
    """The routing of the purposes and the model of the review, written down.

    The routing is a choice among the configurations of the model layer: a name
    the layer does not know is refused, because a model the layer does not know
    is not one the agent may call.

    The other sections of the file are kept as they are: the capabilities of a
    model and the permissions live there too.
    """
    for purpose, name in routing.items():
        if purpose not in PURPOSES:
            raise ValueError(f"unknown purpose '{purpose}'. Use one of: {', '.join(PURPOSES)}.")
        if name and name not in known:
            raise ValueError(f"'{name}' is not a configuration of the model layer.")
    if review_model and review_model not in known:
        raise ValueError(f"'{review_model}' is not a configuration of the model layer.")

    path = user_config_path()
    data = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}
    if not isinstance(data, dict):
        data = {}
    model = data.get("model")
    if not isinstance(model, dict):
        model = {}
    _keep(model, "routing", {str(purpose): str(name) for purpose, name in routing.items() if name}, {})
    _keep(model, "review_model", review_model.strip(), "")
    if model:
        data["model"] = model
    else:
        data.pop("model", None)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return path


def write_user_permissions(payload: dict) -> Path:
    """Merge the permission settings into the user level configuration file.

    The rules are not touched: they are edited by the approvals of the chat
    page, not here. A setting that is the shipped default is not written at
    all, so that a later change of the default reaches the user who never
    touched it.
    """
    path = user_config_path()
    data = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}
    if not isinstance(data, dict):
        data = {}
    permissions = data.get("permissions")
    if not isinstance(permissions, dict):
        permissions = {}
    defaults = PermissionConfig().model_dump()

    mode = payload.get("mode")
    if isinstance(mode, str) and mode.strip():
        if mode.strip() not in PERMISSION_MODES:
            raise ValueError(f"unknown permission mode '{mode}'")
        _keep(permissions, "mode", mode.strip(), defaults["mode"])
    for field in ("deny_paths", "include_dirs"):
        values = payload.get(field)
        if isinstance(values, list):
            _keep(permissions, field, [str(value).strip() for value in values if str(value).strip()], defaults[field])
    network = payload.get("network")
    if isinstance(network, str) and network.strip():
        if network.strip() not in NETWORK_POLICIES:
            raise ValueError(f"unknown network policy '{network}'")
        _keep(permissions, "network", network.strip(), defaults["network"])

    if permissions:
        data["permissions"] = permissions
    else:
        data.pop("permissions", None)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return path
