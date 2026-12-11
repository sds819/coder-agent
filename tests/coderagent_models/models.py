"""A model as the access layer wants it: seven things and nothing else."""

from dataclasses import dataclass, field


@dataclass
class Model:
    """The description of a model that the access layer works on."""

    model_name: str = ""
    model_kwargs: dict = field(default_factory=dict)
    api_key: str = ""
    api_base: str = ""
    litellm_config: str = ""
    reasoning_effort: str = ""
    max_retries: int = 3
