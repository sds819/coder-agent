# coding agent

> 英文版：[README.md](https://github.com/sds819/coder-agent/blob/main/README.md)

[![Docs](https://img.shields.io/badge/Docs-green?style=for-the-badge&logo=materialformkdocs&logoColor=white)](https://github.com/sds819/coder-agent/tree/main/docs)
[![PyPI](https://img.shields.io/pypi/v/coder-agent?style=for-the-badge&logo=pypi&logoColor=white)](https://pypi.org/project/coder-agent/)

`coder` 是一个交互式 coding agent：它读代码、写代码、跑命令，然后告诉你它改了什么。
它能跑在终端里，**也能**跑在浏览器里，还是一个能当库用的东西。

```bash
pip install coder-agent
cd my-project

coder                        # 终端界面
coder web                    # 同一个 agent，跑在浏览器里
coder eval path/to/suite     # 拿一个任务集跑这个 agent
```

要 Python 3.10 或更新的版本。包装进你自己的环境里——操作系统管着的那个系统 Python
不让人往里装（`externally-managed-environment`）：

```bash
python3 --version           # 3.10 或更新的版本
python3 -m venv .venv
source .venv/bin/activate
pip install coder-agent
```

`uv tool install coder-agent` 和 `pipx install coder-agent` 一步就装好，
`coder` 直接在 path 上。

这个包已经发到 PyPI 上，现在的版本是 `0.5.0`。想跟着仓库走（那样要装 `git`）：
`pip install "coder-agent @ git+https://github.com/sds819/coder-agent"`。

### 升级

这个包不会自己更新——把它装上的那个安装器负责升级：

```bash
pip install --upgrade coder-agent       # 自己建的 venv
uv tool upgrade coder-agent             # uv tool 装的
pipx upgrade coder-agent                # pipx 装的
```

`coder --version` 说 path 上是哪个版本，会话里的 `/status` 也说，浏览器的面板上
同样说。

技能是另一回事：随包来的技能跟着包变，从注册处装来的技能由技能页上的
**检查更新**按钮更新，你自己写的技能是你的——没人动它。插件没有自己的更新
机制：它是在 path 上被找到的，靠名字信任。

### 0.5.0 有什么新的

- **用户的问题能写好几行**——enter 发送，ctrl+enter（或者 alt+enter）换行，终端和浏览器都是
  这样。终端里换成了一个自己的文本框，旧的输入框里的路径补全还在；`ctrl+j` 也换行，
  给那些不讲 kitty 协议的终端用。
- **页面上的下拉框就是浏览器自己的**——选项的列表在字段下面打开，选项的说明留在选项的
  title 里。等答案的问题仍然在屏幕中间问。
- **对话里的气泡长得像聊天软件**——问题在左边，旁边有一个记号；agent 的回答在右边。
- **main 就是当前生效的模型**——routing 里不能给 main 指定模型：模型页上 main 那一行不是
  下拉框，它显示当前生效的模型，跟着"用这个"的选择走。
- **服务器重新起来之后页面还能写**——服务器的暗号不再每次都变，浏览器里的页面照样能用。
  不能写的页面会在权限模式下面写明原因，并请你去用服务器打印出来的地址。
- **一个目录下的会话怎么写路径都能找到**——一个点和它代表的目录是同一个目录，默认的
  `coder web` 的历史因此能在页面里看到。
- **模型没说出颜色的时候探测会再问一次**——能看图却没说出颜色的模型，会在被记成"看不见
  图片的模型"之前再问一次。

[发布说明](https://github.com/sds819/coder-agent/releases/tag/v0.5.0)里有全部内容。

## 它能做什么

**工具。** 十四个内置工具：`read`、`write`、`edit`、`multi_edit` 和 `apply_patch` 改文件；
`glob`、`grep` 和 `ls` 找代码；`bash`、`bash_output` 和 `bash_kill` 跑命令（也能放后台跑）；
`todo_write` 记任务清单；`task` 起一个子 agent；`skill` 加载技能。

**权限。** 五种模式：`default`（凡是会改动东西的都问）、`acceptEdits`（写文件直接过，其余
还是问）、`plan` 和 `readonly`（什么都不改）以及 `bypass`（什么都不问）。规则写在
`~/.coderagent/rules.yaml`（你的）和 `.coderagent/rules.yaml`（项目的）里；`deny` 永远压过
`allow`。

**会话。** 每个会话都有一份事件日志，所以它能被续接（`coder --resume`）、分叉（`/fork`）、
回退（`/rewind`）和导出（`coder export`）；会话的轨迹还能发给 OpenTelemetry 采集器。
浏览器里开的会话能在终端里接着跑，反过来也一样。

**上下文。** 对话到预算的 80% 会被压缩；摘要留着目标、发现、决定、动过的文件和还没解决的问题。
一轮结束前按顺序过三道闸门：`Stop` hook、项目的 `verify.commands`、输出 schema。

**记忆。** 项目把记忆写在 `.coderagent/memory/*.md`，你自己的偏好写在 `~/.coderagent/CLAUDE.md`，
`/init` 给仓库写一份 `AGENTS.md`。

**子 agent 和路由。** `task` 起一个子 agent（`code-explorer`、`verifier`、`refactorer`，
还有你自己写的）。不同的活可以用不同的模型：`main`、`cheap`、`strong`、`summarize`、
`reflect` 和 `review`。

**扩展。** 九个事件上的 hook（`PreToolUse`、`PostToolUse`、`UserPromptSubmit`、`Stop`、
`SessionStart`、`SessionEnd`、`SubagentStop`、`PreCompact`、`PostCompact`）、MCP server、插件、
技能和自定义 slash 命令。

**沙箱。** 命令可以跑在 `local`、`docker`、`singularity`、`bubblewrap`、`contree`
或者 SWE-ReX（`swerex_docker`、`swerex_modal`）里。

**35 个 slash 命令**（`/model`、`/mode`、`/plan`、`/review`、`/diff`、`/cost`、
`/context`、`/compact`、`/resume`、`/fork`、`/agents`、`/permissions`、`/hooks`、`/sandbox` 等）——
浏览器里是同一套。

**网页版。** `coder web` 提供聊天页、设置页（模型层的状态和权限表单）、文件树和这一轮改动的 diff。
每个动作都是普通 HTTP 调用，所以脚本也能驱动它；API 文档在 `/api/docs`。

**评测。** `coder eval <suite>` 拿一个任务集跑 agent，并报告每个任务的结果；
`coder eval-compare` 比对两份报告，指出哪些任务退化了。

> **警告**
>
> 网页版**没有认证**：能访问端口的人就能驱动 agent 在当前目录里跑命令，所以默认只听 `127.0.0.1`。

## 模型

模型走 [litellm](https://github.com/BerriAI/litellm)，所以 litellm 支持的模型都能用，只要带上
厂商前缀（`anthropic/…`、`deepseek/…`）。厂商的 key 从环境变量读（`ANTHROPIC_API_KEY`、
`OPENAI_API_KEY` 等），或者从 `~/.coderagent/.env` 读。

```bash
coder -m deepseek/deepseek-flash --task "修好那个失败的测试"
```

模型可以在终端和终端界面里配置，两处写的是同一个文件：模型层自己的设置文件
（`~/.model-access/settings.yaml`），agent 从那儿读。浏览器只显示这一层的状态，不写它：
写它的是层自己的那一页（`model-access web`）。

```bash
coder model                                                   # 看看当前生效的设置
coder model --name deepseek/deepseek-flash --max-retries 3    # 把设置写下来
coder model --test                                            # 试一下这个模型
```

试一下和写下来是两件事：`--test` 什么都不写，写下来也不等试的结果——暂时还不好用的配置也值得
先写下来，等下再修。终端界面里也是这三步（`/model name=… base=… key=… retries=…`、
`/model --test`、`/model --save`）。

**cc-switch。** agent 会读 [cc-switch](https://github.com/farion1231/cc-switch) 给 Claude Code
和 Codex 写的那些文件，所以中转站只配一次：你自己没写端点和钥匙的时候，它们就从那儿来。

**图片。** 把图片发给一个谁也不了解它能不能看的模型时，agent 会问它一次——发一张纯色的图，
问它是什么颜色——然后把答案写进你自己的配置文件。下一次配置里已经有答案了，就不再问。
看不到图片的模型会被直接拒绝这一轮，而不是编一个答案出来。

## 文档

`docs/usage` 里：

* [快速开始](docs/usage/coderagent_quickstart.md)——装上、配置模型、跑第一轮
* [功能](docs/usage/coderagent_features_zh.md)——一页看完所有功能，外加你可能撞到的报错
* [网页版](docs/usage/coderagent_web_zh.md)——聊天页、设置页、HTTP API、安全模型
* [命令](docs/usage/coderagent_commands_zh.md)——全部 slash 命令
* [子 agent](docs/usage/coderagent_subagents_zh.md)——子 agent 和模型路由
* [Hooks](docs/usage/coderagent_hooks_zh.md)——九个事件上的 hook
* [沙箱](docs/usage/coderagent_sandbox_zh.md)——命令跑在哪里
* [评测](docs/usage/coderagent_eval_zh.md)——任务集、报告和对比
* [记忆](docs/usage/coderagent_memory.md)——项目记忆和你的偏好
* [技能](docs/usage/coderagent_skills.md)——agent 能加载的技能
* [插件](docs/usage/coderagent_plugins.md)——扩展它的插件
* [MCP server](docs/usage/coderagent_mcp.md)——别的 server 带来的工具
* [会话的轨迹](docs/usage/coderagent_export.md)——导出轨迹，发给采集器

英文的文档：

* [Quick start](docs/usage/coderagent_quickstart.md)
* [Features](docs/usage/coderagent_features.md)
* [The web interface](docs/usage/coderagent_web.md)
* [Commands](docs/usage/coderagent_commands.md)
* [Sub agents](docs/usage/coderagent_subagents.md)
* [Hooks](docs/usage/coderagent_hooks.md)
* [Plugins](docs/usage/coderagent_plugins.md)
* [Sandbox](docs/usage/coderagent_sandbox.md)
* [Evals](docs/usage/coderagent_eval.md)
* [Model routing](docs/usage/coderagent_routing.md)
* [MCP servers](docs/usage/coderagent_mcp.md)
* [The trace of a session](docs/usage/coderagent_export.md)

想看它是怎么设计出来的，去 `docs/design`：

* [架构](docs/design/coding-agent-architecture.md)——层次、模块、接口、关键决定
* [设计逻辑](docs/design/coderagent-design-logic.md)——它为什么长成这样：承重的决定、不变量、取舍
* [答问录](docs/design/coderagent-answers.md)——关于这个 agent 的 41 个问题和答案

## 有问题

* **哪儿坏了**：[提一个 bug](https://github.com/sds819/coder-agent/issues/new/choose)——模板里会问
  报错信息和复现步骤。最近一次会话的日志在 `~/.coderagent/sessions`（`coder export` 能导出来）。
* **报错看不懂**：[功能](docs/usage/coderagent_features_zh.md)里每一节都有「出错了怎么办」。
* **想问个问题**：[提一个问题](https://github.com/sds819/coder-agent/issues/new/choose)，或者到
  [Discord](https://discord.gg/AVEFbBn2rH) 上说。

## 来历

这个 agent 派生自 [mini-swe-agent](https://github.com/SWE-agent/mini-swe-agent)——那个最小的 AI 软件工程
智能体，起步的分支是 https://github.com/sds819/mini-swe-agent。跟着一起过来的是 litellm 的模型层、
那些沙箱环境（Docker、Singularity、bubblewrap、contree、SWE-ReX）、配置加载器、Jinja2 的 prompt 与
observation 模板，以及 `MSWEA_` 开头的名字。其余的——agent 的循环、工具系统和权限层、会话和事件日志、
上下文引擎和它的压缩、记忆、子 agent 和模型路由、扩展（hook、MCP、插件、技能）、终端界面、网页界面
和评测工具——都是新的。mini-swe-agent 有一件事这个 agent 故意不做：用线性历史加一个 `bash` 工具跑
所有命令；恰恰因为这两点，才有了工具系统和权限层。

上游以 MIT 许可发布，其版权声明保留在
[THIRD_PARTY_LICENSES/mini-swe-agent-LICENSE](THIRD_PARTY_LICENSES/mini-swe-agent-LICENSE) 里。

mini-swe-agent 本身是 SWE-agent 团队的研究项目。如果你觉得那部分有用，请在你的工作里引用
[SWE-agent 的论文](https://arxiv.org/abs/2405.15793)：

```bibtex
@inproceedings{yang2024sweagent,
  title={{SWE}-agent: Agent-Computer Interfaces Enable Automated Software Engineering},
  author={John Yang and Carlos E Jimenez and Alexander Wettig and Kilian Lieret and Shunyu Yao and Karthik R Narasimhan and Ofir Press},
  booktitle={The Thirty-eighth Annual Conference on Neural Information Processing Systems},
  year={2024},
  url={https://arxiv.org/abs/2405.15793}
}
```
