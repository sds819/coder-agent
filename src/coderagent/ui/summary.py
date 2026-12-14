"""What a tool was called with, in the short form the interfaces show."""

from typing import Any

KEYS = ("path", "command", "pattern", "query", "url")
"""The arguments that say what the tool is about, when there are several."""


def _first(args: dict[str, Any]) -> tuple[str, Any] | None:
    for key in KEYS:
        if key in args:
            return key, args[key]
    return None


def summarize(args: dict[str, Any]) -> str:
    """The part of the arguments that is worth showing, with the name of the key."""
    first = _first(args)
    if first is not None:
        return f"{first[0]}={first[1]}"
    return ", ".join(f"{key}={value}" for key, value in list(args.items())[:2])


def brief(args: dict[str, Any]) -> str:
    """The same, without the names: a line that says what the tool did."""
    first = _first(args)
    if first is not None:
        return str(first[1])
    return ", ".join(str(value) for value in list(args.values())[:2])
