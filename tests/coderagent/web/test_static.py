"""The stylesheet of the web interface.

The sidebar is a grid. Its column has to stay pinned to the width of the
sidebar: a long title in the list of the sessions must not widen the column,
or the button above it grows with it and its label leaves the column.
"""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

CSS = Path(__file__).parents[3] / "src" / "coderagent" / "web" / "static" / "app.css"
JS = Path(__file__).parents[3] / "src" / "coderagent" / "web" / "static" / "app.js"
MACROS = Path(__file__).parents[3] / "src" / "coderagent" / "web" / "templates" / "macros.html"

OPTIONS = """
const fs = require("fs");
const src = fs.readFileSync(process.argv[process.argv.length - 1], "utf8");
const start = src.indexOf("function modelSelect(");
const rest = src.slice(start);
const stop = rest.match(/\\r?\\n\\}\\r?\\n/);
const code = rest.slice(0, stop.index + stop[0].length);
const el = (tag, className, text) => ({
  tag, textContent: text, value: text, kids: [],
  appendChild(child) { this.kids.push(child); return child; },
});
const t = (key, args = {}) =>
  key === "model_default" ? "the model of the session" : `${args.name} (not a configuration of the layer)`;
const build = eval(code + "; modelSelect");
const select = build(["a/model"], ["other/model"], "other/model");
const values = select.kids.map((option) => option.value);
const fail = (what) => { throw new Error(what); };
if (values[0] !== "") fail("the first option names a model: " + values[0]);
if (values[1] !== "a/model") fail("a configuration lost its name: " + values[1]);
if (values[2] !== "other/model") fail("the mark went into the value: " + values[2]);
if (select.value !== "other/model") fail("the selection is not the name: " + select.value);
"""
"""The dropdown of the routing, read as the browser reads it."""


def test_the_options_of_the_routing_carry_names_and_not_labels():
    """An option without a value of its own takes its text as its value.

    The first option names no model at all, and a name that is marked as
    unknown still carries its name: a label would go to the server instead.
    """
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not there")
    answer = subprocess.run([node, "-e", OPTIONS, str(JS)], capture_output=True, text=True)

    assert answer.returncode == 0, answer.stderr


ROUTING = """
const fs = require("fs");
const src = fs.readFileSync(process.argv[process.argv.length - 1], "utf8");
const take = (name) => {
  const start = src.indexOf("function " + name + "(");
  const rest = src.slice(start);
  const stop = rest.match(/\\r?\\n\\}\\r?\\n/);
  return rest.slice(0, stop.index + stop[0].length);
};
const el = (tag, className, text) => ({
  tag, className, textContent: text, value: text, kids: [],
  appendChild(child) { this.kids.push(child); return child; },
});
const t = (key) => key;
const cell = () => ({
  textContent: "", kids: [],
  appendChild(child) { this.kids.push(child); return child; },
});
const body = {
  rows: [],
  set textContent(value) { this.rows = []; },
  get textContent() { return ""; },
  insertRow() {
    const cells = [];
    const row = { cells, insertCell() { const c = cell(); cells.push(c); return c; } };
    this.rows.push(row);
    return row;
  },
};
const document = {
  getElementById(id) { return id === "routing-list" ? body : null; },
  createElement(tag) { return el(tag, ""); },
};
const code = "let purposes = []; let mainName = null;\\n" + take("modelSelect") + "\\n" + take("showRouting");
const build = eval(code + "; ({ showRouting })");
build.showRouting({
  purposes: ["main", "cheap"],
  routing: { cheap: "cheap/model" },
  active: "main/model",
  models: ["cheap/model"],
  unknown: [],
  review_model: "",
});
const fail = (what) => { throw new Error(what); };
const main = body.rows[0].cells[1];
if (main.kids.some((kid) => kid.tag === "select")) fail("the main model has a dropdown of its own");
if (!main.kids.some((kid) => kid.textContent === "main/model")) fail("the main model is not the one in effect");
const cheap = body.rows[1].cells[1].kids.find((kid) => kid.tag === "select");
if (!cheap) fail("the purpose cheap has no dropdown");
if (cheap.id !== "purpose-cheap") fail("the dropdown of cheap has no name: " + cheap.id);
"""
"""The routing of the purposes, read as the browser reads it."""


def test_the_main_model_of_the_routing_has_no_dropdown():
    """The main model is the model in effect: the page offers no choice for it."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not there")
    answer = subprocess.run([node, "-e", ROUTING, str(JS)], capture_output=True, text=True)

    assert answer.returncode == 0, answer.stderr


def test_a_function_of_the_page_is_defined_once():
    """A function that is defined twice: the second one wins and the first is dead code."""
    names = re.findall(r"^(?:async )?function (\w+)\(", JS.read_text(encoding="utf-8"), re.MULTILINE)

    assert not {name for name in names if names.count(name) > 1}


LAYER = """
const fs = require("fs");
const src = fs.readFileSync(process.argv[process.argv.length - 1], "utf8");
const take = (name) => {
  const start = src.indexOf("function " + name + "(");
  const rest = src.slice(start);
  const stop = rest.match(/\\r?\\n\\}\\r?\\n/);
  return rest.slice(0, stop.index + stop[0].length);
};
const button = { onclick: null };
const document = { getElementById: (id) => (id === "open-layer" ? button : null) };
const code = take("wireLayer");
const build = eval(code + "; wireLayer");
build();
const fail = (what) => { throw new Error(what); };
if (!button.onclick) fail("the button of the model layer was not wired");
"""
"""The button of the model layer, read as the browser reads it."""


def test_the_button_of_the_model_layer_is_wired():
    """The button of the layer opens the page of the layer: it has to be wired
    when the page is drawn."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not there")
    answer = subprocess.run([node, "-e", LAYER, str(JS)], capture_output=True, text=True)

    assert answer.returncode == 0, answer.stderr


def test_the_button_of_the_model_layer_is_wired_on_every_page():
    """The button is in the top bar, so it is on every page: every page wires
    it. The chat page alone does not wire it, or the button is dead on the
    pages of the models, the skills and the settings."""
    text = JS.read_text(encoding="utf-8")
    boot = text[text.index('document.addEventListener("DOMContentLoaded"') :]

    assert "wireLayer()" in boot


def test_the_column_of_the_sidebar_is_pinned():
    assert "grid-template-columns: minmax(0, 1fr)" in CSS.read_text(encoding="utf-8")


def test_the_lists_of_the_sidebar_can_shrink():
    text = CSS.read_text(encoding="utf-8")
    assert "#sessions { flex: 0 1 auto; min-height: 0; min-width: 0;" in text
    assert "#files { flex: 0 1 auto; min-height: 60px; max-height: 22vh; min-width: 0;" in text


def test_the_input_is_below_the_conversation(make_client):
    """The input is a region of its own: the markup puts it under the messages."""
    page = make_client().get("/").text

    assert 'class="stream"' in page
    assert page.index('id="messages"') < page.index('id="composer"')


def test_the_input_keeps_the_room_it_needs():
    """The input never shrinks: a short window takes the room from the messages."""
    text = CSS.read_text(encoding="utf-8")

    assert "flex: 0 0 auto;" in text
    assert ".messages { flex: 1 1 auto; min-height: 0; overflow: auto;" in text


ENTER = """
const fs = require("fs");
const src = fs.readFileSync(process.argv[process.argv.length - 1], "utf8");
const start = src.indexOf("function enterSends(");
const rest = src.slice(start);
const stop = rest.match(/\\r?\\n\\}\\r?\\n/);
const code = rest.slice(0, stop.index + stop[0].length);
const build = eval(code + "; enterSends");
const fail = (what) => { throw new Error(what); };
const field = (text) => ({
  value: text,
  selectionStart: text.length,
  selectionEnd: text.length,
  setRangeText(what, start, end, mode) {
    this.value = this.value.slice(0, start) + what + this.value.slice(end);
    this.selectionStart = this.selectionEnd = this.value.length;
  },
  dispatchEvent() {},
});
const key = (over) => Object.assign({ key: "Enter", ctrlKey: false, altKey: false, shiftKey: false, isComposing: false, preventDefault() {} }, over);
let sent = 0;
const composer = { requestSubmit() { sent += 1; } };
const input = field("a question");
build(key({}), input, composer);
if (sent !== 1) fail("the enter key did not send the message");
if (input.value !== "a question") fail("the enter key wrote in the field");
const broken = field("a question");
build(key({ ctrlKey: true }), broken, composer);
if (sent !== 1) fail("the ctrl+enter sent the message");
if (broken.value !== "a question\\n") fail("the ctrl+enter did not break the line: " + broken.value);
const other = field("a question");
build(key({ altKey: true }), other, composer);
if (sent !== 1) fail("the alt+enter sent the message");
if (other.value !== "a question\\n") fail("the alt+enter did not break the line: " + other.value);
const writing = field("a question");
build(key({ isComposing: true }), writing, composer);
if (sent !== 1) fail("the enter key of a writing word sent the message");
if (writing.value !== "a question") fail("the enter key of a writing word wrote in the field");
"""
"""The keys of the input, read as the browser reads them."""


def test_the_enter_key_sends_the_message_and_the_ctrl_enter_breaks_the_line():
    """The enter key sends the question. The ctrl+enter and the alt+enter break
    the line: the browser would send the form on the ctrl+enter."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not there")
    answer = subprocess.run([node, "-e", ENTER, str(JS)], capture_output=True, text=True)

    assert answer.returncode == 0, answer.stderr


BUBBLES = """
const fs = require("fs");
const src = fs.readFileSync(process.argv[process.argv.length - 1], "utf8");
const take = (name) => {
  const start = src.indexOf("function " + name + "(");
  const rest = src.slice(start);
  const stop = rest.match(/\\r?\\n\\}\\r?\\n/);
  return rest.slice(0, stop.index + stop[0].length);
};
const el = (tag, className, text) => ({
  tag, className, textContent: text, kids: [],
  appendChild(child) { this.kids.push(child); return child; },
});
const t = (key) => key;
const box = { kids: [], appendChild(child) { this.kids.push(child); return child; } };
const target = () => box;
const scrollToBottom = () => {};
const code = take("bubble");
const build = eval(code + "; bubble");
build("user", "a question");
build("assistant", "an answer");
const fail = (what) => { throw new Error(what); };
if (box.kids.length !== 2) fail("a bubble did not get its row: " + box.kids.length);
const asked = box.kids[0];
const answered = box.kids[1];
if (asked.kids[0].className !== "mark") fail("the question has no mark on its left");
if (asked.kids[1].className !== "bubble user") fail("the question is not the bubble of the user");
if (answered.kids[0].className !== "bubble assistant") fail("the answer is not the bubble of the agent");
if (answered.kids[1].className !== "mark") fail("the answer has no mark on its right");
"""
"""The bubbles of the conversation, read as the browser reads them."""


def test_the_question_is_on_the_left_and_the_answer_on_the_right():
    """The conversation looks like the messengers: a mark on the outside of each side."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not there")
    answer = subprocess.run([node, "-e", BUBBLES, str(JS)], capture_output=True, text=True)

    assert answer.returncode == 0, answer.stderr


def test_the_bubbles_have_the_colours_of_the_messengers():
    """The question leans blue, the answer of the agent leans brown."""
    text = CSS.read_text(encoding="utf-8")

    assert "--bubble-user: light-dark(" in text
    assert "--bubble-ai: light-dark(" in text
    assert ".chat.user { justify-content: flex-start; }" in text
    assert ".chat.assistant { justify-content: flex-end; }" in text


MODE_ERROR = """
const fs = require("fs");
const src = fs.readFileSync(process.argv[process.argv.length - 1], "utf8");
const take = (name) => {
  const start = src.indexOf("function " + name + "(");
  const rest = src.slice(start);
  const stop = rest.match(/\\r?\\n\\}\\r?\\n/);
  return rest.slice(0, stop.index + stop[0].length);
};
const notes = { "mode-note": { textContent: "" }, "mode-error": { textContent: "" } };
const document = { getElementById: (id) => notes[id] || null };
const code = take("showModeError");
const build = eval(code + "; showModeError");
build("the reason");
const fail = (what) => { throw new Error(what); };
if (notes["mode-error"].textContent !== "the reason") fail("the reason did not reach the note of the error");
if (notes["mode-note"].textContent !== "") fail("the reason went into the note of the mode: the poll wipes it");
"""
"""The reason a mode did not go through, read as the browser reads it."""


def test_the_reason_a_mode_did_not_go_through_stays():
    """The reason has a note of its own: the poll writes the note of the mode
    every two seconds, and would wipe the reason away."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not there")
    answer = subprocess.run([node, "-e", MODE_ERROR, str(JS)], capture_output=True, text=True)

    assert answer.returncode == 0, answer.stderr


def test_the_dropdowns_are_the_ones_of_the_browser():
    """A dropdown stays a dropdown: the page draws no list of its own, so the
    list of the choices opens under the field. The note of a choice stays in
    the title of the option."""
    js = JS.read_text(encoding="utf-8")
    css = CSS.read_text(encoding="utf-8")
    markup = MACROS.read_text(encoding="utf-8")

    assert "picker" not in js
    assert ".picker" not in css
    assert "<select" in markup
    assert 'title="{{ strings.mode_default }}"' in markup


DIALOG = """
const fs = require("fs");
const src = fs.readFileSync(process.argv[process.argv.length - 1], "utf8");
const take = (name) => {
  const start = src.indexOf("function " + name + "(");
  const rest = src.slice(start);
  const stop = rest.match(/\\r?\\n\\}\\r?\\n/);
  return rest.slice(0, stop.index + stop[0].length);
};
class Node {
  constructor(tag) {
    this.tag = tag;
    this.kids = [];
    this.style = {};
    this.attrs = {};
    this.listeners = {};
    this.textContent = "";
    this.value = "";
  }
  appendChild(child) { this.kids.push(child); child.parent = this; return child; }
  remove() {
    if (!this.parent) return;
    this.parent.kids = this.parent.kids.filter((kid) => kid !== this);
  }
  setAttribute(name, value) { this.attrs[name] = value; }
  getAttribute(name) { return this.attrs[name]; }
  addEventListener(name, fn) { (this.listeners[name] = this.listeners[name] || []).push(fn); }
  focus() {}
}
const mk = (tag, className, text) => {
  const node = new Node(tag);
  node.className = className;
  node.textContent = text === undefined ? "" : text;
  return node;
};
const body = new Node("body");
const document = { body, createElement: (tag) => mk(tag, ""), activeElement: null };
const window = { STRINGS: { cancel: "Cancel", confirm: "Confirm" } };
const code = take("el") + take("t") + take("askDialog");
const build = eval(code + "; askDialog");
const fail = (what) => { throw new Error(what); };
(async () => {
  const answer = build("Remove the skill?");
  const overlay = body.kids[body.kids.length - 1];
  if (overlay.className !== "dialog-overlay") fail("the question does not open in the overlay");
  const card = overlay.kids[0];
  if (card.className !== "dialog-card") fail("the question is not a card: " + card.className);
  if (card.kids[0].textContent !== "Remove the skill?") fail("the question did not reach the card");
  const row = card.kids[1];
  if (row.kids[0].textContent !== "Cancel") fail("there is no way out of the question");
  if (row.kids[1].textContent !== "Confirm") fail("the answer is not there");
  card.kids[1].kids[0].onclick();
  if ((await answer) !== false) fail("the answer of the visitor did not go back");
  if (body.kids.length !== 0) fail("the question did not close");
  const second = build("Turn it on?");
  body.kids[body.kids.length - 1].kids[0].kids[1].kids[1].onclick();
  if ((await second) !== true) fail("the answer of the visitor did not go back");
})();
"""
"""The question of the page, read as the browser reads it."""


def test_the_question_of_the_page_is_its_own():
    """The little box of the browser is not the page: the page asks in a card of
    its own, in the middle of the screen."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not there")
    answer = subprocess.run([node, "-e", DIALOG, str(JS)], capture_output=True, text=True)

    assert answer.returncode == 0, answer.stderr


def test_the_page_asks_in_its_own_boxes():
    """The boxes of the browser sit in the corner of the screen and look like the
    system: the page draws its own."""
    assert "window.confirm" not in JS.read_text(encoding="utf-8")
    assert "window.alert" not in JS.read_text(encoding="utf-8")


def rule(text: str, name: str) -> str:
    """The one rule of the stylesheet."""
    start = text.index(f"{name} {{")

    return text[start : text.index("}", start)]


def test_the_question_of_the_page_is_in_the_middle():
    """The question is over the whole screen and in the middle of it."""
    text = CSS.read_text(encoding="utf-8")

    assert "position: fixed;" in rule(text, ".dialog-overlay")
    assert "place-items: center;" in rule(text, ".dialog-overlay")
    assert "margin: auto;" in rule(text, "dialog")
