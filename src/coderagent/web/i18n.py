"""The language of the pages: Chinese for a Chinese region, English everywhere else.

The region of the visitor comes from the proxy in front of the server, or from
a geoip database. The visitor can always say which language they want: with
`?lang=zh` or with the box in the top bar, which remembers it in a cookie.

A language is added in two places: its strings in `STRINGS` and its entry in
`LANGUAGES`. A language that has no strings is not offered. The pages
themselves are written once: the words of a language come from its strings.
"""

import os
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from coderagent.paths import config_home


@dataclass(frozen=True)
class Language:
    """A language of the pages."""

    code: str
    """The code of the language: `en`, `zh`."""

    name: str
    """The name of the language in that language: `English`, `中文`."""

    english: str
    """The name of the language in English: `English`, `Chinese`."""


LANGUAGES: tuple[Language, ...] = (
    Language("en", "English", "English"),
    Language("zh", "中文", "Chinese"),
)
"""The languages of the pages. One is only offered when its strings are there."""

REGION_LANGUAGES = {
    "CN": "zh",
    "HK": "zh",
    "MO": "zh",
    "TW": "zh",
    "JP": "ja",
    "FR": "fr",
    "DE": "de",
}
"""The language of a region. A region whose language is not offered falls back to the browser."""

COUNTRY_HEADERS = ("CF-IPCountry", "X-AppEngine-Country", "X-Vercel-IP-Country", "X-Country-Code")
"""The headers a proxy in front of the server sets the country in."""

UNKNOWN_COUNTRIES = ("XX", "T1", "")
"""The values a proxy puts there when it does not know the country."""

GEOIP_ENV = "CODERAGENT_GEOIP_DB"
"""Where the geoip database is, if it is not in the config home."""

COOKIE = "coder_lang"
"""The cookie that holds the language the visitor chose."""

DEFAULT_LANGUAGE = "en"
"""The language of the pages when nothing else says which one."""

STRINGS: dict[str, dict[str, str]] = {
    "en": {
        "history": "earlier turns",
        "earlier_turns": "{count} earlier turns",
        "sessions_more": "Show all {count} sessions",
        "sessions_fewer": "Show the newest ten only",
        "rewritten": "the agent was given: {text}",
        "tool": "tool",
        "mark_user": "your question",
        "mark_agent": "the answer of the agent",
        "fold_steps": "Fold the steps",
        "unfold_steps": "Show every step",
        "lines": "{count} lines",
        "approval": "approval: {tool}",
        "allow": "Allow",
        "deny": "Deny",
        "always": "Always allow",
        "auto": "Auto",
        "auto_on": "Auto: the tools run without asking from now on.",
        "answered": "answered…",
        "error": "error: {message}",
        "image_bad_type": "error: that file is not an image a model takes (png, jpg, gif, webp)",
        "image_too_big": "error: the image is too big (5 MB is the limit)",
        "attach_image": "Add a picture",
        "remove_image": "remove",
        "no_answer": "no answer: denied",
        "answered_decision": "answered: {decision}",
        "compacted": "the context was compacted ({tokens} tokens)",
        "recapped": "the conversation was summarized, nothing was dropped",
        "side_conversation": "that answer came from a conversation that goes aside",
        "verified": "the check ran, {failed} command(s) did not pass",
        "review": "the changes that are being reviewed",
        "untracked": "new files: {files}",
        "settled": "the session was settled in the memory (${cost})",
        "settled_unpriced": "the session was settled in the memory (this model has no price)",
        "rolled_back": "the conversation was rolled back to {messages} messages",
        "stop_max_turns": "the turn was cut off: it reached the ceiling of {calls} model calls",
        "stop_cost_exceeded": "the turn stopped: the budget of the session is spent",
        "stop_token_limit": "the turn stopped: the token limit of the session is reached",
        "stop_interrupted": "the turn was stopped",
        "mode_default": "Every tool that changes something asks for approval.",
        "mode_acceptEdits": "The writes go through, everything else asks for approval.",
        "mode_plan": "Read only: the agent looks around and writes down the plan.",
        "mode_readonly": "Read only: the agent looks around and answers.",
        "mode_bypass": "Nothing is asked: every tool call is allowed. For unattended runs.",
        "bypass_confirm": "Bypass mode asks nothing: every tool call goes through. Turn it on?",
        "write_denied": "This page may not write: open the address the server printed.",
        "mode_failed": "The mode did not change: {message}",
        "from": "from: {source}",
        "server_mode": "The server was started with --permission-mode {mode}: the mode of the file does not decide anything.",
        "saved": "saved to {path}",
        "not_set": "not set",
        "not_installed": "not installed",
        "key_set": "set ({hint})",
        "key_settings": "from the settings",
        "key_env": "from the environment ({env})",
        "field_session_id": "session id",
        "field_tokens": "tokens",
        "field_window": "window",
        "field_cost": "cost",
        "field_priced": "has a price",
        "field_cwd": "directory",
        "field_model": "model",
        "field_mode": "mode",
        "field_state": "state",
        "field_sandbox": "sandbox",
        "field_busy": "busy",
        "field_version": "version",
        "field_auto": "auto",
        "turns": "{count} model calls",
        "no_limit": "no limit",
        "turn_ceiling": "the configuration holds every sub agent to {count} model calls",
        "skills_none": "no skills installed yet",
        "skills_prev": "‹",
        "skills_next": "›",
        "skills_page": "page {page} of {count}",
        "skills_from": "from {source}",
        "skills_files": "{count} file(s)",
        "skills_sha256": "sha256",
        "skills_yours": "this one is yours: it was not installed from here",
        "skills_details": "Details",
        "skills_update": "Check for an update",
        "skills_uninstall": "Uninstall",
        "skills_registries": "Known registries",
        "skills_use": "Use this one",
        "skills_up_to_date": "{name} is up to date",
        "skills_removed": "{name} was removed",
        "skills_installed_ok": "{name} is installed. It takes effect in a new session.",
        "skills_uninstall_confirm": "Remove {name}?",
        "skills_downloading": "downloading…",
        "skills_site_official_name": "Gitee official",
        "skills_site_official": "The repository of Gitee itself: the skills that drive the Gitee MCP server.",
        "skills_site_personal_name": "Personal collection",
        "skills_site_personal": "A collection of everyday skills: memory, tests, the work of a developer.",
        "skills_site_tools_name": "Everyday tools",
        "skills_site_tools": "A few small ones: reading a codebase, deploying, asking a model about itself.",
        "skills_site_download": "Download",
        "skills_site_loading": "loading the site…",
        "skills_site_count": "{count} skills",
        "skills_site_sync": "Sync",
        "skills_site_syncing": "fetching the site again…",
        "skills_site_installed": "installed",
        "skills_site_empty": "this site has no skills",
        "skills_site_prev": "‹",
        "skills_site_next": "›",
        "skills_site_page": "page {page} of {count}",
        "theme": "the look of the pages",
        "theme_glass": "Glass",
        "theme_light": "Day",
        "theme_dark": "Night",
        "nav_chat": "Chat",
        "nav_skills": "Skills",
        "nav_models": "Routing",
        "nav_settings": "Settings",
        "layer_button": "Model layer",
        "layer_button_title": "opens the page of the model layer in a tab of its own",
        "language_title": "the language you pick here wins over the region of your address",
        "no_session": "no session",
        "title_chat": "chat",
        "title_settings": "settings",
        "title_skills": "skills",
        "title_models": "routing",
        "sessions": "Sessions",
        "new_session": "New session",
        "files": "Files",
        "list_files": "List",
        "files_home": "Default",
        "files_home_title": "Back to the default directory",
        "path_placeholder": "path",
        "to_latest": "Jump to the newest",
        "input_placeholder": "Message the agent, or a command like /help",
        "input_hint": "Enter sends the message, Ctrl+Enter (or Alt+Enter) breaks the line",
        "send": "Send",
        "run": "Run",
        "review": "Review the changes",
        "interrupt": "Interrupt",
        "permissions": "Permissions",
        "mode": "Mode",
        "status": "Status",
        "sub_agents": "Sub agents",
        "changes": "Changes",
        "file": "File",
        "settings_heading": "Settings",
        "settings_model_note": (
            "The settings of the model are not written here: the model layer keeps them "
            "in a file of its own (<code>~/.model-access/settings.yaml</code>). The page "
            "of the layer writes them — <code>model-access web</code> — and the agent "
            "reads them from there."
        ),
        "model_layer": "The model layer",
        "model_layer_note": (
            "The model layer knows which vendor a model belongs to, where its key comes "
            "from and how it is called. It stands on its own: <code>model-access</code> "
            "on PyPI, <code>models_access</code> when it is imported. A key is never "
            "shown here: only whether there is one, and where it comes from."
        ),
        "layer_package": "package:",
        "layer_litellm": "litellm:",
        "layer_python": "python:",
        "layer_aliases": "aliases:",
        "layer_keys": "keys:",
        "layer_models": "The models of the layer",
        "layer_models_note": (
            "The models the layer knows: the one of the session first, then the ones of "
            "the registry. A key is never shown here either."
        ),
        "models_heading": "The routing",
        "models_section": "The configurations of the layer",
        "models_note": (
            "The configurations of the model layer: the model of the layer first, then the "
            "ones of its registry. Choosing one writes its name into the file of the agent; "
            "the layer resolves it when the model is called. A key is never shown here."
        ),
        "models_file": "file:",
        "model_use": "use this one",
        "model_in_effect": "in effect",
        "model_chosen": "{name} is the model in effect now.",
        "routing_heading": "The routing of the purposes",
        "routing_note": (
            "Which model answers which purpose. The page offers the configurations of the "
            "model layer; a name that is not one of them is marked, and the layer resolves "
            "it when the model is called. The <code>review</code> of the routing wins over "
            "the model of the review below it."
        ),
        "column_purpose": "Purpose",
        "purpose_label": "{purpose} ({note})",
        "purpose_main": "the agent itself",
        "routing_main_note": "the model in effect: it is not routed",
        "routing_main_ignored": (
            "The file still names {name} for main. It is not used: the main model is the one "
            "in effect. Save the routing to remove it."
        ),
        "purpose_cheap": "the small jobs: the sub agents, and the budget nearly gone",
        "purpose_strong": "a stronger model, when the job is big",
        "purpose_summarize": "the summary of a compacted context",
        "purpose_reflect": "what the session writes into the memory",
        "purpose_review": "the review of the changes",
        "review_model": "The model of the review",
        "model_default": "the model of the session (none of its own)",
        "model_unknown": "{name} (not a configuration of the layer)",
        "column_name": "Name",
        "column_model": "Model",
        "column_address": "Address",
        "column_key": "Key",
        "column_state": "State",
        "permissions_note": (
            "The permissions go to the user level configuration file "
            '(<code id="config-path">~/.coderagent/config.yaml</code>). A new session '
            "picks the mode up; the running session keeps the mode it has. The mode of a "
            "running session is in the chat page."
        ),
        "denied_paths": "Denied paths",
        "denied_paths_note": "one path per line: the agent may not touch them",
        "extra_dirs": "Extra directories",
        "extra_dirs_note": "one path per line: directories outside the working directory the agent may still touch",
        "network": "Network",
        "network_allow": "The commands that reach the network ask for approval.",
        "network_deny": "The commands that reach the network are refused.",
        "save": "Save",
        "skills_heading": "Skills",
        "skills_note": (
            "A skill is a package of instructions the model may load when a task fits it. "
            "The ones below are in <code>~/.coderagent/skills/</code>. The ones with a source "
            "came from the network, the others are yours."
        ),
        "installed": "Installed",
        "builtin": "Built in",
        "builtin_note": ("These skills come with the agent. A skill of yours with the same name replaces one of them."),
        "install_network": "Install from the network",
        "install_network_note": (
            "A source is a GitHub repository (<code>owner/repo</code>, <code>owner/repo@v1.2.0</code>, "
            "<code>owner/repo/skills/pdf-report@v1</code>), the address of one <code>SKILL.md</code>, "
            "or a git URL. Nothing is installed before you have read it."
        ),
        "source": "Source",
        "download_preview": "Download and preview",
        "skill_sites": "Skill sites",
        "skill_sites_note": (
            "The three sites below are the repositories with the most stars that really "
            "hold skills. A click on a skill downloads it and shows what is in it: "
            "nothing is installed before you have read it."
        ),
        "cancel": "Cancel",
        "confirm": "Confirm",
        "install": "Install",
    },
    "zh": {
        "history": "之前的几轮",
        "earlier_turns": "之前的 {count} 轮",
        "sessions_more": "展开全部 {count} 个会话",
        "sessions_fewer": "只看最近 10 个",
        "rewritten": "给 agent 的是：{text}",
        "tool": "工具",
        "mark_user": "你的提问",
        "mark_agent": "agent 的回答",
        "fold_steps": "折起中间过程",
        "unfold_steps": "展开中间过程",
        "lines": "{count} 行",
        "approval": "审批：{tool}",
        "allow": "允许",
        "deny": "拒绝",
        "always": "始终允许",
        "auto": "自动允许",
        "auto_on": "自动：接下来的工具调用不再询问。",
        "answered": "已回答…",
        "error": "错误：{message}",
        "image_bad_type": "错误：那个文件不是模型收的图片（png、jpg、gif、webp）",
        "image_too_big": "错误：图片太大了（上限 5 MB）",
        "attach_image": "加一张图片",
        "remove_image": "移除",
        "no_answer": "没有回答：已拒绝",
        "answered_decision": "已回答：{decision}",
        "compacted": "上下文已压缩（{tokens} tokens）",
        "recapped": "对话已总结，什么都没有丢掉",
        "side_conversation": "这个回答来自一段岔开的对话",
        "verified": "校验已运行，{failed} 条命令没有通过",
        "review": "正在评审的改动",
        "untracked": "新文件：{files}",
        "settled": "会话已写入记忆（${cost}）",
        "settled_unpriced": "会话已写入记忆（这个模型没有价格）",
        "rolled_back": "对话已回滚到 {messages} 条消息",
        "stop_max_turns": "这一轮被切断了：模型调用到了上限 {calls} 次",
        "stop_cost_exceeded": "这一轮停了：会话的预算用完了",
        "stop_token_limit": "这一轮停了：会话的 token 上限到了",
        "stop_interrupted": "这一轮被停掉了",
        "mode_default": "凡是会改东西的工具都要审批。",
        "mode_acceptEdits": "写操作直接放行，其余的还是要问。",
        "mode_plan": "只读：agent 只看不改，把计划写出来。",
        "mode_readonly": "只读：agent 只看不改，把看到的说出来。",
        "mode_bypass": "一律不问，所有工具调用都放行——无人值守跑的时候用。",
        "bypass_confirm": "bypass 模式一律不问，所有工具调用都放行。要打开吗？",
        "write_denied": "这个页面不能写入：请打开服务器打印出来的地址。",
        "mode_failed": "权限模式没有改：{message}",
        "from": "来自：{source}",
        "server_mode": "服务端是用 --permission-mode {mode} 起的：文件里的模式不作数。",
        "saved": "已保存到 {path}",
        "not_set": "没设置",
        "not_installed": "没装",
        "key_set": "已设置（{hint}）",
        "key_settings": "来自设置",
        "key_env": "来自环境（{env}）",
        "field_session_id": "会话 id",
        "field_tokens": "token 数",
        "field_window": "上下文窗口",
        "field_cost": "花费",
        "field_priced": "有价格",
        "field_cwd": "目录",
        "field_model": "模型",
        "field_mode": "模式",
        "field_state": "状态",
        "field_sandbox": "沙箱",
        "field_busy": "正忙",
        "field_version": "版本",
        "field_auto": "自动",
        "turns": "{count} 次模型调用",
        "no_limit": "不限",
        "turn_ceiling": "配置把所有子 agent 压到 {count} 次模型调用",
        "skills_none": "还没有装任何技能",
        "skills_prev": "‹",
        "skills_next": "›",
        "skills_page": "第 {page} 页，共 {count} 页",
        "skills_from": "来自 {source}",
        "skills_files": "{count} 个文件",
        "skills_sha256": "sha256",
        "skills_yours": "这个是你自己的，不是这里装的",
        "skills_details": "详情",
        "skills_update": "检查更新",
        "skills_uninstall": "卸载",
        "skills_registries": "已知的注册表",
        "skills_use": "用它",
        "skills_up_to_date": "{name} 已经是最新的了",
        "skills_removed": "{name} 已经删掉了",
        "skills_installed_ok": "{name} 装好了，新会话里生效。",
        "skills_uninstall_confirm": "要删掉 {name} 吗？",
        "skills_downloading": "下载中…",
        "skills_site_official_name": "Gitee 官方",
        "skills_site_official": "Gitee 官方仓库：驱动 Gitee MCP 服务器的那些技能。",
        "skills_site_personal_name": "个人收藏",
        "skills_site_personal": "个人整理的合集：记忆同步、测试生成、开发流程这些日常用得上的技能。",
        "skills_site_tools_name": "日常工具",
        "skills_site_tools": "几个小而全的技能：读代码库、部署、查模型信息这类活儿。",
        "skills_site_download": "下载",
        "skills_site_loading": "正在取这个站点…",
        "skills_site_count": "{count} 个技能",
        "skills_site_sync": "同步更新",
        "skills_site_syncing": "正在重新取这个站点…",
        "skills_site_installed": "已安装",
        "skills_site_empty": "这个站点里没有技能",
        "skills_site_prev": "‹",
        "skills_site_next": "›",
        "skills_site_page": "第 {page} 页，共 {count} 页",
        "theme": "页面的样子",
        "theme_glass": "玻璃",
        "theme_light": "白天",
        "theme_dark": "黑夜",
        "nav_chat": "聊天",
        "nav_skills": "技能",
        "nav_models": "路由",
        "nav_settings": "设置",
        "layer_button": "模型层",
        "layer_button_title": "在单独的标签页里打开模型层的页面",
        "language_title": "这里选的语言比地址所在的地区说了算",
        "no_session": "没有会话",
        "title_chat": "聊天",
        "title_settings": "设置",
        "title_skills": "技能",
        "title_models": "路由",
        "sessions": "会话",
        "new_session": "新会话",
        "files": "文件",
        "list_files": "列出",
        "files_home": "默认目录",
        "files_home_title": "回到默认目录",
        "path_placeholder": "路径",
        "to_latest": "跳到最新",
        "input_placeholder": "跟 agent 说点什么，或者一条 /help 这样的命令",
        "input_hint": "Enter 发送，Ctrl+Enter（或者 Alt+Enter）换行",
        "send": "发送",
        "run": "运行",
        "review": "评审改动",
        "interrupt": "打断",
        "permissions": "权限",
        "mode": "模式",
        "status": "状态",
        "sub_agents": "子 agent",
        "changes": "改动",
        "file": "文件",
        "settings_heading": "设置",
        "settings_model_note": (
            "模型的设置不在这里写：模型层把它们放在自己的文件里"
            "（<code>~/.model-access/settings.yaml</code>）。写它们的是模型层的那一页"
            "—— <code>model-access web</code> —— agent 从那儿读。"
        ),
        "model_layer": "模型层",
        "model_layer_note": (
            "模型层知道一个模型是哪家的、key 从哪来、怎么把它叫起来。它自己站得住："
            "PyPI 上叫 <code>model-access</code>，import 的时候叫 <code>models_access</code>。"
            "这里永远不显示 key：只有有没有，以及从哪来。"
        ),
        "layer_package": "package：",
        "layer_litellm": "litellm：",
        "layer_python": "python：",
        "layer_aliases": "别名文件：",
        "layer_keys": "key：",
        "layer_models": "这一层认识的模型",
        "layer_models_note": ("这一层知道的模型：先是会话的那一个，然后是注册表里的那些。这里同样不显示 key。"),
        "models_heading": "路由",
        "models_section": "这一层有的配置",
        "models_note": (
            "模型层有的配置：先是这一层的那一个模型，然后是它注册表里的那些。"
            "选一个就是把它的名字写进 agent 自己的文件里，模型层在用模型的时候把名字解析成参数。"
            "这里不显示 key。"
        ),
        "models_file": "文件：",
        "model_use": "用这个",
        "model_in_effect": "生效中",
        "model_chosen": "{name} 现在是生效的模型。",
        "routing_heading": "按用途路由",
        "routing_note": (
            "哪个用途用哪个模型。页面上给的是模型层有的那些配置；不是它们的名字会标出来，"
            "模型层在用模型的时候把那个名字解析出来。路由里的 <code>review</code> 比下面那个评审模型管用。"
        ),
        "column_purpose": "用途",
        "purpose_label": "{purpose}（{note}）",
        "purpose_main": "agent 自己",
        "routing_main_note": "生效中的模型，不能路由",
        "routing_main_ignored": "文件里 main 还写着 {name}。它不生效：main 是生效中的那个模型。保存路由就能去掉。",
        "purpose_cheap": "小活儿：子 agent，预算快用完时也用它",
        "purpose_strong": "大活儿：更强的那个",
        "purpose_summarize": "上下文压缩后的总结",
        "purpose_reflect": "会话结束时写进记忆的东西",
        "purpose_review": "评审改动（/review）",
        "review_model": "评审用的模型",
        "model_default": "会话的那个模型（不另指定）",
        "model_unknown": "{name}（不是这一层的配置）",
        "column_name": "名字",
        "column_model": "模型",
        "column_address": "地址",
        "column_key": "key",
        "column_state": "状态",
        "permissions_note": (
            '权限写进用户级配置文件（<code id="config-path">~/.coderagent/config.yaml</code>）。'
            "新会话读新的模式；跑着的会话还是它原来的模式。"
            "跑着的会话在聊天页里切。"
        ),
        "denied_paths": "禁止的路径",
        "denied_paths_note": "一行一个路径：agent 不许碰它们",
        "extra_dirs": "额外的目录",
        "extra_dirs_note": "一行一个目录：工作目录以外、agent 仍然可以碰的目录",
        "network": "网络",
        "network_allow": "要出网的命令会先问一次。",
        "network_deny": "要出网的命令一律拒绝。",
        "save": "保存",
        "skills_heading": "技能",
        "skills_note": (
            "技能是一包说明，任务对得上的时候模型会加载它。下面这些在"
            "<code>~/.coderagent/skills/</code> 里：标了来源的是从网上装来的，其余是你自己的。"
        ),
        "installed": "已安装",
        "builtin": "自带",
        "builtin_note": "这些技能随 agent 发布，你现在就能用。你自己同名的技能会盖掉它们。",
        "install_network": "从网络安装",
        "install_network_note": (
            "来源可以是 GitHub 仓库（<code>owner/repo</code>、<code>owner/repo@v1.2.0</code>、"
            "<code>owner/repo/skills/pdf-report@v1</code>），一个 <code>SKILL.md</code> 的地址，"
            "或者一个 git 地址。没看过内容之前，什么都不会装上。"
        ),
        "source": "来源",
        "download_preview": "下载并预览",
        "skill_sites": "技能站点",
        "skill_sites_note": (
            "下面三个是 star 最多、又真的装着技能的仓库。点一个技能就把它下载下来，"
            "先给你看里面的东西，看过之前什么都不会装上。"
        ),
        "cancel": "取消",
        "confirm": "确定",
        "install": "安装",
    },
}
"""The strings the browser shows, and the words of the pages."""


def country_of(request: Any) -> str:
    """The country of the visitor: the header of the proxy, or the geoip database."""
    for header in COUNTRY_HEADERS:
        value = request.headers.get(header, "").strip().upper()
        if value and value not in UNKNOWN_COUNTRIES:
            return value
    return _geoip_country(request.client.host if request.client else "")


_READER: Any = None
"""The geoip database, opened once."""


def _geoip_country(address: str) -> str:
    """The country of an address, with the geoip database, if there is one."""
    global _READER
    try:
        import geoip2.database
        import geoip2.errors
    except ImportError:
        return ""
    if _READER is None:
        path = Path(os.getenv(GEOIP_ENV) or config_home() / "GeoLite2-Country.mmdb")
        if not path.is_file():
            return ""
        _READER = geoip2.database.Reader(str(path))
    try:
        return _READER.country(address).country.iso_code or ""
    except geoip2.errors.AddressNotFoundError:
        return ""


def _preferred_language(header: str, available: Sequence[str]) -> str:
    """The language of the `accept-language` header, the one with the best quality."""
    best, quality = "", 0.0
    for part in header.split(","):
        name, _, parameters = part.strip().partition(";")
        weight = 1.0
        for parameter in parameters.split(";"):
            key, _, value = parameter.strip().partition("=")
            if key == "q":
                weight = float(value or 0)
        code = name.strip().lower().split("-")[0]
        if code in available and weight > quality:
            best, quality = code, weight
    return best


def _fallback(available: Sequence[str]) -> str:
    """The language of the pages when nothing else says which one."""
    if DEFAULT_LANGUAGE in available:
        return DEFAULT_LANGUAGE
    return available[0] if available else DEFAULT_LANGUAGE


def locale_of(request: Any, available: Sequence[str] = (DEFAULT_LANGUAGE,)) -> str:
    """The language of the pages.

    The choice of the visitor comes first (`?lang=` and the cookie of the
    button in the top bar), then the region of the address, then the language
    the browser asks for. A language that is not offered is ignored.
    """
    choice = request.query_params.get("lang", "").strip().lower()
    if choice in available:
        return choice
    cookie = request.cookies.get(COOKIE, "")
    if cookie in available:
        return cookie
    country = country_of(request)
    if country:
        language = REGION_LANGUAGES.get(country, "")
        return language if language in available else _fallback(available)
    return _preferred_language(request.headers.get("accept-language", ""), available) or _fallback(available)
