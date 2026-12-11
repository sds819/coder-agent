"""The diagnosis in a browser: the model layer on its own.

The package carries no web framework: the page is served by the standard
library, on the machine of the user, for the state of the layer.
"""

import html
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from string import Template
from urllib.parse import parse_qs, urlparse

from coderagent_models.check import report_text, test_connection
from coderagent_models.diagnose import Settings, effective, status, text

PAGE = Template(
    """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>model-access</title>
<style>
body { font-family: system-ui, sans-serif; margin: 2rem auto; max-width: 44rem; }
label { display: block; margin: .6rem 0; }
input[type=text] { padding: .3rem; width: 22rem; }
pre { background: #f5f5f5; padding: 1rem; overflow-x: auto; }
</style>
</head>
<body>
<h1>model-access</h1>
<p>The state of the model layer on this machine. A key is never shown: only whether
there is one, and where it comes from.</p>
<form method="get">
<label>model <input type="text" name="model" value="$model" placeholder="gpt-4o"></label>
<label>aliases <input type="text" name="aliases" value="$aliases" placeholder="the file of the aliases"></label>
<label><input type="checkbox" name="test" value="1" $test> call the model once</label>
<button type="submit">check</button>
</form>
<pre>$report</pre>
</body>
</html>
"""
)


class Handler(BaseHTTPRequestHandler):
    """The page: the diagnosis of the layer, on the machine of the user."""

    def do_GET(self) -> None:
        query = parse_qs(urlparse(self.path).query)
        model = (query.get("model") or [""])[0]
        aliases = (query.get("aliases") or [""])[0]
        tried = "test" in query
        settings = Settings(model_name=model, litellm_config=aliases)
        report = status(settings)
        lines = [text(report)]
        if tried:
            lines += ["", report_text(test_connection(effective(settings)))]
        body = PAGE.safe_substitute(
            model=html.escape(model),
            aliases=html.escape(aliases),
            test="checked" if tried else "",
            report=html.escape("\n".join(lines)),
        ).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args) -> None:
        """The page is quiet: the diagnosis is what the visitor came for."""


def serve(host: str = "127.0.0.1", port: int = 8766) -> None:
    """The page, until the user stops it."""
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"model-access: http://{host}:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("model-access: stopped")
    finally:
        server.server_close()
