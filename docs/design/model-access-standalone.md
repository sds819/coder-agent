# 专题：模型层独立成仓库

> 相关代码：`sds819/model-access`（搬走的那一层）、`src/coderagent/models/`（留下的调用点）
> 它的测试：`sds819/model-access` 的 `tests/models_access/`（搬走了）、`tests/coderagent/`（留下）
> 上游专题：[coderagent-model-access.md](coderagent-model-access.md)（层的边界与发布）、
> [coderagent-model-registry.md](coderagent-model-registry.md)（注册表）
> 状态：搬完了（2026-12-12）。S0–S7 全部完成：层住在 `sds819/model-access`，
> 0.6.0 从自己的仓库发上了 PyPI（本地已经是 0.7.1），agent 依赖它。

## 1. 一句话结论

模型层**已经是独立的包**：`model-access`，PyPI 上有自己的版本、自己的轮子、自己的发布流水线，
层里没有一处 import `coderagent`。它缺的只有一件事——**源码还住在 coder-agent 的仓库里**，
而 coder-agent 的轮子把它一起打包。

搬到自己的仓库 `sds819/model-access`、让 coder-agent 变成它的一个消费者，
这是「独立成一个项目」的最后一里路。**代价是跨仓库的改动要排队**：层先发版，agent 再升依赖。

**现在（2026-12-12）**：层住在 `sds819/model-access`，agent 依赖 PyPI 上的
`model-access>=0.5`（锁文件里是 0.6.0）。本文 §2 说的是搬家之前的样子——
留着是为了看懂代价从哪来。

## 2. 搬家之前的样子

### 2.1 层已经是独立的包

| 事情 | 那时候的样子 |
|---|---|
| 包名 | PyPI 上叫 `model-access`，import 叫 `models_access` |
| 版本 | 自己的：`sds819/model-access` 的 `src/models_access/version.py`（搬家前在 agent 的仓库里），0.7.1（跟 agent 的 0.2.15 各走各的；PyPI 上最新的是 0.6.0） |
| 轮子 | `uv build src/models_access` 单独构建 |
| 发布 | `.github/workflows/release-models.yaml`，手动触发，OIDC trusted publishing，不存 token |
| 闸门 | `sds819/model-access` 的 `tests/models_access/test_standalone.py`：包和它的测试都不许 import `coderagent` |
| 依赖方向 | 层 → agent：0 处（只有 `~/.coderagent` 这样的路径字符串）；agent → 层：27 个文件、53 处 import |

### 2.2 但它还住在 agent 的仓库里

```
coder-agent/
├── src/models_access/      # 层的源码：30 个模块，约 3000 行
├── src/coderagent/         # agent：53 处 import models_access
└── pyproject.toml          # include = ["coderagent*", "models_access*"]  ← 轮子把层一起打包
```

`uv.lock` 里**没有** `model-access` 这个条目——它不是依赖，是源码。
所以「层是独立的」这件事，今天靠的是纪律（那道闸门测试），不是结构。

### 2.3 搬走能得到什么

1. **层能被别的系统真的拿走**：现在 `pip install model-access` 是能装的，但改层要动 agent 的仓库，
   别的系统 vendored 一份之后也没法跟着更新。
2. **层的版本跟 agent 解耦**：层改坏了不用动 agent 的版本号，反过来也一样。
3. **边界从纪律变成结构**：物理分仓之后，`test_standalone.py` 那道闸门不再是「记得别 import」，
   而是「想 import 也 import 不到」。
4. **依赖关系一眼看得见**：agent 的 pyproject 写 `model-access>=0.5`，
   而不是把 3000 行源码塞进自己的轮子里。

## 3. 搬什么，怎么搬

### 3.1 搬走的

| 东西 | 从 | 到 |
|---|---|---|
| 层的源码 | `src/models_access/` | 新仓库的 `src/models_access/`（位置照旧） |
| 层的测试 | `tests/models_access/` | 新仓库的 `tests/models_access/`（位置照旧） |
| 两条流水线 | `.github/workflows/package-models.yaml`、`release-models.yaml` | 新仓库的 `.github/workflows/` |
| 层自己的 README / LICENSE | `src/models_access/README.md` 等 | 新仓库的 `src/models_access/`（照旧） |

### 3.2 留下的

| 东西 | 留在哪 | 为什么 |
|---|---|---|
| agent 的 53 处 import | `src/coderagent/` | 它们 import 的是 `models_access` 这个**名字**，不是那个目录 |
| agent 侧的测试 | `tests/coderagent/` | 测的是 agent 跟层的配合，层装哪儿都行 |
| `tests/models_access/test_standalone.py` | 跟层走 | 它找的是**装出来的那个包**（`models_access.__file__`），对着轮子跑也成立 |
| 层在 agent 里的门面 | `src/coderagent/models/check.py` 等 | 「旧路径还能用」的门面，跟层住哪儿无关 |
| agent 的 `compat` | `src/coderagent/compat/` | 同上 |

### 3.3 搬不动的东西（软耦合，认了）

层知道 agent 的两件事，搬走也带不走：

- `~/.coderagent` 这个家（`config_home()`）——`MSWEA_CODER_HOME` 指到哪就用哪；
- `~/.coderagent/.env` 和 `~/.coderagent/config.yaml` 里的 key（cc-switch 那一路）。

这是**有意的**：层在没有 agent 的机器上也认这些路径，用户不用改配置。
所以新仓库不是「跟 agent 无关」，是「不需要 agent 就能用」。

不过层后来把这条路收窄了（层 0.8.0）：层只读自己的家
（`~/.model-access`），agent 的家它一个文件也不读——`config_home()` 只剩下
「路径是谁的」这一层意思。这两条软耦合是**已经断开的**：层知道那些路径，
是为了不认错，不是为了去读。

### 3.4 git 历史怎么搬

用 `git subtree split`，历史不断：

```bash
# 层自己的历史（只含有 src/models_access 变化的提交）
git subtree split --prefix=src/models_access -b layer-split
# 层测试的历史
git subtree split --prefix=tests/models_access -b layer-tests-split
```

两个分支推到新仓库，`git merge --allow-unrelated-histories` 合起来，
再补一个「把包放进 `src/models_access/`」的提交（split 出来的是目录内容，位置要对齐）。
不这么搬而直接拷贝，历史就断了——层的作者会介意。

## 4. agent 侧怎么变成依赖者

### 4.1 依赖怎么写

```toml
# coder-agent/pyproject.toml
dependencies = [
    "model-access>=0.5",   # 模型层：独立的包，独立的版本
    ...
]
```

下界而不是 `==`：层有了自己的仓库和自己的版本号，它的版本自己说了算——
接口变了是它自己的事（它得按 semver 来）。agent 这边不替它设上限。

### 4.2 轮子不再打包它

```toml
[tool.setuptools.packages.find]
where = ["src"]
include = ["coderagent*"]        # 去掉 "models_access*"
```

**这一步不做会出事**：`pip install coder-agent` 会自带一份旧的 `models_access`，
用户再 `pip install model-access` 就是两份，谁盖谁看安装顺序——
最难查的那类 bug（§7 已知代价里已经写过一次）。

### 4.3 锁文件

`uv.lock` 里会多出 `model-access` 这个条目（来自 PyPI），`uv lock` 重新生成。
CI 里的 `uv sync --locked` 因此装的是**已发布的层**，不是本地源码——
这正是「依赖者」的含义。

### 4.4 测试怎么分家

| 测试 | 在哪跑 | 装的是什么 |
|---|---|---|
| `tests/models_access/`（221 条） | 新仓库的 `package-models.yaml` | 装出来的**轮子** |
| `tests/coderagent/`（1700+ 条） | agent 仓库的 `pytest.yaml` | PyPI 上的 `model-access` |

agent 的 CI 从此不再测层的源码——它测的是**已发布的层**。这是拆分的代价，
也是「层的质量由层的仓库负责」的意思。

## 5. 发布链路

### 5.1 交接口

```
0.5.0  从 coder-agent 仓库发（trusted publisher 现在指着它）→ PyPI
       ↓ PyPI 的 trusted publisher 改成 repository = model-access（owner 在 PyPI 后台点）
0.6.0  从 model-access 仓库发
```

0.5.0 已经在 PyPI 上了（注册表、状态栏、「你好」问候都在里面），所以 agent 依赖 `>=0.5` 装得到。

### 5.2 PyPI 那张表只改一个字段

trusted publisher 四个字段，逐字对上：

| 字段 | 现在的值 | 拆完的值 |
|---|---|---|
| PyPI 项目名 | `model-access` | 不变 |
| Owner | `sds819` | 不变 |
| **Repository name** | **`coder-agent`** | **`model-access`** |
| Workflow name | `release-models.yaml` | 不变（只写文件名） |

外加可选的 Environment name：`pypi`（新仓库里也要有同名环境）。

**这一步只能在 PyPI 后台点，代码里做不了。** 忘了改，新仓库的发布会报 `invalid-publisher`。

### 5.3 环境与分支策略

新仓库里也要有 `pypi` 环境（发布 job 声明了它），并给它一条部署分支策略
（放行 `main` 和 `feature/model-access`）。这一步**走 API 就能写**：

```
GET/POST /repos/sds819/model-access/environments/pypi/deployment-branch-policies
```

（跟 `coder-agent` 那个仓库的做法一样——见 `coderagent-model-access.md` §8.4。）

## 6. 守门

| 闸门 | 守什么 | 搬走以后 |
|---|---|---|
| `tests/models_access/test_standalone.py` | 包和它的测试都不 import `coderagent` | 跟层走，在新仓库里守 |
| `.github/workflows/package-models.yaml` | 装轮子 → 干净环境跑层的测试 → 断言 `coderagent`/`litellm` 不在 `sys.modules` | 跟层走 |
| `release-models.yaml` 的 build job | 构建、`twine check`、装进干净环境冒烟 | 跟层走 |
| `tests/coderagent/test_no_cycle.py` | `models` 与 `core` 不互相 import | 留在 agent 仓库 |
| agent 的 `pytest.yaml` | agent 的全套测试（现在含层的测试） | 留在 agent 仓库，但层的测试不再在这里 |

## 7. 已知代价

1. **跨仓库的改动要排队**（最贵的一条）。层改了接口，agent 的调用点要另开一个 PR；
   而在层的新版发到 PyPI 之前，agent 的 CI 装不到它（CI 装的是 PyPI 版）。
   一次跨界改动 = 层发版 → 等 PyPI → agent 升依赖 → agent 的 CI 才绿。串行，多等一轮。
2. **开发回路变长**。改层代码后，本地 `uv sync` 拉的是 PyPI 上的旧版。
   层的开发者住在新仓库里、改完发版；agent 这边只消费。（不做 uv 的 path 桥：
   那会让 lock 文件和 CI 都变成两套。）
3. **装两份的坑**（§4.2）。忘了从 setuptools 的 include 里去掉 `models_access*` 就会中招。
4. **两套 CI**。层有自己的（装轮子、跑自己的测试），agent 有自己的。绿灯的含义不同了。
5. **文档里的路径**。几十处写死 `src/models_access/...`（含设计文档里的行号引用）要改。
6. **PyPI 的交接口有一个窗口**。从「publisher 改仓库」到「新仓库第一次发版」之间，
   层的新版本发不出去。这段窗口里只能发 agent 的版本。

## 8. 步骤清单

每一步做完都验一次；每一步都能单独回滚。

- [x] **S0** 发 `model-access 0.5.0` 到 PyPI（从 `coder-agent` 仓库 dispatch `release-models.yaml`，
      先 `build_only` 再真发）。**验**：PyPI 的 JSON API 里出现 0.5.0。✅ 2026-12-12
- [x] **S1** 本设计文档 + `docs/design/README.md` 索引（留在 agent 仓库，它讲的是两个仓库的关系）。✅
- [x] **S2** 建新仓库 `sds819/model-access`（public，MIT，default branch `main`）。
      **验**：仓库在，AGENTS.md 在。✅
- [x] **S3** `git subtree split` ×2 → 推到新仓库 → 把包和测试放进 `src/models_access/` 与
      `tests/models_access/` → 补仓库级的 `README.md`、`AGENTS.md`、`pyproject.toml`（ruff 配置）。
      **验**：新仓库的 `package-models.yaml` 绿；新仓库的 `pytest tests/models_access` 绿。✅
      （层的历史 27 个提交、测试的历史 22 个提交，都跟过去了。）
- [x] **S4** 新仓库建 `pypi` 环境 + 部署分支策略（API）。**验**：`GET .../environments/pypi` 有它。✅
- [x] **S5** **owner 动手**：PyPI 后台把 trusted publisher 的 Repository name 改成 `model-access`。
      **验**：新仓库发一次 0.6.0 成功（`build_only` 先试）。✅ 2026-12-12
      （owner 改完字段后，第一次 dispatch 仍报 `invalid-publisher`；重试一次即成功。
      `build_only` 早就绿：轮子构建、`twine check`、装进干净环境冒烟，都过了。）
- [x] **S6** agent 侧改造：pyproject 加依赖、setuptools 的 include 去掉 `models_access*`、
      `uv lock`、删掉 `src/models_access/` 与 `tests/models_access/`、删掉搬走的两条流水线、
      改 `AGENTS.md` 与文档里的路径。**验**：`uv sync --locked` 后 `pytest` 的失败集合与今天的
      已知旧失败相同（63 条，Windows 上那些老的）。✅
- [x] **S7** 收尾：两边的 CI 各跑一轮；层发 0.6.0；agent 发一个新版本。✅ 2026-12-12
      （两边的 CI 都绿；层从自己的仓库发了 0.6.0——build / publish / smoke-test 全绿；
      agent 发了 0.2.14 与 0.2.15；锁文件随后升到层 0.6.0，测试的失败集合与旧的 63 条一致。）

## 9. 回滚

每一步都能单独退：

- S0–S5 不动 agent 的任何东西（除了 S1 的一份文档）——PyPI 上多一个版本而已。
- S6 是唯一动 agent 结构的一步，回滚 = `git revert` 那几个提交 + `uv lock`。
- S2–S3 建的仓库和推的提交，删仓库即可（层的历史在 agent 仓库里也还有一份）。
