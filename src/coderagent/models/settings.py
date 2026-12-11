"""The settings of the model: the layers merged, the secrets taken out.

The terminal, the terminal interface and the browser all show the same eight
things: the name of the model, the provider, the address, whether a key is
set, where the key comes from and how many times a call is tried at most.

The half that does not need the configuration of the agent lives in
`coderagent_models.settings`: the name, the address, the key and the
parameters. What is left here is the reading of the file of the user.
"""

from pathlib import Path
from typing import Any

from coderagent.config.loader import load_config
from coderagent_models.litellm_config import resolve as resolve_alias
from coderagent_models.provider import env_base
from coderagent_models.settings import (
    api_base_of,
    effective_of,
    env_api_key,
    hint,
    join_name,
    key_of,
    key_source,
    key_text,
    model_view_of,
    provider_of,
    view_text,
)

__all__ = [
    "api_base_of",
    "effective_api_key",
    "effective_model",
    "effective_of",
    "env_api_key",
    "hint",
    "join_name",
    "key_of",
    "key_source",
    "key_text",
    "model_view",
    "model_view_of",
    "provider_of",
    "view_text",
]
"""The old path of the moved half: the names still resolve, the code lives in the new package."""


def effective_model(cwd: Path, overrides: dict) -> dict:
    """The model of a run: the layers merged, with the overrides applied."""
    return effective_of(load_config([], cwd=cwd).model, overrides)


def effective_api_key(cwd: Path) -> str:
    """The key the agent would use: the one of the settings, the one of the alias or the one of the environment."""
    config = load_config([], cwd=cwd)
    name, params = resolve_alias(config.model.litellm_config, config.model.model_name)
    base = str(
        config.model.api_base or config.model.model_kwargs.get("api_base") or params.get("api_base") or env_base(name)
    )
    key = (
        config.model.api_key
        or config.model.model_kwargs.get("api_key")
        or params.get("api_key")
        or env_api_key(name, base)
    )
    return str(key or "")


def model_view(cwd: Path) -> dict[str, Any]:
    """The settings of the model of a directory, with the secrets taken out."""
    return model_view_of(load_config([], cwd=cwd).model)
