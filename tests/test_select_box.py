"""The page's own drop-down list (v0.8.19).

Every <select> of the page was the browser's: dark since v0.8.18, but
open it was drawn by the browser, and a long item was cut short on a
phone. selectBox() draws a button and a list like the page's menus, by
WAI-ARIA's select-only combobox pattern, and keeps the value in the
real <select>, hidden — a form reads it by name, .value and change work
as before, and a value set from outside reaches the button.

The page runs in node on a small DOM of this test's own: elements with
children and parents, attributes, focus and blur, events that bubble,
and a <select> whose value lives in its options, as a browser's does.

Run with:  python -m unittest discover -s tests
"""

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from web_source import APP, NODE, STYLE, function, page_script  # noqa: E402

MINI_DOM = r"""
let focused = null;
let clock = 1000000;
Date.now = () => clock;
class El {
  constructor(tag) {
    this.tag = tag; this.tagName = tag.toUpperCase();
    this.kids = []; this.attrs = {}; this.listeners = {}; this.style = {}; this.dataset = {};
    this.parentNode = null; this.cls = new Set(); this.scrollTop = 0;
    this.clientHeight = 0; this.offsetHeight = 0; this.offsetWidth = 0; this.scrollHeight = 0;
  }
  get children() {
    const k = this.kids.filter((c) => c instanceof El);
    const c = { length: k.length, item: (i) => k[i] || null, [Symbol.iterator]: () => k[Symbol.iterator]() };
    k.forEach((v, i) => { c[i] = v; });
    return c;
  }
  get classList() {
    const c = this.cls;
    return { add: (...x) => x.forEach((k) => c.add(k)), remove: (...x) => x.forEach((k) => c.delete(k)),
             contains: (k) => c.has(k), toggle: (k, on) => ((on === undefined ? !c.has(k) : on) ? c.add(k) : c.delete(k)) };
  }
  get className() { return [...this.cls].join(" "); }
  set className(v) { this.cls = new Set(String(v).split(/\s+/).filter(Boolean)); }
  get id() { return this.attrs.id || ""; }
  set id(v) { this.attrs.id = String(v); }
  get name() { return this.attrs.name || ""; }
  setAttribute(k, v) { this.attrs[k] = String(v); if (k === "selected") this.picked = true; }
  getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  removeAttribute(k) { delete this.attrs[k]; }
  hasAttribute(k) { return k in this.attrs; }
  get disabled() { return "disabled" in this.attrs; }
  set disabled(v) { if (v) this.attrs.disabled = ""; else delete this.attrs.disabled; }
  get value() { return this.own !== undefined ? this.own : this.attrs.value || ""; }
  set value(v) { this.own = String(v); }
  get checked() { return this.tick !== undefined ? this.tick : "checked" in this.attrs; }
  set checked(v) { this.tick = !!v; }
  append(...nodes) {
    for (const n of nodes) {
      if (typeof n !== "object") { this.kids.push({ text: String(n) }); continue; }
      if (n.parentNode) n.remove();
      n.parentNode = this;
      this.kids.push(n);
    }
  }
  replaceChildren(...nodes) { this.kids.forEach((c) => { c.parentNode = null; }); this.kids = []; this.append(...nodes); }
  remove() {
    if (!this.parentNode) return;
    const kids = this.parentNode.kids;
    kids.splice(kids.indexOf(this), 1);
    this.parentNode = null;
  }
  get textContent() { return this.kids.map((c) => (c.text !== undefined ? c.text : c.textContent)).join(""); }
  set textContent(v) { this.replaceChildren(); if (String(v)) this.kids.push({ text: String(v) }); }
  addEventListener(type, fn) { (this.listeners[type] = this.listeners[type] || []).push(fn); }
  dispatchEvent(ev) {
    const e = { type: ev.type, bubbles: ev.bubbles, target: ev.target || this, key: ev.key, altKey: !!ev.altKey,
                ctrlKey: false, metaKey: false, defaultPrevented: false, stopped: false };
    e.preventDefault = () => { e.defaultPrevented = true; };
    e.stopPropagation = () => { e.stopped = true; };
    for (let at = this; at; at = e.bubbles && !e.stopped ? at.parentNode : null) {
      for (const fn of at.listeners[e.type] || []) fn(e);
    }
    return e;
  }
  click() { if (!this.disabled) this.dispatchEvent({ type: "click", bubbles: true }); }
  key(k, alt) { return this.dispatchEvent({ type: "keydown", bubbles: true, key: k, altKey: alt }); }
  focus() {
    // a browser focuses nothing that is disabled or out of the page
    if (this.disabled || focused === this || !this.isConnected) return;
    const was = focused;
    focused = this;
    if (was) was.dispatchEvent({ type: "blur" });
  }
  contains(o) { for (let at = o; at; at = at.parentNode) if (at === this) return true; return false; }
  closest(sel) {
    for (let at = this; at; at = at.parentNode) if (at.matches && at.matches(sel)) return at;
    return null;
  }
  matches(sel) {
    return sel.split(",").map((s) => s.trim()).some((s) =>
      s.includes(" ") ? this.matches(s.split(/\s+/).pop()) &&
        (() => { const up = s.split(/\s+/).slice(0, -1).join(" ");
                 for (let at = this.parentNode; at; at = at.parentNode) if (at.matches && at.matches(up)) return true;
                 return false; })()
      : /^[a-z]+$/.test(s) ? this.tag === s
      : /^(\.[\w-]+)+$/.test(s) ? s.slice(1).split(".").every((c) => this.cls.has(c))
      : /^\[role="(.+)"\]$/.test(s) ? this.attrs.role === s.match(/^\[role="(.+)"\]$/)[1]
      : /^\[name="(.+)"\]$/.test(s) ? this.attrs.name === s.match(/^\[name="(.+)"\]$/)[1]
      : s === "[tabindex]" ? "tabindex" in this.attrs : false);
  }
  get all() { return this.kids.filter((c) => c instanceof El).flatMap((c) => [c, ...c.all]); }
  querySelector(sel) { return this.all.find((c) => c.matches(sel)) || null; }
  querySelectorAll(sel) { return this.all.filter((c) => c.matches(sel)); }
  get nextElementSibling() { const k = this.parentNode.kids; return k[k.indexOf(this) + 1] || null; }
  get previousElementSibling() { const k = this.parentNode.kids; return k[k.indexOf(this) - 1] || null; }
  get isConnected() { let at = this; while (at.parentNode) at = at.parentNode; return at === body; }
  getBoundingClientRect() { return this.rect || { left: 20, top: 100, bottom: 130, right: 160, width: 140 }; }
  get elements() {
    return new Proxy({}, { get: (_, name) => {
      const found = this.all.filter((c) => c.attrs.name === name && c.tag !== "option");
      if (found.length > 1) return { value: (found.find((c) => c.checked) || {}).value };
      return found[0];
    } });
  }
}
class Select extends El {
  get options() { return this.kids.filter((c) => c.tag === "option"); }
  get value() { const o = this.options.find((c) => c.picked) || this.options[0]; return o ? o.attrs.value : ""; }
  set value(v) { this.options.forEach((c) => { c.picked = c.attrs.value === String(v); }); }
  get selectedIndex() { return this.options.findIndex((c) => c.attrs.value === this.value); }
  set selectedIndex(i) { this.options.forEach((c, j) => { c.picked = j === i; }); }
}
const body = new El("body");
const docStub = document;
__define("document", new Proxy({
  createElement: (tag) => (tag === "select" ? new Select(tag) : new El(tag)),
  body,
  get activeElement() { return focused; },
}, { get: (target, key) => (key in target ? target[key] : docStub[key]) }));
__define("innerHeight", 800);
__define("innerWidth", 1000);
const page = new El("div");
body.append(page);
"""

BOX = MINI_DOM + r"""
const label = new El("span");
const changes = [];
const native = [];
const OPTIONS = [{ value: "a", label: "Alpha" }, { value: "b", label: "Beta", hint: "the second" },
                 { value: "c", label: "Gamma" }, { value: "d", label: "Beth" }];
const box = selectBox({ options: OPTIONS, value: "b", label, name: "pick", onChange: (v) => changes.push(v) });
page.append(box);
const button = box.button, select = box.select;
select.addEventListener("change", () => native.push(select.value));
const list = () => body.all.find((c) => c.attrs.role === "listbox") || null;
const options = () => (list() ? list().kids : []);
const state = () => ({
  open: button.getAttribute("aria-expanded"), inBody: !!list(),
  active: button.getAttribute("aria-activedescendant"),
  lit: options().findIndex((o) => o.cls.has("active")),
  value: select.value, shown: button.children[0].textContent, focus: focused === button,
});
const out = {};
out.aria = {
  role: button.getAttribute("role"), popup: button.getAttribute("aria-haspopup"),
  expanded: button.getAttribute("aria-expanded"), controls: button.getAttribute("aria-controls"),
  labelledby: button.getAttribute("aria-labelledby"), labelId: label.id, buttonId: button.id,
  hidden: [select.hasAttribute("hidden"), select.getAttribute("aria-hidden"), select.getAttribute("tabindex")],
  name: select.name, shown: button.children[0].textContent, chevron: button.children[1].textContent,
  order: box.kids.map((c) => c.tag),
};
button.focus();
// a click opens…
button.click();
out.clicked = state();
out.listAria = {
  id: list().id, role: list().getAttribute("role"), labelledby: list().getAttribute("aria-labelledby"),
  options: options().map((o) => [o.getAttribute("role"), o.getAttribute("aria-selected"), o.id]),
  ticks: options().map((o) => o.children[0].textContent),
  hint: options()[1].children[1].kids.map((c) => c.textContent),
  minWidth: list().style.minWidth, maxHeight: list().style.maxHeight,
};
// …and closes
button.click();
out.clickedAgain = state();
// Enter opens, ↓ moves, Enter picks
button.key("Enter");
out.enter = state();
button.key("ArrowDown");
out.down = state();
button.key("Enter");
out.picked = { ...state(), changes: [...changes], native: [...native] };
// Space opens, Esc closes without a change — and goes no further
button.key(" ");
out.space = state();
const esc = button.key("Escape");
out.escape = { ...state(), stopped: esc.stopped, changes: changes.length };
// Alt+↓ opens; End, Home, ↑ at the top
button.key("ArrowDown", true);
out.altDown = state();
button.key("End");
out.end = state().lit;
button.key("Home");
out.home = state().lit;
button.key("ArrowUp");
out.upAtTop = state().lit;
// Tab picks the active one and lets the focus go on
const tab = button.key("Tab");
out.tab = { ...state(), prevented: tab.defaultPrevented, changes: [...changes] };
// letters: "b" from Alpha finds Beta, "beth" typed on finds Beth
button.key("b");
out.b = state();
clock += 100; button.key("e");
clock += 100; button.key("t");
clock += 100; button.key("h");
out.beth = state().lit;
// after a pause "b" again starts anew and goes on from Beth to Beta,
// and "b" once more to Beth
clock += 2000; button.key("b");
out.bAgain = state().lit;
clock += 100; button.key("b");
out.bTwice = state().lit;
button.key("Escape");
// a click on an item picks it
button.click();
options()[2].click();
out.itemClick = { ...state(), changes: [...changes] };
// a press elsewhere closes; one inside the list does not
button.click();
closeOpenSelect({ target: options()[0] });
out.pressInside = state().open;
closeOpenSelect({ target: page });
out.pressOutside = state();
// the focus going elsewhere closes it
button.click();
const other = new El("button");
page.append(other);
other.focus();
out.blurred = state().open;
// a value set from outside reaches the button
select.value = "d";
out.external = button.children[0].textContent;
select.selectedIndex = 0;
out.externalIndex = button.children[0].textContent;
// one list open at a time
const second = selectBox({ options: OPTIONS, value: "a", label: "Second" });
page.append(second);
button.click();
second.button.click();
out.oneAtATime = { first: state().open, second: second.button.getAttribute("aria-expanded"),
                   lists: body.all.filter((c) => c.attrs.role === "listbox").length,
                   ariaLabel: second.button.getAttribute("aria-label") };
second.close(false);
__done(out);
"""

DISABLED = MINI_DOM + r"""
const box = selectBox({ options: [{ value: "x", label: "X" }, { value: "y", label: "Y" }], value: "y",
                        label: "Paper", disabled: true });
page.append(box);
const out = {};
box.button.click();
box.button.key("Enter");
out.off = { disabled: box.button.disabled, cls: box.cls.has("disabled"),
            open: box.button.getAttribute("aria-expanded"), shown: box.button.children[0].textContent };
box.select.disabled = false;
box.button.click();
out.on = { disabled: box.button.disabled, cls: box.cls.has("disabled"), open: box.button.getAttribute("aria-expanded") };
__done(out);
"""

PLACE = MINI_DOM + r"""
const out = {};
for (const [name, rect] of [["down", { left: 20, top: 100, bottom: 130, right: 160, width: 140 }],
                            ["up", { left: 900, top: 700, bottom: 730, right: 1040, width: 140 }]]) {
  const box = selectBox({ options: [{ value: "1", label: "One" }, { value: "2", label: "Two" }], value: "1",
                          label: name });
  page.append(box);
  box.button.rect = rect;
  // the list's own height, as the browser lays it out
  const realAppend = body.append.bind(body);
  body.append = (...nodes) => { nodes.forEach((n) => { n.scrollHeight = 300; n.offsetWidth = 200; }); realAppend(...nodes); };
  box.button.click();
  const list = body.all.find((c) => c.attrs.role === "listbox");
  out[name] = { up: list.cls.has("select-up"), top: list.style.top, left: list.style.left,
                maxHeight: list.style.maxHeight, minWidth: list.style.minWidth };
  body.append = realAppend;
  box.close(false);
}
__done(out);
"""

EXPORT = MINI_DOM + r"""
els.exportBody = new El("div");
els.exportDialog = new El("div");
els.exportTitle = new El("h2");
page.append(els.exportDialog);
els.exportDialog.append(els.exportTitle, els.exportBody);
renderExportDialog({ ...exportChoices(), format: "pdf", paper: "A3", orientation: "portrait" });
const form = els.exportBody.children[0];
const out = { first: exportPicked(form) };
const boxes = form.all.filter((c) => c.attrs.role === "combobox");
out.boxes = boxes.map((b) => [b.children[0].textContent, b.nextElementSibling.name]);
// the paper changed with the keys: the form reads it
boxes[0].focus();
boxes[0].key("Enter");
boxes[0].key("Home");
boxes[0].key("Enter");
out.after = exportPicked(form);
// the window drawn again (a new language): the focus back on the list
redrawExportDialog();
out.refocused = focused && focused.attrs.role === "combobox" ? focused.nextElementSibling.name : null;
__done(out);
"""


REDRAW = MINI_DOM + r"""
const home = new El("div");
home.id = "account-body";
page.append(home);
let made = 0;
function draw(value) {
  made++;
  const box = selectBox({ options: [{ value: "a", label: "A" }, { value: "b", label: "B" }], value,
                          label: "Format", className: "time-format", onChange: (v) => draw(v) });
  home.replaceChildren(new El("p"), box);
  return box;
}
const first = draw("a");
first.button.focus();
first.button.key("Enter");
first.button.key("ArrowDown");
first.button.key("Enter");
const now = home.kids[1];
__done({ made, focusOnNew: focused === now.button, value: now.select.value, oldGone: !first.button.isConnected });
"""


def run(code):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "page.js"
        # in a block of its own: the test's names do not meet the page's
        path.write_text(page_script("{\n" + code + "\n}"), encoding="utf-8")
        done = subprocess.run([NODE, str(path)], capture_output=True, text=True,
                              timeout=60, check=True)
    return json.loads(done.stdout.strip().splitlines()[-1])


@unittest.skipUnless(NODE, "node is not installed")
class SelectBoxTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = run(BOX)

    def test_aria_of_the_button_and_the_hidden_select(self):
        aria = self.out["aria"]
        self.assertEqual((aria["role"], aria["popup"], aria["expanded"]), ("combobox", "listbox", "false"))
        self.assertEqual(aria["controls"], aria["buttonId"] + "-list")
        self.assertEqual(aria["labelledby"], aria["labelId"] + " " + aria["buttonId"])
        self.assertTrue(aria["labelId"])
        self.assertEqual(aria["hidden"], [True, "true", "-1"])
        self.assertEqual(aria["name"], "pick")
        self.assertEqual((aria["shown"], aria["chevron"]), ("Beta", "▾"))
        # the button first: a <label> around the box gives its clicks to it
        self.assertEqual(aria["order"], ["button", "select"])

    def test_the_list(self):
        clicked, listed = self.out["clicked"], self.out["listAria"]
        self.assertEqual((clicked["open"], clicked["inBody"], clicked["lit"]), ("true", True, 1))
        self.assertEqual(clicked["active"], listed["options"][1][2])
        self.assertEqual(listed["id"], self.out["aria"]["controls"])
        self.assertEqual(listed["role"], "listbox")
        self.assertEqual(listed["labelledby"], self.out["aria"]["labelId"])
        self.assertEqual([o[:2] for o in listed["options"]],
                         [["option", "false"], ["option", "true"], ["option", "false"], ["option", "false"]])
        self.assertEqual(listed["ticks"], ["", "✓", "", ""])
        self.assertEqual(listed["hint"], ["Beta", "the second"])
        self.assertEqual(listed["minWidth"], "140px")
        self.assertEqual(listed["maxHeight"], "400px")

    def test_a_click_closes_it_again(self):
        again = self.out["clickedAgain"]
        self.assertEqual((again["open"], again["inBody"], again["active"]), ("false", False, None))

    def test_enter_arrows_enter(self):
        self.assertEqual(self.out["enter"]["open"], "true")
        self.assertEqual(self.out["down"]["lit"], 2)
        picked = self.out["picked"]
        self.assertEqual((picked["open"], picked["value"], picked["shown"], picked["focus"]),
                         ("false", "c", "Gamma", True))
        self.assertEqual(picked["changes"], ["c"])
        self.assertEqual(picked["native"], ["c"])

    def test_space_opens_escape_closes_unchanged(self):
        self.assertEqual(self.out["space"]["open"], "true")
        escape = self.out["escape"]
        self.assertEqual((escape["open"], escape["value"], escape["changes"]), ("false", "c", 1))
        # the export window's own Esc does not see it
        self.assertTrue(escape["stopped"])

    def test_alt_down_end_home(self):
        self.assertEqual(self.out["altDown"]["open"], "true")
        self.assertEqual((self.out["end"], self.out["home"], self.out["upAtTop"]), (3, 0, 0))

    def test_tab_picks_and_goes_on(self):
        tab = self.out["tab"]
        self.assertEqual((tab["open"], tab["value"], tab["prevented"]), ("false", "a", False))
        self.assertEqual(tab["changes"], ["c", "a"])

    def test_letters_find_an_item(self):
        self.assertEqual((self.out["b"]["open"], self.out["b"]["lit"]), ("true", 1))
        self.assertEqual(self.out["beth"], 3)
        self.assertEqual(self.out["bAgain"], 1)
        self.assertEqual(self.out["bTwice"], 3)

    def test_a_click_on_an_item(self):
        item = self.out["itemClick"]
        self.assertEqual((item["open"], item["value"], item["shown"], item["focus"]), ("false", "c", "Gamma", True))
        self.assertEqual(item["changes"], ["c", "a", "c"])

    def test_a_press_elsewhere_and_the_focus_leaving(self):
        self.assertEqual(self.out["pressInside"], "true")
        self.assertEqual((self.out["pressOutside"]["open"], self.out["pressOutside"]["value"]), ("false", "c"))
        self.assertEqual(self.out["blurred"], "false")

    def test_a_value_from_outside(self):
        self.assertEqual(self.out["external"], "Beth")
        self.assertEqual(self.out["externalIndex"], "Alpha")

    def test_one_open_at_a_time(self):
        self.assertEqual(self.out["oneAtATime"],
                         {"first": "false", "second": "true", "lists": 1, "ariaLabel": "Second"})


@unittest.skipUnless(NODE, "node is not installed")
class RedrawTest(unittest.TestCase):
    def test_the_focus_follows_the_list_drawn_anew(self):
        self.assertEqual(run(REDRAW), {"made": 2, "focusOnNew": True, "value": "b", "oldGone": True})


@unittest.skipUnless(NODE, "node is not installed")
class DisabledTest(unittest.TestCase):
    def test_grey_and_shut(self):
        out = run(DISABLED)
        self.assertEqual(out["off"], {"disabled": True, "cls": True, "open": "false", "shown": "Y"})
        self.assertEqual(out["on"], {"disabled": False, "cls": False, "open": "true"})


@unittest.skipUnless(NODE, "node is not installed")
class PlaceTest(unittest.TestCase):
    def test_down_or_up(self):
        out = run(PLACE)
        down, up = out["down"], out["up"]
        self.assertFalse(down["up"])
        self.assertEqual((down["top"], down["left"], down["minWidth"]), ("134px", "20px", "140px"))
        self.assertEqual(down["maxHeight"], "400px")
        # 70 px below, 692 above: over the button, inside the window
        self.assertTrue(up["up"])
        self.assertEqual(up["top"], "396px")
        self.assertEqual(up["left"], "796px")
        self.assertEqual(up["maxHeight"], "400px")


@unittest.skipUnless(NODE, "node is not installed")
class ExportTest(unittest.TestCase):
    def test_the_form_gets_the_values(self):
        out = run(EXPORT)
        self.assertEqual((out["first"]["paper"], out["first"]["orientation"]), ("A3", "portrait"))
        self.assertEqual(out["boxes"], [["A3", "export-paper"], ["Portrait", "export-orientation"]])
        self.assertEqual(out["after"]["paper"], "A4")
        self.assertEqual(out["after"]["orientation"], "portrait")
        self.assertEqual(out["refocused"], "export-paper")


class SourceTest(unittest.TestCase):
    def test_every_list_goes_through_the_helper(self):
        helper = function("selectBox")
        rest = APP.replace(helper, "")
        self.assertEqual(re.findall(r'h\("select"|createElement\("select"\)', rest), [])
        self.assertEqual(len(re.findall(r'h\("select"', helper)), 1)
        # the time format, the fonts, two roles, the export window's lists
        self.assertGreaterEqual(len(re.findall(r"selectBox\(\{", rest)), 5)

    def test_no_style_for_the_browser_s_select_left(self):
        rules = re.sub(r"/\*.*?\*/", "", STYLE, flags=re.S)
        for selector in (".form select", ".who select", ".device-select select"):
            self.assertNotIn(selector, rules)

    def test_the_look(self):
        rules = re.sub(r"/\*.*?\*/", "", STYLE, flags=re.S)
        lst = rules[rules.index(".select-list {"):]
        lst = lst[:lst.index("}")]
        for decl in ("position: fixed;", "overflow-y: auto;", "background: var(--bg-panel);",
                     "font-family: var(--font-ui);"):
            self.assertIn(decl, lst)
        self.assertIn(".select-option { min-height: 44px;", rules)
        self.assertIn(".select-option.active {", rules)
        self.assertIn(".select-button:disabled", rules)


if __name__ == "__main__":
    unittest.main()
