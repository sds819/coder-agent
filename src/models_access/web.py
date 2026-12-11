"""The settings of the layer in a browser: the page that keeps them.

The package carries no web framework: the page is served by the standard
library, on the machine of the user. It writes the settings of the model and
it says whether the layer works. A key is never shown: the field of it is a
password, and the report only says whether there is one and where it comes
from.
"""

import html
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from string import Template
from urllib.parse import parse_qs

from models_access.check import report_text, test_connection
from models_access.config import settings, settings_path, write
from models_access.diagnose import Settings, effective, status, text
from models_access.provider import PROVIDERS
from models_access.settings import join_name, split

PAGE = Template(
    """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>model-access</title>
<style>
body { font-family: system-ui, sans-serif; margin: 2rem auto; max-width: 44rem; }
label { display: block; margin: .6rem 0; }
input[type=text], input[type=password], input[type=number], select { padding: .3rem; width: 22rem; }
small { display: block; color: #555; }
.row { margin: 1rem 0; }
pre { background: #f5f5f5; padding: 1rem; overflow-x: auto; }
</style>
</head>
<body>
<h1>model-access</h1>
<p>The settings of the model on this machine. They are written to
<code>$path</code>. A key is never shown: only whether there is one, and where
it comes from.</p>
$message
<form method="post">
<label>provider
<select name="provider">$providers</select>
<small>the provider of the model; the backend puts it in front of the name</small>
</label>
<label>model
<input type="text" name="model_name" value="$model" placeholder="gpt-4o">
<small>the name of the model on its own, without the provider</small>
</label>
<label>api base
<input type="text" name="api_base" value="$api_base" placeholder="https://api.deepseek.com">
</label>
<label>api key
<input type="password" name="api_key" value="" placeholder="$key">
<small>an empty field keeps the key that is set</small>
</label>
<label>aliases
<input type="text" name="litellm_config" value="$aliases" placeholder="the file of the aliases">
</label>
<label>max retries
<input type="number" name="max_retries" min="0" max="20" value="$max_retries">
</label>
<div class="row">
<button type="submit" name="action" value="save">save</button>
<button type="submit" name="action" value="test">test</button>
</div>
</form>
<pre>$report</pre>
</body>
</html>
"""
)


def _providers(selected: str) -> str:
    """The providers to choose from: the ones of the layer, and the one that is in use."""
    names = sorted({*PROVIDERS, selected} - {""})
    options = ['<option value="">(none)</option>']
    options += [
        f'<option value="{html.escape(name)}"{" selected" if name == selected else ""}>{html.escape(name)}</option>'
        for name in names
    ]
    return "".join(options)


def _number(value: str) -> int | None:
    """A number of the form, when it is one."""
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def _settings(form: dict[str, str]) -> Settings:
    """The settings of the form on top of the settings that are written down.

    An empty field is not a value: the setting that is written down stays.
    """
    saved = settings()
    name = form.get("model_name", "").strip()
    aliases = form.get("litellm_config", "").strip() or saved.litellm_config
    provider = form.get("provider", "").strip()
    retries = _number(form.get("max_retries", ""))
    return Settings(
        model_name=join_name(provider, name, aliases) if name else saved.model_name,
        api_base=form.get("api_base", "").strip() or saved.api_base,
        api_key=form.get("api_key", "").strip() or saved.api_key,
        litellm_config=aliases,
        reasoning_effort=saved.reasoning_effort,
        max_retries=saved.max_retries if retries is None else retries,
    )


class Handler(BaseHTTPRequestHandler):
    """The page: the settings of the model, and the state of the layer."""

    def do_GET(self) -> None:
        self._page({}, "")

    def do_POST(self) -> None:
        """Save the settings, or try them out. Trying writes nothing."""
        form = self._form()
        if not self._same_origin():
            self._send(403, b"the page does not take requests from another site")
            return
        if form.get("action") == "test":
            self._page(form, "", tested=True)
            return
        if not form.get("api_key", "").strip():
            """An empty field is not a value: the key that is set stays."""
            form.pop("api_key", None)
        path = write(form)
        self._page({}, f"saved: {path}")

    def _form(self) -> dict[str, str]:
        """The fields of the form, as they are sent."""
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length).decode("utf-8") if length else ""
        return {key: values[0] for key, values in parse_qs(body).items()}

    def _same_origin(self) -> bool:
        """Whether the request comes from this page.

        The page writes a key to a file: a page of another site must not be
        able to send it there.
        """
        origin = self.headers.get("Origin")
        host = self.headers.get("Host") or ""
        return not origin or origin in (f"http://{host}", f"https://{host}")

    def _page(self, form: dict[str, str], message: str, tested: bool = False) -> None:
        """The page: the form, filled in, and the state of the layer."""
        current = _settings(form)
        provider, name = split(current.model_name)
        report = [text(status(current))]
        if tested:
            report += ["", report_text(test_connection(effective(current)))]
        body = PAGE.safe_substitute(
            path=html.escape(str(settings_path())),
            message=f"<p>{html.escape(message)}</p>" if message else "",
            providers=_providers(provider),
            model=html.escape(name),
            api_base=html.escape(current.api_base),
            key=html.escape("a key is set" if current.api_key else "no key"),
            aliases=html.escape(current.litellm_config),
            max_retries=html.escape(str(current.max_retries)),
            report=html.escape("\n".join(report)),
        ).encode("utf-8")
        self._send(200, body)

    def _send(self, code: int, body: bytes) -> None:
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args) -> None:
        """The page is quiet: the settings are what the visitor came for."""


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
