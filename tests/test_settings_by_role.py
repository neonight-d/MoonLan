"""Settings: the sections only an administrator changes, by role (v0.8.17).

Five sections of Settings (map, polling, thresholds, channels,
recipients) only an administrator changes: /api/settings says
can_edit: false to everybody else. With "Hide menu items my role cannot
use" on — the default — a viewer, a user or the console sees only "My
notifications", "On this device" (v0.8.18) and one dim line saying the
others are hidden; with it off, all seven, the five read-only with
setAdminOnly, as before. An administrator, and everybody while sign-in
is off, sees all seven either way. Turning the setting draws open Settings again, and the sections
that were open stay open. The API does not change.

Run with:  python -m unittest discover -s tests
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_lag_fold import DOM  # noqa: E402
from web_source import NODE, run_page, strings  # noqa: E402

PAGE = r"""
lang = "en";
els.settingsBody = fake("div");
els.settings = fake("div");
const deep = (el) => (el.children || []).flatMap((c) => (typeof c === "object" ? [c, ...deep(c)] : []));
const ADMIN_ONLY = ["map", "polling", "thresholds", "channels", "recipients"];

function look() {
  const top = els.settingsBody.children;
  const sections = top.filter((el) => el.classList && el.classList.contains("set-section"));
  const every = deep(els.settingsBody);
  const note = top.find((el) => el.classList && el.classList.contains("set-hidden-note"));
  return {
    sections: sections.map((el) => el.children[0].getAttribute("aria-controls").replace("set-section-", "")),
    readonly: every.filter((el) => el.classList && el.classList.contains("set-readonly"))
      .map((el) => el.textContent),
    save: every.filter((el) => el.getAttribute && el.getAttribute("data-save")).length,
    note: note ? note.textContent : null,
    open: sections.filter((el) => !el.children[1].classList.contains("hidden"))
      .map((el) => el.children[0].getAttribute("aria-controls").replace("set-section-", "")),
  };
}

function show(role, signIn, hide) {
  me = signIn ? { sign_in: true, name: "anna", role } : { sign_in: false };
  localStorage.setItem(HIDE_UNAVAILABLE_KEY, hide ? "1" : "0");
  settingsData = { sections: ADMIN_ONLY, settings: [], alarm_types: [], channels: {},
                   can_edit: !signIn || role === "admin", sign_in: signIn };
  renderSettings();
  return look();
}

const out = {};
localStorage.setItem(SETTINGS_OPEN_KEY, JSON.stringify(["mine", "polling"]));
for (const role of ["viewer", "user", "admin"]) {
  out[role] = { hidden: show(role, true, true), shown: show(role, true, false) };
}
out.off = { hidden: show("viewer", false, true), shown: show("viewer", false, false) };

// the setting turned while Settings is open: drawn again
show("user", true, true);
// "My notifications" folded while the others are hidden
els.settingsBody.children[0].children[0].click();
setHideUnavailable(false);
out.turnedOff = look();
setHideUnavailable(true);
out.turnedOn = look();
out.remembered = JSON.parse(localStorage.getItem(SETTINGS_OPEN_KEY));

out.only = t("setAdminOnly");
out.line = fmt("setAdminHidden", { setting: t("hideUnavailable") });
lang = "ru";
out.lineRu = fmt("setAdminHidden", { setting: t("hideUnavailable") });
__done(out);
"""

# "On this device" (v0.8.18) after "My notifications", for everybody
ALL = ["mine", "device", "map", "polling", "thresholds", "channels", "recipients"]
OWN = ["mine", "device"]


@unittest.skipUnless(NODE, "node is not installed")
class SettingsByRoleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = run_page(DOM + PAGE)

    def test_the_line_in_both_languages(self):
        self.assertEqual(self.out["line"], "Sections only an administrator can change are "
                                           "hidden (“Hide menu items my role cannot use”).")
        self.assertEqual(self.out["lineRu"], "Разделы, которые меняет только администратор, "
                                             "скрыты (настройка «Скрыть недоступные элементы меню»).")

    def test_a_viewer_and_a_user_with_the_setting(self):
        for role in ("viewer", "user"):
            with self.subTest(role):
                seen = self.out[role]["hidden"]
                self.assertEqual(seen["sections"], OWN)
                self.assertEqual(seen["note"], self.out["line"])
                self.assertEqual((seen["readonly"], seen["save"]), ([], 0))

    def test_without_the_setting_read_only(self):
        for role in ("viewer", "user"):
            with self.subTest(role):
                seen = self.out[role]["shown"]
                self.assertEqual(seen["sections"], ALL)
                self.assertIsNone(seen["note"])
                self.assertEqual(seen["readonly"], [self.out["only"]] * 5)
                self.assertEqual(seen["save"], 0)

    def test_an_administrator_either_way(self):
        for how in ("hidden", "shown"):
            with self.subTest(how):
                seen = self.out["admin"][how]
                self.assertEqual(seen["sections"], ALL)
                self.assertEqual((seen["note"], seen["readonly"], seen["save"]), (None, [], 5))

    def test_sign_in_off_everybody_is_an_administrator(self):
        for how in ("hidden", "shown"):
            with self.subTest(how):
                seen = self.out["off"][how]
                self.assertEqual(seen["sections"], ALL)
                self.assertEqual((seen["note"], seen["save"]), (None, 5))

    def test_turning_the_setting_draws_it_again(self):
        self.assertEqual(self.out["turnedOff"]["sections"], ALL)
        self.assertEqual(self.out["turnedOn"]["sections"], OWN)

    def test_the_open_sections_are_remembered(self):
        # polling was open before the sections were hidden, and is open
        # when they are back; "My notifications" was folded meanwhile
        self.assertEqual(self.out["viewer"]["shown"]["open"], ["mine", "polling"])
        self.assertEqual(self.out["turnedOff"]["open"], ["polling"])
        self.assertEqual(self.out["remembered"], ["polling"])


class StringsTest(unittest.TestCase):
    def test_both_languages(self):
        for lang in ("en", "ru"):
            with self.subTest(lang):
                self.assertIn("{setting}", strings(lang)["setAdminHidden"])


if __name__ == "__main__":
    unittest.main()
