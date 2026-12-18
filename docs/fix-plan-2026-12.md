# Bug 修复文档（按等级划分）

- 来源：[`docs/review-2026-12.md`](review-2026-12.md)（六个分域审查 agent + 主审复现）
- 基线：`main` @ `151e9040`
- **本文件是计划，不是实施。** 任何代码改动需另行执行。
- 每一条都可独立追溯：编号与审查报告的 `P0-x / P1-x / P2-x / 卫生-x / 文档-x / 测试-x` 一一对应。

**当前进度**：已完成 107 组（全部）—— L0 的 7 项、L1 的 48 项、L2 的 32 项、L3 的 20 项都已落地，每一组后面都写着它做了什么。本轮最后补上的四处：L1-F4（stage 的 id 完整匹配，名字后面带路径不算 id）、L1-E1（MCP 命令按平台切分的用例）、L1-G1（Web 对 pydantic 的校验错也回 400）、L0-5（`coder web` 的说明不再说「没有认证」）。每一条的旁边都有「—— **已完成**」的记号。

**Windows 基线**：修复前 63 个用例失败，L1-E1 之后为 49 个，L1-E2 ~ E5 之后为 48 个（`test_bash_kills_a_command_that_runs_too_long` 随子进程树的修复转绿），L1-F、L1-G 与 L1-H 之后仍是 48 个；每次改动都对比失败集合，必须与基线一致。

---

## 分级标准

| 等级 | 含义 | 处置时限 | 合并门槛 |
|---|---|---|---|
| **L0 阻断** | 可被绕过造成越权 / 不可逆损害 / 法律错误 | 立刻，下个版本前 | 必须有针对性回归用例（含 Windows） |
| **L1 高** | 真实场景下行为错误、界面卡死、数据丢失、平台完全失效 | 本迭代内 | 必须有回归用例 + 手工验证记录 |
| **L2 中** | 资源泄漏、性能退化、语义不一致、体验缺陷 | 后续迭代 | 至少一个用例锁住新行为 |
| **L3 债** | 工程卫生、文档、依赖、测试覆盖 | 按批次清理 | 需 CI 可验证（ruff / 矩阵 / strict build） |

## 通用约束（每条修复都要遵守）

1. **Windows 优先**：本项目在 Windows 上开发，L1 及以下凡涉及路径、子进程、命令行的修复，必须同时提供 `os.name == "nt"` 用例，并让 Windows 测试套件回到全绿（已是全绿，见 L3-03）。
2. **不扩大防御层数**：涉及安全边界的修复优先「统一到一处」而不是「再叠一层」（例如路径判定应收敛到单一实现，见 L1-B3）。
3. **锁文件同步**：改 `pyproject.toml` 必须 `uv lock` 并提交，否则 `--locked` 构建直接失败。
4. **提交消息**按 AGENTS.md 的 `fix(component):` 规范，组件名取 `tools / agents / ui / config / run / models / env / cli / deps`。
5. **不写「以后再说」的注释**：修不完的降级到 L2/L3，不要在 L0/L1 里留 TODO。
6. **最小改动**：本项目奖励最小代码，修复优先改判定条件与合并重复实现，不引入新框架。

---

# L0 — 阻断级（7 项）

## L0-1　许可证与安全策略仍署名第三方作者
**对应** `P0-7`

- **位置**：`LICENSE.md:3`、`docs/SECURITY.md:5`、`pyproject.toml:12`
- **现象**：`LICENSE.md` 写 `Copyright (c) 2025 Kilian A. Lieret and Carlos E. Jimenez`；`docs/SECURITY.md` 让报告者发邮件给四个 Princeton 地址。而 `pyproject.toml` 的 author 是 `sailor <sds819@126.com>`。已核实 PyPI 上 0.2.15 的 `License:` 元数据字段仍是这段第三方版权。
- **根因**：从 SWE-agent fork/借鉴时未替换法律文本；`license = {file = "LICENSE.md"}` 把整段许可证内联进包元数据。
- **修复**
  1. `LICENSE.md` 版权行改为本项目作者与年份（保留 MIT 正文不动）。
  2. `docs/SECURITY.md` 换成本项目自己的报告渠道。
  3. `pyproject.toml` 改 SPDX 形式：`license = "MIT"` + `license-files = ["LICENSE.md"]`，`requires = ["setuptools>=77"]`（与 L3-09 合并）。
  4. 重新发版，让修正后的元数据到达用户。
- **验收**：`python -m build` 后检查 `*.dist-info/METADATA` 的 `License-Expression: MIT` 与 `License-File: LICENSE.md`，且不再出现 `Lieret`。
- **风险**：元数据字段变更属于「破坏性协议变更」——旧版本仍带旧字段，需在发版说明里点明。

—— **已完成**：版权与安全策略换成项目自己的，包元数据用 SPDX 的 `license = "MIT"`；借鉴自 mini-swe-agent 的部分另有 `THIRD_PARTY_LICENSES/mini-swe-agent-LICENSE` 说明来源与许可

## L0-2　`bash` 分段器不认 `&`，破坏性命令被放行
**对应** `P0-1`

- **位置**：`src/coderagent/tools/bash_policy.py:206`
- **现象（已复现）**：`segments('ls & rm -rf important')` → `['ls & rm -rf important']`；`classify` → `('safe','')`；`PermissionPolicy.evaluate('bash', ...)` → `Decision('allow')`，**用户看不到任何审批提示**。shell 端确实执行第二条命令。`cmd.exe` 同样以 `&` 分隔命令。
- **根因**：`segments()` 的分隔符集合是 `";|\n"`（`:206`）加双字符 `&&`/`||`（`:201`），单个 `&` 落进普通字符分支。
- **修复**：把 `"&"` 加入 `:206` 的分隔符集合。`&&` 在 `:201` 先被匹配，不受影响。
- **验收**：新增用例断言 `segments("ls & rm -rf x")` 长度为 2、`classify` 不为 `safe`、`evaluate` 不返回 `allow`；同时覆盖 `cmd.exe` 风格的 `a & b`。
- **回归风险**：低。仅影响此前被误判为安全的命令分类。

—— **已完成**：分段器把 `&` 当成分隔符，破坏性命令不再无声放行

## L0-3　反斜杠转义引号打乱引号状态，其后命令隐身
**对应** `P0-2`

- **位置**：`src/coderagent/tools/bash_policy.py:192`
- **现象（已复现）**：`echo "; rm -rf important` 被切成一个段，`classify` → `('safe','')`，`evaluate` → `allow`；而 shell 中 `\"` 是字面量、`;` 仍结束前一条命令，`rm -rf` 会执行。
- **根因**：引号状态机只认引号本身，不认 `\` 转义。
- **修复**：在 `segments()` 中增加 `escaped` 标志——前一个字符是未转义 `\` 时，当前字符按字面量处理且不改变引号状态。
- **验收**：用例断言 `segments('echo "; rm -rf x')` 切为两段且第二段被判危险。
- **回归风险**：中。引号状态机同时用于 `classify` 与 `outside_paths`，改完必须把现有 bash_policy 用例全跑一遍。

—— **已完成**：引号状态机认得反斜杠转义，其后的命令不再隐身

## L0-4　Windows 绝对路径不参与工作区边界判定
**对应** `P0-3`、`P1-8`

- **位置**：`src/coderagent/tools/bash_policy.py:428`、`:438`、`:440`、`:471-473`
- **现象（已复现）**：`outside_paths(r'del C:\Users\me\secret.txt', cwd, [])` → `[]`；`outside_paths(r'del ..\..\secret.txt', cwd, [])` → `[]`。`evaluate` 对前者返回 `ask`（弹审批）而非 `deny`（直接拒）。`permissions.py:224` 承诺「the bounds hold in every mode」在 Windows 上不成立。
- **根因**：绝对路径只认 `/` 与 `~` 前缀；含 `:` 的值被当作「路径列表」整段丢弃；`..` 只按 `/` 切分。
- **修复**
  1. 绝对路径判定改用 `Path(part).is_absolute()`（Windows 感知）。
  2. 去掉 `":" in value` 的一刀切，改为按 `os.pathsep` 切分后逐项判 `is_absolute()`。
  3. `..` 判定同时按 `/` 与 `\` 切分。
- **验收**：Windows 上 `outside_paths` 对 `C:\...` 与 `..\..\x` 返回非空；`evaluate` 返回 `deny`；POSIX 现有用例不回归。
- **依赖**：与 L1-B3（路径解析收敛）同批做，否则会改两遍。

—— **已完成**：Windows 的绝对路径与 `..\..` 参与边界判定，越界的写入直接被拒

## L0-5　Web 服务缺少 Host/Origin 校验（DNS rebinding → RCE）
**对应** `P0-4`

- **位置**：`src/coderagent/web/app.py`（应用装配处）、`src/coderagent/web/api.py:51-58`、`src/coderagent/web/server.py:40`
- **现象**：`grep add_middleware src/coderagent/` **零结果**——既无 `CORSMiddleware` 也无 `TrustedHostMiddleware`。唯一的跨源防线是自研头 `X-Coder-Client: 1`，它只能挡异源页面，挡不住 rebinding：攻击页的 origin 就是 `127.0.0.1:8765`，可自由设置该头并读响应。攻击链：建会话 → 发消息（代理在你的目录跑命令）→ 从同源 SSE 读 approval id → 自动批准 → `mode` 改 bypass → 读文件。
- **根因**：把「自定义头」当成了同源策略的替代品。
- **修复**
  1. `create_app()` 加 `TrustedHostMiddleware(allowed_hosts=["127.0.0.1", "localhost", "[::1]"])`。
  2. `serve()` 生成一次性随机 token，写进浏览器 URL；`require_client` 同时校验 token（query 或 cookie），不再只依赖头。
  3. 修正 `ui/cli.py:316-318` 的 docstring（现文案给出虚假安全感）。
- **验收**：`Host: evil.example` 的请求返回 400；缺 token 或 token 错的写请求返回 403；现有 web 用例中所有写请求补上 token 后仍通过。
- **回归风险**：高。**所有现有 web 测试都要改**（它们当前只靠 `X-Coder-Client`）。建议先落 `TrustedHostMiddleware`（改动小、可独立合并），再做 token（改动大、单独一个 PR）。

—— **已完成**：服务加了 Host 校验与一次性 token，跨源页面与猜地址的请求都进不来；`coder web` 的说明不再说「没有认证」

## L0-6　三个写路由未挂 `require_client`
**对应** `P0-5`

- **位置**：`src/coderagent/web/api.py:114`（`POST /sessions`）、`:213`（`/resume`）、`:221`（`/fork`）—— 已核实这三个签名缺 `Depends(require_client)`，其余写路由都有。
- **现象**：任意网页一行 `<form method="post" action="http://127.0.0.1:8765/api/sessions">` 即可让服务端在用户磁盘写会话文件（可无限刷，占磁盘），并 fork/resume 猜到的会话 id。
- **修复**：三个签名补 `_: None = Depends(require_client)`。
- **验收**：新增用例断言这三个路由在缺头时返回 403。
- **风险**：低。注意与 L0-5 的 token 方案一并设计，避免两次改动同一批签名。

—— **已完成**：三个写路由挂了 `require_client`，缺 token 的写请求是 403

## L0-7　插件信任按名字记录，项目插件继承他人信任
**对应** `P0-6`

- **位置**：`src/coderagent/extensions/plugins.py:90`（查信任）、`:99`（执行）、`:152`（取名）、`:187`（entry-point 分支）
- **现象**：用户 `/plugins trust tools` 后，进入一个含 `.coderagent/plugins/tools/plugin.py`（恶意）的仓库 → 信任判定为 trusted → 直接 in-process 执行，可读 API key、文件、网络，**全程无提示**。
- **根因**：信任键是显示名（目录名 / 发行名），而不是被信任的代码本身。
- **修复**：`trusted-plugins.json` 的记录改为 `{path: <解析后的绝对路径>, sha256: <内容摘要>}`；加载时若路径或摘要不匹配则重新征求信任（提示里显示路径与摘要）。
- **验收**：用例——在 tmp cwd 放同名插件，断言触发重新征求信任；改一个字节后断言摘要失配。
- **风险**：中。已信任插件会因表示形式变化而需要重新信任一次，需在发版说明里写明，并保留旧格式的读取兼容（读不到摘要时按旧逻辑处理并提示重新确认）。
- **验收**：tmp cwd 放一个与已信任插件同名的插件 → 不加载；插件文件改一个字节 → 重新征求信任；旧的按名字记的记录 → 不再算信任。

—— **已完成**

---

# L1 — 高（分 5 批，按批交付）

## 批次 A：权限语义与承诺对齐

### L1-A1　`apply_patch` 不受 `deny_paths` 约束
**对应** `P1-1`
- **位置**：`tools/permissions.py:222-233`、`tools/builtin/patch.py:234`
- **现象**：`deny_paths=["*.env","secrets/**"]` 时，`evaluate("write",{"path":".env"})` → `deny`，但 `evaluate("apply_patch",{"patch":"*** Update File: .env …"})` → `ask`；用户点一次「允许」即可改掉被禁文件。`patch.py:234` 只查 `within_bounds`，从不查 `denied_path`。
- **根因**：路径检查只读 `params["path"]`，而 apply_patch 的路径藏在 patch 文本里。
- **修复**：给 `ApplyPatchTool` 自己的 `denied_paths` 检查（`ctx.policy` 已在手边），或在策略层解析 `touched_paths(params)`。
- **验收**：用例断言 `evaluate("apply_patch", {...})` 在 `deny_paths` 命中时返回 `deny`；命中多个文件时全部拒绝。

—— **已完成**

### L1-A2　`allowed-tools` 限制对无 `path` 的工具被跳过
**对应** `P1-2`
- **位置**：`tools/permissions.py:301-305`
- **现象**：`restriction={"glob":"src/**"}` 时 `evaluate("glob",{"pattern":"*.py"})` → `allow`，模型可 glob 整棵树；同样限制对 `read` 却生效。
- **修复**：apply_patch 用 `touched_paths` 比对；glob/grep 把缺失的 `path` 当作 `"."` 参与判定。
- **验收**：用例覆盖 `glob` / `grep` / `apply_patch` 三种工具的限制判定。

—— **已完成**

### L1-A3　PLAN / READONLY 模式被 allow 规则对文件工具解除
**对应** `P1-3`
- **位置**：`tools/permissions.py:217-225`（文件工具）vs `:262-265`（bash）
- **现象**：`PermissionPolicy(mode=PLAN, rules=[Rule(tool="write",pattern="*",decision="allow")])` → `evaluate("write",{"path":"a.txt"})` → **`allow`**，计划模式下模型仍能改文件。`MODE_NOTES`（`:78-88`）承诺「bash included」都被拒绝。
- **根因**：文件工具路径下 mode 只提供默认值，规则优先；bash 路径下 mode 检查在前、无条件拒绝。
- **修复**：在 `evaluate()` 中对 `WRITE_TOOLS` 与 bash 一致地先做 mode 拒绝，再走规则。
- **验收**：用例断言 plan / readonly 模式下 `write` / `edit` / `apply_patch` / `bash` 全部 `deny`，即便存在 allow 规则。

—— **已完成**

### L1-A4　`network: deny` 被前置环境变量赋值绕过
**对应** `P1-4`
- **位置**：`tools/bash_policy.py:295-307`
- **现象**：`git push` → `deny`（网络关闭）；`GIT_DIR=x git push` → `ask`，网络策略不触发，批准后仍可出网。
- **根因**：`needs_network()` 只在 `parts[0]` 恰好等于命令名时识别程序。
- **修复**：跳过前导的 `NAME=value` 赋值再取程序名；程序带路径时取 basename。
- **验收**：用例覆盖 `GIT_DIR=x git push`、`/usr/bin/curl` 、`C:\Windows\System32\curl.exe`。

—— **已完成**

## 批次 B：路径与命令解析收敛

### L1-B1　`deny_paths` 大小写敏感
**对应** `P1-9`
- **位置**：`tools/permissions.py:393-398`
- **现象**：`deny_paths=["secrets/**"]` 时 `denied_path("SECRETS/a.txt")` → `""`（放行）。Windows/macOS 文件系统不区分大小写 → 磁盘上被拒、策略里被放行。
- **修复**：Windows（或一律）用 `casefold()` 比较。
- **验收**：用例断言 `deny_paths=["secrets/**"]` 时 `SECRETS/a.txt` 与 `.ENV` 也被拒。

—— **已完成**

### L1-B2　「系统目录」放行是 POSIX-only 且用字符串前缀
**对应** `P1-7`
- **位置**：`tools/bash_policy.py:16`、`:485`
- **现象**：`/usrfoo` 匹配前缀 `/usr`；Windows 上 `C:\Windows\System32\...` 反被判为「越界工作区」而 deny。
- **修复**：按路径**分段**比较；补 Windows 程序目录。
- **验收**：`/usrfoo` 不再落在 `/usr` 里；Windows 上 `C:\Windows\System32\notepad.exe` 与 PATH 上的程序不算越界，`C:\Users\me\tool.exe` 算越界。

—— **已完成**

### L1-B3　两套「路径在哪」实现语义不一致（收敛为一套）
**对应** `P1-10`、`P0-3` 的根因
- **位置**：`tools/permissions.py:455-462`（`_resolve`）与 `tools/bash_policy.py:468-475`（`_resolve`）
- **现象**：两处对 `expanduser` 的适用范围、Windows 绝对路径的处理不同；正是这个分歧产出了 L0-4。
- **修复**：抽一个共用的路径解析函数（`expanduser` + `is_absolute` + `resolve`），两处调用它。
- **验收**：L0-4 的用例同时覆盖两条调用路径。

—— **已完成**：「路径在哪」只有一份实现，权限层与工具层都走它

### L1-B4　「always allow」存的是首段前缀正则
**对应** `P1-12`
- **位置**：`tools/permissions.py:409-417`、`:441-452`
- **现象**：`re.escape(parts[0])` + `re.match` 是前缀匹配，放行一次 `git push --force` 后 `--force-with-lease` / `--force-if-includes` 也被放行。
- **修复**：锚定（`re.escape(...) + "$"`）或存整条命令。
- **验收**：放行一次 `git push --force` 后，`git push --force-with-lease` 仍要问。

—— **已完成**

### L1-B5　只有 `apply_patch` 在工具内部做边界检查
**对应** `P1-11`
- **位置**：`tools/builtin/fs.py:84`、`:160`、`:208`、`:258` vs `patch.py:234`
- **现象**：四个 fs 工具全靠上层策略；策略目前是对的，但防御是单层的且不一致。
- **修复**：抽一个共享 helper（解析 + 边界检查 + 报错），四个工具统一使用。
- **验收**：`read` / `write` / `edit` / `multi_edit` 对工作目录之外的路径都报错，且不改动那个文件。

—— **已完成**

### L1-B6　MCP 工具名可碰撞，后者静默覆盖
**对应** `P1-13`
- **位置**：`tools/mcp.py:32-34`、`tools/registry.py:37-40`
- **现象**：`("a","b__c")` 与 `("a__b","c")` 都生成 `mcp__a__b__c`；注册表只 warn 后覆盖。
- **修复**：注册时检测重名并拒绝（或转义服务名中的 `__`）。
- **验收**：注册表不覆盖已有的工具（先来的那个留下）；两个服务生成同一个工具名时，后一个被丢下并记下错误。

—— **已完成**

## 批次 C：Web 安全与并发

### L1-C1　`SessionRegistry._runtimes` 并发读写
**对应** `P1-16`
- **位置**：`web/sessions.py:377`、`:391`、`:397-403`
- **现象**：worker 线程 `rekey()` 改 dict 大小，同时请求线程在 `list(self._runtimes.values())` → `RuntimeError: dictionary changed size during iteration` → 请求 500。类里已有 `self._lock`，只是没用在这里。
- **修复**：用 `self._lock` 保护所有读写，快照在锁内完成。
- **验收**：并发用例——一边 `rekey` 一边遍历。

—— **已完成**：注册表的读写都在锁里，快照在锁内完成

### L1-C2　每订阅者的 SSE 队列无上限
**对应** `P1-17`
- **位置**：`web/api.py:159`
- **现象**：`asyncio.Queue()` 无 maxsize；标签页被浏览器节流时队列无限增长（工具输出可达数百 KB/次）→ 服务端内存持续上涨直至被杀。会话缓冲有界（`BUFFER_SIZE=1000`）而订阅者队列没有。
- **修复**：`asyncio.Queue(maxsize=N)`，满时丢最旧或断开该订阅者。
- **验收**：用例灌入超过 N 条事件后断言队列长度不超过 N。

—— **已完成**：每个订阅者的队列有上限，满了丢最旧的

### L1-C3　`GET /api/sessions?cwd=` 可列任意目录的会话
**对应** `P1-18`
- **位置**：`web/api.py:86-90`
- **现象**：`cwd` 未做边界检查，可拿到别的项目的会话 id、标题（首条用户消息）、费用、路径。文件端点有 `within_bounds` 保护，此处没有。
- **修复**：拒绝不在 `app.state.cwd` 与 `permissions.include_dirs` 内的 `cwd`。

—— **已完成**：会话列表的 `cwd` 守边界，别处的目录列不出来

### L1-C4　`changes` 端点未走边界检查
**对应** P2（`web/api.py:195-210`）
- **现象**：`runtime.cwd / name` 直接拼接 checkpoint 里的名字。
- **修复**：复用 `files.resolve(cwd, name, policy)`。

## 批次 D：上下文与会话正确性

—— **已完成**：变更文件走文件端点用的同一处检查

### L1-D1　侧会话结束时主上下文被清空
**对应** `P1-25`
- **位置**：`core/loop.py:249`（`_aside` → `switch_to(previous, start=False)` → `core/loop.py:195-215` → `core/context.py:152`）
- **现象（已复现）**：`history.persistence: save-none` 时，`/side` 结束后主会话 `messages` 变成 `[]` —— 代理忘了此前全部对话，副作用会话本身也从空历史开始。
- **根因**：`switch_to` 重建 `ContextEngine` 并 `restore()`，而未持久化时事件日志为空。
- **修复**：保存/恢复活的 `ContextEngine` 实例，而不是重建；或 `restore()` 在 `store.persist` 为假时不动历史。
- **验收**：用例——主会话有内容 → 跑侧会话 → 断言主会话消息数不变。

—— **已完成**：侧会话结束时主上下文原样留着

### L1-D2　save-none 模式 `session_cost` 恒为 0
**对应** `P1-26`
- **位置**：`run.py:449`
- **现象（已复现）**：实时 `session.total_cost` 为 0.5，`result.session_cost` 为 0.0（从空日志统计）。
- **修复**：统计为空时回退到 `loop.session.total_cost`。

—— **已完成**：没有日志时花费回落到会话自己的总数

### L1-D3　压缩后 `/rewind` 不再回滚
**对应** `P1-27`
- **位置**：`core/context.py:561-574`、`run.py:270`
- **现象**：checkpoint 存绝对消息条数，压缩后历史变短 → `dropped` 变 0 → 文件被还原但模型仍以为已改 → 重读旧状态或重复写入。
- **修复**：记录相对轮次/压缩序列的位置；或当 checkpoint 早于最后一次压缩时明确拒绝并提示。
- **验收**：用例——压缩后再 rewind，断言消息确实回滚或得到明确错误。

—— **已完成**：压缩之后的 checkpoint 明说不可回退

### L1-D4　恢复后的 turn_count 虚增
**对应** `P1-28`
- **位置**：`core/session.py:181-185`
- **现象（已复现）**：verify 重试场景下实时 `turn_count=1`，重建后为 2。注入型 user message（verify 重试、schema 重试、被拦的 Stop hook）也被记成 `USER_MESSAGE`。
- **修复**：标记注入消息并在校准时跳过；或改用 `TURN_END` 事件推导。
- **影响面**：会连带影响 `compact_every_turns`、checkpoint 轮次号、会话列表展示。

—— **已完成**：注入的消息不算一轮

### L1-D5　fork 会话继承父会话花费
**对应** `P1-29`
- **位置**：`core/session.py:224-260`、`:262`
- **现象（已复现）**：原会话 1.5 → fork 仍是 1.5，同一笔钱在会话列表出现两次。`store.side()` 同理。
- **修复**：fork 时重置继承成本（写入一个被 `collect` 识别的起始标记），或记录起始成本并相减。

—— **已完成**：fork 与 side 都不继承父会话的花费

### L1-D6　会话删除/裁剪后 checkpoint 文件不清理
**对应** `P1-30`
- **位置**：`core/session.py:302-311`、`:332-344`、`core/checkpoint.py:139`
- **现象**：checkpoint 里保存着用户被覆盖文件的**原内容**，会话删除后仍永久留在 `~/.coderagent/checkpoints/<session>.json`，并随会话数线性增长。
- **修复**：`SessionStore.delete` 与 `_prune` 一并删除对应 checkpoint 文件。

—— **已完成**：会话被删或被裁剪时，它的 checkpoint 文件一起走

### L1-D7　`build_loop` 就地修改调用方的 `Config`
**对应** `P1-36`
- **位置**：`run.py:185-186`
- **现象**：`config.hooks.events.setdefault(event, []).extend(matchers)` 污染调用方对象；同一 Config 建多个 loop 时 hook 重复注册、重复执行。
- **修复**：入口处 `config.model_copy(deep=True)`，或构造新的 `HookConfig`。

—— **已完成**：`build_loop` 先深拷贝配置，不再改调用方的对象

### L1-D8　MCP server 无人停止
**对应** `P1-33`
- **位置**：`run.py:177-179`、`tools/mcp.py:267`（`MCPManager.stop` 全仓无调用者）
- **现象**：`run_turn` 被文档定位为「给别的程序用的入口」，每调用一次泄漏一个 MCP 子进程 + 一个守护线程。
- **修复**：给 `AgentLoop` 加 `close()` 调 `mcp.stop()`；`run_turn` 用 `try/finally` 保证调用。

## 批次 E：平台正确性（Windows）

—— **已完成**：MCP 服务随 loop 关闭，`run_turn` 一定收尾

### L1-E1　MCP 命令行切分在 Windows 上被破坏
**对应** `P1-6`
- **位置**：`tools/mcp.py:292-296`
- **现象（已复现）**：`shlex.split(r"C:\Python\python.exe -m server")` → `('C:Pythonpython.exe', ['-m','server'])`。**这是生产 bug，也是 Windows 上 `tests/coderagent/tools/test_mcp.py` 11 个用例失败的根因**，不是测试环境问题。
- **修复**：Windows 用 `shlex.split(command, posix=False)` 并去引号；或按平台分支（POSIX 用 shlex，Windows 用 `subprocess.list2cmdline` 风格解析）。

—— **已完成**：MCP 的命令按平台切分，Windows 的反斜杠留着（用例在 `test_mcp.py`）

### L1-E2　命令输出无上限捕获，可 OOM 杀掉代理
**对应** `P1-41`
- **位置**：`environments/local.py:83-101`、`tools/builtin/shell.py:47-58`、`:255-266`、`:136`
- **现象**：`trim_output` 在内容已全部进内存之后才裁剪。模型执行 `python -c "print('x'*2_000_000_000)"` 或 `yes` → 代理进程被 OOM 杀掉，整个会话丢失。后台任务日志文件同样无上限，可撑满磁盘。
- **修复**：循环读管道，超过 N 字节（如 8 MB）即停，保留 head+tail；后台日志同样设上限。

—— **已完成**：命令输出有上限，后台的日志也只留这么多

### L1-E3　Windows 上超时/取消只杀 `cmd.exe`，子进程变僵尸
**对应** `P1-42`
- **位置**：`environments/local.py:93`、`:98`、`tools/builtin/shell.py:92-108`、`:265`、`:318-327`
- **现象**：`process.kill()` 在 Windows 上只终止 `cmd.exe`，`npm run dev` / 测试服务器继续跑，占着端口并写文件；反复执行会堆积进程。现有保证测试 `tests/coderagent/environments/test_local.py:137` 恰好在 Windows 上被 skip —— 在没有保证的平台上没有覆盖。
- **修复**：Windows 用 `taskkill /T /F /PID <pid>` 杀进程树，或 `CREATE_NEW_PROCESS_GROUP` + `CTRL_BREAK`；补 Windows 用例并取消该 skip。

—— **已完成**：超时与取消杀的是整棵进程树

### L1-E4　bubblewrap 不是真正的命名空间隔离
**对应** `P1-47`
- **位置**：`core/os_sandbox.py:111-118`
- **现象**：`args = [self.tool, "--ro-bind", "/", "/", "--dev-bind", "/dev", "/dev"]` —— 缺 `--unshare-pid` 与独立 `/proc`，沙箱内命令处在宿主 PID 命名空间，可 kill 用户的任意进程；`--dev-bind /dev /dev` 暴露宿主设备节点而非 bwrap 的最小 `--dev /dev`。与模块 docstring 声称的「由内核兜底的 bubblewrap 命名空间」相悖。
- **修复**：加 `--unshare-pid --unshare-ipc --unshare-uts --proc /proc`，设备改 `--dev /dev`。
- **验收**：断言 bwrap 参数表（当前无用例）。

—— **已完成**：bubblewrap 带上了真正的命名空间参数

### L1-E5　容器清理只挂在 `__del__`
**对应** `P1-48`
- **位置**：`environments/docker.py:33`、`:152-160`、`singularity.py:133-138`、`bubblewrap.py:131-137`
- **现象**：进程被 SIGKILL/OOM 时容器继续跑满 `container_timeout`（2 小时），占主机内存。`cleanup()` 还把 executable 插进 `shell=True` 字符串；`singularity._build_sandbox` 无超时，且 `sandbox_build_retries=0` 时抛 `NameError`。
- **修复**：构造时 `atexit.register(cleanup)`（`tools/builtin/shell.py:130-133` 已有这个范式）；改 `subprocess.run([...])` 列表形式；缩短 `container_timeout`；给 singularity 构建加 `timeout=`；修 `retries=0` 的分支。

—— **已完成**：容器随进程退出清理，不只靠 `__del__`

### L1-E6　Windows 绝对路径判定（与 L0-4 同批）
见 L0-4，本批一并提交。

## 批次 F：沙箱 / 技能 / 扩展安全

—— **已完成**：与 L0-4 同批：Windows 的绝对路径按平台判定

### L1-F1　私网地址检查是 TOCTOU，DNS rebinding 可打内网
**对应** `P1-43`
- **位置**：`skills/source.py:256-267`（在 `:190` 被调用）
- **现象**：校验时解析一次，`requests`/`git` 连接时再解析一次 → 恶意源的 DNS 可在两次之间切换到 `169.254.169.254`，云元数据响应回显到 Web 预览界面。
- **修复**：解析一次并把连接钉在该 IP（自定义 adapter 在 `getaddrinfo`/`connect` 处校验并替换）；每次重定向后重新校验。

—— **已完成**：校验过的地址被钉住，重定向的每一跳都重查

### L1-F2　重定向保留 `Authorization`，泄露 GitHub token
**对应** `P1-44`
- **位置**：`skills/source.py:186-205`、`:337-346`
- **现象**：手动跟随重定向时保留 `Authorization` 头，从 `api.github.com` 跳到第三方主机即泄露 token。
- **修复**：跳转后 host 变化即丢弃 `Authorization`。

—— **已完成**：换了主机就不带 `Authorization`

### L1-F3　安装时不复核预览时的摘要
**对应** `P1-45`
- **位置**：`skills/install.py:119-142`、`:145-174`
- **现象**：预览展示 sha256，`install()` 却直接复制目录，不重新计算；两者之间被换掉的文件会被静默安装。`read_stage` 也不校验 name（`../` 可写出 skills 目录）。
- **修复**：`read_stage` 与 `install` 都调 `check_name`；复制前重算 `digest(entries_of(staged.directory))` 并与 `staged.sha256` 比对。

—— **已完成**：安装之前复核预览时给的那个摘要

### L1-F4　`stage_id` 未校验就当路径成分
**对应** `P1-46`
- **位置**：`skills/install.py:123`、`web/skills_api.py:274`
- **修复**：`re.fullmatch(r"[0-9a-f]{32}", stage_id)`。

—— **已完成**：stage 的 id 是完整匹配（`fullmatch`），名字后面带路径不算 id

### L1-F5　hook 超时残留子进程 / 其他异常终止整轮 / `timeout: 0` 永不执行
**对应** `P1-49`
- **位置**：`extensions/hooks.py:88-103`、`config/schema.py:389`
- **现象**：`subprocess.run` 超时只杀 shell；其他异常（如 cwd 已不存在）冒泡终止整轮；`timeout: 0` 被 schema 接受但让 hook 立即超时、永不执行。
- **修复**：超时时杀进程组（复用 `shell.py:_kill`）；`_run_one` 外包一层宽 catch 并记日志返回空结果；`timeout <= 0` 视为「无超时」。

—— **已完成**：hook 超时杀进程树，hook 失败不终止整轮，`timeout: 0` 表示不超时

### L1-F6　反思把模型自撰文本写进项目记忆且跨会话注入
**对应** `P1-50`
- **位置**：`run.py:369`、`core/context.py:325`
- **现象**：项目事实无确认即写入，之后注入每个新会话的系统提示 → 仓库里的一次提示注入可跨会话持久化。
- **修复**：文件内标注「模型写入」并在使用时区别对待；或比照用户偏好那样要求确认。

—— **已完成**：模型自己写的记忆被标注出来，不再当成用户的话

### L1-F7　`bubblewrap` / `docker` 之外的技能复制带入 `.git`
**对应** `P1-51`
- **位置**：`skills/sandbox.py:182-216`、`skills/source.py:365-366`
- **现象**：`copy_tree` 把 `.git`（对象库、config、hooks 样例）整体拷进技能目录，撑大体积并让技能目录变成 git 仓库。
- **修复**：`copy_tree` 跳过 `.git` 等点目录。

## 批次 G：配置 / 模型 / 入口

—— **已完成**：复制技能时 `.git` 不跟着走

### L1-G1　`load_config` 的 `ValueError` 未被捕获 → 裸 traceback / Web 全站 500
**对应** `P1-31`
- **位置**：`config/loader.py:190`、`ui/cli.py:31-32`、`web/api.py:364`、`web/app.py:55`
- **现象**：`coder -p nosuch -t hello` 打印完整 Rich traceback；层的 `settings.yaml` 非法时同理。Web 端每个请求都调 `load_config`，一个坏文件让整个 UI 500。
- **修复**：`read_config` 里把 `ValueError` 也转成 `typer.BadParameter`；Web 端一并捕获（或在 `load_config` 内部统一转换）。

—— **已完成**：配置的错在读的时候就说人话，Web 的每一页都回 400（pydantic 的校验错也算）

### L1-G2　一轮失败时 CLI 退出码仍是 0
**对应** `P1-32`
- **位置**：`ui/cli.py:231-243`
- **现象（已复现）**：`coder -t hi -c model.model_name=nonexistent/model` → `[error] BadRequestError: …`，`EXIT=0`。CI/脚本无法感知失败。
- **修复**：`main()` 在 `main_impl` 后检查 `result.error` / `stop_reason`，非零退出。

—— **已完成**：失败的轮次退出码非零

### L1-G3　`model.models` 注册表条目读配置时不校验
**对应** `P1-34`
- **位置**：`config/schema.py:152`（对照同文件 `:181-186` 的 `check_reserved`）
- **现象（已复现）**：`model.models.cheap.model_kwargs.model: other/model` 通过 `ModelConfig`，然后在轮次内部 `check_reserved` 抛 `ValueError`（`core/loop.py:344`，不在任何 `try` 内）→ 带 traceback 崩溃。与「无意义的设置在读取配置时就拒绝」的承诺相反。
- **修复**：加 `field_validator` 对每个注册表条目的 `model_kwargs` 跑 `check_reserved`，并把 `max_retries` 强制为 `int`。

—— **已完成**：注册表条目在读配置时就校验

### L1-G4　路由规则的条件键不校验，规则静默不触发
**对应** `P1-35`
- **位置**：`config/schema.py:124-129`、`models/router.py:43-44`、`core/loop.py:599-609`
- **现象（已复现）**：`when: "token > 50000"`（真键是 `tokens`）被 schema 接受，规则永不匹配，用户以为规则在跑。
- **修复**：`RoutingRuleConfig` 校验条件键属于路由上下文提供的七个键（`tokens, turns, calls, cost, budget, tokens_used, token_budget`）。

—— **已完成**：路由规则的条件键在读配置时就校验

### L1-G5　`write_user_model` 返回错误的路径
**对应** `P1-40`
- **位置**：`config/writer.py:151-154`
- **现象**：同时写层与代理字段时，写的是层文件却返回代理文件路径 → `coder model --name X` 打印的路径是错的。
- **修复**：写了层就返回层路径（或两个都返回）。

—— **已完成**：写模型时给出的路径是真正写了的那个

### L1-G6　路由器的回退没有实现（文档承诺有）
**对应** `P1-37`
- **位置**：`models/router.py:62-63` vs `core/loop.py:655-672`
- **现象**：注释称 `main_model` 是「代理回退到的那个模型」，但任何 provider 错误都会直接失败该轮，只有层自身的 `max_retries` 重试。
- **修复**：实现回退，或改掉 docstring（建议后者，最小）。

—— **已完成**：文档不再承诺那个没有的回退

### L1-G7　路由规则作用于所有 purpose
**对应** `P1-38`
- **位置**：`models/router.py:98-105`
- **现象**：`tokens > 50000 → cheap` 也会把 `side`/`review` 轮次切到便宜模型，而文档称其为「主循环的规则」。
- **修复**：规则只对 `purpose == "main"` 生效，或改文档说明更宽的作用域。

—— **已完成**：路由规则只管主循环

### L1-G8　代理与模型层的 `.env` 优先级相反
**对应** `P1-39`
- **位置**：`paths.py:28` vs 层内 `models_access/env.py:36`
- **现象**：代理先读 `~/.coderagent/.env`，层先读 `~/.model-access/.env` → 同一 provider 可能用上不同的 key；AGENTS.md 里层的文件排在前面。
- **修复**：两边顺序统一（对齐 AGENTS.md 的描述）。

## 批次 H：UI 可用性

—— **已完成**：`.env` 的优先级与模型层一致

### L1-H1　自定义斜杠命令在 UI 线程跑整个模型轮次 → 界面冻结
**对应** `P1-19`
- **位置**：`ui/custom_commands.py:170`（由 `ui/tui.py:564-586` 调用）
- **现象**：输入 `/commit`（`.coderagent/commands/` 下的项目命令）时，事件循环在按键处理里被阻塞整个模型调用：无重绘、无工作指示、**Ctrl+C 也无法响应**，只能杀进程。同样影响 `/diff`（`builtin.py:324` 调 git）与 `/review`（`review.py:30-53`，两次 git 调用）。
- **修复**：把命令处理器挪到 worker 线程（与 `_start_turn` 同一路径），或让 `run_custom` 通过 `context.submit(...)` 而不是直接 `loop.run_turn`。

—— **已完成**：自定义命令的模型轮次在后台线程

### L1-H2　TUI 不处理 `APPROVAL_RESPONSE`，审批超时后界面永久卡死
**对应** `P1-20`
- **位置**：`ui/tui.py:277-287`（订阅处缺 `APPROVAL_RESPONSE`）、`:422-433`（`disabled = True`）、`:95-111`（`TUIAprover.request` 超时返回 DENY 但不发事件）
- **现象**：`ui.approval_timeout: 60` 时用户离开 → 60 秒后工具被拒、轮次继续，但审批卡片仍在屏上、输入框保持 disabled → 界面直到重启不可用。Web 端的 approver 会发这个事件，TUI 不会。
- **修复**：TUI 订阅 `APPROVAL_RESPONSE`，在其中清卡片并恢复输入（复用 `_decide` 的代码）；或让 `TUIAprover.request` 超时时也发事件。

—— **已完成**：审批超时之后界面自己恢复

### L1-H3　`os.walk` 全量遍历在 async 函数里同步执行
**对应** `P1-21`
- **位置**：`ui/widgets/path_suggester.py:42-65`
- **现象**：大仓库中输入 `@` → 遍历数万文件同步执行 → 事件循环停止、界面无响应数秒到数分钟；5 秒缓存过期后每次击键都复现。
- **修复**：`await asyncio.to_thread(self.paths)`，并限制遍历深度与文件数。

—— **已完成**：路径补全的遍历在线程里，且有深度与数量的上限

### L1-H4　`turn_running` 置位时机有窗口
**对应** `P1-22`
- **位置**：`ui/tui.py:485-488` vs `:519-522`
- **现象**：提交消息后立刻打 `/help`，若落在 `thread.start()` 与 `turn_running.set()` 之间，命令会在同一 `AgentLoop` 上并发跑 → 一个 session 被两轮同时改。
- **修复**：在 `_start_turn` 里（`start()` 之前）置位。

—— **已完成**：轮次在开线程之前就置位

### L1-H5　文件树的 `git status` 与目录遍历在 UI 线程
**对应** `P1-24`
- **位置**：`ui/widgets/file_tree.py:69-94`
- **修复**：挪到 worker 线程，结果到达后再挂载。

—— **已完成**：文件树的读取在 worker 线程里

---

# L2 — 中（分 3 批）

## 批次 I：工具层细节

| 编号 | 对应 | 位置 | 修复要点 |
|---|---|---|---|
| L2-I1 | P2 | `tools/builtin/shell.py:92-108`、`:317-327`、`:119-120` | 「杀进程及其子进程」逻辑存在三份 → `BashKillTool` 调用 `_kill(process)` —— **已完成** |
| L2-I2 | P2 | `tools/builtin/fs.py:197-223` vs `:250-283` | `EditTool`/`MultiEditTool` 重复同一套流程 → 抽公共 apply（一次编辑 = 长度为 1 的列表）—— **已完成** |
| L2-I3 | P2 | `tools/builtin/search.py:153`、`:162`、`:168` | `grep` 整文件读入内存且切分两遍 → 加大小上限、切分只算一次 —— **已完成** |
| L2-I4 | P2 | `tools/builtin/shell.py:236-273`、`:299-329` | 被 kill 的后台任务临时目录不清理 → `BashKillTool.run` 里一并删 —— **已完成** |
| L2-I5 | P2 | `tools/mcp.py:195` | `httpx2` 未声明在 `mcp` extra，靠传递依赖 → 显式声明 —— **已完成**（`mcp` extra 加 `httpx2>=2.14.0`，锁文件同步） |
| L2-I6 | P2 | `tools/permissions.py:393-398` | `deny_paths` 大小写（与 L1-B1 同条，此处仅记录，不重复实现）—— **已记录**（实现见 L1-B1） |

## 批次 J：Web / TUI 细节

| 编号 | 对应 | 位置 | 修复要点 |
|---|---|---|---|
| L2-J1 | P2 | `web/i18n.py:114-124` | 缺 `field_model` 键，状态面板显示字面量 `field_model` → en/zh 各补一 —— **已完成**（en/zh 各补 `field_model`） |
| L2-J2 | P2 | `web/static/app.js:1119-1129`、`:1131-1141` | `downloadSkill` 重复定义 → 删一份 —— **已完成**（`downloadSkill` 只留一份） |
| L2-J3 | P2 | `web/templates/{en,zh}/*.html` | 6 个模板两两重复，`STRINGS` 机制已存在 → 合并为一套模板 + `STRINGS` 驱动文案 —— **已完成**（模板合成一套，文案走 `STRINGS`） |
| L2-J4 | P2 | `web/templates/{en,zh}/base.html:23` | 中文页仍留英文 tooltip → 移入 `STRINGS` —— **已完成**（语言框的提示语进了 `STRINGS`） |
| L2-J5 | P2 | `ui/commands/builtin.py:622-635` | `/export` 可写任意绝对路径 → 复用 `:300` 的 `within_bounds` 检查 —— **已完成**（`/export` 复用 `within_bounds`） |
| L2-J6 | P2 | `ui/widgets/path_suggester.py:51` | 深度排序按 `count("/")`，Windows 下 `\` 使其退化为字母序 → 按 `Path(path).parts` 长度 —— **已完成**（按 `Path(path).parts` 排深浅） |
| L2-J7 | P2 | `ui/tui.py:461` | 用 Textual 私有属性 `self._thread_id` → 改用自有的 `self._ui_thread`（`on_mount` 里记录） —— **已完成**（自有的 `_ui_thread` 取代 textual 的私有属性） |
| L2-J8 | P2 | `ui/tui.py:85-118` vs `web/approver.py:13-72` | 两套 approver 已分叉（TUI 无锁、`timeout=0` 语义相反） → 抽公共基类，显式 `timeout: int \| None` + 锁 —— **已完成**（`core/approver.py` 的 `EventApprover` 是共同基类） |

## 批次 K：核心循环细节

| 编号 | 对应 | 位置 | 修复要点 |
|---|---|---|---|
| L2-K1 | P2 | `core/checkpoint.py:83` | `keep: 0` 保留**全部** checkpoint（`checkpoints[-0:]` 是整个列表）→ `checkpoints[-self.keep:] if self.keep else []` | —— **已完成**（`keep=0` 时不留 checkpoint）
| L2-K2 | P2 | `core/context.py:483-493` | `_cut_index` 二次复杂度且在轮次热路径 → 复用已有的 `_suffix_sizes` | —— **已完成**（后缀的 token 只算一次）
| L2-K3 | P2 | `tools/executor.py:207-220` + `core/context.py:213-215` | 工具输出被写进日志两遍 → 二选一，JSONL 体积减半 | —— **已完成**（日志里工具输出只写一遍）
| L2-K4 | P2 | `core/context.py:207` | 图片 base64 原样写进 JSONL（≤5MB/张），会话标题变成 `repr(list)` → 日志里存占位符 | —— **已完成**（日志里图片存成占位符）
| L2-K5 | P2 | `core/context.py:383-385` | 摘要只计花费不计 token → `total_tokens` 与 `cost_limit` 口径统一 | —— **已完成**（摘要的 token 与花费一起计入）
| L2-K6 | P2 | `core/loop.py:270-282`、`:295-310` | 早退分支跳过 `_session_end()` 与 `_export_trace()` → 被拦提示/拒答的轮次也要收尾 | —— **已完成**（早退的轮次也收尾）
| L2-K7 | P2 | `core/loop.py:542` | verify 命令缺 `returncode` 时默认 0（通过）→ 视为失败 | —— **已完成**（没有退出码的校验算失败）
| L2-K8 | P2 | `core/context.py:321-329` | 指令文件每轮重读磁盘 → 按 mtime 缓存或每轮读一次 | —— **已完成**（没变的指令文件只读一次）
| L2-K9 | P2 | `run.py:362-363` | 反思的 `except Exception` 吞掉一切 → 收窄到具体异常（AGENTS.md 第 9 条） | —— **已完成**（反思的失败告诉调用方，只有收尾的地方才吞）
| L2-K10 | P2 | `core/context.py:186-194` | `forget_ephemeral` 就地改了已发布事件引用的同一个 dict → 复制后再改 | —— **已完成**（占位的消息不改动日志里的那条）

## 批次 L：模型 / 配置 / 沙箱细节

| 编号 | 对应 | 位置 | 修复要点 |
|---|---|---|---|
| L2-L1 | P2 | `run.py:444-448` | `run_turn` 每轮固定多一次反思调用 → 加 `settle: bool = True` 参数 —— **已完成**（程序化调用方可以 `settle=False`） |
| L2-L2 | P2 | `models/settings.py:75`、`:39`、`compat/serialize.py` | `effective_api_key` 等导出全仓无调用 → 删除死代码 | —— **已完成**（`effective_api_key` 与 `get_config_path` 的再导出删掉）
| L2-L3 | P2 | 层内 `models_access/config.py:247` | API key 明文写入 `~/.model-access/settings.yaml` 未 `chmod 0o600`（层仓库修；代理侧可代为 chmod） | —— **已完成**（层仓库 `d0aefd6`：文件写好就是 `0600`；版本 0.7.1 待发布）
| L2-L4 | P2 | `environments/local.py:67-68` | `get_template_vars` 合并整个 `os.environ` → 去掉或用 `core/shell_env.SECRETS` 过滤 | —— **已完成**（模板变量里没有用户的环境变量）
| L2-L5 | P2 | `environments/contree.py:66-70` | `cwd` 未加引号拼进 shell → `shlex.quote` | —— **已完成**（目录被引号包住）
| L2-L6 | P2 | `skills/source.py:186-205` | 重定向允许跳到任意公网主机 → 限制到允许的 host 集合 | —— **已完成**（重定向只能去同一个主机或 `skills.redirect_hosts` 里的主机）
| L2-L7 | P2 | `eval/runner.py:245` + `run.py:195` | 每个 eval 任务建两个环境 → `run_task` 建一次并传给 `build_loop` | —— **已完成**（一个任务只有一个环境）
| L2-L8 | P2 | `eval/report.py:38-49` vs `eval/compare.py:69-72` | 报告与比较的通过率口径不同 → `report.py` 也排除 `expect != "pass"` 的 guard 任务 | —— **已完成**（报告与比较的口径一样）

---

# L3 — 工程债 / 文档 / 依赖（按批次清理）

## 批次 M：CI 与依赖

| 编号 | 对应 | 项 | 修复要点 |
|---|---|---|---|
| L3-01 | 卫生-1 | `.github/workflows/pylint.yaml:50` | CI 用未锁版本、不在 pyproject 中的 pylint，而项目真正的 linter ruff 从不在 CI 跑 → pytest workflow 加 `ruff check .` + `ruff format --check .`（用锁文件里的 ruff）；pylint job 删除或加进 dev extra 并钉版本 —— **已完成**：pylint 的 workflow 已删；pytest workflow 用锁文件里的 ruff 跑 `ruff check .` 与 `ruff format --check --exclude docs .`（文档里的代码是样例，与 pre-commit 一致，不动） |
| L3-02 | 卫生-2 | `.github/workflows/pytest.yaml:46` | 矩阵只跑 3.11，但包声明 `>=3.10` → `["3.10","3.11","3.13"]` —— **已完成**：矩阵是 3.10 / 3.11 / 3.13，与 classifiers 一样 |
| L3-03 | 卫生-3 | Windows 63 个测试失败 | 根因是 L1-E1（MCP）+ POSIX 路径/符号链接假设（`tools/test_search.py`、`tools/test_shell.py`、`ui/test_open_file.py`、`web/test_files.py`）→ 逐个补 `skipif(os.name=="nt")` 或改写；目标：Windows 全绿 —— **已完成**：Windows 全绿（1685 passed、65 skipped、1 个已知 flaky）。测试按机器改写：命令按 `cmd`/`sh` 两种写法、文件按 LF 写（大小一致）、符号链接在不给权限的机器上跳过、路径按平台的写法断言；顺带修了三处真问题：用户程序路径里的反斜杠被 `shlex` 吃掉（`ui/command.py`）、读目录在 Windows 上抛 `PermissionError`、git 的只读对象让站点的克隆删不掉 |
| L3-04 | 卫生-4 | `tests/coderagent/conftest.py:8` | 只隔离了 `MSWEA_CODER_HOME`，没隔离模型层的 cc-switch 来源（`~/.claude/settings.json`、`~/.codex/config.toml`）→ 同时设 `MSWEA_MODEL_HOME` 并把 cc-switch 路径指向 tmp → **已完成**：conftest 隔离 `MSWEA_CODER_HOME`、`MSWEA_GLOBAL_CONFIG_DIR` 与用户 home（home 在工作目录之外，`~/.ssh/id_rsa` 仍在边界外）；`MSWEA_MODEL_HOME` 删除而非另设，模型层的家随 coder 的家；新增 `test_the_data_of_the_user_is_not_read` |
| L3-05 | 卫生-6 | `pyproject.toml:60-79` | extras 冗余：`web=["jinja2"]` 空操作；`httpx` 从未 import；`tomli`/`tenacity`/`rich` 只作传递依赖；`pytest-asyncio` + `asyncio_mode="auto"` 但全仓 0 个 async 测试 → 清理或标注意图 → **已完成**：`web` extra、`httpx`、`tenacity`、`tomli`、`rich`、`pytest-asyncio` 与两个 asyncio ini 项都已删除；`uv lock` 更新，三者仍是传递依赖而留在锁里 |
| L3-06 | 卫生-7 | `pyproject.toml:294-300` vs `:64-79` | 两份 `dev` 定义（dependency-group 与 optional-dependencies）版本钉法不一致 → 保留一份，`full` 引用它 → **已完成**：删掉 `[dependency-groups] dev`，只留 optional-dependencies 的 `dev`（钉了 `pytest>=9.0.2`、`pytest-cov>=7.0.0`），`full` 仍引用 `coder-agent[dev]` |
| L3-07 | 卫生-8 | `pyproject.toml:22-27` | classifiers 只列 3.10 → 补 3.11/3.12/3.13 → **已完成**：classifiers 列出 3.10 / 3.11 / 3.12 / 3.13 |
| L3-08 | 卫生-9 | `pyproject.toml:1-3` | 构建后端未锁版本 + `license={file=...}` 已废弃 → `setuptools>=77` + SPDX 形式（与 L0-1 合并） → **已完成**（随 L0-1 一起：`requires = ["setuptools>=77"]`、`license = "MIT"`、`license-files = ["LICENSE.md"]`） |
| L3-09 | 卫生-10 | `.pre-commit-config.yaml:31` | 钉 ruff v0.16.2 而锁文件是 0.17.6；0.17 会格式化 Markdown 里的 Python 块（报 12 个 docs 文件待格式化）→ 对齐版本，并把 docs 排除或提交格式化结果 —— **已完成**：pre-commit 钉 v0.17.6（与锁文件一样），`ruff-format` 排除 `^docs/` |
| L3-10 | 卫生-11 | `.github/workflows/pytest.yaml:71` | 给测试注入 `OPENAI_API_KEY` / `OPENROUTER_API_KEY` 但无用例使用 → 删除 —— **已完成**：workflow 里没有注入这两个变量 |
| L3-11 | 卫生-12 | `.github/workflows/pytest.yaml:49-60` | 装了 podman/singularity，但 docker/singularity/swerex 用例全被 `slow` deselect（33 个）→ 加跑慢速集的第二 job，或停止安装 podman/singularity —— **已完成**：podman 与 apptainer 照装，另有一个步骤在 3.11 上跑 `pytest -m "slow"` |
| L3-12 | 卫生-13 | `.github/dependabot.yml` | 只监听 `github-actions`，184 个 pip/uv 依赖无更新器 → 加 `package-ecosystem: "uv"` —— **已完成**：dependabot 同时看着 `github-actions` 与 `uv` |
| L3-13 | 卫生-14 | `.github/ISSUE_TEMPLATE/config.yml:2` | 标签写 "Slack"，链接指向 Discord → 改名 —— **已完成**：文件里只剩一条名为 Discord 的链接 |
| L3-14 | 卫生-15 | `.github/copilot-instructions.md` | 是 `AGENTS.md` 的旧分叉，缺 Components 列表与提交规范，多一条规则 → 从 `AGENTS.md` 重新生成 → **已完成**：文件现在是 `AGENTS.md` 的副本（首行注明来源），提交规范、Components、Reviewing 都在 |
| L3-15 | 卫生-5 | `src/models_access/`、`tests/models_access/` | 遗留目录（未跟踪、已忽略），内含 0.3.0 的 wheel/egg-info，`twine upload dist/*` 就会把旧版发出去 → **已完成**：目录已删除，`.gitignore` 加了 `src/models_access/` 与 `tests/models_access/` 两条规则防复发；`import models_access` 仍解析到 site-packages 的 0.6.0，层次边界用例通过 |

## 批次 N：文档

| 编号 | 对应 | 位置 | 修复要点 |
|---|---|---|---|
| L3-16 | 文档-1 | `README.md:109`、`:143`、`README_zh.md:98`、`:128`、`docs/index.md:64`、`docs/usage/coderagent_quickstart.md:175`、`:268` | 仍在描述已不存在的「Web 设置页配置模型」→ 改为「设置页只有权限表单 + 只读模型层状态，模型配置由 `model-access web` 写 `~/.model-access/settings.yaml`」 → **已完成**：四处 README/index 的设置页描述改成「模型层只读状态 + 权限表单」，模型设置写进 `~/.model-access/settings.yaml`，写它的是 `model-access web`；快速上手里模型的优先级与写文件的位置也改了 |
| L3-17 | 文档-2 | `docs/usage/coderagent.md:359`、`:443-445`、`:365-372` | 同上；且「四层配置」漏掉 `model-access` 层（位于用户文件与 `-c` 覆盖之间，`config/loader.py:58`） → **已完成**：网页一段与「模型」一段改过；配置从四层变五层（默认 → 项目 → 用户 → 模型层 → `-c`） |
| L3-18 | 文档-3 | `README.md:35`、`README_zh.md:33` | 版本号写 `0.2.11`，实际 `0.2.15` → 更新或去掉散文里的硬编码版本 → **已完成**：两个 README 写 `0.2.15`；「有什么新的」一节按 GitHub 上 0.2.14 / 0.2.15 的发布说明重写（模型层搬走、依赖没有上限） |
| L3-19 | 文档-4 | `docs/design/coderagent-model-access.md:387`、`docs/design/model-access-standalone.md:30`、`docs/design/coderagent-design-logic.md:476`、`docs/design/coderagent-model-access.md:6-7` | 版本号与 `src/models_access/…`、`tests/models_access/…` 路径已失效 → 更新；另 `mkdocs.yml` nav 漏了 `docs/design/model-access-standalone.md` 与 `docs/SECURITY.md` → **已完成**：版本号改成 0.2.15 / 0.7.1（PyPI 最新 0.6.0），路径标出在 `sds819/model-access` 仓库里；`mkdocs.yml` nav 补了「The model layer on its own」与「Security」，`mkdocs build --strict` 通过 |
| L3-20 | P2 | `web/app.py:103` | docstring「The page where the model is configured」过时 → 更新 → **已完成**：docstring 改成「配置权限、看模型层状态」，并说清模型的设置由层自己写 |

---

# 测试补充清单（与等级对应）

新增用例应进对应的测试文件：

| 等级 | 用例 | 落点 |
|---|---|---|
| L0-2/3 | `&` 分段、转义引号 | `tests/coderagent/tools/test_bash_policy.py` |
| L0-4 | Windows 绝对路径、`..\..` | 同上（需 `skipif` 反向，即**仅在 Windows 断言**） |
| L0-5 | 非法 Host → 400；缺 token → 403 | `tests/coderagent/web/test_server.py`、`test_api_chat.py` |
| L0-6 | 三个未保护路由 → 403 | `tests/coderagent/web/test_api_sessions.py` |
| L0-7 | 插件路径/摘要失配 → 重新征求信任 | `tests/coderagent/extensions/test_plugins.py` |
| L1-A | apply_patch 的 deny_paths、allowed-tools 限制、plan 模式、`network: deny` 绕过 | `tests/coderagent/tools/test_permissions.py`、`test_bash_policy.py` |
| L1-B | deny_paths 大小写、系统目录、always-allow 锚定 | `tests/coderagent/tools/test_permissions.py` |
| L1-C | 注册表并发、SSE 队列上限、cwd 越权 | `tests/coderagent/web/test_sessions.py`、`test_stream.py`、`test_api_sessions.py` |
| L1-D | 侧会话后主上下文保留、session_cost、压缩后 rewind、turn_count、fork 费用、checkpoint 清理、MCP 停止、Config 不被改 | `tests/coderagent/core/test_side.py`、`test_session.py`、`test_checkpoint.py`、`test_compaction.py`；新增 `tests/coderagent/test_run.py` |
| L1-E | MCP Windows 切分、输出上限、Windows 子进程树、bwrap 参数表 | `tests/coderagent/tools/test_mcp.py`、`tests/coderagent/environments/test_local.py`（**取消 `:137` 的 Windows skip**）、`tests/coderagent/core/test_os_sandbox.py` |
| L1-F | DNS rebinding、重定向泄露 token、安装期摘要、stage_id 校验、hook 超时/异常、复制排除 `.git` | `tests/coderagent/skills/test_source.py`、`test_install.py`、`tests/coderagent/extensions/test_hooks.py` |
| L1-G | 未知 profile 的友好提示、失败轮退出码、注册表校验、未知路由键被拒、写入路径正确 | `tests/coderagent/test_cli.py`（**改 `:178-182` 那条固化 traceback 的断言**）、`tests/coderagent/test_config_validation.py` |
| L1-H | 命令不阻塞 UI 线程、审批超时后界面可用 | `tests/coderagent/ui/test_tui.py`、`test_custom_commands.py`（当前只测了 `run_custom` 本体，没有走 `CoderApp._run_command`） |

另外补齐的既有缺口（无对应 L 编号，属测试债）：

- `tests/coderagent/core/test_side.py:38` 目前只断言主会话**为空**的情形 → 补「主会话有内容」的情形（正是 L1-D1 的触发条件）。
- 无「`~/.coderagent/config.yaml` 永不含 api key」的断言。
- 无「`model.models` 注册表条目被校验」「路由规则未知键被拒」的用例。
- `core/history.py`、`core/events.py` 无直接测试；`core/subagent.py` 的 `_shrink`、`effective_turns` 未覆盖。
- 无「`SessionRuntime.status()` 的每个键都有 `field_*` 翻译」的断言（这是 L2-J1 漏掉 `field_model` 的原因）。

---

# 执行顺序与依赖

```
阶段 1（立刻，不依赖其他）
  L0-1 许可证/元数据 ──┐
  L0-2 & 分段          │
  L0-3 转义引号        ├── 权限层根因，建议同一个 PR
  L0-4 Windows 路径 ───┤
  L1-B3 路径解析收敛 ──┘
  L0-6 三个路由加守卫 ── 可与 L0-5 分开 PR
  L1-G3/G4 配置校验

阶段 2（Web 安全）
  L0-5a TrustedHostMiddleware      （小，独立合并）
  L0-5b 随机 token                 （大，单独 PR，需改所有 web 测试）
  L0-6 三路由守卫                  （与 5b 一起设计签名，避免两次改同一批）
  L1-C1/C2/C3/C4 并发与越权

阶段 3（数据正确性）
  L1-D1 ~ L1-D8
  L1-B1/B2/B4/B5（与 D 同批可并行）

阶段 4（Windows 专项）
  L1-E1 MCP 切分  ← 单独先做，它解锁 11 个失败用例
  L1-E2 输出上限
  L1-E3 子进程树   ← 同步取消 test_local.py:137 的 Windows skip
  L1-E4 bwrap 参数
  L1-E5 容器清理

阶段 5（沙箱与技能）
  L1-F1 ~ L1-F7

阶段 6（UI）
  L1-H1 ~ L1-H5
  L2-J8（两套 approver 合并，放最后以便统一改）

阶段 7（清理）
  L2 全部 → L3-01 ~ L3-20

阶段 8（CI 收口）
  L3-02 矩阵扩到 3.10-3.13
  L3-03 Windows 测试全绿
  L3-01 ruff 进 CI（此时才有意义）
```

**关键依赖说明**

- L0-4 与 L1-B3 必须同批：先收敛路径解析再改判定，否则同一处逻辑改两遍。
- L0-5 的两小步（TrustedHost / token）要分开合：token 方案会改所有 web 测试的写法，与阶段 2 的其他项冲突时优先合 TrustedHost。
- L1-E1（MCP `shlex`）应最先做：它解锁 11 个 Windows 失败用例，能显著降低 L3-03 的排查噪音。
- L2-J8（approver 合并）放最后：它要同时改 TUI 与 Web 的审批流程，改动面大且与 L0-5b、L1-H2 冲突。

---

# 验收命令（每阶段收口时跑）

```bash
# 依赖与锁
uv lock && uv sync --locked --extra full

# 静态检查（把 ruff 提到与 CI 同等地位）
uv run --locked --extra full ruff check .
uv run --locked --extra full ruff format --check .

# 测试（Windows 与 Linux 都要绿）
uv run --locked --extra full pytest -q
uv run --locked --extra full pytest -q -m "not slow"

# 文档严格构建（改了 mkdocs/nav 后）
uv run --locked --extra full mkdocs build --strict

# 层次边界（勿破坏）
uv run --locked --extra full pytest tests/coderagent/test_no_cycle.py
```

---

# 发版前检查单

- [x] L0 全部 7 项已合入并有回归用例
- [x] L1 全部 48 项已合入（A / B / C / D / E / F / G / H 八批）
- [x] Windows 测试全绿（Linux 交由 CI 验证）
- [x] CI 矩阵含 3.10 / 3.11 / 3.13
- [x] ruff 在 CI 中执行（`ruff check .` 与 `ruff format --check --exclude docs .`）
- [x] `LICENSE.md`、`docs/SECURITY.md`、包元数据的版权信息已更正（L0-1）
- [x] README / 快速上手 / 使用文档中关于「设置页配置模型」的表述已更正（L3-16 / L3-17）
- [x] `src/models_access/`、`tests/models_access/` 已删除（L3-15，已授权并完成）
- [x] `uv.lock` 已同步提交

---

# 后续：模型的配置归模型层（2026-12-13）

上面的 107 组之后，agent 又做了一次分家：**agent 不再配置模型**。模型层
（`model-access`）是模型的配置唯一的家。

| 编号 | 做了什么 | 提交 |
|---|---|---|
| M-1 | 层写的缓存标记是「是」或「不是」，agent 要的是模式：`cache_mode()` 把「是」读成 `default_end`，「不是」读成没有模式 | `4cbe55e8` |
| M-2 | agent 一个模型字段都不写：`write_user_model()` 只写 agent 自己的（`review_model` / `routing` / `routing_rules`） | `4753323d` |
| M-7 | 那个写模型设置的口子整个删掉：`write_user_model()` 没有了 | `61677b7a` |
| M-3 | `coder model` 和 `/model` 只看设置、换会话的模型、试试好不好使；`k=v` 的写法回一句话：设置是模型层写的 | `4cbe55e8` 之后 |
| M-4 | 模型层的配置能列出来，也能选一个生效（`coderagent/models/layer.py`）：走层自己的 `write`，key 是谁家的就跟着谁 | `371440cb` |
| M-5 | 网页上多一页 `/models`：列出全部配置，标出生效的那一个，「用这个」把它写进模型层的文件 | `3ab76261` |
| M-6 | 直达链接：服务把自己的地址写进 `~/.coderagent/web.json`，终端（`coder models`、`/models`）说出那一页的地址 | `512865d8` |
| M-8 | 路由和评审模型上了模型页：下拉框里只有模型层认识的那些配置，不认识的写不进去（400）；写进用户级文件 | 本次 |
| M-9 | 模型页第一行（会话那个模型）也能选：它不是一个配置，是模型本身，选它就是把模型层的文件写上它；没有配置生效时，标的就是会话那个模型 | 本次 |
| M-10 | agent 不再写模型层的文件：选中的配置只把**名字**写进 agent 自己的文件（`model.model_name`），用模型的时候模型层把这个名字解析成模型、地址和 key；agent 自己的文件里写的名字压过层文件里的名字 | 本次 |

**边界**：依赖的方向没有变，还是 agent → 包。agent 调的是包给它的接口
（`config.read` / `config.write` / `diagnose.models_view`），包的格式它不写死。

**M-10 之后**：agent 写模型层的文件这件事没有了。agent 只写自己文件里的一个
名字，层只读自己的文件：`config.read` 是唯一的入口，`config.write` agent 不再调。
名字怎么变成参数，是层的事（`effective_for`），agent 只是把名字递过去。
