"""What the model sees: system prompt, instructions, summary, then the recent history."""

import time
from pathlib import Path

from models_access.cache_control import CACHE_BREAKPOINT

from coderagent.config.schema import ContextConfig, MemoryConfig
from coderagent.core.context import MISSING_RESULT, ContextEngine
from coderagent.core.events import EventBus, EventType
from coderagent.core.session import SessionStore
from coderagent.tools.permissions import PermissionMode, PermissionPolicy


def _without_marks(messages: list[dict]) -> list[dict]:
    """The messages without the marks that say where the cache goes."""
    return [{k: v for k, v in message.items() if k != CACHE_BREAKPOINT} for message in messages]


class FakeModel:
    """A model that answers with a fixed text."""

    def __init__(self, answer: str = '{"goal": "g"}') -> None:
        self.answer = answer
        self.calls = 0

    def complete(self, messages, **kwargs) -> str:
        self.calls += 1
        return self.answer

    def query(self, messages, tools=None, **kwargs) -> dict:
        self.calls += 1
        return {"role": "assistant", "content": self.answer}


def make_engine(tmp_path: Path, **kwargs) -> ContextEngine:
    store = SessionStore(tmp_path / "sessions")
    session = store.create(tmp_path)
    return ContextEngine(
        session,
        store,
        EventBus(),
        kwargs.pop("config", ContextConfig()),
        kwargs.pop("model", FakeModel()),
        cwd=tmp_path,
        user_home=tmp_path / "home",
        **kwargs,
    )


def test_build_messages_order_is_system_instructions_summary_history(tmp_path):
    (tmp_path / "AGENTS.md").write_text("be careful", encoding="utf-8")
    engine = make_engine(tmp_path, system_prompt="you are a coder")
    engine.append({"role": "user", "content": "hello"})
    messages = engine.build_messages()
    assert messages[0] == {"role": "system", "content": "you are a coder"}
    assert "be careful" in messages[1]["content"]
    assert messages[2]["role"] == "user"
    assert messages[2]["content"] == "hello"


def test_the_summary_comes_before_the_history(tmp_path):
    from coderagent.core.summarize import Summary

    engine = make_engine(tmp_path, system_prompt="sys")
    engine.append({"role": "user", "content": "hello"})
    engine.summaries = [Summary(goal="the old goal")]
    messages = engine.build_messages()
    assert "<session_summary>" in messages[1]["content"]
    assert messages[2]["content"] == "hello"


def test_the_whole_history_is_sent_not_only_the_last_turns(tmp_path):
    engine = make_engine(tmp_path)
    for index in range(5):
        engine.append({"role": "user", "content": f"question {index}"})
        engine.append({"role": "assistant", "content": f"answer {index}"})
    assert len(engine.build_messages()) == 10


def test_without_a_system_prompt_the_first_message_is_the_instructions(tmp_path):
    (tmp_path / "AGENTS.md").write_text("be careful", encoding="utf-8")
    engine = make_engine(tmp_path)
    messages = engine.build_messages()
    assert messages[0]["role"] == "user"
    assert "be careful" in messages[0]["content"]


def test_the_todos_are_not_part_of_the_instructions(tmp_path):
    """The task list changes with every round, so it does not sit in the stable part."""
    engine = make_engine(tmp_path)
    engine.session.metadata["todos"] = [
        {"content": "write the parser", "status": "in_progress"},
        {"content": "write the tests", "status": "completed"},
    ]
    text = engine._todo_text()
    assert "- [ ] write the parser" in text
    assert "- [x] write the tests" in text
    assert "write the parser" not in engine._instruction_text()


def test_the_window_cuts_on_a_turn_boundary(tmp_path):
    config = ContextConfig(keep_recent_turns=1, keep_recent_token_ratio=0.0)
    engine = make_engine(tmp_path, config=config)
    engine.append({"role": "user", "content": "q0"})
    engine.append({"role": "assistant", "content": "a0", "tool_calls": [{"id": "1", "function": {"name": "read"}}]})
    engine.append({"role": "tool", "tool_call_id": "1", "content": "the file"})
    engine.append({"role": "user", "content": "q1"})
    assert engine._cut_index() == 3
    assert engine.history.messages[engine._cut_index()]["content"] == "q1"


def test_the_token_ratio_keeps_more_of_the_history(tmp_path):
    config = ContextConfig(context_window=100, reserved_output=0, keep_recent_turns=1, keep_recent_token_ratio=0.0)
    engine = make_engine(tmp_path, config=config)
    for index in range(10):
        engine.append({"role": "user", "content": f"q{index}"})
        engine.append({"role": "assistant", "content": f"a{index}"})
    assert engine._cut_index() == 18
    engine.config.keep_recent_token_ratio = 0.4
    assert engine._cut_index() < 18


def test_the_tokens_of_the_history_are_counted_once(tmp_path):
    """The cut is found without counting the same suffix again and again.

    The candidates of a cut are the turns of the history, and every one of them
    was counted from its end: a long session paid for a second count of the
    whole history on every round.
    """
    engine = make_engine(tmp_path)
    engine.history.messages = [
        message
        for index in range(800)
        for message in (
            {"role": "user", "content": f"q{index} " + "x" * 40},
            {"role": "assistant", "content": f"a{index} " + "y" * 40},
        )
    ]

    start = time.perf_counter()
    cut = engine._cut_index()

    assert time.perf_counter() - start < 2.0
    assert cut > 0


def test_the_user_memory_and_the_project_memory_are_loaded(tmp_path):
    memory_dir = tmp_path / ".coderagent" / "memory"
    memory_dir.mkdir(parents=True)
    (memory_dir / "notes.md").write_text("the project memory", encoding="utf-8")
    home = tmp_path / "home"
    home.mkdir()
    (home / "CLAUDE.md").write_text("the user memory", encoding="utf-8")
    engine = make_engine(tmp_path, memory_config=MemoryConfig())
    text = engine._instruction_text()
    assert "the project memory" in text
    assert "the user memory" in text


def test_the_memory_can_be_switched_off(tmp_path):
    memory_dir = tmp_path / ".coderagent" / "memory"
    memory_dir.mkdir(parents=True)
    (memory_dir / "notes.md").write_text("the project memory", encoding="utf-8")
    engine = make_engine(tmp_path, memory_config=MemoryConfig(enabled=False))
    assert "the project memory" not in engine._instruction_text()


def test_the_file_of_the_user_is_shown_once(tmp_path):
    """The file of the user is an instruction and a memory, and it is shown once."""
    home = tmp_path / "home"
    home.mkdir()
    (home / "CLAUDE.md").write_text("always answer in German", encoding="utf-8")
    engine = make_engine(tmp_path, memory_config=MemoryConfig())
    assert engine._instruction_text().count("always answer in German") == 1


def test_the_file_of_the_user_is_still_an_instruction_when_the_memory_is_off(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    (home / "CLAUDE.md").write_text("always answer in German", encoding="utf-8")
    engine = make_engine(tmp_path, memory_config=MemoryConfig(enabled=False))
    assert "always answer in German" in engine._instruction_text()


def test_a_memory_file_that_is_too_long_is_cut_short(tmp_path):
    """The memory of the project may not take the whole context either."""
    memory_dir = tmp_path / ".coderagent" / "memory"
    memory_dir.mkdir(parents=True)
    (memory_dir / "notes.md").write_text("x" * 5000, encoding="utf-8")
    engine = make_engine(tmp_path, config=ContextConfig(project_doc_max_bytes=1000), memory_config=MemoryConfig())
    assert "the rest of it is not shown" in engine._instruction_text()


def test_the_file_of_the_user_is_cut_short_as_well(tmp_path):
    """The file of the user is read once, so the limit of the instructions holds for it."""
    home = tmp_path / "home"
    home.mkdir()
    (home / "CLAUDE.md").write_text("x" * 5000, encoding="utf-8")
    engine = make_engine(tmp_path, config=ContextConfig(project_doc_max_bytes=1000), memory_config=MemoryConfig())
    text = engine._instruction_text()
    assert "the rest of it is not shown" in text
    assert text.count("x" * 1000) == 1


def test_restore_rebuilds_the_history_from_the_events(tmp_path):
    store = SessionStore(tmp_path / "sessions")
    session = store.create(tmp_path)
    engine = ContextEngine(session, store, EventBus(), ContextConfig(), FakeModel(), cwd=tmp_path)
    engine.append({"role": "user", "content": "hello"})
    engine.append({"role": "assistant", "content": "hi"})
    restored = ContextEngine(session, store, EventBus(), ContextConfig(), FakeModel(), cwd=tmp_path)
    restored.restore()
    assert restored.history.messages == [
        {"role": "user", "content": "hello"},
        {"role": "assistant", "content": "hi"},
    ]


def test_the_log_of_a_session_holds_a_note_of_a_picture(tmp_path):
    """The log holds the text of a message: a picture is megabytes of base64."""
    from coderagent.core.content import parts

    store = SessionStore(tmp_path / "sessions")
    session = store.create(tmp_path)
    engine = ContextEngine(session, store, EventBus(), ContextConfig(), FakeModel(), cwd=tmp_path)
    engine.append({"role": "user", "content": parts("look at this", ["data:image/png;base64,AAAA"])})

    logged = store.path(session.id).read_text(encoding="utf-8")
    assert "AAAA" not in logged
    assert "[image attached]" in logged


def _call(call_id: str, name: str = "read") -> dict:
    """A tool call of the model, in the shape of a provider."""
    return {"id": call_id, "type": "function", "function": {"name": name, "arguments": "{}"}}


def test_a_tool_call_without_a_result_is_repaired(tmp_path):
    """A session that was killed between the answer and the result can be continued."""
    store = SessionStore(tmp_path / "sessions")
    session = store.create(tmp_path)
    engine = ContextEngine(session, store, EventBus(), ContextConfig(), FakeModel(), cwd=tmp_path)
    engine.append({"role": "user", "content": "hello"})
    engine.append({"role": "assistant", "content": "", "tool_calls": [_call("call_1")]})
    restored = ContextEngine(session, store, EventBus(), ContextConfig(), FakeModel(), cwd=tmp_path)
    restored.restore()
    assert _without_marks(restored.build_messages())[-1] == {
        "role": "tool",
        "tool_call_id": "call_1",
        "content": MISSING_RESULT,
    }


def test_the_history_keeps_what_the_log_says(tmp_path):
    """The repair is what the model sees, not what the session keeps."""
    store = SessionStore(tmp_path / "sessions")
    session = store.create(tmp_path)
    engine = ContextEngine(session, store, EventBus(), ContextConfig(), FakeModel(), cwd=tmp_path)
    engine.append({"role": "assistant", "content": "", "tool_calls": [_call("call_1")]})
    restored = ContextEngine(session, store, EventBus(), ContextConfig(), FakeModel(), cwd=tmp_path)
    restored.restore()
    assert restored.history.messages == [{"role": "assistant", "content": "", "tool_calls": [_call("call_1")]}]


def test_the_results_keep_the_order_of_the_calls(tmp_path):
    store = SessionStore(tmp_path / "sessions")
    session = store.create(tmp_path)
    engine = ContextEngine(session, store, EventBus(), ContextConfig(), FakeModel(), cwd=tmp_path)
    engine.append({"role": "assistant", "content": "", "tool_calls": [_call("call_1"), _call("call_2")]})
    engine.append({"role": "tool", "tool_call_id": "call_1", "content": "the first one"})
    restored = ContextEngine(session, store, EventBus(), ContextConfig(), FakeModel(), cwd=tmp_path)
    restored.restore()
    messages = restored.build_messages()
    assert [message.get("tool_call_id") for message in messages[1:]] == ["call_1", "call_2"]
    assert messages[1]["content"] == "the first one"
    assert messages[2]["content"] == MISSING_RESULT


def test_a_rewound_session_can_still_talk_to_the_model(tmp_path):
    """The rewind drops the result of a call, and the model is told it is gone."""
    engine = make_engine(tmp_path)
    engine.append({"role": "user", "content": "hello"})
    engine.append({"role": "assistant", "content": "", "tool_calls": [_call("call_1")]})
    engine.append({"role": "tool", "tool_call_id": "call_1", "content": "the result"})
    engine.rewind_to(2)
    assert _without_marks(engine.build_messages())[-1] == {
        "role": "tool",
        "tool_call_id": "call_1",
        "content": MISSING_RESULT,
    }


def test_a_history_that_is_complete_is_left_alone(tmp_path):
    store = SessionStore(tmp_path / "sessions")
    session = store.create(tmp_path)
    engine = ContextEngine(session, store, EventBus(), ContextConfig(), FakeModel(), cwd=tmp_path)
    engine.append({"role": "assistant", "content": "", "tool_calls": [_call("call_1")]})
    engine.append({"role": "tool", "tool_call_id": "call_1", "content": "the result"})
    restored = ContextEngine(session, store, EventBus(), ContextConfig(), FakeModel(), cwd=tmp_path)
    restored.restore()
    assert _without_marks(restored.build_messages())[-1] == {
        "role": "tool",
        "tool_call_id": "call_1",
        "content": "the result",
    }


def test_estimated_tokens_grows_with_the_history(tmp_path):
    engine = make_engine(tmp_path)
    before = engine.estimated_tokens()
    engine.append({"role": "user", "content": "x" * 1000})
    assert engine.estimated_tokens() > before


def test_the_model_is_told_about_the_permission_mode(tmp_path):
    policy = PermissionPolicy(PermissionMode.READONLY, [], cwd=tmp_path)
    engine = make_engine(tmp_path, policy=policy)
    contents = [message["content"] for message in engine.build_messages()]
    assert any('<permission_mode mode="readonly">' in content for content in contents)


def test_the_note_follows_the_mode_when_it_changes(tmp_path):
    policy = PermissionPolicy(PermissionMode.DEFAULT, [], cwd=tmp_path)
    engine = make_engine(tmp_path, policy=policy)
    assert not any("permission_mode" in message["content"] for message in engine.build_messages())
    policy.mode = PermissionMode.PLAN
    assert any('<permission_mode mode="plan">' in message["content"] for message in engine.build_messages())


def test_the_part_that_changes_with_every_round_comes_last(tmp_path):
    """The mode and the task list change in every round: they come after the history.

    The cache marks are before them, so a new task list does not throw the
    cache away.
    """
    policy = PermissionPolicy(PermissionMode.PLAN, [], cwd=tmp_path)
    engine = make_engine(tmp_path, policy=policy)
    engine.append({"role": "user", "content": "hello"})
    engine.session.metadata["todos"] = [{"content": "write it", "status": "in_progress"}]
    messages = engine.build_messages()
    assert [message["content"] for message in messages[:1]] == ["hello"]
    assert "permission_mode" in messages[-2]["content"]
    assert "write it" in messages[-1]["content"]
    assert not messages[-1].get(CACHE_BREAKPOINT)
    assert not messages[-2].get(CACHE_BREAKPOINT)


def test_the_cache_marks_are_where_the_cache_can_be_read(tmp_path):
    """The stable part and the ends of the history are the marks."""
    (tmp_path / "AGENTS.md").write_text("be careful", encoding="utf-8")
    engine = make_engine(tmp_path, system_prompt="sys")
    engine.append({"role": "user", "content": "q0"})
    engine.append({"role": "assistant", "content": "a0"})
    engine.append({"role": "user", "content": "q1"})
    messages = engine.build_messages()
    marked = [index for index, message in enumerate(messages) if message.get(CACHE_BREAKPOINT)]
    assert marked == [1, 3, 4]
    """The instructions, the end of the last turn and the end of the history."""


def test_the_mark_of_the_turn_does_not_move_while_the_turn_runs(tmp_path):
    """The part before the turn is read from the cache in every round of the turn."""
    engine = make_engine(tmp_path)
    engine.append({"role": "user", "content": "q0"})
    engine.append({"role": "assistant", "content": "a0"})
    engine.append({"role": "user", "content": "q1"})
    marked = [message["content"] for message in engine.build_messages() if message.get(CACHE_BREAKPOINT)]
    engine.append({"role": "assistant", "content": "a1"})
    engine.append({"role": "tool", "tool_call_id": "1", "content": "the result"})
    grown = [message["content"] for message in engine.build_messages() if message.get(CACHE_BREAKPOINT)]
    assert marked[0] == grown[0] == "a0"


def test_the_note_of_the_model_does_not_change_the_log(tmp_path):
    """The log says what was said: the note that takes the place of the message
    does not rewrite the message that was published."""
    seen: list[dict] = []
    store = SessionStore(tmp_path / "sessions")
    session = store.create(tmp_path)
    bus = EventBus()
    bus.subscribe(EventType.ASSISTANT_MESSAGE, lambda event: seen.append(event.payload["message"]))
    engine = ContextEngine(
        session,
        store,
        bus,
        ContextConfig(),
        FakeModel(),
        cwd=tmp_path,
        user_home=tmp_path / "home",
    )

    message = {"role": "assistant", "content": "the diff of the changes"}
    engine.append(message, ephemeral="the changes are not in the context anymore")
    engine.forget_ephemeral()

    assert seen[0]["content"] == "the diff of the changes"
    """What the listeners saw is what the model said."""
    assert message["content"] == "the diff of the changes"
    """The message of the caller is not touched."""
    assert engine.history.messages[0]["content"] == "the changes are not in the context anymore"
    """The context keeps the note, so that the bulk of the message is gone."""
