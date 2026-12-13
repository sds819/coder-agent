"""The context engine: assembles what the model sees and decides when to compact.

The order is the order of the cache: the system prompt, the project
instructions and the memory, the summary of the compacted part, the history,
and last the part that changes with every round (the permission mode and the
task list). The history holds everything since the last compaction. Compaction
replaces the older part of it with a structured summary, so nothing is ever
dropped silently.

The cache marks sit at the end of the stable part and at the end of the
history. The part that changes with every round comes after them, so a new
task list does not throw the cache away.
"""

import json
import time
from functools import partial
from pathlib import Path

from models_access.cache_control import CACHE_BREAKPOINT

from coderagent.config.schema import ContextConfig, MemoryConfig
from coderagent.core.budget import BudgetGuard, context_window_for
from coderagent.core.content import message_without_images, without_images
from coderagent.core.events import Event, EventBus, EventType
from coderagent.core.history import History
from coderagent.core.instructions import InstructionBlock, load_instructions, once_per_file, subdirectory_instructions
from coderagent.core.memory import load_project_memory, load_user_memory
from coderagent.core.os_sandbox import sandbox_block
from coderagent.core.session import Session, SessionStore
from coderagent.core.summarize import (
    COMPACTED_GOAL,
    RECAP_GOAL,
    Summary,
    chunk_messages,
    conservative_summary,
    merge_prompt,
    merge_summaries,
    parse_summary,
    recent_errors,
    summarize_prompt,
)
from coderagent.core.tokens import estimate_tokens
from coderagent.tools.permissions import PermissionPolicy, mode_block, network_block

SUMMARY_OVERHEAD = 2000
"""The tokens the prompt template and the answer of a summary take."""

MISSING_RESULT = "Error: the tool call was not finished: the session ended before its result was recorded."
"""What a tool call that never came back says."""


def _spend(model) -> tuple[float, int, int]:
    """What a model has spent so far: the money, the tokens in and the tokens out.

    The tokens count as much as the money: a session that is limited by tokens
    has to know what the summary took.
    """
    return (
        getattr(model, "total_cost", 0.0),
        getattr(model, "total_tokens_in", 0),
        getattr(model, "total_tokens_out", 0),
    )


def _since(before: tuple[float, int, int], model) -> tuple[float, int, int]:
    """What a model spent since a measurement of it."""
    now = _spend(model)
    return (now[0] - before[0], now[1] - before[1], now[2] - before[2])


def repair_tool_calls(messages: list[dict]) -> list[dict]:
    """Give every tool call a result, even the ones that never came back.

    A session that was killed between the answer of the model and the result of
    a tool has a tool call without a result, and a provider refuses such a
    history: the session could not be continued. The missing result is a tool
    message that says the call was not finished.

    The history itself is left as it is: the event log is the truth, and the
    repair is what the model is shown.
    """
    repaired: list[dict] = []
    index = 0
    while index < len(messages):
        message = messages[index]
        repaired.append(message)
        index += 1
        calls = message.get("tool_calls") or []
        if message.get("role") != "assistant" or not calls:
            continue
        group: list[dict] = []
        while index < len(messages) and messages[index].get("role") == "tool":
            group.append(messages[index])
            index += 1
        answered = {tool.get("tool_call_id"): tool for tool in group}
        for call in calls:
            repaired.append(answered.get(call.get("id")) or _missing_result(call))
        known = {call.get("id") for call in calls}
        repaired.extend(tool for tool in group if tool.get("tool_call_id") not in known)
    return repaired


def _missing_result(call: dict) -> dict:
    """The result of a tool call that was never finished."""
    return {"role": "tool", "tool_call_id": call.get("id", ""), "content": MISSING_RESULT}


class ContextEngine:
    def __init__(
        self,
        session: Session,
        store: SessionStore,
        bus: EventBus,
        config: ContextConfig,
        model,
        *,
        system_prompt: str = "",
        instructions: list[InstructionBlock] | None = None,
        memory_config: MemoryConfig | None = None,
        summary_model=None,
        cwd: Path | None = None,
        user_home: Path | None = None,
        policy: PermissionPolicy | None = None,
        hooks=None,
    ) -> None:
        self.session = session
        self.store = store
        self.bus = bus
        self.config = config
        self.model = model
        self.summary_model = summary_model or model
        self.system_prompt = system_prompt
        self.cwd = Path(cwd) if cwd else session.cwd
        self.user_home = user_home
        self.policy = policy
        """The permission policy. It is shared, so the mode can change under us."""
        self.hooks = hooks
        """The hook runner, when the session has hooks."""
        self.tools: list[dict] = []
        """The schemas of the tools. They are part of every request, so they count."""
        self.history = History()
        self.summaries: list[Summary] = []
        self.instruction_blocks: list[InstructionBlock] = list(instructions or [])
        """The instructions of the subdirectories, and the ones the caller gave."""
        self.reload_instructions = instructions is None
        """Whether the instruction files are read again every round.

        The project may change its AGENTS.md while the session runs, and then the
        model has to see the new one.
        """
        self.memory_config = memory_config or MemoryConfig()
        self.ephemeral: list[tuple[dict, str]] = []
        """The messages that do not stay in the context, and the note that replaces them."""
        self.guard = BudgetGuard(
            context_window=config.context_window,
            reserved_output=config.reserved_output,
            compact_threshold=config.compact_threshold,
        )
        self.last_compact_turn = 0

    @property
    def summary(self) -> Summary | None:
        """The most recent summary. Older ones are kept as well."""
        return self.summaries[-1] if self.summaries else None

    # -- history ---------------------------------------------------------

    def restore(self) -> None:
        """Rebuild the history and the summaries from the event log."""
        messages: list[dict] = []
        summaries: list[Summary] = []
        for event in self.store.events(self.session.id):
            payload = event.payload
            if event.type == EventType.USER_MESSAGE:
                messages.append({"role": "user", "content": payload.get("content", "")})
            elif event.type == EventType.ASSISTANT_MESSAGE:
                messages.append(payload.get("message", {}))
            elif event.type == EventType.TOOL_RESULT:
                messages.extend(payload.get("messages", []))
            elif event.type == EventType.COMPACTION:
                messages = messages[payload.get("compacted_messages", 0) :]
                summaries = [Summary.from_dict(item) for item in payload.get("summaries", [])]
                self.last_compact_turn = int(payload.get("turn", 0))
                """The turn of the last compaction. Without it a restored session
                compacts again right away, or never at all."""
            elif event.type == EventType.REVERTED:
                messages = messages[: payload.get("messages", len(messages))]
        self.history = History(messages)
        self.summaries = summaries

    def append(self, message: dict, original: str = "", ephemeral: str = "", injected: bool = False) -> None:
        """Add a message to the history and record it in the event log.

        `original` is what the user typed, when a hook rewrote the prompt. The
        log keeps the prompt the model saw, so that a replay says the same
        thing, and the original beside it.

        `ephemeral` is a note that takes the place of the message when the turn
        is over: a diff that is read once does not have to stay in the context.

        `injected` says that the agent wrote the message to itself, and not the
        user: it does not make a turn.
        """
        self.history.append(message)
        self._record(message, original, ephemeral, injected)
        if ephemeral:
            self.ephemeral.append((message, ephemeral))

    def forget_ephemeral(self) -> None:
        """The ephemeral messages are replaced by their note.

        The message itself stays in the history: the turn that follows it still
        knows that it happened, only its bulk is gone. The copy that takes its
        place leaves the message of the log alone: the log says what was said.
        """
        messages = self.history.messages
        for message, note in self.ephemeral:
            for index, entry in enumerate(messages):
                if entry is message:
                    messages[index] = {**message, "content": note}
                    break
        self.ephemeral.clear()

    def extend(self, messages: list[dict]) -> None:
        """Add tool results to the history and record them in the event log."""
        self.history.extend(messages)
        for message in messages:
            self._record(message)

    def _record(self, message: dict, original: str = "", ephemeral: str = "", injected: bool = False) -> None:
        """The event log is the source of truth, so every message goes into it.

        The pictures of a message are not written to the log: they are megabytes
        of base64, and the log holds the text of the message. The interfaces see
        the pictures all the same, while the session is running.
        """
        role = message.get("role")
        if role == "user":
            event_type = EventType.USER_MESSAGE
            payload = {"content": ephemeral or message.get("content", "")}
            if original:
                payload["original"] = original
            if injected:
                """The agent told itself to try again: the user did not send a turn."""
                payload["injected"] = True
            kept = {**payload, "content": without_images(payload["content"])}
        elif role == "assistant":
            event_type = EventType.ASSISTANT_MESSAGE
            payload = {"message": message, "cost": message.get("extra", {}).get("cost", 0.0)}
            kept = {**payload, "message": message_without_images(message)}
        elif role == "tool":
            event_type = EventType.TOOL_RESULT
            payload = {"messages": [message], "todos": self.session.metadata.get("todos", [])}
            kept = payload
        else:
            return
        timestamp = time.time()
        self.bus.publish(Event(type=event_type, session_id=self.session.id, timestamp=timestamp, payload=payload))
        self.store.append(
            self.session.id, Event(type=event_type, session_id=self.session.id, timestamp=timestamp, payload=kept)
        )

    # -- assembly --------------------------------------------------------

    def build_messages(self, *, tools: list[dict] | None = None) -> list[dict]:
        """The messages to send to the model."""
        return self._prefix_messages() + self._history_messages() + self._tail_messages()

    def _prefix_messages(self) -> list[dict]:
        """The part of the context that is the same for every request.

        The system prompt, the instructions, the memory and the summary. The
        history is not in here: it is the part that grows and that is compacted.
        """
        stable = []
        if self.system_prompt:
            stable.append({"role": "system", "content": self.system_prompt})
        instructions = self._instruction_text()
        if instructions:
            stable.append({"role": "user", "content": instructions})
        if stable:
            stable[-1][CACHE_BREAKPOINT] = True
            """The mark of the stable part: it is sent again in every request."""
        summary = self._summary_text()
        if summary:
            stable.append({"role": "user", "content": summary})
        return stable

    def _history_messages(self) -> list[dict]:
        """The history, with the cache marks at the ends of the turns.

        The mark at the end of the last turn does not move while the turn
        runs, so the part of the conversation before it is read from the cache
        in every round of the turn.
        """
        messages = repair_tool_calls(self.history.messages)
        if not messages:
            return messages
        starts = [index for index, message in enumerate(messages) if message.get("role") == "user"]
        points = {len(messages) - 1}
        if starts and starts[-1] > 0:
            points.add(starts[-1] - 1)
        return [
            {**message, CACHE_BREAKPOINT: True} if index in points else message
            for index, message in enumerate(messages)
        ]

    def _tail_messages(self) -> list[dict]:
        """The part of the context that changes with every round.

        The permission mode and the task list. They come after the history:
        the cache marks are before them, so they do not throw the cache away.
        """
        messages = []
        mode = self._policy_text()
        if mode:
            messages.append({"role": "user", "content": mode})
        todos = self._todo_text()
        if todos:
            messages.append({"role": "user", "content": todos})
        return messages

    def _fixed_messages(self) -> list[dict]:
        """The messages that are in every request, apart from the history."""
        return self._prefix_messages() + self._tail_messages()

    def _policy_text(self) -> str:
        """What the model is told when the permissions take something away from it.

        The mode and the network change while the session runs, so this is read
        every time the messages are built and never baked into the system prompt.
        """
        if self.policy is None:
            return ""
        return "\n\n".join(
            text
            for text in (
                mode_block(self.policy.mode),
                network_block(self.policy.network),
                sandbox_block(self.policy.sandbox_mode),
            )
            if text
        )

    def estimated_tokens(self, tools: list[dict] | None = None) -> int:
        """The size of the whole context. This is what the budget is checked against.

        The schemas of the tools are part of every request, so they count: without
        them a session with many tools looks smaller than it is.
        """
        schemas = self.tools if tools is None else tools
        return estimate_tokens(self.build_messages(), schemas)

    def _instruction_text(self) -> str:
        """The instructions and the memory, one block per file.

        Every file is read once and cut short when it is too long: the file of
        the user is both an instruction and a memory, and the instructions of
        the repository are read before the ones of the directory.
        """
        blocks = list(self.instruction_blocks)
        if self.reload_instructions:
            """The instruction files are read again, so a change of the project counts."""
            blocks = load_instructions(self.cwd, self.user_home, self.config.project_doc_max_bytes) + blocks
        if self.memory_config.enabled:
            blocks += load_project_memory(self.cwd, self.memory_config, self.config.project_doc_max_bytes)
            user_memory = load_user_memory(self.memory_config, self.user_home, self.config.project_doc_max_bytes)
            if user_memory and user_memory.path not in {block.path for block in blocks}:
                blocks.append(user_memory)
        return "\n\n".join(block.render() for block in once_per_file(blocks))

    def _todo_text(self) -> str:
        """The task list of the session. It changes with every round."""
        todos = self.session.metadata.get("todos") or []
        if not todos:
            return ""
        lines = [f"- [{'x' if todo.get('status') == 'completed' else ' '}] {todo.get('content', '')}" for todo in todos]
        return "<current_todos>\n" + "\n".join(lines) + "\n</current_todos>"

    def _summary_text(self) -> str:
        if not self.summaries:
            return ""
        if len(self.summaries) == 1:
            return self.summaries[0].render()
        parts = [summary.render() for summary in self.summaries]
        return "\n\n".join(parts)

    # -- compaction ------------------------------------------------------

    def maybe_compact(self) -> bool:
        """Compact when the context is close to the limit. Returns whether it happened."""
        if not self.config.auto_compact:
            return False
        if self.guard.should_compact(self.estimated_tokens()):
            return self.compact()
        if (
            self.config.compact_every_turns
            and self.session.turn_count - self.last_compact_turn > self.config.compact_every_turns
        ):
            return self.compact()
        return False

    def force_compact(self) -> bool:
        """Compact regardless of the budget. Used when the provider says the context is too big."""
        return self.compact(force=True)

    def compact(self, force: bool = False) -> bool:
        """Replace the older part of the history with a summary.

        `force` says that the provider refused the context: then only the last turn
        is kept, whatever the rules say. A session that forgets is worth more than a
        session that cannot continue.
        """
        cut = self._cut_index(force=force)
        if cut <= 0:
            return False
        compacted = self.history.messages[:cut]
        if self.hooks:
            """The hooks see what is about to be compressed, and then the summary."""
            self.hooks.apply("PreCompact", {"messages": compacted, "turn": self.session.turn_count})
        before = _spend(self.summary_model)
        summary = self._summarize(compacted)
        cost, tokens_in, tokens_out = _since(before, self.summary_model)
        if self.summary_model is not self.model:
            """The summary ran on its own model, so its cost and its tokens are booked on the main one."""
            self.model.total_cost = getattr(self.model, "total_cost", 0.0) + cost
            self.model.total_tokens_in = getattr(self.model, "total_tokens_in", 0) + tokens_in
            self.model.total_tokens_out = getattr(self.model, "total_tokens_out", 0) + tokens_out
        self.summaries = [summary]
        self.history.messages = self.history.messages[cut:]
        self.last_compact_turn = self.session.turn_count
        source_tokens = estimate_tokens(compacted)
        summary_tokens = estimate_tokens([{"role": "user", "content": summary.render()}])
        if self.hooks:
            self.hooks.apply(
                "PostCompact",
                {
                    "summary": summary.render(),
                    "messages": cut,
                    "tokens": source_tokens,
                    "summary_tokens": summary_tokens,
                },
            )
        event = Event(
            type=EventType.COMPACTION,
            session_id=self.session.id,
            timestamp=time.time(),
            payload={
                "compacted_messages": cut,
                "turn": self.session.turn_count,
                "tokens": source_tokens,
                "summary_tokens": summary_tokens,
                "summary_ratio": round(summary_tokens / source_tokens, 4) if source_tokens else 0.0,
                "cost": cost,
                "tokens_in": tokens_in,
                "tokens_out": tokens_out,
                "summary": summary.to_dict(),
                "summaries": [item.to_dict() for item in self.summaries],
            },
        )
        self.bus.publish(event)
        self.store.append(self.session.id, event)
        return True

    def recap(self) -> Summary | None:
        """Summarize the conversation without changing it.

        Nothing is dropped and the summary does not go into the context of the
        model: it is a report for the user to read. None when there is nothing
        to summarize.
        """
        messages = self.history.messages
        if not messages:
            return None
        before = _spend(self.summary_model)
        summary = self._summarize(messages, compacted=False)
        cost, tokens_in, tokens_out = _since(before, self.summary_model)
        if self.summary_model is not self.model:
            """The summary ran on its own model, so its cost and its tokens are booked on the main one."""
            self.model.total_cost = getattr(self.model, "total_cost", 0.0) + cost
            self.model.total_tokens_in = getattr(self.model, "total_tokens_in", 0) + tokens_in
            self.model.total_tokens_out = getattr(self.model, "total_tokens_out", 0) + tokens_out
        self.session.total_cost += cost
        """The recap is not part of a turn, so its cost is added to the session here."""
        event = Event(
            type=EventType.RECAP,
            session_id=self.session.id,
            timestamp=time.time(),
            payload={
                "summary": summary.to_dict(),
                "text": summary.to_text(),
                "tokens": estimate_tokens(messages),
                "cost": cost,
                "tokens_in": tokens_in,
                "tokens_out": tokens_out,
            },
        )
        self.bus.publish(event)
        self.store.append(self.session.id, event)
        return summary

    def _cut_index(self, force: bool = False) -> int:
        """Where the kept window starts. A turn boundary, unless the last turn does
        not fit on its own.

        Two rules decide how much is kept: the last `keep_recent_turns` turns, and
        enough tokens to fill `keep_recent_token_ratio` of the context window. The
        larger of the two wins, so a few huge turns are kept as well as many small ones.

        The kept window also has to fit into the target, so it is cut further when it
        does not: on a turn boundary first, and inside the last turn when even that
        is not enough. `keep_recent_turns` is therefore a target, not a promise: a
        session that is too big is compacted even in its first turns.

        `force` says that the provider refused the context: then only the last turn
        is kept, and inside it what still does not fit.
        """
        messages = self.history.messages
        starts = self.history.turn_starts()
        if not starts:
            return 0
        candidates = [0, *starts]
        earliest = starts[max(0, len(starts) - self.config.keep_recent_turns)]
        target = self.guard.target() - estimate_tokens(self._fixed_messages()) - estimate_tokens([], self.tools)
        """The fixed part of the request and the schemas of the tools are in every
        request, so the kept window only gets what is left of the budget."""
        sizes = _suffix_sizes(messages)
        """The tokens of every suffix are counted once: the candidates are many, the history is long."""
        if force:
            """The provider refused the context: only the last turn is kept."""
            cut = starts[-1]
            return cut if sizes[cut] <= target else _inside_cut(messages, cut, target, sizes)
        budget = int(self.config.context_window * self.config.keep_recent_token_ratio)
        cut = earliest
        for index in candidates:
            if index <= earliest and sizes[index] >= budget:
                cut = index
        while cut < len(messages) and sizes[cut] > target:
            later = [index for index in candidates if index > cut]
            if not later:
                """Even the last turn does not fit: cut inside it."""
                cut = _inside_cut(messages, cut, target, sizes)
                break
            cut = later[0]
        return cut

    def _summarize(self, messages: list[dict], compacted: bool = True) -> Summary:
        """Summarize the compacted part.

        A history that does not fit into one prompt is summarized in chunks, and
        the partial summaries are merged into one. The previous summary goes in
        as well, so that a second compaction does not lose what the first one found.

        `compacted` says whether the messages are about to be dropped: a recap
        keeps them, so it must not claim that they are gone.
        """
        previous = self.summaries[-1] if self.summaries else None
        goal = COMPACTED_GOAL if compacted else RECAP_GOAL
        chunks = chunk_messages(messages, self._summary_limit())
        if len(chunks) <= 1:
            payload = list(chunks[0]) if chunks else []
            asked = payload + [{"role": "user", "content": previous.render()}] if previous else payload
            summary = self._ask(summarize_prompt, asked, _written_files(messages)) or _fallback(payload, previous, goal)
        else:
            parts = [
                self._ask(summarize_prompt, chunk, _written_files(chunk)) or conservative_summary(chunk, goal)
                for chunk in chunks
            ]
            summary = self._ask(
                partial(merge_prompt, previous=self._summary_text()), parts, _written_files(messages)
            ) or (merge_summaries([previous, *parts] if previous else parts))
        summary.recent_errors = recent_errors(messages)
        return summary

    def _ask(self, prompt, payload, files: list[str]) -> Summary | None:
        """Ask the model for a summary. None when it does not deliver a usable one.

        A summary that does not name the files that were touched is not thrown
        away: the files are added from the messages, which know the truth. A bad
        day of the summarizer must not wipe the memory of the session.
        """
        usable: Summary | None = None
        for _ in range(2):
            try:
                text = self.summary_model.complete([{"role": "user", "content": prompt(payload)}])
            except Exception:
                continue
            summary = parse_summary(text)
            if summary is None:
                continue
            if summary.files_touched or not files:
                return summary
            if summary.goal or summary.findings:
                usable = summary
        if usable is None:
            return None
        usable.files_touched = [
            {"path": path, "change": "the change is not described any more", "state": "modified"} for path in files
        ]
        return usable

    def _summary_limit(self) -> int:
        """How many tokens the summarizer may take in one prompt."""
        if self.config.summary_chunk_tokens:
            return self.config.summary_chunk_tokens
        window = self.config.context_window
        name = getattr(getattr(self.summary_model, "backend", None), "model_name", "")
        if name:
            window = context_window_for(name, default=window)
        return max(1000, window - self.config.reserved_output - SUMMARY_OVERHEAD)

    def rewind_to(self, messages: int) -> int:
        """Drop the messages after a checkpoint. Returns how many were dropped.

        A checkpoint that is older than the last compaction cannot be rewound
        to: the history it counted is not the history there is, and the model
        would go on believing that it made the change.
        """
        if messages > len(self.history.messages):
            raise ValueError(
                "this checkpoint is older than the last compaction: the conversation cannot be rolled back"
            )
        messages = max(0, min(messages, len(self.history.messages)))
        dropped = len(self.history.messages) - messages
        self.history.messages = self.history.messages[:messages]
        event = Event(
            type=EventType.REVERTED,
            session_id=self.session.id,
            timestamp=time.time(),
            payload={"messages": messages},
        )
        self.bus.publish(event)
        self.store.append(self.session.id, event)
        return dropped

    def note_path(self, path: str) -> None:
        """Remember the instruction files of a directory the agent just touched."""
        if not path:
            return
        target = Path(path)
        if not target.is_absolute():
            target = self.cwd / target
        known = {block.path for block in self.instruction_blocks}
        for block in subdirectory_instructions(target, self.cwd, self.config.project_doc_max_bytes):
            if block.path not in known:
                self.instruction_blocks.append(block)
                known.add(block.path)


def _inside_cut(messages: list[dict], cut: int, limit: int, sizes: list[int] | None = None) -> int:
    """A cut inside the last turn, for when even that turn does not fit.

    The kept window starts with an assistant message: the tool calls whose results
    are cut away are repaired before the model sees them. When no cut inside the
    turn fits, the earliest one is used: the rest is dropped, the window is still
    too big, and the caller says so.
    """
    inside = [index for index in range(cut + 1, len(messages)) if messages[index].get("role") == "assistant"]
    if not inside:
        return cut
    sizes = sizes if sizes is not None else _suffix_sizes(messages)
    for index in reversed(inside):
        if sizes[index] <= limit:
            return index
    return inside[0]


def _suffix_sizes(messages: list[dict]) -> list[int]:
    """The tokens of every suffix of the history."""
    sizes = [0] * (len(messages) + 1)
    for index in range(len(messages) - 1, -1, -1):
        sizes[index] = sizes[index + 1] + estimate_tokens([messages[index]])
    return sizes


def _fallback(payload: list[dict], previous: Summary | None, goal: str) -> Summary:
    """The summary when the model does not deliver one.

    The previous summary is kept whole: the summarizer had a bad day, the memory
    of the session does not go with it.
    """
    conservative = conservative_summary(payload, goal)
    return merge_summaries([previous, conservative]) if previous else conservative


def _written_files(messages: list[dict]) -> list[str]:
    """The files the messages changed. The truth about the files, not a guess."""
    paths = []
    for message in messages:
        for call in message.get("tool_calls") or []:
            function = call.get("function") or {}
            name = function.get("name")
            if name not in ("write", "edit", "multi_edit", "apply_patch"):
                continue
            arguments = _arguments(function.get("arguments"))
            if name == "apply_patch":
                paths.extend(_patch_files(str(arguments.get("patch") or "")))
                continue
            path = arguments.get("path")
            if path:
                paths.append(str(path))
    return paths


def _arguments(arguments) -> dict:
    """The arguments of a tool call. Empty when they cannot be read."""
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments or "{}")
        except json.JSONDecodeError:
            return {}
    return arguments if isinstance(arguments, dict) else {}


def _patch_files(text: str) -> list[str]:
    """The files a patch touches."""
    from coderagent.tools.builtin.patch import PatchError, parse_patch

    try:
        return [patch.path for patch in parse_patch(text)]
    except PatchError:
        return []
