"""The terminal interface.

The core of the agent knows nothing about the screen: it publishes events and the
interface listens to them. The turn itself runs in a thread, so the screen stays
alive while the model is thinking.
"""

import logging
import threading
import time
from pathlib import Path

from models_access.litellm import warm_up_litellm
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Tree

from coderagent.config.schema import Config
from coderagent.core.approver import EventApprover
from coderagent.core.content import describe_message
from coderagent.core.events import Event, EventBus, EventType
from coderagent.core.loop import stop_note
from coderagent.core.sandbox import describe
from coderagent.core.session import SessionStore
from coderagent.core.tokens import defer_encoding, warm_up_encoding
from coderagent.run import build_loop, build_store, remember_capability
from coderagent.tools.permissions import ApprovalDecision
from coderagent.ui.commands import CommandContext
from coderagent.ui.commands import run as run_command
from coderagent.ui.commands.resume import resume as resume_session
from coderagent.ui.notify import TITLE, escape_sequence, run_notifier
from coderagent.ui.widgets import (
    ApprovalPrompt,
    FileTree,
    MarkdownMessage,
    MessageBlock,
    StatusBar,
    TodoPanel,
    ToolCard,
    WorkingDots,
)
from coderagent.ui.widgets.diff_view import prospective_diff
from coderagent.ui.widgets.foldable import Foldable
from coderagent.ui.widgets.prompt import Prompt
from coderagent.ui.widgets.session_picker import SessionPicker

WRITE_TOOLS = {"write", "edit", "multi_edit", "apply_patch"}
logger = logging.getLogger("coderagent.ui")

WARM_UP_DELAY = 2.0
"""Seconds before litellm is loaded in the background.

The import takes seconds and holds the interpreter: the interface has to be
up and idle before it starts.
"""

ENCODING_DELAY = 0.3
"""Seconds before the vocabulary of tiktoken is read in the background.

The screen has to be drawn first: the reading holds the interpreter.
"""

INTERRUPT_WINDOW = 2.0
"""Seconds within which a second ctrl+c leaves the interface.

The first ctrl+c stops the turn; a second one, soon after, means the user
wants to go away. Holding the key down sends the second one at once.
"""

WORKING_STATES = {"thinking", "executing", "awaiting_approval"}
"""The states in which the agent is still doing something.

The turn is not over while the agent waits for an answer: the dots stay, so the
screen does not look dead while it waits.
"""

STATE_WORDS = {
    "thinking": "thinking",
    "executing": "working",
    "awaiting_approval": "waiting for you",
    "done": "done",
    "error": "error",
}
"""What the bar says about the state of the session, in words the user reads."""


class TUIAprover(EventApprover):
    """Asks the user, through the interface, whether a tool may run."""

    def __init__(self, bus: EventBus, timeout: int = 0, auto_after: int = 3) -> None:
        super().__init__(bus, "", timeout or None, auto_after)
        """The terminal waits as long as it takes: the user is there to answer."""


class CoderApp(App):
    """The application: the conversation, the status bar and the input."""

    TITLE = "coder"
    CSS = """
    Screen {
        /* The last row of a Windows console scrolls the screen when it is written:
           the row stays empty, so the interface does not slide away. */
        padding-bottom: 1;
    }
    #main {
        /* The file tree and the column of the conversation stand side by side.
           Nothing floats over the input: the tree is a column of its own. */
        height: 1fr;
    }
    #column {
        width: 1fr;
        height: 1fr;
    }
    #conversation {
        height: 1fr;
        min-height: 0;
        padding: 0 1;
    }
    #bottom {
        /* The input and the task list are a region of their own at the bottom.
           The conversation takes the room that is left and never lies under them. */
        height: auto;
    }
    #input {
        /* The question of the user is written in many lines: the enter sends
           it, the ctrl+enter breaks the line. */
        height: 5;
    }
    #prompt {
        /* The question of the agent has a place of its own too: the answer
           the user gives is read there, not in the scroll of the conversation.
           The place is bounded: a long diff scrolls in there and never pushes
           the input off the screen. */
        height: auto;
        max-height: 50%;
        overflow-y: auto;
        margin-bottom: 1;
        display: none;
    }
    #todos {
        height: auto;
    }
    #files {
        width: 34;
        height: 1fr;
        border: round $panel;
        background: $panel;
    }
    """
    BINDINGS = [
        ("ctrl+c", "interrupt", "Interrupt"),
        ("ctrl+q", "quit", "Quit"),
        ("ctrl+o", "sessions", "Sessions"),
        ("ctrl+t", "files", "Files"),
        Binding("ctrl+e", "expand", "Expand", priority=True),
    ]
    """The last one has the priority: the input takes ctrl+e for itself."""

    def __init__(
        self,
        config: Config,
        cwd: Path,
        *,
        bus: EventBus | None = None,
        approver=None,
        session=None,
        store: SessionStore | None = None,
        loop=None,
    ) -> None:
        super().__init__()
        self.config = config
        self.cwd = Path(cwd)
        self.bus = bus or EventBus()
        self.approver = approver or TUIAprover(self.bus, config.ui.approval_timeout, config.ui.auto_after)
        self.store = store or build_store(config)
        self.loop = loop or build_loop(
            config,
            self.cwd,
            bus=self.bus,
            approver=self.approver,
            store=self.store,
            session=session,
            remember=remember_capability,
        )
        self.cards: dict[str, ToolCard] = {}
        self.current: MessageBlock | None = None
        """The message the agent is writing right now."""
        self.last_answer: MessageBlock | MarkdownMessage | None = None
        """The last thing the agent said.

        It is a step of the turn as soon as the agent goes on: then it folds
        into one line, and the answer of the turn stays whole.
        """
        self.last_answer_widget: MessageBlock | MarkdownMessage | None = None
        """The widget that holds the answer of the turn: it stays whole."""
        self.pending_approval: ApprovalPrompt | None = None
        self.approval_id = ""
        self.working: WorkingDots | None = None
        """The dots that say the agent is still working."""
        self.state = ""
        """What the session is doing now; the bar says it."""
        self.turn_running = threading.Event()
        self.turn_thread: threading.Thread | None = None
        """The thread of the turn that is running, if there is one."""
        self.interrupted = threading.Event()
        self.interrupted_at = 0.0
        """When the last ctrl+c came: a second one soon after leaves."""
        self.alive = True
        """False when the interface is gone; the events are dropped then."""
        self.layer_service = None
        """The service of the page of the model layer, when the user was told about it."""
        self.history: list[str] = []
        """The messages the user sent, the oldest first."""
        self.history_index: int | None = None
        """Where in the history the user is; None is the message being written."""
        self.draft = ""
        """The message that was being written when the user went back in the history."""
        self.last_answer = ""
        """The last thing the agent said; the notification tells that much."""
        self._ui_thread = 0
        """The thread of the interface. The events of the other threads come from it."""

    def compose(self) -> ComposeResult:
        with Horizontal(id="main"):
            yield FileTree(self.cwd, self.loop.policy.roots(), id="files")
            with Vertical(id="column"):
                yield StatusBar(id="status")
                yield VerticalScroll(id="conversation")
                yield Vertical(id="prompt")
                with Vertical(id="bottom"):
                    yield Prompt(
                        self.cwd,
                        placeholder="输入消息…  (/help 查看命令)",
                        id="input",
                    )
                    yield TodoPanel(id="todos")

    def on_mount(self) -> None:
        self._ui_thread = threading.get_ident()
        """The thread of the interface is remembered here: textual keeps it to itself."""
        self._subscribe()
        defer_encoding()
        """The count of the tokens waits for the vocabulary of tiktoken: it takes
        a moment to read, and the screen comes first."""
        self.call_after_refresh(self._update_status)
        self._say_pending()
        self._say_model()
        self.query_one("#input", Prompt).focus()
        self.set_timer(WARM_UP_DELAY, warm_up_litellm)
        """The screen is up: litellm loads while the user reads it and writes.

        The wait is a moment, so that the import does not take the interpreter
        away from the interface while it is still drawing itself.
        """
        self.set_timer(ENCODING_DELAY, lambda: warm_up_encoding(lambda: self._ui(self._update_status)))
        """The vocabulary of tiktoken is read in the background too: the count
        of the tokens comes from the heuristic until it is there."""

    def _say_pending(self) -> None:
        """Say that the project has code that is not used, so that it is no surprise."""
        from coderagent.config.loader import pending_code

        pending = pending_code(self.cwd, self.loop.context.user_home)
        if pending:
            self._add_message(
                "notice",
                f"The project has code that waits for a decision of the user: {', '.join(pending.values())}. "
                "It is not used. Run /trust to see it.",
            )

    def _say_model(self) -> None:
        """Say that the model is not configured yet: it is the first step of the user.

        The page of the model layer writes the models of the registry of the
        layer, and it is served here so that the address of it may be shown.
        """
        from coderagent.models.layer import missing
        from coderagent.web.layer import LayerService

        if not missing(self.cwd):
            return
        service = LayerService()
        service.start()
        self.layer_service = service
        self._add_message(
            "notice",
            f"The model is not configured yet: open the page of the model layer at {service.address()}, "
            "add the model, its address and its key to the registry of the layer there, "
            "and choose the model of the conversation with /model <name>.",
        )

    # -- the events of the core -------------------------------------------

    def _subscribe(self) -> None:
        bus = self.loop.bus
        bus.subscribe(EventType.USER_MESSAGE, self._on_user_message)
        bus.subscribe(EventType.ASSISTANT_MESSAGE, self._on_assistant_message)
        bus.subscribe(EventType.TEXT_DELTA, self._on_text_delta)
        bus.subscribe(EventType.REASONING, self._on_reasoning)
        bus.subscribe(EventType.TOOL_CALL, self._on_tool_call)
        bus.subscribe(EventType.TOOL_RESULT, self._on_tool_result)
        bus.subscribe(EventType.APPROVAL_REQUEST, self._on_approval_request)
        bus.subscribe(EventType.APPROVAL_RESPONSE, self._on_approval_response)
        bus.subscribe(EventType.STATE_CHANGE, self._on_state_change)
        bus.subscribe(EventType.ERROR, self._on_error)

    def _on_user_message(self, event: Event) -> None:
        content = describe_message(event.payload.get("content", ""))
        if event.payload.get("injected"):
            """The agent told itself to try again: what it said before is a step of the way."""
            self._ui(self._fold_last)
        else:
            """A turn of the user: what came before it belongs to the turn before."""
            self._ui(self._forget_last_answer)
        self._ui(self._add_message, "user", content)

    def _on_assistant_message(self, event: Event) -> None:
        message = event.payload.get("message") or {}
        reasoning = (message.get("extra") or {}).get("reasoning", "")
        self._ui(self._add_markdown, message.get("content", ""), reasoning)

    def _on_text_delta(self, event: Event) -> None:
        self._ui(self._append_text, event.payload.get("content", ""))

    def _on_reasoning(self, event: Event) -> None:
        self._ui(self._add_reasoning, event.payload.get("content", ""))

    def _on_tool_call(self, event: Event) -> None:
        """The agent is going to work: what it said before is a step of the way."""
        self._ui(self._fold_last)
        self._ui(self._forget_current)
        for action in event.payload.get("actions", []):
            self._ui(self._add_card, action)

    def _on_tool_result(self, event: Event) -> None:
        payload = event.payload
        if "todos" in payload:
            self._ui(self.query_one("#todos", TodoPanel).show_todos, payload.get("todos") or [])
            return
        self._ui(self._finish_card, payload)

    def _on_approval_request(self, event: Event) -> None:
        self._ui(self._show_approval, event.payload)

    def _on_approval_response(self, event: Event) -> None:
        """The tool was denied without an answer: the question goes away.

        Without this the prompt stays on the screen and the input stays closed,
        and the user is left in front of a question nobody will answer.
        """
        self._ui(self._clear_approval, event.payload.get("id", ""), bool(event.payload.get("timed_out")))

    def _on_state_change(self, event: Event) -> None:
        payload = event.payload
        if payload.get("model"):
            self._ui(
                self._add_message,
                "notice",
                f"Switched from {payload.get('previous', '?')} to {payload['model']}: {payload.get('reason', '')}",
            )
        state = payload.get("state", "")
        self._ui(self._show_working if state in WORKING_STATES else self._hide_working)
        self._ui(self._update_status, state)

    def _on_error(self, event: Event) -> None:
        self._ui(self._add_message, "error", event.payload.get("error", ""))

    # -- what the interface does with them -------------------------------

    def _add_message(self, role: str, content: str, reasoning: str = "") -> None:
        if role == "assistant":
            self.last_answer = content
            """The notification tells the user what the agent said."""
        if role == "assistant" and self.current is not None:
            self.current.set_content(content)
            if reasoning:
                self.current.add_reasoning(reasoning)
            self._set_last_answer(self.current)
            return
        if role == "assistant":
            """The agent opens its mouth again: what it said before is a step of the way."""
            self._fold_last()
        block = MessageBlock(role, content, reasoning)
        self.query_one("#conversation", VerticalScroll).mount(block)
        if role == "assistant":
            self.current = block
            self._set_last_answer(block)
        elif role == "user":
            self.current = None
            """The next answer of the agent is a message of its own."""
        block.scroll_visible()

    def _add_command(self, text: str) -> None:
        """The answer of a command: a block of its own, so the answer of the agent stays."""
        block = MessageBlock("command", text)
        self.query_one("#conversation", VerticalScroll).mount(block)
        block.scroll_visible()

    def _add_markdown(self, content: str, reasoning: str = "") -> None:
        """The answer of the agent, rendered as Markdown.

        The text is shown as it arrives and rendered when it is complete: half a
        code block is not worth rendering.
        """
        self.last_answer = content
        """The notification tells the user what the agent said."""
        if not self.config.ui.markdown:
            """The user asked for plain text, so the text that arrived stays."""
            self._add_message("assistant", content, reasoning)
            return
        self._fold_last()
        """The model says something new: what it said before is a step of the way."""
        if not content and not reasoning and self.current is None:
            """The model said nothing in this round: there is nothing to show."""
            return
        block = MarkdownMessage(content, reasoning)
        conversation = self.query_one("#conversation", VerticalScroll)
        if self.current is not None:
            """The plain text that was shown while it arrived gives way to the Markdown."""
            conversation.mount(block, before=self.current)
            self.current.remove()
        else:
            conversation.mount(block)
        self.current = None
        self._set_last_answer(block)
        block.scroll_visible()

    def _set_last_answer(self, widget) -> None:
        """The answer of the turn is the widget that stays whole."""
        if self.last_answer_widget is not None:
            self.last_answer_widget.answer = False
            """The answer that is over is a step of the way: a click may fold it."""
        self.last_answer_widget = widget
        widget.answer = True

    def _fold_last(self) -> None:
        """The step that is done folds into one line: the answer of the turn stays whole."""
        if not self.config.ui.dense or self.last_answer_widget is None:
            return
        self.last_answer_widget.answer = False
        """A step of the way: a click opens it, and folds it again."""
        self.last_answer_widget.fold()

    def _forget_last_answer(self) -> None:
        """The turn of the user starts here: the answer of the turn before stays whole."""
        if self.last_answer_widget is not None:
            self.last_answer_widget.answer = False
        self.last_answer_widget = None

    def _forget_current(self) -> None:
        """The step that is done: what comes after it is a message of its own."""
        self.current = None

    def _append_text(self, text: str) -> None:
        self._hide_working()
        """The answer is coming: the dots have nothing left to say."""
        if self.current is None:
            self._add_message("assistant", "")
        self.current.append(text)

    def _add_reasoning(self, text: str) -> None:
        self._hide_working()
        if self.current is None:
            self._add_message("assistant", "")
        self.current.add_reasoning(text)

    def _add_card(self, action: dict) -> None:
        self._hide_working()
        """The card of the tool says that the tool is running."""
        card = ToolCard(
            action.get("tool", ""),
            action.get("args", {}),
            action.get("tool_call_id", ""),
            folded=self.config.ui.dense,
        )
        self.cards[card.call_id] = card
        self.query_one("#conversation", VerticalScroll).mount(card)
        card.start()

    def _show_working(self) -> None:
        """Say that the agent is still working."""
        if self.working is not None:
            return
        self.working = WorkingDots()
        self.query_one("#conversation", VerticalScroll).mount(self.working)

    def _hide_working(self) -> None:
        """The agent said something; the dots go away."""
        if self.working is None:
            return
        self.working.remove()
        self.working = None

    def _finish_card(self, payload: dict) -> None:
        card = self.cards.get(payload.get("tool_call_id", ""))
        if card is None:
            return
        card.finish(payload.get("content", ""), payload.get("is_error", False), payload.get("diff", ""))

    def _show_approval(self, payload: dict) -> None:
        tool = payload.get("tool", "")
        params = payload.get("params", {})
        diff = prospective_diff(tool, params, self.cwd) if tool in WRITE_TOOLS else ""
        prompt = ApprovalPrompt(tool, params, payload.get("reason", ""), diff, auto=bool(payload.get("auto")))
        self.pending_approval = prompt
        self.approval_id = payload.get("id", "")
        self.query_one("#prompt").mount(prompt)
        """The question goes to the region of the input: in the scroll of the
        conversation it would be below the fold, and the user would not see it."""
        self.query_one("#prompt").display = True
        self.query_one("#input", Prompt).disabled = True

    def _update_status(self, state: str = "") -> None:
        """Say what the session is doing.

        The state is kept until another one comes: a redraw that knows nothing
        about the state must not erase the one that is there. The bar is the
        only place that says the agent waits for an answer.
        """
        self.state = state or self.state
        bar = self.query_one("#status", StatusBar)
        context = self.loop.context
        bar.update_status(
            model=getattr(self.loop.model.backend, "model_name", self.config.model.model_name),
            tokens=context.estimated_tokens(self.loop.tools),
            window=context.config.context_window,
            cost=self.loop.session.total_cost,
            priced=self.loop.model.priced,
            cwd=str(self.cwd),
            mode=self.loop.executor.policy.mode.value,
            auto="auto" if self.loop.executor.policy.auto else "",
            state=STATE_WORDS.get(self.state, self.state),
            sandbox=describe(self.loop.sandbox, self.config.sandbox.type, self.config.sandbox.mode),
        )

    def _ui(self, callback, *args) -> None:
        """Run something in the thread of the interface."""
        if not self.alive:
            return
        if self._ui_thread == threading.get_ident():
            callback(*args)
            return
        try:
            self.call_from_thread(callback, *args)
        except Exception:
            logger.debug("The interface is gone, the event is dropped", exc_info=True)

    def on_unmount(self) -> None:
        """The interface is gone; the events that still come are dropped."""
        self.alive = False
        if self.layer_service is not None:
            self.layer_service.stop()
            """The page of the model layer is gone with the interface."""

    # -- the input --------------------------------------------------------

    def on_prompt_submitted(self, event: Prompt.Submitted) -> None:
        text = event.value.strip()
        event.prompt.text = ""
        if not text:
            return
        self.history.append(text)
        self.history_index = None
        if text.startswith("/"):
            self._run_command(text)
            return
        if self.turn_thread is not None and self.turn_thread.is_alive():
            self._add_message("error", "The agent is working. Press ctrl+c to stop it.")
            return
        self._start_turn(lambda: self._run_turn(text))

    def on_prompt_history(self, event: Prompt.History) -> None:
        """The user wants to walk through the questions they sent before."""
        self._show_history(event.key)

    def _start_turn(self, work) -> None:
        """Run the turn in a thread that does not keep the program alive.

        The turn of the agent is a call to a model: it can take a long time, and
        the user has to be able to leave while it runs.

        The turn is running before the thread starts: a command that comes
        right after must not slip into the same session.
        """
        self.turn_running.set()

        def run() -> None:
            try:
                work()
            finally:
                self.turn_running.clear()

        self.turn_thread = threading.Thread(target=run, daemon=True, name="turn")
        self.turn_thread.start()

    def _show_history(self, key: str) -> None:
        """Walk through the messages the user sent before, the way a shell does."""
        if not self.history:
            return
        widget = self.query_one("#input", Prompt)
        if self.history_index is None:
            if key == "down":
                return
            self.draft = widget.text
            self.history_index = len(self.history)
        self.history_index += -1 if key == "up" else 1
        if self.history_index < 0:
            self.history_index = 0
        if self.history_index >= len(self.history):
            self.history_index = None
            widget.text = self.draft
            self._cursor_at_the_end(widget)
            return
        widget.text = self.history[self.history_index]
        self._cursor_at_the_end(widget)

    def _cursor_at_the_end(self, widget: Prompt) -> None:
        """Put the cursor behind the last word of the question."""
        widget.cursor_location = widget.document.end

    def _run_turn(self, text: str | list[dict], purpose: str = "", session=None) -> None:
        """The turn itself, in a thread."""
        self.interrupted.clear()
        self.last_answer = ""
        self.loop.cancel = self.interrupted.is_set
        try:
            result = self.loop.run_turn(text, purpose, session)
        except Exception as e:
            self._ui(self._add_message, "error", f"{type(e).__name__}: {e}")
            self._notify_terminal(f"{type(e).__name__}: {e}")
            return
        finally:
            self._ui(self._hide_working)
            """The turn is over: the dots have nothing left to say."""
        if result.stop_reason == "interrupted":
            self._ui(self._add_message, "error", "interrupted")
        elif result.error:
            self._ui(self._add_message, "error", result.error)
        else:
            """A turn that was cut off is not a failure, but the user has to know why."""
            note = stop_note(result.stop_reason, self.loop.max_turns)
            if note:
                self._ui(self._add_message, "notice", note)
        self._ui(self._refresh_files)
        self._notify_terminal()

    def _notify_terminal(self, body: str = "") -> None:
        """Tell the terminal that the turn is over, in the way a terminal understands."""
        if not self.config.ui.notifications:
            return
        body = body or self.last_answer or "The turn is over."
        if not self.is_headless:
            driver = getattr(self, "_driver", None)
            if driver is not None:
                driver.write(self._notification(body))
        if self.config.ui.notify_command:
            """The program of the user tells him too, in the way he wants it."""
            run_notifier(self.config.ui.notify_command, TITLE, body)

    def _notification(self, body: str = "") -> str:
        """The sequence that tells the terminal that the turn is over."""
        return escape_sequence(TITLE, body or self.last_answer or "The turn is over.")

    def _run_command(self, line: str) -> None:
        """A slash command: quick enough to run in the interface itself."""
        if self.turn_running.is_set():
            self._add_message("error", "The agent is working. Wait for it, or press ctrl+c to stop it.")
            return
        self._add_message("user", line)
        """What the user typed is part of the conversation."""
        context = CommandContext(
            loop=self.loop,
            session=self.loop.session,
            store=self.store,
            bus=self.loop.bus,
            cwd=self.cwd,
            config=self.config,
            policy=self.loop.executor.policy,
            checkpoints=self.loop.checkpoints,
            mcp=self.loop.mcp,
            output=lambda text: self._ui(self._add_command, text),
            submit=self._submit_turn,
            submit_side=self._submit_side,
            background=self._run_custom,
            quit=self.action_quit,
        )
        run_command(context, line)

    def _run_custom(self, work) -> None:
        """A custom command runs a turn: it goes to the thread of the turn.

        The interface keeps drawing while the model is thinking, and ctrl+c
        still stops the turn.
        """
        self.interrupted.clear()
        self.loop.cancel = self.interrupted.is_set
        self._start_turn(work)

    def _submit_turn(self, text: str | list[dict], purpose: str = "") -> None:
        """Run a turn for a command that needs the model."""
        self._start_turn(lambda: self._run_turn(text, purpose))

    def _submit_side(self, text: str, session) -> None:
        """Run a turn in a conversation that goes aside."""
        self._start_turn(lambda: self._run_turn(text, "", session))

    # -- the keys ---------------------------------------------------------

    def on_key(self, event) -> None:
        """The keys of the question of the agent, while it waits for an answer.

        The keys of the input itself are the input's own: the up and the down
        walk through the questions that were sent before.
        """
        prompt = self.pending_approval
        if prompt is None:
            return
        if event.key in ("left", "up"):
            prompt.move(-1)
            event.stop()
            return
        if event.key in ("right", "down"):
            prompt.move(1)
            event.stop()
            return
        if event.key == " ":
            prompt.options.toggle(prompt.options.cursor)
            event.stop()
            return
        if event.key.isdigit():
            index = int(event.key) - 1
            if 0 <= index < len(prompt.options.items):
                prompt.options.toggle(index)
                event.stop()
                return
        if event.key == "enter":
            self._decide(prompt.selected_key)
            event.stop()
            return
        if event.key in ("y", "n", "a", "u"):
            self._decide(event.key)
            event.stop()

    def _decide(self, key: str) -> None:
        """Give the answer of the user to the waiting tool."""
        decision = {
            "y": ApprovalDecision.ALLOW,
            "n": ApprovalDecision.DENY,
            "a": ApprovalDecision.ALWAYS,
            "u": ApprovalDecision.AUTO,
        }[key]
        self._clear_approval(self.approval_id)
        self.approver.answer(self.approval_id, decision)
        if decision is ApprovalDecision.AUTO:
            self.loop.executor.policy.auto = True
            """The auto is on at once: the status bar says so without waiting for the tool."""
            self._add_message(
                "notice",
                "Auto: the tools run without asking from now on. `/mode default` turns it off.",
            )

    def _clear_approval(self, key: str, timed_out: bool = False) -> None:
        """Take the question away and give the input back."""
        if key != self.approval_id:
            return
        if self.pending_approval is not None:
            self.pending_approval.remove()
            self.pending_approval = None
        self.query_one("#prompt").display = False
        input_widget = self.query_one("#input", Prompt)
        input_widget.disabled = False
        input_widget.focus()
        if timed_out:
            self._add_message("notice", "No answer in time: the tool was not run.")

    def action_interrupt(self) -> None:
        """Stop the turn that is running; a second press leaves.

        The turn is a thread of its own: the program does not wait for it when
        the user leaves, so the terminal is given back at once.
        """
        if not self.turn_running.is_set():
            self.action_leave()
            return
        if time.monotonic() - self.interrupted_at < INTERRUPT_WINDOW:
            """The key is held down, or pressed twice: the user wants to leave."""
            self.action_leave()
            return
        self.interrupted_at = time.monotonic()
        self.interrupted.set()
        self._add_message("error", "interrupting…  (press ctrl+c again to leave)")

    def action_leave(self) -> None:
        """Leave now: the session is written down, the memory is not asked about."""
        self.interrupted.set()
        """The turn that is running stops as soon as it can."""
        self.exit()

    def action_files(self) -> None:
        """Show or hide the tree of the files that are open to the agent."""
        tree = self.query_one("#files", FileTree)
        tree.display = not tree.display
        if tree.display:
            tree.reload()

    def _refresh_files(self) -> None:
        """Read the directory again, so that the tree tells the truth."""
        tree = self.query_one("#files", FileTree)
        if tree.display:
            tree.reload()

    def on_tree_node_selected(self, event: Tree.NodeSelected) -> None:
        """Put the file that was picked into the input, so it can be asked about."""
        path = event.node.data
        if not path:
            return
        widget = self.query_one("#input", Prompt)
        widget.text = path
        self._cursor_at_the_end(widget)
        widget.focus()

    def action_sessions(self) -> None:
        """Show the sessions of this directory, so that another one can be continued."""
        if self.turn_running.is_set():
            self._add_message("error", "The agent is working. Wait for it, or press ctrl+c to stop it.")
            return
        sessions = self.store.list(self.cwd)
        if not sessions:
            self._add_message("error", "No sessions yet.")
            return
        self.push_screen(SessionPicker(sessions), self._continue_session)

    def _continue_session(self, session_id: str | None) -> None:
        """Continue the session that was picked."""
        if not session_id:
            return
        self.loop.switch_to(resume_session(self.store, session_id))
        self._show_session(session_id)
        self._update_status()
        self._add_command(f"Resumed {session_id}")

    def _show_session(self, session_id: str) -> None:
        """Show the conversation of the session, so that the screen is not a lie."""
        self.query_one("#conversation", VerticalScroll).remove_children()
        self.cards.clear()
        self.current = None
        self.last_answer_widget = None
        self.working = None
        """The dots of the session that was left belong to it."""
        for event in self.store.events(session_id):
            if event.type == EventType.USER_MESSAGE:
                self._forget_last_answer()
                """A turn of the user: what came before it belongs to the turn before."""
                self._add_message("user", describe_message(event.payload.get("content", "")))
            elif event.type == EventType.ASSISTANT_MESSAGE:
                self.current = None
                """Every message of the log is a message of its own."""
                self._add_markdown((event.payload.get("message") or {}).get("content", ""))
            elif event.type == EventType.TOOL_CALL:
                """The agent was going to work: what it said before is a step of the way."""
                self._fold_last()

    def action_expand(self) -> None:
        """Open what is folded, or fold it again.

        The steps of the turn are folded by default: this is the way to see
        them all at once, and the way to fold them again.
        """
        widgets = [
            widget
            for widget in self.query_one("#conversation", VerticalScroll).children
            if isinstance(widget, Foldable)
        ]
        opening = any(widget.folded for widget in widgets)
        for widget in widgets:
            if widget is self.last_answer_widget and not opening:
                """The answer of the turn stays whole."""
                continue
            widget.unfold() if opening else widget.fold()

    def action_quit(self) -> None:
        """Leave, after settling the session in the memory."""
        from coderagent.run import settle

        if self.turn_running.is_set():
            """A turn is running: the session is not settled yet, and the user wants to go."""
            self.action_leave()
            return
        settle(self.loop, self.config, self.cwd)
        self.exit()


def main(config: Config, cwd: Path, **kwargs) -> None:
    """Run the interface."""
    CoderApp(config, cwd, **kwargs).run()


__all__ = ["CoderApp", "TUIAprover", "main"]
