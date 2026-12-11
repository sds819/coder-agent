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

from coderagent_models.check import check_litellm_config
from coderagent_models.litellm import litellm_version
from coderagent_models.provider import PROVIDERS, env_var
from coderagent_models.settings import ModelSettings, effective_of, hint, key_of, key_source, key_text
from coderagent_models.switcher import entries as switched_entries
from coderagent_models.switcher import model_name as switched_model
from coderagent_models.version import __version__

PACKAGE_NAME = "model-access"
"""The name of the distribution on PyPI. The import name is `coderagent_models`."""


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
        "aliases": check_litellm_config(str(settings.litellm_config or "")),
        "switcher": {"model": switched_model(), "entries": sorted(switched_entries())},
    }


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
    if aliases.get("path"):
        lines.append(f"aliases: {aliases['path']} ({len(aliases.get('aliases') or [])} aliases)")
    if not aliases.get("ok", True):
        lines.append(f"aliases: {aliases.get('error', '')}")
    if switcher.get("model"):
        lines.append(f"switcher: {switcher['model']}")
    keys = report.get("keys") or []
    lines.append("keys: " + (", ".join(f"{key['provider']} ({key['env']})" for key in keys) or "(none)"))
    return "\n".join(lines)
