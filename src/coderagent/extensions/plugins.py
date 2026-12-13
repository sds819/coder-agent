"""Plugins: third party extensions of the agent.

A plugin is a directory with a `plugin.py` in it:

    .coderagent/plugins/hello/
    └── plugin.py

    def register(registry):
        registry.tools.register(HelloTool())
        registry.commands.append(Command(name="hello", description="Say hi", handler=hello))

A plugin runs in the process of the agent, without a sandbox, so it is only
loaded when the user has trusted it. The trust list lives in
`~/.coderagent/trusted-plugins.json` and is changed with `/plugins trust`.

The trust is given to the code and not to its name: the list holds the path
of the plugin and a digest of its source, so a plugin of a project cannot
take the place of a plugin the user has trusted.
"""

import ast
import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from coderagent.config.schema import HookConfig
from coderagent.paths import config_home
from coderagent.tools.registry import ToolRegistry
from coderagent.ui.commands import Command

PLUGINS_DIR = "plugins"
"""The directory of the plugins. In the project it is under `.coderagent`."""
PLUGIN_FILE = "plugin.py"
ENTRY_POINT_GROUP = "coderagent.plugins"
TRUST_FILE = "trusted-plugins.json"
TRUSTED = "trusted"
DENIED = "denied"


@dataclass
class ExtensionRegistry:
    """What a plugin may add to the agent."""

    tools: ToolRegistry = field(default_factory=ToolRegistry)
    commands: list[Command] = field(default_factory=list)
    hooks: HookConfig = field(default_factory=HookConfig)
    model_backends: dict[str, Any] = field(default_factory=dict)


@dataclass
class Plugin:
    """A plugin that was found on the disk.

    The code of the plugin is not loaded until `resolve()` is called: listing the
    plugins must not run the code of a plugin the user has not trusted yet.
    """

    name: str
    resolve: Callable[[], Callable[[ExtensionRegistry], None] | None]
    path: Path | None = None
    source: str = "directory"
    digest: str = ""
    """The digest of the source of the plugin: sha256 of the file it lives in."""

    @property
    def key(self) -> str:
        """What tells two plugins apart: the place the code lives."""
        return str(self.path.resolve()) if self.path else f"{self.source}:{self.name}"


def discover(cwd: Path, user_home: Path | None = None) -> list[Plugin]:
    """The plugins of the project and of the user, plus the installed ones."""
    plugins = []
    for directory in _directories(cwd, user_home):
        for path in sorted(directory.glob(f"*/{PLUGIN_FILE}")):
            plugin = _from_file(path)
            if plugin is not None:
                plugins.append(plugin)
    plugins += _from_entry_points()
    return plugins


def load(
    cwd: Path, user_home: Path | None = None, registry: ExtensionRegistry | None = None, confirm=None
) -> tuple[ExtensionRegistry, list[Plugin]]:
    """Load the trusted plugins.

    A plugin that the user has not answered for yet is only loaded when the
    confirmation says yes, and the answer is remembered. Without a confirmation
    the untrusted plugins are left alone.
    """
    registry = registry if registry is not None else ExtensionRegistry()
    loaded = []
    for plugin in discover(cwd, user_home):
        decision = trust_decision(plugin, user_home)
        if decision == DENIED:
            continue
        if decision != TRUSTED:
            if confirm is None or not confirm(plugin):
                if confirm is not None:
                    remember(plugin, DENIED, user_home)
                continue
            remember(plugin, TRUSTED, user_home)
        register = plugin.resolve()
        if register is None:
            continue
        register(registry)
        loaded.append(plugin)
    return registry, loaded


def trust_path(user_home: Path | None = None) -> Path:
    home = Path(user_home) if user_home else config_home()
    return home / TRUST_FILE


def trust_decisions(user_home: Path | None = None) -> dict[str, Any]:
    """The trust list as it is on the disk.

    The old list held the name of a plugin and its answer; the new one holds
    the place of the code and a digest of it.
    """
    path = trust_path(user_home)
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def trust_decision(plugin: Plugin, user_home: Path | None = None) -> str:
    """What the user answered for this plugin: `trusted`, `denied` or nothing.

    A record without a digest is one of the old ones: it names a plugin and
    not its code, so it cannot be trusted. The user is asked again.
    """
    records = trust_decisions(user_home)
    record = records.get(plugin.key)
    if isinstance(record, dict):
        if record.get("sha256") != plugin.digest:
            """The code of the plugin is not the code the user trusted."""
            return ""
        return str(record.get("decision", ""))
    if records.get(plugin.name) == DENIED:
        """A refusal is a refusal, whatever the record looks like."""
        return DENIED
    return ""


def remember(plugin: Plugin, decision: str, user_home: Path | None = None) -> Path:
    """Write the answer of the user into the trust list."""
    path = trust_path(user_home)
    path.parent.mkdir(parents=True, exist_ok=True)
    records = trust_decisions(user_home)
    records.pop(plugin.name, None)
    """The old record of the name is not needed any more."""
    records[plugin.key] = {"decision": decision, "sha256": plugin.digest}
    path.write_text(json.dumps(records, indent=2, sort_keys=True), encoding="utf-8")
    return path


def _directories(cwd: Path, user_home: Path | None) -> list[Path]:
    home = Path(user_home) if user_home else config_home()
    directories = [home / PLUGINS_DIR, Path(cwd) / ".coderagent" / PLUGINS_DIR]
    return [directory for directory in directories if directory.is_dir()]


def _from_file(path: Path) -> Plugin | None:
    """Find one `plugin.py`. Returns None when it has nothing to register.

    The file is only read here: whether it has a `register` is decided by
    looking at the source, the code itself runs when the plugin is resolved.
    """
    try:
        data = path.read_bytes()
    except OSError:
        return None
    source = data.decode("utf-8")
    if not _has_register(source):
        return None
    digest = hashlib.sha256(data).hexdigest()
    return Plugin(name=path.parent.name, resolve=lambda: _register_of(path), path=path, digest=digest)


def _has_register(source: str) -> bool:
    """Whether the source has a `register` function or a class with one."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return False
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "register":
            return True
        if isinstance(node, ast.ClassDef) and any(
            isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name == "register" for item in node.body
        ):
            return True
    return False


def _register_of(path: Path) -> Callable[[ExtensionRegistry], None] | None:
    """Run the plugin file and return the function that registers it."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(f"coderagent_plugin_{path.parent.name}", path)
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    register = getattr(module, "register", None)
    if register is None:
        plugin = getattr(module, "plugin", None)
        register = getattr(plugin, "register", None)
    return register if callable(register) else None


def _from_entry_points() -> list[Plugin]:
    from importlib.metadata import entry_points

    plugins = []
    for entry in entry_points(group=ENTRY_POINT_GROUP):
        plugins.append(
            Plugin(
                name=entry.name,
                resolve=lambda entry=entry: _entry_register(entry),
                source="entry-point",
                digest=_entry_digest(entry),
            )
        )
    return plugins


def _entry_digest(entry) -> str:
    """The digest of the file of an installed plugin.

    The code of the plugin is not loaded here: the module is only looked up.
    """
    import importlib.util

    module = entry.value.partition(":")[0]
    try:
        spec = importlib.util.find_spec(module)
    except (ImportError, ValueError):
        return ""
    origin = Path(spec.origin) if spec and spec.origin else None
    if origin is None or not origin.is_file():
        return ""
    return hashlib.sha256(origin.read_bytes()).hexdigest()


def _entry_register(entry) -> Callable[[ExtensionRegistry], None] | None:
    """Load the installed distribution and return the function that registers it."""
    loaded = entry.load()
    register = getattr(loaded, "register", loaded)
    return register if callable(register) else None


__all__ = [
    "ENTRY_POINT_GROUP",
    "PLUGINS_DIR",
    "PLUGIN_FILE",
    "ExtensionRegistry",
    "Plugin",
    "discover",
    "load",
    "remember",
    "trust_decision",
    "trust_decisions",
    "trust_path",
]
