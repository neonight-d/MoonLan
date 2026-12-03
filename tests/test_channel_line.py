""""My notifications": a channel the server does not send through
(v0.8.18).

Its line said config.yaml twice — "not set up in config.yaml: Not
switched on in config.yaml (enabled: false)." The reason names
config.yaml itself, so it is said once, then, as before, that a saved
subscription is kept but does not work. The table of channels keeps
its "not set up in config.yaml" mark.

Run with:  python -m unittest discover -s tests
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_lag_fold import DOM  # noqa: E402
from web_source import NODE, function, run_page  # noqa: E402

PAGE = r"""
myNotes = { channels: { email: { ready: false, why: "off" }, telegram: { ready: false, why: "no_token" } },
            subscriptions: {}, pending: {} };
const out = {};
for (const l of ["en", "ru"]) {
  lang = l;
  out[l] = {
    off: myChannelHead("email", null)[1].textContent,
    saved: myChannelHead("email", { address: "a@example.test" })[1].textContent,
    token: myChannelHead("telegram", { chat: 1 })[1].textContent,
  };
}
__done(out);
"""


@unittest.skipUnless(NODE, "node is not installed")
class ChannelLineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = run_page(DOM + PAGE)

    def test_english(self):
        self.assertEqual(self.out["en"], {
            "off": "Not switched on in config.yaml (enabled: false).",
            "saved": "Not switched on in config.yaml (enabled: false). "
                     "What you set up is kept, but nothing is sent.",
            "token": "config.yaml has no bot token (bot_token). "
                     "What you set up is kept, but nothing is sent.",
        })

    def test_russian(self):
        self.assertEqual(self.out["ru"], {
            "off": "Не включён в config.yaml (enabled: false).",
            "saved": "Не включён в config.yaml (enabled: false). Подписка сохранена, но не работает.",
            "token": "В config.yaml нет токена бота (bot_token). Подписка сохранена, но не работает.",
        })


class SourceTest(unittest.TestCase):
    def test_the_table_keeps_its_mark(self):
        self.assertNotIn("channelNotSet", function("myChannelHead"))
        self.assertIn('t("channelNotSet")', function("settingsTable"))

if __name__ == "__main__":
    unittest.main()
