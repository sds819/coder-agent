"""The command line shows the turn: the steps of it folded, the answer whole."""

import json

from models_access.gateway import ModelGateway

from coderagent.core.events import EventBus
from coderagent.core.loop import AgentLoop
from coderagent.core.session import SessionStore
from coderagent.testing.factory import AllowAllApprover, build_context, build_executor
from coderagent.testing.scripted_model import ScriptedModel
from coderagent.tools.permissions import PermissionMode, PermissionPolicy
from coderagent.ui.render import render


def _bash_call(command: str, call_id: str = "call_1") -> dict:
    return {
        "id": call_id,
        "type": "function",
        "function": {"name": "bash", "arguments": json.dumps({"command": command})},
    }


def _assistant(content: str = "", tool_calls: list[dict] | None = None, cost: float = 0.0) -> dict:
    return {
        "role": "assistant",
        "content": content,
        "tool_calls": tool_calls or [],
        "extra": {"cost": cost},
    }


def _turn(tmp_path):
    """A turn with a step in it: a tool, a word about it, and the answer."""
    store = SessionStore(tmp_path)
    session = store.create(tmp_path)
    bus = EventBus()
    model = ModelGateway(
        ScriptedModel(
            [
                _assistant("I look at the file first.", [_bash_call("echo hello")], cost=0.1),
                _assistant("The bug is fixed.", cost=0.2),
            ]
        )
    )
    context = build_context(
        tmp_path, session=session, bus=bus, policy=PermissionPolicy(PermissionMode.BYPASS, [], cwd=tmp_path)
    )
    executor = build_executor(tmp_path, store=store, context=context, approver=AllowAllApprover())
    loop = AgentLoop(model, executor, session, store, bus, tools=executor.registry.schemas())
    return loop.run_turn("fix the bug")


def test_the_steps_of_a_turn_are_one_line_each(tmp_path):
    """The dense way: a line for the tool, a line for what came before it, the answer whole."""
    lines = render(_turn(tmp_path), "text", mode="dense").splitlines()

    assert lines[0] == "[user] fix the bug"
    assert lines[1] == "Agent: I look at the file first."
    assert lines[2].startswith("bash echo hello ✓")
    assert lines[3] == "The bug is fixed."
    assert lines[4].startswith("[stop_reason=end_turn")


def test_the_whole_turn_is_shown_when_the_user_asks_for_it(tmp_path):
    """The full way: every message, the way the model saw it."""
    lines = render(_turn(tmp_path), "text", mode="full").splitlines()

    assert "[user] fix the bug" in lines
    assert "I look at the file first." in lines
    assert "The bug is fixed." in lines
    assert any(line.startswith("[tool]") for line in lines)


def test_the_quiet_way_shows_the_answer_alone(tmp_path):
    """The quiet way: the answer of the agent and nothing else."""
    output = render(_turn(tmp_path), "text", mode="quiet")

    assert output == "The bug is fixed."


def test_the_json_of_a_turn_does_not_carry_the_events(tmp_path):
    """The json is what it was: the events are for the screen, not for the machine."""
    payload = json.loads(render(_turn(tmp_path), "json"))

    assert "events" not in payload
    assert payload["stop_reason"] == "end_turn"
    assert payload["messages"][-1]["content"] == "The bug is fixed."
