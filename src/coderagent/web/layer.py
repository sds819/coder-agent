"""The page of the model layer, served beside the page of the agent.

The layer keeps the settings of a model in a file of its own and writes them
in a page of its own. The agent starts that page when the user asks for it and
stops it when the page is closed: the page says that it is still there, and a
page that does not say so is a page that is gone.
"""

import threading
import time
from http.server import ThreadingHTTPServer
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
setInterval(function () {
  fetch("/api/layer/ping", {cache: "no-store"}).catch(function () {});
}, %d);
</script>
"""
"""The script that goes into the page of the layer: it pings the agent."""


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
        self.lock = threading.Lock()

    def start(self) -> None:
        """The service of the layer, on a port of its own."""
        from models_access.web import Handler

        with self.lock:
            if self.server is not None:
                return
            self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            """A port of zero is a port that the system chooses: the page of the
            layer is the one that is there, and not the one that was asked for."""
            self.seen = time.time()
            threading.Thread(target=self.server.serve_forever, daemon=True).start()
            threading.Thread(target=self._watch, args=(self.server,), daemon=True).start()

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

    def _watch(self, server: ThreadingHTTPServer) -> None:
        """The service stops when the page is gone: a ping that does not come says so."""
        while True:
            time.sleep(self.interval)
            if server is not self.server:
                return
            if time.time() - self.seen > self.idle:
                self.stop()
                return

    def proxy(self, method: str, path: str, query: str, body: bytes) -> Response:
        """The page of the layer, as the browser asks for it.

        The browser asks the agent, the agent asks the layer: the page of the
        layer is the one of the layer, and the heartbeat of the agent goes into
        it.
        """
        self.start()
        url = f"http://127.0.0.1:{self.server.server_address[1]}/{quote(path)}"
        if query:
            url = f"{url}?{query}"
        answer = requests.request(method, url, data=body or None, timeout=120)
        content = answer.content
        if answer.headers.get("Content-Type", "").startswith("text/html"):
            content = content.replace(b"</body>", (HEARTBEAT % (self.interval * 1000)).encode() + b"</body>", 1)
        return Response(
            content,
            status_code=answer.status_code,
            media_type=answer.headers.get("Content-Type") or "text/html",
        )
