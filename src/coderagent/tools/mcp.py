"""MCP: the tools of an MCP server, used like the built-in ones.

The MCP SDK is asynchronous, the agent is not. Every server therefore gets a
thread with its own event loop; the tools call into it and wait for the answer.
"""

import asyncio
import json
import logging
import os
import shlex
import threading
from contextlib import AsyncExitStack
from typing import Any
from urllib.parse import urlparse

from coderagent.config.schema import MCPServerConfig
from coderagent.core.events import EventBus
from coderagent.tools.base import ToolContext, ToolResult

logger = logging.getLogger("coderagent.mcp")

TIMEOUT = 30.0
"""Seconds for a normal request of a server on an address."""

READ_TIMEOUT = 300.0
"""Seconds for a stream that stays open. The defaults of the MCP SDK."""

LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")
"""The addresses that are on this machine."""


def tool_name(server: str, tool: str) -> str:
    """The name a tool of a server gets: `mcp__<server>__<tool>`."""
    return f"mcp__{server}__{tool}"


def unique_tools(tools: list["MCPTool"]) -> list["MCPTool"]:
    """The tools whose names are free.

    Two servers may name their tools so that the names of the agent collide: the
    server `a` with the tool `b__c` is called `mcp__a__b__c`, and so is the
    server `a__b` with the tool `c`. The first tool keeps the name and the
    other one is dropped, so that no server takes the name of another one.
    """
    owners: dict[str, str] = {}
    kept: list[MCPTool] = []
    for tool in tools:
        server = tool.client.config.name
        owner = owners.get(tool.name)
        if owner is not None:
            logger.error(
                "The tool '%s' of the server '%s' has the same name as the tool of the server '%s'. "
                "Only the first one is used.",
                tool.name,
                server,
                owner,
            )
            continue
        owners[tool.name] = server
        kept.append(tool)
    return kept


class MCPTool:
    """A tool of an MCP server, seen from the agent."""

    def __init__(
        self, client: "MCPClient", name: str, remote: str, description: str, parameters: dict[str, Any]
    ) -> None:
        self.client = client
        self.name = name
        self.remote = remote
        """The name the server knows the tool by."""
        self.description = description
        self.parameters = parameters

    def run(self, params: dict[str, Any], ctx: ToolContext) -> ToolResult:
        return self.client.call(self.remote, params)


class MCPClient:
    """One MCP server: the connection, its tools and the calls to them."""

    def __init__(self, config: MCPServerConfig, bus: EventBus | None = None, timeout: int = 30) -> None:
        self.config = config
        self.bus = bus
        self.timeout = timeout
        self.startup_timeout = config.startup_timeout or timeout
        """The seconds the server may take to start. The timeout of the section when it has none."""
        self.tool_timeout = config.tool_timeout or timeout
        """The seconds one call may take. The timeout of the section when it has none."""
        self._error = ""
        """Why the server is not available, when it is not."""
        self._session = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._stop = threading.Event()
        self._tools: list[MCPTool] = []
        self._lock = None if config.supports_parallel_tool_calls else threading.Lock()
        """The lock of a server that takes one call at a time."""

    @property
    def tools(self) -> list[MCPTool]:
        return self._tools

    @property
    def error(self) -> str:
        """Why the server is not available, when it is not."""
        return self._error

    def start(self) -> list[MCPTool]:
        """Connect to the server and return its tools. Never raises."""
        self._thread = threading.Thread(target=self._run, daemon=True, name=f"mcp-{self.config.name}")
        self._thread.start()
        self._ready.wait(self.startup_timeout)
        if self._error:
            logger.warning("MCP server '%s' is not available: %s", self.config.name, self._error)
        return self._tools

    def stop(self) -> None:
        """Close the connection to the server."""
        self._stop.set()
        if self._loop is None:
            return
        try:
            self._loop.call_soon_threadsafe(self._loop.stop)
        except RuntimeError:
            pass

    def call(self, name: str, arguments: dict) -> ToolResult:
        """Call a tool of the server and turn its answer into a tool result.

        A broken connection is tried once more with a new one.
        """
        if self._lock is None:
            return self._call_once(name, arguments)
        with self._lock:
            """The server takes one call at a time, so the calls wait for each other."""
            return self._call_once(name, arguments)

    def _call_once(self, name: str, arguments: dict) -> ToolResult:
        if self._session is None:
            return ToolResult(content=f"Error: the MCP server '{self.config.name}' is not connected.", is_error=True)
        try:
            result = self._call_remote(name, arguments)
        except Exception as e:
            logger.warning("The MCP server '%s' broke: %s", self.config.name, e)
            self._restart()
            try:
                result = self._call_remote(name, arguments)
            except Exception as retry_error:
                return ToolResult(
                    content=f"Error: the MCP tool '{name}' failed: {type(retry_error).__name__}: {retry_error}",
                    is_error=True,
                )
        return ToolResult(content=_content_text(result), is_error=bool(getattr(result, "isError", False)))

    def _call_remote(self, name: str, arguments: dict):
        return asyncio.run_coroutine_threadsafe(self._call(name, arguments), self._loop).result(self.tool_timeout)

    def _restart(self) -> None:
        """Start over with a new connection."""
        self.stop()
        if self._thread is not None:
            self._thread.join(timeout=self.startup_timeout)
        self._thread = None
        self._session = None
        self._tools = []
        self._error = ""
        self._stop = threading.Event()
        self._ready = threading.Event()
        self.start()

    async def _call(self, name: str, arguments: dict):
        return await self._session.call_tool(name, arguments)

    def _run(self) -> None:
        try:
            asyncio.run(self._main())
        except Exception as e:
            self._error = _describe(e)
            logger.warning("MCP server '%s' failed: %s", self.config.name, self._error)
        finally:
            self._ready.set()

    async def _main(self) -> None:
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        self._loop = asyncio.get_running_loop()
        if self.config.url and self.config.command:
            raise ValueError("the MCP server has both a command and a url")
        async with AsyncExitStack() as stack:
            if self.config.url:
                read, write = await self._http_streams(stack)
            else:
                command, args = _split_command(self.config.command)
                params = StdioServerParameters(command=command, args=args, env=self.config.env or None)
                read, write = await stack.enter_async_context(stdio_client(params))
            self._session = await stack.enter_async_context(ClientSession(read, write))
            await self._session.initialize()
            self._tools = self._make_tools(await self._session.list_tools())
            self._ready.set()
            while not self._stop.is_set():
                await asyncio.sleep(0.05)

    async def _http_streams(self, stack: AsyncExitStack):
        """The streams of a server that listens on an address."""
        from mcp.client.streamable_http import streamable_http_client

        client = await stack.enter_async_context(self._http_client())
        streams = await stack.enter_async_context(streamable_http_client(self.config.url, http_client=client))
        return streams[0], streams[1]

    def _http_client(self):
        """The http client of the server.

        A server on this machine is not asked through the proxy of the system:
        that proxy is there for the other hosts.
        """
        import httpx2

        return httpx2.AsyncClient(
            headers=self.config.headers or None,
            timeout=httpx2.Timeout(TIMEOUT, read=READ_TIMEOUT),
            trust_env=not _is_local(self.config.url),
        )

    def _make_tools(self, listed) -> list[MCPTool]:
        tools = []
        for tool in listed.tools:
            if not _wanted(self.config, tool.name):
                """The user hides some tools of this server. The model does not see them."""
                continue
            schema = getattr(tool, "input_schema", None) or getattr(tool, "inputSchema", None)
            schema = schema or {"type": "object", "properties": {}}
            tools.append(
                MCPTool(
                    self,
                    tool_name(self.config.name, tool.name),
                    tool.name,
                    tool.description or f"The tool '{tool.name}' of the MCP server '{self.config.name}'.",
                    schema,
                )
            )
        self._warn_unknown(listed.tools)
        return tools

    def _warn_unknown(self, listed) -> None:
        """Say when the user names a tool the server does not have.

        A name that is wrong hides nothing and says nothing, so the user would
        never learn that the tool they wanted is not there.
        """
        names = {tool.name for tool in listed}
        for name in (*self.config.enabled_tools, *self.config.disabled_tools):
            if name != "*" and name not in names:
                logger.warning(
                    "The MCP server '%s' has no tool '%s'. The name is ignored.",
                    self.config.name,
                    name,
                )


class MCPManager:
    """All the servers of the configuration."""

    def __init__(self, config, bus: EventBus | None = None) -> None:
        self.config = config
        self.bus = bus
        self.clients: list[MCPClient] = []

    def start(self) -> list[MCPTool]:
        """Connect to every server and return the tools that work."""
        tools: list[MCPTool] = []
        for server in self.config.servers:
            if not server.enabled or not (server.command or server.url):
                continue
            client = MCPClient(server, self.bus, self.config.timeout)
            self.clients.append(client)
            tools.extend(client.start())
        return unique_tools(tools)

    def status(self) -> dict[str, str]:
        """The state of every server, by name."""
        state = {
            client.config.name: f"failed: {client.error}" if client.error else "connected" for client in self.clients
        }
        for server in self.config.servers:
            state.setdefault(server.name, "no command and no url" if server.enabled else "disabled")
        return state

    def stop(self) -> None:
        for client in self.clients:
            client.stop()


def _wanted(config: MCPServerConfig, name: str) -> bool:
    """Whether the agent may call this tool of this server.

    The list of the tools that are allowed comes first, the list of the tools
    that are not comes after it. Both only take tools away.
    """
    enabled = config.enabled_tools
    disabled = config.disabled_tools
    if enabled and "*" not in enabled and name not in enabled:
        return False
    return name not in disabled and "*" not in disabled


def _describe(error: BaseException) -> str:
    """The message of an error, with the errors of a group unwrapped."""
    if hasattr(error, "exceptions"):
        return ", ".join(_describe(sub) for sub in error.exceptions)
    return f"{type(error).__name__}: {error}"


def _split_command(command: str) -> tuple[str, list[str]]:
    """The program of a server and the arguments it is called with.

    On Windows the path of the program holds backslashes, and the shell of
    another system would eat them: the command is split the way the platform
    of the machine splits it.
    """
    parts = shlex.split(command, posix=os.name != "nt")
    if os.name == "nt":
        parts = [
            part[1:-1] if part.startswith('"') and part.endswith('"') and len(part) > 1 else part for part in parts
        ]
    if not parts:
        raise ValueError("the MCP server has no command")
    return parts[0], parts[1:]


def _is_local(url: str) -> bool:
    """Whether the address of a server is on this machine."""
    return (urlparse(url).hostname or "") in LOCAL_HOSTS


def _content_text(result) -> str:
    """The content of an MCP answer, as text."""
    parts = []
    for item in getattr(result, "content", []) or []:
        text = getattr(item, "text", None)
        if text is not None:
            parts.append(text)
            continue
        data = getattr(item, "data", None)
        if data is not None:
            parts.append(f"[{getattr(item, 'mimeType', 'binary')}] {len(data)} bytes")
            continue
        parts.append(json.dumps(item, default=str))
    return "\n".join(parts)
