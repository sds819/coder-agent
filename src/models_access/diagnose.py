"""Is this layer of the model usable? The answer, without a secret in it.

The layer knows three things that nobody else knows: which version of it is
installed, which version of litellm sits under it, and where the key of a model
comes from. This module puts them into one table.

The table never holds the value of a key: only whether there is one, where it
comes from, and the last four characters of it.
"""

import os
import platform
from dataclasses import dataclass, field
from typing import Any

from models_access.check import check_litellm_config
from models_access.litellm import litellm_version
from models_access.provider import PROVIDERS, env_var
from models_access.settings import ModelSettings, effective_for, effective_of, hint, key_of, key_source, key_text
from models_access.state import state_of, states
from models_access.switcher import entries as switched_entries
from models_access.switcher import model_name as switched_model
from models_access.version import __version__

PACKAGE_NAME = "model-access"
"""The name of the distribution on PyPI. The import name is `models_access`."""


@dataclass
class Settings:
    """The seven things the access layer needs to know, and nothing else."""

    model_name: str = ""
    model_kwargs: dict = field(default_factory=dict)
    api_key: str = ""
    api_base: str = ""
    litellm_config: str = ""
    reasoning_effort: str = ""
    max_retries: int = 0
    models: dict = field(default_factory=dict)
    """The registry of the models: every model by name, with the fields it knows."""


def effective(model: ModelSettings | None = None) -> dict:
    """The model as it would be called: the name, the address, the key, the parameters.

    The model that cc-switch has selected is the one that is used when the
    caller names none.
    """
    settings = model or Settings()
    name = str(settings.model_name or "").strip() or switched_model()
    return effective_of(settings, {"model_name": name})


def _keys() -> list[dict[str, Any]]:
    """The keys that the environment has: the name of the variable, never its value."""
    return [
        {"provider": provider, "env": env_var(provider), "set": True}
        for provider in sorted(PROVIDERS)
        if os.getenv(env_var(provider), "")
    ]


def view(name: str, resolved: dict, source: str) -> dict[str, Any]:
    """One model of the table: what it is, where it goes, whether it has a key."""
    kwargs = resolved.get("model_kwargs") or {}
    provider = str(resolved.get("provider") or "")
    own_key = str(kwargs.get("api_key") or "")
    key = own_key or key_of(resolved)
    return {
        "name": name,
        "model_name": str(resolved.get("model_name") or ""),
        "provider": provider,
        "api_base": str(kwargs.get("api_base") or ""),
        "api_key_set": bool(key),
        "api_key_hint": hint(key),
        "key_source": key_source(own_key, provider),
        "key_env": env_var(provider),
        "source": source,
    }


def models_view(settings: ModelSettings, default: dict) -> list[dict[str, Any]]:
    """Every model the layer knows: the one of the session, and the ones of the registry.

    The table never holds the value of a key: only whether there is one, where
    it comes from, and the last four characters of it.
    """
    name = str(default.get("requested") or default.get("model_name") or "")
    views = [view(name, default, "session")]
    registry = getattr(settings, "models", {}) or {}
    for entry_name in sorted(registry):
        if entry_name == name:
            """The model of the session is already in the table."""
            continue
        resolved = effective_for(entry_name, settings, registry.get(entry_name) or {})
        views.append(view(entry_name, resolved, "registry"))
    known = states()
    for entry in views:
        entry["state"] = state_of(str(entry.get("name") or ""), known)
    return views


def status(model: ModelSettings | None = None) -> dict[str, Any]:
    """The state of the layer: the versions, the keys, the files, the model."""
    settings = model or Settings()
    resolved = effective(settings)
    provider = str(resolved.get("provider") or "")
    own_key = str((resolved.get("model_kwargs") or {}).get("api_key") or "")
    """The key that comes with the settings. The one of the environment is found later."""
    key = own_key or key_of(resolved)
    return {
        "package": {"name": PACKAGE_NAME, "version": __version__},
        "python": platform.python_version(),
        "litellm": litellm_version(),
        "providers": sorted(PROVIDERS),
        "keys": _keys(),
        "model": {
            "model_name": str(resolved.get("model_name") or ""),
            "provider": provider,
            "api_base": str((resolved.get("model_kwargs") or {}).get("api_base") or ""),
            "api_key_set": bool(key),
            "api_key_hint": hint(key),
            "key_source": key_source(own_key, provider),
            "key_env": env_var(provider),
        },
        "models": models_view(settings, resolved),
        "aliases": check_litellm_config(str(settings.litellm_config or "")),
        "switcher": {"model": switched_model(), "entries": sorted(switched_entries())},
    }


def models_text(models: list[dict[str, Any]]) -> str:
    """Every model of the layer, one line each: where it goes and whether it has a key."""
    return "\n".join(
        f"  {entry.get('name', '')}: {entry.get('model_name', '')}"
        f" ({entry.get('api_base') or 'no address'}, {key_text(entry)}{_state_text(entry)})"
        for entry in models
    )


def _state_text(entry: dict[str, Any]) -> str:
    """The state of a model, as the terminal says it: "ok", "fail", or nothing at all."""
    state = str(entry.get("state") or "")
    return f", {state}" if state else ""


def text(report: dict) -> str:
    """The state of the layer, as the terminal shows it."""
    package = report.get("package") or {}
    litellm = report.get("litellm") or {}
    model = report.get("model") or {}
    aliases = report.get("aliases") or {}
    switcher = report.get("switcher") or {}
    lines = [
        f"package: {package.get('name', '')} {package.get('version', '')}",
        f"python: {report.get('python', '')}",
        f"litellm: {litellm.get('version', '') or 'not installed'}",
    ]
    if model.get("model_name"):
        lines += [
            f"model: {model['model_name']}",
            f"provider: {model.get('provider') or '(none)'}",
            f"api base: {model.get('api_base') or '(none)'}",
            f"api key: {key_text(model)}",
        ]
    models = report.get("models") or []
    if models:
        lines.append("models:")
        lines.extend(models_text(models).splitlines())
    if aliases.get("path"):
        lines.append(f"aliases: {aliases['path']} ({len(aliases.get('aliases') or [])} aliases)")
    if not aliases.get("ok", True):
        lines.append(f"aliases: {aliases.get('error', '')}")
    if switcher.get("model"):
        lines.append(f"switcher: {switcher['model']}")
    keys = report.get("keys") or []
    lines.append("keys: " + (", ".join(f"{key['provider']} ({key['env']})" for key in keys) or "(none)"))
    return "\n".join(lines)
