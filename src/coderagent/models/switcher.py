"""The provider that cc-switch has selected.

cc-switch switches the relay of a client: it writes what it has selected
into the files of Claude Code (`~/.claude/settings.json`) and of Codex
(`~/.codex/config.toml`). The coding agent reads the same files, so the
relay is configured in one place.

The values of cc-switch are the last resort: the shell of the user, the
file of the user (`~/.coderagent/.env`) and the configuration of the user
(`~/.coderagent/config.yaml`) all win over them.
"""

import json
import os
from pathlib import Path

CLAUDE_SETTINGS = Path("~/.claude/settings.json")
CODEX_CONFIG = Path("~/.codex/config.toml")
"""The files cc-switch writes."""


def _json(path: Path) -> dict:
    """A JSON file of another program: a file that is not there is no entry."""
    try:
        return json.loads(path.expanduser().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _toml(path: Path) -> dict:
    """A TOML file of another program: a file that is not there is no entry."""
    try:
        import tomllib
    except ModuleNotFoundError:  # python 3.10
        try:
            import tomli as tomllib
        except ModuleNotFoundError:
            return {}
            """A python without a TOML parser reads nothing."""
    try:
        return tomllib.loads(path.expanduser().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def claude() -> dict[str, str]:
    """What cc-switch wrote for Claude Code: the endpoint and the key."""
    env = _json(CLAUDE_SETTINGS).get("env") or {}
    if not isinstance(env, dict):
        return {}
    return {
        "ANTHROPIC_BASE_URL": str(env.get("ANTHROPIC_BASE_URL") or ""),
        "ANTHROPIC_API_KEY": str(env.get("ANTHROPIC_AUTH_TOKEN") or env.get("ANTHROPIC_API_KEY") or ""),
    }


def codex() -> dict[str, str]:
    """What cc-switch wrote for Codex: the endpoint and the key."""
    config = _toml(CODEX_CONFIG)
    providers = config.get("model_providers") or {}
    provider = providers.get(str(config.get("model_provider") or "")) or {}
    if not isinstance(provider, dict):
        return {}
    return {
        "OPENAI_API_BASE": str(provider.get("base_url") or ""),
        "OPENAI_API_KEY": str(provider.get("experimental_bearer_token") or ""),
    }


def entries() -> dict[str, str]:
    """The values of cc-switch, in the names the coding agent knows."""
    return {name: value for name, value in {**claude(), **codex()}.items() if value}


def apply() -> None:
    """Put the values of cc-switch into the environment.

    The ones that are already there win: the shell of the user comes
    first, then the file of the user, and only then cc-switch.
    """
    for name, value in entries().items():
        os.environ.setdefault(name, value)
