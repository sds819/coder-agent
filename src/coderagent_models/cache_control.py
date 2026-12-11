"""Cache control marks for the models that cache their prompts.

They are mostly for Anthropic models: the marks say which part of the
conversation is worth keeping.
"""

import copy
import warnings
from typing import Literal

CACHE_BREAKPOINT = "cache_breakpoint"
"""The key of a message that says where a cache mark goes."""

MAX_BREAKPOINTS = 4
"""The most marks one request may carry."""


def _get_content_text(entry: dict) -> str | None:
    if entry["content"] is None:
        return None
    if isinstance(entry["content"], str):
        return entry["content"]
    assert len(entry["content"]) == 1, "Expected single message in content"
    return entry["content"][0]["text"]


def _clear_cache_control(entry: dict) -> None:
    if isinstance(entry["content"], list):
        for part in entry["content"]:
            part.pop("cache_control", None)
    # Note: entry["content"] can be None for assistant messages with only tool_use
    entry.pop("cache_control", None)


def _set_cache_control(entry: dict) -> None:
    # Handle None content (e.g., assistant messages with only tool_use)
    if entry["content"] is None:
        entry["cache_control"] = {"type": "ephemeral"}
        return

    if not isinstance(entry["content"], list):
        entry["content"] = [  # type: ignore
            {
                "type": "text",
                "text": _get_content_text(entry),
                "cache_control": {"type": "ephemeral"},
            }
        ]
    else:
        entry["content"][0]["cache_control"] = {"type": "ephemeral"}
    if entry["role"] == "tool":
        # Workaround for weird bug
        entry["content"][0].pop("cache_control", None)
        entry["cache_control"] = {"type": "ephemeral"}


def set_cache_control(
    messages: list[dict],
    *,
    mode: Literal["default_end"] | None = "default_end",
    last_n_messages_offset: int = 0,
    breakpoints: list[int] | None = None,
) -> list[dict]:
    """Add the cache control marks to the messages.

    A mark is a breakpoint of the cache: the part of the request that ends at
    a mark is kept, and the next request reads it from the cache as long as
    the part before it did not change. `breakpoints` are the indices of the
    messages that end such a part. Without them there is no mark: a request
    that is made once is never read again, and writing it into the cache
    would only cost the extra price of the write.
    """
    if mode is None:
        return messages
    if mode != "default_end":
        raise ValueError(f"Invalid mode: {mode}")
    if last_n_messages_offset:
        warnings.warn("last_n_messages_offset is deprecated and will be removed in the future. It has no effect.")

    points = sorted({index for index in (breakpoints or []) if 0 <= index < len(messages)})
    messages = copy.deepcopy(messages)
    for entry in messages:
        _clear_cache_control(entry)
    for index in points[:MAX_BREAKPOINTS]:
        _set_cache_control(messages[index])
    return messages
