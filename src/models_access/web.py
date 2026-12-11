"""The settings of the layer in a browser: the page that keeps them.

The package carries no web framework: the page is served by the standard
library, on the machine of the user. It writes the settings of the model and
it says whether the layer works. A key is never shown: the field of it is a
password, and the report only says whether there is one and where it comes
from.

The page looks like the settings page of the coding agent: the same glass over
a soft background, the same fields, the same words.
"""

import html
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from string import Template
from urllib.parse import parse_qs

from models_access.check import report_text, test_connection
from models_access.config import settings, settings_path, write
from models_access.diagnose import Settings, effective, status, text
from models_access.env import load_env
from models_access.provider import PROVIDERS
from models_access.settings import join_name, key_text, split

STYLE = """
:root {
  color-scheme: light dark;
  --accent: light-dark(#0071e3, #4c9bff);
  --accent-soft: light-dark(rgba(0, 113, 227, 0.12), rgba(76, 155, 255, 0.18));
  --text: light-dark(#1d1d1f, #f2f2f7);
  --muted: light-dark(#6e6e73, #a1a1aa);
  --on-accent: light-dark(#ffffff, #06121f);
  --base: light-dark(#eef1f6, #0d1017);
  --mesh-1: light-dark(rgba(122, 184, 255, 0.55), rgba(58, 116, 255, 0.32));
  --mesh-2: light-dark(rgba(213, 168, 255, 0.5), rgba(150, 84, 255, 0.28));
  --mesh-3: light-dark(rgba(255, 177, 200, 0.5), rgba(255, 88, 140, 0.26));
  --glass: light-dark(rgba(255, 255, 255, 0.55), rgba(28, 32, 42, 0.55));
  --glass-line: light-dark(rgba(255, 255, 255, 0.65), rgba(255, 255, 255, 0.12));
  --edge: light-dark(rgba(0, 0, 0, 0.08), rgba(255, 255, 255, 0.1));
  --field: light-dark(rgba(255, 255, 255, 0.62), rgba(255, 255, 255, 0.08));
  --shadow: 0 10px 30px light-dark(rgba(15, 23, 42, 0.1), rgba(0, 0, 0, 0.45));
  --radius: 12px;
  --radius-lg: 18px;
  --blur: blur(28px) saturate(180%);
  --backdrop:
    radial-gradient(1100px 620px at 8% -12%, var(--mesh-1), transparent 60%),
    radial-gradient(900px 520px at 102% -4%, var(--mesh-2), transparent 60%),
    radial-gradient(900px 640px at 48% 116%, var(--mesh-3), transparent 60%),
    var(--base);
}

* { box-sizing: border-box; }

body {
  margin: 0;
  min-height: 100vh;
  display: flex;
  flex-direction: column;
  color: var(--text);
  font: 14px/1.5 ui-sans-serif, -apple-system, BlinkMacSystemFont, "SF Pro Text", "Segoe UI", Roboto, sans-serif;
  background: var(--backdrop);
  background-attachment: fixed;
}

h1 { font-size: 20px; letter-spacing: -0.01em; }
h2 { font-size: 12px; text-transform: uppercase; letter-spacing: 0.08em; color: var(--muted); }

.page {
  flex: 1;
  width: 100%;
  max-width: 780px;
  margin: 24px auto;
  padding: 24px;
  border-radius: var(--radius-lg);
  background: var(--glass);
  backdrop-filter: var(--blur);
  -webkit-backdrop-filter: var(--blur);
  border: 1px solid var(--glass-line);
  box-shadow: var(--shadow);
}
.page label { display: block; margin: 12px 0; }
.page label input, .page label select { display: block; width: 100%; margin-top: 4px; }
.source { color: var(--muted); font-size: 12px; }
.note { color: var(--muted); }
#model-test-result { white-space: pre-wrap; }
.row { display: flex; gap: 8px; align-items: center; }

input, select, button {
  font: inherit;
  color: var(--text);
  background: var(--field);
  border: 1px solid var(--edge);
  border-radius: var(--radius);
  padding: 7px 10px;
}
input:focus, select:focus, button:focus-visible {
  outline: none;
  border-color: var(--accent);
  box-shadow: 0 0 0 4px var(--accent-soft);
}
button { cursor: pointer; box-shadow: 0 2px 8px rgba(15, 23, 42, 0.06); }
button:hover { border-color: var(--accent); }
button.primary {
  color: var(--on-accent);
  background: linear-gradient(135deg, #0a84ff, #0060df);
  border-color: transparent;
  box-shadow: 0 4px 14px rgba(0, 113, 227, 0.3);
}

code { font-family: ui-monospace, Menlo, monospace; }
pre {
  background: var(--field);
  border: 1px solid var(--edge);
  border-radius: var(--radius);
  padding: 10px;
  overflow: auto;
  max-height: 320px;
}
"""

PAGE = Template(
    """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>model-access — settings</title>
<style>$style</style>
</head>
<body>
<main class="page">
  <h1>Model</h1>
  <p class="note">
    The settings are written to the configuration file of the layer
    (<code id="config-path">$path</code>). The coding agent reads them from
    there. A key is never shown: only whether there is one, and where it comes
    from.
  </p>

  <form id="model-form" method="post">
    <label>Provider
      <select id="model-provider" name="provider">$providers</select>
      <small class="source">the provider of the model; the backend puts it in front of the name</small>
    </label>
    <label>Model name
      <input id="model-name" name="model_name" value="$model" placeholder="gpt-4o">
      <small class="source">the name of the model on its own, without the provider</small>
    </label>
    <label>API base
      <input id="api-base" name="api_base" value="$api_base" placeholder="https://api.deepseek.com">
    </label>
    <label>API key
      <input id="api-key" name="api_key" type="password" value="" placeholder="the key that is set">
      <small id="model-key-source" class="source">$key</small>
      <small class="source">an empty field keeps the key that is set</small>
    </label>
    <label>Max retries
      <input id="max-retries" name="max_retries" type="number" min="0" max="20" value="$max_retries">
    </label>
    <label>Aliases
      <input id="aliases" name="litellm_config" value="$aliases" placeholder="the file of the aliases">
      <small class="source">the file of the aliases of the models</small>
    </label>
    <p class="note">
      The rest of the model — the reasoning, the verbosity, the cache control —
      is written in the configuration file.
    </p>
    <div class="row">
      <button type="submit" class="primary" name="action" value="save">Save</button>
      <button type="button" id="model-test">Test</button>
      <span id="config-message" class="note">$message</span>
    </div>
    <p class="note" id="model-test-result">$test</p>
    <p class="note">
      The test tries the settings of this form out. It writes nothing, and the
      key it uses is the one that is set.
    </p>
  </form>

  <h2>The model layer</h2>
  <p class="note">package: <span id="layer-package">$package</span></p>
  <p class="note">litellm: <span id="layer-litellm">$litellm</span></p>
  <p class="note">python: <span id="layer-python">$python</span></p>
  <p class="note">aliases: <span id="layer-aliases">$layer_aliases</span></p>
  <p class="note">keys: <span id="layer-keys">$keys</span></p>

  <h2>The check-up</h2>
  <pre>$report</pre>
</main>
<script>
/* The try-out calls the model: it takes seconds. The page asks for it on its
   own, so the browser waits for the answer and not for a whole page. */
document.getElementById("model-test").addEventListener("click", async () => {
  const result = document.getElementById("model-test-result");
  const form = document.getElementById("model-form");
  result.textContent = "testing...";
  try {
    const answer = await fetch("test", {method: "POST", body: new URLSearchParams(new FormData(form))});
    result.textContent = await answer.text();
  } catch (error) {
    result.textContent = "error: " + error;
  }
});
</script>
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
        if self._route() == "/test":
            self._try_out(form)
            return
        try:
            self._post(form)
        except Exception as error:
            """The page says what went wrong: a traceback is no help to a user."""
            self._error(form, error)

    def _route(self) -> str:
        """The path of the request, without the query."""
        return self.path.split("?")[0].rstrip("/") or "/"

    def _error(self, form: dict[str, str], error: Exception) -> None:
        """The page with the error on it, or the error alone when even that fails."""
        try:
            self._page(form, f"error: {type(error).__name__}: {error}")
        except (BrokenPipeError, ConnectionAbortedError):
            """The browser is gone: there is nobody left to tell."""
        except Exception:
            self._send(500, f"error: {type(error).__name__}: {error}".encode())

    def _post(self, form: dict[str, str]) -> None:
        """The work of the page: write the settings down, or try them out."""
        if form.get("action") == "test":
            self._page(form, "", tested=True)
            return
        if not form.get("api_key", "").strip():
            """An empty field is not a value: the key that is set stays."""
            form.pop("api_key", None)
        path = write(form)
        self._page({}, f"saved: {path}")

    def _try_out(self, form: dict[str, str]) -> None:
        """The try-out of the model, on its own: the report of it, as text.

        The call takes seconds. The page asks for it without waiting for the
        whole page, so the browser does not give up on it.
        """
        load_env()
        try:
            answer = report_text(test_connection(effective(_settings(form))))
        except Exception as error:
            answer = f"error: {type(error).__name__}: {error}"
        self._send(200, answer.encode(), "text/plain; charset=utf-8")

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
        load_env()
        """The keys of the models are in the environment of the user: the page finds them."""
        current = _settings(form)
        provider, name = split(current.model_name)
        report = status(current)
        lines = [text(report)]
        test = ""
        if tested:
            try:
                test = report_text(test_connection(effective(current)))
            except Exception as error:
                """The try-out failed: the page says so, it does not fall over."""
                test = f"error: {type(error).__name__}: {error}"
            lines += ["", test]
        body = PAGE.safe_substitute(
            style=STYLE,
            path=html.escape(str(settings_path())),
            message=html.escape(message),
            test=html.escape(test),
            providers=_providers(provider),
            model=html.escape(name),
            api_base=html.escape(current.api_base),
            key=html.escape(key_text(report["model"])),
            aliases=html.escape(current.litellm_config),
            max_retries=html.escape(str(current.max_retries)),
            package=html.escape(f"{report['package']['name']} {report['package']['version']}"),
            litellm=html.escape(report["litellm"].get("version") or "not installed"),
            python=html.escape(report["python"]),
            layer_aliases=html.escape(str(report["aliases"].get("path") or "(none)")),
            keys=html.escape(", ".join(f"{key['provider']} ({key['env']})" for key in report["keys"]) or "(none)"),
            report=html.escape("\n".join(lines)),
        ).encode("utf-8")
        self._send(200, body)

    def _send(self, code: int, body: bytes, content_type: str = "text/html; charset=utf-8") -> None:
        try:
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionAbortedError):
            """The browser is gone: there is nobody left to answer."""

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
