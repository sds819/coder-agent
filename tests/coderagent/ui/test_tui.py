"""The terminal interface: the widgets and the app."""

import asyncio
import json
import subprocess
import threading
import time

import pytest

from coderagent.config.schema import Config
from coderagent.core.events import Event, EventBus, EventType
from coderagent.core.session import SessionStore
from coderagent.run import build_loop
from coderagent.testing.scripted_model import ScriptedModel
from coderagent.tools.permissions import ApprovalDecision
from coderagent.ui.widgets.diff_view import make_diff, prospective_diff
from coderagent.ui.widgets.session_picker import SessionPicker
from coderagent.ui.widgets.tool_card import summarize

pytest.importorskip("textual")

from textual.containers import VerticalScroll  # noqa: E402

from coderagent.ui.tui import CoderApp, TUIAprover  # noqa: E402
from coderagent.ui.widgets import (  # noqa: E402
    FileTree,
    MarkdownMessage,
    MessageBlock,
    TodoPanel,
    ToolCard,
    WorkingDots,
)
from coderagent.ui.widgets.prompt import Prompt  # noqa: E402


def _app(tmp_path, responses=None, mode="default", markdown=True, include_dirs=None, model=None, dense=True):
    config = Config()
    config.permissions.mode = mode
    config.permissions.include_dirs = include_dirs or []
    config.ui.markdown = markdown
    config.ui.dense = dense
    config.model.capabilities = {"scripted": {"image": True}}
    """The model of the tests looks at pictures."""
    bus = EventBus()
    approver = TUIAprover(bus)
    model = model or ScriptedModel(responses or [{"role": "assistant", "content": "hello", "extra": {"cost": 0.0}}])
    loop = build_loop(config, tmp_path, bus=bus, approver=approver, model=model)
    return CoderApp(config, tmp_path, bus=bus, approver=approver, store=loop.store, session=loop.session, loop=loop)


async def _wait_for(predicate, timeout=10.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        await asyncio.sleep(0.05)
    return False


def _assistant_blocks(app) -> list:
    """The answer of the agent: the plain block while it arrives, the Markdown when it is complete."""
    rendered = list(app.query(MarkdownMessage))
    if rendered:
        return rendered
    return [block for block in app.query(MessageBlock) if block.role == "assistant"]


def _command_blocks(app) -> list:
    return [block for block in app.query(MessageBlock) if block.role == "command"]


def test_the_diff_of_two_texts():
    diff = make_diff("one\ntwo\n", "one\nthree\n", "a.py")
    assert "-two" in diff
    assert "+three" in diff
    assert "a/a.py" in diff


def test_the_diff_a_tool_is_about_to_make(tmp_path):
    (tmp_path / "a.py").write_text("one\ntwo\n", encoding="utf-8")
    diff = prospective_diff("edit", {"path": "a.py", "old_string": "two", "new_string": "three"}, tmp_path)
    assert "-two" in diff
    assert "+three" in diff


def test_the_diff_of_a_new_file(tmp_path):
    diff = prospective_diff("write", {"path": "b.py", "content": "hello\n"}, tmp_path)
    assert "+hello" in diff


def test_the_summary_of_the_arguments():
    assert summarize({"path": "a.py"}) == "path=a.py"
    assert summarize({"command": "ls"}) == "command=ls"
    assert summarize({}) == ""


def test_the_dots_say_that_the_agent_is_working(tmp_path):
    """The agent is thinking: the dots show, and they go when it says something."""
    app = _app(tmp_path)
    seen = []

    async def go():
        async with app.run_test() as pilot:
            app.bus.publish(
                Event(type=EventType.STATE_CHANGE, session_id="", timestamp=0.0, payload={"state": "thinking"})
            )
            await pilot.pause()
            seen.append(len(list(app.query(WorkingDots))))
            app.bus.publish(Event(type=EventType.STATE_CHANGE, session_id="", timestamp=0.0, payload={"state": "done"}))
            await pilot.pause()
            seen.append(len(list(app.query(WorkingDots))))

    asyncio.run(go())
    assert seen == [1, 0]


def test_the_dots_stay_while_the_agent_waits_for_an_answer(tmp_path):
    """The agent waits for the user: the turn is not over, so the dots stay."""
    app = _app(tmp_path)
    seen = []

    async def go():
        async with app.run_test() as pilot:
            app.bus.publish(
                Event(
                    type=EventType.STATE_CHANGE,
                    session_id="",
                    timestamp=0.0,
                    payload={"state": "awaiting_approval"},
                )
            )
            await pilot.pause()
            seen.append(len(list(app.query(WorkingDots))))

    asyncio.run(go())
    assert seen == [1]


def test_the_bar_says_that_the_agent_waits_for_the_user(tmp_path):
    """The bar is the only place that says the agent waits for an answer.

    A redraw that knows nothing about the state must not erase the one that is
    there: the vocabulary of tiktoken arrives late and redraws the bar.
    """
    app = _app(tmp_path)
    seen = []

    async def go():
        async with app.run_test() as pilot:
            app.bus.publish(
                Event(
                    type=EventType.STATE_CHANGE,
                    session_id="",
                    timestamp=0.0,
                    payload={"state": "awaiting_approval"},
                )
            )
            await pilot.pause()
            seen.append(str(app.query_one("#status").render()))
            app._update_status()
            await pilot.pause()
            seen.append(str(app.query_one("#status").render()))

    asyncio.run(go())
    assert "waiting for you" in seen[0]
    assert "waiting for you" in seen[1]


def test_no_dots_are_left_after_a_turn(tmp_path):
    """The dots are the sign that the agent works: a turn that is over has none."""
    app = _app(tmp_path)

    async def go():
        async with app.run_test() as pilot:
            await pilot.press(*"hello")
            await pilot.press("enter")
            assert await _wait_for(lambda: _assistant_blocks(app))
            assert await _wait_for(lambda: not list(app.query(WorkingDots)))

    asyncio.run(go())


def test_the_dots_move(tmp_path):
    """The dots are an animation, not a sign that stands still."""
    app = _app(tmp_path)
    frames = []

    async def go():
        async with app.run_test() as pilot:
            app.bus.publish(
                Event(type=EventType.STATE_CHANGE, session_id="", timestamp=0.0, payload={"state": "thinking"})
            )
            await pilot.pause()
            for _ in range(6):
                frames.append(app.query_one(WorkingDots).content)
                await asyncio.sleep(0.2)

    asyncio.run(go())
    assert len(set(frames)) > 1


def test_the_app_shows_the_answer(tmp_path):
    app = _app(tmp_path)
    blocks = []

    async def go():
        async with app.run_test() as pilot:
            await pilot.press(*"hello")
            await pilot.press("enter")
            assert await _wait_for(lambda: _assistant_blocks(app))
            blocks.extend(_assistant_blocks(app))

    asyncio.run(go())
    assert blocks[0].content == "hello"


def test_the_answer_is_rendered_as_markdown(tmp_path):
    """The answer of the agent is Markdown: the code blocks and the lists look right."""
    answer = "# Title\n\n- one\n- two\n"
    app = _app(tmp_path, responses=[{"role": "assistant", "content": answer, "extra": {"cost": 0.0}}])
    blocks = []

    async def go():
        async with app.run_test() as pilot:
            await pilot.press(*"hello")
            await pilot.press("enter")
            assert await _wait_for(lambda: _assistant_blocks(app))
            blocks.extend(_assistant_blocks(app))

    asyncio.run(go())
    assert isinstance(blocks[0], MarkdownMessage)
    assert blocks[0].content == answer


def test_the_markdown_can_be_turned_off(tmp_path):
    """The user who wants plain text gets plain text."""
    app = _app(tmp_path, markdown=False)
    blocks = []

    async def go():
        async with app.run_test() as pilot:
            await pilot.press(*"hello")
            await pilot.press("enter")
            assert await _wait_for(lambda: _assistant_blocks(app))
            blocks.extend(_assistant_blocks(app))

    asyncio.run(go())
    assert not list(app.query(MarkdownMessage))
    assert blocks[0].content == "hello"


def test_the_image_reaches_the_model(tmp_path):
    """The `/image` command sends the picture with the text that goes with it."""
    import base64

    (tmp_path / "shot.png").write_bytes(
        base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
        )
    )
    app = _app(tmp_path)

    async def go():
        async with app.run_test() as pilot:
            await pilot.press(*"/image shot.png what is this")
            await pilot.press("enter")
            assert await _wait_for(lambda: _assistant_blocks(app))

    asyncio.run(go())
    content = app.loop.model.backend.calls[0][-1]["content"]
    assert content[0] == {"type": "text", "text": "what is this"}
    assert content[1]["image_url"]["url"].startswith("data:image/png;base64,")


def test_the_status_bar_shows_the_session(tmp_path):
    app = _app(tmp_path)
    bar = []

    async def go():
        async with app.run_test():
            await asyncio.sleep(0.1)
            bar.append(app.query_one("StatusBar"))

    asyncio.run(go())
    assert bar[0].model == app.loop.model.backend.model_name
    assert bar[0].mode == "default"


def test_the_app_loads_litellm_while_it_waits_for_the_user(tmp_path):
    """The screen is up and litellm loads behind it: the first prompt does not wait."""
    from models_access.litellm import litellm_module

    litellm_module.cache_clear()
    app = _app(tmp_path)

    async def go():
        async with app.run_test():
            assert await _wait_for(lambda: litellm_module.cache_info().currsize == 1, timeout=30)

    asyncio.run(go())


def test_the_status_bar_shows_the_sandbox_when_it_is_not_local():
    from coderagent.ui.widgets import StatusBar

    bar = StatusBar()
    bar.update_status(model="m", sandbox="swerex_docker", mode="default")
    assert "swerex_docker" in str(bar.render())
    bar.update_status(sandbox="local")
    assert "local" not in str(bar.render())


def test_the_status_bar_says_that_the_money_of_a_model_without_a_price_is_unknown():
    from coderagent.ui.widgets import StatusBar

    bar = StatusBar()
    bar.update_status(model="m", cost=0.0, priced=False)
    assert "$?" in str(bar.render())
    bar.update_status(priced=True)
    assert "$0.0000" in str(bar.render())


def test_a_command_is_answered(tmp_path):
    app = _app(tmp_path)
    blocks = []

    async def go():
        async with app.run_test() as pilot:
            await pilot.press(*"/help")
            await pilot.press("enter")
            assert await _wait_for(lambda: _command_blocks(app))
            blocks.extend(_command_blocks(app))

    asyncio.run(go())
    assert "compact" in blocks[0].content


def test_a_command_does_not_touch_the_answer_of_the_agent(tmp_path):
    """The answer of a command is a message of its own: the answer of the agent stays."""
    app = _app(tmp_path)
    answers = []
    commands = []

    async def go():
        async with app.run_test() as pilot:
            await pilot.press(*"hello")
            await pilot.press("enter")
            assert await _wait_for(lambda: _assistant_blocks(app))
            await pilot.press(*"/help")
            await pilot.press("enter")
            assert await _wait_for(lambda: _command_blocks(app))
            answers.extend(_assistant_blocks(app))
            commands.extend(_command_blocks(app))

    asyncio.run(go())
    assert answers[0].content == "hello"
    assert "compact" in commands[0].content


def test_the_command_that_was_typed_is_shown(tmp_path):
    app = _app(tmp_path)
    typed = []

    async def go():
        async with app.run_test() as pilot:
            await pilot.press(*"/help")
            await pilot.press("enter")
            assert await _wait_for(lambda: _command_blocks(app))
            typed.extend(block.content for block in app.query(MessageBlock) if block.role == "user")

    asyncio.run(go())
    assert typed == ["/help"]


def test_a_custom_command_does_not_hold_the_interface(tmp_path):
    """The turn of a custom command runs in a thread: the screen keeps drawing."""
    commands = tmp_path / ".coderagent" / "commands"
    commands.mkdir(parents=True)
    (commands / "hi.md").write_text("---\ndescription: Say hi\n---\nSay hi.\n", encoding="utf-8")
    threads = []

    def answer(messages):
        threads.append(threading.get_ident())
        return {"role": "assistant", "content": "hi", "extra": {"cost": 0.0}}

    app = _app(tmp_path, model=ScriptedModel(side_effect=answer))

    async def go():
        async with app.run_test() as pilot:
            await pilot.press(*"/hi")
            await pilot.press("enter")
            assert await _wait_for(lambda: bool(threads))
            assert await _wait_for(lambda: _command_blocks(app))

    asyncio.run(go())
    assert threads[0] != app._thread_id


def test_the_card_of_a_tool_call_is_shown(tmp_path):
    call = {
        "id": "call_1",
        "type": "function",
        "function": {"name": "bash", "arguments": '{"command": "sh -c \'echo hi\'"}'},
    }
    app = _app(
        tmp_path,
        responses=[
            {"role": "assistant", "content": "", "tool_calls": [call], "extra": {"cost": 0.0}},
            {"role": "assistant", "content": "done", "extra": {"cost": 0.0}},
        ],
        mode="bypass",
    )
    cards = []

    async def go():
        async with app.run_test() as pilot:
            await pilot.press(*"run it")
            await pilot.press("enter")
            assert await _wait_for(lambda: app.query(ToolCard))
            assert await _wait_for(lambda: any(card.content for card in app.query(ToolCard)))
            cards.extend(app.query(ToolCard))

    asyncio.run(go())
    assert cards[0].tool == "bash"
    assert "hi" in cards[0].content


def test_the_card_of_a_running_tool_shows_the_dots(tmp_path):
    """The tool is running: the dots grow and shrink, and they are not the old sign."""
    app = _app(tmp_path)
    frames = []

    async def go():
        async with app.run_test() as pilot:
            card = ToolCard("bash", {"command": "ls"})
            app.query_one("#conversation", VerticalScroll).mount(card)
            await pilot.pause()
            for _ in range(6):
                frames.append(str(card.render()))
                await asyncio.sleep(0.2)
            card.finish("done")

    asyncio.run(go())
    assert len(set(frames)) > 1
    assert all("…" not in frame for frame in frames)


def test_the_brackets_of_the_model_do_not_break_the_message():
    """The text of the model is not markup: a bracket in it must not break the widget."""
    from textual.content import Content

    from coderagent.ui.widgets import MessageBlock

    text = "[Function(name='read'), id='call_1', type='function')] and [1]"
    block = MessageBlock("assistant", text)
    assert block.content == text
    assert text in str(Content.from_markup(block.render()))


def test_the_brackets_of_the_model_do_not_break_the_card():
    """The output of a tool is not markup either."""
    from textual.content import Content

    from coderagent.ui.widgets import ToolCard

    text = "[Function(name='read'), id='call_1', type='function')]"
    card = ToolCard("read", {"path": text})
    card.finish(text, False, "")
    assert card.content == text
    assert text in str(Content.from_markup(card.render()))


def test_a_message_with_brackets_is_shown(tmp_path):
    from textual.widgets import Markdown

    answer = "[Function(name='read'), id='call_1', type='function')]"
    app = _app(tmp_path, responses=[{"role": "assistant", "content": answer, "extra": {"cost": 0.0}}])
    blocks = []
    sources = []

    async def go():
        async with app.run_test() as pilot:
            await pilot.press(*"hello")
            await pilot.press("enter")
            assert await _wait_for(lambda: _assistant_blocks(app))
            assert await _wait_for(lambda: list(app.query(Markdown)))
            blocks.extend(_assistant_blocks(app))
            sources.append(app.query_one(Markdown).source)

    asyncio.run(go())
    assert blocks[0].content == answer
    assert answer in sources[0]


def test_the_approval_is_asked_and_the_tool_runs(tmp_path):
    call = {
        "id": "call_1",
        "type": "function",
        "function": {"name": "bash", "arguments": '{"command": "sh -c \'echo hi\'"}'},
    }
    app = _app(
        tmp_path,
        responses=[
            {"role": "assistant", "content": "", "tool_calls": [call], "extra": {"cost": 0.0}},
            {"role": "assistant", "content": "done", "extra": {"cost": 0.0}},
        ],
        mode="default",
    )
    asked = []

    async def go():
        async with app.run_test() as pilot:
            await pilot.press(*"write it")
            await pilot.press("enter")
            assert await _wait_for(lambda: app.pending_approval is not None)
            asked.append(app.pending_approval.tool)
            await pilot.press("y")
            assert await _wait_for(lambda: app.pending_approval is None)

    asyncio.run(go())
    assert asked == ["bash"]


def test_the_answers_are_picked_with_the_arrow_keys(tmp_path):
    call = {
        "id": "call_1",
        "type": "function",
        "function": {"name": "bash", "arguments": '{"command": "sh -c \'echo hi\'"}'},
    }
    app = _app(
        tmp_path,
        responses=[
            {"role": "assistant", "content": "", "tool_calls": [call], "extra": {"cost": 0.0}},
            {"role": "assistant", "content": "done", "extra": {"cost": 0.0}},
        ],
        mode="default",
    )
    decisions = []
    answer = app.approver.answer

    def record(key, decision):
        decisions.append(decision)
        answer(key, decision)

    app.approver.answer = record

    async def go():
        async with app.run_test() as pilot:
            await pilot.press(*"write it")
            await pilot.press("enter")
            assert await _wait_for(lambda: app.pending_approval is not None)
            prompt = app.pending_approval
            assert prompt.selected_key == "y"
            await pilot.press("right")
            assert prompt.selected_key == "n"
            await pilot.press("down")
            assert prompt.selected_key == "a"
            await pilot.press("up")
            assert prompt.selected_key == "n"
            await pilot.press("left")
            assert prompt.selected_key == "y"
            await pilot.press("right")
            await pilot.press("enter")
            assert await _wait_for(lambda: app.pending_approval is None)

    asyncio.run(go())
    assert decisions == [ApprovalDecision.DENY]


def test_the_selected_answer_is_red(tmp_path):
    from coderagent.ui.widgets import ApprovalPrompt

    prompt = ApprovalPrompt("bash", {"command": "ls"}, "")
    assert "\\[[red]*[/red]] [bold]y[/bold] allow" in prompt.options.markup()
    assert "\\[[gray]-[/gray]] [bold]n[/bold] deny" in prompt.options.markup()
    prompt.move(1)
    assert "\\[[red]*[/red]] [bold]n[/bold] deny" in prompt.options.markup()
    assert "\\[[red]*[/red]] [bold]y[/bold] allow" not in prompt.options.markup()


def test_the_answers_are_one_per_line_and_numbered(tmp_path):
    from coderagent.ui.widgets import ApprovalPrompt

    prompt = ApprovalPrompt("bash", {"command": "ls"}, "")
    lines = prompt.options.markup().split("\n")
    assert len(lines) == 4
    assert lines[0].startswith("[bold]1[/bold] ")
    assert "[bold]y[/bold] allow" in lines[0]
    assert lines[1].startswith("[gray]2[/gray] ")
    assert "[bold]n[/bold] deny" in lines[1]
    assert lines[2].startswith("[gray]3[/gray] ")
    assert "[bold]a[/bold] always allow" in lines[2]


def test_several_answers_can_be_picked(tmp_path):
    from coderagent.ui.widgets import Options

    options = Options((("y", "allow"), ("n", "deny"), ("a", "always allow")), multi=True)
    assert options.selected_keys == ["y"]
    options.toggle(2)
    options.toggle(2)
    assert options.selected_keys == ["y"]
    options.toggle(1)
    assert options.selected_keys == ["y", "n"]
    assert options.markup().count("\\[[red]*[/red]]") == 2
    options.move(1)
    assert options.selected_keys == ["y", "n"]
    assert options.markup().count("\\[[gray]-[/gray]]") == 1


def _repo(tmp_path):
    """A repository with one commit."""
    for args in (
        ["git", "init"],
        ["git", "config", "user.email", "t@e.com"],
        ["git", "config", "user.name", "T"],
    ):
        subprocess.run(args, cwd=tmp_path, check=True, capture_output=True)
    (tmp_path / "a.py").write_text("print('a')\n", encoding="utf-8")
    subprocess.run(["git", "add", "a.py"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "first"], cwd=tmp_path, check=True, capture_output=True)


def test_the_review_command_gives_the_diff_to_the_model(tmp_path):
    """The review is a turn of the session: the diff goes into the prompt."""
    _repo(tmp_path)
    (tmp_path / "a.py").write_text("print('b')\n", encoding="utf-8")
    app = _app(tmp_path)

    async def go():
        async with app.run_test() as pilot:
            await pilot.press(*"/review")
            await pilot.press("enter")
            assert await _wait_for(lambda: _assistant_blocks(app))

    asyncio.run(go())
    assert "+print('b')" in str(app.loop.model.backend.calls[0])


def test_the_exit_command_leaves_the_interface(tmp_path):
    app = _app(tmp_path)

    async def go():
        async with app.run_test() as pilot:
            await pilot.press(*"/exit")
            await pilot.press("enter")
            await pilot.pause()
            return app.is_running

    assert asyncio.run(go()) is False


def test_the_approver_waits_for_the_answer(tmp_path):
    bus = EventBus()
    approver = TUIAprover(bus)
    seen = []
    bus.subscribe(EventType.APPROVAL_REQUEST, lambda event: seen.append(event.payload))
    results = []

    thread = threading.Thread(target=lambda: results.append(approver.request("bash", {"command": "ls"}, "why")))
    thread.start()
    for _ in range(200):
        if seen:
            break
        time.sleep(0.01)
    assert seen[0]["tool"] == "bash"
    approver.answer(seen[0]["id"], ApprovalDecision.ALLOW)
    thread.join(timeout=5)
    assert results[0] is ApprovalDecision.ALLOW


def test_the_messages_that_were_sent_can_be_seen_again(tmp_path):
    """The up and down keys walk through the messages the user sent."""
    app = _app(tmp_path)

    async def go():
        async with app.run_test() as pilot:
            await pilot.press(*"first")
            await pilot.press("enter")
            await pilot.press(*"second")
            await pilot.press("enter")
            await pilot.press("up")
            assert app.query_one("#input", Prompt).text == "second"
            await pilot.press("up")
            assert app.query_one("#input", Prompt).text == "first"
            await pilot.press("down")
            assert app.query_one("#input", Prompt).text == "second"
            await pilot.press("down")
            assert app.query_one("#input", Prompt).text == ""

    asyncio.run(go())


def test_the_message_that_is_being_written_is_kept(tmp_path):
    """Walking back in the history and forward again gives the draft back."""
    app = _app(tmp_path)

    async def go():
        async with app.run_test() as pilot:
            await pilot.press(*"sent")
            await pilot.press("enter")
            await pilot.press(*"draft")
            await pilot.press("up")
            assert app.query_one("#input", Prompt).text == "sent"
            await pilot.press("down")
            assert app.query_one("#input", Prompt).text == "draft"

    asyncio.run(go())


@pytest.mark.parametrize("key", ["ctrl+enter", "alt+enter", "ctrl+j"])
def test_the_keys_that_break_the_line_do_not_send_the_question(key, tmp_path):
    """The enter sends the question. The ctrl+enter, the alt+enter and the
    ctrl+j break the line: the question is written in many lines."""
    app = _app(tmp_path)

    async def go():
        async with app.run_test() as pilot:
            await pilot.press(*"first")
            await pilot.press(key)
            await pilot.press(*"second")
            assert app.query_one("#input", Prompt).text == "first\nsecond"
            await pilot.press("enter")
            assert await _wait_for(lambda: _assistant_blocks(app))
            assert app.query_one("#input", Prompt).text == ""

    asyncio.run(go())
    messages = app.loop.context.history.messages
    assert messages[-2]["content"] == "first\nsecond"


def test_the_enter_key_sends_the_question(tmp_path):
    """The enter sends the question of the user, and the input is empty again."""
    app = _app(tmp_path)

    async def go():
        async with app.run_test() as pilot:
            await pilot.press(*"hello")
            await pilot.press("enter")
            assert await _wait_for(lambda: _assistant_blocks(app))
            assert app.query_one("#input", Prompt).text == ""

    asyncio.run(go())


def test_a_session_can_be_picked(tmp_path):
    """The panel of the sessions continues the one that is picked."""
    app = _app(tmp_path)
    commands = []

    async def go():
        async with app.run_test() as pilot:
            await pilot.press("ctrl+o")
            await pilot.pause()
            assert isinstance(app.screen, SessionPicker)
            await pilot.press("enter")
            await pilot.pause()
            commands.extend(_command_blocks(app))

    asyncio.run(go())
    assert commands[0].content == f"Resumed {app.loop.session.id}"


def test_the_picker_shows_the_first_question(tmp_path):
    """The panel of the sessions lists them under their first question."""
    store = SessionStore(tmp_path / "sessions")
    session = store.create(tmp_path)
    store.append(
        session.id,
        Event(type=EventType.USER_MESSAGE, session_id=session.id, timestamp=1.0, payload={"content": "fix the bug"}),
    )

    label = SessionPicker.label(store.rebuild(session.id))

    assert "fix the bug" in label
    assert session.id not in label


def test_the_turn_is_told_to_the_terminal(tmp_path):
    """The notification says what the agent answered."""
    app = _app(tmp_path)

    async def go():
        async with app.run_test() as pilot:
            await pilot.press(*"hello")
            await pilot.press("enter")
            assert await _wait_for(lambda: _assistant_blocks(app))

    asyncio.run(go())
    assert app._notification() == "\x1b]777;notify;coder;hello\x07"


def test_a_file_is_completed_in_the_input(tmp_path):
    """The `@` of the input completes the path of a file."""
    (tmp_path / "README.md").write_text("# hi\n", encoding="utf-8")
    app = _app(tmp_path)
    suggestions = []

    async def go():
        async with app.run_test() as pilot:
            await pilot.press(*"look at @READ")
            await asyncio.sleep(0.2)
            prompt = app.query_one("#input", Prompt)
            suggestions.append(prompt.text + prompt.suggestion)

    asyncio.run(go())
    assert suggestions[0] == "look at @README.md"


def test_the_tree_of_the_files_can_be_shown(tmp_path):
    """`ctrl+t` shows the files of the working directory beside the conversation."""
    (tmp_path / "a.py").write_text("one\n", encoding="utf-8")
    app = _app(tmp_path)

    async def go():
        async with app.run_test() as pilot:
            tree = app.query_one("#files", FileTree)
            assert not tree.display
            await pilot.press("ctrl+t")
            await pilot.pause()
            assert tree.display
            assert "a.py" in [str(node.label) for node in tree.root.children]

    asyncio.run(go())


def test_the_tree_of_the_files_shows_the_directories_that_are_open(tmp_path):
    """`ctrl+t` shows the directories the user opened to the agent, and nothing else."""
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "note.txt").write_text("hello\n", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("no\n", encoding="utf-8")
    app = _app(tmp_path, include_dirs=[str(workspace)])

    async def go():
        async with app.run_test() as pilot:
            tree = app.query_one("#files", FileTree)
            await pilot.press("ctrl+t")
            await pilot.pause()
            labels = [str(node.label) for node in tree.root.children]
            assert "note.txt" in labels
            assert "secret.txt" not in labels

    asyncio.run(go())


def test_a_turn_that_was_cut_off_says_why_it_ended(tmp_path, monkeypatch):
    """The agent goes quiet at the ceiling of the model calls: the user has to know."""
    monkeypatch.setenv("MSWEA_CODER_HOME", str(tmp_path / "coder"))
    monkeypatch.setenv("MSWEA_MODEL_HOME", str(tmp_path / "layer"))
    (tmp_path / "coder").mkdir(parents=True, exist_ok=True)
    (tmp_path / "coder" / "config.yaml").write_text(
        "model:\n  model_name: deepseek/deepseek-flash\n  models:\n    deepseek/deepseek-flash:\n      api_key: sk-test\n",
        encoding="utf-8",
    )
    """A model with a key: the interface has nothing to say about the model
    before the turn, so the notice of the ceiling is the first one."""
    call = {
        "id": "call_1",
        "type": "function",
        "function": {"name": "read", "arguments": '{"path": "a.txt"}'},
    }
    app = _app(
        tmp_path,
        responses=[{"role": "assistant", "content": "", "tool_calls": [call], "extra": {"cost": 0.0}}],
        mode="default",
    )
    app.loop.max_turns = 1
    notices = []

    async def go():
        async with app.run_test() as pilot:
            await pilot.press(*"run it")
            await pilot.press("enter")
            assert await _wait_for(
                lambda: [
                    b for b in app.query(MessageBlock) if b.role == "notice" and "ceiling of 1 model calls" in b.content
                ]
            )
            notices.extend(b for b in app.query(MessageBlock) if b.role == "notice")

    asyncio.run(go())
    assert "ceiling of 1 model calls" in notices[0].content


@pytest.mark.parametrize("height", [30, 20, 12, 8])
def test_the_input_is_a_region_of_its_own(tmp_path, height):
    """The input is below the conversation, and it never lies over it.

    The conversation scrolls in the room that is left: the input takes its own
    rows at the bottom, and the two never share one.
    """
    app = _app(tmp_path)
    regions = {}

    async def go():
        async with app.run_test(size=(100, height)) as pilot:
            await pilot.pause()
            regions["conversation"] = app.query_one("#conversation", VerticalScroll).region
            regions["input"] = app.query_one("#input", Prompt).region

    asyncio.run(go())
    conversation, input_box = regions["conversation"], regions["input"]
    assert input_box.y >= conversation.y + conversation.height
    assert input_box.y + input_box.height <= height


def test_the_task_list_does_not_lie_over_the_conversation(tmp_path):
    """The task list grows the region at the bottom: the conversation gives way."""
    app = _app(tmp_path)
    regions = {}

    async def go():
        async with app.run_test(size=(100, 20)) as pilot:
            await pilot.pause()
            app.query_one("#todos", TodoPanel).show_todos(
                [{"content": "Read the file", "status": "pending"} for _ in range(4)]
            )
            await pilot.pause()
            regions["conversation"] = app.query_one("#conversation", VerticalScroll).region
            regions["input"] = app.query_one("#input", Prompt).region
            regions["todos"] = app.query_one("#todos", TodoPanel).region

    asyncio.run(go())
    conversation, input_box, todos = regions["conversation"], regions["input"], regions["todos"]
    assert input_box.y >= conversation.y + conversation.height
    assert todos.y >= input_box.y + input_box.height


def test_the_file_tree_stands_beside_the_conversation(tmp_path):
    """The tree is a column of its own: it never runs under the input."""
    app = _app(tmp_path)
    regions = {}

    async def go():
        async with app.run_test(size=(100, 20)) as pilot:
            await pilot.pause()
            app.query_one("#files", FileTree).display = True
            await pilot.pause()
            regions["files"] = app.query_one("#files", FileTree).region
            regions["input"] = app.query_one("#input", Prompt).region

    asyncio.run(go())
    files, input_box = regions["files"], regions["input"]
    assert files.x + files.width <= input_box.x


def test_the_question_of_the_agent_is_where_the_user_can_see_it(tmp_path):
    """The approval prompt has a place of its own: it is not below the fold.

    In the scroll of the conversation it came after everything else, and a
    long conversation pushed it out of the screen.
    """
    app = _app(tmp_path)
    regions = {}

    async def go():
        async with app.run_test(size=(100, 24)) as pilot:
            await pilot.pause()
            for number in range(20):
                app._add_message("user", f"question {number}")
            await pilot.pause()
            app.bus.publish(
                Event(
                    type=EventType.APPROVAL_REQUEST,
                    session_id="",
                    timestamp=0.0,
                    payload={"id": "1", "tool": "write", "params": {"path": "a.py", "content": "x"}, "reason": ""},
                )
            )
            await pilot.pause()
            await asyncio.sleep(0.2)
            await pilot.pause()
            regions["prompt"] = app.query_one("#prompt").region
            regions["conversation"] = app.query_one("#conversation").region
            regions["input"] = app.query_one("#input", Prompt).region
            regions["screen"] = app.screen.region

    asyncio.run(go())
    prompt, conversation, input_box, screen = (
        regions["prompt"],
        regions["conversation"],
        regions["input"],
        regions["screen"],
    )
    assert conversation.y + conversation.height <= prompt.y
    assert prompt.y + prompt.height <= input_box.y
    assert prompt.y + prompt.height <= screen.height


def test_a_long_question_does_not_push_the_input_away(tmp_path):
    """A long diff scrolls in the place of the question: the input stays.

    The place of the question is bounded. Without the bound the question
    grew with the diff and the input went off the screen.
    """
    app = _app(tmp_path)
    regions = {}

    async def go():
        async with app.run_test(size=(100, 24)) as pilot:
            await pilot.pause()
            app.bus.publish(
                Event(
                    type=EventType.APPROVAL_REQUEST,
                    session_id="",
                    timestamp=0.0,
                    payload={
                        "id": "1",
                        "tool": "write",
                        "params": {"path": "a.py", "content": "\n".join(f"+line {n}" for n in range(40))},
                        "reason": "",
                    },
                )
            )
            await pilot.pause()
            await asyncio.sleep(0.2)
            await pilot.pause()
            regions["prompt"] = app.query_one("#prompt").region
            regions["input"] = app.query_one("#input", Prompt).region
            regions["screen"] = app.screen.region

    asyncio.run(go())
    prompt, input_box, screen = regions["prompt"], regions["input"], regions["screen"]
    assert prompt.y + prompt.height <= input_box.y
    assert input_box.y + input_box.height <= screen.height


def test_the_question_goes_away_after_the_answer(tmp_path):
    """The answer is given: the prompt leaves and the input is free again."""
    app = _app(tmp_path)

    async def go():
        async with app.run_test(size=(100, 24)) as pilot:
            await pilot.pause()
            app._show_approval({"id": "1", "tool": "bash", "params": {"command": "ls"}, "reason": ""})
            await pilot.pause()
            assert app.query_one("#prompt").display
            app._decide("n")
            await pilot.pause()
            assert not app.query_one("#prompt").display
            assert not app.query_one("#input", Prompt).disabled

    asyncio.run(go())


def test_the_question_goes_away_when_the_answer_is_too_late(tmp_path):
    """A tool that is denied for want of an answer leaves no question behind."""
    app = _app(tmp_path)

    async def go():
        async with app.run_test(size=(100, 24)) as pilot:
            await pilot.pause()
            app._show_approval({"id": "1", "tool": "bash", "params": {"command": "ls"}, "reason": ""})
            await pilot.pause()
            assert app.query_one("#input", Prompt).disabled
            app.bus.publish(
                Event(
                    type=EventType.APPROVAL_RESPONSE,
                    session_id="",
                    timestamp=0.0,
                    payload={"id": "1", "decision": "deny", "timed_out": True},
                )
            )
            await pilot.pause()
            assert not app.query_one("#prompt").display
            assert not app.query_one("#input", Prompt).disabled

    asyncio.run(go())


def test_the_answer_that_is_too_late_is_told_to_the_interface():
    """The interface has to know that nobody answered, or the question stays."""
    bus = EventBus()
    approver = TUIAprover(bus, timeout=1)
    seen = []
    bus.subscribe(EventType.APPROVAL_RESPONSE, seen.append)

    assert approver.request("bash", {"command": "ls"}, "") is ApprovalDecision.DENY
    assert seen[0].payload["timed_out"] is True


def test_ctrl_c_leaves_the_interface(tmp_path):
    """One ctrl+c and the interface is gone."""
    app = _app(tmp_path)

    async def go():
        async with app.run_test() as pilot:
            await pilot.pause()
            await pilot.press("ctrl+c")
            await pilot.pause()
            assert not app.is_running

    asyncio.run(go())


def test_a_second_ctrl_c_leaves_while_the_agent_works(tmp_path):
    """One ctrl+c stops the turn, a second one leaves the interface."""
    app = _app(tmp_path)

    async def go():
        async with app.run_test() as pilot:
            await pilot.pause()
            app.turn_running.set()
            app.action_interrupt()
            assert app.is_running
            assert app.interrupted.is_set()
            app.action_interrupt()
            await pilot.pause()
            assert not app.is_running

    asyncio.run(go())


def test_the_turn_does_not_keep_the_program_alive(tmp_path):
    """The turn is a thread of its own: the program does not wait for it.

    A thread of the pool of the interface is not a daemon: the program stayed
    alive until the call to the model was over, and the terminal was stuck.
    """
    app = _app(tmp_path)

    async def go():
        async with app.run_test() as pilot:
            await pilot.press(*"hello")
            await pilot.press("enter")
            assert await _wait_for(lambda: app.turn_thread is not None)
            assert app.turn_thread.daemon

    asyncio.run(go())


def test_the_turn_is_running_before_the_thread_starts(tmp_path):
    """A command that comes right after must not slip into the same session."""
    app = _app(tmp_path)
    seen = []

    async def go():
        async with app.run_test() as pilot:
            await pilot.pause()
            app._start_turn(lambda: seen.append(app.turn_running.is_set()))
            assert await _wait_for(lambda: bool(seen))

    asyncio.run(go())

    assert seen == [True]


def test_the_interface_remembers_its_own_thread(tmp_path):
    """A private attribute of textual may go away: the interface keeps its own."""
    app = _app(tmp_path)
    seen = []

    async def go():
        async with app.run_test() as pilot:
            await pilot.pause()
            seen.append(app._ui_thread)
            seen.append(threading.get_ident())

    asyncio.run(go())
    assert seen[0] == seen[1]


def test_an_event_of_another_thread_reaches_the_interface(tmp_path):
    """The events come from the thread of the turn: the interface takes them there."""
    app = _app(tmp_path)

    async def go():
        async with app.run_test() as pilot:
            await pilot.pause()
            thread = threading.Thread(target=lambda: app._ui(app._add_message, "notice", "from a thread"))
            thread.start()
            assert await _wait_for(lambda: any(block.content == "from a thread" for block in app.query(MessageBlock)))
            thread.join()

    asyncio.run(go())


def _step_and_answer(tmp_path, dense=True, markdown=True):
    """A turn with a step in it: the agent looks at a file, and then it answers."""
    call = {
        "id": "call_1",
        "type": "function",
        "function": {
            "name": "bash",
            "arguments": json.dumps({"command": "sh -c 'printf \"one\\ntwo\\nthree\"'"}),
        },
    }
    return _app(
        tmp_path,
        responses=[
            {
                "role": "assistant",
                "content": "I look at the file first.",
                "tool_calls": [call],
                "extra": {"cost": 0.0},
            },
            {"role": "assistant", "content": "The bug is fixed.", "extra": {"cost": 0.0}},
        ],
        mode="bypass",
        dense=dense,
        markdown=markdown,
    )


def test_the_step_of_a_turn_is_folded_and_the_answer_is_not(tmp_path):
    """What the agent said before the tool is a step: one line of it is enough."""
    app = _step_and_answer(tmp_path)
    blocks = []

    async def go():
        async with app.run_test() as pilot:
            await pilot.press(*"fix it")
            await pilot.press("enter")
            assert await _wait_for(lambda: len(app.query(MarkdownMessage)) == 2)
            blocks.extend(app.query(MarkdownMessage))

    asyncio.run(go())
    assert blocks[0].folded is True
    assert blocks[1].folded is False


def test_nothing_is_folded_when_the_user_asks_for_the_whole_turn(tmp_path):
    """The user may ask for every step of the turn."""
    app = _step_and_answer(tmp_path, dense=False)
    blocks = []

    async def go():
        async with app.run_test() as pilot:
            await pilot.press(*"fix it")
            await pilot.press("enter")
            assert await _wait_for(lambda: len(app.query(MarkdownMessage)) == 2)
            blocks.extend(app.query(MarkdownMessage))

    asyncio.run(go())
    assert all(block.folded is False for block in blocks)


def test_the_output_of_a_tool_is_folded(tmp_path):
    """The output of a tool is a step too: it opens with a click."""
    app = _step_and_answer(tmp_path)
    cards = []

    async def go():
        async with app.run_test() as pilot:
            await pilot.press(*"fix it")
            await pilot.press("enter")
            assert await _wait_for(lambda: any(card.content for card in app.query(ToolCard)))
            cards.extend(app.query(ToolCard))

    asyncio.run(go())
    assert cards[0].folded is True
    assert "▸ 3 lines" in cards[0].render()
    cards[0].unfold()
    assert "one" in cards[0].render()


def test_a_click_opens_a_step_and_folds_it_again(tmp_path):
    """A click opens the step of the turn, and the next click folds it again."""
    app = _step_and_answer(tmp_path)
    blocks = []

    async def go():
        async with app.run_test(size=(100, 60)) as pilot:
            """The screen is big enough for the whole turn: the click lands on the step."""
            await pilot.press(*"fix it")
            await pilot.press("enter")
            assert await _wait_for(lambda: len(app.query(MarkdownMessage)) == 2)
            blocks.extend(app.query(MarkdownMessage))
            assert await _wait_for(lambda: blocks[0].folded)
            """The step of the turn folds when the tool is called."""
            await pilot.click(blocks[0])
            await pilot.pause()
            assert blocks[0].folded is False
            await pilot.click(blocks[0])
            await pilot.pause()
            assert blocks[0].folded is True

    asyncio.run(go())


def test_the_answer_of_the_turn_stays_whole(tmp_path):
    """The answer of the turn is not a step: a click does not fold it."""
    app = _step_and_answer(tmp_path)
    blocks = []

    async def go():
        async with app.run_test() as pilot:
            await pilot.press(*"fix it")
            await pilot.press("enter")
            assert await _wait_for(lambda: len(app.query(MarkdownMessage)) == 2)
            blocks.extend(app.query(MarkdownMessage))
            await pilot.click(blocks[1])
            await pilot.pause()
            assert blocks[1].folded is False

    asyncio.run(go())


def test_the_steps_are_folded_in_plain_text_too(tmp_path):
    """The plain text has steps too: the step folds, the answer stays whole."""
    app = _step_and_answer(tmp_path, markdown=False)
    blocks = []

    async def go():
        async with app.run_test() as pilot:
            await pilot.press(*"fix it")
            await pilot.press("enter")
            assert await _wait_for(lambda: len([b for b in app.query(MessageBlock) if b.role == "assistant"]) == 2)
            blocks.extend(b for b in app.query(MessageBlock) if b.role == "assistant")

    asyncio.run(go())
    assert blocks[0].folded is True
    assert blocks[1].folded is False


def test_the_key_opens_what_is_folded(tmp_path):
    """ctrl+e opens the steps of the turn, and folds them again."""
    app = _step_and_answer(tmp_path)

    async def go():
        async with app.run_test() as pilot:
            await pilot.press(*"fix it")
            await pilot.press("enter")
            assert await _wait_for(lambda: len(app.query(MarkdownMessage)) == 2)
            await pilot.press("ctrl+e")
            await pilot.pause()
            assert all(not block.folded for block in app.query(MarkdownMessage))
            await pilot.press("ctrl+e")
            await pilot.pause()
            assert all(block.folded for block in app.query(MarkdownMessage)[:-1])

    asyncio.run(go())


def test_the_auto_answer_is_offered_when_the_agent_has_asked_enough(tmp_path):
    """The third question of the turn has a fourth answer."""
    from coderagent.ui.widgets import ApprovalPrompt

    lines = ApprovalPrompt("bash", {"command": "ls"}, "", auto=True).options.markup().split("\n")
    assert len(lines) == 5
    assert lines[3].startswith("[gray]4[/gray] ")
    assert "[bold]u[/bold] auto" in lines[3]


def test_the_auto_answer_is_not_offered_before(tmp_path):
    """A question that is asked once does not need a way out."""
    from coderagent.ui.widgets import ApprovalPrompt

    assert len(ApprovalPrompt("bash", {"command": "ls"}, "").options.markup().split("\n")) == 4


def test_the_auto_answer_turns_the_auto_of_the_session_on(tmp_path):
    app = _app(tmp_path)

    async def go():
        async with app.run_test() as pilot:
            await pilot.pause()
            app._show_approval({"id": "1", "tool": "bash", "params": {"command": "ls"}, "reason": "", "auto": True})
            await pilot.pause()
            await pilot.press("u")
            await pilot.pause()
            assert app.loop.executor.policy.auto is True
            notices = [block.content for block in app.query(MessageBlock) if block.role == "notice"]
            assert any("Auto" in notice for notice in notices)

    asyncio.run(go())


def test_the_terminal_says_how_the_model_is_configured(tmp_path, monkeypatch):
    """The model is not configured: the page of the model layer is the first
    step of the user, and the interface says where that page is."""
    monkeypatch.setenv("MSWEA_CODER_HOME", str(tmp_path / "coder"))
    monkeypatch.setenv("MSWEA_MODEL_HOME", str(tmp_path / "layer"))
    monkeypatch.delenv("OLLAMA_API_KEY", raising=False)
    home = tmp_path / "layer"
    home.mkdir(parents=True, exist_ok=True)
    (home / "settings.yaml").write_text("model_name: ollama/llama3\n", encoding="utf-8")
    """A model without an address and without a key: there is nothing to call."""
    app = _app(tmp_path)

    async def go():
        async with app.run_test() as pilot:
            await pilot.pause()
            notices = [block.content for block in app.query(MessageBlock) if block.role == "notice"]
            return notices, app.layer_service.address() if app.layer_service else ""

    notices, address = asyncio.run(go())

    assert any("the page of the model layer" in notice for notice in notices)
    assert any("the registry of the layer" in notice for notice in notices)
    assert address.startswith("http://127.0.0.1:")
