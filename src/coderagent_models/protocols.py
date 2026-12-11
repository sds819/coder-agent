"""The protocol of a model backend.

It sits next to the events it speaks in, so that nothing has to reach back
into the coding agent to say what a backend is.
"""

from collections.abc import Iterator
from typing import Any, Protocol

from coderagent_models.streaming import ModelEvent


class ModelBackend(Protocol):
    """A language model backend."""

    def query(self, messages: list[dict], tools: list[dict] | None = None, **kwargs) -> dict:
        """Return a normalized assistant message: content, tool_calls and cost."""
        ...

    def query_stream(self, messages: list[dict], tools: list[dict] | None = None, **kwargs) -> Iterator[ModelEvent]:
        """Yield the answer as it arrives."""
        ...

    def get_template_vars(self) -> dict[str, Any]: ...
