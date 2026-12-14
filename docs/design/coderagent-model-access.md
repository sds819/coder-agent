# 专题：模型层

> 一句话：**「这个模型是哪家的、key 从哪来、怎么把它叫起来」不该住在 agent 里。**
> 它搬到了一个自己站得住的包 `models_access` 里：别的系统可以直接依赖它。

> 相关代码：`src/models_access/`。
> 测试：`tests/models_access/`。
> 分支：`feature/model-access`。
>
> **2026-12-12 起，层搬进了自己的仓库** `sds819/model-access`：本文里的
> `src/models_access/...` 与 `tests/models_access/...` 都指那个仓库里的路径。
> agent 仓库从那时起只依赖 PyPI 上的 `model-access`。
> 见 [model-access-standalone.md](model-access-standalone.md)。

---

## 1. 一句话结论

模型调用原本分成两半，现在两半都在一个包里：

| 层 | 是什么 | 住在哪 |
|---|---|---|
| **接入层** | 这模型是哪家的、key 和 endpoint 从哪来、别名文件怎么解析、cc-switch 选了哪个中转 | `provider.py` `litellm_config.py` `switcher.py` `settings.py` `paths.py` |
| **调用层** | 怎么把请求发出去、流式事件怎么归一化、调用怎么记账、缓存标记怎么打 | `litellm.py` `backends.py` `streaming.py` `gateway.py` `protocols.py` |

整个包**不 import 任何 `coderagent.*`**。这不是约定，是一条测试守着的：

```python
# tests/models_access/test_standalone.py
def test_the_package_does_not_import_the_coding_agent():
    assert [...] == []
```

所以别的系统想用同一套厂商识别、key 优先级和调用方式，有三条路：

1. `pip install model-access`（独立轮子，见 §8）
2. 把 `src/models_access/` 整个目录 vendor 进去
3. 从主包 `coder-agent` 里拿（主包也收录它）

---

## 2. 现状：为什么原来用不了

原来这些代码都在 `src/coderagent/models/` 里，跟路由、流式、预算混在一起。别的系统要用，只有两条路：

- 把那几个文件拷过去（下次上游改了不会跟着变）
- `pip install coder-agent`——于是把 textual、fastapi、uvicorn 全拖进来

还有一个更隐蔽的问题：**改一处要动一大片**。加一家新厂商要碰 `provider.py` 的两张表、`settings.py`、
`switcher.py`、`backends.py`，全都住在 agent 里，改完得跑 UI 的测试。

最后还有一个记了很久的老问题：`models` 和 `core` 在**包级别**互相 import。今天不炸，只因为两条边在
模块级别不对称（`models.streaming` 不 import `core`）。这种「今天不炸」是最贵的那种不炸。

---

## 3. 方案

### 3.1 包里有什么

```
src/models_access/
├── provider.py        # 厂商识别：PROVIDERS / FAMILIES / split / join / normalize / env_key / env_base
├── litellm_config.py  # 别名文件：locate / deployments / resolve
├── switcher.py        # cc-switch 写的 Claude Code / Codex 配置
├── settings.py        # 名字、地址、key、参数：effective_of / model_view_of / api_base_of / join_name
├── paths.py           # config_home()：~/.coderagent
├── diagnose.py        # 这一层的状态：版本、key 的来路、别名文件、cc-switch
├── check.py           # 试机：真调一次模型，看它会不会叫工具
├── cli.py             # model-access check / model-access web
├── web.py             # 自带的诊断页（标准库）
├── litellm.py         # litellm 的延迟导入与预热
├── backends.py        # LiteLLMBackend：发请求、重试、缓存标记
├── streaming.py       # ModelEvent / ToolCallAccumulator / message_from_events
├── gateway.py         # ModelGateway：记账、上下文溢出
├── protocols.py       # ModelBackend 协议
├── exceptions.py      # InterruptAgentFlow / FormatError
├── cache_control.py   # Anthropic 的缓存标记
├── retry.py           # tenacity 的重试
├── call.py prices.py reasoning.py verbosity.py
├── version.py
└── pyproject.toml     # 独立可打包：name = "model-access"
```

依赖方向只有一条：

```
coderagent  →  models_access
```

反向永远不成立。

### 3.2 关键的一处解耦：鸭子类型

`effective_of(model, overrides)` 和 `model_view_of(model)` 原来收的是 pydantic 的
`coderagent.config.schema.ModelConfig`。新包不能依赖 pydantic，也不能依赖 `coderagent.config`，
所以参数改成了协议：

```python
class ModelSettings(Protocol):
    model_name: str
    model_kwargs: dict
    api_key: str
    api_base: str
    litellm_config: str
    reasoning_effort: str
    max_retries: int
```

pydantic 的 `ModelConfig` 天然满足它，**调用方一行不用改**。别的系统只要能说出这七件事，
就能用上同一套逻辑。

### 3.3 一个中立模块：`ModelEvent` 与 `ModelBackend`

这是解掉那个老问题的地方。

原来：

```
coderagent.models.gateway ──import──▶ coderagent.core.protocols
coderagent.core.protocols ──import──▶ coderagent.models.streaming
```

现在事件和协议都住在新包里，环的两条边都断在包外：

```
models_access.gateway ──import──▶ models_access.protocols
                                          └──import──▶ models_access.streaming
coderagent.core.protocols   # 只剩 ToolExecutor，不再 import 模型层
coderagent.models            # 只剩 check.py / router.py / settings.py
```

`coderagent.core.protocols` 只剩下 `ToolExecutor`（那是 agent 的事），`coderagent.models` 只剩下
`check.py`、`router.py`、`settings.py`。**包级别的环没有了**，而且由一条测试守着：

```python
# tests/coderagent/test_no_cycle.py
def test_the_models_do_not_import_the_core(): ...
def test_the_core_does_not_import_the_models(): ...
```

### 3.4 `coderagent.compat` 变成一层门面

`compat` 本来就是「mini-swe-agent 的兼容层，名字不变，用它的代码不用改」。所以它现在只是门面：

```python
# src/coderagent/compat/__init__.py
from models_access.cache_control import set_cache_control
from models_access.exceptions import FormatError, InterruptAgentFlow
from models_access.retry import retry
```

`coderagent.compat.retry`、`coderagent.compat.set_cache_control`、`coderagent.compat.FormatError`
这些名字**继续能用**（同一份实现，两个名字）。`coderagent.compat.cache_control` 和
`coderagent.compat.retry` 这两个**模块路径**没有了——实现搬走了。

### 3.5 一处保留

`coderagent/models/settings.py` 没有被清空。它留着三个要读用户配置文件的函数：

- `effective_model(cwd, overrides)`
- `effective_api_key(cwd)`
- `model_view(cwd)`

这三个要 `load_config`，那是 agent 的事。其余的（`effective_of`、`model_view_of`、`view_text`、
`api_base_of`、`hint`……）全在新包里。

### 3.6 参数住在哪

模型的参数（名字、地址、key、别名文件、调用参数）住在**这一层自己的文件**里：

```
~/.model-access/settings.yaml       # 或者 $MSWEA_MODEL_HOME/settings.yaml
```

文件归这一层管：格式在包里（`models_access/config.py`），读在包里，写也在包里。
谁拿走这个包，谁就能读同一份设置——这是「一份设置，到处都能用」的意思。

这一层的家是它自己的：`~/.model-access`（`MSWEA_MODEL_HOME` 可以改）。
它不是 `~/.coderagent`——那个目录是 agent 的（会话、技能、配置），一个只装了
`model-access` 的系统不该在用户的家里造一个叫 coderagent 的目录。
`MSWEA_CODER_HOME` 点了名，这一层的文件也不挪：这一层只读自己的家，
agent 的家是 agent 的。测试把两个家分别指到临时目录，各自隔开。

别名文件（`litellm_config.yaml`）两边都找：先找 agent 的家（老用户在那儿有文件），
再找这一层的家，最后找工作目录。

agent 通过包读它：`coderagent/config/loader.py` 把它当成自己配置里的一层，
放在用户级文件之后、profile 之前：

```
默认值 < 项目 < 用户(config.yaml) < 模型层(settings.yaml) < profile < 命令行
```

依赖方向没有变：还是 agent → 包。这一层不知道 agent 的配置文件长什么样
（§3.5 那条保留），agent 也不需要知道这一层的文件长什么样——它问包要一个 dict。

**旧的 `model:` 段还兜底**：`config.yaml` 里老的 `model:` 段是逐字段的兜底，
这一层没写的字段仍然用它，写了的字段以这一层为准。老用户不搬家也能用。
只有模型的名字是例外：这一层的 `model_name` 是这一层默认的那个模型，
agent 自己的文件里的 `model_name` 是用户选的那个——它可以是这一层的一个配置的
名字。用户选了，就用用户选的。

**agent 自己的东西留在 agent 那边**：路由（`routing` / `routing_rules`）、
评审模型（`review_model`）、模型能接什么（`capabilities`）是 agent 的概念，
这一层不该知道，它们继续待在 `~/.coderagent/config.yaml`。
agent 一个模型字段都不写：路由和评审模型由用户自己写进那个文件，
`coderagent/config/writer.py` 只写权限和 `capabilities`。

**谁写**：模型层的那一页（`model-access web`）写的是这一层的文件。agent
**一个模型参数都不写**：终端的 `coder model` 和 `/model` 只看设置、换会话的模型、
试试好不好使，网页设置页只留权限表单和「模型层」的状态那一节。

**选哪个配置生效**：agent 有一页自己的（`/models`，网页上是 `/models`），
它列出这一层知道的全部配置——先是这一层的那一个模型，然后是注册表里的那些——
并让用户选一个生效。选中的那个**名字**写进 agent 自己的文件
（`~/.coderagent/config.yaml` 的 `model.model_name`），这一层的文件一个字节都不写。
用模型的时候，agent 拿这个名字去问这一层：名字是注册表里的一个配置，就是那个
配置的模型、地址和 key；不是注册表里的，就是这一层的那一个模型。
所以 key 不跟着过去：key 是它那家厂商的。

终端（`coder models`、`/models`）说同一件事，并给出这一页的地址：服务在跑的时候
地址写在自己的 home 里（`~/.coderagent/web.json`），终端读它，浏览器直接过去。

### 3.7 路径怎么定的

`config_home()` 原来在 `coderagent/paths.py`，18 个调用点都在用。搬家之后它住在新包里，
`coderagent/paths.py` 改成 re-export：

```python
from models_access.paths import config_home
```

18 个调用点一个没动。

---

## 4. 为什么不是别的做法

### 4.1 为什么不是只开一个 git 分支

分支不解决复用：`git clone` 之后要自己挑文件、自己删掉 agent 的依赖。一个「能被别人拿去用」的
东西，得是一个**能被 import 的包**，而且得有一个测试说明它没有拖别人下水。

分支是**工作流**的边界（后面的模型调用改动都在 `feature/model-access` 上进行），包是**代码**的边界。
两件事，分开做。

### 4.2 为什么调用层也搬进来了

一开始只搬了接入层，理由是「新包要零依赖，谁都能用」。搬调用层要付两笔钱：

- **依赖**：新包从 `pyyaml` 变成 `pyyaml + litellm + tenacity`（外加 `tomli`，只在 python 3.10 上：
  `tomllib` 是 3.11 才进标准库的，cc-switch 的 `.codex/config.toml` 要读）
- **litellm 的体积**：`pip install model-access` 会把 litellm 拖进来

两笔钱都值得付，理由是：**别的系统要用这个包，本来就得有 litellm**。litellm 就是跟各厂商说话的
那层协议——它不是这个项目的附属品，是这个项目跟外面说话时用的嘴。把它留在 agent 里，等于说
「你能用我们的厂商识别和 key 优先级，但发请求得回 agent 里发」——那还是没法复用。

而且这两笔钱其实是**已经付过的**：主包本来就依赖 litellm 和 tenacity，litellm 的体积在
`pip install coder-agent` 时已经付过了。新包只是把同一笔钱换了个地方付。

有一个性质是保住了的：**litellm 仍然是延迟导入的**。

```python
>>> import models_access, sys
>>> "litellm" in sys.modules
False
```

只有真正要发请求的时候，那两秒才付。

### 4.3 为什么旧路径留了一行 re-export

`coderagent/models/provider.py`、`litellm_config.py`、`switcher.py`、`streaming.py`、`backends.py`
这些模块**真的断了**：旧路径不存在了。留一行 `from models_access.provider import *` 看着很温柔，
但它会让「真搬」变成「两份代码」——下次改动又会漏掉一处。

`coderagent/models/settings.py` 和 `coderagent/compat/` 是另一回事：它们本来就是门面，留着名字
是它们的本职（旧路径继续 import 得到那些名字）。

`coderagent/models/check.py` 也是门面了：试机这件事搬进了包里（它本来就只 import
`models_access.*`，一个字节都没改），旧路径继续能用。

`coderagent/models/router.py` 仍然是 agent 的事：路由是 agent 的概念，不是模型层的。

### 4.4 为什么协议放在新包里，而不是新包依赖 pydantic

新包一旦依赖 pydantic，别的系统就得装 pydantic。而 pydantic 的 `ModelConfig` 里还有一堆
agent 特有的字段（routing、capabilities、verbosity……），那些不属于「怎么接一个模型」。

---

## 5. 怎么测

| 测试 | 守什么 |
|---|---|
| `tests/models_access/test_standalone.py` | 新包不 import `coderagent`，它的测试也不 import（架构闸门） |
| `tests/coderagent/test_no_cycle.py` | `models` 与 `core` 不再互相 import（架构闸门） |
| `tests/models_access/test_provider.py` | 厂商识别、key/base 优先级 |
| `tests/models_access/test_litellm_config.py` | 别名文件 |
| `tests/models_access/test_switcher.py` | cc-switch |
| `tests/models_access/test_settings.py` | `effective_of` / `model_view_of`（用鸭子类型，不碰 agent） |
| `tests/models_access/test_streaming.py` | 流式事件 |
| `tests/models_access/test_backends.py` | backend、重试、缓存标记 |
| `tests/models_access/test_lazy.py` | litellm 仍然是延迟导入 |
| `tests/models_access/test_diagnose.py` | 诊断表：版本、厂商、别名文件；**key 的值不在表里** |
| `tests/models_access/test_cli.py` | 命令的输出和退出码 |
| `.github/workflows/package-models.yaml` | 轮子装进干净环境还能用（CI） |

`tests/models_access/test_settings.py` 里的 `Model` 是个 dataclass，七个字段，
**不是** `ModelConfig`。这一点很重要：如果哪天新包偷偷需要了 agent 的配置，
鸭子类型就再也满足不了，测试会红。

端到端手工验：

```bash
coder model --test                                  # 走 models/check.py，真调一次模型
model-access check --model gpt-4o                   # 这一层在别的系统里能不能用（§9）
OPENAI_API_BASE=https://relay.test/v1 coder --model deepseek-chat   # 只有 base，没有 key
python -c "import models_access, sys; print('litellm' in sys.modules)"   # False
```

第二条是最容易被搬坏的规则：`env_base()` 的优先级——名字里没写厂商、厂商自己没有 key、
但环境里有 `OPENAI_API_BASE` 时，落到了 OpenAI 协议的中转站。

---

## 6. 迁移表

### 6.1 真断了的（旧模块不存在了）

| 旧路径 | 新路径 |
|---|---|
| `coderagent.models.provider` | `models_access.provider` |
| `coderagent.models.litellm_config` | `models_access.litellm_config` |
| `coderagent.models.switcher` | `models_access.switcher` |
| `coderagent.models.streaming` | `models_access.streaming` |
| `coderagent.models.backends` | `models_access.backends` |
| `coderagent.models.gateway` | `models_access.gateway` |
| `coderagent.models.call` | `models_access.call` |
| `coderagent.models.prices` | `models_access.prices` |
| `coderagent.models.reasoning` | `models_access.reasoning` |
| `coderagent.models.verbosity` | `models_access.verbosity` |
| `coderagent.models`（`litellm_module` / `litellm_loaded` / `warm_up_litellm`） | `models_access.litellm` |
| `coderagent.core.protocols.ModelBackend` | `models_access.protocols.ModelBackend` |
| `coderagent.compat.cache_control`（模块） | `models_access.cache_control` |
| `coderagent.compat.retry`（模块） | `models_access.retry` |

### 6.2 换了住的地方，名字还在

| 旧路径 | 说明 |
|---|---|
| `coderagent.models.settings.effective_of` 等 | 从新包里 import 过来，一个实现，两个名字 |
| `coderagent.compat.retry` / `.set_cache_control` / `.FormatError`（名字） | 同上：`from coderagent.compat import retry` 照样能用 |
| `coderagent.compat.exceptions.FormatError` / `.InterruptAgentFlow` | 同上 |
| `coderagent.paths.config_home` | 同上 |
| `coderagent.models.settings.effective_model` / `.effective_api_key` / `.model_view` | 不变 |
| `coderagent.models.check` | 换了住的地方，名字还在：试机搬进了包里，旧路径是一层门面 |
| `coderagent.models.router` | 不变（留在 agent：路由是 agent 的事） |

**模块与名字的区别**：`coderagent.compat.retry` 这个**模块**没有了（代码搬走了），
但 `coderagent.compat.retry` 这个**名字**还在（`from coderagent.compat import retry`）。
两者同名，是故意的：compat 的本职就是让旧名字继续能用。

`models_access/__init__.py` 把常用的都导出来了，短路径也行：

```python
from models_access import LiteLLMBackend, ModelGateway, ModelEvent, effective_of, provider_of
```

### 6.3 包自己改过一次名

| 版本 | PyPI 上的名字 | import 的名字 |
|---|---|---|
| 0.2.0 | `model-access` | `coderagent_models` |
| 0.3.0 起 | `model-access`（不变） | `models_access` |

**PyPI 上的项目名不能改**——改了就是一个新项目，`pip install model-access` 会装不上。
能改的是 import 的名字，而它带着包目录一起改了：`src/coderagent_models/` → `src/models_access/`。

所以拿了 0.2.0 的系统要改一行 import：

```python
# 旧
from coderagent_models import LiteLLMBackend
# 新
from models_access import LiteLLMBackend
```

`coderagent_models` **没有留门面**：它是这个包自己，不是一个被别人搬走的老模块。

---

## 7. 已知代价

1. **公开路径变了**。项目自称「as a library」，这是 breaking change。缓解：上面的迁移表。
   没有 shim。
2. **新包不再是「轻量」的**。`pip install model-access` 会拉进 litellm。只想要「认厂商、拿 key」
   的系统仍然可以用那些模块（它们自己不 import litellm），只是整个包的依赖声明变了。
3. **两个版本号**。主包 `coder-agent 0.2.15`，新包 `model-access 0.7.1`（PyPI 上最新的是
   0.6.0）。主包现在依赖新包（`model-access>=0.5`，没有上限），新包有自己的发布流水线
   （`sds819/model-access` 的 `.github/workflows/release-models.yaml`），手动触发，见 §8.3。
4. **闸门测试是长期维护成本**。以后有人在新包里 import 一次 `coderagent`，测试就红；
   有人让 `models` 和 `core` 互相 import，`test_no_cycle.py` 就红。
   这是故意的——它拦的是「依赖方向倒过来」这种改起来最贵的错。
5. **搬过去的代码带着原来的耦合气味**。`settings.py` 里那套「key 从哪来」的优先级，
   本质上是 coderagent 的产品决策（cc-switch 的优先级、`.env` 的顺序）。搬出去意味着别的系统
   继承了这套优先级。这是有意的（照抄，不重写）。
6. **`models_access` 现在带着 `InterruptAgentFlow`**（名字里带「agent」）。这是为了让
   `FormatError` 保持原来的继承关系（`FormatError(InterruptAgentFlow)`），
   而 `Submitted` 留在 compat 里继承同一个基类——**一份实现，一个类对象**。
7. **compat 变成了一层门面**：`coderagent.compat.retry` 这些名字还在，实现住在新包里。
   这跟 `coderagent/models/settings.py` 现在的做法一样，是有意的过渡，不是两份代码。
8. **主包的轮子里也有一份 `models_access`**。根 `pyproject.toml` 的
   `include = ["coderagent*", "models_access*"]` 把它一起收进 `coder-agent`。
   所以 `pip install coder-agent` 和 `pip install model-access` 装的是同一个顶层包名——
   **两个都装会互相盖**。要独立包就别装主包。

---

## 8. 怎么装，怎么被别的系统用

### 8.1 三条路

| 路 | 命令 | 适合 |
|---|---|---|
| 独立轮子 | `pip install model-access` | 别的系统，只要模型这一层 |
| 主包 | `pip install coder-agent` | 还要 agent 本身（主包也收录了这份代码） |
| vendor | 把 `src/models_access/` 拷进自己的仓库 | 装不了包的环境 |

独立轮子的构建跟主包是分开的：`uv build src/models_access`。
（子包的 `pyproject.toml` 就在它要打包的目录里面，所以要在那个目录里 build。）

**两个名字**：PyPI 上的项目叫 `model-access`，import 的名字是 `models_access`。
`pip install model-access`，然后 `import models_access`——两个都对得上。

### 8.2 别的系统要用的三个入口

```python
from models_access import LiteLLMBackend, effective_of, provider_of

provider_of("gpt-4o")     # "openai"：这是哪家的
effective_of(model, {})   # 名字、地址、key、参数
LiteLLMBackend(...)       # 发请求
```

`effective_of` 收的是七个字段的鸭子类型（§3.2），不是 pydantic 的 `ModelConfig`——
别的系统不用装 pydantic。`litellm` 是延迟导入的：import 这个包不付那两秒。

### 8.3 怎么发出去

版本号在 `src/models_access/version.py`，自己长，跟主包不同步（`.github/bump_version.py`
只管主包）。改完跑 `.github/workflows/release-models.yaml`（手动触发，带一个「发到 Test PyPI
而不是 PyPI」的开关）。

流水线用 OIDC trusted publishing，**不存 token**。前提是 PyPI 上要有 `model-access`
这个项目，并且它信任这个仓库（trusted publisher：workflow `release-models.yaml`）。
这一步要项目所有者在 PyPI 上点，代码里做不了。

PyPI 那边还没配好时，先用「只构建，不上传」跑一遍：构建、
`twine check`、装进干净环境冒烟——全都做完，但不碰 PyPI。配好之后，去掉这个开关。

trusted publisher 那张表有四个字段要**逐字**对上（大小写敏感）：

| 字段 | 值 |
|---|---|
| PyPI 项目名 | `model-access`（跟 `pyproject.toml` 的 `name` 一致） |
| Owner | `sds819` |
| Repository name | `coder-agent` |
| Workflow name | `release-models.yaml`——**只写文件名**，写成 `.github/workflows/release-models.yaml` 就永远匹配不上 |

外加一个可选的 Environment name：填了，发布 job 就必须声明同一个 environment
（流水线里是 `environment: pypi`）；留空则任何 environment 都收。

发布还会给包生成 **PEP 740 数字签名**（attestations）。签名要写进 sigstore 的公开透明日志，
那个日志宕机的时候，上传会在包到达 PyPI 之前就死掉——所以「签名」是流水线上的一个开关
（`attestations`，默认开）。`model-access 0.2.0` 就是这么发出去的：那次日志在宕机，
那次没有签名。

### 8.4 那道闸门

流水线分两个 job：**build** 负责构建、检查、冒烟，把轮子交出去；**publish** 只做一件事——
把轮子交给 PyPI。两个 job 分开，是为了让「上传之前先把东西验一遍」成为流水线自己的顺序，
而不是靠谁记得。

`publish` 声明了 `environment: pypi`。这个 environment 上只挂着一条规则：**部署分支策略**——
`main` 和 `feature/model-access` 能部署进去，此外**不拦人**：这条流水线本来就是手动触发的，
多一次审批只是多一次等待。

一次发布长这样：

1. Actions → *Release the model layer to PyPI* → *Run workflow*，选 `main`（或 `feature/model-access`），按需要改开关
2. **build** 跑完：构建、`twine check`、装进干净环境冒烟，都绿
3. **publish** 接手轮子，传给 PyPI
4. **smoke-test** 从 PyPI 装一遍，跑通才算完

想让发布再多一道人工闸门，就在 `pypi` environment 上加 required reviewer：
`publish` 会停在 *Waiting for approval*，批了才上传。**现在没有它**——
owner 定了「发布不等人」，上传 PyPI 撤不回来，所以那道剩下的是分支策略。

### 8.5 什么守着什么

| 闸门 | 守什么 |
|---|---|
| `.github/workflows/package-models.yaml` | build 出轮子 → 装进一个干净环境 → 跑子包自己的测试 → 断言 `coderagent` 和 `litellm` 都不在 `sys.modules` 里 |
| `tests/models_access/test_standalone.py` | 包和它的测试都不 import `coderagent`。它找的是**装出来的那个包**（`models_access.__file__`），不是某个目录——所以对着源码树跑、对着轮子跑，守的是同一件事 |

---

## 9. 怎么知道这一层还能用

### 9.1 缺口在哪

装了 `model-access` 的系统没有 agent：没有 `coder model --test`，没有 TUI 的状态栏。
而这一层知道三件别人不知道的事：

- **装的是哪一版**（包自己），**底下是哪一版 litellm**
- **key 从哪来**：设置里的，还是环境变量里的（优先级是这一层的规矩）
- **别名文件在不在、读不读得懂、cc-switch 选了哪个中转**

诊断的逻辑住在包里（`models_access/diagnose.py`），因为只有包知道这些。
三个出口共用它——**一份诊断，三个出口**：

| 出口 | 命令 | 给谁 |
|---|---|---|
| 命令行 | `model-access check` | 装了包的系统、脚本、CI |
| 网页 | `model-access web` | 装了包的人，在浏览器里看、写 |
| agent 的设置页 | `/settings` 的「模型层」一节 | 装了 agent 的人 |

网页那个出口如今**也能写**了：它写的是这一层自己的文件（§3.6），agent 从那儿读。

### 9.2 命令行

```bash
model-access check                        # 这一层的状态
model-access check --model gpt-4o         # 加上这个模型解成了什么
model-access check --aliases aliases.yaml # 加上别名文件读不读得懂
model-access check --model gpt-4o --test  # 加上真调一次
model-access check --json                 # 机器读的那一份
```

退出码：**模型叫不通就不是零**（没有 key、别名文件坏了、试机失败），脚本可以直接用。

命令**不读 agent 的配置文件**——读那个文件是 agent 的事（§3.5）。它读的是这一层自己的
文件（§3.6）。装了 agent 的用户，看 `/settings` 的那一节：那里读的是 agent 真正在用的
那份配置。

命令用 `argparse`（标准库），网页用 `http.server`（标准库）——**包不多带一个依赖**。
诊断命令不值得给一个只想 import 库的人拖进 typer/click；网页也不值得拖进
fastapi/uvicorn：那正是当初把它从 agent 里拆出来的理由。

### 9.3 规矩：诊断表里没有 key

诊断表里只有：有没有（`api_key_set`）、从哪来（`key_source`、`key_env`）、
认得它的四个字符（`api_key_hint`，`********abcd`）。cc-switch 那边的值一个都不往外报，
只报名字。

这条规矩有测试守着：

```python
# tests/models_access/test_diagnose.py
def test_a_key_is_never_in_the_report(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-secret-value")
    report = status(Settings(model_name="gpt-4o"))

    assert report["model"]["api_key_set"] is True
    assert "sk-secret-value" not in json.dumps(report)
```

### 9.4 agent 的设置页

`/settings` 上有一节「模型层」：包的版本、litellm 的版本、python 的版本、
别名文件、环境里有哪些 key。它跟这一层自己那一页**不重复**：

- 模型层那一页问的是「**表单里这个模型**能不能叫通」，答完还能存下来
- agent 这一节问的是「**这一层本身**在不在、装的对不对、key 从哪来、别名文件在不在」

参数配置只有一处：模型层的那一页。agent 的设置页只留权限表单和上面这一节。

接口是 `GET /api/config/model/status`，数据来自同一个 `status()`。

