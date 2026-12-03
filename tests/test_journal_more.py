"""The journal's filters: four buttons and "More ▾" (v0.8.18).

Eight filters did not fit the journal's row, and its sideways scroll
was hidden — nobody on a computer found the last three. "All",
"Alarms", "Devices" and "Ping" stay buttons; "Addresses", "Map",
"Users" and "Settings" are in a menu behind "More ▾", the page's kind
of menu. A filter picked from it names the button and presses it; a
main filter gives the button its own name back. The choice is kept in
the browser as before, and one from the menu comes back on its button.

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
from web_source import INDEX, NODE, STYLE, page_script, strings  # noqa: E402

PAGE = r"""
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
const key = (k) => ({ key: k, preventDefault() {}, stopPropagation() {} });

function row() {
  const buttons = els.journalFilters.children;
  const more = buttons[buttons.length - 1];
  return {
    labels: buttons.map((b) => b.textContent),
    pressed: buttons.filter((b) => b.getAttribute("aria-pressed") === "true").map((b) => b.textContent),
    popup: more.getAttribute("aria-haspopup"),
    expanded: more.getAttribute("aria-expanded"),
    menuOpen: !els.journalMenu.classList.contains("hidden"),
    menu: items().map((b) => b.textContent),
    ticked: items().filter((b) => b.getAttribute("aria-checked") === "true").map((b) => b.dataset.key),
  };
}
const moreButton = () => els.journalFilters.children[els.journalFilters.children.length - 1];

const out = { kept: journalGroup };
renderJournalFilters();
out.restored = row();
for (const l of ["en", "ru"]) {
  lang = l;
  journalGroup = "all";
  renderJournalFilters();
  moreButton().click();
  out[l] = row();
  closeJournalMenu(false);
}
lang = "en";
journalGroup = "all";
renderJournalFilters();
// a filter from the menu: its name on the button, pressed, kept
moreButton().click();
items().find((b) => b.dataset.key === "map").click();
out.picked = { ...row(), stored: localStorage.getItem("moonlan-journal-group"), focus: focused === moreButton() };
// …and a main one gives the button its name back
els.journalFilters.children[3].click();
out.main = { ...row(), stored: localStorage.getItem("moonlan-journal-group") };
// the keys: the arrows go through the items, Tab leaves them be, Esc closes
moreButton().click();
out.openFocus = focused && focused.dataset.key;
journalMenuKeys(key("ArrowDown"));
out.afterDown = focused && focused.dataset.key;
journalMenuKeys(key("Tab"));
out.afterTab = row().menuOpen;
journalMenuKeys(key("Escape"));
out.afterEscape = { ...row(), focus: focused === moreButton() };
// the focus leaving the menu closes it; moving inside it does not
moreButton().click();
journalMenuFocusOut({ relatedTarget: items()[1] });
out.focusInside = row().menuOpen;
journalMenuFocusOut({ relatedTarget: made("button") });
out.focusAway = row().menuOpen;
// the journal drawn again (closed and opened): the menu closed
moreButton().click();
renderJournalFilters();
out.redrawn = row();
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


@unittest.skipUnless(NODE, "node is not installed")
class MoreTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = run()

    def test_five_buttons_and_four_items_in_both_languages(self):
        en, ru = self.out["en"], self.out["ru"]
        self.assertEqual(en["labels"], ["All", "Alarms", "Devices", "Ping", "More ▾"])
        self.assertEqual(en["menu"], ["Addresses", "Map", "Users", "Settings"])
        self.assertEqual(ru["labels"], ["Все", "Тревоги", "Устройства", "Пинг", "Ещё ▾"])
        self.assertEqual(ru["menu"], ["Адреса", "Карта", "Пользователи", "Настройки"])
        for seen in (en, ru):
            self.assertEqual((seen["popup"], seen["expanded"], seen["menuOpen"]), ("menu", "true", True))
            self.assertEqual(seen["pressed"], ["Все"] if seen is ru else ["All"])

    def test_a_filter_from_the_menu_names_the_button(self):
        picked = self.out["picked"]
        self.assertEqual(picked["labels"][-1], "Map ▾")
        self.assertEqual(picked["pressed"], ["Map ▾"])
        self.assertEqual((picked["menuOpen"], picked["expanded"]), (False, "false"))
        self.assertEqual(picked["stored"], "map")
        self.assertTrue(picked["focus"])

    def test_a_main_filter_gives_the_name_back(self):
        main = self.out["main"]
        self.assertEqual(main["labels"][-1], "More ▾")
        self.assertEqual(main["pressed"], ["Ping"])
        self.assertEqual(main["stored"], "ping")

    def test_the_keys(self):
        # the chosen one is ticked and has the focus; "Ping" is not in the menu
        self.assertEqual(self.out["openFocus"], "addresses")
        self.assertEqual(self.out["afterDown"], "map")
        self.assertTrue(self.out["afterTab"])
        after = self.out["afterEscape"]
        self.assertEqual((after["menuOpen"], after["expanded"], after["focus"]), (False, "false", True))

    def test_the_focus_leaving_closes_it(self):
        self.assertTrue(self.out["focusInside"])
        self.assertFalse(self.out["focusAway"])

    def test_drawn_again_closed(self):
        self.assertEqual((self.out["redrawn"]["menuOpen"], self.out["redrawn"]["expanded"]), (False, "false"))

    def test_kept_from_the_menu_comes_back_on_its_button(self):
        out = run("users")
        self.assertEqual(out["kept"], "users")
        self.assertEqual(out["restored"]["labels"][-1], "Users ▾")
        self.assertEqual(out["restored"]["pressed"], ["Users ▾"])
        # a filter that is not one any more: all
        self.assertEqual(run("nonsense")["restored"]["pressed"], ["All"])


class SourceTest(unittest.TestCase):
    def test_the_menu_follows_the_row(self):
        row = INDEX.index('id="journal-filters"')
        menu = INDEX.index('id="journal-menu" class="context-menu hidden" role="menu"')
        self.assertLess(row, menu)
        self.assertLess(menu, INDEX.index('<div class="panel-scroll">', row))

    def test_the_row_wraps_and_does_not_scroll(self):
        rule = STYLE[STYLE.index(".journal-filters {"):]
        rule = rule[:rule.index("}")]
        self.assertIn("flex-wrap: wrap;", rule)
        self.assertNotIn("overflow-x", rule)
        self.assertNotIn("scrollbar-width", rule)
        self.assertNotIn(".journal-filters::-webkit-scrollbar", STYLE)

    def test_words(self):
        self.assertEqual(strings("en")["journalMoreFilters"], "More")
        self.assertEqual(strings("ru")["journalMoreFilters"], "Ещё")


if __name__ == "__main__":
    unittest.main()
