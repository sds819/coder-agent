"""Rendering of a finished turn."""

import json
from typing import Any

from coderagent.core.content import describe_message, text_of
from coderagent.core.events import Event, EventType
from coderagent.core.loop import TurnResult
from coderagent.ui.summary import brief


def last_message(result: TurnResult) -> str:
    """The text of the last answer of the agent."""
    for message in reversed(result.messages):
        if message.get("role") == "assistant":
            return text_of(message.get("content"))
    return ""


def render(result: TurnResult, output_format: str = "text", *, mode: str = "dense") -> str:
    """The turn, as text or as json.

    The mode says how much of the turn is shown: `full` shows every message,
    `dense` folds the steps of the turn into one line each, and `quiet` shows
    the answer of the agent alone.
    """
    if output_format == "json":
        return render_json(result)
    if output_format == "text":
        return render_text(result, mode=mode)
    msg = f"Unknown output format: {output_format}"
    raise ValueError(msg)


def render_json(result: TurnResult) -> str:
    return json.dumps(
        {
            "session_id": result.session_id,
            "messages": result.messages,
            "cost": result.cost,
            "session_cost": result.session_cost,
            "stop_reason": result.stop_reason,
            "error": result.error,
            "output": result.output,
        },
        ensure_ascii=False,
    )


def render_text(result: TurnResult, *, mode: str = "dense") -> str:
    """The turn as text.

    The last thing the agent said is the answer. Everything before it is a
    step of the way there: `dense` folds those steps into one line each,
    `full` shows them whole, and `quiet` shows the answer alone.
    """
    lines = _lines(result, mode)
    if result.error:
        """A turn that failed says so, in every mode."""
        lines.append(f"[error] {result.error}")
    if mode != "quiet":
        lines.append(
            f"[stop_reason={result.stop_reason} cost={result.cost:.4f} "
            f"session_cost={result.session_cost:.4f} session={result.session_id}]"
        )
    return "\n".join(lines)


def _lines(result: TurnResult, mode: str) -> list[str]:
    if mode == "full":
        return [line for message in result.messages for line in _render_message(message)]
    if mode == "quiet":
        return [last_message(result)]
    return _dense_lines(result)


def _render_message(message: dict[str, Any]) -> list[str]:
    role = message.get("role", "")
    content = describe_message(message.get("content"))
    if role == "tool":
        return [f"[tool] {content.strip()}"]
    if not content:
        return []
    return [content] if role == "assistant" else [f"[{role}] {content}"]


def _dense_lines(result: TurnResult) -> list[str]:
    """The turn, with every step of it on one line.

    The events say what happened and in which order: the last thing the agent
    said is the answer, and the steps before it are one line each.
    """
    events = result.events
    answer = _index_of_the_answer(events)
    calls: dict[str, tuple[dict, float]] = {}
    lines: list[str] = []
    for index, event in enumerate(events):
        if event.type == EventType.USER_MESSAGE:
            if event.payload.get("injected"):
                """The agent told itself to try again: the user did not send a turn."""
                continue
            lines.append(f"[user] {describe_message(event.payload.get('content', ''))}")
        elif event.type == EventType.ASSISTANT_MESSAGE:
            text = text_of((event.payload.get("message") or {}).get("content"))
            if not text:
                continue
            lines.append(text if index == answer else f"Agent: {_head(text)}")
        elif event.type == EventType.TOOL_CALL:
            for action in event.payload.get("actions", []):
                calls[action.get("tool_call_id", "")] = (action, event.timestamp)
        elif event.type == EventType.TOOL_RESULT:
            line = _tool_line(event, calls)
            if line:
                lines.append(line)
    return lines


def _index_of_the_answer(events: list[Event]) -> int:
    """Where the answer of the agent is among the events: the last thing it said."""
    for index in range(len(events) - 1, -1, -1):
        if events[index].type == EventType.ASSISTANT_MESSAGE:
            return index
    return -1


def _tool_line(event: Event, calls: dict[str, tuple[dict, float]]) -> str:
    """One line for a tool: what it was, what it did, and how long it took."""
    payload = event.payload
    tool = payload.get("tool")
    if not tool:
        """The copy of the result that the model gets: it says nothing new."""
        return ""
    action, called = calls.get(payload.get("tool_call_id", ""), ({}, event.timestamp))
    mark = "✗" if payload.get("is_error") else "✓"
    took = f"{(event.timestamp - called) * 1000:.0f}ms"
    return " ".join(part for part in (tool, brief(action.get("args", {})), f"{mark} {took}") if part)


def _head(text: str) -> str:
    """The first line of a text, and a sign that there is more of it."""
    stripped = text.strip()
    head = stripped.splitlines()[0] if stripped else ""
    return f"{head}…" if len(stripped.splitlines()) > 1 else head
