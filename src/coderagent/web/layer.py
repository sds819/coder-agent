"""The page of the model layer, served beside the page of the agent.

The layer keeps the settings of a model in a file of its own and writes them
in a page of its own. The agent starts that page when the user asks for it and
stops it when the page is closed: the page says that it is still there, and a
page that does not say so is a page that is gone.
"""

import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote

import requests
from fastapi.responses import Response

PING = 5
"""Seconds between two pings of the page: it says that it is still there."""

IDLE = 30
"""Seconds without a ping after which the page is gone and the service stops."""

HEARTBEAT = """
<script>
/* The page says that it is still there: the service of the layer stops when
   the page is closed, and a ping that does not come says that it is gone. */
(function () {
  function beat() {
    fetch("ping", {cache: "no-store"}).catch(function () {});
  }
  beat();
  setInterval(beat, %d);
})();
</script>
"""
"""The script that goes into the page of the layer: it pings the service.

The ping is relative: the page is served by the service itself or by the
agent that passes it on, and the word of the ping is the same in both.
"""


def reminder(cwd: Path, url: str) -> list[str]:
    """The lines that tell the user how the model is configured.

    The page of the model layer writes the models of the registry of the layer,
    and the models page chooses the model of the conversation. A model that
    cannot be called yet is said so: the first step of the user is the one
    that is missing.
    """
    from coderagent.models.layer import missing

    if not missing(cwd):
        return [f"the page of the model layer: {url}"]
    return [
        f"the model is not configured yet: open the page of the model layer at {url}",
        "add the model, its address and its key to the registry of the layer there, "
        "and choose the model of the conversation on the models page.",
    ]


class LayerService:
    """The page of the layer: it runs while the page of it is open.

    The layer serves its own page; the agent only starts the service and
    passes the page on. The service is a thread of this process, so it is
    gone when the agent is gone.
    """

    def __init__(self, idle: float = IDLE, interval: float = PING) -> None:
        self.idle = idle
        self.interval = interval
        """Seconds between two pings of the page: it says that it is still there."""
        self.server: ThreadingHTTPServer | None = None
        self.seen = 0.0
        """The moment the page said that it was still there."""
        self.opened = False
        """Whether a page has said that it was still there.

        A service that no page opened yet waits for one: the address of the
        page is printed before the user opens it.
        """
        self.lock = threading.Lock()

    def start(self) -> None:
        """The service of the layer, on a port of its own."""
        from models_access.web import Handler

        with self.lock:
            if self.server is not None:
                return
            self.server = ThreadingHTTPServer(("127.0.0.1", 0), self._page_of(Handler))
            """A port of zero is a port that the system chooses: the page of the
            layer is the one that is there, and not the one that was asked for."""
            self.seen = time.time()
            threading.Thread(target=self.server.serve_forever, daemon=True).start()
            threading.Thread(target=self._watch, args=(self.server,), daemon=True).start()

    def address(self) -> str:
        """The address of the page: the one that is bound, not the one that was asked for."""
        return f"http://127.0.0.1:{self.server.server_address[1]}" if self.server else ""

    def stop(self) -> None:
        """The service is gone: the port is free and the page is not there."""
        with self.lock:
            server, self.server = self.server, None
        if server is not None:
            server.shutdown()
            server.server_close()

    def ping(self) -> None:
        """The page says that it is still there."""
        self.seen = time.time()
        self.opened = True

    def _watch(self, server: ThreadingHTTPServer) -> None:
        """The service stops when the page is gone: a ping that does not come says so.

        A page that was never opened does not count: the address of the page is
        printed before the user opens it.
        """
        while True:
            time.sleep(self.interval)
            if server is not self.server:
                return
            if self.opened and time.time() - self.seen > self.idle:
                self.stop()
                return

    def _page_of(self, handler):
        """The handler of the layer, with the heartbeat of the agent in it.

        The page of the layer is the page of the layer: the heartbeat is the
        one thing that is added, so that the service knows that the page is
        still there.
        """
        service = self

        class Page(handler):
            """The page of the layer, with a heartbeat in it."""

            def do_GET(self) -> None:
                if self.path.split("?")[0].strip("/") == "ping":
                    service.ping()
                    self._send(200, b'{"ok": true}', "application/json")
                    return
                super().do_GET()

            def _send(self, code: int, body: bytes, content_type: str = "text/html; charset=utf-8") -> None:
                if content_type.startswith("text/html"):
                    body = body.replace(b"</body>", (HEARTBEAT % (service.interval * 1000)).encode() + b"</body>", 1)
                super()._send(code, body, content_type)

        return Page

    def proxy(self, method: str, path: str, query: str, body: bytes, language: str = "") -> Response:
        """The page of the layer, as the browser asks for it.

        The browser asks the agent, the agent asks the layer: the page of the
        layer is the one of the layer, and the heartbeat of the agent goes into
        it.

        The language of the browser goes with the request: the page of the layer
        speaks the language of the reader, and the agent does not read it for
        it.
        """
        self.start()
        url = f"http://127.0.0.1:{self.server.server_address[1]}/{quote(path)}"
        if query:
            url = f"{url}?{query}"
        headers = {"Accept-Language": language} if language else {}
        answer = requests.request(method, url, data=body or None, headers=headers, timeout=120)
        return Response(
            answer.content,
            status_code=answer.status_code,
            media_type=answer.headers.get("Content-Type") or "text/html",
        )
