# The coding agent

> 中文版：[README_zh.md](https://github.com/sds819/coder-agent/blob/main/README_zh.md)

[![Docs](https://img.shields.io/badge/Docs-green?style=for-the-badge&logo=materialformkdocs&logoColor=white)](https://github.com/sds819/coder-agent/tree/main/docs)
[![PyPI](https://img.shields.io/pypi/v/coder-agent?style=for-the-badge&logo=pypi&logoColor=white)](https://pypi.org/project/coder-agent/)

`coder` is an interactive coding agent: it reads the code, writes the code, runs
the commands and tells you what it changed. It runs in the terminal **and** in
the browser, and it is a library too.

```bash
pip install coder-agent
cd my-project

coder                        # the terminal interface
coder web                    # the same agent in the browser
coder eval path/to/suite     # run a task suite against the agent
```

Python 3.10 or newer is needed. The package goes into an environment of your
own — a system Python that the operating system manages refuses to be written
to (`externally-managed-environment`):

```bash
python3 --version           # 3.10 or newer
python3 -m venv .venv
source .venv/bin/activate
pip install coder-agent
```

`uv tool install coder-agent` and `pipx install coder-agent` do the same in one
step and put `coder` on the path.

The package is on PyPI, the current version is `0.5.0`. To follow the
repository instead (`git` is needed for that):
`pip install "coder-agent @ git+https://github.com/sds819/coder-agent"`.

### Upgrading

The package does not update itself — the installer that put it there updates
it:

```bash
pip install --upgrade coder-agent       # a venv of your own
uv tool upgrade coder-agent             # a uv tool
pipx upgrade coder-agent                # a pipx tool
```

`coder --version` says which version is on the path, `/status` says it inside a
session and the panel of the browser says it too.

The skills are a thing of their own: the ones that came with the package change
with the package, the ones that were installed from a registry are updated by
the **Check for an update** button of the skill page, and the ones you wrote
yourself are yours — nothing touches them. The plugins have no update of their
own: they are found on the path and trusted by name.

### What's new in 0.5.0

- **The question of the user takes many lines** — the enter sends it and the ctrl+enter (the
  alt+enter) breaks the line, in the terminal and in the browser. The terminal gets a text area of
  its own that keeps the path completion of the old input, and `ctrl+j` breaks the line as well,
  for the terminals that do not speak the kitty protocol.
- **The dropdowns of the page are the ones of the browser** — the list of the choices opens under
  the field, and the note of a choice stays in the title of the option. The questions that wait
  for an answer still ask in the middle of the screen.
- **The bubbles of the chat look like the messengers** — the question is on the left with a mark
  beside it, and the answer of the agent on the right.
- **The main model is the model in effect** — the routing may not name a model for `main`: the row
  of `main` on the page of the models is not a dropdown, it shows the model that is in effect and
  follows the choice of "use this one".
- **The page may write again when the server is started anew** — the word of the server does not
  change between the runs, so the page in the browser keeps working. A page that may not write
  says so under the permission mode, and it asks for the address the server printed.
- **The sessions of a directory are found however the path is written** — a dot and the directory
  it stands for are the same directory, so the history of the default `coder web` shows up in the
  page.
- **The probe asks again when the model misses the color** — a model that may see the picture but
  misses its color is asked once more, before it is written down as a model that does not see
  pictures.

[The release notes](https://github.com/sds819/coder-agent/releases/tag/v0.5.0) have the rest.

## What it does

**Tools.** Fourteen built-ins: `read`, `write`, `edit`, `multi_edit` and `apply_patch` to change
files; `glob`, `grep` and `ls` to find code; `bash`, `bash_output` and `bash_kill` to run commands
(also in the background); `todo_write` to keep a task list; `task` to spawn a sub agent; `skill`
to load a skill.

**Permissions.** Five modes: `default` (everything that changes something asks), `acceptEdits`
(writes pass, the rest still asks), `plan` and `readonly` (nothing is changed) and `bypass`
(nothing asks). Rules live in `~/.coderagent/rules.yaml` (yours) and `.coderagent/rules.yaml`
(the project's); a `deny` always wins over an `allow`.

**Sessions.** Every session has an event log, so it can be resumed (`coder --resume`), forked
(`/fork`), rewound (`/rewind`) and exported (`coder export`). The trace of a session can be sent to
an OpenTelemetry collector. A session started in the browser can be continued in the terminal, and
the other way round.

**Context.** The conversation is compacted when it reaches 80% of the budget; the summary keeps
the goal, the findings, the decisions, the files that were touched and the open questions. Before
a round ends, three gates are checked in order: a `Stop` hook, the `verify.commands` of the
project, and the output schema.

**Memory.** The project writes `.coderagent/memory/*.md`, your own preferences live in
`~/.coderagent/CLAUDE.md`, and `/init` writes an `AGENTS.md` for the repository.

**Subagents and routing.** `task` spawns a sub agent (`code-explorer`, `verifier`, `refactorer`
and your own). Different jobs can use different models: `main`, `cheap`, `strong`, `summarize`,
`reflect` and `review`.

**Extensions.** Hooks on nine events (`PreToolUse`, `PostToolUse`, `UserPromptSubmit`, `Stop`,
`SessionStart`, `SessionEnd`, `SubagentStop`, `PreCompact`, `PostCompact`), MCP servers, plugins,
skills and custom slash commands.

**Sandboxes.** The commands can run in `local`, `docker`, `singularity`, `bubblewrap`, `contree`
or SWE-ReX (`swerex_docker`, `swerex_modal`).

**35 slash commands** in the terminal (`/model`, `/mode`, `/plan`, `/review`, `/diff`, `/cost`,
`/context`, `/compact`, `/resume`, `/fork`, `/agents`, `/permissions`, `/hooks`, `/sandbox`, …)
— the same set in the browser.

**The web interface.** `coder web` serves a chat page, a settings page (the state of the model
layer and the permissions as a form), a file tree and the diffs of the session. Every action is
a plain HTTP call, so the browser can be driven by a script too; the API docs are at `/api/docs`.

**Evaluation.** `coder eval <suite>` runs a task suite against the agent and reports what the
agent did with every task; `coder eval-compare` diffs two reports and names the regressions.

> [!WARNING]
> The browser interface has **no authentication**: everybody who can reach the port can drive the agent and run
> shell commands in the working directory. Keep it on `127.0.0.1`.

## The model

The models go through [litellm](https://github.com/BerriAI/litellm), so every model that litellm
supports works — with the name of the provider in front of it (`anthropic/…`, `deepseek/…`). The
key of the provider is read from the environment (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, …) or
from `~/.coderagent/.env`.

```bash
coder -m deepseek/deepseek-flash --task "fix the failing test"
```

The model is configured in the terminal and in the terminal interface. Both write the same file,
the one of the model layer (`~/.model-access/settings.yaml`), and the agent reads it from there.
The browser shows the state of that layer and writes nothing: the page that writes it is the one
of the layer (`model-access web`).

```bash
coder model                                                   # show the settings in effect
coder model --name deepseek/deepseek-flash --max-retries 3    # write them down
coder model --test                                            # try the model out
```

The try-out and the writing are two steps: `--test` never writes anything, and the writing never
waits for the try-out — a configuration that does not work yet is worth writing down, to be fixed
later. The terminal interface has the same three steps (`/model name=… base=… key=… retries=…`,
`/model --test`, `/model --save`).

**cc-switch.** The agent reads the files that [cc-switch](https://github.com/farion1231/cc-switch)
writes for Claude Code and for Codex, so the relay is configured in one place: the endpoint and
the key come from there when your own configuration does not say.

**Pictures.** When a picture is sent to a model nobody knows anything about, the agent asks it
once — with a picture of one color and the question what color it is — and writes the answer to
your own configuration file. The next time the configuration says it, and the model is never asked
again. A model that cannot take pictures is refused the turn, instead of making up an answer.

## Read more

In `docs/usage`:

* [Quick start](docs/usage/coderagent_quickstart.md) — install it, set the model, run the first round (中文)
* [Everything `coder` can do](docs/usage/coderagent_features.md) — one page, every feature, with the errors you may hit
* [The web interface](docs/usage/coderagent_web.md) — the chat page, the settings page, the HTTP API, the security model
* [The commands](docs/usage/coderagent_commands.md) — every slash command
* [Sub agents](docs/usage/coderagent_subagents.md) — sub agents and their own models
* [Hooks](docs/usage/coderagent_hooks.md) — hooks on nine events
* [The sandbox](docs/usage/coderagent_sandbox.md) — where the commands run
* [The eval harness](docs/usage/coderagent_eval.md) — task suites, reports, comparisons
* [Model routing](docs/usage/coderagent_routing.md) — which model does which job
* [Memory](docs/usage/coderagent_memory.md) — project memory and your preferences
* [Skills](docs/usage/coderagent_skills.md) — the skills the agent may load
* [Plugins](docs/usage/coderagent_plugins.md) — the plugins that extend it
* [MCP servers](docs/usage/coderagent_mcp.md) — the tools other servers bring
* [The trace of a session](docs/usage/coderagent_export.md) — export the trace, send it to a collector

And if you want to know how it was designed, see `docs/design`:

* [The architecture](docs/design/coding-agent-architecture.md) — the layers, the modules, the interfaces, the key decisions
* [The design logic](docs/design/coderagent-design-logic.md) — why it grew this way: the load-bearing decisions, the invariants, the trade-offs
* [The questions and their answers](docs/design/coderagent-answers.md) — 41 questions about the agent, answered

## Questions

* **Something is broken.** [Open a bug report](https://github.com/sds819/coder-agent/issues/new/choose) — the
  template asks for the error message and how to reproduce it. The log of the last session is in
  `~/.coderagent/sessions` (`coder export` writes it out).
* **An error you do not understand.** [Everything `coder` can do](docs/usage/coderagent_features.md) has a
  "When something goes wrong" section for every part of the agent.
* **A question.** [Open a question](https://github.com/sds819/coder-agent/issues/new/choose) or ask on
  [Discord](https://discord.gg/AVEFbBn2rH).

<a id="chinese"></a>

### 中文

这份 README 有中文版，文档也有中文的：

* [中文版 README](https://github.com/sds819/coder-agent/blob/main/README_zh.md)——整篇中文的这份介绍
* [快速开始](docs/usage/coderagent_quickstart.md)——装上、配置模型、跑第一轮
* [功能](docs/usage/coderagent_features_zh.md)——一页看完所有功能，外加你可能撞到的报错
* [网页版](docs/usage/coderagent_web_zh.md)——聊天页、设置页、HTTP API、安全模型
* [命令](docs/usage/coderagent_commands_zh.md)——全部 slash 命令
* [子 agent](docs/usage/coderagent_subagents_zh.md)——子 agent 和模型路由
* [Hooks](docs/usage/coderagent_hooks_zh.md)——九个事件上的 hook
* [沙箱](docs/usage/coderagent_sandbox_zh.md)——命令跑在哪里
* [评测](docs/usage/coderagent_eval_zh.md)——任务集、报告和对比

## Where it comes from

This agent descends from [mini-swe-agent](https://github.com/SWE-agent/mini-swe-agent),
the minimal AI software engineering agent, starting from the branch at
https://github.com/sds819/mini-swe-agent. What came along with it is the model layer of litellm,
the sandbox environments (Docker, Singularity, bubblewrap, contree, SWE-ReX), the configuration
loader, the Jinja2 prompt and observation templates, and the `MSWEA_` names. Everything else — the
agent loop, the tool system and the permission layer, the sessions and the event log, the context
engine and its compaction, the memory, the sub agents and the model routing, the extensions (hooks,
MCP, plugins, skills), the terminal interface, the web interface and the evaluation harness — is new.
The one thing mini-swe-agent did that this agent deliberately does not do is run a linear history
with a single `bash` tool: both of those are why the tool system and the permission layer exist.

Upstream is MIT-licensed and its copyright notice is retained in
[THIRD_PARTY_LICENSES/mini-swe-agent-LICENSE](THIRD_PARTY_LICENSES/mini-swe-agent-LICENSE).

mini-swe-agent itself is a research project of the SWE-agent team. If you found that work helpful,
please consider citing the [SWE-agent paper](https://arxiv.org/abs/2405.15793) in your work:

```bibtex
@inproceedings{yang2024sweagent,
  title={{SWE}-agent: Agent-Computer Interfaces Enable Automated Software Engineering},
  author={John Yang and Carlos E Jimenez and Alexander Wettig and Kilian Lieret and Shunyu Yao and Karthik R Narasimhan and Ofir Press},
  booktitle={The Thirty-eighth Annual Conference on Neural Information Processing Systems},
  year={2024},
  url={https://arxiv.org/abs/2405.15793}
}
```
