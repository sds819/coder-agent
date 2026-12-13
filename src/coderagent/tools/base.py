"""Tool abstractions shared by every tool implementation."""

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from coderagent.config.schema import ToolConfig
from coderagent.core.events import EventBus
from coderagent.core.os_sandbox import Confinement
from coderagent.core.session import Session
from coderagent.tools.permissions import PermissionPolicy


@dataclass
class ToolResult:
    content: str
    is_error: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ToolContext:
    cwd: Path
    session: Session
    bus: EventBus
    policy: PermissionPolicy
    config: ToolConfig
    env: Any = None
    """Execution environment for tools that need to run commands."""
    sandbox: Confinement | None = None
    """The boundary of the operating system around the commands of the agent."""
    background: dict[str, Any] = field(default_factory=dict)
    """Background shell tasks, keyed by task id."""
    cancel: Callable[[], bool] | None = None
    """Whether the turn should stop. A tool that runs long asks it while it runs."""


class Tool(Protocol):
    name: str
    description: str
    parameters: dict[str, Any]
    """JSON Schema of the tool's arguments."""

    def run(self, params: dict[str, Any], ctx: ToolContext) -> ToolResult: ...


def resolve_path(ctx: ToolContext, path: str) -> Path:
    """Resolve a tool argument against the session's working directory."""
    candidate = Path(path)
    return candidate if candidate.is_absolute() else ctx.cwd / candidate


def resolve_in_bounds(ctx: ToolContext, path: str) -> tuple[Path, str]:
    """The file a tool works on, and why it may not work on it.

    The bounds of the working directory hold for every tool that touches the
    disk, not only for the ones the policy layer knows about.
    """
    target = resolve_path(ctx, path)
    if ctx.policy.within_bounds(str(target)):
        return target, ""
    return target, f"Error: '{path}' is outside the working directory {ctx.policy.cwd}."


__all__ = ["Tool", "ToolContext", "ToolResult", "resolve_in_bounds", "resolve_path"]
