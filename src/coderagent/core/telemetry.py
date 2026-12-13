"""The trace of a session: what happened, what it cost and where the money went.

The event log is the source of truth, so the trace is built from it. The format
of the trace is `coder-agent-1.0`, next to the `mini-swe-agent-1.1` of
mini-swe-agent.
"""

import json
from dataclasses import asdict, dataclass, field
from typing import Any

from coderagent.core.events import Event, EventType

TRACE_FORMAT = "coder-agent-1.0"


def money(cost: float, priced: bool = True) -> str:
    """The money of a session, as the user sees it.

    A model without a price has no money: the cost of such a model is unknown,
    not zero. Saying `$0.0000` would be a lie.
    """
    return f"${cost:.4f}" if priced else "$?"


@dataclass
class Metrics:
    """What a session cost and how it went."""

    total_cost: float = 0.0
    priced: bool = True
    """False when a model of the session had no price. The money is unknown, not zero."""
    total_tokens_in: int = 0
    total_tokens_out: int = 0
    cache_read_tokens: int = 0
    cache_written_tokens: int = 0
    """The tokens of the cache of the provider: what it kept and what it read."""
    model_calls: int = 0
    tool_calls: int = 0
    per_tool: dict[str, int] = field(default_factory=dict)
    per_purpose_cost: dict[str, float] = field(default_factory=dict)
    per_model_cost: dict[str, float] = field(default_factory=dict)
    duration_seconds: float = 0.0
    compactions: int = 0
    summary_ratios: list[float] = field(default_factory=list)
    """How much of the compacted history each summary kept. One number per compaction."""
    errors: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def report(self) -> str:
        """The cost of the session, as a report the user can read."""
        return "\n".join([*self.summary(), *self.attribution()])

    def summary(self) -> list[str]:
        lines = [
            f"cost: {money(self.total_cost, self.priced)}",
            f"tokens: {self.total_tokens_in} in, {self.total_tokens_out} out",
            f"model calls: {self.model_calls}",
            f"tool calls: {self.tool_calls}",
            f"duration: {self.duration_seconds:.1f}s",
        ]
        if self.cache_read_tokens or self.cache_written_tokens:
            lines.append(f"cache: {self.cache_read_tokens} read, {self.cache_written_tokens} written")
        return lines

    def attribution(self) -> list[str]:
        """Where the money went."""
        lines = []
        if self.per_purpose_cost:
            lines.append("by purpose:")
            lines += [
                f"  {purpose:<12} {money(cost, self.priced)}" for purpose, cost in sorted(self.per_purpose_cost.items())
            ]
        if self.per_model_cost:
            lines.append("by model:")
            lines += [
                f"  {model:<24} {money(cost, self.priced)}" for model, cost in sorted(self.per_model_cost.items())
            ]
        if self.per_tool:
            lines.append("by tool:")
            lines += [f"  {tool:<12} {count}" for tool, count in sorted(self.per_tool.items())]
        return lines


def collect(events: list[Event]) -> Metrics:
    """The metrics of a session, from its events."""
    metrics = Metrics()
    tools: dict[str, str] = {}
    for event in events:
        payload = event.payload
        if event.type == EventType.ASSISTANT_MESSAGE:
            _model_call(metrics, payload)
        elif event.type == EventType.TOOL_CALL:
            for action in payload.get("actions") or []:
                metrics.tool_calls += 1
                tool = action.get("tool", "")
                metrics.per_tool[tool] = metrics.per_tool.get(tool, 0) + 1
                tools[action.get("tool_call_id", "")] = tool
        elif event.type == EventType.TOOL_RESULT:
            for message in payload.get("messages") or []:
                _sub_agent_cost(metrics, tools.get(message.get("tool_call_id", "")), message.get("content", ""))
        elif event.type == EventType.COMPACTION:
            metrics.compactions += 1
            cost = float(payload.get("cost") or 0.0)
            metrics.total_cost += cost
            metrics.per_purpose_cost["summarize"] = metrics.per_purpose_cost.get("summarize", 0.0) + cost
            metrics.total_tokens_in += int(payload.get("tokens_in") or 0)
            metrics.total_tokens_out += int(payload.get("tokens_out") or 0)
            if "summary_ratio" in payload:
                metrics.summary_ratios.append(float(payload.get("summary_ratio") or 0.0))
        elif event.type == EventType.RECAP:
            cost = float(payload.get("cost") or 0.0)
            metrics.total_cost += cost
            metrics.per_purpose_cost["recap"] = metrics.per_purpose_cost.get("recap", 0.0) + cost
            metrics.total_tokens_in += int(payload.get("tokens_in") or 0)
            metrics.total_tokens_out += int(payload.get("tokens_out") or 0)
        elif event.type == EventType.SIDE_CONVERSATION:
            cost = float(payload.get("cost") or 0.0)
            metrics.total_cost += cost
            metrics.per_purpose_cost["side"] = metrics.per_purpose_cost.get("side", 0.0) + cost
        elif event.type == EventType.REFLECTION:
            cost = float(payload.get("cost") or 0.0)
            metrics.total_cost += cost
            if not _is_priced(payload, cost):
                metrics.priced = False
            metrics.per_purpose_cost["reflect"] = metrics.per_purpose_cost.get("reflect", 0.0) + cost
            metrics.total_tokens_in += int(payload.get("tokens_in") or 0)
            metrics.total_tokens_out += int(payload.get("tokens_out") or 0)
            model = str(payload.get("model") or "")
            if model:
                metrics.per_model_cost[model] = metrics.per_model_cost.get(model, 0.0) + cost
        elif event.type == EventType.ERROR:
            metrics.errors += 1
    timestamps = [event.timestamp for event in events if event.timestamp]
    if len(timestamps) > 1:
        metrics.duration_seconds = max(timestamps) - min(timestamps)
    return metrics


def trace(events: list[Event], session=None) -> dict[str, Any]:
    """The whole session, as a trace."""
    return {
        "trajectory_format": TRACE_FORMAT,
        "session": _session(session),
        "events": [event.to_dict() for event in events],
        "metrics": collect(events).to_dict(),
    }


def payload_actions(event: Event) -> list[dict]:
    return event.payload.get("actions") or []


def _model_call(metrics: Metrics, payload: dict) -> None:
    message = payload.get("message") or {}
    extra = message.get("extra") or {}
    cost = float(extra.get("cost") or payload.get("cost") or 0.0)
    if not _is_priced(extra, cost):
        metrics.priced = False
        """A model without a price: the cost of the session is unknown, not zero."""
    metrics.model_calls += 1
    metrics.total_cost += cost
    metrics.total_tokens_in += int(extra.get("tokens_in") or 0)
    metrics.total_tokens_out += int(extra.get("tokens_out") or 0)
    metrics.cache_read_tokens += int(extra.get("cache_read") or 0)
    metrics.cache_written_tokens += int(extra.get("cache_write") or 0)
    purpose = str(extra.get("purpose") or "main")
    metrics.per_purpose_cost[purpose] = metrics.per_purpose_cost.get(purpose, 0.0) + cost
    model = str(extra.get("model") or "")
    if model:
        metrics.per_model_cost[model] = metrics.per_model_cost.get(model, 0.0) + cost


def _is_priced(extra: dict, cost: float) -> bool:
    """Whether the model of a call had a price.

    The old logs do not say it: a call that used tokens and cost nothing was a
    model without a price.
    """
    if "priced" in extra:
        return bool(extra["priced"])
    return not (extra.get("tokens_in") and not cost)


def _sub_agent_cost(metrics: Metrics, tool: str, content: str) -> None:
    """The cost of a sub agent is the cost of the purpose it ran for."""
    if tool != "task":
        return
    try:
        result = json.loads(content)
    except (json.JSONDecodeError, TypeError):
        return
    if not isinstance(result, dict):
        return
    cost = float(result.get("cost") or 0.0)
    purpose = str(result.get("purpose") or "subagent")
    metrics.total_cost += cost
    metrics.total_tokens_in += int(result.get("tokens_in") or 0)
    metrics.total_tokens_out += int(result.get("tokens_out") or 0)
    metrics.cache_read_tokens += int(result.get("cache_read") or 0)
    metrics.cache_written_tokens += int(result.get("cache_write") or 0)
    metrics.per_purpose_cost[purpose] = metrics.per_purpose_cost.get(purpose, 0.0) + cost


def _session(session) -> dict[str, Any]:
    if session is None:
        return {}
    return {
        "id": session.id,
        "cwd": str(session.cwd),
        "created_at": session.created_at,
        "updated_at": session.updated_at,
        "state": session.state.value,
        "model_name": session.model_name,
        "permission_mode": session.permission_mode,
        "turn_count": session.turn_count,
        "total_cost": session.total_cost,
    }


__all__ = ["Metrics", "TRACE_FORMAT", "collect", "trace"]
