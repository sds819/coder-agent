# 快速开始

本页用最短的路径把 `coder`（本仓库里的交互式 coding agent）跑起来，并说明日常怎么用它。

- [安装](#install)
- [升级](#upgrade)
- [配置模型和 API key](#model)
- [第一次会话](#first-session)
- [也可以在浏览器里跑](#web)
- [不用终端的用法](#headless)
- [权限：agent 改文件前要问你](#permissions)
- [常用命令](#commands)
- [给项目写一份配置](#config)
- [扩展：子 agent、skills、命令](#extensions)
- [会话与花费](#sessions)
- [常见问题](#faq)

## 安装 {#install}

要 Python 3.10 或更新的版本；从仓库装还要有 `git`。

```bash
pip install coder-agent
```

包装进你自己的环境里：操作系统管着的那个系统 Python 不让人往里装
（`externally-managed-environment`）。

```bash
python3 --version           # 3.10 或更新的版本
python3 -m venv .venv
source .venv/bin/activate
pip install coder-agent
```

这就是全部的安装步骤。想跟着仓库走：
`pip install "coder-agent @ git+https://github.com/sds819/coder-agent"`。

要改代码就在克隆里干活：

```bash
git clone https://github.com/sds819/coder-agent.git
cd coder-agent
pip install -e ".[full]"
```

用 `uv` 或 `pipx` 的话，这个包会变成 path 上的一个命令：

```bash
uv tool install coder-agent
pipx install coder-agent
```

在 conda 环境里：

```bash
conda create -n coder-agent python=3.11
conda activate coder-agent
pip install coder-agent
```

### 可选依赖 {#extras}

| extra | 装什么 |
|---|---|
| 不装 | agent 本身：litellm、textual、typer、fastapi、uvicorn |
| `mcp` | MCP 服务器 |
| `sandbox` | 远端的沙箱：swe-rex、modal、boto3、contree-sdk |
| `web` | 网页版的模板：jinja2 |
| `full` | 一切：`dev` + `sandbox` + `mcp` |

```bash
pip install "coder-agent[full]"
```

### 装完有哪些文件 {#files}

| 文件 | 是什么 |
|---|---|
| `~/.coderagent/config.yaml` | 用户的配置：模型、权限、hook |
| `~/.coderagent/.env` | 模型的 key，每次启动都会读 |
| `~/.coderagent/rules.yaml` | 用户的权限规则 |
| `~/.coderagent/CLAUDE.md` | 让 agent 记住的关于你的事 |
| `<项目>/.coderagent/config.yaml` | 项目的配置 |
| `<项目>/.coderagent/rules.yaml` | 项目的权限规则 |

只有模型的 key 是必须写的，其余都有默认值。`MSWEA_CODER_HOME` 能把上面这一整套
挪到别的目录。

### 装完检查一下 {#verify}

```bash
coder --help
coder --list
```

装完有一个命令：

| 命令 | 是什么 |
|---|---|
| `coder` | 交互式 coding agent，本页的主角 |

`coder` 在真终端里开界面，不在终端里就跑一轮然后回答。

## 升级 {#upgrade}

这个包不会自己更新——把它装上的那个安装器负责升级：

```bash
pip install --upgrade coder-agent       # 自己建的 venv
uv tool upgrade coder-agent             # uv tool 装的
pipx upgrade coder-agent                # pipx 装的
```

用 `pip install -e` 装在克隆里的，改的是 `git pull`。

path 上是哪个版本，三处会说：`coder --version`、会话里的 `/status`、浏览器的面板。

技能是另一回事：

| 技能 | 怎么更新 |
|---|---|
| 随包来的 | 跟着包 |
| 从注册处装来的 | 技能页上的**检查更新**按钮 |
| 你自己写的 | 不更新——它是你的 |

插件没有自己的更新机制：它是在 path 上被找到的，靠名字信任。

## 配置模型和 API key {#model}

模型走 [litellm](https://github.com/BerriAI/litellm)，所以任何 litellm 支持的模型都能用。厂商前缀可以写（`anthropic/…`、`deepseek/…`），也可以不写，见下面「模型名怎么写」。

API key 从环境变量读，名字就是厂商的名字：`ANTHROPIC_API_KEY`、`OPENAI_API_KEY`、`DEEPSEEK_API_KEY`、`OPENROUTER_API_KEY`……厂商前缀就是路由，见下面的表。

有三种写法，任选一种：

```bash
# 1. 写进全局 .env（推荐，一次搞定，所有会话都能用）
echo 'ANTHROPIC_API_KEY=sk-...' >> ~/.coderagent/.env
echo 'MSWEA_MODEL_NAME=anthropic/claude-sonnet-4-5' >> ~/.coderagent/.env

# 2. 当前 shell 的环境变量（重启 shell 就没了）
export ANTHROPIC_API_KEY=sk-...
export MSWEA_MODEL_NAME=anthropic/claude-sonnet-4-5

# 3. 命令行直接指定
coder -m deepseek/deepseek-flash --task "..."
```

全局 `.env` 在 `~/.coderagent/.env`。mini-swe-agent 以前用的那个文件也读
（Linux 上是 `~/.config/mini-swe-agent/.env`，macOS 上是
`~/Library/Application Support/mini-swe-agent/.env`）：两个都读，coding agent 的那份优先。

模型的优先级是：**命令行 `-c` > 模型层的文件（`~/.model-access/settings.yaml`）> 用户级的
`~/.coderagent/config.yaml` > 项目级的 `.coderagent/config.yaml` > 环境变量 `MSWEA_MODEL_NAME`
> 内置默认值**。没配置时默认用 `anthropic/claude-sonnet-4-5`。

只有模型的名字是例外：用户级文件里的 `model.model_name` 是用户选的那个
（可以是模型层的一个配置的名字），它压过模型层文件里的名字；
其余的参数——地址、key、附加参数——还是模型层的文件说了算。

### 把模型写下来 {#model-write}

模型的设置不由 agent 写：它们住在模型层自己的文件里
（`~/.model-access/settings.yaml`），写它们的是模型层（`model-access web`）。
agent 读那个文件，把它当成自己配置里的一层。

agent 只写一个东西：模型的名字（`~/.coderagent/config.yaml` 的 `model.model_name`）。
那个名字可以是模型层的一个配置的名字——用模型的时候，模型层把它解析成模型、
地址和 key。模型层的文件自己一个字节都不动。

终端里能看，也能试：

```bash
coder model          # 看现在的设置
coder model --test   # 试试这些设置好不好使
coder models         # 模型层知道的那些配置，还有生效的那一个
```

试试什么也不写；试试失败时退出码是 1，脚本能看出来。`coder models` 还会给出
选配置的那一页的地址（服务在跑的时候）。

终端界面里的 `/model` 有同样的两件事：看设置，`/model --test` 试试。
`/models` 列出模型层的配置，还有生效的是哪一个。网页上的设置页不写模型：
那里只显示这一层的状态；选生效哪一个，是模型页（`/models`）的事。

### 换别的厂商 {#providers}

litellm 支持的模型都能用，key 从同名环境变量读：

| 模型名 | 厂商 | 环境变量 |
|---|---|---|
| `anthropic/claude-sonnet-4-5` | Anthropic | `ANTHROPIC_API_KEY` |
| `openai/gpt-4o` | OpenAI | `OPENAI_API_KEY` |
| `deepseek/deepseek-flash` | DeepSeek | `DEEPSEEK_API_KEY` |
| `dashscope/qwen3-coder-plus` | 阿里（DashScope） | `DASHSCOPE_API_KEY` |
| `moonshot/kimi-k2.5` | 月之暗面 | `MOONSHOT_API_KEY` |
| `minimax/minimax-m2` | MiniMax | `MINIMAX_API_KEY`（外加 `MINIMAX_API_BASE`） |
| `openrouter/qwen/qwen3-coder` | OpenRouter | `OPENROUTER_API_KEY` |

### 模型名怎么写 {#model-name}

模型名有三种写法，都是同一个模型：

```bash
coder -m openai/MiniMax-M2.7 --task "..."   # 厂商写在前面
coder -m openai:MiniMax-M2.7 --task "..."   # 同一个意思，用冒号
coder -m MiniMax-M2.7 --task "..."          # 不写厂商
```

调谁按这个顺序来定：

1. **名字里带了厂商**——它说了算。`openai/MiniMax-M2.7` 和 `openai:MiniMax-M2.7` 是一样的。
   冒号只有前面是认识的厂商才算数，所以 `ft:gpt-4o:acme` 还是一个名字。
2. **接口地址说是哪种协议**——地址里有 `anthropic` 就是 Anthropic 那套，其它地址都是
   OpenAI 兼容的那套（大多数厂商和中转站都讲它）。
3. **模型系列说是哪家**——`gpt-`、`o1`、`o3`、`o4` 是 OpenAI，`claude` 是 Anthropic，
   `gemini` 是 Google，`deepseek` 是 DeepSeek，`grok` 是 xAI，`qwen` 是 DashScope，
   `kimi` 是月之暗面，`minimax` 是 MiniMax，`mistral` 是 Mistral，`command` 是 Cohere，
   `sonar` 是 Perplexity。
4. **谁也不认识**——名字原样留着，litellm 自己说是缺了什么。

配置文件里的名字不会被偷偷改掉：文件里写什么就是什么，解析是在调用的时候做的。
网页上会显示算出来的厂商，终端里的 `/model <名字>` 会回答会话真正调用的名字。

```bash
export DASHSCOPE_API_KEY=sk-...
coder -m dashscope/qwen3-coder-plus --task "..."

export MOONSHOT_API_KEY=sk-...
coder -m moonshot/kimi-k2.5 --task "..."

export MINIMAX_API_KEY=...
export MINIMAX_API_BASE=https://api.minimax.io/v1
coder -m minimax/minimax-m2 --task "..."
```

三个坑：

- **`qwen/` 不是厂商。** 千问在 `dashscope/` 下（`qwen_ai_platform/` 是它的旧名）。`qwen/` 是模型系列的名字，不是路由。
- **上下文窗口按模型名查表**：`qwen` 32k、`deepseek` 64k、`kimi` 256k、`minimax` 200k、`claude` 200k、`gpt-` 128k、`gemini` 1M。遇到新模型或表里没有的系列，自己写：`context.context_window: 262144`。
- **模型必须支持工具调用（tool calling）**，否则用不了。系列里的小模型常常不支持，只在 `model.routing.cheap` 里用它们。

混用厂商时用路由分层：主力模型干活，便宜模型做杂活。

```yaml
model:
  model_name: dashscope/qwen3-coder-plus
  routing:
    cheap: moonshot/kimi-k2.5
    summarize: moonshot/kimi-k2.5
```

## 第一次会话 {#first-session}

```bash
cd my-project
coder
```

界面顶部是状态栏：模型、上下文用量、本次会话花了多少钱、当前目录、沙箱、权限模式。

直接说人话就行：

```
fix the failing test in tests/test_parser.py
```

agent 会自己读代码、改文件、跑测试。写入文件前它会先存一个 checkpoint，可以用 `/rewind` 退回去。

## 也可以在浏览器里跑 {#web}

```bash
pip install coder-agent
coder web
```

同一个 agent，在浏览器里跑：聊天页是终端界面的窗口版，设置页把权限配成表单，模型层是什么
状态只读不写（模型参数住在模型层的文件里，写它的是层自己的那一页）。

注意**没有认证**：能访问端口的人就能驱动 agent 在当前目录里跑命令，所以默认只听 `127.0.0.1`。详见[网页版](coderagent_web_zh.md)（[English](coderagent_web.md)）。

## 不用终端的用法 {#headless}

CI、脚本、或者只有一条消息要问的时候：

```bash
coder --task "fix the failing test in tests/test_parser.py"
```

输出是对话加一行本轮的账：

```
[stop_reason=end_turn cost=0.0016 session_cost=0.0019 session=20261106-a1b2c3]
```

`cost` 是这一轮，`session_cost` 是整个会话。要机器读就加 `--output-format json`：

```json
{
  "session_id": "20261106-a1b2c3",
  "messages": [{"role": "assistant", "content": "The test needed a fixture."}],
  "cost": 0.0016,
  "session_cost": 0.0019,
  "stop_reason": "end_turn",
  "error": ""
}
```

`stop_reason` 有七种：`end_turn`、`max_turns`、`cost_exceeded`、`token_limit`、`verify_failed`、`interrupted`、`error`。

**没有终端就没人能批准操作**，所以默认模式下需要批准的调用一律被拒（模型只会看到「用户拒绝了」，看不到拒绝的理由，模型会换个做法）。
脚本里如果确实需要它动手，加 `--permission-mode bypass`：

```bash
coder --task "..." --permission-mode bypass
```

## 权限：agent 改文件前要问你 {#permissions}

五种模式，`--permission-mode` 或者会话里 `/mode` 切换：

| 模式 | 行为 |
|---|---|
| `default` | 读随便读，写文件和跑命令要问你 |
| `acceptEdits` | 写文件不问，跑命令要问你 |
| `plan` | 只读不改，agent 只看不碰 |
| `readonly` | 同 plan，但 agent 被告知只描述改动、不动手 |
| `bypass` | 全放行。只在容器或一次性 checkout 里用 |

`plan` 和 `readonly` 让权限层拒掉写文件的工具，所以模型会被告知这件事：一段
`<permission_mode mode="...">` 的说明会进到对话里，说清楚它现在能做什么、
应该改成回答什么。模式一变，这段说明也跟着变。

界面里被问到的时候：`y` 允许这一次，`n` 拒绝，`a` 永远允许——它会把一条规则写进
`~/.coderagent/rules.yaml`，以后这个文件（或这条命令）都放行，所有会话都算。
选项是一行一个、带编号的方框，选中的那个是红星 `[*]`，没选的是灰杠 `[-]`：

```
1 [*] y allow
2 [-] n deny
3 [-] a always allow
```

方向键（`←`/`→` 或 `↑`/`↓`）移动选中项，数字键直接跳到那一项，回车确认。
拒绝会回到模型，模型会改主意而不是硬来。

想固定某些规则，写在 `.coderagent/rules.yaml`（项目）和 `~/.coderagent/rules.yaml`（用户）：

```yaml
rules:
  - tool: bash
    pattern: "pytest"
    decision: allow
  - tool: edit
    pattern: "tests/**"
    decision: allow
```

`decision` 是 `allow` / `ask` / `deny`：匹配上的规则里最严的赢——`deny` 不会被
后面的 `allow` 盖掉，`allow` 和 `ask` 之间是最后一条赢；命令则是分段判断、
最严的那段说了算。

## 常用命令 {#commands}

会话里以 `/` 开头的是命令，其余都是给 agent 的话。常用的几个：

| 命令 | 作用 |
|---|---|
| `/help` | 所有命令的列表 |
| `/plan` | 切成只读模式，先让它给出方案 |
| `/mode` | 看/切权限模式 |
| `/model` | 看/切模型，试试设置（`--test`），或者写下来（`--save`） |
| `/cost` | 这次会话花了多少钱，花在哪 |
| `/diff` | 看工作区的改动 |
| `/review` | 让模型审一遍改动（`/review main..HEAD` 审一个范围） |
| `/init` | 给项目写一份模板 `AGENTS.md`（不问模型） |
| `/todos` | agent 的任务清单 |
| `/clear` | 开一个新会话（账从 0 开始） |
| `/rewind` | 看 checkpoint，指定 id 就退回去 |
| `/status` | 会话的状态 |
| `/context` | 上下文用了多少 |

完整列表在 [`/help` 的输出](coderagent_commands.md)里；`/help` 也会说每个命令能收
什么参数（`/mode` 的几个模式、`/rewind` 的检查点 id 等）。

## 给项目写一份配置 {#config}

在项目根目录放 `.coderagent/config.yaml`，四层配置里它排第二（后面还有用户级的 `~/.coderagent/config.yaml` 和命令行的 `-c key=value`，越靠后越优先）：

```yaml
agent:
  max_turns: 100
  cost_limit: 5.0

tools:
  enabled: [read, write, edit, glob, grep, ls, bash, todo_write]
  bash_timeout: 120

permissions:
  mode: default
  deny_paths: ["*.env", "secrets/**"]

context:
  context_window: 64000
  compact_threshold: 0.8

memory:
  enabled: true

sandbox:
  type: local
```

每个键的完整说明在[配置总览](coderagent.md#the-configuration)。

!!! warning "模型不写在项目文件里"
    项目的 `model` 整段会被丢掉——项目的端点会把整段对话，连同用户的 key，
    一起送到别处去。模型写在用户级的 `~/.coderagent/config.yaml` 里。

!!! warning "`tools.enabled` 是白名单，会**替换**默认列表"
    默认的工具是 `read, write, edit, multi_edit, glob, grep, ls, bash, bash_output, bash_kill, todo_write, task, skill`。
    你一旦写了 `tools.enabled`，没列进去的工具就没了——上面的例子会去掉 `multi_edit`、`task`（子 agent）和 `skill`。
    想减工具用 `tools.disabled`，它只拿走你点名的那些。

命令行临时改一个键：

```bash
coder -c model.model_name=deepseek/deepseek-flash -c permissions.mode=plan
```

## 扩展：子 agent、skills、命令 {#extensions}

三样东西都在项目的 `.coderagent/` 下：

```
.coderagent/
├── config.yaml       # 配置
├── rules.yaml        # 权限规则
├── agents/*.md       # 子 agent：独立上下文干一件活
├── skills/*/SKILL.md # skill：带脚本和资源的可复用能力包
├── commands/*.md     # 自定义命令
└── memory/           # agent 记住的项目事实
```

**子 agent** 适合「全仓找某个符号」这种会把主上下文撑爆的活：

```markdown
---
name: doc-writer
description: 给一个模块写文档。
tools: [read, grep, glob]
model_purpose: cheap
max_turns: 15
---
你是模块文档专家，先读代码再写文档。
```

**自定义命令**是给用户用的 `/name`：

```markdown
---
description: 生成提交信息
argument-hint: [file]
---
描述 $1 的改动。
```

细节见[子 agent](coderagent_subagents.md)、[skills](coderagent_skills.md)、[命令](coderagent_commands.md)。

## 会话与花费 {#sessions}

每个会话是一份只追加的事件日志，**它是唯一的事实来源**，存在 `~/.coderagent/sessions/`。

```bash
coder --list              # 这个目录的会话
coder --resume <id>       # 接着聊
coder --fork <id>         # 复制一份再接着聊
coder export --session <id> --format json --out trace.json
coder export --session <id> --format otel --out trace.otlp
```

账是**每个会话自己的**：`/clear` 之后的新会话从 0 开始，不会背着上一段会话的账。`cost_limit` 也是每个会话的预算。

`/cost`、`/status` 和 `coder export` 报的是同一个数字。

## 常见问题 {#faq}

**「pip install 装不上」**
两个原因：Python 太老（要 3.10 或更新的版本），或者那个 Python 是操作系统管着的，
不让人往里装（`externally-managed-environment`）。装进一个自己的环境里：

```bash
python3 --version           # 3.10 或更新的版本
python3 -m venv .venv
source .venv/bin/activate
pip install coder-agent
```

`uv tool install coder-agent` 和 `pipx install coder-agent` 也是一步到位。

**「找不到 API key」**
key 必须在环境变量里，或者在 `~/.coderagent/.env` 里。
`coder` 启动时会读这个 `.env`，读不到就报认证错误。
查一下当前进程里到底有没有：

```bash
python -c "import coderagent.ui.cli, os; print(os.getenv('ANTHROPIC_API_KEY'))"
```

**「改了文件但我没同意」**
默认模式下写文件要批准，界面里按 `y` 允许这一次、`a` 永远允许（会写一条规则进 `~/.coderagent/rules.yaml`）。或者用 `/mode acceptEdits`。脚本里用 `--permission-mode bypass`。

**「agent 一直问我要批准」**
在 `.coderagent/rules.yaml` 里放一条规则，把这个工具定成 `allow`。

**「上下文满了 / 越聊越慢」**
上下文到窗口的 `compact_threshold`（默认 0.8）就会自动压缩，把老的部分换成摘要。也可以随时 `/compact`。用 `/context` 看用量。

**「上一轮改的东西怎么找回来」**
`/rewind` 看 checkpoint，带 id 就把文件和对话一起退回去。默认保留最近 50 个（`checkpoint.keep`）。

**「想换个模型」**
会话里 `/model <名字>`，或者 `coder -m <名字>`。想让它记住，用 `coder model --name <名字>`
写进用户级的配置，或者会话里 `/model --save`。也可以在配置里写 `model.routing`，让压缩、总结、子 agent 各自用便宜的模型。

**「agent 好像忘了项目的事」**
会话结束时它会把值得记的事实写进 `.coderagent/memory/projects.md`。用 `/memory` 看。也可以直接写 `AGENTS.md` 或 `CLAUDE.md`，agent 开工前会读。

**「怎么知道它干了什么、花了多少钱」**
`coder export --session <id> --format json --out trace.json` 导出完整轨迹和指标；`/cost` 看实时账。
