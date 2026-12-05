"""No rule of an @media block is undone by a later rule outside it (v0.8.20).

A declaration inside @media has the same weight as one outside it: with
the same selector, the later one wins. v0.8.19 put the phone's
`.select-option { min-height: 44px; align-items: center; }` before the
general `.select-option { …; align-items: flex-start; }`, so a phone's
item kept its 44 px with the text at the top — an empty place under
every role of Users. This test reads web/style.css and, for every
declaration inside an @media block, looks for a later rule outside any
@media with the same selector that sets the same property to another
value: such a declaration silently loses.

The reading is simple, with no dependency: comments taken out, blocks
walked by their braces, selectors split at commas.

Run with:  python -m unittest discover -s tests
"""

import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from web_source import STYLE  # noqa: E402


def without_comments(text):
    """Comments blanked out, the line numbers kept"""
    return re.sub(r"/\*.*?\*/", lambda m: re.sub(r"[^\n]", " ", m.group(0)), text, flags=re.S)


def rules(text):
    """(media or None, selector, property, value, line) of every
    declaration, in the order of the file"""
    text = without_comments(text)
    out = []
    stack = []  # the at-rule heads around the current place
    start = 0
    i = 0
    while i < len(text):
        c = text[i]
        if c == "{":
            head = text[start:i].strip()
            line = text.count("\n", 0, start + len(text[start:i]) - len(text[start:i].lstrip())) + 1
            if head.startswith("@"):
                stack.append(head)
                start = i + 1
            else:
                end = text.index("}", i)
                media = next((h for h in reversed(stack) if h.startswith("@media")), None)
                body = text[i + 1:end]
                for offset, decl in _declarations(body):
                    prop, value = decl
                    decl_line = text.count("\n", 0, i + 1 + offset) + 1
                    for selector in head.split(","):
                        out.append((media, " ".join(selector.split()), prop, value, decl_line or line))
                i = end
                start = end + 1
        elif c == "}":
            if stack:
                stack.pop()
            start = i + 1
        i += 1
    return out


def _declarations(body):
    at = 0
    for part in body.split(";"):
        if ":" in part:
            prop, value = part.split(":", 1)
            lead = len(part) - len(part.lstrip())
            yield at + lead, (prop.strip().lower(), " ".join(value.split()))
        at += len(part) + 1


def lost(text):
    """Declarations of @media that a later rule outside @media undoes"""
    every = rules(text)
    found = []
    for n, (media, selector, prop, value, line) in enumerate(every):
        if media is None:
            continue
        for later in every[n + 1:]:
            if later[0] is None and later[1] == selector and later[2] == prop and later[3] != value:
                found.append((selector, prop, media, line, value, later[4], later[3]))
                break
    return found


class OrderTest(unittest.TestCase):
    def test_no_media_rule_loses_to_a_later_one(self):
        found = lost(STYLE)
        self.assertEqual(found, [], "\n".join(
            f"{selector} {{ {prop} }}: {media} line {line} ({value}) loses to line {later} ({later_value})"
            for selector, prop, media, line, value, later, later_value in found))

    def test_the_reading_finds_such_a_rule(self):
        sample = """
.a { color: red; }
@media (max-width: 720px) {
  /* the phone's */
  .b, .c { min-height: 44px; align-items: center; }
}
.c { align-items: flex-start; }
.b { align-items: center; }
"""
        self.assertEqual(lost(sample),
                         [(".c", "align-items", "@media (max-width: 720px)", 5, "center", 7, "flex-start")])

    def test_the_select_list_s_phone_rules(self):
        every = rules(STYLE)
        phone = [r for r in every if r[0] and r[1] == ".select-option" and r[2] == "align-items"]
        self.assertEqual([r[3] for r in phone], ["center"])
        general = [r for r in every if r[0] is None and r[1] == ".select-option" and r[2] == "align-items"]
        self.assertLess(general[-1][4], phone[0][4])


if __name__ == "__main__":
    unittest.main()
