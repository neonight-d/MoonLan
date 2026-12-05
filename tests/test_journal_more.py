"""The journal's filters on a computer: all eight buttons, wrapping (v0.8.20).

v0.8.18 put four filters in a menu behind "More ▾", and with a wider
font (Noto) "More ▾" itself went to a second line. Now a computer shows
all eight as buttons, in their order, and the row wraps: a button that
does not fit goes on to the next line whole. No menu is left — no
button with one, no #journal-menu, no words for it. A filter kept from
v0.8.18's menu ("Map", "Users"…) comes back as its pressed button. A
phone keeps its one scrolled row (test_journal_phone).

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
from test_lag_fold import DOM  # noqa: E402
from web_source import APP, I18N, INDEX, NODE, STYLE, page_script, strings  # noqa: E402

PAGE = r"""
let focused = null;
const deep = (el) => (el.children || []).flatMap((c) => (typeof c === "object" ? [c, ...deep(c)] : []));
const made = (tag) => {
  const el = fake(tag);
  el.focus = () => { focused = el; };
  el.contains = (other) => other === el || deep(el).includes(other);
  el.isConnected = true;
  return el;
};
const docStub = document;
__define("document", new Proxy({
  createElement: made,
  get activeElement() { return focused; },
}, { get: (target, key) => (key in target ? target[key] : docStub[key]) }));
els.journalFilters = made("div");
const box = els.journalFilters;
const row = () => ({
  labels: box.children.map((b) => b.textContent),
  groups: box.children.map((b) => b.dataset.group),
  pressed: box.children.filter((b) => b.getAttribute("aria-pressed") === "true").map((b) => b.dataset.group),
  popups: box.children.filter((b) => b.getAttribute("aria-haspopup") !== null).length,
  focus: focused && focused.dataset.group,
});
const out = { kept: journalGroup };
renderJournalFilters();
out.restored = row();
for (const l of ["en", "ru"]) {
  lang = l;
  renderJournalFilters();
  out[l] = row();
}
lang = "en";
// a press: pressed, kept, the focus on it through the row drawn again
box.children.find((b) => b.dataset.group === "users").focus();
box.children.find((b) => b.dataset.group === "users").click();
out.pressed = { ...row(), stored: localStorage.getItem("moonlan-journal-group") };
__done(out);
"""


def run(kept=None):
    script = page_script(DOM + PAGE)
    if kept is not None:
        # before app.js reads it, as a reload finds it
        script = script.replace(
            "\nconst __DATA",
            "\nlocalStorage.setItem(\"moonlan-journal-group\", %s);\nconst __DATA" % json.dumps(kept),
            1)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "page.js"
        path.write_text(script, encoding="utf-8")
        done = subprocess.run([NODE, str(path)], capture_output=True, text=True,
                              timeout=60, check=True)
    return json.loads(done.stdout.strip().splitlines()[-1])


ALL = ["all", "alarms", "devices", "ping", "addresses", "map", "users", "settings"]


@unittest.skipUnless(NODE, "node is not installed")
class RowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = run()

    def test_eight_buttons_in_both_languages(self):
        en, ru = self.out["en"], self.out["ru"]
        self.assertEqual(en["labels"], ["All", "Alarms", "Devices", "Ping", "Addresses", "Map", "Users",
                                        "Settings"])
        self.assertEqual(ru["labels"], ["Все", "Тревоги", "Устройства", "Пинг", "Адреса", "Карта",
                                        "Пользователи", "Настройки"])
        for seen in (en, ru):
            self.assertEqual(seen["groups"], ALL)
            self.assertEqual(seen["pressed"], ["all"])
            self.assertEqual(seen["popups"], 0)

    def test_a_press_is_kept_and_keeps_the_focus(self):
        pressed = self.out["pressed"]
        self.assertEqual(pressed["pressed"], ["users"])
        self.assertEqual(pressed["stored"], "users")
        self.assertEqual(pressed["focus"], "users")

    def test_a_filter_of_v0_8_18_s_menu_comes_back_pressed(self):
        for kept in ("map", "users", "addresses", "settings"):
            with self.subTest(kept):
                out = run(kept)
                self.assertEqual(out["kept"], kept)
                self.assertEqual(out["restored"]["pressed"], [kept])
                self.assertEqual(out["restored"]["groups"], ALL)
        # a filter that is not one any more: all
        self.assertEqual(run("nonsense")["restored"]["pressed"], ["all"])


class SourceTest(unittest.TestCase):
    def test_no_menu_left(self):
        for word in ("journalMoreFilters", "journal-menu", "journalMenu", "journal-more-filters",
                     "journalMoreButton", "JOURNAL_MAIN"):
            with self.subTest(word):
                self.assertNotIn(word, APP)
                self.assertNotIn(word, I18N)
                self.assertNotIn(word, INDEX)
        for lang in ("en", "ru"):
            self.assertNotIn("journalMoreFilters", strings(lang))

    def test_show_more_at_the_bottom_stays(self):
        # the next page's button is another one
        self.assertIn('id="journal-more"', INDEX)
        self.assertTrue(strings("en")["journalMore"])

    def test_the_row_wraps_whole_buttons_and_does_not_scroll(self):
        rule = STYLE[STYLE.index(".journal-filters {"):]
        rule = rule[:rule.index("}")]
        self.assertIn("flex-wrap: wrap;", rule)
        self.assertNotIn("overflow-x", rule)
        button = STYLE[STYLE.index(".journal-filters button {"):]
        button = button[:button.index("}")]
        self.assertIn("white-space: nowrap;", button)
        self.assertEqual(re.findall(r"\.journal-more-filters", STYLE), [])


if __name__ == "__main__":
    unittest.main()
