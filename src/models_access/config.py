"""The settings of the layer: the file that keeps them.

The layer keeps the settings of a model in a file of its own: the name, the
address, the key, the file of the aliases and the parameters of the call. The
file belongs to the layer, so every system that takes the package finds the
same settings. The coding agent reads it as one more layer of its own
configuration; it does not have to know the format, because the format is
here.

Only the settings of the access layer live here. What a system does with a
model — the routing of the purposes, what a model takes — belongs to that
system and stays in its own files.
"""

from pathlib import Path
from typing import Any

import yaml

from models_access.call import check_reserved
from models_access.diagnose import Settings
from models_access.paths import config_home
from models_access.reasoning import EFFORTS
from models_access.settings import api_base_of, join_name
from models_access.verbosity import VERBOSITIES

FILE_NAME = "model-access.yaml"
"""The name of the file of the settings, in the home of the user."""

FIELDS = (
    "model_name",
    "api_base",
    "api_key",
    "litellm_config",
    "max_retries",
    "reasoning_effort",
    "verbosity",
    "set_cache_control",
    "model_kwargs",
)
"""The settings of the layer. A field that is not one of them is not read."""

DEFAULTS = {"max_retries": 3}
"""The settings that have a default. A setting that is the default is not written.

The default may change, and a user who never touched the setting must get the
new one.
"""


def settings_path() -> Path:
    """The file of the settings of the layer."""
    return config_home() / FILE_NAME


def read() -> dict[str, Any]:
    """The settings that are written down. A file that is not there is empty.

    Only the settings of the layer are read, and only the ones that make
    sense: a number that is not a number is not a setting.
    """
    path = settings_path()
    if not path.exists():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return {}
    values = {key: value for key, value in data.items() if key in FIELDS}
    if "max_retries" in values:
        try:
            values["max_retries"] = int(values["max_retries"])
        except (TypeError, ValueError):
            values.pop("max_retries")
    if "model_kwargs" in values and not isinstance(values["model_kwargs"], dict):
        values.pop("model_kwargs")
    return values


def write(payload: dict) -> Path:
    """The settings of the layer, written down.

    Only what the payload says is touched: a key that is not given keeps the
    one that is set, an empty key takes it away. A setting that is the default
    is not written at all.
    """
    data = read()
    aliases = payload.get("litellm_config")
    alias_path = (
        aliases.strip() if isinstance(aliases, str) and aliases.strip() else str(data.get("litellm_config") or "")
    )
    if isinstance(aliases, str):
        if aliases.strip():
            data["litellm_config"] = aliases.strip()
        else:
            data.pop("litellm_config", None)
    name = payload.get("model_name")
    if isinstance(name, str):
        provider = payload.get("provider")
        joined = join_name(provider if isinstance(provider, str) else "", name, alias_path)
        if joined:
            data["model_name"] = joined
        else:
            data.pop("model_name", None)
    base = payload.get("api_base")
    if isinstance(base, str):
        if base.strip():
            data["api_base"] = api_base_of(base)
        else:
            data.pop("api_base", None)
    key = payload.get("api_key")
    if isinstance(key, str):
        if key.strip():
            data["api_key"] = key.strip()
        else:
            data.pop("api_key", None)
    retries = payload.get("max_retries")
    if retries is not None and str(retries).strip():
        try:
            value = int(retries)
        except (TypeError, ValueError):
            value = None
        if value is not None:
            if value == DEFAULTS["max_retries"]:
                data.pop("max_retries", None)
            else:
                data["max_retries"] = value
    for field, allowed in (("reasoning_effort", EFFORTS), ("verbosity", VERBOSITIES)):
        value = payload.get(field)
        if isinstance(value, str):
            if value.strip():
                if value.strip() not in allowed:
                    raise ValueError(f"unknown {field} '{value}'. Use one of: {', '.join(allowed)}.")
                data[field] = value.strip()
            else:
                data.pop(field, None)
    cache = payload.get("set_cache_control")
    if cache is not None:
        if cache:
            data["set_cache_control"] = cache
        else:
            data.pop("set_cache_control", None)
    kwargs = payload.get("model_kwargs")
    if isinstance(kwargs, dict):
        check_reserved(kwargs)
        """The parameters of the call belong to the caller: the file may not break it."""
        data["model_kwargs"] = {key: value for key, value in kwargs.items() if key not in ("api_key", "api_base")}

    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return path


def settings() -> Settings:
    """The settings of the file, as the access layer takes them."""
    data = read()
    return Settings(
        model_name=str(data.get("model_name") or ""),
        model_kwargs=dict(data.get("model_kwargs") or {}),
        api_key=str(data.get("api_key") or ""),
        api_base=str(data.get("api_base") or ""),
        litellm_config=str(data.get("litellm_config") or ""),
        reasoning_effort=str(data.get("reasoning_effort") or ""),
        max_retries=int(data.get("max_retries") or DEFAULTS["max_retries"]),
    )
