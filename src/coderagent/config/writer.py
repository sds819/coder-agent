"""Writing the user level configuration file.

The project level file is never written: it is in the repository. The writing
never calls the model: a configuration that does not work yet is worth writing
down, to be fixed later.

The settings of a model do not live here: the model layer keeps them in a
file of its own. What is written here is what the agent does with a model —
the routing of the purposes — and the permissions.
"""

from pathlib import Path
from typing import Any

import yaml
from models_access import config as layer_config

from coderagent.config.loader import DEFAULTS_PATH
from coderagent.config.schema import PURPOSES, ModelConfig, PermissionConfig, check_routing_rule
from coderagent.paths import config_home
from coderagent.tools.permissions import NETWORK_POLICIES, PermissionMode

PERMISSION_MODES = [mode.value for mode in PermissionMode]
"""The permission modes the browser can choose from."""

PERMISSION_FIELDS = ("mode", "deny_paths", "include_dirs", "network")
"""The permission settings that live directly under `permissions:`."""

LAYER_FIELDS = (
    "provider",
    "model_name",
    "litellm_config",
    "api_base",
    "api_key",
    "max_retries",
    "set_cache_control",
    "reasoning_effort",
    "verbosity",
    "model_kwargs",
)
"""The settings of the model that belong to the layer: they are written to its file."""

AGENT_FIELDS = ("review_model", "routing", "routing_rules")
"""The settings of the model that belong to the agent: they stay in the file of the user."""


def user_config_path() -> Path:
    """The configuration file of the user."""
    return config_home() / "config.yaml"


def _default_model() -> dict[str, Any]:
    """The model settings of a fresh installation: the ones the user never wrote.

    A setting that is this one is not written to the user file: the shipped
    default may change, and a user who never touched the setting must get the
    new one.
    """
    defaults = yaml.safe_load(DEFAULTS_PATH.read_text(encoding="utf-8")) or {}
    return {**ModelConfig().model_dump(), **(defaults.get("model") or {})}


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


def write_user_model(payload: dict) -> Path:
    """The settings of the model, written down.

    The layer keeps the settings of a model in a file of its own: the name,
    the address, the key and the parameters of the call. What the agent does
    with a model — the routing of the purposes — is the agent's own business
    and stays in the file of the user.

    The project level file is never written: it is in the repository. The
    sections of the file of the user that are not about the model are kept as
    they are.
    """
    layer = {key: value for key, value in payload.items() if key in LAYER_FIELDS}
    agent = {key: value for key, value in payload.items() if key in AGENT_FIELDS}
    path = layer_config.write(layer) if layer else layer_config.settings_path()
    """The path of the file the settings of the model are in."""
    if agent:
        """The routing of the agent goes to the file of the user."""
        agent_path = _write_agent_model(agent)
        if not layer:
            path = agent_path
    return path


def _write_agent_model(payload: dict) -> Path:
    """The settings of the model that belong to the agent, in the file of the user.

    A setting that is the shipped default is not written at all, so that a
    later change of the default reaches the user who never touched it.
    """
    path = user_config_path()
    data = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}
    if not isinstance(data, dict):
        data = {}
    model = data.get("model")
    if not isinstance(model, dict):
        model = {}
    defaults = _default_model()

    routing = payload.get("routing")
    if isinstance(routing, dict):
        for purpose in routing:
            if purpose not in PURPOSES:
                raise ValueError(f"unknown purpose '{purpose}'. Use one of: {', '.join(PURPOSES)}.")
        _keep(model, "routing", {str(key): str(value) for key, value in routing.items()}, defaults["routing"])
    rules = payload.get("routing_rules")
    if isinstance(rules, list):
        for rule in rules:
            if isinstance(rule, dict):
                check_routing_rule(rule)
        _keep(model, "routing_rules", [rule for rule in rules if isinstance(rule, dict)], defaults["routing_rules"])
    review = payload.get("review_model")
    if isinstance(review, str):
        _keep(model, "review_model", review.strip(), defaults["review_model"])

    if model:
        data["model"] = model
    else:
        data.pop("model", None)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return path
