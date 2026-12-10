"""The trace of a session and the metrics that go with it."""

import json

import pytest

from coderagent.core.events import Event, EventType
from coderagent.core.telemetry import TRACE_FORMAT, collect, money, trace


def _event(event_type: EventType, payload: dict, timestamp: float = 1.0) -> Event:
    return Event(type=event_type, session_id="s1", timestamp=timestamp, payload=payload)


def _assistant(
    cost: float = 0.1,
    model: str = "m1",
    purpose: str = "main",
    tokens: int = 100,
    priced: bool = True,
    timestamp: float = 1.0,
) -> Event:
    return _event(
        EventType.ASSISTANT_MESSAGE,
        {
            "message": {
                "role": "assistant",
                "content": "hi",
                "extra": {
                    "cost": cost,
                    "model": model,
                    "purpose": purpose,
                    "tokens_in": tokens,
                    "tokens_out": tokens // 4,
                    "priced": priced,
                },
            },
            "cost": cost,
        },
        timestamp,
    )


def test_the_cost_of_the_calls_is_added_up():
    metrics = collect([_assistant(0.1), _assistant(0.2)])
    assert metrics.total_cost == pytest.approx(0.3)
    assert metrics.model_calls == 2


def test_the_tokens_are_added_up():
    metrics = collect([_assistant(tokens=100), _assistant(tokens=200)])
    assert metrics.total_tokens_in == 300
    assert metrics.total_tokens_out == 75


def test_the_cost_is_attributed_to_the_purpose():
    metrics = collect([_assistant(0.1, purpose="main"), _assistant(0.2, purpose="cheap")])
    assert metrics.per_purpose_cost == {"main": 0.1, "cheap": 0.2}


def test_the_cache_of_the_provider_is_counted():
    """The tokens of the cache say how much of the prompt the provider kept."""
    event = _assistant(tokens=100)
    event.payload["message"]["extra"]["cache_read"] = 80
    event.payload["message"]["extra"]["cache_write"] = 20

    metrics = collect([event])

    assert metrics.cache_read_tokens == 80
    assert metrics.cache_written_tokens == 20
    assert "cache: 80 read, 20 written" in metrics.report()


def test_the_cost_is_attributed_to_the_model():
    metrics = collect([_assistant(0.1, model="a"), _assistant(0.2, model="b")])
    assert metrics.per_model_cost == {"a": 0.1, "b": 0.2}


def test_the_money_of_a_model_without_a_price_is_unknown():
    """A model without a price spends no money: the cost is unknown, not zero."""
    metrics = collect([_assistant(0.0, priced=False)])

    assert metrics.priced is False
    assert "cost: $?" in metrics.report()
    assert money(0.5) == "$0.5000"
    assert money(0.0, False) == "$?"


def test_the_tools_are_counted():
    events = [
        _event(EventType.TOOL_CALL, {"actions": [{"tool": "read", "tool_call_id": "1"}]}),
        _event(EventType.TOOL_CALL, {"actions": [{"tool": "read", "tool_call_id": "2"}]}),
        _event(EventType.TOOL_CALL, {"actions": [{"tool": "bash", "tool_call_id": "3"}]}),
    ]
    metrics = collect(events)
    assert metrics.per_tool == {"read": 2, "bash": 1}
    assert metrics.tool_calls == 3


def test_the_cost_of_a_sub_agent_is_attributed_to_its_purpose():
    events = [
        _event(EventType.TOOL_CALL, {"actions": [{"tool": "task", "tool_call_id": "1"}]}),
        _event(
            EventType.TOOL_RESULT,
            {
                "messages": [
                    {"role": "tool", "tool_call_id": "1", "content": json.dumps({"cost": 0.5, "purpose": "cheap"})}
                ]
            },
        ),
    ]
    metrics = collect(events)
    assert metrics.per_purpose_cost == {"cheap": 0.5}


def test_the_cost_of_a_sub_agent_is_part_of_the_total():
    """The money a sub agent spends is the money of the session."""
    events = [
        _assistant(0.2),
        _event(EventType.TOOL_CALL, {"actions": [{"tool": "task", "tool_call_id": "1"}]}),
        _event(
            EventType.TOOL_RESULT,
            {
                "messages": [
                    {"role": "tool", "tool_call_id": "1", "content": json.dumps({"cost": 0.5, "purpose": "cheap"})}
                ]
            },
        ),
    ]
    metrics = collect(events)
    assert metrics.total_cost == pytest.approx(0.7)
    assert sum(metrics.per_purpose_cost.values()) == pytest.approx(metrics.total_cost)


def test_the_cost_of_a_summary_is_part_of_the_total():
    events = [_assistant(0.2), _event(EventType.COMPACTION, {"cost": 0.05})]
    metrics = collect(events)
    assert metrics.total_cost == pytest.approx(0.25)
    assert metrics.per_purpose_cost == {"main": 0.2, "summarize": 0.05}


def test_the_cost_of_a_recap_is_part_of_the_total():
    events = [_assistant(0.2), _event(EventType.RECAP, {"cost": 0.05})]
    metrics = collect(events)
    assert metrics.total_cost == pytest.approx(0.25)
    assert metrics.per_purpose_cost == {"main": 0.2, "recap": 0.05}


def test_the_cost_of_a_side_conversation_is_part_of_the_total():
    events = [_assistant(0.2), _event(EventType.SIDE_CONVERSATION, {"cost": 0.05})]
    metrics = collect(events)
    assert metrics.total_cost == pytest.approx(0.25)
    assert metrics.per_purpose_cost == {"main": 0.2, "side": 0.05}


def test_the_cost_of_a_reflection_is_part_of_the_total():
    events = [
        _assistant(0.2),
        _event(EventType.REFLECTION, {"cost": 0.05, "model": "m2", "tokens_in": 20, "tokens_out": 5}),
    ]
    metrics = collect(events)
    assert metrics.total_cost == pytest.approx(0.25)
    assert metrics.per_purpose_cost == {"main": 0.2, "reflect": 0.05}
    assert metrics.per_model_cost == {"m1": 0.2, "m2": 0.05}
    assert metrics.total_tokens_in == 120
    assert metrics.total_tokens_out == 30


def test_a_tool_result_that_is_not_json_is_ignored():
    events = [
        _event(EventType.TOOL_CALL, {"actions": [{"tool": "task", "tool_call_id": "1"}]}),
        _event(EventType.TOOL_RESULT, {"messages": [{"role": "tool", "tool_call_id": "1", "content": "not json"}]}),
    ]
    assert collect(events).per_purpose_cost == {}


def test_the_compactions_and_the_errors_are_counted():
    metrics = collect([_event(EventType.COMPACTION, {}), _event(EventType.ERROR, {"error": "x"})])
    assert metrics.compactions == 1
    assert metrics.errors == 1


def test_the_ratio_of_the_summary_is_collected():
    metrics = collect([_event(EventType.COMPACTION, {"summary_ratio": 0.25}), _event(EventType.COMPACTION, {})])
    assert metrics.summary_ratios == [0.25]


def test_the_duration_is_the_time_between_the_events():
    metrics = collect([_event(EventType.USER_MESSAGE, {"content": "hi"}, 1.0), _assistant(timestamp=4.0)])
    assert metrics.duration_seconds == 3.0


def test_the_report_says_where_the_money_went():
    metrics = collect([_assistant(0.1, model="a")])
    report = metrics.report()
    assert "cost: $0.1000" in report
    assert "by purpose:" in report
    assert "by model:" in report


def test_the_trace_has_the_format_and_the_events():
    events = [_event(EventType.USER_MESSAGE, {"content": "hi"})]
    data = trace(events)
    assert data["trajectory_format"] == TRACE_FORMAT
    assert data["events"][0]["payload"]["content"] == "hi"
    assert data["metrics"]["model_calls"] == 0


def test_the_trace_names_the_session():
    class Session:
        id = "s1"
        cwd = "/tmp"
        created_at = 1.0
        updated_at = 2.0
        state = type("State", (), {"value": "done"})()
        model_name = "m1"
        permission_mode = "default"
        turn_count = 1
        total_cost = 0.5

    data = trace([], Session())
    assert data["session"]["id"] == "s1"
    assert data["session"]["state"] == "done"
