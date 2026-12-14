# 专题：多模型注册表

> 一句话：**这一层现在只认一个模型。给它一个注册表：每个模型带自己的名字、自己的地址、自己的 key。**
> agent 那边只管「哪个用途用哪个模型」，模型的参数仍然住在这层自己的文件里。

> 相关代码：`src/models_access/`、`src/coderagent/models/`、`src/coderagent/config/`。
> 测试：`tests/models_access/`、`tests/coderagent/models/`。
> 上游专题：[coderagent-model-access.md](coderagent-model-access.md)（层的边界，§3.6 说了参数住在哪）。
> 分支：`feature/model-registry`。
>
> **2026-12-12 起，层搬进了自己的仓库** `sds819/model-access`：本文里的
> `src/models_access/...` 与 `tests/models_access/...` 都指那个仓库里的路径。

---

## 1. 一句话结论

能，而且不用动 agent 的路由规则：**注册表住在配置里，键就是路由用的那个名字。**

```yaml
# ~/.model-access/settings.yaml
model_name: anthropic/MiniMax-M2.7
api_base: https://api.nengpa.com/anthropic
api_key: sk-xxx

models:
  openai/gpt-4o-mini:
    api_base: https://api.openai.com/v1
    api_key: sk-yyy
  cheap:
    model_name: deepseek/deepseek-chat
    api_key: sk-zzz
```

```yaml
# ~/.coderagent/config.yaml —— agent 的那一份
model:
  routing:
    cheap: cheap
    main: anthropic/MiniMax-M2.7
```

**一个条目就是那个模型的设置：写了什么就是什么，没写的照默认模型。**
所以给一个模型写上自己的地址和 key，它就不再走全局的中转、也不再带全局的 key——
今天那个真实的错（路由到另一个厂商的模型，它被送去全局中转、带着全局 key）就是这么修的。

---

## 2. 现状：这一层只认一个模型

`~/.model-access/settings.yaml` 的字段是写死的一组：

```python
# src/models_access/config.py
FIELDS = ("model_name", "api_base", "api_key", "litellm_config", "max_retries",
          "reasoning_effort", "verbosity", "set_cache_control", "model_kwargs")
```

`read()` 只认这些字段，`settings()` 只把它们变成一个 `Settings`，`effective_of()` 只解析这一个模型。
agent 那边 `ModelConfig` 也是同一组字段外加三样 agent 自己的东西：`routing`、`routing_rules`、`review_model`。

路由本身是有的（`coderagent/models/router.py`）：用途 → 模型名，规则 → 用途。
但**路由出来的模型拿到的是同一份地址和同一把 key**：

```python
# src/coderagent/models/router.py
def backend_for(self, name: str):
    return LiteLLMBackend(
        name,
        api_key=self.config.api_key,          # 全局的 key
        api_base=self.config.api_base or env_base(name),   # 全局的地址
        ...
    )
```

今天唯一的「每个模型一份设置」是 litellm 的别名文件（`litellm_config` 里的 `model_list`），
但它的参数会被全局的 key 和地址盖掉：

```python
# src/models_access/backends.py
merged = params | (model_kwargs or {})   # 别名的参数
if api_key:  merged["api_key"]  = api_key    # 全局的 key 盖上去
if api_base: merged["api_base"] = api_base   # 全局的地址盖上去
```

所以：**路由到 `deepseek/deepseek-chat`，它会带着 MiniMax 的 key 打到中转站去。**
（`settings.effective_of()` 里是同一件事：`merged = params | kwargs`，全局赢。）

能用的绕法只有两个，都不好：

| 绕法 | 代价 |
|---|---|
| 每个模型各写一份别名文件，`litellm_config` 指过去 | 别名的参数照样被全局的 key 盖掉；而且要手工维护 N 个文件 |
| 把全局的 key 换成一个「什么模型都能用」的中转 key | 中转未必有那个模型；key 撒得到处都是 |

---

## 3. 方案

### 3.1 文件的样子

注册表是配置里的一个键 `models:`，映射是「名字 → 这个模型的设置」。
名字就是 agent 路由时用的那个字符串。

```yaml
models:
  openai/gpt-4o-mini:      # 键就是模型名
    api_base: https://api.openai.com/v1
    api_key: sk-yyy
  cheap:                   # 键也可以是别名（handle）
    model_name: deepseek/deepseek-chat
    api_key: sk-zzz
```

**一个条目的字段，就是模型自己的那些字段**（`ENTRY_FIELDS`）：

| 字段 | 意思 |
|---|---|
| `model_name` | 这个条目指向的模型。**不写的话，键就是模型名** |
| `api_base` | 地址 |
| `api_key` | key |
| `litellm_config` | 这个模型自己的别名文件 |
| `model_kwargs` | 这个模型自己的调用参数 |
| `reasoning_effort` | 这个模型自己想多久 |
| `max_retries` | 这个模型重试几次 |
| `set_cache_control` | 这个模型要不要带缓存标记 |

不是这些的键，读的时候丢掉（跟这一层别的字段一个规矩）。
`verbosity` 不在里头：话多话少是会话级的（进系统提示词），不是模型的属性。

### 3.2 谁赢

**默认模型是模板，条目是它的覆盖。** 对一个名字 `N`（路由用的那个），条目 `E = models.get(N)`：

| 设置 | 规则 |
|---|---|
| 名字 | `E.model_name` 有就用它；没有的话 `N` 就是模型名 |
| 其余每一个字段 | `E` 里写了就是它的；没写就照默认模型的 |
| 别名文件里的参数 | 补空位：条目和默认模型都没写的地址/key，由它补 |
| 环境 | 最后一道：还没写的地址/key 从环境里找 |

写成一句话：**条目 > 默认模型 > 别名文件 > 环境。**

没注册的老模型一个字都不变：它们拿的还是默认模型的地址和 key，
别名文件补空位，环境兜底——今天靠中转站跑多个模型的人不受影响。

### 3.3 层里的 API

不多。加三样：

```python
# src/models_access/config.py
ENTRY_FIELDS = ("model_name", "api_base", "api_key", "litellm_config",
                "model_kwargs", "reasoning_effort", "max_retries", "set_cache_control")

def models() -> dict[str, dict]:
    """The registry of the models, as it is written down."""

def write_model(name: str, payload: dict) -> Path:
    """One model of the registry, written down."""

def delete_model(name: str) -> Path:
    """One model of the registry, taken away."""
```

`read()` 多返回一项 `models`（清洗过的）；`write()` 保留它——
这一层的文件是它的，别的字段写进去的时候不能把注册表弄丢。

解析多一个函数，**一行**：

```python
# src/models_access/settings.py
def effective_for(name: str, model: ModelSettings, entry: dict | None = None) -> dict:
    """The settings of the model called `name`: its own entry, or the ones of the session."""
    return effective_of(model, {"model_name": name, **(entry or {})})
```

它就是今天的 `effective_of()`，只不过多认一条 override：条目的字段盖过默认模型的。
「条目没写的字段照默认模型」这件事，是 `effective_of()` 本来就有的规矩
（override 只动它说到的那几个字段）。

`effective_of()` 另外多认两个 override（`reasoning_effort`、`max_retries`），
返回的字典里多一个 `max_retries`。

### 3.4 两个家：这一层的文件，和 agent 的配置

注册表有两个能写的地方：

| 家 | 路径 | 谁写 |
|---|---|---|
| 这一层的文件 | `~/.model-access/settings.yaml` 的 `models:` | 这一层的网页和命令（`model-access model …`） |
| agent 的配置 | `~/.coderagent/config.yaml` 的 `model.models` | 用户自己 |

**两边都算数，谁赢按配置分层的顺序来**——就是 agent 那套老规矩：

```
defaults < 项目 < 用户 < 这一层的文件 < profile < 命令行
```

同一层里，两个地方写同一个模型 → 逐字段合并，后来的赢。
所以这一层的文件压过用户的 `config.yaml`，profile 和命令行压过一切。

模型的名字是唯一的例外：这一层的 `model_name` 是这一层默认的那个模型，
用户文件里的 `model.model_name` 是用户选的那个——它可以是这一层的一个配置的
名字。用户选了，就用用户选的；这一层的文件仍然管地址、key 和参数。

这一层单独用（`pip install model-access`，没有 agent）的时候，
注册表就在它自己的文件里；agent 的那一份对它是看不见的。

agent 那边只多一个字段、一个入口：

```python
# src/coderagent/config/schema.py
class ModelConfig(BaseModel):
    ...
    models: dict[str, dict] = Field(default_factory=dict)
    """The models by name: each with its own address and key."""
```

```python
# src/coderagent/models/settings.py
def backend_for(config: ModelConfig, name: str) -> LiteLLMBackend:
    """The backend of a model: its own settings in the registry, or the ones of the session."""
```

`run.build_model()`、`router.backend_for()`、`/model` 之后的重建，都改用它。
路由规则、用途、`review_model` 一个字都不改——它们本来就只是「名字」。

### 3.5 命令行和网页

这一层自己的命令多知道几个模型：

```bash
model-access check                    # 报告里多一张表：这一层认识哪些模型
model-access check --model cheap      # 看某一个模型（注册表里的，或者一个普通的名字）
model-access check --test --model cheap   # 真的调它一次
model-access model                    # 列出这一层的模型
model-access model cheap --api-base https://api.deepseek.com --api-key sk-zzz
model-access model cheap --delete
```

网页（`model-access web`）从「一张单模型的表单」变成「一张表 + 一张表单」：
表里是这一层认识的模型（默认的那个排第一），点一行把表单填上，
表单多一个「名字」字段（就是注册表的键），保存、试机、删除都在那一行上，
还能新增一个模型。

agent 自己的设置页**不**再配置模型（它现在只报告这一层的状态），
它多显示一张「这一层认识哪些模型」的表。

### 3.6 边界：什么不进注册表

| 不进注册表 | 为什么 |
|---|---|
| `routing` / `routing_rules` / `review_model` | 这是 agent 的概念：哪个用途用哪个模型。§3.6 说得很清楚 |
| `capabilities` | 那个模型能接什么内容，跟厂商无关 |
| `verbosity` | 话多话少进系统提示词，是会话级的 |
| 备用链（模型 A 挂了换 B） | 今天压根没有这个东西。它是另一个专题，别混进来 |

---

## 4. 为什么不是别的做法

### 4.1 为什么不是「把 litellm 的 `model_list` 当注册表」

它已经是每模型一份设置了。问题是两件事：它的参数被全局的 key 和地址盖掉（今天就是 bug），
而且别名文件不是这一层的文件——这一层的网页和命令行管不了它，用户得自己维护另一个文件。

把它扶正（改优先级）当然也行，但那样「多模型配置」就还是「去改一个 litellm 文件」，
这一层自己的页面和命令行使不上劲。注册表是这一层自己的格式，网页和命令行都能写它。

### 4.2 为什么不是「注册表只在一个地方」

两个家不是重复，是**分层**：`config.yaml` 里写的东西这一层看不见，
但 agent 用得着（项目里、profile 里都可以带几个模型）。
定一条规矩就行：谁在配置分层里靠后，谁赢。

反过来，只留一个家（只有这一层的文件）会让「跟着 profile 走几个模型」这种常见做法没地方写；
只留另一个家（只有 `config.yaml`）会让这一层单独用的人配不了。

### 4.3 为什么不是「每个模型一个文件」

`~/.model-access/models/cheap.yaml` 这种：文件多了不好写，网页要管一堆路径，
`model-access check` 要遍历目录。注册表是**一个文件里的一个键**，网页、命令行、诊断表都只认这一处。

### 4.4 为什么不是「把路由也搬进这一层」

路由是 agent 的概念：一个系统用哪个模型做什么，是那个系统的事。
这一层只回答「这个模型是哪家的、地址在哪、key 是哪把」。§3.6 的那条线不动。

### 4.5 为什么条目没写的字段照默认模型

反过来做（条目自足：没写的从环境找）看着更「干净」，代价是：
同一个中转站上的多个模型，用户得每个都把地址抄一遍；
而「换个厂商」这种最常见的场景，恰恰是条目里要写地址的那种。

继承的代价是反过来的：**条目里忘了写地址，它就跟着默认模型的中转走。**
这一条治得住，因为：
诊断表里写明了每个模型最后用的是哪个地址（`model-access check`），
条目里把地址写成空字符串就表示「不要默认的那个」（`effective_of()` 本来就认这个）。

---

## 5. 怎么测

| 测试 | 守住什么 |
|---|---|
| `tests/models_access/test_config.py` | 读注册表；写一个条目；删除；**写别的字段的时候注册表不丢**；不认识的字段丢掉 |
| `tests/models_access/test_settings.py` | `effective_for` 的规矩：条目盖过默认模型；条目没写的照默认模型；条目里的 `model_kwargs` 逐键盖过默认的；条目可以指自己的别名文件 |
| `tests/models_access/test_diagnose.py` | 报告里有「这一层认识哪些模型」；**报告里没有 key 的值** |
| `tests/models_access/test_cli.py` | `check --model <注册表里的>`、`model <name> --api-key` 写文件、`--delete` |
| `tests/models_access/test_web.py` | 页面列出模型；保存一个条目写进文件；试机走的是那个条目 |
| `tests/coderagent/models/test_router.py` | 路由到一个注册表里的模型 → 那个模型自己的地址和 key（**今天那个泄漏的回归测试**） |
| `tests/models_access/test_standalone.py` | 这一层还是不认识 agent |

---

## 6. 迁移表

| 老的 | 新的 | 做什么 |
|---|---|---|
| `settings.yaml` 里的平铺字段 | 一样，还是默认模型 | 不用动 |
| 没有 `models:` 的文件 | 一样 | 不用动 |
| `coderagent` 的 `config.yaml` 里的 `model:` | 一样 | 不用动 |
| litellm 别名文件 | 一样，还能用 | 不用动（它现在是补空位的那一层） |

**没有一步需要迁移。** 注册表是加上去的，不是换上去的。

唯一的行为变化：**注册表里的模型可以有自己的地址和 key。**
今天没有注册表，所以今天没有东西会变。

---

## 7. 已知代价

1. **条目里忘了写地址，它就跟着默认模型的中转走。** 诊断表里写着每个模型最后用的地址，
   页面和 `model-access check` 都看得到。
2. **别名文件和注册表是两种写法。** 别名文件是 litellm 的老格式，这一层不废弃它：
   它现在的角色是「补空位的那一层」——条目和默认模型都没写的地址和 key，它来补。
3. **`verbosity` 还是会话级的**，不能按模型分。这一轮不做。
4. **备用链还是没有。** 模型 A 挂了换 B，是另一个专题。
5. **两个家都能写注册表。** 谁赢靠配置分层的顺序，不是靠「这一层说了算」。

---

## 8. 步骤

七个提交，一个分支 `feature/model-registry`。每一步都能自己跑通。

| # | 提交 | 做什么 | 关键文件 |
|---|---|---|---|
| 1 | `feat(models): the layer reads and writes a registry of models` | `read()`/`write()` 认 `models:`；`models()` / `write_model()` / `delete_model()`；写别的字段时注册表不丢 | `src/models_access/config.py` |
| 2 | `feat(models): a model of the registry overrides the model of the session` | `effective_of()` 多认 `reasoning_effort` / `max_retries` 两个 override，返回值多一个 `max_retries`；新函数 `effective_for()` | `src/models_access/settings.py` |
| 3 | `feat(agents): the router builds the backend of the model of the registry` | `ModelConfig.models`；新入口 `backend_for(config, name)`；`run.build_model` / `router.backend_for` / `/model` 重建都改用它 | `src/coderagent/{config/schema.py,models/settings.py,models/router.py,run.py,ui/commands/builtin.py}` |
| 4 | `feat(models): the diagnosis of the layer knows every model` | 报告里多一张「这一层认识哪些模型」的表（没有 key 的值）；`model-access check` 的文字版 | `src/models_access/diagnose.py` |
| 5 | `feat(models): the command of the layer knows every model` | `model-access model <name>` / `--delete`；`check --model` 看注册表里的模型 | `src/models_access/cli.py` |
| 6 | `feat(models): the page of the layer knows every model` | 网页从单表单变成「表 + 表单」：列表、增删改、逐个试机 | `src/models_access/web.py` |
| 7 | `docs: the registry of the models` | 用法文档（路由那份、包自己的 README）、设计文档索引、`mkdocs.yml` | `docs/usage/coderagent_routing.md`、`docs/design/README.md`、`mkdocs.yml` |

每一步都带着它的测试；`uv run --locked --extra full pytest tests/models_access tests/coderagent/models` 跑。
Windows 上这个仓库本来就有一批跑不过的测试（mcp、符号链接、本地环境、编辑器），
比的是**失败的那一组有没有变大**，不是全绿。
