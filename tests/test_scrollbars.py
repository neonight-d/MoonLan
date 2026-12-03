"""Thin scrollbars without arrows (v0.8.18).

Every panel, list and menu that scrolls has a thin scrollbar with no
arrows, a clear track and a rounded thumb of the theme's, lighter
under the pointer. Firefox gets the standard scrollbar-width and
scrollbar-color; Chrome, Edge and Safari get ::-webkit-scrollbar — and
the standard ones must not reach them: in Chrome 121+ either property
on an element turns its ::-webkit-scrollbar rules off, and those alone
take the arrows away. So the standard pair lives only inside
@supports not selector(::-webkit-scrollbar), and nowhere else is a
scrollbar dressed but for one hidden on purpose.

Run with:  python -m unittest discover -s tests
"""

import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from web_source import APP, STYLE  # noqa: E402

FIREFOX = "@supports not selector(::-webkit-scrollbar) {"
WEBKIT = "@supports selector(::-webkit-scrollbar) {"


def block(start):
    """The body of the at-rule that opens with `start`, nested braces and all"""
    at = STYLE.index(start) + len(start)
    depth = 1
    for i in range(at, len(STYLE)):
        depth += {"{": 1, "}": -1}.get(STYLE[i], 0)
        if depth == 0:
            return STYLE[at:i]
    raise AssertionError("unclosed " + start)


class ScrollbarTest(unittest.TestCase):
    def test_firefox_gets_the_standard_pair(self):
        body = block(FIREFOX)
        self.assertIn("scrollbar-width: thin;", body)
        self.assertIn("scrollbar-color: var(--scroll-thumb) transparent;", body)

    def test_the_others_get_thin_ones_without_arrows(self):
        body = block(WEBKIT)
        self.assertRegex(body, r"::-webkit-scrollbar \{ width: \d+px; height: \d+px; \}")
        self.assertIn("::-webkit-scrollbar-button { display: none; }", body)
        self.assertRegex(body, r"::-webkit-scrollbar-track,\s*::-webkit-scrollbar-corner \{ background: transparent; \}")
        thumb = body[body.index("::-webkit-scrollbar-thumb {"):]
        self.assertIn("background: var(--scroll-thumb);", thumb[:thumb.index("}")])
        self.assertIn("border-radius:", thumb[:thumb.index("}")])
        self.assertIn("::-webkit-scrollbar-thumb:hover { background-color: var(--scroll-thumb-hover); }", body)

    def test_the_standard_pair_nowhere_else(self):
        # the rules, not what the comments say about them
        rest = re.sub(r"/\*.*?\*/", "", STYLE.replace(block(FIREFOX), ""), flags=re.S)
        self.assertEqual(re.findall(r"scrollbar-color", rest), [])
        # only "none", where a scrollbar is hidden on purpose
        self.assertEqual([w for w in re.findall(r"scrollbar-width:\s*([\w-]+)", rest) if w != "none"], [])
        self.assertNotIn("scrollbar", APP)

    def test_the_theme_has_the_thumb(self):
        root = STYLE[STYLE.index(":root {"):]
        root = root[:root.index("}")]
        self.assertRegex(root, r"--scroll-thumb: #[0-9a-f]{6};")
        self.assertRegex(root, r"--scroll-thumb-hover: #[0-9a-f]{6};")


if __name__ == "__main__":
    unittest.main()
