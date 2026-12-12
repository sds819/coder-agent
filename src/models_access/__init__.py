"""The model layer of the coding agent: how a model is reached and how it is called.

This package stands on its own: it does not import the coding agent, so
another system can take it, vendor it, or depend on it. The rule is kept by
`tests/models_access/test_standalone.py`.

What it knows:

- `provider`: which vendor a model belongs to, which key it uses and which
  endpoint it is spoken to.
- `litellm_config`: the file of the aliases of litellm.
- `switcher`: the relay that cc-switch has selected.
- `env`: the keys of the models, from the files of the user and from cc-switch.
- `settings`: the name, the address, the key and the parameters of a model.
- `diagnose`: the state of the layer, for the users that took it alone.
- `backends`: the call to the model, its retries and its cache control.
- `streaming`: the events of an answer that arrives in pieces.
- `gateway`: the bookkeeping of the calls of one model.
"""

from models_access.backends import LiteLLMBackend, has_price, is_auth_error, priced_name
from models_access.diagnose import status
from models_access.env import load_env
from models_access.exceptions import FormatError, InterruptAgentFlow
from models_access.gateway import ModelGateway, is_context_overflow
from models_access.litellm import litellm_loaded, litellm_module, warm_up_litellm
from models_access.litellm_config import deployments, locate
from models_access.litellm_config import resolve as resolve_alias
from models_access.paths import config_home, model_home
from models_access.protocols import ModelBackend
from models_access.provider import (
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
from models_access.settings import (
    ModelSettings,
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
    view_text,
)
from models_access.streaming import ModelEvent, message_from_events
from models_access.version import __version__

__all__ = [
    "BASE_VARS",
    "FAMILIES",
    "FormatError",
    "InterruptAgentFlow",
    "LiteLLMBackend",
    "ModelBackend",
    "ModelEvent",
    "ModelGateway",
    "ModelSettings",
    "PROVIDERS",
    "__version__",
    "api_base_of",
    "config_home",
    "deployments",
    "effective_for",
    "effective_of",
    "env_api_key",
    "env_base",
    "env_key",
    "env_var",
    "has_price",
    "hint",
    "is_auth_error",
    "is_context_overflow",
    "join",
    "join_name",
    "key_of",
    "key_source",
    "key_text",
    "litellm_loaded",
    "litellm_module",
    "load_env",
    "locate",
    "message_from_events",
    "model_home",
    "model_view_of",
    "normalize",
    "priced_name",
    "provider_of",
    "resolve_alias",
    "split",
    "status",
    "view_text",
    "warm_up_litellm",
]
