"""The settings of the model: the layers merged, the secrets taken out.

The terminal, the terminal interface and the browser all show the same eight
things: the name of the model, the provider, the address, whether a key is
set, where the key comes from and how many times a call is tried at most.

The half that does not need the configuration of the agent lives in
`models_access.settings`: the name, the address, the key and the
parameters. What is left here is the reading of the file of the user.
"""

from pathlib import Path
from typing import Any

from models_access.backends import LiteLLMBackend
from models_access.settings import (
    api_base_of,
    effective_for,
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

from coderagent.config.loader import load_config
from coderagent.config.schema import ModelConfig

__all__ = [
    "api_base_of",
    "backend_of",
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


def backend_of(config: ModelConfig, name: str) -> LiteLLMBackend:
    """The backend of a model: its own settings in the registry, or the ones of the session."""
    entry = config.models.get(name) or {}
    resolved = effective_for(name, config, entry)
    return LiteLLMBackend(
        resolved["model_name"],
        model_kwargs=resolved["model_kwargs"],
        litellm_config=resolved["litellm_config"],
        reasoning_effort=resolved["reasoning_effort"],
        max_retries=resolved["max_retries"],
        set_cache_control=entry["set_cache_control"] if "set_cache_control" in entry else config.set_cache_control,
    )


def effective_model(cwd: Path, overrides: dict) -> dict:
    """The model of a run: the layers merged, with the overrides applied."""
    return effective_of(load_config([], cwd=cwd).model, overrides)


def model_view(cwd: Path) -> dict[str, Any]:
    """The settings of the model of a directory, with the secrets taken out."""
    return model_view_of(load_config([], cwd=cwd).model)
