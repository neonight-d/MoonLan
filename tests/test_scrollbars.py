"""Thin scrollbars without arrows in Chrome, Edge, Opera and Safari;
Firefox's own floating ones (v0.8.18 and its addendum).

v0.8.18 gave Firefox scrollbar-width and scrollbar-color, and a colour
set there makes Firefox draw classic, non-floating bars; Firefox 153
also understands @supports selector(::-webkit-scrollbar) and a width
set by ::-webkit-scrollbar does the same. So no standard scrollbar
property is left, and every ::-webkit-scrollbar rule hangs on the class
web/early.js puts on <html> for an AppleWebKit browser only.

Run with:  python -m unittest discover -s tests
"""

import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from web_source import APP, STYLE  # noqa: E402

# the rules, not what the comments say about them
RULES = re.sub(r"/\*.*?\*/", "", STYLE, flags=re.S)


def selectors():
    """Every selector of every rule, at-rules' bodies included"""
    out = []
    for head in re.findall(r"([^{}]+)\{", RULES):
        head = head.strip()
        if head.startswith("@"):
            continue
        out += [part.strip() for part in head.split(",")]
    return out


class ColorSchemeTest(unittest.TestCase):
    def test_the_browser_s_own_controls_are_dark(self):
        root = STYLE[STYLE.index(":root {"):]
        self.assertIn("color-scheme: dark;", root[:root.index("}")])


class ScrollbarTest(unittest.TestCase):
    def test_no_standard_scrollbar_property(self):
        self.assertEqual(re.findall(r"scrollbar-color", RULES), [])
        self.assertEqual([w for w in re.findall(r"scrollbar-width:\s*([\w-]+)", RULES) if w != "none"], [])
        self.assertNotIn("scrollbar", APP)

    def test_no_supports_firefox_also_passes(self):
        self.assertNotIn("selector(::-webkit-scrollbar)", RULES)

    def test_every_webkit_rule_hangs_on_the_class(self):
        webkit = [s for s in selectors() if "::-webkit-scrollbar" in s]
        # the page's six, and the journal's phone row that hides its bar
        # (v0.8.19)
        self.assertEqual(len([s for s in webkit if s.startswith("html.webkit-scrollbars ::")]), 6)
        self.assertEqual([s for s in webkit if not s.startswith("html.webkit-scrollbars ::")],
                         ["html.webkit-scrollbars #journal-filters::-webkit-scrollbar"])
        self.assertIn("html.webkit-scrollbars #journal-filters::-webkit-scrollbar { display: none; }", RULES)
        for selector in webkit:
            with self.subTest(selector):
                self.assertTrue(selector.startswith("html.webkit-scrollbars "))

    def test_thin_without_arrows(self):
        self.assertRegex(RULES, r"html\.webkit-scrollbars ::-webkit-scrollbar \{ width: 8px; height: 8px; \}")
        self.assertIn("html.webkit-scrollbars ::-webkit-scrollbar-button { display: none; }", RULES)
        thumb = RULES[RULES.index("html.webkit-scrollbars ::-webkit-scrollbar-thumb {"):]
        thumb = thumb[:thumb.index("}")]
        self.assertIn("background: var(--scroll-thumb);", thumb)
        self.assertIn("border-radius: 4px;", thumb)
        self.assertIn("html.webkit-scrollbars ::-webkit-scrollbar-thumb:hover "
                      "{ background-color: var(--scroll-thumb-hover); }", RULES)

    def test_the_theme_has_the_thumb(self):
        root = STYLE[STYLE.index(":root {"):]
        root = root[:root.index("}")]
        self.assertRegex(root, r"--scroll-thumb: #[0-9a-f]{6};")
        self.assertRegex(root, r"--scroll-thumb-hover: #[0-9a-f]{6};")


if __name__ == "__main__":
    unittest.main()
