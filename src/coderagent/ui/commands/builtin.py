"""The commands that are always available."""

import subprocess
from pathlib import Path

from coderagent.core.context import ContextEngine
from coderagent.core.subagent import effective_turns
from coderagent.models.settings import backend_of
from coderagent.tools.permissions import PermissionMode
from coderagent.ui.commands import COMMANDS, Command, CommandContext, register
from coderagent.ui.commands.compact import compact
from coderagent.ui.commands.resume import fork as fork_session
from coderagent.ui.commands.resume import list_sessions
from coderagent.ui.commands.resume import resume as resume_session
from coderagent.ui.commands.rewind import list_checkpoints, rewind

AGENTS_TEMPLATE = """# {name}

{description}

AGENTS.md is read by the agents at the start of every session, so keep it short
and to the point.

## Layout

{layout}

## Conventions

- Keep the code small and readable; prefer the obvious solution.
- Every change comes with a test.
"""


MODES = "|".join(item.value for item in PermissionMode)
"""The modes of the permissions, as they are written."""


def _help(context: CommandContext, argument: str) -> None:
    from coderagent.ui.commands import load_builtins
    from coderagent.ui.custom_commands import load_custom_commands

    load_builtins()
    name = argument.lstrip("/").lower()
    if name:
        custom = next((item for item in load_custom_commands(context.cwd) if item.name.lower() == name), None)
        if custom is not None:
            context.say(f"/{custom.name}: {custom.description}" + _takes(custom.argument_hint))
            return
        command = next((item for item in COMMANDS if item.name == name), None)
        if command is None:
            context.say(f"No command '/{name}'.")
            return
        context.say(f"/{command.name}: {command.description}" + _takes(command.usage))
        return
    lines = [_line(command.name, command.description, command.usage) for command in COMMANDS]
    custom = load_custom_commands(context.cwd)
    if custom:
        lines += ["", "The commands of this project:"]
        lines += [_line(item.name, item.description, item.argument_hint) for item in custom]
    context.say("\n".join(lines))


def _takes(usage: str) -> str:
    """The line that says what a command takes."""
    return f"\ntakes: {usage}" if usage else ""


def _line(name: str, description: str, usage: str) -> str:
    line = f"/{name:<12} {description}".rstrip()
    return f"{line}  {usage}" if usage else line


MODEL_SETTINGS = ("name", "base", "key", "retries")
"""The settings of the model that `/model` can set."""


def _model(context: CommandContext, argument: str) -> None:
    from models_access import settings
    from models_access.config import settings_path

    from coderagent.config import writer
    from coderagent.models import check

    argument = argument.strip()
    if not argument:
        model = context.config.model
        routing = ", ".join(f"{name} -> {target}" for name, target in model.routing.items())
        context.say(
            settings.view_text(settings.model_view_of(model), str(settings_path()))
            + f"\neffort: {model.reasoning_effort or 'the default of the model'}"
            + f"\nverbosity: {model.verbosity or 'the habit of the model'}"
            + (f"\nrouting: {routing}" if routing else "\n(no routing configured)")
        )
        return
    if argument == "--test":
        """The try-out and the saving are two steps: the try-out writes nothing."""
        report = check.test_connection(settings.effective_of(context.config.model, {}))
        context.say(check.report_text(report))
        return
    if argument == "--save":
        path = writer.write_user_model(_model_payload(context.config.model))
        context.say(f"Wrote {path}")
        return
    if "=" in argument:
        _set_model(context, argument)
        return
    context.config.model.model_name = argument
    _rebuild_model(context)
    context.say(f"model: {context.loop.model.backend.model_name}")


def _model_payload(model) -> dict:
    """The settings of the session, as they are written down."""
    payload = {
        "model_name": model.model_name,
        "api_base": model.api_base,
        "max_retries": model.max_retries,
    }
    if model.api_key:
        payload["api_key"] = model.api_key
    return payload


def _set_model(context: CommandContext, argument: str) -> None:
    """Set the settings of the session: `/model name=gpt-4o base=https://… key=sk-… retries=3`."""
    from models_access.settings import api_base_of

    values = {}
    for part in argument.split():
        key, _, value = part.partition("=")
        values[key.strip()] = value.strip()
    unknown = [key for key in values if key not in MODEL_SETTINGS]
    if unknown:
        context.say(f"Unknown setting '{unknown[0]}'. Use one of: {', '.join(MODEL_SETTINGS)}.")
        return
    if "retries" in values and not values["retries"].isdigit():
        context.say(f"'{values['retries']}' is not a number of retries.")
        return
    model = context.config.model
    if "name" in values:
        model.model_name = values["name"]
    if "base" in values:
        model.api_base = api_base_of(values["base"])
    if "key" in values:
        model.api_key = values["key"]
    if "retries" in values:
        model.max_retries = int(values["retries"])
    _rebuild_model(context)
    context.say(f"model: {context.loop.model.backend.model_name}")


def _rebuild_model(context: CommandContext) -> None:
    """Build the backend of the session again: the name, the address or the key changed."""
    model = context.config.model
    context.loop.model.backend = backend_of(model, model.model_name)
    if context.loop.router is not None:
        context.loop.router.override = model.model_name


def _mode(context: CommandContext, argument: str) -> None:
    if not argument:
        context.say(f"mode: {context.policy.mode.value}\nmodes: {MODES}")
        return
    name, _, flags = argument.partition(" ")
    try:
        mode = PermissionMode(name)
    except ValueError:
        context.say(f"Unknown mode '{name}'. Use one of: {', '.join(item.value for item in PermissionMode)}.")
        return
    if mode is PermissionMode.BYPASS and "--yes" not in flags.split():
        """Bypass takes the guards off, so it is not switched on by a slip of the fingers."""
        context.say(
            "Bypass is not on: it would let every tool call go through, even the ones that destroy "
            "something. Run /mode bypass --yes to turn it on."
        )
        return
    context.policy.mode = mode
    context.session.permission_mode = mode.value
    context.say(f"mode: {mode.value}")


def _plan(context: CommandContext, argument: str) -> None:
    context.policy.mode = PermissionMode.PLAN
    context.session.permission_mode = PermissionMode.PLAN.value
    context.say("mode: plan (read only, the agent will not change anything)")


def _compact(context: CommandContext, argument: str) -> None:
    before = context.loop.context.estimated_tokens()
    if not compact(context.loop.context):
        context.say("Nothing to compact yet.")
        return
    context.say(f"Compacted the context: {before} -> {context.loop.context.estimated_tokens()} tokens.")


def _recap(context: CommandContext, argument: str) -> None:
    """Summarize the conversation without changing it."""
    summary = context.loop.context.recap()
    if summary is None:
        context.say("Nothing to summarize yet.")
        return
    context.say(summary.to_text())


def _side(context: CommandContext, argument: str) -> None:
    """Ask a question that goes aside: the main conversation is not touched."""
    if not argument:
        context.say("What do you want to ask? Try /side <question>.")
        return
    if context.submit_side is None:
        context.say("This interface cannot run a turn, so it cannot go aside.")
        return
    side = context.store.side(context.session.id)
    context.say(f"A side conversation ({side.id}). This one stays as it is.")
    context.submit_side(argument, side)


def _clear(context: CommandContext, argument: str) -> None:
    from coderagent.run import settle

    settle(context.loop, context.config, context.cwd)
    session = context.store.create(context.cwd)
    context.loop.switch_to(session)
    context.session = session
    context.say(f"New session: {session.id}")


def _resume(context: CommandContext, argument: str) -> None:
    if not argument:
        sessions = list_sessions(context.store, context.cwd)
        context.say(
            "\n".join(f"{item.summary or item.id}  {item.turn_count:>3} turns  {item.cwd}" for item in sessions)
            or "No sessions yet."
        )
        return
    session = resume_session(context.store, argument)
    context.loop.switch_to(session)
    context.session = session
    context.say(f"Resumed {session.id}")


def _fork(context: CommandContext, argument: str) -> None:
    session_id = argument or context.session.id
    session = fork_session(context.store, session_id)
    context.loop.switch_to(session)
    context.session = session
    context.say(f"Forked {session_id} into {session.id}")


def _rename(context: CommandContext, argument: str) -> None:
    """Give the session a name."""
    if not argument:
        context.say(f"name: {context.session.name or '(none)'}")
        return
    if not context.store.persist:
        context.say("The history is not saved, so the session has no name.")
        return
    if not context.store.rename(context.session.id, argument):
        context.say("The session is not on the disk, so it has no name.")
        return
    context.session.name = argument
    context.say(f"name: {argument}")


def _archive(context: CommandContext, argument: str) -> None:
    """Put a session away, or take it out again."""
    session_id = argument or context.session.id
    session = context.store.rebuild(session_id)
    if not context.store.archive(session_id, not session.archived):
        context.say(f"No session '{session_id}'.")
        return
    context.say(f"{'Took out' if session.archived else 'Archived'} {session_id}.")


def _delete(context: CommandContext, argument: str) -> None:
    """Remove a session and everything in it."""
    if not argument:
        context.say("Which session? Run /delete <session-id>.")
        return
    if argument == context.session.id:
        context.say("You are in this session. Start a new one (/clear) before you delete it.")
        return
    if not context.store.delete(argument):
        context.say(f"No session '{argument}'.")
        return
    context.say(f"Deleted {argument}.")


def _open(context: CommandContext, argument: str) -> None:
    """Open a file in the editor of the user."""
    from coderagent.ui.open_file import open_path

    if not argument:
        context.say("Which file? Try /open <path>.")
        return
    path = Path(argument).expanduser()
    if not path.is_absolute():
        path = context.cwd / path
    if not context.policy.within_bounds(str(path)):
        context.say(f"'{path}' is outside the working directory {context.cwd}.")
        return
    context.say(open_path(argument, context.config.ui.file_opener, context.cwd))


def _rewind(context: CommandContext, argument: str) -> None:
    if context.checkpoints is None:
        context.say("Checkpoints are not available.")
        return
    if not argument:
        checkpoints = list_checkpoints(context.checkpoints, context.session.id)
        context.say(
            "\n".join(f"{item.id}  turn {item.turn}  {sorted(item.payload)}" for item in checkpoints)
            or "No checkpoints yet."
        )
        return
    try:
        changed, skipped = rewind(context.loop.context, context.checkpoints, argument, context.cwd)
    except ValueError as error:
        """The checkpoint cannot be reached: the user has to know why."""
        context.say(str(error))
        return
    context.say(f"Restored {len(changed)} file(s): {', '.join(changed) or 'nothing changed'}")
    if skipped:
        context.say(f"Not restored, they hold a secret: {', '.join(skipped)}")


def _diff(context: CommandContext, argument: str) -> None:
    result = subprocess.run(["git", "diff", "--stat"], cwd=context.cwd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        context.say(f"Not a git repository: {context.cwd}")
        return
    context.say(result.stdout.strip() or "No changes in the working tree.")


def _review(context: CommandContext, argument: str) -> None:
    """Review the changes: the diff goes into the prompt of a turn."""
    from coderagent.ui.commands.review import changes, prompt

    if context.submit is None:
        context.say("This interface cannot run a turn, so it cannot review.")
        return
    diff, untracked, error = changes(context.cwd, argument.strip())
    if error:
        context.say(error)
        return
    if not diff and not untracked:
        context.say("No changes to review.")
        return
    context.submit(prompt(diff, untracked, argument.strip()), "review")
    """The review may run on a model of its own: `model.review_model`."""


def _image(context: CommandContext, argument: str) -> None:
    """Send an image to the model, with the text that goes with it."""
    from coderagent.core.content import data_url, parts

    if context.submit is None:
        context.say("This interface cannot run a turn, so it cannot send an image.")
        return
    path_text, _, text = argument.strip().partition(" ")
    if not path_text:
        context.say("Which image? Try /image <path> [what to do with it].")
        return
    path = Path(path_text).expanduser()
    if not path.is_absolute():
        path = context.cwd / path
    try:
        url = data_url(path)
    except (OSError, ValueError) as e:
        context.say(str(e))
        return
    context.submit(parts(text.strip(), [url]))


def _mention(context: CommandContext, argument: str) -> None:
    """Send a file to the model, with the text that goes with it."""
    if context.submit is None:
        context.say("This interface cannot run a turn, so it cannot send a file.")
        return
    path_text, _, text = argument.strip().partition(" ")
    if not path_text:
        context.say("Which file? Try /mention <path> [what to do with it].")
        return
    mention = f"@{path_text}"
    context.submit(f"{text.strip()}\n\n{mention}" if text.strip() else mention)


def _init(context: CommandContext, argument: str) -> None:
    target = context.cwd / "AGENTS.md"
    if target.exists():
        context.say(f"{target} already exists.")
        return
    entries = sorted(path.name + ("/" if path.is_dir() else "") for path in context.cwd.iterdir())
    target.write_text(
        AGENTS_TEMPLATE.format(
            name=context.cwd.name,
            description=f"Instructions for the agents working on {context.cwd.name}.",
            layout="\n".join(f"- {entry}" for entry in entries[:40]),
        ),
        encoding="utf-8",
    )
    context.say(f"Wrote {target}")


def _cost(context: CommandContext, argument: str) -> None:
    from coderagent.core.telemetry import collect, money

    loop = context.loop
    metrics = collect(context.store.events(context.session.id))
    priced = metrics.priced and loop.model.priced
    note = "" if priced else "\nthis model has no price: the money is unknown, the budget is agent.token_limit"
    context.say(
        f"model: {context.config.model.model_name}\n"
        f"calls: {metrics.model_calls}\n"
        f"tokens in the context: {loop.context.estimated_tokens()}\n"
        f"tokens spent: {loop.session.total_tokens}\n"
        f"cost so far: {money(loop.session.total_cost, priced)}\n" + metrics.report() + note
    )


def _todos(context: CommandContext, argument: str) -> None:
    todos = context.session.metadata.get("todos") or []
    if not todos:
        context.say("No todos.")
        return
    context.say(
        "\n".join(f"[{'x' if todo.get('status') == 'completed' else ' '}] {todo.get('content', '')}" for todo in todos)
    )


def _mcp(context: CommandContext, argument: str) -> None:
    servers = context.config.mcp.servers
    if not servers:
        context.say("No MCP servers configured.")
        return
    status = context.mcp.status() if context.mcp is not None else {}
    context.say(
        "\n".join(
            f"{server.name:<16} {'disabled' if not server.enabled else status.get(server.name, 'not connected')}"
            for server in servers
        )
    )


def _trust(context: CommandContext, argument: str) -> None:
    """Show the code of the project that waits for a decision, and trust it."""
    from coderagent.config.loader import pending_code
    from coderagent.core.trust import TRUSTED, remember

    pending = pending_code(context.cwd, context.loop.context.user_home)
    if not pending:
        context.say("Nothing of the project waits for a decision.")
        return
    items = list(pending.items())
    if not argument:
        context.say(
            "\n".join(f"{index}  {key:<16} {command}" for index, (key, command) in enumerate(items, start=1))
            + "\nRun /trust <number> to trust one of them. It is used the next time the agent starts."
        )
        return
    if not argument.isdigit() or not 1 <= int(argument) <= len(items):
        context.say(f"'{argument}' is not one of the numbers. Run /trust to see what waits.")
        return
    key, command = items[int(argument) - 1]
    remember(context.cwd, key, TRUSTED, command, context.loop.context.user_home)
    context.say(f"Trusted '{key}'. It is used the next time the agent starts.")


def _permissions(context: CommandContext, argument: str) -> None:
    rules = context.policy.rules
    lines = [f"mode: {context.policy.mode.value}", f"network: {context.policy.network}"]
    lines += [
        f"{rule.tool} {rule.pattern} -> {rule.decision}" + (f" ({rule.reason})" if rule.reason else "")
        for rule in rules
    ]
    context.say("\n".join(lines))


def _hooks(context: CommandContext, argument: str) -> None:
    events = context.config.hooks.events
    if not events:
        context.say("No hooks configured.")
        return
    lines = []
    for name, matchers in events.items():
        for matcher in matchers:
            for hook in matcher.hooks:
                lines.append(f"{name} [{matcher.matcher or '*'}] -> {hook.command}")
    context.say("\n".join(lines))


def _agents(context: CommandContext, argument: str) -> None:
    specs = context.loop.subagents
    if not specs:
        context.say("No sub agents.")
        return
    ceiling = context.config.agent.subagent_max_turns
    lines = []
    for spec in specs.values():
        turns = effective_turns(spec, ceiling)
        limit = f"{turns} model calls" if turns else "no limit"
        lines.append(
            f"{spec.name:<16} {spec.model_purpose:<6} {', '.join(spec.tools)}  ({limit})\n{'':<16} {spec.description}"
        )
    if ceiling:
        lines.append(f"The configuration holds every sub agent to {ceiling} model calls.")
    context.say("\n".join(lines))


def _skills(context: CommandContext, argument: str) -> None:
    from coderagent.skills import load_skills
    from coderagent.skills.errors import SkillError
    from coderagent.skills.install import read_lock

    skills = load_skills(context.cwd, context.loop.context.user_home)
    if not skills:
        context.say("No skills.")
        return
    try:
        lock = read_lock(context.loop.context.user_home)
    except SkillError:
        lock = {}
    lines = []
    for skill in skills.values():
        line = f"{skill.name:<16} {skill.description}\n{'':<16} {skill.directory}"
        installed = lock.get(skill.name)
        if installed is not None:
            line += f"\n{'':<16} from {installed.source.describe()} (sha256 {installed.sha256[:12]})"
        lines.append(line)
    context.say("\n".join(lines))


def _plugins(context: CommandContext, argument: str) -> None:
    from coderagent.extensions.plugins import TRUSTED, discover, remember, trust_decision

    plugins = discover(context.cwd, context.loop.context.user_home)
    if argument.startswith("trust "):
        name = argument[len("trust ") :].strip()
        plugin = next((item for item in plugins if item.name == name), None)
        if plugin is None:
            context.say(f"No plugin '{name}'.")
            return
        remember(name, TRUSTED, context.loop.context.user_home)
        context.say(f"Trusted '{name}'. It is loaded the next time the agent starts.")
        return
    if not plugins:
        context.say("No plugins.")
        return
    context.say(
        "\n".join(
            f"{plugin.name:<16} {trust_decision(plugin.name, context.loop.context.user_home) or 'not trusted'}"
            f"  {plugin.source}"
            for plugin in plugins
        )
    )


def _memory(context: CommandContext, argument: str) -> None:
    from coderagent.extensions.reflect import (
        append_user_preferences,
        clear_pending,
        forget,
        pending_path,
        project_memory_path,
        read_pending,
        user_memory_path,
    )

    cwd = context.cwd
    project = project_memory_path(cwd, context.config.memory)
    pending = read_pending(cwd)
    if argument == "confirm":
        preferences = clear_pending(cwd)
        written = append_user_preferences(user_memory_path(context.config.memory), preferences)
        context.say(f"Wrote {len(written.written)} preference(s) to {user_memory_path(context.config.memory)}.")
        return
    if argument.startswith("forget "):
        text = argument[len("forget ") :].strip()
        removed = forget(project, text) or forget(pending_path(cwd), text)
        context.say("Removed." if removed else "Nothing like that in the memory.")
        return
    lines = ["project memory:"]
    lines += [f"  {line}" for line in _lines_of(project)]
    lines.append("pending preferences:")
    lines += [f"  {item}" for item in pending] if pending else ["  none"]
    lines.append("user memory:")
    lines += [f"  {line}" for line in _lines_of(user_memory_path(context.config.memory))]
    context.say("\n".join(lines))


def _lines_of(path: Path) -> list[str]:
    if not path.exists():
        return []
    return [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _status(context: CommandContext, argument: str) -> None:
    from coderagent.core.telemetry import money
    from coderagent.version import __version__

    session = context.session
    context.say(
        f"session: {session.id}\n"
        f"name: {session.name or '(none)'}\n"
        f"state: {session.state.value}\n"
        f"turns: {session.turn_count}\n"
        f"cost: {money(session.total_cost, context.loop.model.priced)}\n"
        f"cwd: {session.cwd}\n"
        f"mode: {context.policy.mode.value}\n"
        f"sandbox: {context.config.sandbox.type} ({context.config.sandbox.mode})\n"
        f"version: {__version__}"
    )


def _sandbox(context: CommandContext, argument: str) -> None:
    """Show where the commands of the agent run."""
    from coderagent.core.sandbox import describe

    sandbox = context.config.sandbox
    lines = [f"type: {sandbox.type}", f"mode: {sandbox.mode}"]
    lines += [f"{key}: {value}" for key, value in (sandbox.model_extra or {}).items()]
    lines.append(f"environment: {describe(context.loop.sandbox, sandbox.type, sandbox.mode)}")
    context.say("\n".join(lines))


def _export(context: CommandContext, argument: str) -> None:
    from coderagent.core.content import describe_message

    target = Path(argument) if argument else context.cwd / "conversation.md"
    if not target.is_absolute():
        target = context.cwd / target
    if not context.policy.within_bounds(str(target)):
        """The conversation does not go outside the working directory."""
        context.say(f"'{target}' is outside the working directory {context.cwd}.")
        return
    lines = ["# Conversation", ""]
    for message in context.loop.context.history.messages:
        role = message.get("role", "")
        content = message.get("content")
        if not isinstance(content, str):
            """A message with an image is named, not dumped: the file stays readable."""
            content = describe_message(content)
        lines += [f"## {role}", "", content, ""]
    target.write_text("\n".join(lines), encoding="utf-8")
    context.say(f"Wrote {target}")


def _context(context: CommandContext, argument: str) -> None:
    engine: ContextEngine = context.loop.context
    context.say(
        f"messages: {len(engine.history.messages)}\n"
        f"tokens: {engine.estimated_tokens()}\n"
        f"summary: {'yes' if engine.summary else 'no'}"
    )


def _exit(context: CommandContext, argument: str) -> None:
    """Leave the interface."""
    if context.quit is None:
        context.say("The server keeps running. Stop it with ctrl+c where it was started.")
        return
    context.quit()


register(Command(name="help", description="List the commands", handler=_help, usage="[name]"))
register(
    Command(
        name="model",
        description="Show or switch the model",
        handler=_model,
        aliases=["m"],
        usage="[model-name|name=… base=… key=… retries=…|--test|--save]",
    )
)
register(Command(name="mode", description="Show or switch the permission mode", handler=_mode, usage=f"[{MODES}]"))
register(Command(name="plan", description="Switch to plan mode, where nothing is changed", handler=_plan))
register(Command(name="compact", description="Compact the conversation now", handler=_compact))
register(Command(name="recap", description="Summarize the conversation without changing it", handler=_recap))
register(
    Command(
        name="side",
        description="Ask a question that goes aside, in a conversation of its own",
        handler=_side,
        usage="<question>",
    )
)
register(Command(name="clear", description="Start a new session", handler=_clear))
register(Command(name="resume", description="List the sessions or resume one", handler=_resume, usage="[session-id]"))
register(Command(name="fork", description="Copy the session into a new one", handler=_fork, usage="[session-id]"))
register(Command(name="rename", description="Give the session a name", handler=_rename, usage="[name]"))
register(
    Command(
        name="archive",
        description="Put a session away, or take it out again",
        handler=_archive,
        usage="[session-id]",
    )
)
register(
    Command(
        name="delete",
        description="Remove a session and everything in it",
        handler=_delete,
        usage="<session-id>",
    )
)
register(
    Command(
        name="open",
        description="Open a file in the editor of the user",
        handler=_open,
        usage="<path>",
    )
)
register(
    Command(
        name="rewind",
        description="Show the checkpoints or roll back to one",
        handler=_rewind,
        usage="[checkpoint-id]",
    )
)
register(Command(name="diff", description="Show the changes in the working tree", handler=_diff))
register(
    Command(
        name="image",
        description="Send an image to the agent",
        handler=_image,
        usage="<path> [what to do with it]",
    )
)
register(
    Command(
        name="review",
        description="Review the changes, or the changes of a range",
        handler=_review,
        usage="[main..HEAD]",
    )
)
register(
    Command(
        name="mention",
        description="Send a file to the agent, with its content",
        handler=_mention,
        usage="<path> [what to do with it]",
    )
)
register(Command(name="init", description="Write an AGENTS.md for this project", handler=_init))
register(Command(name="cost", description="Show the tokens and the money spent", handler=_cost))
register(Command(name="todos", description="Show the task list", handler=_todos))
register(Command(name="mcp", description="Show the MCP servers", handler=_mcp))
register(
    Command(
        name="trust",
        description="Show the code of the project that waits for a decision",
        handler=_trust,
        usage="[number]",
    )
)
register(Command(name="permissions", description="Show the rules that are in effect", handler=_permissions))
register(Command(name="hooks", description="Show the hooks that are loaded", handler=_hooks))
register(Command(name="agents", description="Show the sub agents that are available", handler=_agents))
register(Command(name="skills", description="Show the skills that are available", handler=_skills))
register(
    Command(
        name="plugins",
        description="Show the plugins, or trust one of them",
        handler=_plugins,
        usage="[trust <name>]",
    )
)
register(
    Command(
        name="memory",
        description="Show the memory of the project and of the user",
        handler=_memory,
        usage="[confirm|forget <text>]",
    )
)
register(Command(name="status", description="Show the state of the session", handler=_status))
register(Command(name="sandbox", description="Show where the commands run", handler=_sandbox))
register(Command(name="export", description="Write the conversation to a file", handler=_export, usage="[path]"))
register(Command(name="context", description="Show the size of the context", handler=_context))
register(Command(name="exit", description="Leave the interface", handler=_exit, aliases=["quit"]))
