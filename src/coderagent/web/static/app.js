"use strict";

/* The token of the server: the address of the browser carries it. The cookie
   of the server holds it too, so the header is only a second way in. */
const TOKEN = new URLSearchParams(window.location.search).get("token") || "";

const CLIENT = { "X-Coder-Client": "1", "X-Coder-Token": TOKEN };

/* The strings of the language of the page. The template hands them over. */
function t(key, values = {}) {
  const text = (window.STRINGS || {})[key] || key;
  return text.replace(/\{(\w+)\}/g, (match, name) => (name in values ? values[name] : match));
}

/* The money of a session. A model without a price spends no money: the cost
   is unknown, not zero. */
function money(cost, priced) {
  return priced === false ? "$?" : `$${(cost || 0).toFixed(4)}`;
}

const MODE_NOTES = {
  default: "mode_default",
  acceptEdits: "mode_acceptEdits",
  plan: "mode_plan",
  readonly: "mode_readonly",
  bypass: "mode_bypass",
};

/* The reasons a turn may end before the agent is done. The others end well. */
const STOP_NOTES = {
  max_turns: "stop_max_turns",
  cost_exceeded: "stop_cost_exceeded",
  token_limit: "stop_token_limit",
  interrupted: "stop_interrupted",
};

/* The dots that say the agent is still working. The server hands them over:
   the same animation as in the terminal. */
const DOT_FRAMES = window.DOT_FRAMES || [".", "..", "...", ".."];

const state = {
  sessionId: null,
  seq: 0,
  stream: null,
  cards: {},
  assistant: null,
  answer: null,
  current: null,
  stick: true,
  attention: null,
  mode: "",
  images: [],
  working: null,
  workingTimer: null,
  sessions: [],
  sessionsOpen: false,
  dense: (window.SETTINGS || {}).dense !== false,
};

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

/* -- the pickers -----------------------------------------------------------

   The choice of the mode, of the theme, of the language, of the model: the
   field is the one of the browser, and the list of the choices opens in the
   middle of the screen. The little popups of the browser hang under the field
   and cover what is around it, so the page draws its own. */

let openPicker = null;
/* The list that is open, if there is one: the poll of the page must not pull
   the choice away while the visitor is picking. */

function pickerFor(select) {
  if (select.picker) return select.picker;
  const picker = { select };
  /* The list of the browser would open under the field: this one opens in
     the middle of the screen. The field itself stays the one of the browser. */
  select.addEventListener("mousedown", (event) => {
    event.preventDefault();
    showPicker(picker);
  });
  select.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" && event.key !== " ") return;
    event.preventDefault();
    showPicker(picker);
  });
  select.picker = picker;
  return picker;
}

/* Every select of the page gets a picker of its own. */
function enhancePickers(root = document) {
  for (const select of root.querySelectorAll("select")) pickerFor(select);
}

function showPicker(picker) {
  const { select } = picker;
  const overlay = el("div", "picker-overlay");
  const card = el("div", "picker-card");
  card.setAttribute("role", "listbox");
  const rows = [];
  for (const option of select.options) {
    const row = el("button", "picker-option");
    row.type = "button";
    row.setAttribute("role", "option");
    row.setAttribute("aria-selected", option.selected ? "true" : "false");
    row.appendChild(el("span", "picker-name", option.textContent));
    if (option.title) row.appendChild(el("span", "picker-hint", option.title));
    row.onclick = () => {
      select.value = option.value;
      select.dispatchEvent(new Event("change", { bubbles: true }));
      hidePicker(overlay);
      select.focus();
    };
    card.appendChild(row);
    rows.push(row);
  }
  overlay.appendChild(card);
  overlay.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      hidePicker(overlay);
      select.focus();
      return;
    }
    if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
    event.preventDefault();
    const at = rows.indexOf(document.activeElement);
    const next = event.key === "ArrowDown" ? (at + 1) % rows.length : (at - 1 + rows.length) % rows.length;
    rows[next].focus();
  });
  overlay.onclick = (event) => {
    if (event.target === overlay) {
      hidePicker(overlay);
      select.focus();
    }
  };
  document.body.appendChild(overlay);
  overlay.picker = picker;
  openPicker = overlay;
  const current = rows.find((row) => row.getAttribute("aria-selected") === "true");
  if (current) current.focus();
}

function hidePicker(overlay) {
  overlay.remove();
  openPicker = null;
}

/* The page asks the visitor to be sure: the little box of the browser sits in
   the corner of the screen and looks like the system, not like the page. */
function askDialog(message) {
  return new Promise((resolve) => {
    const overlay = el("div", "picker-overlay");
    const card = el("div", "picker-card dialog-card");
    card.appendChild(el("p", "dialog-message", message));
    const row = el("div", "dialog-row");
    const cancel = el("button", "dialog-button", t("cancel"));
    const yes = el("button", "dialog-button dialog-button-yes", t("confirm"));
    cancel.type = "button";
    yes.type = "button";
    const close = (answer) => {
      overlay.remove();
      resolve(answer);
    };
    cancel.onclick = () => close(false);
    yes.onclick = () => close(true);
    overlay.onclick = (event) => {
      if (event.target === overlay) close(false);
    };
    overlay.addEventListener("keydown", (event) => {
      if (event.key === "Escape") close(false);
    });
    row.appendChild(cancel);
    row.appendChild(yes);
    card.appendChild(row);
    overlay.appendChild(card);
    document.body.appendChild(overlay);
    yes.focus();
  });
}

async function api(path, options = {}) {
  const opts = Object.assign({}, options, {
    headers: Object.assign({}, CLIENT, options.headers || {}),
  });
  if (opts.body && typeof opts.body !== "string") {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(opts.body);
  }
  const response = await fetch(path, opts);
  const text = await response.text();
  if (!response.ok) {
    const error = new Error(detailOf(text) || `${response.status}`);
    error.status = response.status;
    throw error;
  }
  return text ? JSON.parse(text) : null;
}

/* The reason of a failure: the server says it in `detail`. */
function detailOf(text) {
  try {
    return JSON.parse(text).detail || "";
  } catch (error) {
    return "";
  }
}

// -- the conversation ------------------------------------------------------

function messages() {
  return document.getElementById("messages");
}

/* The items of the turn that is running. The turns before it are folded away. */
function target() {
  if (!state.current) {
    state.current = el("div", "turn");
    messages().appendChild(state.current);
  }
  return state.current;
}

function foldTurn() {
  const done = state.current;
  state.current = null;
  if (!done) return;
  let history = document.getElementById("history");
  if (!history) {
    history = el("details", "history");
    history.id = "history";
    history.appendChild(el("summary", "", t("history")));
    history.appendChild(el("div", "history-body"));
    messages().insertBefore(history, messages().firstChild);
  }
  history.querySelector(".history-body").appendChild(done);
  const count = history.querySelectorAll(".turn").length;
  history.querySelector("summary").textContent = t("earlier_turns", { count });
  /* A new turn folds the history again: the conversation of the turn that
     runs is what the user looks at. */
  history.open = false;
}

/* The conversation follows the newest content, unless the user scrolled up. */
function scrollToBottom(force) {
  const box = messages();
  if (!box) return;
  /* While a card waits for an answer, the view stays with the card and not
     with the newest content. */
  if (state.attention) {
    keepAttention();
    return;
  }
  if (force || state.stick) box.scrollTop = box.scrollHeight;
}

/* The card that waits for an answer is put in the middle of the view, so that
   the user does not have to look for it. */
function scrollToCard(card) {
  const box = messages();
  if (!box || !card) return;
  const top = card.getBoundingClientRect().top - box.getBoundingClientRect().top + box.scrollTop;
  const wanted = Math.max(0, top - (box.clientHeight - card.offsetHeight) / 2);
  box.scrollTo({ top: wanted, behavior: "smooth" });
}

/* Whether the whole of a node is in the view of the conversation. */
function inView(box, node) {
  const one = node.getBoundingClientRect();
  const other = box.getBoundingClientRect();
  return one.top >= other.top && one.bottom <= other.bottom;
}

/* The card that waits for an answer stays in view while the rest arrives. */
function keepAttention() {
  const box = messages();
  if (!box || !state.attention) return;
  if (!inView(box, state.attention)) scrollToCard(state.attention);
}

/* The button that jumps to the newest content. It shows when the user scrolled up. */
function showLatest() {
  const button = document.getElementById("to-latest");
  if (button) button.hidden = state.stick;
}

function bubble(className, text) {
  const node = el("div", `bubble ${className}`, text || "");
  if (className === "user" || className === "assistant") {
    // The conversation of the messengers: the question on the left with its
    // mark, the answer on the right with its mark.
    const row = el("div", `chat ${className}`);
    const mark = el("span", "mark", "✓");
    mark.title = className === "user" ? t("mark_user") : t("mark_agent");
    if (className === "user") {
      row.appendChild(mark);
      row.appendChild(node);
    } else {
      row.appendChild(node);
      row.appendChild(mark);
    }
    target().appendChild(row);
  } else {
    target().appendChild(node);
  }
  scrollToBottom();
  return node;
}

// -- the steps of a turn ----------------------------------------------------

const DENSE_KEY = "coder_dense";
/* The choice of the visitor: the steps of a turn are folded, or shown whole. */

/* The first line of a text: the whole of it waits for the mouse. */
function headOf(text) {
  const row = (text || "").split("\n").find((line) => line.trim());
  return row ? row.trim() : "";
}

/* A node that is a step of the turn keeps the whole of it, so that it can be
   opened again. The class `step` says what it is: the answer of the agent is
   not a step, and stays whole. */
function markStep(node, full, folded) {
  rememberText(node, full, folded);
  node.classList.add("step");
  if (state.dense) foldStep(node);
}

/* The whole of a text is kept, so that it can be folded and opened again. */
function rememberText(node, full, folded) {
  node.dataset.full = full;
  node.dataset.folded = folded === undefined ? `${headOf(full)}…` : folded;
}

function foldStep(node) {
  if (!node.dataset.full) return;
  node.textContent = node.dataset.folded;
  node.classList.add("folded");
}

function unfoldStep(node) {
  if (!node.dataset.full) return;
  node.textContent = node.dataset.full;
  node.classList.remove("folded");
}

function toggleStep(node) {
  if (node.classList.contains("folded")) unfoldStep(node);
  else foldStep(node);
}

/* The visitor is selecting text: the click is not about the fold. */
function selectingText() {
  const selection = typeof window.getSelection === "function" ? window.getSelection() : null;
  return !!selection && !selection.isCollapsed;
}

/* A click opens what is folded, and folds it again. */
function openOnClick(node) {
  node.onclick = () => {
    if (state.answer === node) {
      /* The answer of the turn stays whole. */
      return;
    }
    if (selectingText()) {
      /* The visitor is reading it, or copying it: the click is not about the fold. */
      return;
    }
    toggleStep(node);
  };
}

/* The output of a tool is folded into one line of it. */
function foldedOutput(text) {
  const rows = (text || "").replace(/\s+$/, "").split("\n");
  if (rows.length <= 1) return rows[0] || "";
  return `▸ ${t("lines", { count: rows.length })}`;
}

/* The last thing the agent said is a step as soon as it goes on with the turn:
   a tool is called, the agent speaks again, or it tells itself to try again. */
function foldAnswer() {
  const node = state.answer;
  if (!node) return;
  const full = node.dataset.full || node.textContent || "";
  /* The text that is kept is the whole of it, even when it is folded already. */
  if (!full.trim()) return;
  markStep(node, full, `${headOf(full)}…`);
}

/* The steps of the conversation are folded, or shown whole. */
function setDense(dense) {
  state.dense = dense;
  localStorage.setItem(DENSE_KEY, dense ? "1" : "0");
  for (const node of document.querySelectorAll("#messages .step")) {
    if (dense) foldStep(node);
    else unfoldStep(node);
  }
  showDense();
}

function showDense() {
  const button = document.getElementById("dense-toggle");
  if (!button) return;
  button.textContent = state.dense ? t("unfold_steps") : t("fold_steps");
}

/* The sign that the agent is still working: the dots grow and shrink. */
function showWorking() {
  if (state.working) return;
  state.working = bubble("working", DOT_FRAMES[0]);
  let step = 0;
  state.workingTimer = setInterval(() => {
    step += 1;
    state.working.textContent = DOT_FRAMES[step % DOT_FRAMES.length];
  }, 400);
}

/* The agent said something: the dots go away. */
function hideWorking() {
  if (!state.working) return;
  clearInterval(state.workingTimer);
  state.workingTimer = null;
  state.working.remove();
  state.working = null;
}

function toolCard(item) {
  const card = el("div", "tool");
  const header = el("header");
  header.appendChild(el("strong", "", item.tool || t("tool")));
  if (item.summary) header.appendChild(el("span", "", item.summary));
  card.appendChild(header);
  const body = el("div", "body", DOT_FRAMES[0]);
  card.appendChild(body);
  target().appendChild(card);
  /* The output of the tool is a step of the turn: it opens with a click. */
  openOnClick(body);
  header.onclick = () => {
    if (!selectingText()) toggleStep(body);
  };
  let step = 0;
  /* The tool is running: the dots grow and shrink until it is done. */
  card.timer = setInterval(() => {
    step += 1;
    body.textContent = DOT_FRAMES[step % DOT_FRAMES.length];
  }, 400);
  scrollToBottom();
  return card;
}

function fillTool(card, item) {
  if (!card) return;
  if (card.timer) {
    clearInterval(card.timer);
    card.timer = null;
  }
  const body = card.querySelector(".body");
  body.className = `body ${item.is_error ? "bad" : "ok"}`;
  if (item.diff) {
    /* The diff of a change is always shown: it is what the tool was for. */
    body.innerHTML = "";
    body.appendChild(diffView(item.diff));
    return;
  }
  const text = item.content || "";
  body.textContent = text;
  markStep(body, text, foldedOutput(text));
  /* the output of a tool can be long: the view follows it */
  scrollToBottom();
}

function diffView(diff) {
  const pre = el("pre", "diff");
  for (const line of diff.split("\n")) {
    let cls = "";
    if (line.startsWith("+")) cls = "add";
    else if (line.startsWith("-")) cls = "del";
    else if (line.startsWith("@@") || line.startsWith("---") || line.startsWith("+++")) cls = "meta";
    pre.appendChild(el("div", cls, line));
  }
  return pre;
}

function renderApproval(item) {
  const card = el("div", "tool approval");
  const header = el("header");
  header.appendChild(el("strong", "", t("approval", { tool: item.tool })));
  if (item.reason) header.appendChild(el("span", "", item.reason));
  card.appendChild(header);
  const body = el("div", "body", JSON.stringify(item.params || {}, null, 2));
  card.appendChild(body);
  const buttons = el("div", "buttons");
  const answers = [[t("allow"), "allow"], [t("deny"), "deny"], [t("always"), "always"]];
  if (item.auto) {
    /* The agent has asked enough times: there is a way out of the questions. */
    answers.push([t("auto"), "auto"]);
  }
  for (const [label, decision] of answers) {
    const button = el("button", decision === "allow" ? "primary" : "", label);
    button.onclick = async () => {
      buttons.innerHTML = "";
      buttons.appendChild(el("span", "", decision === "auto" ? t("auto_on") : t("answered")));
      card.classList.remove("attention");
      if (state.attention === card) state.attention = null;
      try {
        await api(`/api/approvals/${item.id}`, { method: "POST", body: { decision } });
      } catch (error) {
        buttons.appendChild(el("span", "", t("error", { message: error.message })));
      }
    };
    buttons.appendChild(button);
  }
  card.appendChild(buttons);
  target().appendChild(card);
  state.attention = card;
  card.classList.add("attention");
  scrollToCard(card);
  return card;
}

function renderTodos(todos) {
  const turn = target();
  let panel = turn.querySelector(".todos");
  if (!panel) {
    panel = el("div", "todos");
    turn.appendChild(panel);
  }
  panel.innerHTML = "";
  for (const todo of todos || []) {
    panel.appendChild(el("div", todo.status === "completed" ? "done" : "", todo.content || ""));
  }
  scrollToBottom();
}

function render(item) {
  switch (item.kind) {
    case "user_message": {
      if (item.injected) {
        /* The agent told itself to try again: the turn goes on, and what it
           said before is a step. */
        foldAnswer();
        bubble("separator", item.content || "");
        break;
      }
      foldTurn();
      const original = item.original || "";
      const node = bubble("user", original || item.text || item.content);
      for (const url of item.images || []) {
        const image = el("img", "attached");
        image.src = url;
        image.alt = "";
        node.appendChild(image);
      }
      if (original && original !== item.content) {
        /* a hook rewrote the prompt: the browser shows what the user typed, and what the model got */
        const note = el("div", "rewritten", t("rewritten", { text: item.content }));
        target().appendChild(note);
        scrollToBottom();
      }
      state.assistant = null;
      state.answer = null;
      break;
    }
    case "assistant_message": {
      const content = item.content || "";
      hideWorking();
      let node = state.assistant;
      if (node) {
        /* the answer was streamed into this bubble; the message is the whole of it */
        node.textContent = content;
        state.assistant = null;
      } else {
        if (state.answer) {
          /* the agent opens its mouth again: what it said before is a step */
          foldAnswer();
        }
        node = bubble("assistant", content);
      }
      rememberText(node, content);
      openOnClick(node);
      state.answer = node;
      scrollToBottom();
      break;
    }
    case "text_delta": {
      hideWorking();
      if (!state.assistant) {
        state.assistant = bubble("assistant", "");
        openOnClick(state.assistant);
      }
      state.assistant.textContent += item.content;
      rememberText(state.assistant, state.assistant.textContent);
      state.answer = state.assistant;
      scrollToBottom();
      break;
    }
    case "reasoning_delta":
    case "reasoning":
      break;
    case "tool_call":
      hideWorking();
      /* the agent goes on with the turn: what it said before is a step */
      foldAnswer();
      state.cards[item.tool_call_id] = toolCard(item);
      break;
    case "tool_result":
      fillTool(state.cards[item.tool_call_id], item);
      break;
    case "approval_request":
      state.cards[`approval-${item.id}`] = renderApproval(item);
      break;
    case "approval_response": {
      const card = state.cards[`approval-${item.id}`];
      if (card) {
        card.classList.remove("attention");
        card.querySelector(".buttons").innerHTML = "";
        card.querySelector(".buttons").appendChild(
          el("span", "", item.timed_out ? t("no_answer") : t("answered_decision", { decision: item.decision }))
        );
      }
      if (state.attention === card) {
        state.attention = null;
        state.stick = true;
        scrollToBottom(true);
        showLatest();
      }
      break;
    }
    case "todos":
      renderTodos(item.todos);
      break;
    case "state":
      /* The agent is thinking: the dots say so, until it says something. */
      if (item.state === "thinking") showWorking();
      else hideWorking();
      break;
    case "command_output":
      bubble("command", item.text);
      break;
    case "review": {
      const card = el("div", "tool review");
      const header = el("header");
      header.appendChild(el("strong", "", t("review")));
      card.appendChild(header);
      const body = el("div", "body");
      body.appendChild(diffView(item.diff || ""));
      if ((item.untracked || []).length) {
        body.appendChild(el("div", "note", t("untracked", { files: item.untracked.join(", ") })));
      }
      card.appendChild(body);
      target().appendChild(card);
      scrollToBottom();
      break;
    }
    case "error":
      bubble("error", item.error);
      break;
    case "compaction":
      bubble("separator", t("compacted", { tokens: item.tokens }));
      break;
    case "recap":
      bubble("separator", t("recapped"));
      break;
    case "side_conversation":
      bubble("separator", t("side_conversation"));
      break;
    case "verify":
      bubble("separator", t("verified", { failed: (item.failed || []).length }));
      break;
    case "reflection":
      /* A model without a price spends no money: the cost is unknown, not zero. */
      bubble(
        "separator",
        item.priced === false
          ? t("settled_unpriced")
          : t("settled", { cost: (item.cost || 0).toFixed(5) }),
      );
      break;
    case "turn_stopped": {
      /* A turn that was cut off says so: the agent went quiet and the user
         has to know why. */
      hideWorking();
      const note = STOP_NOTES[item.stop_reason];
      if (note) bubble("separator", t(note, { calls: item.calls || 0 }));
      break;
    }
    case "reverted":
      bubble("separator", t("rolled_back", { messages: item.messages }));
      break;
    case "session_switched":
      state.sessionId = item.session_id;
      break;
    case "mode_changed":
      refreshStatus();
      break;
    default:
      break;
  }
  if (item.seq) state.seq = Math.max(state.seq, item.seq);
}

// -- the stream ------------------------------------------------------------

function openStream() {
  if (state.stream) state.stream.close();
  if (!state.sessionId) return;
  const stream = new EventSource(`/api/sessions/${state.sessionId}/stream?since=${state.seq}`);
  state.stream = stream;
  stream.onmessage = (event) => {
    const item = JSON.parse(event.data);
    render(item);
    if (item.kind === "turn_end" || item.kind === "command_end") {
      stream.close();
      state.stream = null;
      openStream();
      refreshStatus();
      loadSessions();
      loadChanges();
    }
  };
  stream.onerror = () => {
    stream.close();
    state.stream = null;
    setTimeout(openStream, 1000);
  };
}

// -- the state of the session ----------------------------------------------

async function refreshStatus() {
  if (!state.sessionId) return;
  try {
    const status = await api(`/api/sessions/${state.sessionId}/status`);
    document.getElementById("status").textContent =
      `${status.model} | ${status.tokens}/${status.window} | ${money(status.cost, status.priced)} | ${status.mode}${status.auto ? " (auto)" : ""} | ${status.state}`;
    const fields = document.getElementById("status-fields");
    if (fields) {
      fields.innerHTML = "";
      for (const [key, value] of Object.entries(status)) {
        fields.appendChild(el("dt", "", t(`field_${key}`)));
        fields.appendChild(el("dd", "", key === "cost" ? money(value, status.priced) : String(value)));
      }
    }
    showMode(status.mode);
  } catch (error) {
    /* the session is gone; the next poll will say so */
  }
}

/* The mode of the session, in the inspector of the chat page. */
function showMode(mode) {
  if (!mode) return;
  state.mode = mode;
  const select = document.getElementById("permission-mode");
  /* The user may be picking a mode: the poll must not pull the box away. */
  if (select && select.value !== mode && !openPicker) select.value = mode;
  const note = document.getElementById("mode-note");
  if (note) note.textContent = t(MODE_NOTES[mode] || "");
}

/* Why a mode did not go through, next to the box that asked for it. */
function showModeError(text) {
  const note = document.getElementById("mode-error");
  if (note) note.textContent = text || "";
}

async function loadChanges() {
  const box = document.getElementById("changes");
  if (!box || !state.sessionId) return;
  try {
    const data = await api(`/api/sessions/${state.sessionId}/changes`);
    box.innerHTML = "";
    for (const change of data.changes) {
      box.appendChild(el("div", "", change.path));
      if (change.diff) box.appendChild(diffView(change.diff));
    }
  } catch (error) {
    /* no changes yet */
  }
}

// -- the sessions ----------------------------------------------------------

/* How many sessions the list shows before it is opened. The rest is behind a
   button: the list of the files under it has to stay visible. */
const SESSIONS_SHOWN = 10;

async function loadSessions() {
  const list = document.getElementById("sessions");
  if (!list) return;
  const data = await api("/api/sessions");
  state.sessions = data.sessions;
  renderSessions();
}

function renderSessions() {
  const list = document.getElementById("sessions");
  if (!list) return;
  list.innerHTML = "";
  for (const session of state.sessionsOpen ? state.sessions : state.sessions.slice(0, SESSIONS_SHOWN)) {
    /* The list shows the first question of the session. The counts are in the
       tooltip: the cost of a model that has no price is not worth showing. */
    const item = el("li", "", session.title);
    item.title = `${session.id}  ${session.turns}t  ${money(session.cost, session.priced)}  ${session.cwd}`;
    if (session.id === state.sessionId) item.classList.add("active");
    item.onclick = () => openSession(session.id);
    list.appendChild(item);
  }
  renderSessionsToggle(list);
}

/* The button that opens the list of the sessions and folds it back. */
function renderSessionsToggle(list) {
  let button = document.getElementById("sessions-toggle");
  if (!button) {
    button = el("button", "toggle");
    button.id = "sessions-toggle";
    button.onclick = () => {
      state.sessionsOpen = !state.sessionsOpen;
      renderSessions();
    };
    list.after(button);
  }
  button.hidden = state.sessions.length <= SESSIONS_SHOWN;
  button.textContent = state.sessionsOpen ? t("sessions_fewer") : t("sessions_more", { count: state.sessions.length });
}

async function openSession(id) {
  state.sessionId = id;
  state.seq = 0;
  state.cards = {};
  state.assistant = null;
  state.answer = null;
  state.current = null;
  state.attention = null;
  state.stick = true;
  messages().innerHTML = "";
  const data = await api(`/api/sessions/${id}/items`);
  for (const item of data.items) render(item);
  scrollToBottom(true);
  openStream();
  refreshStatus();
  loadSessions();
  loadChanges();
}

// -- the files -------------------------------------------------------------

async function listFiles(path) {
  const list = document.getElementById("files");
  const data = await api(`/api/files?path=${encodeURIComponent(path)}&depth=1`);
  list.innerHTML = "";
  for (const entry of data.entries) {
    const item = el("li", entry.is_dir ? "dir" : "", entry.name + (entry.is_dir ? "/" : ""));
    item.onclick = () => {
      if (entry.is_dir) {
        listFiles(entry.path);
      } else {
        showFile(entry.path);
      }
    };
    list.appendChild(item);
  }
  const input = document.getElementById("file-path");
  /* The panel shows where it is: the directory that was listed. */
  if (input && data.path) input.value = data.path;
}

async function showFile(path) {
  const view = document.getElementById("file-view");
  try {
    const file = await api(`/api/file?path=${encodeURIComponent(path)}`);
    view.textContent = file.content;
  } catch (error) {
    view.textContent = t("error", { message: error.message });
  }
  try {
    const data = await api(`/api/diff?path=${encodeURIComponent(path)}`);
    if (data.diff) view.textContent += `\n\n--- diff ---\n${data.diff}`;
  } catch (error) {
    /* no diff */
  }
}

// -- the commands ----------------------------------------------------------

async function loadCommands() {
  const select = document.getElementById("command-list");
  if (!select) return;
  const data = await api("/api/commands");
  select.innerHTML = "";
  for (const command of data.commands) {
    const option = el("option", "", command.usage ? `/${command.name}  ${command.usage}` : `/${command.name}`);
    option.value = `/${command.name}`;
    option.title = command.usage ? `${command.description} — ${command.usage}` : command.description;
    select.appendChild(option);
  }
}

/* The sub agents of the project, with the turns they may really make. */
async function loadAgents() {
  const box = document.getElementById("agents");
  if (!box) return;
  try {
    const data = await api("/api/agents");
    box.innerHTML = "";
    for (const agent of data.agents) {
      const item = el("div", "agent");
      const head = el("div", "agent-head");
      head.appendChild(el("strong", "", agent.name));
      head.appendChild(el("span", "", agent.purpose));
      item.appendChild(head);
      item.appendChild(el("div", "agent-turns", agent.turns ? t("turns", { count: agent.turns }) : t("no_limit")));
      item.appendChild(el("div", "agent-tools", agent.tools.join(", ")));
      if (agent.description) item.appendChild(el("div", "agent-description", agent.description));
      box.appendChild(item);
    }
    if (data.ceiling) box.appendChild(el("p", "note", t("turn_ceiling", { count: data.ceiling })));
  } catch (error) {
    /* there are no sub agents to show */
  }
}

// -- the language -----------------------------------------------------------

const LANGUAGE_KEY = "coder_lang";

/* The text of a language, without leaving the page: the page of that language
   is fetched and put in place, and the strings of the browser are replaced. */
async function switchLanguage(code) {
  const data = await api(`/api/i18n/${encodeURIComponent(code)}`);
  window.STRINGS = data.strings;
  const answer = await fetch(`${location.pathname}?lang=${encodeURIComponent(code)}`);
  const doc = new DOMParser().parseFromString(await answer.text(), "text/html");
  document.title = doc.title;
  document.documentElement.lang = doc.documentElement.lang;
  const fresh = doc.body.cloneNode(true);
  fresh.querySelectorAll("script").forEach((node) => node.remove());
  document.body.replaceChildren(...fresh.childNodes);
  /* The page is new: every choice of it needs a picker of its own again. */
  enhancePickers();
  /* The choice is kept in the browser and in the cookie: the server renders the
     right language the next time, and the browser finds its choice again. */
  document.cookie = `${LANGUAGE_KEY}=${code}; path=/; max-age=31536000; samesite=lax`;
  localStorage.setItem(LANGUAGE_KEY, code);
}

/* The values of the form, so that a change of the language does not throw
   away what was typed. */
function formValues() {
  const values = {};
  for (const node of document.querySelectorAll("input, textarea, select")) {
    if (node.type !== "password" && node.id) values[node.id] = node.value;
  }
  return values;
}

function restoreForm(values) {
  for (const [id, value] of Object.entries(values)) {
    const node = document.getElementById(id);
    if (node) node.value = value;
  }
}

/* The page is drawn again in the new language: the conversation is read from
   the log, the settings are read from the configuration. The values of the
   form are the ones of before the switch, so nothing that was typed is lost. */
async function relocalize(values = {}) {
  if (document.getElementById("messages")) {
    wire();
    await loadCommands().catch(() => {});
    await loadAgents().catch(() => {});
    if (state.sessionId) await openSession(state.sessionId);
    return;
  }
  if (!document.getElementById("permissions-form")) {
    if (document.getElementById("skills-page")) {
      await startSkills();
      restoreForm(values);
    }
    return;
  }
  await startSettings();
  restoreForm(values);
}

async function chooseLanguage(code) {
  try {
    const values = formValues();
    await switchLanguage(code);
    await relocalize(values);
  } catch (error) {
    /* the page stays in the language it has */
  }
}

// -- the look of the pages ----------------------------------------------------

const THEME_KEY = "coder_theme";

/* The look of the pages: the glass of Apple, the plain day, the plain night.
   The attribute on the page is all the browser needs; the cookie is what the
   server reads the next time, so the page comes up in the same look. */
function chooseTheme(theme) {
  document.documentElement.dataset.theme = theme;
  document.cookie = `${THEME_KEY}=${theme}; path=/; max-age=31536000; samesite=lax`;
}

// -- the skills -------------------------------------------------------------

const skillState = { staged: null, force: false };
const listState = { installed: { page: 0 }, builtin: { page: 0 } };
const PAGE = 10;
/* How many skills a list shows at a time. */

function skillButton(label, action) {
  const button = el("button", "", label);
  button.onclick = action;
  return button;
}

async function loadSkills() {
  if (!document.getElementById("skills-installed")) return;
  const data = await api("/api/skills");
  siteState.installed = new Set(data.skills.map((skill) => skill.name));
  showInstalled(data.skills || []);
  showBuiltin(data.builtin || []);
  showRegistries(data.registries || []);
  if (siteState.site) renderSite();
}

/* The installed skills, ten at a time. */
function showInstalled(skills) {
  const box = document.getElementById("skills-installed");
  box.innerHTML = "";
  if (!skills.length) {
    box.appendChild(el("div", "note", t("skills_none")));
    return;
  }
  const state = listState.installed;
  const pages = Math.max(1, Math.ceil(skills.length / PAGE));
  state.page = Math.min(state.page, pages - 1);
  const grid = el("div", "skill-grid");
  for (const skill of skills.slice(state.page * PAGE, (state.page + 1) * PAGE)) {
    const row = el("div", "skill");
    const head = el("div", "skill-head");
    head.appendChild(el("strong", "", skill.name));
    head.appendChild(el("span", "", skill.description));
    row.appendChild(head);
    const meta = el("div", "skill-meta");
    if (skill.source_text) meta.appendChild(el("div", "", t("skills_from", { source: skill.source_text })));
    meta.appendChild(el("div", "", t("skills_files", { count: skill.files })));
    if (skill.sha256) meta.appendChild(el("div", "", `${t("skills_sha256")} ${skill.sha256}`));
    if (!skill.managed) meta.appendChild(el("div", "", t("skills_yours")));
    row.appendChild(meta);
    const buttons = el("div", "row");
    buttons.appendChild(skillButton(t("skills_details"), () => showSkill(skill.name)));
    if (skill.managed) {
      buttons.appendChild(skillButton(t("skills_update"), () => updateSkill(skill.name)));
      buttons.appendChild(skillButton(t("skills_uninstall"), () => removeSkill(skill.name)));
    }
    row.appendChild(buttons);
    grid.appendChild(row);
  }
  box.appendChild(grid);
  box.appendChild(makePager(state, pages, () => showInstalled(skills), "skills"));
}

/* The skills that come with the agent. They are not installed, so there is
   nothing to update and nothing to remove. */
function showBuiltin(skills) {
  const box = document.getElementById("skills-builtin");
  if (!box) return;
  box.innerHTML = "";
  const state = listState.builtin;
  const pages = Math.max(1, Math.ceil(skills.length / PAGE));
  state.page = Math.min(state.page, pages - 1);
  const grid = el("div", "skill-grid");
  for (const skill of skills.slice(state.page * PAGE, (state.page + 1) * PAGE)) {
    const row = el("div", "skill");
    const head = el("div", "skill-head");
    head.appendChild(el("strong", "", skill.name));
    head.appendChild(el("span", "", skill.description));
    row.appendChild(head);
    const meta = el("div", "skill-meta");
    meta.appendChild(el("div", "", t("skills_files", { count: skill.files })));
    row.appendChild(meta);
    const buttons = el("div", "row");
    buttons.appendChild(skillButton(t("skills_details"), () => showSkill(skill.name)));
    row.appendChild(buttons);
    grid.appendChild(row);
  }
  box.appendChild(grid);
  box.appendChild(makePager(state, pages, () => showBuiltin(skills), "skills"));
}

function showRegistries(urls) {
  const box = document.getElementById("skills-registries");
  box.innerHTML = "";
  if (!urls.length) return;
  box.appendChild(el("h2", "", t("skills_registries")));
  const row = el("div", "row");
  for (const url of urls) row.appendChild(skillButton(url, () => browseRegistry(url)));
  box.appendChild(row);
}

async function browseRegistry(url) {
  const box = document.getElementById("skills-registries");
  const message = document.getElementById("skills-message");
  try {
    const data = await api("/api/skills/registry", { method: "POST", body: { url } });
    const old = box.querySelector(".registry-entries");
    if (old) old.remove();
    const entries = el("div", "registry-entries");
    if (!data.skills.length) entries.appendChild(el("div", "note", t("skills_none")));
    for (const skill of data.skills) {
      const row = el("div", "skill");
      const head = el("div", "skill-head");
      head.appendChild(el("strong", "", skill.name));
      head.appendChild(el("span", "", skill.description));
      row.appendChild(head);
      row.appendChild(skillButton(t("skills_use"), () => {
        document.getElementById("skill-source").value = skill.source_text;
      }));
      entries.appendChild(row);
    }
    box.appendChild(entries);
  } catch (error) {
    message.textContent = t("error", { message: error.message });
  }
}

/* What the user is shown before the skill is installed: the whole of the
   SKILL.md, the files that come with it and the warnings about them. */
function openPreview(preview, force) {
  skillState.staged = preview;
  skillState.force = !!force;
  document.getElementById("preview-name").textContent = preview.name;
  const parts = [preview.source_text, t("skills_files", { count: (preview.files || []).length })];
  if (preview.sha256) parts.push(`${t("skills_sha256")} ${preview.sha256}`);
  document.getElementById("preview-meta").textContent = parts.filter(Boolean).join(" · ");
  const warnings = document.getElementById("preview-warnings");
  warnings.innerHTML = "";
  for (const warning of preview.warnings || []) warnings.appendChild(el("div", "warning", `⚠ ${warning}`));
  document.getElementById("preview-body").textContent = preview.body;
  const files = document.getElementById("preview-files");
  files.innerHTML = "";
  for (const file of preview.files || []) files.appendChild(el("div", "", `${file.path} (${file.size} B)`));
  const install = document.getElementById("preview-install");
  install.style.display = preview.stage_id ? "inline-block" : "none";
  const dialog = document.getElementById("skills-preview");
  if (!dialog.open) dialog.showModal();
}

async function showSkill(name) {
  const message = document.getElementById("skills-message");
  try {
    openPreview(await api(`/api/skills/${encodeURIComponent(name)}`), false);
  } catch (error) {
    message.textContent = t("error", { message: error.message });
  }
}

async function updateSkill(name) {
  const message = document.getElementById("skills-message");
  message.textContent = t("skills_downloading");
  try {
    const data = await api("/api/skills/update", { method: "POST", body: { name } });
    if (data.up_to_date) {
      message.textContent = t("skills_up_to_date", { name });
      return;
    }
    message.textContent = "";
    openPreview(data.preview, true);
  } catch (error) {
    message.textContent = t("error", { message: error.message });
  }
}

async function removeSkill(name) {
  if (!(await askDialog(t("skills_uninstall_confirm", { name })))) return;
  const message = document.getElementById("skills-message");
  try {
    await api(`/api/skills/${encodeURIComponent(name)}`, { method: "DELETE" });
    message.textContent = t("skills_removed", { name });
    await loadSkills();
  } catch (error) {
    message.textContent = t("error", { message: error.message });
  }
}

async function installStaged() {
  const message = document.getElementById("skills-message");
  if (!skillState.staged || !skillState.staged.stage_id) return;
  message.textContent = t("skills_downloading");
  try {
    await api("/api/skills/install", {
      method: "POST",
      body: { stage_id: skillState.staged.stage_id, force: skillState.force },
    });
    document.getElementById("skills-preview").close();
    message.textContent = t("skills_installed_ok", { name: skillState.staged.name });
    await loadSkills();
  } catch (error) {
    message.textContent = t("error", { message: error.message });
  }
}

async function startSkills() {
  const message = document.getElementById("skills-message");
  const download = document.getElementById("skills-download");
  document.getElementById("skills-form").onsubmit = async (event) => {
    event.preventDefault();
    const source = document.getElementById("skill-source").value.trim();
    if (!source) return;
    message.textContent = t("skills_downloading");
    download.disabled = true;
    try {
      const preview = await api("/api/skills/preview", { method: "POST", body: { source } });
      message.textContent = "";
      openPreview(preview, false);
    } catch (error) {
      message.textContent = t("error", { message: error.message });
    } finally {
      download.disabled = false;
    }
  };
  document.getElementById("preview-install").onclick = installStaged;
  document.getElementById("preview-cancel").onclick = () => document.getElementById("skills-preview").close();
  document.getElementById("preview-close").onclick = () => document.getElementById("skills-preview").close();
  await loadSkills();
  await loadSites();
}

// -- the sites of skills ----------------------------------------------------

const siteState = { site: null, skills: [], page: 0, size: 6, installed: new Set() };

const DESCRIPTION = 50;
/* How much of a description a card shows. The rest waits for the mouse. */

/* The sites are the tabs of the page: one tab for each repository, and the
   skills of the repository under it. */
async function loadSites() {
  const box = document.getElementById("skills-sites");
  if (!box) return;
  try {
    const data = await api("/api/skills/sites");
    box.innerHTML = "";
    for (const site of data.sites || []) {
      const tab = el("button", "tab", siteName(site));
      tab.dataset.site = site.id;
      tab.style.setProperty("--site-accent", site.accent || "#0071e3");
      tab.onclick = () => showSite(site);
      box.appendChild(tab);
    }
    if ((data.sites || []).length) await showSite(data.sites[0]);
  } catch (error) {
    box.appendChild(el("div", "note", t("error", { message: error.message })));
  }
}

/* The name of a site in the language of the visitor. */
function siteName(site) {
  const name = t(`skills_site_${site.id}_name`);
  return name === `skills_site_${site.id}_name` ? site.repo : name;
}

async function showSite(site, refresh = false) {
  const panel = document.getElementById("skills-site-panel");
  siteState.site = site;
  siteState.page = 0;
  for (const tab of document.querySelectorAll("#skills-sites .tab")) {
    tab.classList.toggle("active", tab.dataset.site === site.id);
  }
  panel.innerHTML = "";
  panel.style.setProperty("--site-accent", site.accent || "#0071e3");
  panel.appendChild(el("div", "note", t("skills_site_loading")));
  try {
    const data = await api(`/api/skills/sites/${encodeURIComponent(site.id)}${refresh ? "?refresh=true" : ""}`);
    siteState.skills = data.skills || [];
    siteState.size = data.page_size || 6;
    renderSite();
  } catch (error) {
    panel.innerHTML = "";
    panel.appendChild(el("div", "note", t("error", { message: error.message })));
  }
}

function renderSite() {
  const panel = document.getElementById("skills-site-panel");
  const site = siteState.site;
  panel.innerHTML = "";

  const head = el("div", "site-head");
  const title = el("div", "site-title");
  title.appendChild(el("span", "site-dot"));
  title.appendChild(el("span", "site-name", siteName(site)));
  const link = el("a", "site-repo", site.repo);
  link.href = site.url;
  link.target = "_blank";
  link.rel = "noreferrer";
  title.appendChild(link);
  head.appendChild(title);
  head.appendChild(el("span", "badge", t("skills_site_count", { count: siteState.skills.length })));
  const sync = skillButton(t("skills_site_sync"), syncSite);
  sync.classList.add("ghost");
  head.appendChild(sync);
  panel.appendChild(head);

  panel.appendChild(el("div", "note", t(`skills_site_${site.id}`)));

  const grid = el("div", "site-cards");
  const items = siteState.skills.slice(siteState.page * siteState.size, (siteState.page + 1) * siteState.size);
  if (!items.length) grid.appendChild(el("div", "note", t("skills_site_empty")));
  for (const skill of items) grid.appendChild(siteCard(skill));
  panel.appendChild(grid);

  const pages = Math.max(1, Math.ceil(siteState.skills.length / siteState.size));
  if (pages > 1) panel.appendChild(sitePager(pages));
}

function siteCard(skill) {
  const card = el("div", "site-card");
  card.appendChild(el("div", "site-avatar", (skill.name || "?").slice(0, 1).toUpperCase()));
  const body = el("div", "site-card-body");
  const title = el("div", "site-card-title");
  title.appendChild(el("strong", "", skill.name));
  if (siteState.installed.has(skill.name)) title.appendChild(el("span", "badge ok", t("skills_site_installed")));
  body.appendChild(title);
  const description = el("div", "site-card-desc", shorten(skill.description || ""));
  description.title = skill.description || "";
  body.appendChild(description);
  body.appendChild(el("code", "site-card-path", skill.path));
  card.appendChild(body);
  const actions = el("div", "site-card-actions");
  actions.appendChild(skillButton(t("skills_site_download"), () => downloadSkill(skill)));
  card.appendChild(actions);
  return card;
}

/* A description that fits in a card. The whole of it waits for the mouse:
   the card carries it as its title. */
function shorten(text) {
  return text.length > DESCRIPTION ? `${text.slice(0, DESCRIPTION)}…` : text;
}

function sitePager(pages) {
  return makePager(siteState, pages, renderSite, "skills_site");
}

/* The pages of a list of skills: the one on the screen, the ones around it
   and the first and the last. A list may hold hundreds of skills: a button
   for every page would be a wall of numbers. */
function makePager(state, pages, redraw, keys) {
  const box = el("div", "pager");
  const prev = skillButton(t(`${keys}_prev`), () => {
    state.page = Math.max(0, state.page - 1);
    redraw();
  });
  prev.disabled = state.page <= 0;
  box.appendChild(prev);
  let last = -1;
  for (const index of pageWindow(pages, state.page)) {
    if (last >= 0 && index > last + 1) box.appendChild(el("span", "note", "…"));
    const button = skillButton(String(index + 1), () => {
      state.page = index;
      redraw();
    });
    if (index === state.page) button.classList.add("active");
    box.appendChild(button);
    last = index;
  }
  const next = skillButton(t(`${keys}_next`), () => {
    state.page = Math.min(pages - 1, state.page + 1);
    redraw();
  });
  next.disabled = state.page >= pages - 1;
  box.appendChild(next);
  box.appendChild(el("span", "note", t(`${keys}_page`, { page: state.page + 1, count: pages })));
  return box;
}

function pageWindow(pages, page) {
  const shown = new Set([0, pages - 1]);
  for (let index = page - 2; index <= page + 2; index++) {
    if (index >= 0 && index < pages) shown.add(index);
  }
  return [...shown].sort((a, b) => a - b);
}

async function syncSite() {
  const message = document.getElementById("skills-message");
  message.textContent = t("skills_site_syncing");
  await showSite(siteState.site, true);
  message.textContent = "";
}

async function downloadSkill(skill) {
  const message = document.getElementById("skills-message");
  message.textContent = t("skills_downloading");
  try {
    const preview = await api("/api/skills/preview", { method: "POST", body: { source: skill.source_text } });
    message.textContent = "";
    openPreview(preview, false);
  } catch (error) {
    message.textContent = t("error", { message: error.message });
  }
}

// -- the images ------------------------------------------------------------

const MAX_IMAGE_BYTES = 5 * 1024 * 1024;
/* The types the server takes. The browser and the server have to agree. */
const IMAGE_TYPES = ["image/png", "image/jpeg", "image/gif", "image/webp"];

/* An image that goes with the next message. The model takes a data url. */
function addImage(file) {
  if (!IMAGE_TYPES.includes(file.type)) {
    bubble("error", t("image_bad_type"));
    return;
  }
  if (file.size > MAX_IMAGE_BYTES) {
    bubble("error", t("image_too_big"));
    return;
  }
  const reader = new FileReader();
  reader.onload = () => {
    state.images.push(String(reader.result));
    showImages();
  };
  reader.readAsDataURL(file);
}

/* The images that are waiting to be sent. */
function showImages() {
  const box = document.getElementById("attachments");
  if (!box) return;
  box.innerHTML = "";
  state.images.forEach((url, index) => {
    const item = el("div", "attachment");
    const image = el("img");
    image.src = url;
    image.alt = "";
    item.appendChild(image);
    const remove = el("button", "remove", t("remove_image"));
    remove.onclick = () => {
      state.images.splice(index, 1);
      showImages();
    };
    item.appendChild(remove);
    box.appendChild(item);
  });
}

// -- the wiring ------------------------------------------------------------

function wire() {
  const box = messages();
  if (box) {
    box.addEventListener("scroll", () => {
      const gap = box.scrollHeight - box.scrollTop - box.clientHeight;
      state.stick = gap < 40;
      showLatest();
    });
  }

  const toLatest = document.getElementById("to-latest");
  if (toLatest) {
    toLatest.onclick = () => {
      state.stick = true;
      scrollToBottom(true);
      showLatest();
    };
  }

  const newSession = document.getElementById("new-session");
  if (newSession) {
    newSession.onclick = async () => {
      const data = await api("/api/sessions", { method: "POST" });
      await openSession(data.id);
    };
  }

  const input = document.getElementById("input");
  const composer = document.getElementById("composer");
  if (composer) {
    composer.onsubmit = async (event) => {
      event.preventDefault();
      const text = input.value.trim();
      const images = state.images.slice();
      if ((!text && !images.length) || !state.sessionId) return;
      input.value = "";
      state.images = [];
      showImages();
      try {
        await api(`/api/sessions/${state.sessionId}/messages`, { method: "POST", body: { text, images } });
      } catch (error) {
        bubble("error", error.message);
      }
    };
  }

  const attach = document.getElementById("attach");
  const attachButton = document.getElementById("attach-image");
  if (attach && attachButton) {
    attachButton.onclick = () => attach.click();
    attach.onchange = () => {
      for (const file of attach.files || []) addImage(file);
      attach.value = "";
    };
  }

  if (input) {
    input.addEventListener("paste", (event) => {
      /* The items carry what was copied: a picture of a web page comes as an
         item of its own, not as a file. */
      const items = Array.from((event.clipboardData || {}).items || []).filter((item) => item.kind === "file");
      const files = items.map((item) => item.getAsFile()).filter(Boolean);
      if (!files.length) return;
      event.preventDefault();
      files.forEach(addImage);
    });
  }

  const runCommand = document.getElementById("run-command");
  if (runCommand) {
    runCommand.onclick = () => {
      const select = document.getElementById("command-list");
      input.value = select.value;
      document.getElementById("composer").requestSubmit();
    };
  }

  const review = document.getElementById("review");
  if (review) {
    review.onclick = async () => {
      if (!state.sessionId) return;
      try {
        await api(`/api/sessions/${state.sessionId}/review`, { method: "POST" });
      } catch (error) {
        bubble("error", error.message);
      }
    };
  }

  const interrupt = document.getElementById("interrupt");
  if (interrupt) {
    interrupt.onclick = async () => {
      if (state.sessionId) await api(`/api/sessions/${state.sessionId}/interrupt`, { method: "POST" });
    };
  }

  const denseButton = document.getElementById("dense-toggle");
  if (denseButton) {
    denseButton.onclick = () => setDense(!state.dense);
  }
  showDense();

  const listButton = document.getElementById("list-files");
  if (listButton) {
    listButton.onclick = () => {
      const path = document.getElementById("file-path").value || ".";
      listFiles(path).catch((error) => bubble("error", error.message));
    };
  }

  /* The button that brings the panel of the files back to the directory the
     agent works in: the paths the panel shows are absolute. */
  const homeButton = document.getElementById("files-home");
  if (homeButton) {
    homeButton.onclick = () => {
      const input = document.getElementById("file-path");
      if (input) input.value = ".";
      listFiles(".").catch((error) => bubble("error", error.message));
    };
  }

  const modeSelect = document.getElementById("permission-mode");
  if (modeSelect) {
    modeSelect.onchange = async () => {
      const mode = modeSelect.value;
      const previous = state.mode;
      if (!state.sessionId) {
        modeSelect.value = previous || "default";
        return;
      }
      if (mode === "bypass" && !(await askDialog(t("bypass_confirm")))) {
        modeSelect.value = previous || "default";
        return;
      }
      try {
        await api(`/api/sessions/${state.sessionId}/mode`, {
          method: "POST",
          body: { mode, confirm: mode === "bypass" },
        });
        showModeError("");
        showMode(mode);
      } catch (error) {
        modeSelect.value = previous || "default";
        showModeError(error.status === 403 ? t("write_denied") : t("mode_failed", { message: error.message }));
        bubble("error", error.message);
      }
    };
  }
}

// -- the settings ----------------------------------------------------------

function splitLines(text) {
  return (text || "")
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
}

async function showLayerStatus() {
  // The state of the model layer: the versions, the keys, the files.
  const layer = await api("/api/config/model/status").catch(() => null);
  if (!layer) return;
  const set = (id, value) => {
    const element = document.getElementById(id);
    if (element) element.textContent = value;
  };
  const packageInfo = layer.package || {};
  set("layer-package", `${packageInfo.name || ""} ${packageInfo.version || ""}`.trim());
  const litellm = layer.litellm || {};
  set("layer-litellm", litellm.installed ? litellm.version : t("not_installed"));
  set("layer-python", layer.python || "");
  const aliases = layer.aliases || {};
  if (aliases.path) {
    set("layer-aliases", aliases.ok ? `${aliases.path} (${(aliases.aliases || []).length})` : `${aliases.path}: ${aliases.error}`);
  } else {
    set("layer-aliases", t("not_set"));
  }
  const keys = (layer.keys || []).map((key) => `${key.provider} (${key.env})`);
  set("layer-keys", keys.length ? keys.join(", ") : t("not_set"));
  showLayerModels(layer.models || []);
}

function layerKeyText(model) {
  // The key itself never comes to the browser: only whether there is one.
  if (!model.api_key_set) return t("not_set");
  const source = model.key_source === "settings" ? t("key_settings") : t("key_env", { env: model.key_env || "" });
  return `${t("key_set", { hint: model.api_key_hint || "" })} ${source}`;
}

function layerStateText(model) {
  // The state is the answer of the last try-out of the model: green, red, or gray.
  if (model.state === "ok") return ["✔", "ok"];
  if (model.state === "fail") return ["×", "bad"];
  return ["-", "none"];
}

function showLayerModels(models) {
  const body = document.getElementById("layer-models");
  if (!body) return;
  body.textContent = "";
  for (const model of models) {
    const row = body.insertRow();
    for (const value of [model.name || "", model.model_name || "", model.api_base || "", layerKeyText(model)]) {
      row.insertCell().textContent = value;
    }
    const [mark, kind] = layerStateText(model);
    const cell = row.insertCell();
    cell.className = `state ${kind}`;
    cell.textContent = mark;
  }
}

async function startSettings() {
  const data = await api("/api/config");
  const permissions = data.permissions || {};
  document.getElementById("config-path").textContent = data.user_config_path;

  document.getElementById("permission-mode").value = permissions.mode || "default";
  document.getElementById("deny-paths").value = (permissions.deny_paths || []).join("\n");
  document.getElementById("include-dirs").value = (permissions.include_dirs || []).join("\n");
  document.getElementById("network").value = permissions.network || "allow";
  const permissionSource = document.getElementById("source-mode");
  if (permissionSource) {
    permissionSource.textContent = t("from", { source: (permissions.source || {}).mode || "defaults" });
  }
  const networkSource = document.getElementById("source-network");
  if (networkSource) {
    networkSource.textContent = t("from", { source: (permissions.source || {}).network || "defaults" });
  }
  const serverNote = document.getElementById("server-mode-note");
  if (serverNote) {
    serverNote.textContent = permissions.server_mode
      ? t("server_mode", { mode: permissions.server_mode })
      : "";
  }

  showLayerStatus();

  document.getElementById("permissions-form").onsubmit = async (event) => {
    event.preventDefault();
    const note = document.getElementById("permissions-message");
    try {
      const answer = await api("/api/config/permissions", {
        method: "PUT",
        body: {
          mode: document.getElementById("permission-mode").value,
          deny_paths: splitLines(document.getElementById("deny-paths").value),
          include_dirs: splitLines(document.getElementById("include-dirs").value),
          network: document.getElementById("network").value,
        },
      });
      note.textContent = t("saved", { path: answer.path });
      startSettings();
    } catch (error) {
      note.textContent = t("error", { message: error.message });
    }
  };
}

// -- the models ------------------------------------------------------------

function showModels(data) {
  // The configurations of the layer: the one in effect is marked.
  const body = document.getElementById("models-list");
  if (!body) return;
  document.getElementById("models-file").textContent = data.path || "";
  body.textContent = "";
  for (const model of data.models || []) {
    const row = body.insertRow();
    for (const value of [model.name || "", model.model_name || "", model.api_base || "", layerKeyText(model)]) {
      row.insertCell().textContent = value;
    }
    const cell = row.insertCell();
    if (model.active) {
      cell.className = "state ok";
      cell.textContent = t("model_in_effect");
    } else {
      const [mark, kind] = layerStateText(model);
      cell.className = `state ${kind}`;
      cell.textContent = mark;
    }
    const action = row.insertCell();
    if (model.name && !model.active) {
      // The choice is a name in the file of the agent: the layer resolves it
      // when the model is called.
      const button = el("button", "", t("model_use"));
      button.onclick = () => activateModel(model.name);
      action.appendChild(button);
    }
  }
}

async function activateModel(name) {
  // The name goes into the file of the agent. The file of the layer is not
  // written: the layer resolves the name when the model is called.
  const note = document.getElementById("models-message");
  try {
    const data = await api("/api/config/model/active", { method: "PUT", body: { name } });
    showModels(data);
    setMainModel(data.active || "");
    note.textContent = t("model_chosen", { name });
  } catch (error) {
    note.textContent = t("error", { message: error.message });
  }
}

function setMainModel(name) {
  // The main model of the routing is the model in effect: it follows the
  // choice of the user above.
  if (mainName) mainName.textContent = name;
}

async function startModels() {
  showModels(await api("/api/config/models"));
  showRouting(await api("/api/config/routing"));
  document.getElementById("routing-form").onsubmit = async (event) => {
    event.preventDefault();
    const note = document.getElementById("routing-message");
    const routing = {};
    for (const purpose of purposes) {
      const select = document.getElementById(`purpose-${purpose}`);
      if (select && select.value) routing[purpose] = select.value;
    }
    const review = document.getElementById("review-model");
    try {
      const answer = await api("/api/config/routing", {
        method: "PUT",
        body: { routing, review_model: review ? review.value : "" },
      });
      note.textContent = t("saved", { path: answer.path });
      showRouting(answer);
    } catch (error) {
      note.textContent = t("error", { message: error.message });
    }
  };
}

let purposes = [];
// The purposes the routing knows. The page fills them in.

let mainName = null;
// The name of the model in effect, in the routing table. It follows the model
// the user picked with "use this one".

function modelSelect(models, unknown, selected) {
  // The page offers the configurations of the layer. A name that is in the
  // routing and is not one of them is shown all the same, marked as unknown,
  // so that it is not lost silently: the layer resolves the name when the
  // model is called.
  const select = el("select", "");
  const fallback = el("option", "", t("model_default"));
  fallback.value = "";
  /* An option without a value of its own takes its text as its value: the
     label of this one would go to the server instead of no name at all. */
  select.appendChild(fallback);
  for (const name of models) select.appendChild(el("option", "", name));
  for (const name of unknown) {
    const option = el("option", "", t("model_unknown", { name }));
    option.value = name;
    /* The mark is for the eye: the name that goes to the server is the name. */
    select.appendChild(option);
  }
  select.value = selected || "";
  return select;
}

function showRouting(data) {
  // The purposes of the routing, and the model of the review below them.
  const body = document.getElementById("routing-list");
  if (!body) return;
  purposes = data.purposes || [];
  mainName = null;
  body.textContent = "";
  for (const purpose of purposes) {
    const row = body.insertRow();
    row.insertCell().textContent = t("purpose_label", { purpose, note: t("purpose_" + purpose) });
    if (purpose === "main") {
      /* The main model is the model in effect: it is not routed, so it has no
         dropdown of its own. It follows the model the user picked above. */
      const cell = row.insertCell();
      mainName = el("span", "", data.active || "");
      cell.appendChild(mainName);
      cell.appendChild(el("div", "note", t("routing_main_note")));
      continue;
    }
    const select = modelSelect(data.models || [], data.unknown || [], (data.routing || {})[purpose]);
    select.id = `purpose-${purpose}`;
    row.insertCell().appendChild(select);
  }
  const row = body.insertRow();
  row.insertCell().textContent = t("review_model");
  const review = modelSelect(data.models || [], data.unknown || [], data.review_model);
  review.id = "review-model";
  row.insertCell().appendChild(review);
  enhancePickers(body);
  const note = document.getElementById("routing-main-note");
  if (note) {
    note.textContent = data.ignored_main ? t("routing_main_ignored", { name: data.ignored_main }) : "";
  }
}

async function start() {
  wire();
  await loadCommands().catch(() => {});
  await loadAgents().catch(() => {});
  await loadSessions().catch(() => {});
  try {
    const data = await api("/api/sessions", { method: "POST" });
    await openSession(data.id);
  } catch (error) {
    /* Without a session the page may read but not write: say so, or the
       visitor thinks the page is broken. */
    showModeError(t("write_denied"));
  }
  /* The panel of the files shows the directory the agent works in right away:
     the visitor does not have to ask for it first. */
  await listFiles(".").catch(() => {});
  setInterval(refreshStatus, 2000);
}

document.addEventListener("DOMContentLoaded", async () => {
  /* Every choice of the page opens its list in the middle of the screen. */
  enhancePickers();
  /* The choice of the visitor about the steps of a turn is remembered in the
     browser: it wins over the one the configuration says. */
  const savedDense = localStorage.getItem(DENSE_KEY);
  if (savedDense !== null) state.dense = savedDense === "1";
  /* The language of the visitor is remembered in the browser: it wins over the
     one the server rendered, so a refresh does not change it back. */
  const saved = localStorage.getItem(LANGUAGE_KEY);
  if (saved && saved !== document.documentElement.lang) {
    await switchLanguage(saved).catch(() => {});
  }
  if (document.getElementById("messages")) start();
  if (document.getElementById("permissions-form")) startSettings();
  if (document.getElementById("skills-page")) startSkills();
  if (document.getElementById("models-page")) startModels();
});
