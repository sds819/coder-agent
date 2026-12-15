import json

from coderagent.core.events import EventType
from coderagent.testing.factory import AllowAllApprover, build_context, build_executor
from coderagent.tools.permissions import ApprovalDecision, PermissionMode
from coderagent.tools.rules import load_rules_file


class _DenyApprover:
    def request(self, tool: str, params: dict, reason: str) -> ApprovalDecision:
        return ApprovalDecision.DENY


class _AlwaysApprover:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict, str]] = []

    def request(self, tool: str, params: dict, reason: str) -> ApprovalDecision:
        self.calls.append((tool, params, reason))
        return ApprovalDecision.ALWAYS


def _call(name: str, arguments: dict, call_id: str = "call_1") -> dict:
    return {"id": call_id, "type": "function", "function": {"name": name, "arguments": json.dumps(arguments)}}


def _engine(tmp_path, store, session):
    """The context of the session: it writes the messages the model gets to the log."""
    from coderagent.config.schema import ContextConfig
    from coderagent.core.context import ContextEngine
    from coderagent.core.events import EventBus

    return ContextEngine(session, store, EventBus(), ContextConfig(), None, cwd=tmp_path)


def test_plan_normalizes_the_tool_calls():
    executor = build_executor(".")
    actions = executor.plan([_call("read", {"path": "a.py"}, "call_9")])
    assert actions == [{"tool": "read", "tool_call_id": "call_9", "args": {"path": "a.py"}, "raw": actions[0]["raw"]}]


def test_plan_reports_broken_arguments():
    executor = build_executor(".")
    action = executor.plan([{"id": "c1", "function": {"name": "read", "arguments": "{not json"}}])[0]
    assert "could not parse" in action["error"]


def test_an_unknown_tool_is_reported_with_the_available_ones(tmp_path):
    executor = build_executor(tmp_path)
    observations = executor.execute(executor.plan([_call("teleport", {})]))
    assert "unknown tool 'teleport'" in observations[0]["content"]
    assert "read" in observations[0]["content"]


def test_broken_arguments_become_an_observation(tmp_path):
    executor = build_executor(tmp_path)
    action = {"id": "c1", "function": {"name": "read", "arguments": "{not json}"}}
    assert "could not parse" in executor.execute(executor.plan([action]))[0]["content"]


def test_a_denied_tool_is_not_run(tmp_path):
    target = tmp_path / "a.py"
    target.write_text("original\n", encoding="utf-8")
    executor = build_executor(tmp_path, mode=PermissionMode.DEFAULT, approver=_DenyApprover())
    observations = executor.execute(executor.plan([_call("write", {"path": "a.py", "content": "new"})]))
    assert "denied" in observations[0]["content"]
    assert target.read_text(encoding="utf-8") == "original\n"


def test_an_approved_tool_is_run(tmp_path):
    target = tmp_path / "a.py"
    executor = build_executor(tmp_path, mode=PermissionMode.DEFAULT, approver=AllowAllApprover())
    observations = executor.execute(executor.plan([_call("write", {"path": "a.py", "content": "new\n"})]))
    assert observations[0]["content"].startswith("Created")
    assert target.read_text(encoding="utf-8") == "new\n"


def test_an_always_decision_is_written_to_the_user_rule_file(tmp_path):
    home = tmp_path / "home"
    executor = build_executor(tmp_path, mode=PermissionMode.DEFAULT, approver=_AlwaysApprover(), rules_home=home)
    executor.execute(executor.plan([_call("write", {"path": "a.py", "content": "x"})]))
    rules = load_rules_file(home / "rules.yaml")
    assert [(rule.tool, rule.decision) for rule in rules] == [("write", "allow")]


def test_parallel_results_keep_the_order_of_the_tool_calls(tmp_path):
    executor = build_executor(tmp_path)
    calls = [
        _call("read", {"path": "a.py"}, "first"),
        _call("read", {"path": "b.py"}, "second"),
        _call("read", {"path": "c.py"}, "third"),
    ]
    (tmp_path / "a.py").write_text("AAA\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("BBB\n", encoding="utf-8")
    (tmp_path / "c.py").write_text("CCC\n", encoding="utf-8")
    observations = executor.execute(executor.plan(calls))
    assert [observation["tool_call_id"] for observation in observations] == ["first", "second", "third"]
    assert [observation["content"] for observation in observations] == ["1\tAAA", "1\tBBB", "1\tCCC"]


def test_a_write_call_makes_the_whole_batch_sequential(tmp_path):
    (tmp_path / "a.py").write_text("AAA\n", encoding="utf-8")
    executor = build_executor(tmp_path)
    calls = [_call("read", {"path": "a.py"}, "read"), _call("write", {"path": "b.py", "content": "x"}, "write")]
    observations = executor.execute(executor.plan(calls))
    assert [observation["tool_call_id"] for observation in observations] == ["read", "write"]


def test_a_failing_tool_does_not_stop_the_other_calls(tmp_path):
    executor = build_executor(tmp_path)
    calls = [_call("read", {"path": "missing.py"}, "missing"), _call("read", {"path": "a.py"}, "ok")]
    (tmp_path / "a.py").write_text("AAA\n", encoding="utf-8")
    observations = executor.execute(executor.plan(calls))
    assert observations[0]["content"].startswith("Error:")
    assert observations[1]["content"] == "1\tAAA"


def test_the_executor_publishes_the_tool_results(tmp_path):
    ctx = build_context(tmp_path)
    seen: list[str] = []
    ctx.bus.subscribe(EventType.TOOL_RESULT, lambda event: seen.append(event.payload["tool"]))
    executor = build_executor(tmp_path, context=ctx)
    executor.execute(executor.plan([_call("read", {"path": "a.py"})]))
    assert seen == ["read"]


def test_a_secret_in_the_output_of_a_tool_is_hidden(tmp_path):
    (tmp_path / "a.env").write_text("API_KEY=sk-abcdefghijklmnopqrstuvwxyz\n", encoding="utf-8")
    executor = build_executor(tmp_path)
    observations = executor.execute(executor.plan([_call("read", {"path": "a.env"})]))
    assert "sk-abcdefghijklmnopqrstuvwxyz" not in observations[0]["content"]
    assert "[redacted]" in observations[0]["content"]


def test_a_secret_does_not_reach_the_log_of_the_session(tmp_path):
    from coderagent.core.session import SessionStore

    store = SessionStore(tmp_path / "sessions")
    session = store.create(tmp_path)
    (tmp_path / "a.env").write_text("API_KEY=sk-abcdefghijklmnopqrstuvwxyz\n", encoding="utf-8")
    executor = build_executor(tmp_path, store=store, context=build_context(tmp_path, session=session))
    executor.execute(executor.plan([_call("read", {"path": "a.env"})]))
    assert "sk-abcdefghijklmnopqrstuvwxyz" not in store.path(session.id).read_text(encoding="utf-8")


def test_a_tool_does_not_run_when_the_turn_was_interrupted(tmp_path):
    ctx = build_context(tmp_path)
    ctx.cancel = lambda: True
    executor = build_executor(tmp_path, context=ctx)
    observations = executor.execute(executor.plan([_call("bash", {"command": "touch marker.txt"})]))
    assert "interrupted" in observations[0]["content"]
    assert not (tmp_path / "marker.txt").exists()


def test_the_output_of_every_tool_is_cut_to_the_budget(tmp_path):
    """Not only the output of bash: a file that is read may be long too."""
    from coderagent.config.schema import ToolConfig

    (tmp_path / "big.txt").write_text("x" * 200000, encoding="utf-8")
    executor = build_executor(tmp_path, config=ToolConfig(max_output_tokens=100))
    observations = executor.execute(executor.plan([_call("read", {"path": "big.txt"})]))
    assert "tokens elided" in observations[0]["content"]
    assert len(observations[0]["content"]) < 2000


def test_the_log_of_the_session_holds_what_the_model_saw(tmp_path):
    """The log keeps the result of a tool, but a huge output must not fill the store."""
    from coderagent.config.schema import ToolConfig
    from coderagent.core.session import SessionStore

    store = SessionStore(tmp_path / "sessions")
    session = store.create(tmp_path)
    (tmp_path / "big.txt").write_text("x" * 200000, encoding="utf-8")
    executor = build_executor(
        tmp_path,
        store=store,
        context=build_context(tmp_path, session=session),
        config=ToolConfig(max_output_tokens=100),
    )
    observations = executor.execute(executor.plan([_call("read", {"path": "big.txt"})]))
    _engine(tmp_path, store, session).extend(observations)
    logged = store.path(session.id).read_text(encoding="utf-8")
    assert "line truncated" in logged
    assert len(logged) < 5000


def test_the_output_of_a_tool_is_written_to_the_log_once(tmp_path):
    """The executor writes the result of a tool, and the context writes it again.

    The log is the truth about a session, and a session that runs a hundred
    tools holds a hundred outputs twice.
    """
    from coderagent.core.session import SessionStore

    store = SessionStore(tmp_path / "sessions")
    session = store.create(tmp_path)
    (tmp_path / "a.txt").write_text("MARKER", encoding="utf-8")
    executor = build_executor(tmp_path, store=store, context=build_context(tmp_path, session=session))
    observations = executor.execute(executor.plan([_call("read", {"path": "a.txt"})]))
    _engine(tmp_path, store, session).extend(observations)
    assert store.path(session.id).read_text(encoding="utf-8").count("MARKER") == 1


def test_the_diff_of_a_write_reaches_the_log(tmp_path):
    from coderagent.core.session import SessionStore

    store = SessionStore(tmp_path / "sessions")
    session = store.create(tmp_path)
    executor = build_executor(tmp_path, store=store, context=build_context(tmp_path, session=session))
    executor.execute(executor.plan([_call("write", {"path": "a.txt", "content": "hello\n"})]))
    assert "+hello" in store.path(session.id).read_text(encoding="utf-8")


def test_the_tools_do_not_run_in_an_endless_number_of_threads(tmp_path):
    """A model that asks for a hundred reads does not get a hundred threads."""
    import threading
    import time

    from coderagent.tools.base import ToolResult
    from coderagent.tools.executor import MAX_PARALLEL_TOOLS, ToolExecutor
    from coderagent.tools.registry import ToolRegistry

    running = 0
    highest = 0
    lock = threading.Lock()

    class Slow:
        name = "slow"
        description = "Takes a moment."
        parameters = {"type": "object", "properties": {}}

        def run(self, params: dict, ctx) -> ToolResult:
            nonlocal running, highest
            with lock:
                running += 1
                highest = max(highest, running)
            time.sleep(0.05)
            with lock:
                running -= 1
            return ToolResult("done")

    ctx = build_context(tmp_path)
    executor = ToolExecutor(ToolRegistry([Slow()]), ctx.policy, lambda: ctx)
    calls = [
        {"id": f"call_{index}", "type": "function", "function": {"name": "slow", "arguments": "{}"}}
        for index in range(20)
    ]

    observations = executor.execute(executor.plan(calls))

    assert len(observations) == 20
    assert highest > 1
    assert highest <= MAX_PARALLEL_TOOLS


class _AutoApprover:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict, str]] = []

    def request(self, tool: str, params: dict, reason: str) -> ApprovalDecision:
        self.calls.append((tool, params, reason))
        return ApprovalDecision.AUTO


def test_the_auto_answer_turns_the_auto_of_the_policy_on(tmp_path):
    approver = _AutoApprover()
    executor = build_executor(tmp_path, mode=PermissionMode.DEFAULT, approver=approver)
    target = tmp_path / "a.py"
    executor.execute(executor.plan([_call("write", {"path": "a.py", "content": "one\n"})]))
    assert executor.policy.auto is True
    executor.execute(executor.plan([_call("write", {"path": "a.py", "content": "two\n"}, "call_2")]))
    assert len(approver.calls) == 1
    assert target.read_text(encoding="utf-8") == "two\n"
