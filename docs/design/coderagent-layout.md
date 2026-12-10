# 专题：输入框不挡对话

> 一句话：**输入框有自己的行，不压着对话区。**界面上不再有浮在内容上面的部件。

> 相关代码：`src/coderagent/ui/tui.py`、`src/coderagent/web/static/app.css`、
> `src/coderagent/web/templates/{en,zh}/chat.html`。
> 测试：`tests/coderagent/ui/test_tui.py`、`tests/coderagent/web/test_static.py`。
> 改动：提交 `126921ec`（分支 `perf/fast-start`）。

---

## 1. 一句话概括

界面有两个区域：**上面是对话区，下面是输入区**。对话区拿走剩下的所有空间并在里面滚动，
输入区（输入框 + 任务列表）永远保留自己的高度，任何时候都不画在对话区上面。

以前不是这样：终端里文件树和任务列表是 `dock` 出去的，web 里「跳到最新」那个按钮是
`position: absolute` 出去的。它们都浮在别的部件上面，谁的位置取决于别人的高度。

---

## 2. 症状

### 2.1 终端

`dock` 的两个部件会共享同一块屏幕：

| | 改之前（100×30，文件树开着，8 条任务） | 改之后 |
|---|---|---|
| 文件树 | `x 0..34, y 0..29` | `x 0..34, y 0..29`（自己的列） |
| 对话区 | `x 34..100, y 1..18` | `x 34..100, y 1..18` |
| 输入框 | `x 34..100, y 18..21` | `x 34..100, y 18..21` |
| 任务列表 | `x 0..100, y 21..29` ← **盖住文件树的下 8 行** | `x 34..100, y 21..29` ← 在输入框下面 |

任务列表是 `dock: bottom`，横着占满整行（`x 0..100`），于是它压在文件树的左下角上：
文件树被切掉一块，右边多出来一块空白。

还有第二个被压住的东西：**agent 的问题**（要批准的那个框）。它挂在对话区的滚动里，
对话一长就掉到屏幕外面；后来它有了自己的区域，可是那个区域没有上界——
diff 很长的时候，问题把输入框顶出了屏幕，用户连输入的地方都没有了。

还有第三种「卡住」，跟压盖无关：**agent 在等用户回答**。权限层判了一个工具调用为
「要问」，这一轮就停在 `awaiting_approval` 上，而 `approval_timeout` 默认是 0——
等到天荒地老。屏幕上却没有一点提示：状态栏上的状态会被后台读 tiktoken 词表的那次
重绘抹掉（`_update_status()` 不带状态，状态就没了），转圈的点也只在 `thinking` 的时候
有。一轮卡在等用户身上，屏幕看起来却跟没事一样。

### 2.2 Web

「跳到最新」那个按钮是 `position: absolute; bottom: 16px`，它的定位父级是 `.conversation`，
所以它跟着**整个列**走，而不是跟着消息列表走：

| | 改之前（1280×800） | 改之后 |
|---|---|---|
| 消息列表 | `53..621` | `53..621` |
| 输入框 `.composer` | `621..704` | `621..704` |
| 悬浮按钮 | `658..688` ← **落在输入框里** | `575..605`（在消息区里） |
| 输入框的 flex | `0 1 auto`（可以被压缩） | `0 0 auto`（不缩） |

窗口越矮，按钮越往输入框上压：400 高的时候按钮在 `258..288`，输入框在 `221..304`——
还是压在输入框上。

---

## 3. 怎么测

### 3.1 终端：量 `region`

textual 里每个部件都有一个 `region`（它在屏幕上的矩形）。打印出来，压盖就是数字：

```python
async with app.run_test(headless=True, size=(100, 30)) as pilot:
    await pilot.pause()
    for widget in app.screen.query("*"):
        region = widget.region
        print(widget.id, region.x, region.y, region.width, region.height)
```

要看的不是「好看不好看」，而是**两个矩形的行是否相交**。

### 3.2 Web：量 `getBoundingClientRect()`

浏览器里同理。网页跑在 SSE 上，`--dump-dom` 等不到空闲，所以把页面**存成静态文件**
再量：把 `<link>` 换成内联的 `<style>`，去掉 `app.js`，注入一段脚本把矩形写进 DOM。

```js
const r = document.querySelector("#composer").getBoundingClientRect();
```

---

## 4. 为什么以前会压盖

`dock` 的语义是「这个部件浮在别人的上面，别人的位置由我来让」。让的方式是**扣掉一块空间**，
但扣掉的是**整行或整列**。任务列表 `dock: bottom` 扣掉的是屏幕最下面 8 行——整行，
包括文件树占着的那 34 列。于是文件树被切掉。

web 那边的 `position: absolute` 更直接：绝对定位的元素不参与布局，父级有多高它就贴着父级，
父级有多宽它就横在中间——它不知道消息列表到哪儿为止。

这两种做法的共同点是：**部件的位置不来自「谁在上面谁在下面」，而来自「谁最后画」。**
重叠时你看到的是后画的那个，前一个的内容就丢了。

---

## 5. 改法

### 5.1 终端：一列 + 一个底部的区域

```
Horizontal #main
├── FileTree #files            width: 34        自己的列
└── Vertical #column           width: 1fr
    ├── StatusBar #status      height: auto
    ├── VerticalScroll #conversation   height: 1fr; min-height: 0
    ├── Vertical #prompt       height: auto; max-height: 50%; overflow-y: auto
    └── Vertical #bottom       height: auto
        ├── Input #input
        └── TodoPanel #todos   height: auto
```

要点：

- 文件树从 `dock: left` 变成**一列**——它跟对话区并排，不跟对话区上下重叠。
- 输入框和任务列表都放进 `#bottom` 这个区域，`height: auto`：**它们多高，对话区就少多高**。
  任务列表从 4 条长到 8 条，对话区自己变矮。
- 对话区 `height: 1fr; min-height: 0`：拿走剩下的空间，里面自己滚动。
- agent 的问题（要批准的那个框）有自己的区域 `#prompt`，在对话区和输入框**之间**。
  它以前挂在对话区的滚动里：对话一长，问题就掉到屏幕外面去了。
- `#prompt` 的高度**有上界**（`max-height: 50%`）：diff 再长也是在自己的区域里滚，
  不会把输入框顶出屏幕。问题、选项在 diff 的前面，所以滚动的起点就是用户先要看的那几行。
- 没有 `dock`，也就没有「谁让谁」的顺序问题。

### 5.2 等用户回答的时候，屏幕要说话

一轮停在 `awaiting_approval` 上的时候，屏幕上有三样东西在说「我在等你」：

- 状态栏留着会话的状态，写成人话：`waiting for you`。
  状态是**留着**的：`_update_status()` 不带状态的时候，状态不清——不然后台读词表的那次
  重绘会把提示抹掉。
- 转圈的点在整个回合里都在（`thinking`、`executing`、`awaiting_approval` 都算），
  回合没结束，点就不该消失。
- 输入框被禁用（它已经不能打字了），问题框在 `#prompt` 里自己的位置上。

所以「等用户」和「卡死」在屏幕上不是一回事。

### 5.3 Web：一个 stream，下面一个 composer

```html
<main class="conversation">
  <div class="stream">
    <div id="messages" class="messages"></div>
    <button id="to-latest" class="to-latest" hidden>跳到最新</button>
  </div>
  <form id="composer" class="composer"> ... </form>
</main>
```

```css
.conversation { display: flex; flex-direction: column; min-width: 0; min-height: 0; overflow: hidden; }
.stream { position: relative; flex: 1 1 auto; min-height: 0; display: flex; flex-direction: column; }
.messages { flex: 1 1 auto; min-height: 0; overflow: auto; padding: 16px; }
.composer { display: flex; flex-direction: column; flex: 0 0 auto; gap: 8px; padding: 12px; ... }
```

要点：

- `.stream` 是消息区自己的容器，`position: relative` 让那个悬浮按钮的定位父级变成**消息区**，
  不再是整列——按钮落在消息上方 16px，永远碰不到输入框。
- `.composer` 用 `flex: 0 0 auto`：输入框**不缩**。窗口矮的时候，从消息区拿空间，不是从输入框拿。
- `.messages` 用 `flex: 1 1 auto; min-height: 0`：拿剩下的空间，超出就在自己里面滚
  （`scrollHeight` 可以比 `clientHeight` 大，这是对的）。

---

## 6. 为什么不是别的做法

| 做法 | 为什么不做 |
|---|---|
| 给文件树和任务列表算一个「让开」的偏移 | 偏移量跟着对方的高度变，两个部件互为因果，谁算谁都不对。 |
| 把输入框做成半透明 / 覆盖式 | 看着省地方，但被盖住的字还是读不到。 |
| 把对话区的高度写死 | 终端尺寸、任务条数、窗口高度都是变的，写死必然溢出。 |
| 只调 z-index / 层级 | 那是让「谁盖住谁」更确定，不是让「不重叠」。 |
| 让对话区盖住输入框 | 那输入框就没法用了。 |

---

## 7. 已知代价

1. **终端只有 5 行高的时候，输入框的下边框会落在屏幕预留的那一行上。**
   屏幕 5 行去掉预留行只剩 4 行，状态栏占 1 行、输入框占 3 行，对话区被挤到 1 行，
   输入框的下边框于是压到预留行。6 行以上就没有这个问题（实测 6 / 8 / 12 / 30 行都对）。
   这个尺寸的终端本来也做不了什么事。
2. **文件树现在占的是宽度，不是浮层。**以前它是浮在左边的一层，现在它把对话区挤窄 34 列。
   树默认是关着的（`ctrl+t` 打开），所以平时无感。
3. **web 的「跳到最新」按钮现在贴着消息区的下沿**，而不是贴着整列的下沿。
   窗口很矮、消息区很小时，按钮离输入框比较近——但它不再压着输入框。
4. **问题区最多占屏幕的一半。**diff 比一半屏幕还长的时候，问题在自己的区域里滚，
   对话区被挤矮——但输入框始终在屏幕上。

---

## 8. 怎么守住这条线

- **`tests/coderagent/ui/test_tui.py`**
  - `test_the_input_is_a_region_of_its_own`：终端 30 / 20 / 12 / 8 行四种高度下，
    输入框的行号不小于对话区的末行，且不超出屏幕高度。
  - `test_the_task_list_does_not_lie_over_the_conversation`：任务列表出现时，输入框在对话区下面、
    任务列表在输入框下面。
  - `test_the_file_tree_stands_beside_the_conversation`：文件树的右沿不超过输入框的左沿。
  - `test_the_question_of_the_agent_is_where_the_user_can_see_it`：问题在对话区下面、输入区上面，
    而且整个在屏幕里。
  - `test_a_long_question_does_not_push_the_input_away`：diff 有 40 行时，输入框还在屏幕上。
  - `test_the_dots_stay_while_the_agent_waits_for_an_answer`：状态变成 `awaiting_approval`
    之后，转圈的点还在——这一轮还没结束。
  - `test_the_bar_says_that_the_agent_waits_for_the_user`：状态栏写着 `waiting for you`，
    而且一次不带状态的重绘不会把它抹掉。
- **`tests/coderagent/ui/test_builtin_commands.py`**
  - `test_the_bypass_mode_says_that_it_is_not_on_yet`：`/mode bypass` 说清楚「还没开」，
    模式也不变——用户等的是不会来的问题。
- **`tests/coderagent/test_system_prompt.py`**
  - `test_the_agent_knows_which_model_it_is`：提示里写着自己是哪个模型，用户问「当前模型」
    的时候，agent 不用满世界找。
- **`tests/coderagent/web/test_static.py`**
  - `test_the_input_is_below_the_conversation`：页面里 `#messages` 在 `#composer` 之前，中间有 `.stream`。
  - `test_the_input_keeps_the_room_it_needs`：CSS 里输入框是 `flex: 0 0 auto`，
    消息区是 `flex: 1 1 auto; min-height: 0; overflow: auto`。

这些断言量的都是**位置**，不是像素：只要还是「上面一个区域、下面一个区域」，
换个主题、换个字体、改文案都不会红；一旦谁又浮上去了，就红。

**新增部件时**：先问它属于哪个区域。是区域的一部分，就放进那个容器；
要浮起来（比如提示气泡），就给它一个明确的定位父级，并确认那个父级不会盖住输入区。
