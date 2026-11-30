"""The language in the account card on a computer (v0.8.15).

Signed in on a computer, the RU / EN switch leaves the header for the
account card, under "On this device" with the menu setting. Without
sign-in there is no account card, and the switch stays in the header.
A phone keeps it in More, above the card, and the card has no line for
it.

Run with:  python -m unittest discover -s tests
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_lag_fold import DOM  # noqa: E402
from web_source import NODE, run_page  # noqa: E402

SETUP = DOM + r"""
els.langSwitch = fake("span");
els.arrangeBtn = fake("button");
fitHeader = () => {};
const langRow = (section) => section.children.find((c) => c.classList && c.classList.contains("device-lang")) || null;
"""

PHONE = ("__define('matchMedia', (q) => ({ matches: true, media: q,"
         " addEventListener() {}, removeEventListener() {} }));")


@unittest.skipUnless(NODE, "node is not installed")
class AccountLangTest(unittest.TestCase):
    def test_a_computer_signed_in(self):
        out = run_page(SETUP + r"""
me = { sign_in: true, role: "viewer", name: "vera" };
lang = "en";
applyRole();
const row = langRow(deviceSettings());
const buttons = row.children[1].children;
buttons.find((b) => b.textContent === "RU").click();
__done({ header: els.langSwitch.classList.contains("hidden"),
         label: row.children[0].textContent, codes: buttons.map((b) => b.textContent),
         lang, first: deviceSettings().children[0].textContent });
""")
        self.assertTrue(out["header"])
        self.assertEqual(out["label"], "Language")
        self.assertEqual(out["codes"], ["RU", "EN"])
        self.assertEqual(out["lang"], "ru")
        self.assertEqual(out["first"], "На этом устройстве")

    def test_without_sign_in_it_stays_in_the_header(self):
        out = run_page(SETUP + r"""
me = { sign_in: false };
applyRole();
__done(els.langSwitch.classList.contains("hidden"));
""")
        self.assertFalse(out)

    def test_a_phone_has_no_line_for_it_in_the_card(self):
        out = run_page(SETUP + PHONE + r"""
me = { sign_in: true, role: "viewer", name: "vera" };
__done(langRow(deviceSettings()) === null);
""")
        self.assertTrue(out)


if __name__ == "__main__":
    unittest.main()
