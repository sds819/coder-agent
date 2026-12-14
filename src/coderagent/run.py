"""Assembly of the coding agent: config -> model -> environment -> session -> loop."""

import logging
import os
import time
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

from models_access import verbosity
from models_access.gateway import ModelGateway
from models_access.protocols import ModelBackend

from coderagent.config.schema import Config, ContextConfig
from coderagent.config.writer import write_user_capability
from coderagent.core import os_sandbox, shell_env
from coderagent.core.budget import context_window_for
from coderagent.core.checkpoint import CheckpointStore, create_file_checkpoint
from coderagent.core.context import ContextEngine
from coderagent.core.events import Event, EventBus, EventType
from coderagent.core.loop import AgentLoop, TurnResult
from coderagent.core.os_sandbox import Confinement
from coderagent.core.otel import OtlpExporter
from coderagent.core.sandbox import build_environment
from coderagent.core.session import SessionStore
from coderagent.core.subagent import SubAgentRunner, load_subagents, subagent_index
from coderagent.core.telemetry import collect
from coderagent.environments import is_local
from coderagent.extensions.hooks import HookRunner
from coderagent.extensions.plugins import load as load_plugins
from coderagent.extensions.reflect import (
    PENDING_HEADER,
    PROJECT_HEADER,
    MemoryWrite,
    Reflection,
    append_facts,
    append_user_preferences,
    known_memory,
    parse_reflection,
    pending_path,
    project_memory_path,
    reflect_prompt,
    user_memory_path,
)
from coderagent.models.router import ModelRouter
from coderagent.models.settings import backend_of
from coderagent.paths import config_home
from coderagent.skills import load_skills, skill_index
from coderagent.tools.base import ToolContext
from coderagent.tools.builtin import build_registry
from coderagent.tools.builtin.skill import SkillTool
from coderagent.tools.builtin.task import TaskTool
from coderagent.tools.executor import ToolExecutor
from coderagent.tools.mcp import MCPManager
from coderagent.tools.permissions import HeadlessApprover, PermissionPolicy, Rule
from coderagent.tools.registry import estimate_tokens
from coderagent.tools.rules import load_rules
from coderagent.ui.commands import register as register_command

logger = logging.getLogger("coderagent.run")


def remember_capability(model: str, modality: str, supported: bool) -> None:
    """Write what a model takes into the user level configuration file.

    The file of the user is the only place where it is kept: a project does not
    say what the model of the user takes. A file that cannot be written is not
    a failure of the turn: the answer is in the session anyway.
    """
    try:
        write_user_capability(model, modality, supported)
    except OSError:
        logger.warning("The capability of the model was not written", exc_info=True)


def build_model(config: Config, model_name: str = "") -> ModelBackend:
    return backend_of(config.model, model_name or config.model.model_name)


def build_policy(config: Config, cwd: Path, permission_mode: str | None = None) -> PermissionPolicy:
    """Built-in rules, then the project and user rule files."""
    fields = ("tool", "pattern", "decision", "reason")
    rules = [Rule(**{k: v for k, v in rule.items() if k in fields}) for rule in config.permissions.rules]
    rules += load_rules(cwd)
    return PermissionPolicy(
        permission_mode or config.permissions.mode,
        rules,
        cwd=cwd,
        include_dirs=config.permissions.include_dirs,
        bounded=config.sandbox.type == "local",
        network=config.permissions.network,
        sandbox_mode=config.sandbox.mode,
        deny_paths=config.permissions.deny_paths,
    )


def _context_config(config: Config, model_name: str) -> ContextConfig:
    """The context window follows the model, unless the configuration sets it."""
    if "context_window" in config.context.model_fields_set:
        return config.context
    return config.context.model_copy(update={"context_window": context_window_for(model_name)})


def purpose_gateway(config: Config, gateway: ModelGateway, purpose: str) -> ModelGateway:
    """The gateway of a purpose. The main one when the purpose is not routed."""
    name = ModelRouter(config.model, gateway).resolve(purpose)
    if not name or name == config.model.model_name:
        return gateway
    return ModelGateway(build_model(config, name))


def schema_budget(config: Config, context_window: int) -> int:
    """The tokens the schemas of the tools may take.

    A tenth of the context window, and never less than the built-in tools need,
    so that a small window does not take a tool away from the agent. The tools
    that go over the budget are dropped, the last useful ones first.
    """
    if config.tools.schema_budget_tokens:
        return config.tools.schema_budget_tokens
    return max(context_window // 10, estimate_tokens(build_registry().schemas()))


def _exporter(config: Config) -> OtlpExporter | None:
    """Where the trace of the session goes. Nothing when the user did not say."""
    if not config.telemetry.otel_endpoint:
        return None
    return OtlpExporter(
        config.telemetry.otel_endpoint,
        config.telemetry.otel_headers,
        config.telemetry.otel_timeout,
    )


def _confinement(config: Config, environment: Any, cwd: Path) -> Confinement | None:
    """The boundary of the operating system around the commands of the agent.

    A container is its own boundary, so the mode only reaches the commands
    that run on the machine of the user.
    """
    if not is_local(environment):
        return None
    return os_sandbox.build(config.sandbox.mode, cwd, config.permissions.include_dirs, config.permissions.network)


def build_store(config: Config) -> SessionStore:
    """The store of the sessions, with the history policy of the configuration."""
    store = SessionStore(
        persist=config.history.persistence != "save-none",
        max_bytes=config.history.max_bytes,
        checkpoints=CheckpointStore(keep=config.checkpoint.keep),
    )
    """The checkpoints of a session go with it when it is deleted."""
    return store


def build_loop(
    config: Config,
    cwd: Path,
    *,
    model: ModelBackend | None = None,
    store: SessionStore | None = None,
    session=None,
    permission_mode: str | None = None,
    bus: EventBus | None = None,
    approver=None,
    user_home: Path | None = None,
    output_schema: dict | None = None,
    enforce_ceilings: bool = False,
    remember: Callable[[str, str, bool], None] | None = None,
    environment=None,
) -> AgentLoop:
    config = config.model_copy(deep=True)
    """The loop works on its own copy of the configuration.

    The hooks of the plugins are registered in it, and a configuration that is
    shared would run every hook twice.
    """
    store = store or build_store(config)
    session = session or store.create(cwd)
    user_home = user_home or config_home()
    """The root of the user level data: the agents, the skills, the plugins, the memory."""
    policy = build_policy(config, cwd, permission_mode)
    session.permission_mode = policy.mode.value
    bus = bus or EventBus()
    registry = build_registry(config.tools.enabled, config.tools.disabled)
    mcp = MCPManager(config.mcp, bus)
    for tool in mcp.start():
        registry.register(tool)
    extensions, plugins = load_plugins(cwd, user_home)
    for tool in extensions.tools.all():
        registry.register(tool)
    for command in extensions.commands:
        register_command(command)
    for event, matchers in extensions.hooks.events.items():
        config.hooks.events.setdefault(event, []).extend(matchers)
    backend = model if model is not None else build_model(config)
    gateway = ModelGateway(backend)
    router = ModelRouter(config.model, gateway)
    if model is not None:
        """An injected model is the main model, whatever the configuration says."""
        router.main_model = model.get_template_vars().get("model_name", config.model.model_name)
    specs = load_subagents(cwd, user_home)
    skills = load_skills(cwd, user_home)
    environment = environment or build_environment(config.sandbox, cwd)
    """The environment of the commands. One that is given is used as it is."""
    if is_local(environment):
        """The commands of the agent do not see the keys of the user, unless he says so."""
        environment.env_override = shell_env.build(
            config.shell_environment.inherit,
            config.shell_environment.exclude,
            config.shell_environment.include,
            config.shell_environment.set,
            os.environ,
        )
    system_prompt = config.agent.system_prompt
    name = gateway.get_template_vars().get("model_name", "")
    if name:
        """The agent knows which model it is: the user asks it now and then,
        and the answer is one line instead of a hunt through the configuration."""
        system_prompt = f"{system_prompt}\n\nYou are the model {name}."
    if config.model.verbosity:
        """How much the model says. It is an instruction, not a parameter of the provider."""
        system_prompt = f"{system_prompt}\n\n{verbosity.note(config.model.verbosity)}"
    if skill_index(skills):
        system_prompt = f"{system_prompt}\n\n{skill_index(skills)}"
    if subagent_index(specs):
        system_prompt = f"{system_prompt}\n\n{subagent_index(specs)}"
    context_config = _context_config(config, gateway.get_template_vars().get("model_name", config.model.model_name))
    """The window follows the model that is called: the configuration the file
    names is a model of the layer, and the layer knows how big its window is."""
    budget = schema_budget(config, context_config.context_window)
    context = ContextEngine(
        session,
        store,
        bus,
        context_config,
        gateway,
        system_prompt=system_prompt,
        memory_config=config.memory,
        cwd=cwd,
        user_home=user_home,
        summary_model=ModelGateway(build_model(config, config.context.summarize_model))
        if config.context.summarize_model
        else purpose_gateway(config, gateway, "summarize"),
        policy=policy,
    )
    ctx = ToolContext(
        cwd=cwd,
        session=session,
        bus=bus,
        policy=policy,
        config=config.tools,
        env=environment,
        sandbox=_confinement(config, environment, cwd),
    )
    holder: dict[str, AgentLoop] = {}
    """The loop of this session. The tools have to follow it."""

    def tool_context() -> ToolContext:
        """The tool context of the session the loop is in.

        The loop may go to another session (`/resume`, `/fork`, a conversation
        that goes aside), and then the tools have to follow it: their results
        belong to the log of the session that is running.
        """
        return replace(ctx, session=holder["loop"].session)

    checkpoints = CheckpointStore(keep=config.checkpoint.keep)
    hooks = HookRunner(config.hooks, cwd) if config.hooks.events else None

    def before_write(tool: str, params: dict) -> None:
        """Snapshot the file before a write tool changes it."""
        path = params.get("path")
        if path and config.checkpoint.enabled:
            loop = holder["loop"]
            create_file_checkpoint(
                checkpoints,
                loop.session.id,
                loop.session.turn_count,
                cwd,
                str(path),
                len(loop.context.history.messages),
            )

    runner = SubAgentRunner(
        gateway,
        registry,
        policy,
        tool_context,
        approver=approver or HeadlessApprover(allow=False),
        gateway_for=lambda purpose: purpose_gateway(config, gateway, purpose),
        bus=bus,
        session_id=lambda: holder["loop"].session.id,
        hooks=hooks,
        before_write=before_write,
        store=store,
        on_path=lambda path: holder["loop"].context.note_path(path),
        schema_budget=budget,
        max_turns=config.agent.subagent_max_turns,
        max_parallel=config.agent.subagent_max_parallel,
        context_config=context_config,
        memory_config=config.memory,
        user_home=user_home,
    )
    if "task" in config.tools.enabled and "task" not in config.tools.disabled:
        registry.register(TaskTool(runner, specs))
    if "skill" in config.tools.enabled and "skill" not in config.tools.disabled:
        registry.register(SkillTool(skills))

    executor = ToolExecutor(
        registry,
        policy,
        tool_context,
        approver or HeadlessApprover(allow=False),
        on_path=lambda path: holder["loop"].context.note_path(path),
        before_write=before_write,
        hooks=hooks,
        store=store,
    )
    loop = AgentLoop(
        gateway,
        executor,
        session,
        store,
        bus,
        context=context,
        tools=registry.schemas(budget),
        schema_budget=budget,
        system_prompt=system_prompt,
        max_turns=config.agent.max_turns,
        cost_limit=config.agent.cost_limit,
        token_limit=config.agent.token_limit,
        checkpoints=checkpoints,
        hooks=hooks,
        mcp=mcp,
        subagents=specs,
        router=router,
        plugins=plugins,
        sandbox=environment,
        verify=config.verify,
        exporter=_exporter(config),
        output_schema=output_schema,
        enforce_ceilings=enforce_ceilings,
        capabilities=config.model.capabilities,
        remember=remember,
    )
    holder["loop"] = loop
    ctx.cancel = lambda: bool(loop.cancel and loop.cancel())
    """A tool that runs long asks the loop whether the turn is still going on."""
    return loop


def settle_session(
    loop: AgentLoop, config: Config, cwd: Path, confirm=None, user_home: Path | None = None, gateway=None
) -> Reflection:
    """Ask the model what is worth remembering and write it down.

    The facts about the project are written right away. The preferences of the
    user are only written when `confirm` says so, otherwise they wait.

    The call of the model is a call like any other: it lands in the event log and
    its cost is part of the cost of the session.
    """
    messages = loop.context.history.messages
    if not messages:
        return Reflection()
    gateway = gateway or purpose_gateway(config, loop.model, "reflect")
    before = gateway.total_cost
    message: dict = {}
    try:
        message = gateway.query(
            [{"role": "user", "content": reflect_prompt(messages, known=known_memory(cwd, config.memory))}]
        )
    finally:
        """The provider may take the money before it fails: the cost is in the log either way."""
        cost = gateway.total_cost - before
        if gateway is not loop.model:
            """The reflection ran on its own model, so its cost is booked on the main one."""
            loop.model.total_cost += cost
        _record_reflection(loop, gateway, cost, message, parse_reflection(message.get("content", "")))
    reflection = parse_reflection(message.get("content", ""))
    _warn(append_facts(project_memory_path(cwd, config.memory), reflection.project_facts, PROJECT_HEADER))
    if reflection.user_preferences:
        if confirm is not None and confirm(reflection.user_preferences):
            _warn(append_user_preferences(user_memory_path(config.memory, user_home), reflection.user_preferences))
        else:
            _warn(append_facts(pending_path(cwd), reflection.user_preferences, PENDING_HEADER))
    return reflection


def _warn(write: MemoryWrite) -> None:
    """Say it when nothing was written, so that a full file is not a silent loss."""
    if write.warning:
        logger.warning("The memory was not written: %s", write.warning)


def _record_reflection(
    loop: AgentLoop, gateway: ModelGateway, cost: float, message: dict, reflection: Reflection
) -> None:
    """Put the reflection in the event log, so that the money it cost is in the trace."""
    extra = message.get("extra") or {}
    event = Event(
        type=EventType.REFLECTION,
        session_id=loop.session.id,
        timestamp=time.time(),
        payload={
            "cost": cost,
            "priced": gateway.priced,
            "purpose": "reflect",
            "model": getattr(gateway.backend, "model_name", ""),
            "tokens_in": int(extra.get("tokens_in") or 0),
            "tokens_out": int(extra.get("tokens_out") or 0),
            "project_facts": reflection.project_facts,
            "user_preferences": reflection.user_preferences,
        },
    )
    loop.bus.publish(event)
    loop.store.append(loop.session.id, event)
    loop.session.total_cost += cost
    """The reflection is not part of a turn, so its cost is added to the session directly."""


def settle(loop: AgentLoop, config: Config, cwd: Path) -> Reflection:
    """Settle the session in the memory. A failure here must not break the run."""
    if not config.memory.enabled:
        return Reflection()
    try:
        return settle_session(loop, config, cwd)
    except Exception:
        logger.warning("The reflection of the session failed", exc_info=True)
        return Reflection()


_settle = settle
"""The wrapper under another name: `run_turn` has a parameter called `settle`."""


def run_turn(
    task: str,
    config: Config,
    *,
    cwd: Path,
    model: ModelBackend | None = None,
    store: SessionStore | None = None,
    session=None,
    permission_mode: str | None = None,
    output_schema: dict | None = None,
    remember: Callable[[str, str, bool], None] | None = None,
    settle: bool = True,
) -> TurnResult:
    """Run one turn and return what it did.

    The session is settled in the memory when the turn is over. A program that
    calls the agent says `settle=False` when it does not want the extra call
    of the model that the reflection is.
    """
    loop = build_loop(
        config,
        cwd,
        model=model,
        store=store,
        session=session,
        permission_mode=permission_mode,
        output_schema=output_schema,
        remember=remember,
    )
    try:
        result = loop.run_turn(task)
        """A session that ends is settled in the memory, the same way as in the interface."""
        if settle and result.stop_reason not in ("error", "cost_exceeded"):
            """A turn that failed or ran out of budget has nothing to remember, and no money to do it."""
            _settle(loop, config, cwd)
        result.session_cost = collect(loop.store.events(loop.session.id)).total_cost or loop.session.total_cost
        """What the whole session cost, read from the event log.

        A session whose history is not written to the disk has no log to read:
        the cost of the session is then the cost of its turns.
        """
        return result
    finally:
        loop.close()
        """The servers of the tools go with the loop: a program that calls this does not keep them."""
