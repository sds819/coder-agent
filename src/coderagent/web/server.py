"""The uvicorn entry point of the web interface."""

import logging
import socket
import sys
from pathlib import Path

from models_access.litellm import warm_up_litellm
from models_access.protocols import ModelBackend

from coderagent.config.loader import ConfigError, load_config
from coderagent.web import address
from coderagent.web.app import LOOPBACK_HOSTS
from coderagent.web.layer import reminder

logger = logging.getLogger("coderagent.web")

LOOPBACK = ("127.0.0.1", "localhost", "::1")
"""The addresses that only the user of the machine can reach."""

EVERY_HOST = ("0.0.0.0", "::", "")
"""The addresses that stand for every host of the network."""


def allowed_hosts(host: str) -> list[str]:
    """The hosts the server answers to.

    The loopback is the default, and only the machine itself reaches it: a
    page that points the browser at the agent through another name must not
    reach it. An address that stands for every host reaches every host, so
    every host is answered to.
    """
    if host in EVERY_HOST:
        return ["*"]
    return list(dict.fromkeys([*LOOPBACK_HOSTS, host]))


def check_address(host: str, port: int) -> None:
    """Make sure the address is free before the server says it is listening.

    A port that is already taken is the most common way for the server to fail,
    and the error of uvicorn does not say what to do about it.
    """
    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        """A server that was stopped leaves the port in `TIME_WAIT`: the port is free."""
        try:
            probe.bind((host, port))
        except OSError as error:
            print(
                f"coder web: cannot listen on {host}:{port} ({error.strerror}).\n"
                f"         Another program is using that port. Try another one: --port {port + 1}",
                file=sys.stderr,
            )
            raise SystemExit(1) from error


def serve(
    cwd: Path,
    host: str = "127.0.0.1",
    port: int = 8765,
    config_spec: list[str] | None = None,
    model: ModelBackend | None = None,
    permission_mode: str | None = None,
) -> None:
    """Start the web interface and serve it until the user stops it."""
    import uvicorn

    from coderagent.web.app import create_app

    warm_up_litellm()
    """litellm loads in the background, and its banners must not reach the event stream."""
    try:
        config = load_config(config_spec or [], cwd=cwd)
    except ConfigError as error:
        print(f"coder web: {error}", file=sys.stderr)
        raise SystemExit(1) from error
    app = create_app(
        config,
        cwd,
        model=model,
        config_spec=config_spec or [],
        permission_mode=permission_mode,
        allowed_hosts=allowed_hosts(host),
        token=address.the_token(),
    )
    if host not in LOOPBACK:
        logger.warning(
            "The web interface listens on %s: everybody who can reach that address can drive the agent.",
            host,
        )
    check_address(host, port)
    print(f"coder web: http://{host}:{port}/?token={app.state.token}", flush=True)
    """The address of the browser carries the token: the browser may write."""
    address.remember(host, port, app.state.token)
    print(f"coder web: models at http://{host}:{port}/models?token={app.state.token}", flush=True)
    """The page of the models: the terminal points at it while the server runs."""
    for line in reminder(cwd, f"http://{host}:{port}/layer/?token={app.state.token}"):
        print(f"coder web: {line}", flush=True)
    """The page of the model layer: the settings of the model are written there."""
    config = uvicorn.Config(
        app,
        host=host,
        port=port,
        log_level="info",
        access_log=False,
        timeout_graceful_shutdown=5,
    )
    """The log is at info, so that the server says what it waits for.

    A browser tab holds the event stream open. Without a deadline the server
    waits for that connection forever, and the signal that stops it does not
    reach it: the stream has to end first, and it only ends when the browser
    goes away. The access log is off: one line per request drowns the messages
    that matter.
    """

    class Server(uvicorn.Server):
        """A server that lets the browsers go before it stops."""

        def handle_exit(self, sig: int, frame: object) -> None:
            """The streams of the sessions end first.

            The server waits for its connections before it stops. The event
            stream of a browser tab is one of them, and it never ends by
            itself: the server has to end it, or it waits until the deadline
            and cancels it, which it reports as an error.
            """
            for runtime in app.state.registry.runtimes():
                runtime.end_streams()
            super().handle_exit(sig, frame)

    try:
        Server(config=config).run()
    finally:
        address.forget()
        """The server is gone: the link to it is gone too."""
