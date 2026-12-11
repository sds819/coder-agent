"""Protocols for the pluggable parts of the coding agent."""

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from coderagent.tools.permissions import PermissionPolicy


class ToolExecutor(Protocol):
    """Turns model tool calls into normalized actions and observations."""

    policy: "PermissionPolicy"
    """The permission policy of the session. It changes while the session runs."""

    def plan(self, actions: list[dict]) -> list[dict]:
        """Parse tool calls into normalized actions (tool, tool_call_id, args, raw)."""
        ...

    def execute(self, actions: list[dict]) -> list[dict]:
        """Execute actions and return observation messages, in input order."""
        ...
