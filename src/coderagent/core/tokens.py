"""Token estimation.

`tiktoken` gives an exact count but downloads its vocabulary on first use, so every
call is guarded: when it is unavailable or offline the heuristic takes over. The
estimate only drives decisions (compact or not), the API has the last word.

The interface reads the vocabulary in the background: the count of the context
comes from the heuristic until it is there.
"""

import json
import threading
from collections.abc import Callable
from functools import lru_cache

from coderagent.core.content import image_tokens, text_of

CHARS_PER_TOKEN = 3.6
MESSAGE_OVERHEAD = 4

MARKER_ROOM = 160
"""The room the marker of an elision takes, in characters.

The marker is part of the budget: what the model reads has to fit in it.
"""

MARKER_TOKENS = 16
"""The tokens the marker of an elision takes in a list of lines."""

_pending = threading.Event()
"""Whether the vocabulary of tiktoken is being read.

The interface asks for the count of the context before the vocabulary is
there: the heuristic takes over, and the exact count comes later.
"""


@lru_cache(maxsize=1)
def _load_encoding():
    """The encoding of tiktoken. It is read once and kept."""
    try:  # pragma: no cover - depends on the environment
        import tiktoken

        return tiktoken.get_encoding("cl100k_base")
    except Exception:  # pragma: no cover
        return None


def _encoding():
    """The encoding of tiktoken, when it is there. None otherwise."""
    if _pending.is_set():
        return None
    return _load_encoding()


def defer_encoding() -> None:
    """The count of the context waits for the vocabulary of tiktoken.

    The heuristic takes over until the vocabulary is there. The interface
    asks for the count before it has been read, and must not wait for it.
    """
    _pending.set()


def warm_up_encoding(on_ready: Callable[[], None] | None = None) -> None:
    """Read the vocabulary of tiktoken in the background.

    It takes a moment, and the interface must not wait for it: the count of the
    context comes from the heuristic until the vocabulary is there.
    """
    defer_encoding()

    def load() -> None:
        _load_encoding()
        _pending.clear()
        if on_ready is not None:
            on_ready()

    threading.Thread(target=load, daemon=True).start()


def message_text(message: dict) -> str:
    """The part of a message that costs tokens."""
    parts = [text_of(message.get("content"))]
    for call in message.get("tool_calls") or []:
        function = call.get("function") or {}
        parts.append(str(function.get("name") or ""))
        parts.append(str(function.get("arguments") or ""))
    return "\n".join(part for part in parts if part)


def estimate_tokens(messages: list[dict], tools: list[dict] | None = None) -> int:
    """Rough token count of a conversation, including the tool schemas."""
    encoding = _encoding()
    images = sum(image_tokens(message.get("content")) for message in messages)
    if encoding is not None:
        total = sum(MESSAGE_OVERHEAD + len(encoding.encode(message_text(message))) for message in messages)
        if tools:
            total += len(encoding.encode(json.dumps(tools, ensure_ascii=False)))
        return total + images
    characters = sum(len(message_text(message)) for message in messages)
    if tools:
        characters += len(json.dumps(tools, ensure_ascii=False))
    return int(characters / CHARS_PER_TOKEN) + MESSAGE_OVERHEAD * len(messages) + images


def count_text_tokens(text: str) -> int:
    encoding = _encoding()
    if encoding is not None:
        return len(encoding.encode(text))
    return int(len(text) / CHARS_PER_TOKEN)


def _cheap_tokens(text: str) -> float:
    """Token estimate without touching the tokenizer, for splitting decisions."""
    return len(text) / CHARS_PER_TOKEN


def trim_text(text: str, max_tokens: int) -> tuple[str, dict]:
    """Keep the head and the tail of long text, elide the middle."""
    if count_text_tokens(text) <= max_tokens:
        return text, {}
    budget = int(max_tokens * CHARS_PER_TOKEN)
    room = max(0, budget - min(MARKER_ROOM, budget // 4))
    head = room // 2
    tail = room - head
    head_text, tail_text = text[:head], text[-tail:] if tail else ""
    elided_characters = max(0, len(text) - len(head_text) - len(tail_text))
    elided_lines = max(0, text.count("\n") - head_text.count("\n") - tail_text.count("\n"))
    elided_tokens = max(0, count_text_tokens(text) - count_text_tokens(head_text) - count_text_tokens(tail_text))
    marker = f"\n... [{elided_lines} lines, {elided_tokens} tokens elided, use grep/offset to view that region] ...\n"
    trimmed = f"{head_text}{marker}{tail_text}" if tail else f"{head_text}{marker}"
    return trimmed, {
        "elided_characters": elided_characters,
        "elided_lines": elided_lines,
        "elided_tokens": elided_tokens,
    }


def trim_lines(lines: list[str], max_tokens: int) -> tuple[list[str], dict]:
    """Keep the head and the tail of a list of lines, elide the middle.

    The marker in the middle is not a line of the file, so the caller needs to know
    how many lines came from the head to keep the line numbers right.
    """
    if count_text_tokens("\n".join(lines)) <= max_tokens:
        return lines, {}
    budget = max(1.0, (max_tokens - MARKER_TOKENS) / 2)
    head_end = 0
    used = 0.0
    while head_end < len(lines):
        cost = _cheap_tokens(lines[head_end]) + 1
        if used + cost > budget and head_end > 0:
            break
        used += cost
        head_end += 1
    tail_start = len(lines)
    used = 0.0
    while tail_start > head_end:
        cost = _cheap_tokens(lines[tail_start - 1]) + 1
        if used + cost > budget and tail_start < len(lines):
            break
        used += cost
        tail_start -= 1
    elided = tail_start - head_end
    marker = [f"... [{elided} lines elided, use offset to view that region] ..."]
    trimmed = lines[:head_end] + marker + lines[tail_start:]
    return trimmed, {
        "elided_lines": elided,
        "start_line": head_end + 1,
        "end_line": tail_start,
        "head_lines": head_end,
    }
