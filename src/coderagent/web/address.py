"""Where the web interface listens: the address the browser is sent to.

The server writes its address down, so that the terminal can point at the page
of the models without knowing how the server was started. The address is the
one of the machine of the user: the page of the models is his alone.

The file holds the word of the server too. The word is the same from one run
to the next: the page in the browser keeps working when the server is started
again.
"""

import json
import secrets
from pathlib import Path

from coderagent.paths import config_home

FILE_NAME = "web.json"
"""The name of the file that holds the address of the running server."""


def address_path() -> Path:
    """The file that holds the address of the running server."""
    return config_home() / FILE_NAME


def the_token() -> str:
    """The word that the browser has to know to write anything.

    The word is remembered, so that the address in the browser stays good
    when the server is started again.
    """
    path = address_path()
    word = _word_of(path)
    if word:
        return word
    word = secrets.token_urlsafe(32)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"token": word}), encoding="utf-8")
    path.chmod(0o600)
    return word


def _word_of(path: Path) -> str:
    """The word in the file, an empty word when the file holds none."""
    if not path.exists():
        return ""
    try:
        return str(json.loads(path.read_text(encoding="utf-8")).get("token") or "")
    except (OSError, ValueError):
        return ""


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

    A link to a server that is gone is worse than no link at all. The word
    stays: the page in the browser keeps working when the server starts again.
    """
    path = address_path()
    if path.exists():
        path.write_text(json.dumps({"token": _word_of(path)}), encoding="utf-8")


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
