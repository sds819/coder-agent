"""Command line interface."""

import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

import typer
from models_access.backends import priced_name
from models_access.protocols import ModelBackend
from pydantic import ValidationError

from coderagent.config.loader import load_config, problems
from coderagent.config.schema import Config
from coderagent.core.loop import TurnResult
from coderagent.core.session import Session, SessionStore, session_priced
from coderagent.models.settings import resolved
from coderagent.run import build_loop, build_store, remember_capability, run_turn
from coderagent.ui.render import last_message, render
from coderagent.ui.spinner import TerminalDots
from coderagent.version import __version__

app = typer.Typer(rich_markup_mode="rich", invoke_without_command=True, no_args_is_help=False)

FAILED = ("error", "cost_exceeded", "token_limit", "schema_invalid", "verify_failed")
"""The ways a turn can fail. A turn that ends in one of them is not a success."""


def read_config(specs: list[str], cwd: Path) -> Config:
    """The configuration of the session, with a readable error when it is wrong."""
    try:
        return load_config(specs, cwd=cwd)
    except ValidationError as error:
        raise typer.BadParameter(f"the configuration is not understood: {problems(error)}") from None
    except ValueError as error:
        """A profile that is not there, a file that cannot be read: a mistake of the user."""
        raise typer.BadParameter(str(error)) from None


def one_turn(
    task: str,
    config,
    cwd: Path,
    output_format: str = "text",
    *,
    model: ModelBackend | None = None,
    store: SessionStore | None = None,
    session: Session | None = None,
    permission_mode: str | None = None,
    output_schema: dict | None = None,
    output_last_message: Path | None = None,
) -> TurnResult:
    """Run one turn and say what it said."""
    dots = TerminalDots(enabled=output_format != "json")
    """The dots say that the agent is working; a machine reads the answer alone."""
    dots.start()
    try:
        result = run_turn(
            task,
            config,
            cwd=cwd,
            model=model,
            store=store,
            session=session,
            permission_mode=permission_mode,
            output_schema=output_schema,
            remember=remember_capability,
        )
    finally:
        dots.stop()
    if output_last_message is not None:
        """The last answer of the agent, in a file of its own."""
        output_last_message.write_text(last_message(result), encoding="utf-8")
    if config.ui.notify_command and config.ui.notifications:
        """The program of the user tells him that the turn is over."""
        from coderagent.ui.notify import TITLE, run_notifier

        run_notifier(config.ui.notify_command, TITLE, last_message(result) or "The turn is over.")
    return result


def main_impl(
    task: str,
    config,
    cwd: Path,
    output_format: str = "text",
    *,
    model: ModelBackend | None = None,
    store: SessionStore | None = None,
    session: Session | None = None,
    permission_mode: str | None = None,
    output_schema: dict | None = None,
    output_last_message: Path | None = None,
    mode: str | None = None,
) -> str:
    """Run one turn and render the result."""
    return render(
        one_turn(
            task,
            config,
            cwd,
            output_format,
            model=model,
            store=store,
            session=session,
            permission_mode=permission_mode,
            output_schema=output_schema,
            output_last_message=output_last_message,
        ),
        output_format,
        mode=mode or _mode(config),
    )


def _mode(config) -> str:
    """How much of the turn the command line shows.

    The user says it in the configuration, and the switches of the command line
    say it for one turn.
    """
    return "dense" if config.ui.dense else "full"


def read_schema(path: Path | None) -> dict | None:
    """The schema the answer has to fit, when the user gave one."""
    if path is None:
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as error:
        raise typer.BadParameter(f"the schema file cannot be read: {error}") from error
    except json.JSONDecodeError as error:
        raise typer.BadParameter(f"the schema file is not valid JSON: {error}") from error
    if not isinstance(data, dict):
        raise typer.BadParameter("the schema file must hold a JSON object")
    return data


def pick_session(
    store: SessionStore, cwd: Path, resume: str = "", continue_last: bool = False, fork: str = ""
) -> Session | None:
    """The session the turn should continue in. `None` means: start a new one."""
    if resume:
        return store.rebuild(resume)
    if fork:
        return store.fork(fork)
    if continue_last:
        sessions = store.list(cwd, archived=False)
        return sessions[0] if sessions else None
    return None


def run_command(
    task: str,
    config,
    cwd: Path,
    store: SessionStore,
    session: Session | None,
    output_format: str = "text",
    mode: str = "dense",
) -> None:
    """Run a slash command instead of a turn."""
    from coderagent.ui.commands import CommandContext, run

    loop = build_loop(config, cwd, store=store, session=session, remember=remember_capability)
    context = CommandContext(
        loop=loop,
        session=loop.session,
        store=store,
        bus=loop.bus,
        cwd=cwd,
        config=config,
        policy=loop.executor.policy,
        checkpoints=loop.checkpoints,
        mcp=loop.mcp,
        output=typer.echo,
        submit=lambda text, purpose="": _turn(loop, text, purpose, output_format, mode),
        submit_side=lambda text, session: _turn(loop, text, "side", output_format, mode, session),
        quit=lambda: None,
    )
    run(context, task)


def _turn(loop, text: str, purpose: str, output_format: str, mode: str = "dense", session=None) -> None:
    """Run a turn and say what it said; the dots say that the agent is working."""
    dots = TerminalDots(enabled=output_format != "json")
    dots.start()
    try:
        result = loop.run_turn(text, purpose, session)
    finally:
        dots.stop()
    typer.echo(render(result, output_format, mode=mode))


def render_sessions(sessions: list[Session], output_format: str = "text", model: str = "") -> str:
    """The session list, as text or as json."""
    if output_format == "json":
        import json

        return json.dumps(
            [
                {
                    "id": session.id,
                    "name": session.name,
                    "summary": session.summary,
                    "archived": session.archived,
                    "cwd": str(session.cwd),
                    "created_at": session.created_at,
                    "turns": session.turn_count,
                    "cost": session.total_cost,
                    "priced": session_priced(session, model),
                }
                for session in sessions
            ],
            ensure_ascii=False,
            indent=2,
        )
    if not sessions:
        return "no sessions yet"
    return "\n".join(
        f"{session.summary or session.id}  {session.name or '-'}  {session.turn_count:>3} turns  {session.cwd}"
        + ("  (archived)" if session.archived else "")
        for session in sessions
    )


# fmt: off
@app.callback(invoke_without_command=True)
def main(
    ctx: typer.Context,
    task: str = typer.Option("", "-t", "--task", help="Task/problem statement"),
    model_name: str = typer.Option("", "-m", "--model", help="Model to use"),
    config_spec: list[str] = typer.Option([], "-c", "--config", help="Config file or key=value overrides"),
    profile: str = typer.Option("", "-p", "--profile", help="Named preset of the configuration"),
    print_mode: bool = typer.Option(False, "--print", help="Non-interactive mode (the only mode in M0)"),
    output_format: str = typer.Option("text", "--output-format", help="text|json"),
    output_schema: Path | None = typer.Option(
        None, "--output-schema", help="JSON file with the schema the answer of the agent has to fit"
    ),
    output_last_message: Path | None = typer.Option(
        None, "--output-last-message", help="Write the last answer of the agent to this file"
    ),
    verbose: bool = typer.Option(False, "--verbose", help="Show every message of the turn, not only its steps"),
    quiet: bool = typer.Option(False, "--quiet", help="Show only the answer of the agent"),
    cwd: Path = typer.Option(Path("."), "--cwd", help="Working directory of the session"),
    permission_mode: str = typer.Option("", "--permission-mode", help="default|acceptEdits|plan|bypass|readonly"),
    resume: str = typer.Option("", "--resume", help="Continue the session with this id"),
    continue_last: bool = typer.Option(False, "--continue", help="Continue the last session of this directory"),
    fork: str = typer.Option("", "--fork", help="Copy the session with this id and continue in the copy"),
    list_sessions: bool = typer.Option(False, "--list", help="List the sessions of this directory"),
    tui: bool = typer.Option(False, "--tui", help="Start the terminal interface"),
    version: bool = typer.Option(False, "--version", help="Show the version of the agent and stop"),
) -> None:
    # fmt: on
    if version:
        typer.echo(f"coder {__version__}")
        raise typer.Exit()
    if ctx.invoked_subcommand is not None:
        return
    config = read_config(config_spec + ([f"profile={profile}"] if profile else []), cwd)
    if verbose and quiet:
        raise typer.BadParameter("--verbose and --quiet say opposite things: choose one")
    mode = "full" if verbose else "quiet" if quiet else _mode(config)
    """How much of the turn is shown: the switches say it, the configuration has the last word."""
    if model_name:
        config.model.model_name = model_name
    store = build_store(config)
    if list_sessions:
        typer.echo(
            render_sessions(
                store.list(cwd),
                output_format,
                priced_name(resolved(config.model).model_name, config.model.litellm_config),
            )
        )
        return
    session = pick_session(store, cwd, resume, continue_last, fork)
    if not task:
        if tui or sys.stdin.isatty():
            from coderagent.ui.tui import main as run_tui

            run_tui(config, cwd, store=store, session=session)
            return
        typer.echo(f"session {session.id}" if session else "no task given")
        return
    if task.startswith("/"):
        run_command(task, config, cwd, store, session, output_format, mode)
        return
    _warn_pending(cwd)
    result = one_turn(
        task,
        config,
        cwd,
        output_format,
        store=store,
        session=session,
        permission_mode=permission_mode or None,
        output_schema=read_schema(output_schema),
        output_last_message=output_last_message,
    )
    typer.echo(render(result, output_format, mode=mode))
    if result.stop_reason in FAILED:
        """A turn that failed is not a success: the program that runs the agent has to know."""
        raise typer.Exit(code=1)


def _warn_pending(cwd: Path) -> None:
    """Say that the project has code that is not used, so that it is no surprise."""
    from coderagent.config.loader import pending_code

    pending = pending_code(cwd)
    if pending:
        typer.echo(
            f"The project has code that waits for a decision of the user: {', '.join(pending.values())}. "
            "It is not used. Run /trust to see it.",
            err=True,
        )


@app.command("model")
def model_command(
    test: bool = typer.Option(False, "--test", help="Try the model out, without writing anything"),
    cwd: Path = typer.Option(Path("."), "--cwd", help="The directory the settings are read from"),
) -> None:
    """Show or try out the model.

    The settings of a model are not written here: the model layer keeps them
    in a file of its own, and `model-access web` is the page that writes them.
    The agent reads them from there.

    The try-out never writes: it says whether the model answers.
    """
    from models_access.config import settings_path
    from models_access.settings import view_text

    from coderagent.models import check, settings

    if test:
        report = check.test_connection(settings.effective_model(cwd, {}))
        typer.echo(check.report_text(report))
        if not report["ok"]:
            raise typer.Exit(code=1)
        return
    typer.echo(view_text(settings.model_view(cwd), str(settings_path())))
    """The settings of a model live in the file of the layer."""


@app.command("models")
def models_command(
    cwd: Path = typer.Option(Path("."), "--cwd", help="The directory the settings are read from"),
) -> None:
    """The configurations of the model layer, and the one that is in effect.

    The layer keeps them in a file of its own: the agent writes none of them.
    The choice of the one that is in effect is a name in the file of the agent,
    and a new session picks it up.
    """
    from models_access.diagnose import models_text

    from coderagent.config.loader import load_config
    from coderagent.models import layer
    from coderagent.web import address

    model = load_config([], cwd=cwd).model
    configurations = layer.configurations(model)
    typer.echo(models_text(configurations))
    typer.echo(f"in effect: {layer.active_of(model) or (configurations[0]['name'] if configurations else '')}")
    page = address.models_page()
    typer.echo(f"page: {page}" if page else "page: no web interface is running")


@app.command()
def web(
    cwd: Path = typer.Option(Path("."), "--cwd", help="The directory the agent works in"),
    host: str = typer.Option("127.0.0.1", "--host", help="The address to listen on"),
    port: int = typer.Option(8765, "--port", help="The port to listen on"),
    config_spec: list[str] = typer.Option([], "-c", "--config", help="Config file or key=value overrides"),
    profile: str = typer.Option("", "-p", "--profile", help="Named preset of the configuration"),
    model_name: str = typer.Option("", "-m", "--model", help="Model to use"),
    permission_mode: str = typer.Option("", "--permission-mode", help="default|acceptEdits|plan|bypass|readonly"),
) -> None:
    """Run the agent in the browser.

    The server answers to the machine itself and to no other name: a page
    somewhere else may not drive the agent through it. Every write needs the
    word that the address of the server carries, so a page that does not know
    it may read but not write. It is kept on 127.0.0.1 for that reason.
    """
    from coderagent.web.server import serve

    spec = list(config_spec)
    if model_name:
        spec.append(f"model.model_name={model_name}")
    if profile:
        spec.append(f"profile={profile}")
    serve(cwd=cwd, host=host, port=port, config_spec=spec, permission_mode=permission_mode or None)


@app.command("eval")
def eval_suite(
    suite: Path = typer.Argument(..., help="The directory of the suite"),
    model_name: str = typer.Option("", "-m", "--model", help="Model to use"),
    config_spec: list[str] = typer.Option([], "-c", "--config", help="Config file or key=value overrides"),
    only: list[str] = typer.Option([], "--only", help="Only the tasks with these ids"),
    tag: list[str] = typer.Option([], "--tag", help="Only the tasks with these tags"),
    output_format: str = typer.Option("text", "--format", help="text|json"),
    out: str = typer.Option("", "--out", help="The file to write the report to"),
    keep: bool = typer.Option(False, "--keep", help="Keep the working directories and the sessions"),
    label: str = typer.Option("", "--label", help="The name of this run"),
    run_dir: str = typer.Option("", "--run-dir", help="Where the working directories and the sessions live"),
    permission_mode: str = typer.Option("bypass", "--permission-mode", help="default|bypass"),
) -> None:
    """Run a suite of tasks and report what the agent did.

    Every task runs in its own working directory, with its own session. The
    sessions and the working directories live in a temporary directory, unless
    `--run-dir` or `--keep` says otherwise.
    """
    from coderagent.eval.report import Report, fingerprint, fingerprint_inputs
    from coderagent.eval.runner import run_suite
    from coderagent.eval.task import load_suite

    cwd = Path.cwd()
    config = read_config(config_spec, cwd)
    """The configuration of the user is read before the isolation, it holds the model."""
    if model_name:
        config.model.model_name = model_name
    tasks = [task for task in load_suite(suite) if _wanted(task, only, tag)]
    root = Path(run_dir) if run_dir else Path(tempfile.mkdtemp(prefix="coderagent-eval-"))
    home = root / "home"
    home.mkdir(parents=True, exist_ok=True)
    os.environ["MSWEA_CODER_HOME"] = str(home)
    """From here on, every user level path of the agent is inside the run."""
    store = SessionStore(root=home / "sessions")
    started = time.time()
    results = run_suite(
        tasks,
        config,
        root=root / "work",
        store=store,
        permission_mode=permission_mode,
        user_home=home,
    )
    report = Report(
        label=label,
        suite=str(suite),
        model=config.model.model_name,
        fingerprint=fingerprint(config, config.model.model_name, permission_mode, tasks),
        config=fingerprint_inputs(config, config.model.model_name, permission_mode, tasks),
        started_at=started,
        duration_seconds=time.time() - started,
        tasks=results,
    )
    typer.echo(report.to_json() if output_format == "json" else report.to_text())
    if out:
        Path(out).write_text(report.to_json(), encoding="utf-8")
        typer.echo(f"Wrote {out}")
    if not keep and not run_dir:
        shutil.rmtree(root, ignore_errors=True)


def _wanted(task, only: list[str], tag: list[str]) -> bool:
    """Whether a task is part of the run."""
    if only and task.id not in only:
        return False
    return not tag or bool(set(tag) & set(task.tags))


@app.command("eval-compare")
def eval_compare(
    after: Path = typer.Argument(..., help="The report of the run after the change"),
    against: Path = typer.Option(None, "--against", help="The report of the run before the change"),
    max_regressions: int = typer.Option(0, "--max-regressions", help="The regressions that are allowed"),
    max_drop: float = typer.Option(0.0, "--max-drop", help="The fall of the pass rate that is allowed"),
    same_config: bool = typer.Option(
        False, "--same-config", help="Say nothing when the two runs did not run the same configuration"
    ),
    output_format: str = typer.Option("text", "--format", help="text|json"),
    out: str = typer.Option("", "--out", help="The file to write the comparison to"),
) -> None:
    """Compare an eval report with the one before the change and say whether the agent got worse.

    Without `--against` the report is only checked against what its tasks were
    supposed to do. The exit code is the verdict: zero when the change is good,
    one when a task that used to pass does not pass any more.
    """
    import json

    from coderagent.eval.compare import check, compare, render, verdict

    new = json.loads(after.read_text(encoding="utf-8"))
    if against:
        old = json.loads(against.read_text(encoding="utf-8"))
        comparison = compare(old, new)
        if same_config and comparison.config_changed:
            """The numbers of two different configurations say nothing about the change."""
            typer.echo(render(comparison))
            typer.echo("the two runs ran a different configuration: the comparison says nothing")
            return
        problems = verdict(comparison, max_regressions, max_drop)
    else:
        comparison = compare({"tasks": []}, new)
        problems = check(new)
    if output_format == "json":
        payload = {
            "before": comparison.before_label,
            "after": comparison.after_label,
            "config_changed": comparison.config_changed,
            "before_pass_rate": comparison.before_pass_rate,
            "after_pass_rate": comparison.after_pass_rate,
            "drop": comparison.drop,
            "regressions": comparison.regressions,
            "improvements": comparison.improvements,
            "graded": comparison.graded,
            "unexpected": comparison.unexpected,
            "broken_guards": comparison.broken_guards,
            "ungraded": comparison.ungraded,
            "problems": problems,
        }
        typer.echo(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        typer.echo(render(comparison))
        for problem in problems:
            typer.echo(f"problem: {problem}")
    if out:
        Path(out).write_text(render(comparison), encoding="utf-8")
    if problems:
        raise typer.Exit(code=1)


@app.command()
def export(
    session: str = typer.Option("", "--session", help="The id of the session. The last one when empty."),
    output_format: str = typer.Option("json", "--format", help="json|otel"),
    out: str = typer.Option("", "--out", help="The file to write. The standard output when empty."),
    push: bool = typer.Option(False, "--push", help="Send the trace to the address of telemetry.otel_endpoint."),
    cwd: Path = typer.Option(Path("."), "--cwd", help="The directory of the session"),
) -> None:
    """Write the trace of a session to a file."""
    import json

    from coderagent.core.otel import OtlpExporter, build_trace
    from coderagent.core.telemetry import trace

    store = SessionStore()
    session_id = session
    if not session_id:
        sessions = store.list(cwd)
        if not sessions:
            typer.echo("No sessions yet.")
            return
        session_id = sessions[0].id
    events = store.events(session_id)
    if output_format == "json":
        data = trace(events, store.rebuild(session_id))
    elif output_format == "otel":
        data = build_trace(events, store.rebuild(session_id))
    else:
        typer.echo(f"Unknown format '{output_format}'. Use json or otel.")
        return
    if push:
        endpoint = read_config([], cwd).telemetry.otel_endpoint
        if not endpoint:
            typer.echo("No telemetry.otel_endpoint is configured, so there is nowhere to push the trace.")
            raise typer.Exit(code=1)
        if not OtlpExporter(endpoint).export(data):
            typer.echo(f"The trace did not reach {endpoint}.")
            raise typer.Exit(code=1)
        typer.echo(f"Pushed the trace to {endpoint}.")
    text = json.dumps(data, ensure_ascii=False, indent=2)
    if out:
        Path(out).write_text(text, encoding="utf-8")
        typer.echo(f"Wrote {out}")
        return
    typer.echo(text)
