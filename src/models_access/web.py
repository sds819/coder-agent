"""The settings of the layer in a browser: the page that keeps them.

The package carries no web framework: the page is served by the standard
library, on the machine of the user. It writes the settings of the model and
it says whether the layer works. A key is never shown: the field of it is a
password, and the report only says whether there is one and where it comes
from.

The layer knows more than one model: the page shows a table of them, and the
form below it changes one of them. The model of the session is the first row
of the table; the other rows are the models of the registry.

The page looks like the settings page of the coding agent: the same glass over
a soft background, the same fields, the same words.
"""

import html
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from string import Template
from urllib.parse import parse_qs

from models_access.check import report_text, test_connection
from models_access.config import delete_model, settings, settings_path, write, write_model
from models_access.diagnose import Settings, effective, status, view
from models_access.env import load_env
from models_access.provider import PROVIDERS
from models_access.settings import effective_for, join_name, key_text, split
from models_access.state import set_state, states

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
  --ok: light-dark(#1d8a3e, #4ade80);
  --err: light-dark(#c8362b, #ff7a70);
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

.page {
  flex: 1;
  width: 80%;
  margin: 24px auto;
  padding: 24px;
  border-radius: var(--radius-lg);
  background: var(--glass);
  backdrop-filter: var(--blur);
  -webkit-backdrop-filter: var(--blur);
  border: 1px solid var(--glass-line);
  box-shadow: var(--shadow);
}
/* The table wants the width of the page; the fields of the form do not. */
.page form { max-width: 560px; }
.page label { display: block; margin: 12px 0; }
.page label input, .page label select { display: block; width: 100%; margin-top: 4px; }
.source { color: var(--muted); font-size: 12px; }
.note { color: var(--muted); }
.row { display: flex; gap: 8px; align-items: center; }

/* The answer of a try-out goes to a window of its own: the page does not move
   under the reader while the model is called. */
dialog {
  color: var(--text);
  background: var(--glass);
  backdrop-filter: var(--blur);
  -webkit-backdrop-filter: var(--blur);
  border: 1px solid var(--glass-line);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow);
  width: 80%;
  max-width: 640px;
  padding: 18px;
}
dialog::backdrop { background: rgba(0, 0, 0, 0.35); backdrop-filter: blur(6px); }
dialog .row { justify-content: space-between; margin-bottom: 10px; }
dialog pre { white-space: pre-wrap; margin: 0; font: inherit; }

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

table.models { width: 100%; border-collapse: collapse; margin: 12px 0 24px; }
table.models th, table.models td {
  text-align: left;
  padding: 8px 10px;
  border-bottom: 1px solid var(--edge);
  vertical-align: top;
}
table.models th { color: var(--muted); font-weight: 500; font-size: 12px; }
table.models td.actions { white-space: nowrap; }
table.models td.actions button { margin-right: 6px; }
table.models td.address { overflow-wrap: anywhere; }
table.models th button { font-size: 12px; padding: 3px 8px; }
table.models td.state { text-align: center; width: 56px; font-size: 15px; }
table.models td.state.ok { color: var(--ok); }
table.models td.state.bad { color: var(--err); }
table.models td.state.none { color: var(--muted); }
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
  <h1>Models</h1>
  <p class="note">
    The settings are written to the configuration file of the layer
    (<code id="config-path">$path</code>). The coding agent reads them from
    there. A key is never shown: only whether there is one, and where it comes
    from. The state of a model is the answer of the last try-out: green when it
    answered, red when it did not, gray when nobody tried it out.
  </p>

  <table class="models">
    <thead>
      <tr><th>Name</th><th>Model</th><th>Address</th><th>Key</th><th>State</th>
        <th><button type="button" id="model-add" title="add a model to the registry">Add</button></th></tr>
    </thead>
    <tbody>$rows</tbody>
  </table>

  <h1>Settings</h1>
  <form id="model-form" method="post">
    <label>Name in the registry
      <input id="model-entry" name="name" value="" placeholder="the name the routing uses">
      <small class="source">the name of a model of the registry. An empty name is the model of the session.</small>
    </label>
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
    <p class="note">
      The test tries the settings of this form out. It writes nothing, and the
      key it uses is the one that is set.
    </p>
  </form>
</main>

<dialog id="model-dialog">
  <div class="row">
    <strong>Test</strong>
    <button type="button" id="model-dialog-close">Close</button>
  </div>
  <pre id="model-dialog-text"></pre>
</dialog>

<script>
/* The answer of a try-out has a window of its own: the table does not grow
   under it, and the page does not move while the model is called. */
function showResult(text) {
  document.getElementById("model-dialog-text").textContent = text;
  document.getElementById("model-dialog").showModal();
}

/* The state of a model: green when it answered, red when it did not, gray
   when nobody tried it out. The layer keeps the states; the page paints them. */
async function refreshStates() {
  const answer = await fetch("states");
  const known = await answer.json();
  for (const row of document.querySelectorAll("tbody tr")) {
    const cell = row.querySelector(".state");
    const ok = known[row.dataset.state];
    if (ok === undefined) {
      cell.textContent = "-";
      cell.className = "state none";
    } else {
      cell.textContent = ok ? "✔" : "×";
      cell.className = "state " + (ok ? "ok" : "bad");
    }
  }
}

document.getElementById("model-dialog-close").addEventListener("click", () => {
  document.getElementById("model-dialog").close();
});

/* The try-out calls the model: it takes seconds. The page asks for it on its
   own, so the browser waits for the answer and not for a whole page. */
document.getElementById("model-test").addEventListener("click", async () => {
  const form = document.getElementById("model-form");
  showResult("testing...");
  try {
    const answer = await fetch("test", {method: "POST", body: new URLSearchParams(new FormData(form))});
    showResult(await answer.text());
  } catch (error) {
    showResult("error: " + error);
  }
  refreshStates();
});

/* A new model: the form is emptied, so that a name can be written in it. */
document.getElementById("model-add").addEventListener("click", () => {
  const form = document.getElementById("model-form");
  form.reset();
  const field = (id, value) => { document.getElementById(id).value = value; };
  field("model-entry", "");
  field("model-name", "");
  field("model-provider", "");
  field("api-key", "");
  document.getElementById("config-message").textContent = "a new model: give it a name and save it";
  document.getElementById("model-entry").focus();
  form.scrollIntoView({behavior: "smooth", block: "nearest"});
});

/* A row of the table is a model: its own name, its own address, its own key. */
function fillForm(row) {
  const field = (id, value) => { document.getElementById(id).value = value; };
  field("model-entry", row.dataset.name);
  field("model-provider", row.dataset.provider);
  field("model-name", row.dataset.model);
  field("api-base", row.dataset.base);
  field("aliases", row.dataset.aliases);
  field("max-retries", row.dataset.retries);
  field("api-key", "");
}

async function testRow(row) {
  showResult("testing...");
  try {
    const answer = await fetch("test-row", {
      method: "POST",
      body: new URLSearchParams({name: row.dataset.name}),
    });
    showResult(await answer.text());
  } catch (error) {
    showResult("error: " + error);
  }
  refreshStates();
}

async function removeModel(row) {
  await fetch("", {
    method: "POST",
    body: new URLSearchParams({action: "delete", name: row.dataset.name}),
  });
  location.reload();
}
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


def _state(value: bool | None) -> str:
    """The state of a model: green when it answered, red when it did not, gray when nobody tried."""
    if value is None:
        return '<td class="state none">-</td>'
    return f'<td class="state {"ok" if value else "bad"}">{"✔" if value else "×"}</td>'


def _row(fields: dict) -> str:
    """One row of the table: a model, its address, its key, and what one can do with it."""
    delete = (
        '<button type="button" onclick="removeModel(this.closest(\'tr\'))">Delete</button>' if fields["name"] else ""
    )
    return (
        f'<tr data-name="{html.escape(fields["name"])}" data-model="{html.escape(fields["model"])}"'
        f' data-provider="{html.escape(fields["provider"])}" data-base="{html.escape(fields["base"])}"'
        f' data-aliases="{html.escape(fields["aliases"])}" data-retries="{html.escape(fields["retries"])}"'
        f' data-state="{html.escape(fields["state_key"])}">'
        f"<td><code>{html.escape(fields['label'])}</code></td>"
        f"<td>{html.escape(fields['shown'])}</td>"
        f'<td class="address">{html.escape(fields["address"]) or "(none)"}</td>'
        f'<td title="{html.escape(fields["key"])}">{html.escape(fields["key"].split(" from ")[0])}</td>'
        f"{_state(fields['state'])}"
        '<td class="actions">'
        '<button type="button" onclick="fillForm(this.closest(\'tr\'))">Edit</button>'
        '<button type="button" onclick="testRow(this.closest(\'tr\'))">Test</button>'
        f"{delete}"
        "</td></tr>"
    )


def _rows(current: Settings) -> str:
    """The table of the models: the model of the session first, then the ones of the registry.

    The row of the session carries the settings of the session. A row of the
    registry carries the fields of its entry: what is written down, not what it
    inherits, so that saving it does not write more than the user wrote.
    """
    provider, name = split(current.model_name)
    session = view(current.model_name, effective(current), "session")
    known = states()
    rows = [
        _row(
            {
                "name": "",
                "label": current.model_name,
                "shown": current.model_name,
                "model": name,
                "provider": provider,
                "base": current.api_base,
                "address": str(session.get("api_base") or ""),
                "aliases": current.litellm_config,
                "retries": str(current.max_retries),
                "key": key_text(session),
                "state": known.get(current.model_name),
                "state_key": current.model_name,
            }
        )
    ]
    for entry_name in sorted(current.models or {}):
        entry = current.models[entry_name] or {}
        entry_provider, entry_model = split(str(entry.get("model_name") or entry_name))
        found = view(entry_name, effective_for(entry_name, current, entry), "registry")
        rows.append(
            _row(
                {
                    "name": entry_name,
                    "label": entry_name,
                    "shown": str(found.get("model_name") or entry_name),
                    "model": entry_model,
                    "provider": entry_provider,
                    "base": str(entry.get("api_base") or ""),
                    "address": str(found.get("api_base") or ""),
                    "aliases": str(entry.get("litellm_config") or ""),
                    "retries": str(entry.get("max_retries") or ""),
                    "key": key_text(found),
                    "state": known.get(entry_name),
                    "state_key": entry_name,
                }
            )
        )
    return "".join(rows)


def _entry(form: dict[str, str], saved: Settings) -> dict:
    """The fields of a model of the registry, as the form says them.

    An empty field is not a value: the field that is written down stays.
    """
    name = form.get("name", "").strip()
    entry = dict((saved.models or {}).get(name) or {})
    model = form.get("model_name", "").strip()
    aliases = form.get("litellm_config", "").strip() or saved.litellm_config
    provider = form.get("provider", "").strip()
    if model:
        entry["model_name"] = join_name(provider, model, aliases)
    for field in ("api_base", "api_key"):
        value = form.get(field, "").strip()
        if value:
            entry[field] = value
    if form.get("litellm_config", "").strip():
        entry["litellm_config"] = form["litellm_config"].strip()
    retries = _number(form.get("max_retries", ""))
    if retries is not None:
        entry["max_retries"] = retries
    return entry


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
        models=saved.models,
    )


class Handler(BaseHTTPRequestHandler):
    """The page: the settings of the model, and the state of the layer."""

    def do_GET(self) -> None:
        if self._route() == "/states":
            self._send(200, json.dumps(states()).encode(), "application/json")
            return
        self._page({}, "")

    def do_POST(self) -> None:
        """Save the settings, or try them out. Trying writes nothing."""
        form = self._form()
        if not self._same_origin():
            self._send(403, b"the page does not take requests from another site")
            return
        route = self._route()
        if route == "/test":
            self._try_out(form)
            return
        if route == "/test-row":
            self._try_out_row(form)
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
            self._try_out(form)
            return
        if form.get("action") == "delete":
            path = delete_model(form.get("name", "").strip())
            self._page({}, f"taken away: {path}")
            return
        if not form.get("api_key", "").strip():
            """An empty field is not a value: the key that is set stays."""
            form.pop("api_key", None)
        name = form.get("name", "").strip()
        if name:
            """A name in the registry: the model is one of the models of the layer."""
            path = write_model(name, _entry(form, settings()))
            self._page({}, f"saved: {path}")
            return
        path = write(form)
        self._page({}, f"saved: {path}")

    def _try_out(self, form: dict[str, str]) -> None:
        """The try-out of the model, on its own: the report of it, as text.

        The call takes seconds. The page asks for it without waiting for the
        whole page, so the browser does not give up on it. The state of the
        model is written down, so that the table says whether it answered.
        """
        load_env()
        saved = settings()
        name = form.get("name", "").strip()
        current = _settings(form)
        key = name or current.model_name
        try:
            resolved = effective_for(name, saved, _entry(form, saved)) if name else effective(current)
            report = test_connection(resolved)
            set_state(key, bool(report.get("ok")))
            answer = report_text(report)
        except Exception as error:
            set_state(key, False)
            answer = f"error: {type(error).__name__}: {error}"
        self._send(200, answer.encode(), "text/plain; charset=utf-8")

    def _try_out_row(self, form: dict[str, str]) -> None:
        """The try-out of a model of the table, as it is written down."""
        load_env()
        saved = settings()
        name = form.get("name", "").strip()
        entry = (saved.models or {}).get(name) or {}
        key = name or saved.model_name
        try:
            resolved = effective_for(name, saved, entry) if name else effective(saved)
            report = test_connection(resolved)
            set_state(key, bool(report.get("ok")))
            answer = report_text(report)
        except Exception as error:
            set_state(key, False)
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

    def _page(self, form: dict[str, str], message: str) -> None:
        """The page: the form, filled in, with the key it uses."""
        load_env()
        """The keys of the models are in the environment of the user: the page finds them."""
        current = _settings(form)
        provider, name = split(current.model_name)
        report = status(current)
        body = PAGE.safe_substitute(
            style=STYLE,
            path=html.escape(str(settings_path())),
            message=html.escape(message),
            rows=_rows(current),
            providers=_providers(provider),
            model=html.escape(name),
            api_base=html.escape(current.api_base),
            key=html.escape(key_text(report["model"])),
            aliases=html.escape(current.litellm_config),
            max_retries=html.escape(str(current.max_retries)),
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
