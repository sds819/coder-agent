"""The model layer of the coding agent: how a model is reached and how it is called.

This package stands on its own: it does not import the coding agent, so
another system can take it, vendor it, or depend on it. The rule is kept by
`tests/coderagent_models/test_standalone.py`.

What it knows:

- `provider`: which vendor a model belongs to, which key it uses and which
  endpoint it is spoken to.
- `litellm_config`: the file of the aliases of litellm.
- `switcher`: the relay that cc-switch has selected.
- `settings`: the name, the address, the key and the parameters of a model.
- `diagnose`: the state of the layer, for the users that took it alone.
- `backends`: the call to the model, its retries and its cache control.
- `streaming`: the events of an answer that arrives in pieces.
- `gateway`: the bookkeeping of the calls of one model.
"""

from coderagent_models.backends import LiteLLMBackend, has_price, is_auth_error, priced_name
from coderagent_models.diagnose import status
from coderagent_models.exceptions import FormatError, InterruptAgentFlow
from coderagent_models.gateway import ModelGateway, is_context_overflow
from coderagent_models.litellm import litellm_loaded, litellm_module, warm_up_litellm
from coderagent_models.litellm_config import deployments, locate
from coderagent_models.litellm_config import resolve as resolve_alias
from coderagent_models.paths import config_home
from coderagent_models.protocols import ModelBackend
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
from coderagent_models.streaming import ModelEvent, message_from_events
from coderagent_models.version import __version__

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
    "locate",
    "message_from_events",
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
