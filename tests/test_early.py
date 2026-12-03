"""web/early.js: <html> before the first paint (v0.8.18 addendum).

A file of its own in <head>, before style.css (the policy runs no
inline script). It puts "webkit-scrollbars" on <html> for a browser
whose user agent says AppleWebKit — Chrome, Edge, Safari — and not for
Firefox, which keeps its own floating scrollbars; and it sets
data-font-ui and data-font-mono (data-fonts until v0.8.19) from
moonlan-fonts — and for "Custom…" moonlan-font-ui and moonlan-font-mono
— so fonts other than the default are not drawn in Inter first. Its
tables are app.js's FONT_SETS, FONT_UI and FONT_MONO.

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
    : { getItem: (k) => (typeof stored === "object" && stored ? stored[k] ?? null
                         : k === "moonlan-fonts" ? stored : null) },
};
vm.runInNewContext(code, context);
console.log(JSON.stringify({ classes: [...classes], fonts: attrs["data-fonts"],
                             ui: attrs["data-font-ui"], mono: attrs["data-font-mono"] }));
"""


def early(agent, stored=None):
    done = subprocess.run([NODE, "-e", RUN, json.dumps([EARLY, agent, stored])],
                          capture_output=True, text=True, timeout=30, check=True)
    return json.loads(done.stdout)


def pair(stored):
    out = early(AGENTS["firefox-linux"], stored)
    return out["fonts"], out["ui"], out["mono"]


@unittest.skipUnless(NODE, "node is not installed")
class EarlyTest(unittest.TestCase):
    def test_the_class_for_webkit_only(self):
        for name, agent in AGENTS.items():
            with self.subTest(name):
                classes = early(agent)["classes"]
                self.assertEqual(classes, [] if name.startswith("firefox") else ["webkit-scrollbars"])

    def test_the_sets(self):
        self.assertEqual(pair("noto"), ("noto", "noto-sans", "noto-mono"))
        self.assertEqual(pair("inter-jetbrains"), ("inter-jetbrains", "inter", "jetbrains-mono"))
        self.assertEqual(pair("adwaita"), ("adwaita", "adwaita-sans", "adwaita-mono"))
        self.assertEqual(pair("cantarell"), ("cantarell", "cantarell", "dejavu-mono"))
        self.assertEqual(pair("system"), ("system", "system", "system"))

    def test_unknown_is_the_default(self):
        default = ("inter-dejavu", "inter", "dejavu-mono")
        for stored in (None, "comic", "throw", "constructor", "__proto__"):
            with self.subTest(stored):
                self.assertEqual(pair(stored), default)

    def test_custom(self):
        kept = {"moonlan-fonts": "custom", "moonlan-font-ui": "cantarell", "moonlan-font-mono": "adwaita-mono"}
        self.assertEqual(pair(kept), ("custom", "cantarell", "adwaita-mono"))
        # a family unknown: the default's of that kind
        kept = {"moonlan-fonts": "custom", "moonlan-font-ui": "comic", "moonlan-font-mono": "noto-mono"}
        self.assertEqual(pair(kept), ("custom", "inter", "noto-mono"))
        self.assertEqual(pair({"moonlan-fonts": "custom"}), ("custom", "inter", "dejavu-mono"))
        # the families of custom do nothing to a set
        kept = {"moonlan-fonts": "noto", "moonlan-font-ui": "cantarell", "moonlan-font-mono": "adwaita-mono"}
        self.assertEqual(pair(kept), ("noto", "noto-sans", "noto-mono"))


class SourceTest(unittest.TestCase):
    def test_in_the_head_before_the_style(self):
        head = INDEX[:INDEX.index("</head>")]
        self.assertIn('<script src="early.js"></script>', head)
        self.assertLess(head.index('<meta charset="utf-8">'), head.index('src="early.js"'))
        self.assertLess(head.index('src="early.js"'), head.index('href="style.css"'))

    def test_the_same_tables_as_app_js(self):
        sets = json.loads(re.search(r"var SETS = (\{.*?\});", EARLY, re.S).group(1))
        block = APP[APP.index("const FONT_SETS = {"):]
        block = block[:block.index("\n};")]
        in_app = {name: [ui, mono] for name, ui, mono in
                  re.findall(r'^  "?([a-z-]+)"?: \{ ui: "([a-z-]+)", mono: "([a-z-]+)" \},', block, re.M)}
        self.assertEqual(sets, in_app)
        self.assertEqual(len(sets), 6)
        for var, table in (("UI", "FONT_UI"), ("MONO", "FONT_MONO")):
            listed = json.loads(re.search(rf"var {var} = (\[[^\]]*\]);", EARLY).group(1))
            block = APP[APP.index(f"const {table} = {{"):]
            block = block[:block.index("\n};")]
            with self.subTest(var):
                self.assertEqual(listed, re.findall(r'^  "?([a-z-]+)"?: \{ family:', block, re.M))
        for key in ("moonlan-fonts", "moonlan-font-ui", "moonlan-font-mono"):
            self.assertIn(f'"{key}"', EARLY)
            self.assertIn(f'"{key}"', APP)

    def test_versioned(self):
        self.assertIn("early.js", system.VERSIONED_ASSETS)


if __name__ == "__main__":
    unittest.main()
