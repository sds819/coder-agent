"""The entry point into the agent from another program."""

import sys
import threading
import time

import pytest

from coderagent.config.schema import Config
from coderagent.run import build_loop, run_turn
from coderagent.testing.scripted_model import ScriptedModel

SERVER = """
from mcp.server.mcpserver import MCPServer

server = MCPServer("echo")


@server.tool()
def echo(text: str) -> str:
    "Echo the text back."
    return f"echo: {text}"


server.run()
"""


def test_the_cost_of_a_session_that_is_not_saved_is_still_known(tmp_path):
    """A session whose history is not written to the disk has no log to read.

    The cost of the session is the money the user spent: it must not be lost
    with the log.
    """
    config = Config(history={"persistence": "save-none"}, memory={"enabled": False})
    result = run_turn(
        "what does this do?",
        config,
        cwd=tmp_path,
        model=ScriptedModel([{"role": "assistant", "content": "the answer", "extra": {"cost": 0.5}}]),
    )
    assert result.session_cost == 0.5


def test_the_cost_of_a_session_that_is_saved_is_read_from_the_log(tmp_path):
    """The log is the truth of a session that is written to the disk."""
    config = Config(memory={"enabled": False})
    result = run_turn(
        "what does this do?",
        config,
        cwd=tmp_path,
        model=ScriptedModel([{"role": "assistant", "content": "the answer", "extra": {"cost": 0.5}}]),
    )
    assert result.session_cost == 0.5


def test_the_agent_does_not_change_the_configuration_of_the_caller(tmp_path):
    """The hooks of a plugin are registered in the loop, not in the configuration of the caller.

    A configuration that is shared would run every hook of every plugin twice.
    """
    home = tmp_path / "home"
    home.mkdir()
    plugin = tmp_path / ".coderagent" / "plugins" / "hello"
    plugin.mkdir(parents=True)
    (plugin / "plugin.py").write_text(
        "def register(registry):\n"
        "    registry.hooks.events.setdefault('PreToolUse', []).append('echo hi')\n",
        encoding="utf-8",
    )
    (home / "trusted-plugins.json").write_text('{"hello": "trusted"}', encoding="utf-8")
    config = Config()
    build_loop(config, tmp_path, model=ScriptedModel([]), user_home=home)
    assert config.hooks.events.get("PreToolUse") in (None, [])


def test_the_servers_of_the_tools_go_with_the_turn(tmp_path):
    """A program that calls the agent does not keep the servers of the tools alive."""
    pytest.importorskip("mcp")
    server = tmp_path / "server.py"
    server.write_text(SERVER, encoding="utf-8")
    config = Config(
        memory={"enabled": False},
        mcp={"servers": [{"name": "echo", "command": f'"{sys.executable}" "{server}"'}]},
    )
    run_turn(
        "what does this do?",
        config,
        cwd=tmp_path,
        model=ScriptedModel([{"role": "assistant", "content": "the answer"}]),
    )
    deadline = time.time() + 30
    while time.time() < deadline and _mcp_threads():
        time.sleep(0.1)
    assert _mcp_threads() == []


def _mcp_threads() -> list[str]:
    """The threads of the servers of the tools that are still alive."""
    return [thread.name for thread in threading.enumerate() if thread.name.startswith("mcp-")]
