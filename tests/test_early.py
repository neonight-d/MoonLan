"""web/early.js: <html> before the first paint (v0.8.18 addendum).

A file of its own in <head>, before style.css (the policy runs no
inline script). It puts "webkit-scrollbars" on <html> for a browser
whose user agent says AppleWebKit — Chrome, Edge, Safari — and not for
Firefox, which keeps its own floating scrollbars; and it sets
data-fonts from moonlan-fonts, so a set other than the default is not
drawn in Inter first. Its list of sets is app.js's FONT_SETS.

Run with:  python -m unittest discover -s tests
"""

import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from web_source import APP, INDEX, NODE, WEB  # noqa: E402

from moonlan.routes import system  # noqa: E402

EARLY = (WEB / "early.js").read_text(encoding="utf-8")

AGENTS = {
    "chrome": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/131.0.0.0 Safari/537.36",
    "edge": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0",
    "safari": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_6) AppleWebKit/605.1.15 (KHTML, like Gecko) "
              "Version/18.1 Safari/605.1.15",
    "firefox-linux": "Mozilla/5.0 (X11; Linux x86_64; rv:153.0) Gecko/20100101 Firefox/153.0",
    "firefox-windows": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:153.0) Gecko/20100101 Firefox/153.0",
    "firefox-android": "Mozilla/5.0 (Android 14; Mobile; rv:153.0) Gecko/153.0 Firefox/153.0",
}

RUN = r"""
const vm = require("vm");
const [code, agent, stored] = JSON.parse(process.argv[1]);
const classes = new Set();
const attrs = {};
const context = {
  navigator: { userAgent: agent },
  document: { documentElement: {
    classList: { add: (c) => classes.add(c) },
    setAttribute: (k, v) => { attrs[k] = String(v); },
  } },
  localStorage: stored === "throw"
    ? { getItem() { throw new Error("storage is off"); } }
    : { getItem: (k) => (k === "moonlan-fonts" ? stored : null) },
};
vm.runInNewContext(code, context);
console.log(JSON.stringify({ classes: [...classes], fonts: attrs["data-fonts"] }));
"""


def early(agent, stored=None):
    done = subprocess.run([NODE, "-e", RUN, json.dumps([EARLY, agent, stored])],
                          capture_output=True, text=True, timeout=30, check=True)
    return json.loads(done.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class EarlyTest(unittest.TestCase):
    def test_the_class_for_webkit_only(self):
        for name, agent in AGENTS.items():
            with self.subTest(name):
                classes = early(agent)["classes"]
                self.assertEqual(classes, [] if name.startswith("firefox") else ["webkit-scrollbars"])

    def test_the_fonts(self):
        agent = AGENTS["firefox-linux"]
        self.assertEqual(early(agent, "noto")["fonts"], "noto")
        self.assertEqual(early(agent, "inter-jetbrains")["fonts"], "inter-jetbrains")
        self.assertEqual(early(agent, None)["fonts"], "inter-dejavu")
        self.assertEqual(early(agent, "comic")["fonts"], "inter-dejavu")
        self.assertEqual(early(agent, "throw")["fonts"], "inter-dejavu")


class SourceTest(unittest.TestCase):
    def test_in_the_head_before_the_style(self):
        head = INDEX[:INDEX.index("</head>")]
        self.assertIn('<script src="early.js"></script>', head)
        self.assertLess(head.index('<meta charset="utf-8">'), head.index('src="early.js"'))
        self.assertLess(head.index('src="early.js"'), head.index('href="style.css"'))

    def test_the_same_sets_as_app_js(self):
        listed = json.loads(re.search(r"var sets = (\[[^\]]*\]);", EARLY).group(1))
        block = APP[APP.index("const FONT_SETS = {"):]
        block = block[:block.index("\n};")]
        self.assertEqual(listed, re.findall(r'^  "?([a-z-]+)"?: \{ ui:', block, re.M))
        self.assertIn('"inter-dejavu"', EARLY)

    def test_versioned(self):
        self.assertIn("early.js", system.VERSIONED_ASSETS)


if __name__ == "__main__":
    unittest.main()
