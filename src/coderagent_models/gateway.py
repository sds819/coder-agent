"""Model backends and the gateway that fronts them."""

from collections.abc import Iterator
from typing import Any

from coderagent_models.litellm import litellm_module
from coderagent_models.protocols import ModelBackend
from coderagent_models.streaming import ModelEvent, cache_tokens, message_from_events, usage_tokens


def is_context_overflow(error: Exception) -> bool:
    """True when the provider refused the request because the context was too long."""
    if isinstance(error, litellm_module().exceptions.ContextWindowExceededError):
        return True
    text = str(error).lower()
    return any(marker in text for marker in ("context window", "context_length_exceeded", "maximum context length"))


class ModelGateway:
    """Fronts one or more model backends and keeps track of what they spend."""

    def __init__(self, backend: ModelBackend) -> None:
        self.backend = backend
        self.total_cost = 0.0
        self.total_tokens_in = 0
        self.total_tokens_out = 0
        """The tokens of every call. The budget of a model that has no price."""
        self.cache_read_tokens = 0
        self.cache_written_tokens = 0
        """The tokens of the cache of the provider: what it kept and what it read."""
        self.n_calls = 0

    @property
    def total_tokens(self) -> int:
        """The tokens of every call, in and out."""
        return self.total_tokens_in + self.total_tokens_out

    @property
    def priced(self) -> bool:
        """Whether the model has a price. A model without one spends no money.

        The price is looked up when it is asked for: the table of the prices is
        read from the disk, and the money is of no use before the first call.
        """
        return getattr(self.backend, "priced", True)

    def query_stream(self, messages: list[dict], tools: list[dict] | None = None, **kwargs) -> Iterator[ModelEvent]:
        """The answer as it arrives. The cost is booked when the provider reports it."""
        self.n_calls += 1
        for event in self.backend.query_stream(messages, tools=tools, **kwargs):
            if event.type == "usage":
                self.total_cost += event.cost
                prompt, completion = usage_tokens(event.raw.get("usage"))
                self.total_tokens_in += prompt
                self.total_tokens_out += completion
                read, written = cache_tokens(event.raw.get("usage"))
                self.cache_read_tokens += read
                self.cache_written_tokens += written
            yield event

    def query(self, messages: list[dict], tools: list[dict] | None = None, **kwargs) -> dict:
        """The whole answer in one piece."""
        return message_from_events(self.query_stream(messages, tools=tools, **kwargs))

    def complete(self, messages: list[dict], **kwargs) -> str:
        """Non-streaming convenience call, e.g. for summarization."""
        return self.query(messages, **kwargs).get("content", "")

    def get_template_vars(self) -> dict[str, Any]:
        return self.backend.get_template_vars()
