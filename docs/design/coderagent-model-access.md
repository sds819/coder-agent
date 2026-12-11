# 专题：模型接入层

> 一句话：**「这个模型是哪家的、key 从哪来」这件事不该住在 agent 里。**它搬到了一个自己站得住的包
> `coderagent_models` 里：别的系统可以直接依赖它。

> 相关代码：`src/coderagent_models/{provider,litellm_config,switcher,settings,paths}.py`。
> 测试：`tests/coderagent_models/`。
> 分支：`feature/model-access`。

---

## 1. 一句话结论

模型调用分成两半：

| | 是什么 | 住在哪 |
|---|---|---|
| **接入层** | 这模型是哪家的、key 和 endpoint 从哪来、别名文件怎么解析、cc-switch 选了哪个中转 | `src/coderagent_models/` |
| **调用层** | 怎么把请求发出去、流式事件怎么归一化、路由怎么选、预算怎么算 | `src/coderagent/models/` |

接入层**不 import 任何 `coderagent.*`**。这不是约定，是一条测试守着的：

```python
# tests/coderagent_models/test_standalone.py
def test_the_package_does_not_import_the_coding_agent():
    assert [...] == []
```

所以别的系统想用同一套厂商识别和 key 优先级，有三条路：

1. `pip install coderagent-models`（独立轮子，只有 `pyyaml` 一个依赖）
2. 把 `src/coderagent_models/` 整个目录 vendor 进去
3. 从主包 `coder-agent` 里拿（主包也收录它）

---

## 2. 现状：为什么原来用不了

原来这些代码都在 `src/coderagent/models/` 里，跟路由、流式、预算混在一起。别的系统要用，只有两条路：

- 把那几个文件拷过去（下次上游改了不会跟着变）
- `pip install coder-agent`——于是把 textual、fastapi、uvicorn 全拖进来

还有一个更隐蔽的问题：**改一处要动一大片**。加一家新厂商要碰 `provider.py` 的两张表、`settings.py`、
`switcher.py`、`backends.py`，全都住在 agent 里，改完得跑 UI 的测试。

---

## 3. 方案

### 3.1 包里有什么

```
src/coderagent_models/
├── provider.py        # 厂商识别：PROVIDERS / FAMILIES / split / join / normalize / env_key / env_base
├── litellm_config.py  # 别名文件：locate / deployments / resolve
├── switcher.py        # cc-switch 写的 Claude Code / Codex 配置
├── settings.py        # 名字、地址、key、参数：effective_of / model_view_of / api_base_of / join_name
├── paths.py           # config_home()：~/.coderagent
├── version.py
└── pyproject.toml     # 独立可打包：name = "coderagent-models"
```

依赖方向只有一条：

```
coderagent  →  coderagent_models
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

### 3.3 一处保留

`coderagent/models/settings.py` 没有被清空。它留着三个要读用户配置文件的函数：

- `effective_model(cwd, overrides)`
- `effective_api_key(cwd)`
- `model_view(cwd)`

这三个要 `load_config`，那是 agent 的事。其余的（`effective_of`、`model_view_of`、`view_text`、
`api_base_of`、`hint`……）全在新包里。

### 3.4 路径怎么定的

`config_home()` 原来在 `coderagent/paths.py`，18 个调用点都在用。搬家之后它住在新包里，
`coderagent/paths.py` 改成 re-export：

```python
from coderagent_models.paths import config_home
```

18 个调用点一个没动。

---

## 4. 为什么不是别的做法

### 4.1 为什么不是只开一个 git 分支

分支不解决复用：`git clone` 之后要自己挑文件、自己删掉 agent 的依赖。一个「能被别人拿去用」的
东西，得是一个**能被 import 的包**，而且得有一个测试说明它没有拖别人下水。

分支是**工作流**的边界（后面的模型调用改动都在 `feature/model-access` 上进行），包是**代码**的边界。
两件事，分开做。

### 4.2 为什么不是把调用层也搬进来

`backends.py` / `streaming.py` / `compat/retry.py` 依赖 litellm 和 tenacity。搬进来，新包就
不再是「零依赖、谁都能用」的了。现在的分界是：**接入层零依赖（除 pyyaml），调用层依赖 litellm。**

这是第 5 步的候选：把调用层也搬进来，新包就变成完整的「怎么接一个模型」。

### 4.3 为什么旧路径留了一行 re-export

`coderagent/models/provider.py`、`litellm_config.py`、`switcher.py` 三个模块**真的断了**：
旧路径不存在了。留一行 `from coderagent_models.provider import *` 看着很温柔，
但它会让「真搬」变成「两份代码」——下次改动又会漏掉一处。

`coderagent/models/settings.py` 是另一回事：它本来就有两半，搬走的那一半只是**换了住的地方**，
所以旧路径继续 import 得到那些名字（一处实现，两个名字）。库使用者不会因为这次搬家而崩，
想直接指向新家的人写新路径。

### 4.4 为什么协议放在新包里，而不是新包依赖 pydantic

新包一旦依赖 pydantic，别的系统就得装 pydantic。而 pydantic 的 `ModelConfig` 里还有一堆
agent 特有的字段（routing、capabilities、verbosity……），那些不属于「怎么接一个模型」。

---

## 5. 怎么测

| 测试 | 守什么 |
|---|---|
| `tests/coderagent_models/test_standalone.py` | 新包不 import `coderagent`（架构闸门） |
| `tests/coderagent_models/test_provider.py` | 厂商识别、key/base 优先级 |
| `tests/coderagent_models/test_litellm_config.py` | 别名文件 |
| `tests/coderagent_models/test_switcher.py` | cc-switch |
| `tests/coderagent_models/test_settings.py` | `effective_of` / `model_view_of`（用鸭子类型，不碰 agent） |

`tests/coderagent_models/test_settings.py` 里的 `Model` 是个 dataclass，七个字段，
**不是** `ModelConfig`。这一点很重要：如果哪天新包偷偷需要了 agent 的配置，
鸭子类型就再也满足不了，测试会红。

端到端手工验：

```bash
coder model --test                                  # 走 models/check.py，真调一次模型
OPENAI_API_BASE=https://relay.test/v1 coder --model deepseek-chat   # 只有 base，没有 key
```

第二条是最容易被搬坏的规则：`env_base()` 的优先级——名字里没写厂商、厂商自己没有 key、
但环境里有 `OPENAI_API_BASE` 时，落到了 OpenAI 协议的中转站。

---

## 6. 迁移表

| 旧路径 | 新路径 |
|---|---|
| `coderagent.models.provider` | `coderagent_models.provider` |
| `coderagent.models.litellm_config` | `coderagent_models.litellm_config` |
| `coderagent.models.switcher` | `coderagent_models.switcher` |
| `coderagent.models.settings.provider_of` | `coderagent_models.provider.provider_of` |
| `coderagent.models.settings.api_base_of` | `coderagent_models.settings.api_base_of` |
| `coderagent.models.settings.join_name` | `coderagent_models.settings.join_name` |
| `coderagent.models.settings.env_api_key` | `coderagent_models.settings.env_api_key` |
| `coderagent.models.settings.key_source` | `coderagent_models.settings.key_source` |
| `coderagent.models.settings.key_of` | `coderagent_models.settings.key_of` |
| `coderagent.models.settings.hint` | `coderagent_models.settings.hint` |
| `coderagent.models.settings.effective_of` | `coderagent_models.settings.effective_of` |
| `coderagent.models.settings.model_view_of` | `coderagent_models.settings.model_view_of` |
| `coderagent.models.settings.key_text` | `coderagent_models.settings.key_text` |
| `coderagent.models.settings.view_text` | `coderagent_models.settings.view_text` |
| `coderagent.models.settings.effective_model` | 不变 |
| `coderagent.models.settings.effective_api_key` | 不变 |
| `coderagent.models.settings.model_view` | 不变 |
| `coderagent.paths.config_home` | 不变（re-export） |

前三行是**真的断了**：旧模块不存在了。settings 那一组只是换了住的地方——旧路径
`coderagent.models.settings` 仍然 import 得到那些名字（它从新包里 import 过来），
所以库使用者不会因为这次搬家而崩。想直接指向新家的人写新路径。

`coderagent_models/__init__.py` 把常用的都导出来了，短路径也行：

```python
from coderagent_models import effective_of, provider_of, config_home
```

---

## 7. 已知代价

1. **公开路径变了**。项目自称「as a library」，这是 breaking change。缓解：上面的迁移表。
   没有 shim。
2. **两个版本号**。主包 `coder-agent 0.2.11`，新包 `coderagent-models 0.1.0`。主包不依赖新包
   （它就在同一个源码树里），所以 release 流水线不用动。新包单独发布要另加一条流水线——**本次不做**。
3. **闸门测试是长期维护成本**。以后有人在新包里 import 一次 `coderagent`，测试就红。
   这是故意的：它拦的是「依赖方向倒过来」这种改起来最贵的错。
4. **搬过去的代码带着原来的耦合气味**。`settings.py` 里那套「key 从哪来」的优先级，
   本质上是 coderagent 的产品决策（cc-switch 的优先级、`.env` 的顺序）。搬出去意味着别的系统
   继承了这套优先级。这是有意的（照抄，不重写）。
5. **一个本次不修的旧问题**：`coderagent.models.gateway:6` import `coderagent.core.protocols`，
   而 `core/protocols.py:6` 又 import `coderagent.models.streaming`——`models ⇄ core` 在包级别是
   双向的，今天不炸只因为两条边在模块级别不对称。本次搬的是接入层，不碰这条线，
   所以**问题原样留着**。真正的修法是把 `ModelEvent` 挪到一个中立模块，那是第 5 步的事。
