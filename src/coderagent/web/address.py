"""Where the web interface listens: the address the browser is sent to.

The server writes its address down, so that the terminal can point at the page
of the models without knowing how the server was started. The address is the
one of the machine of the user: the page of the models is his alone.
"""

import json
from pathlib import Path

from coderagent.paths import config_home

FILE_NAME = "web.json"
"""The name of the file that holds the address of the running server."""


def address_path() -> Path:
    """The file that holds the address of the running server."""
    return config_home() / FILE_NAME


def remember(host: str, port: int, token: str) -> Path:
    """The address of the server, written down for the terminal to point at.

    The file holds the token of the server: only the user may read it.
    """
    path = address_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"host": host, "port": port, "token": token}), encoding="utf-8")
    path.chmod(0o600)
    return path


def forget() -> None:
    """The address of a server that is not running any more.

    A link to a server that is gone is worse than no link at all.
    """
    path = address_path()
    if path.exists():
        path.unlink()


def models_page() -> str:
    """The address of the page of the models, when a server is running.

    An empty word when there is no server: the terminal says so instead of
    offering a link that does not work.
    """
    path = address_path()
    if not path.exists():
        return ""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    host = str(data.get("host") or "")
    port = int(data.get("port") or 0)
    token = str(data.get("token") or "")
    if not host or not port or not token:
        return ""
    return f"http://{host}:{port}/models?token={token}"
