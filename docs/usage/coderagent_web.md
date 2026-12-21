# The web interface

`coder web` runs the same agent in the browser. The chat page is the terminal
interface with a window around it, and the settings page writes the
permissions for you — which is the part that is tedious in a text editor.

The settings of a model are not written there: the model layer keeps them in
a file of its own, and the page of the layer writes them. The button **Model
layer** in the top bar opens that page of the layer in a tab of its own.

> 中文版：[网页版](coderagent_web_zh.md)

```bash
pip install coder-agent              # uvicorn and fastapi are in the core
cd my-project
coder web
```

The server prints the address it listens on and waits:

```
coder web: http://127.0.0.1:8765
```

Open that address in a browser.

The server runs until `ctrl+c` stops it. A browser tab holds the event stream
open; the server ends those streams itself, so it stops at once.

## The command line

| Option | What it does |
|---|---|
| `--cwd` | The directory the agent works in. Everything the browser shows is inside it, except the directories in `permissions.include_dirs`. |
| `--host` | The address to listen on. `127.0.0.1` by default. |
| `--port` | The port. `8765` by default. |
| `--model`, `-m` | The model of this run |
| `--config`, `-c` | A configuration file, or `key=value` overrides |
| `--permission-mode` | `default`, `acceptEdits`, `plan`, `bypass` or `readonly` |

## The pages

### The chat page (`/`)

Three columns:

- **Left**: the sessions of the directory and the files of the working
  directory. `New session` starts one; clicking a session opens it. A session
  is listed under the summary of its first question and not under its id; the
  counts (turns and cost) are in the tooltip of the entry. A model that has no
  price shows `$?` there: the money is unknown, not zero.
  The list shows the ten newest sessions; the button under it opens the rest
  and folds them back. The panel of the files stays at the bottom of the column
  and is never covered by the sessions: the two lists scroll on their own.
  The panel of the files lists the directories that are open to the agent
  (`permissions.include_dirs`) and nothing else: the other files and
  directories of the disk are refused. The path of the panel is absolute, so
  the **Default** button brings it back to the directory the agent works in.
  The panel speaks one language on every system: the paths it shows are
  absolute and use `/` as the separator, so a path it shows can be sent back
  unchanged. A path written the way Windows writes it (`sub\file.txt`) is
  understood as well.
- **Middle**: the conversation. Messages are bubbles, tool calls are cards with
  the output and the diff of the change, approvals are cards with three
  buttons — a fourth one shows up when the agent has asked enough. The box
  under the conversation takes a message or a slash command
  (`/help`, `/clear`, `/cost`, … — the same commands as the terminal
  interface). The enter key sends the message; the ctrl+enter and the
  alt+enter break the line, so a message can be written in many lines.

  The bubbles look like the messengers of the phone: the question of the user
  is on the left, with a mark of its own and a background that leans blue; the
  answer of the agent is on the right, with its mark and a background that
  leans brown.

  The page itself does not scroll: every column has its own scrollbar. The
  conversation follows the newest output, unless you scroll up to read
  something. The turns before the current one are folded into a block at the
  top — click it to look at them. A new turn folds the block again.

  While the agent is thinking, the dots at the end of the conversation grow and
  shrink. They are the same dots as in the terminal, and they go away as soon
  as the agent says or does something.

  The card of a tool that is running shows the same dots until the tool is done.

  The steps of a turn fold into one line each: what the agent said before it
  called a tool, and the output of the tool. The answer of the agent stays
  whole, and the diff of a change is always shown — it is what the tool was
  for. A click opens what is folded, and folds it again. The button in the row
  of the commands under the box (`Fold the steps` / `Show every step`) folds
  every step of the conversation, or opens all of them. The setting `ui.dense`
  says how a turn comes up; the button of the page wins over it, and the
  browser remembers the choice.

  When you scroll up, a button (`Jump to the newest`) appears above the
  composer and takes you back to the end of the conversation.

  The `+` button next to the box attaches a picture to the next message; a
  picture that is pasted into the box is attached the same way. The attached
  pictures are shown above the box, and each one can be removed before the
  message is sent. The picture goes to the model with the text of the message,
  not as a file on the disk: the agent sees it in the turn. The types are the
  ones a provider takes (png, jpg, gif, webp) and the limit is 5 MB per
  picture. A slash command cannot carry a picture.

  An approval that waits for an answer scrolls itself into the middle of the
  view and pulses until you answer it, so that you never have to look for it.
  While it waits, the view stays with the card instead of running away to the
  newest output.

  A turn that was cut off — at the ceiling of the model calls
  (`agent.max_turns`), at the budget or at the token limit — says so under the
  last answer. The agent that goes quiet has not crashed: it ran out of room.
- **Right**: the status bar of the session (model, context size, cost, mode,
  version),
  the sub agents with the turns they may really make, the files the session
  changed with their diff, and the file you are looking at. A model that has
  no price shows `$?` instead of a cost: the money is unknown, not zero.

  The permission mode of the session is a dropdown in the inspector, and it
  takes effect while the session runs. A mode that did not go through says so
  under the dropdown, with the reason.

Every choice of the page — the mode, the theme, the language, the model of a
purpose — is a dropdown of the browser: the field shows the choice and the list
opens under the field. The note of a choice stays in the title of the option,
the browser shows it when the pointer rests on it.

The page asks in its own way: the questions that wait for an answer (removing
a skill, turning the bypass mode on) are cards in the middle of the screen,
not the little boxes of the browser.

Everything the agent does arrives over a server-sent event stream, so the
output appears while it happens. Reconnecting to the page picks up where it
left off.

The pieces of a streamed answer are only for the moment: they are pushed to the
browser while they arrive but not kept, so a long answer cannot push the
history of the session out of the buffer. A browser that comes late reads the
whole answer as one message.

At the end of a turn the session is settled in the memory (see
[The memory](coderagent_memory.md)), which shows up as a thin separator with
what it cost.

### The settings page (`/settings`)

Two things: the state of the model layer, and the permissions of the agent.

**The settings of a model are not written here.** They live in the file of the
layer — `~/.model-access/settings.yaml` (or
`$MSWEA_MODEL_HOME/settings.yaml`) — and the page that writes them is the
one of the layer:

```bash
model-access web
```

That page holds a table of the models the layer knows — the models of its
registry and the ones cc-switch has chosen — and a form below it. The form
has the name of the model in the registry, the provider, the model name, the
mode of the model (it chats, it embeds, it reranks), the address, the key, the
file of the aliases and the retries. **Save** writes the
file, **Test** tries the settings of the form out and writes nothing,
**Add** empties the form for a new model, and every row of the table has an
**Edit**, a **Test** and a **Delete** of its own. The answer of a test comes
in a window of its own, so that the table does not grow under the reader. The
try-out is a real talk: the layer says **你好** to the model, and the window
shows what the model answered and the word that was said. A model that answers
nothing is red: it did not answer. The table has a **State** column: the
answer of the last try-out of that model — green when it answered, red when it
did not, gray when nobody tried it out.

The page speaks the language of the browser: it is written in English and in
Chinese, and it says in which language it is written. The model of the
conversation is not among the models of that table: it is the business of the
caller, and the agent names it in the file of the agent (see
[the models page](#the-models-page-models)).

The agent
reads that file as one more layer of its own configuration, so what is written
there is what the next session uses — the settings of the model, not its name:
the name is the choice of the agent, and it is in the file of the agent.

The rest of the model — the thinking budget (`model.reasoning_effort`), the
verbosity (`model.verbosity`) and the extra parameters
(`model.model_kwargs`) — belongs to the model layer as well: the agent writes
none of them. The file of the layer is the one place they live in.

The name of the model (`model.model_name`), the routing (`model.routing`) and
the review model (`model.review_model`) are the business of the agent, not of
the layer: they are written to the file of the user, on the models page (see
below).

**The model layer.** The page says how the layer under it is doing: the
version of the package (`model-access` on PyPI), the version of litellm under
it, the version of python, the file of the aliases, and which providers have a
key in the environment. It is the same report that `model-access check`
prints, and a key is never in it — only whether there is one and where it
comes from. The **API** has it too: `GET /api/config/model/status`.

Below that the page has the table of the models the layer knows: the model of
the session first, then the models of the registry, with their address, their
key and their **State** — the answer of the last try-out of that model, green
when it answered, red when it did not, gray when nobody tried it out. The page
only reads it: the try-outs happen in the page of the layer.

**What is written where**: the permissions go to the user level file,
`~/.coderagent/config.yaml` (or `$MSWEA_CODER_HOME/config.yaml`). The project
level file (`.coderagent/config.yaml`) is **never** written — it is in the
repository. The sections the page does not know about are kept as they are;
the comments in the file are lost.

A permission that is the shipped default is **not written at all**: a field
that holds the default is left out of the file, so that a later change of the
default reaches a user who never touched it.

**When it takes effect**: the server keeps the configuration it started with.
A **new** session reads the files again, so the new permissions apply from the
next session on. The session you are in keeps the mode it has; use `/model
<name>` to switch the model right away.

### The page of the model layer (the button of the top bar)

The button **Model layer** in the top bar opens the page of the model layer in a
tab of its own — the page that `model-access web` starts, with the table of the
models and the form that writes them. The service of the layer starts with the
tab, and the word of the server goes with the address, so the page may write
the settings of the model.

The address of that page is printed when the server starts (see
[above](#the-models-page-models)), so the page is one click away and the
address is known before the tab is opened.

The service stops when the tab is closed: the page says every few seconds that
it is still there, and a page that does not say so is a page that is gone — the
service stops half a minute later. The service is a thread of the agent: it is
gone when the agent is gone.

The page of the layer is the page of the layer: the agent starts the service
and passes the page on, it does not write the settings of a model itself.

### The models page (`/models`)

The configurations the model layer knows, and the one that is in effect.

The table holds the model of the layer first, then the models of the registry
of the layer, with the model name, the address, the key (never the key itself:
only whether there is one and where it comes from) and the state. The
configuration that is in effect is marked.

**Use this one** makes a configuration the one in effect: its name is written
to the file of the agent (`~/.coderagent/config.yaml`), and the layer resolves
that name into the model, the address and the key when the model is called.
The file of the layer is never written: the settings of a model belong to the
layer.

The first row is the model of the layer. It is not a configuration of the
registry — it is the model itself — but it may be chosen all the same: the
name of it goes into the file of the agent, and the next session uses it even
when this one was started with another model. A name that the layer does not
know is shown all the same, marked as not a configuration of the layer: it is
the model the agent calls, and it is not lost silently.

The address of the page is printed when the server starts:

```bash
coder web
```

```
coder web: http://127.0.0.1:8765/?token=…
coder web: models at http://127.0.0.1:8765/models?token=…
coder web: the page of the model layer: http://127.0.0.1:8765/layer/?token=…
```

The second line goes straight to this page, and the terminal (`coder models`,
`/models`) says the same address while the server runs.

The third line is the page of the model layer, where the models of the registry
of the layer are written. A model that cannot be called yet is said so as well:

```
coder web: the model is not configured yet: open the page of the model layer at http://127.0.0.1:8765/layer/?token=…
coder web: add the model, its address and its key to the registry of the layer there, and choose the model of the conversation on the models page.
```

That is the first step of a fresh installation: the model goes into the registry
of the layer, and the model of the conversation is chosen on the models page.

The word in the address is the one of the user, and it does not change between
runs: the page in the browser keeps working when the server is started again. A
page that may not write says so under the permission mode, and it asks for the
address the server printed.

### The routing on the models page

Below the table of the models is the routing: which model each purpose of the
agent uses. The purposes are `main`, `cheap`, `strong`, `summarize`, `reflect`
and `review`, and the name of each one says in a few words what the job is.
Every row but one is a dropdown, and the choices are the configurations
of the model layer. A routing that was written by hand to another model is
still shown, marked as not a configuration of the layer, so that it is not lost
silently: a name is a configuration of the layer, or the name of a model, and
the layer resolves it when the model is called.

The row of `main` is not a dropdown: the main model is the model in effect, the
one **use this one** picked above. It follows that choice and cannot be chosen
by hand. A file that names a model for `main` — the way it was written before —
still loads, but the name is not used, and the page says so; saving the routing
takes the old line away.

The last row is the model of the review: the model that reads the work of the
agent. The routing of the purpose `review` wins over it; without both, the
model of the session reviews.

The routing is the business of the agent, so it is written to the file of the
user (`~/.coderagent/config.yaml`), not to the file of the layer. The next
session reads it.

### The skills page (`/skills`)

The skills that are installed, and the way to install new ones from the network.

- **Installed**: every skill in `~/.coderagent/skills/`, with its description,
  its source and the digest of its content. A skill with no source is yours.
  `Details` opens the whole `SKILL.md`; a skill that came from the network
  also gets `Check for an update`, which fetches the source again and compares
  the digest, and `Uninstall`. The list stands five to a row and shows ten
  of them at a time, with a pager for the rest.
- **Built in**: the skills that come with the agent. They are ready to use
  and nothing has to be installed. A skill of yours with the same name
  replaces one of them, and then it is no longer one of them. Five to a row
  and ten at a time, like the list above.
- **Install from the network**: a field for a source and a button that
  downloads it. The download waits in the cache, and a dialog shows what it is
  — the source, the files, the digest and the **whole `SKILL.md`** — before
  anything is written to the disk. `Install` writes it to
  `~/.coderagent/skills/<name>/`.
- **Sites**: the tabs of the three skill repositories the Chinese community
  knows best, each with a Chinese name and a description. A tab shows six
  skills of its site at a time, with a pager for the rest, and a **Sync**
  button that fetches the site again. A click on a skill downloads it and
  opens the same dialog. The description of a card is cut at fifty
  characters; the mouse over it shows the whole of it.

See [Skills](coderagent_skills.md) for the sources, the limits and the lock
file.

## Permissions

The permissions are in two places, and they do different things.

| Where | What it changes | When it takes effect |
|---|---|---|
| The settings page (`/settings`) | The `permissions:` section of the user level configuration file | The **next** session |
| The chat page (`/`) | The mode of the session that is running | **Right away** |

### The modes

| Mode | What it means |
|---|---|
| `default` | Every tool that changes something asks for approval |
| `acceptEdits` | The writes go through, everything else asks |
| `plan` | Read only: the agent looks around and writes down the plan |
| `readonly` | Read only: the agent looks around and answers |
| `bypass` | Nothing is asked: every tool call is allowed. For unattended runs |

`plan` and `readonly` refuse every tool that changes something, `bash`
included, and the model is told about it, so it answers with what it found
instead of changing anything.

`bypass` has no ceiling either: the money, the tokens and the number of the
model calls do not stop a turn in this mode — it runs until the work is done
and you stop it. Every other mode keeps those ceilings.

### The settings page

The form has the mode, the denied paths, the extra directories and the network
switch, and it is
written to the same user level file as the model: `~/.coderagent/config.yaml`
(or `$MSWEA_CODER_HOME/config.yaml`). The project level file is never
written, and the rules of `permissions.rules` are left alone — those are the
business of the `Always allow` button of the approvals.

Like the model, it takes effect for the **new** sessions: a session that is
running keeps the mode it has.

### The chat page

The inspector has a mode box at the top. Changing it switches the mode of the
session that is running, without restarting anything: the policy is changed
in place, so the next tool call sees it, and the model is told about it the
next time the context is put together. This is what makes an unattended run
easy — put the session on `bypass` before the test run, back to `default`
afterwards.

### The mode the server was started with

`coder web --permission-mode bypass` pins the mode: it wins over the files,
because the policy is built with `permission_mode or config.permissions.mode`.
The settings page says so when the server was started with one, instead of
letting you believe that a change in the file took effect.

The pin is the mode the sessions **start** with, not a lock: the chat page
can still switch the mode of a session, because that is a decision you take
in front of the session, not a setting of the file.

## The look of the pages

There are three looks, and the box in the top bar picks one of them:

| Look | What it is |
|---|---|
| **Glass** | The panels are panes of glass: they take the colours of what is behind them, blurred, over a soft background of colours. The day and the night follow the system. |
| **Day** | The panels are solid and pale, there is no blur and no colour behind them. The text is easiest to read this way. |
| **Night** | The same, in the dark. |

The choice is kept in the `coder_theme` cookie, so the server renders that look
right away: there is no flash of the other one when the page comes up.

The palette is the same in the day and in the night — the colours of one are
written next to the colours of the other, and `light-dark()` picks the pair that
the `color-scheme` of the page asks for. The look in the box decides whether
that is the system (`glass`), the day (`light`) or the night (`dark`).

## The language of the pages

The pages are in Chinese for a visitor from a Chinese region (China, Hong
Kong, Macau, Taiwan) and in English everywhere else. The region of the visitor
is what decides.

| Where the region comes from | How |
|---|---|
| The proxy in front of the server | The header it sets: `CF-IPCountry`, `X-AppEngine-Country`, `X-Vercel-IP-Country`, `X-Country-Code` |
| The geoip database | `GeoLite2-Country.mmdb` in `~/.coderagent/` (or the path in `CODERAGENT_GEOIP_DB`). It needs the `geoip2` package, which is not a dependency of the agent |
| The browser | The `accept-language` header, when the region is not known |

The visitor always wins: the box in the top bar switches the language and
remembers it in a cookie, and `?lang=zh` (or `?lang=en`) works on every page.

The switch does not leave the page: the page of that language is fetched and
put in place, so the whole page — the text of the templates and the text the
browser writes — changes language right away. The choice is kept in the
browser as well as in the cookie, so a refresh does not change it back.

What decides, in this order:

1. **The choice of the visitor** — the language in the box of the top bar (kept
   in a cookie) or `?lang=zh` on the address. This one is the highest: a
   visitor from a Chinese region who picks English gets the English pages.
2. **The region of the address** — a visitor from a Chinese region gets the
   Chinese pages, everybody else the English ones.
3. **The language the browser asks for** — only when the region is not known,
   which is the case when the server is reached directly, without a proxy in
   front of it.

### Adding a language

A language is added in three places:

1. `src/coderagent/web/templates/<code>/` — a copy of the directory of
   `en/` with the text translated. `base.html`, `chat.html`, `settings.html`
   and `macros.html` are the files.
2. `src/coderagent/web/i18n.py` — an entry in `LANGUAGES` (the code, the name
   of the language in that language, the name in English) and the strings of
   the browser in `STRINGS`.
3. `src/coderagent/web/i18n.py` — the regions of that language in
   `REGION_LANGUAGES`, so that the visitors of those regions get it without
   asking.

A language whose templates are missing is not offered: the box in the top bar
only lists the languages that can be served, and a language that is not
served falls back to English.

The strings of `STRINGS` are the ones the browser shows while it works (the
text of the buttons, the labels of the status bar). The text of the pages
themselves is in the templates.

## The API

Everything the pages do is a plain HTTP call, so you can drive the agent from
a script. The interactive documentation is at `/api/docs`.

The endpoints that drive the agent ask for the header `X-Coder-Client: 1`:
creating, resuming and forking a session, sending a message, interrupting,
changing the mode, answering an approval, writing the configuration and
writing to the skills. A browser on another site cannot send that header
without asking the server first, and the server does not grant it, so a page
somewhere else cannot drive your agent. `curl` is not affected.

Every one of those calls also needs the word of the server: the `token` of the
address the server printed. It may come as the query parameter `?token=…`, as
the header `X-Coder-Token` or as the cookie `coder_token`. The word is in
`web.json` of the home of the agent (`~/.coderagent/web.json`, or
`$MSWEA_CODER_HOME/web.json`), so a script can read it there, and it is the
same word from one run to the next.

```bash
# the word of the server
TOKEN=$(python -c "import json,os,pathlib;home=os.environ.get('MSWEA_CODER_HOME') or pathlib.Path.home()/'.coderagent';print(json.loads((pathlib.Path(home)/'web.json').read_text())['token'])")

# a new session
curl -X POST http://127.0.0.1:8765/api/sessions \
  -H "X-Coder-Client: 1" -H "X-Coder-Token: $TOKEN" -H "Content-Type: application/json"
# => {"id":"20261108-382ff4","cwd":"/path/to/project"}

# a message
curl -X POST http://127.0.0.1:8765/api/sessions/20261108-382ff4/messages \
  -H "X-Coder-Client: 1" -H "X-Coder-Token: $TOKEN" -H "Content-Type: application/json" \
  -d '{"text": "fix the failing test"}'

# the events of the session
curl -N "http://127.0.0.1:8765/api/sessions/20261108-382ff4/stream?since=0"
```

| Method | Path | What it does |
|---|---|---|
| GET | `/api/sessions` | The sessions of the directory |
| POST | `/api/sessions` | A new session |
| GET | `/api/sessions/{id}` | One session |
| GET | `/api/sessions/{id}/events` | The whole session, read from the log |
| GET | `/api/sessions/{id}/items?since=` | The items the browser has not seen yet |
| GET | `/api/sessions/{id}/stream?since=` | The event stream (SSE) |
| GET | `/api/sessions/{id}/status` | The fields of the status bar |
| GET | `/api/sessions/{id}/metrics` | What the session cost |
| GET | `/api/sessions/{id}/changes` | The files the session changed, with their diff |
| POST | `/api/sessions/{id}/resume` | Continue a session of the log |
| POST | `/api/sessions/{id}/fork` | Copy a session |
| POST | `/api/sessions/{id}/messages` | Send a message, with its images, or run a slash command |
| POST | `/api/sessions/{id}/interrupt` | Stop the turn that is running |
| POST | `/api/sessions/{id}/mode` | Change the permission mode of the session |
| POST | `/api/approvals/{id}` | Allow, deny, always allow or auto a tool |
| GET | `/api/commands` | The slash commands |
| GET | `/api/agents` | The sub agents, with the turns they may really make |
| GET | `/api/config` | The model and the permission configuration, as the settings page sees them |
| GET | `/api/config/model/status` | The state of the model layer: the versions, the keys, the files |
| GET | `/api/config/models` | The configurations of the model layer, and the one in effect |
| PUT | `/api/config/model/active` | Make one of the configurations the one in effect |
| GET | `/api/config/routing` | The routing of the purposes, the model in effect, and the models it may choose from |
| PUT | `/api/config/routing` | Write the routing of the purposes to the user file |
| GET | `/lang/{language}` | The language of the pages, remembered in a cookie |
| GET | `/api/i18n/{language}` | The strings of a language, for a browser that switches without a reload |
| POST | `/api/layer/open` | Start the service of the model layer, and give the address of its page |
| GET | `/api/layer/ping` | The page of the layer says that it is still there |
| GET, POST | `/layer/{path}` | The page of the model layer, passed on by the agent |
| PUT | `/api/config/permissions` | Write the permission settings to the user file |
| GET | `/api/files?path=&depth=` | The entries of a directory |
| GET | `/api/file?path=` | The content of a file |
| GET | `/api/diff?path=` | The changes of the working tree |
| GET | `/api/skills` | The skills that are installed, and the ones that come with the agent |
| GET | `/api/skills/sites` | The sites of skills: one tab for each of them |
| GET | `/api/skills/sites/{site}?refresh=` | Every skill of one site; `refresh=true` fetches the site again |
| GET | `/api/skills/{name}` | One skill, with its `SKILL.md` |
| POST | `/api/skills/preview` | Download a source and show what it is |
| POST | `/api/skills/install` | Install a previewed skill |
| POST | `/api/skills/update` | Fetch the source of a skill again, and say whether it changed |
| POST | `/api/skills/registry` | The skills a registry lists |
| DELETE | `/api/skills/{name}` | Uninstall a skill |

A turn that is already running makes the next message fail with `409`. An
approval that nobody is waiting for is a `404`, and so is a session that does
not exist. A path outside the working directory is a `403`. A permission mode
that does not exist is a `400`, and so is an approval answer that is not
`allow`, `deny`, `always` or `auto`, and a routing that names `main`. A new session answers `201`, a message that was
taken answers `202`.

The body of a message is `{"text": "...", "images": ["data:image/png;base64,..."]}`.
The images are optional, and each of them is a data url of a type a provider
takes, up to 5 MB. An image that is not one is a `400`.

## Approvals

A tool that needs permission waits for you. The card in the conversation has
three buttons:

- **Allow** — this call runs.
- **Deny** — the call does not run and the model is told that you said no, so
  it can do something else.
- **Always allow** — this call runs **and a rule is written to
  `~/.coderagent/rules.yaml`**, so the same call — the same file, or the same
  command — is allowed from now on. The button says so.

From the third question of the turn on, the card has a fourth button:
**Auto**. It says: from now on the tools run and nobody is asked again. The
refusals stay — a rule that denies still denies, the plan and the read only
modes still refuse every write, and the ceilings of the session still count.
It is not the bypass mode: it does not take the guards off. The auto lasts as
long as the session, and changing the mode in the status bar turns it off.

If nobody answers, the call is denied (`ui.approval_timeout` seconds, five
minutes by default). A tool that is denied never runs.

## The security model

Read this before you put it on a network.

- **There is no authentication.** Everybody who can reach the port can read
  the sessions and the files of the working directory; to write anything they
  need the word of the server. The agent can run shell commands in the working
  directory. This is a tool for one person on one machine, the same trust you
  give the `coder` command line.
- **It listens on `127.0.0.1` by default.** `--host 0.0.0.0` prints a warning
  and serves to everybody who can reach the machine.
- **The browser cannot be tricked into it.** The endpoints that drive the agent
  need a header that a cross-site request cannot send without a permission the
  server does not give.
- **Only the page you opened can write.** The writes need the word of the
  server, and only the address the server printed has it: another program on
  the machine, and another site in the browser, do not have it.
- **The browser cannot look outside the working directory.** Every path is
  resolved and checked against the working directory and the directories in
  `permissions.include_dirs`. The rules of the user cannot widen that.
- **The key never leaves the server.** The settings page only gets
  `api_key_set` and the last four characters, and the API hands out no other
  secret. There is no endpoint that gives the key of the model: it is written
  by the page of the layer and read from the file of the layer.
- **The api key is written to the file of the layer only**
  (`~/.model-access/settings.yaml`), never to the project file that goes
  into the repository.
- **A download cannot reach into the network.** The downloads of the skills
  page only go to `https://`, and a host that points inside the network is
  refused.

## The differences from the terminal interface

| | Terminal | Browser |
|---|---|---|
| Streaming | Yes | Yes, over SSE |
| Approvals | Yes | Yes, with the same answers |
| Slash commands | Yes | Yes, the same ones |
| Pictures | `/image` | The `+` button, or a paste |
| The model configuration | A text file | The page of the layer (`model-access web`) |
| The files of the project | The tools of the agent | A tree on the left |
| The cost | `/cost` | The status bar, and `/cost` |

The core is the same: the same sessions, the same event log, the same tools,
the same permissions. A session started in the browser can be continued in the
terminal with `coder --resume <id>`, and the other way round.

What the browser does not have yet: the terminal interface can pick the answer
of an approval with the arrow keys, and it can fold a long output away. The
browser shows everything.

## Known gaps

- The stream ends when the turn ends. A turn that says nothing for a long
  time keeps the connection open, but the browser has to reconnect after every
  turn.
- The changed files come from the checkpoints of the session. A file that was
  changed without a checkpoint is not in the list.
- Each session gets its own MCP server threads. The servers are only started
  when a session runs its first turn, but a lot of sessions means a lot of
  threads.

If the port is taken, the server says so and stops; start it on another one
with `--port`.

## FAQ

**"`api_key_set` is false on the settings page"**
The key really is not there: not in the configuration file, and not in the
environment under the name of the provider (`DEEPSEEK_API_KEY` and the like).
The provider of the model decides which variable is looked at — `openai/…`
looks at `OPENAI_API_KEY`. The page shows the provider it worked out and where
the key comes from.

**"I changed the settings and nothing happened"**
They apply to a **new** session. The session you are in still runs with the
configuration the server started with; use `/model <name>` to switch right
away.

**"An endpoint answers 403"**
Either the header `X-Coder-Client: 1` is missing — the browser sends it by
itself — or the word of the server is missing: a page that was opened without
the address the server printed may read but not write, and says so under the
permission mode. Open the printed address once, and the word is remembered.

**"Sending a message answers 409"**
The session is busy running a turn. Wait for it, or stop it first with
`POST /api/sessions/{id}/interrupt`.

**"Reading a file answers 403"**
The path is outside the working directory. Change the path, or add the
directory to `permissions.include_dirs`.

**"The page is empty / cannot be reached"**
The server is not running, or the port is not 8765. The line
`coder web: http://…` in the terminal is the address.

**"Starting it says cannot listen on 127.0.0.1:8765"**
Another program has the port — usually a `coder web` that was not closed. The
server says so and stops; use another one: `--port 8766`.

**"The answer is shown twice"**
That was the front end of the older versions; it is fixed: the streaming
bubble is replaced by the whole message that follows it.

**"The stream broke after a turn"**
The stream of the events ends with the turn, and the browser reopens it with
the new `since`; nothing is lost in between. A turn that says nothing for a
long time keeps the stream open.
