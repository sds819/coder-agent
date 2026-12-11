"""The model access layer: which vendor a model is, and where its key is.

This package stands on its own: it does not import the coding agent, so
another system can take it, vendor it, or depend on it. The rule is kept by
`tests/coderagent_models/test_standalone.py`.

What it knows:

- `provider`: which vendor a model belongs to, which key it uses and which
  endpoint it is spoken to.
- `litellm_config`: the file of the aliases of litellm.
- `switcher`: the relay that cc-switch has selected.
- `settings`: the name, the address, the key and the parameters of a model.
"""

from coderagent_models.litellm_config import deployments, locate
from coderagent_models.litellm_config import resolve as resolve_alias
from coderagent_models.paths import config_home
from coderagent_models.provider import (
    BASE_VARS,
    FAMILIES,
    PROVIDERS,
    env_base,
    env_key,
    env_var,
    join,
    normalize,
    provider_of,
    split,
)
from coderagent_models.settings import (
    ModelSettings,
    api_base_of,
    effective_of,
    env_api_key,
    hint,
    join_name,
    key_of,
    key_source,
    key_text,
    model_view_of,
    view_text,
)

__all__ = [
    "BASE_VARS",
    "FAMILIES",
    "ModelSettings",
    "PROVIDERS",
    "api_base_of",
    "config_home",
    "deployments",
    "effective_of",
    "env_api_key",
    "env_base",
    "env_key",
    "env_var",
    "hint",
    "join",
    "join_name",
    "key_of",
    "key_source",
    "key_text",
    "locate",
    "model_view_of",
    "normalize",
    "provider_of",
    "resolve_alias",
    "split",
    "view_text",
]
