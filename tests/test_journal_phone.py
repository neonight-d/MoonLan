"""The journal's filters on a phone: one row, scrolled sideways (v0.8.19).

"More ▾" (v0.8.18) left an empty place at the right of a phone's row,
and a finger is used to scrolling sideways. Up to 720 px — the phone's
own media query, the one of the tab bar — the row has all eight filters
again, without the menu; it does not wrap, it scrolls under the finger
with no bar seen, and a soft fade marks an edge with more filters
beyond it. On a computer the row is v0.8.18's. Crossing 720 px draws it
again, the choice kept and the menu closed.

Run with:  python -m unittest discover -s tests
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_lag_fold import DOM  # noqa: E402
from web_source import NODE, STYLE, page_script  # noqa: E402

SETUP = r"""
let phone = __PHONE__;
__define("matchMedia", (query) => ({
  matches: query === PHONE_MEDIA ? phone : false, media: query,
  addEventListener() {}, removeEventListener() {},
}));
let focused = null;
const deep = (el) => (el.children || []).flatMap((c) => (typeof c === "object" ? [c, ...deep(c)] : []));
const made = (tag) => {
  const el = fake(tag);
  el.focus = () => { focused = el; };
  el.contains = (other) => other === el || deep(el).includes(other);
  el.getBoundingClientRect = () => ({ left: 300, right: 360, top: 40, bottom: 64 });
  el.isConnected = true;
  return el;
};
const docStub = document;
__define("document", new Proxy({
  createElement: made,
  get activeElement() { return focused; },
}, { get: (target, key) => (key in target ? target[key] : docStub[key]) }));
const items = () => deep(els.journalMenu).filter((el) => (el.getAttribute("role") || "").startsWith("menuitem"));
els.journalFilters = made("div");
els.journalMenu = made("div");
els.journalMenu.classList.add("hidden");
els.journalMenu.querySelectorAll = () => items();
els.journalMenu.querySelector = (sel) =>
  sel.includes("aria-checked") ? items().find((el) => el.getAttribute("aria-checked") === "true") || null
  : items()[0] || null;
const box = els.journalFilters;
"""

PAGE = SETUP + r"""

function row() {
  const buttons = box.children;
  return {
    labels: buttons.map((b) => b.textContent),
    groups: buttons.map((b) => b.dataset.group || null),
    pressed: buttons.filter((b) => b.getAttribute("aria-pressed") === "true").map((b) => b.dataset.group),
    popups: buttons.filter((b) => b.getAttribute("aria-haspopup")).length,
    menuOpen: !els.journalMenu.classList.contains("hidden"),
    fade: ["fade-left", "fade-right"].filter((c) => box.classList.contains(c)),
  };
}
const last = () => box.children[box.children.length - 1];
// the row laid out: 8 buttons of 70 px in a 300 px row
function layout() {
  box.children.forEach((b, i) => { b.offsetLeft = i * 75; b.offsetWidth = 70; });
  box.clientWidth = 300;
  if (box.scrollLeft === undefined) box.scrollLeft = 0;
  box.scrollWidth = phone ? box.children.length * 75 - 5 : 300;
}

const out = {};
renderJournalFilters();
layout();
journalRowFade();
out.first = row();
if (!phone) __done(out);
else phoneRow();
function phoneRow() {
// the row scrolled by the finger: both edges, then the end
box.scrollLeft = 120; journalRowFade();
out.middle = row().fade;
box.scrollLeft = box.scrollWidth - box.clientWidth; journalRowFade();
out.end = row().fade;
// the chosen one, far right, brought into sight when the journal opens
box.scrollLeft = 0;
journalGroup = "settings";
renderJournalFilters();
layout();
// a browser's children: an HTMLCollection, no array methods
const kids = box.children;
box.children = { length: kids.length, [Symbol.iterator]: () => kids[Symbol.iterator]() };
kids.forEach((k, i) => { box.children[i] = k; });
showChosenJournalFilter();
box.children = kids;
out.shown = { scrollLeft: box.scrollLeft, pressed: row().pressed };
// a chosen one already in sight is not moved
box.scrollLeft = 40;
journalGroup = "devices";
renderJournalFilters();
layout();
showChosenJournalFilter();
out.kept = box.scrollLeft;
// a press on a filter of the row
box.children.find((b) => b.dataset.group === "users").click();
out.pressedUsers = { pressed: row().pressed, stored: localStorage.getItem("moonlan-journal-group") };
__done(out);
}
"""

CROSS = SETUP.replace("__PHONE__", "false") + r"""
const row = () => ({
  groups: box.children.map((b) => b.dataset.group || "more"),
  labels: box.children.map((b) => b.textContent),
  pressed: box.children.filter((b) => b.getAttribute("aria-pressed") === "true").map((b) => b.dataset.group),
  menuOpen: !els.journalMenu.classList.contains("hidden"),
  fade: ["fade-left", "fade-right"].filter((c) => box.classList.contains(c)),
});
const out = {};
// a filter from the menu on a computer, the menu open
journalGroup = "map";
renderJournalFilters();
box.children[box.children.length - 1].click();
out.computer = row();
// the window narrowed past 720 px: the page's own handler
phone = true;
box.scrollWidth = 600; box.clientWidth = 300; box.scrollLeft = 0;
phoneModeChanged();
out.phone = row();
// and widened again
phone = false;
phoneModeChanged();
out.back = row();
__done(out);
"""


def run(code, phone=None, kept=None):
    if phone is not None:
        code = code.replace("__PHONE__", "true" if phone else "false")
    script = page_script(DOM + code)
    if kept is not None:
        script = script.replace(
            "\nconst __DATA",
            "\nlocalStorage.setItem(\"moonlan-journal-group\", %s);\nconst __DATA" % json.dumps(kept), 1)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "page.js"
        path.write_text(script, encoding="utf-8")
        done = subprocess.run([NODE, str(path)], capture_output=True, text=True,
                              timeout=60, check=True)
    return json.loads(done.stdout.strip().splitlines()[-1])


ALL = ["all", "alarms", "devices", "ping", "addresses", "map", "users", "settings"]


@unittest.skipUnless(NODE, "node is not installed")
class PhoneRowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = run(PAGE, phone=True)

    def test_eight_buttons_and_no_menu(self):
        first = self.out["first"]
        self.assertEqual(first["groups"], ALL)
        self.assertEqual(first["labels"][:4], ["All", "Alarms", "Devices", "Ping"])
        self.assertEqual(first["popups"], 0)
        self.assertEqual(first["pressed"], ["all"])
        self.assertFalse(first["menuOpen"])

    def test_the_fade_follows_the_scroll(self):
        self.assertEqual(self.out["first"]["fade"], ["fade-right"])
        self.assertEqual(self.out["middle"], ["fade-left", "fade-right"])
        self.assertEqual(self.out["end"], ["fade-left"])

    def test_the_chosen_one_is_brought_into_sight(self):
        shown = self.out["shown"]
        self.assertEqual(shown["pressed"], ["settings"])
        # its right edge (7 × 75 + 70 = 595) inside the 300 px row
        self.assertGreaterEqual(shown["scrollLeft"] + 300, 595)
        self.assertEqual(self.out["kept"], 40)

    def test_a_press_is_kept(self):
        self.assertEqual(self.out["pressedUsers"], {"pressed": ["users"], "stored": "users"})

    def test_kept_from_the_computer_s_menu(self):
        out = run(PAGE, phone=True, kept="addresses")
        self.assertEqual(out["first"]["pressed"], ["addresses"])
        self.assertEqual(out["first"]["groups"], ALL)

    def test_a_computer_has_v0_8_18_s_row(self):
        out = run(PAGE, phone=False)
        first = out["first"]
        self.assertEqual(first["groups"], ["all", "alarms", "devices", "ping", None])
        self.assertEqual(first["labels"][-1], "More ▾")
        self.assertEqual(first["popups"], 1)
        self.assertEqual(first["fade"], [])


@unittest.skipUnless(NODE, "node is not installed")
class CrossingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = run(CROSS)

    def test_narrowed_with_a_filter_from_the_menu(self):
        computer, phone = self.out["computer"], self.out["phone"]
        self.assertTrue(computer["menuOpen"])
        self.assertEqual(computer["labels"][-1], "Map ▾")
        self.assertEqual(phone["groups"], ALL)
        self.assertEqual(phone["pressed"], ["map"])
        self.assertFalse(phone["menuOpen"])
        self.assertEqual(phone["fade"], ["fade-right"])

    def test_widened_again(self):
        back = self.out["back"]
        self.assertEqual(back["groups"], ["all", "alarms", "devices", "ping", "map"])
        self.assertEqual(back["labels"][-1], "Map ▾")
        self.assertEqual(back["pressed"], ["map"])
        self.assertEqual(back["fade"], [])


class StyleTest(unittest.TestCase):
    def phone_rules(self):
        body = STYLE[STYLE.index("@media (max-width: 720px)"):]
        return body[body.index("#journal-filters {"):]

    def test_the_phone_s_row_scrolls_without_a_bar(self):
        rule = self.phone_rules()
        rule = rule[:rule.index("}")]
        for decl in ("flex-wrap: nowrap;", "overflow-x: auto;", "scrollbar-width: none;"):
            self.assertIn(decl, rule)
        self.assertIn("html.webkit-scrollbars #journal-filters::-webkit-scrollbar { display: none; }", STYLE)

    def test_the_fades(self):
        rules = self.phone_rules()
        for name in ("fade-right", "fade-left", "fade-left.fade-right"):
            block = rules[rules.index(f"#journal-filters.{name} {{"):]
            block = block[:block.index("}")]
            with self.subTest(name):
                self.assertIn("mask-image: linear-gradient(", block)

    def test_the_computer_s_row_still_wraps(self):
        rule = STYLE[STYLE.index(".journal-filters {"):]
        rule = rule[:rule.index("}")]
        self.assertIn("flex-wrap: wrap;", rule)
        self.assertNotIn("overflow-x", rule)


if __name__ == "__main__":
    unittest.main()
