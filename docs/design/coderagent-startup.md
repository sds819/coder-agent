# 专题：启动有多快

> 一句话：**界面不是慢，是被一个 import 挡住了。**那几秒的 `import litellm` 被挪到了屏幕之后。

> 相关代码：`src/coderagent/models/{__init__,prices,backends}.py`、`src/coderagent/core/tokens.py`、
> `src/coderagent/compat/retry.py`、`src/coderagent/ui/tui.py`、`src/coderagent/ui/widgets/markdown_message.py`。
> 测试：`tests/coderagent/models/test_prices.py`、`tests/coderagent/core/test_tokens.py`。
> 改动：提交 `8b2f568a`（分支 `perf/fast-start`）。

---

## 1. 一句话概括

界面挂载的时候要问一句「这个模型多少钱」。这个答案过去只有 litellm 知道，而 `import litellm`
自己就要好几秒。于是启动的路径是：

```
屏幕 → 问价格 → import litellm → 屏幕
```

现在把「问价格」和「import litellm」拆成两件事：**价格从 litellm 自带的表里读**（读文件是毫秒级的），
**litellm 在屏幕起来之后才在后台加载**，界面不等它。

---

## 2. 症状

| | 屏幕起来 | import 部分 |
|---|---|---|
| 改之前 | 7.4 s（作者机器）/ 5.63 s（本机，热缓存） | 0.86 s |
| 改之后 | 0.85 s（作者机器）/ 0.86 s（本机，热缓存） | 0.69 s |

七秒里有六秒在等一个跟「画界面」毫无关系的 import。

---

## 3. 怎么测

用 textual 的 headless 模式：App 挂载完就算「屏幕起来了」，不需要真的开一个终端。

```python
import asyncio, time
from pathlib import Path
from coderagent.config.loader import load_config
from coderagent.run import build_store
from coderagent.ui.tui import CoderApp

START = time.perf_counter()
cwd = Path(".").resolve()
config = load_config([], cwd=cwd)
app = CoderApp(config, cwd, store=build_store(config))

async def run():
    async with app.run_test(headless=True) as pilot:
        await pilot.pause()
        print("screen up in", round(time.perf_counter() - START, 2), "s")

asyncio.run(run())
```

**要跑两次。**第一次跑，Python 还在把每个模块编译成 `.pyc`，那几秒跟 litellm 无关：
本机第一次跑「改之前」的版本是 **44.93 s**，第二次才是 5.63 s。把这几秒算到 litellm 头上会得出错的结论。

---

## 4. 定位：`importtime` 说出了谁

```bash
python -X importtime -c "import coderagent.ui.tui" 2>&1 | sort -t'|' -k2 -rn | head
```

改之前的输出里，`litellm` 挂在 `coderagent.models.backends` 下面，而且是整棵树里最大的一坨。
单独测它：

```
import litellm   →   8.09 s   （本机）
```

一条链接着一条链：

1. `ui/tui.py` 挂载 → `_update_status()` 要显示「这个模型多少钱」；
2. 那句话走到 `models/backends.py` 的 `has_price()` → `litellm_module()`；
3. `litellm_module()` 是 `@cache` 的懒加载，但**第一次调用就是要 import**；
4. `import litellm` 在这里发生，而且发生在**屏幕要画出来之前**。

「懒加载」救不了这种场景：懒加载省的是「根本不用」的 import，而启动路径上**正是要用**。

---

## 5. 改法

三件事，从外到里：

### 5.1 价格走文件，不走 litellm

新增 `models/prices.py`：litellm 包里本来就带着一张价格表
（`model_prices_and_context_window_backup.json`），用 `importlib.util.find_spec` 找到包目录，读那个文件。
读文件是毫秒级的，而且**不会触发 import**。

```python
spec = importlib.util.find_spec("litellm")   # 找得到，不导入
```

`known(model)` 还认 `openai/gpt-4o` 这种带 provider 前缀的名字——和 litellm 自己找模型的规矩一样。

`has_price()` 变成：先查文件，文件里没有、而 litellm 已经加载了，才去问 litellm。

### 5.2 litellm 推迟到屏幕之后

`models/__init__.py` 里的 `litellm_module()` 本来就是懒加载的，只是被启动路径提前叫醒了。
现在 `ui/tui.py` 在挂载之后才叫它，而且**等两秒**：

```python
WARM_UP_DELAY = 2.0
self.set_timer(WARM_UP_DELAY, warm_up_litellm)
```

两秒不是随便挑的：import 会占住解释器，界面刚起来时还在画自己，import 抢在那个时候会让界面卡一下。
等界面画完、用户开始读字，import 才在后台线程里跑（`warm_up_litellm` 起的是 daemon 线程）。

界面不等它。第一次真的调模型时，litellm 大概率已经在里面了。

### 5.3 同类的推迟，一并做了

| 谁 | 之前 | 现在 |
|---|---|---|
| `litellm` | 启动路径上同步 import（几秒） | 屏幕起来 2 秒后在后台 import |
| `tiktoken` 词表 | 算 token 时同步读（读盘 + 可能的下载） | `core/tokens.py` 的 `defer_encoding()`：先用启发式（字符数 / 3.6），词表在后台读，读到了刷新一次 |
| `textual` 的 `Markdown` | 模块顶层 import，连带 `markdown_it` | `markdown_message.py` 里挪进 `compose()`：第一条消息出现时才加载 |
| `tenacity` | `compat/retry.py` 模块顶层 import | 挪进 `retry()`：真的要重试时才加载 |

---

## 6. 为什么不是别的做法

| 做法 | 为什么不做 |
|---|---|
| 自己维护一张价格表 | 会和 litellm 漂移——新模型、新价格都要跟。读它自带的表就不会。 |
| 让 litellm import 得更快 | 那几秒在 litellm 自己那边，改不动。 |
| 不 import，等第一次调用时再说 | 第一次调用正是用户等得最不耐烦的时候，那时再等几秒最糟。后台预热才有意义。 |
| 把价格判断删掉 | 「这个模型有没有价格」决定的是**要不要报钱**，不是可有可无的显示。 |

---

## 7. 已知代价

1. **屏幕刚起来的那一秒，token 数是启发式的。**词表读到之后 `warm_up_encoding` 会回调一次刷新状态栏。
   差的只是状态栏里的那个数字，压缩的判断本来就是估算——见 `core/budget.py`。
2. **自建 relay 的模型一开始可能算不出价。**价格表里没有它，`priced` 先是 False，等 provider 报回真实价格，
   `cost()` 里把它改成 True。计费以 provider 的账本为准。
3. **后台 import 失败不报错。**`warm_up_litellm` 把异常咽掉：真正要用模型的那次调用会自己报出来。
   启动时那一声「模型用不了」没有意义。

---

## 8. 怎么守住这条线

- **价格表**：`tests/coderagent/models/test_prices.py` 覆盖「表里有没有」「带前缀的名字认不认」「文件不在时怎么办」。
- **token 估算**：`tests/coderagent/core/test_tokens.py` 覆盖推迟读取时的启发式与读完之后的一致性。
- **启动时间本身没有测试**（不好测，也不该拿秒数当断言）。想看现状，跑一次 §3 的脚本，
  或者 `python -X importtime` 看第一行是谁。**新增顶层 import 之前，先看一眼 importtime。**
