"""Menus without what the role cannot use (v0.8.15).

What a role may not do used to be in every menu all the same, greyed
out with the role it needs (v0.7.5): a viewer opened Actions and found
nearly everything grey. Now such an item carries `needs` ("user" or
"admin"), and while the account card's "Hide menu items my role cannot
use" is on — it is, until this browser turns it off — it is left out:
the node menu, Actions, More on a phone, the header's Arrange. An item
that cannot run for another reason stays, greyed with the reason.

The page's own code runs through node (tests/web_source.py).

Run with:  python -m unittest discover -s tests
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_lag_fold import DOM  # noqa: E402
from web_source import NODE, run_page  # noqa: E402

SETUP = DOM + r"""
const asRole = (role, signIn = true) => {
  me = signIn ? { sign_in: true, role, name: "vera" } : { sign_in: false };
};
const HOST = "host:02:ee:00:00:00:05";
const info = { node: { kind: "host", ip: "10.1.0.5", mac: "02:ee:00:00:00:05" }, links: [], custom: [] };
const tools = { ping: "/bin/ping", traceroute: ["traceroute", "/usr/bin/traceroute"], max_targets: 50 };
const keys = (items) => items.map((i) => i.key);
const nodeKeys = () => keys(forRole(menuItemsFor([HOST], info, tools)));
const actionKeys = () => keys(forRole(moreItems()));
const state = () => ({ node: nodeKeys(), actions: actionKeys() });
"""

NODE_ROLE = {"ping", "traceroute", "pin", "note"}
ACTIONS_USER = {"rescan"}
ACTIONS_ADMIN = {"users", "import", "reset"}


@unittest.skipUnless(NODE, "node is not installed")
class HiddenTest(unittest.TestCase):
    def run_page(self, code):
        return run_page(SETUP + code)

    def test_a_viewer_with_the_setting_on(self):
        out = self.run_page("asRole('viewer'); __done(state());")
        self.assertFalse(NODE_ROLE & set(out["node"]), out["node"])
        self.assertIn("copyIp", out["node"])
        self.assertIn("card", out["node"])
        self.assertFalse((ACTIONS_USER | ACTIONS_ADMIN) & set(out["actions"]))
        # not the role: stays, greyed with its own reason
        self.assertIn("orphans", out["actions"])
        self.assertIn("exportMap", out["actions"])

    def test_off_everything_is_greyed_with_the_reason(self):
        out = self.run_page(
            "asRole('viewer'); localStorage.setItem('moonlan-hide-unavailable', '0');"
            "const items = menuItemsFor([HOST], info, tools);"
            "__done({ s: state(), why: forRole(items).find((i) => i.key === 'ping').disabled });")
        self.assertLessEqual(NODE_ROLE, set(out["s"]["node"]))
        self.assertLessEqual(ACTIONS_USER | ACTIONS_ADMIN, set(out["s"]["actions"]))
        self.assertIn("User", out["why"])

    def test_a_user_misses_only_the_administrators(self):
        out = self.run_page("asRole('user'); __done(state());")
        self.assertLessEqual(NODE_ROLE, set(out["node"]))
        self.assertIn("rescan", out["actions"])
        self.assertFalse(ACTIONS_ADMIN & set(out["actions"]))

    def test_an_administrator_and_no_sign_in_miss_nothing(self):
        out = self.run_page(
            "asRole('admin'); const admin = state(); asRole(null, false);"
            "__done([admin, state()]);")
        for one in out:
            self.assertLessEqual(NODE_ROLE, set(one["node"]))
            self.assertLessEqual(ACTIONS_USER | ACTIONS_ADMIN, set(one["actions"]))

    def test_the_default_is_on(self):
        out = self.run_page(
            "const empty = hideUnavailable();"
            "localStorage.setItem('moonlan-hide-unavailable', '0'); const off = hideUnavailable();"
            "localStorage.setItem('moonlan-hide-unavailable', '1');"
            "__done([empty, off, hideUnavailable()]);")
        self.assertEqual(out, [True, False, True])

    def test_a_note_blocked_otherwise_stays_grey(self):
        out = self.run_page(
            "asRole('viewer');"
            "const items = menuItemsFor(['trunk:10.1.0.1:Gi0/1'], { node: { kind: 'group' }, links: [], custom: [] }, tools);"
            "__done(forRole(items).filter((i) => i.key === 'note').map((i) => i.disabled));")
        self.assertEqual(len(out), 1)
        self.assertTrue(out[0])


@unittest.skipUnless(NODE, "node is not installed")
class DrawnTest(unittest.TestCase):
    def run_page(self, code):
        return run_page(SETUP + r"""
const classes = (parts) => parts.map((p) => p.className || p.tag);
const lines = (cls, parts) => {
  const seps = parts.map((p) => (p.className || "").includes(cls));
  return { first: seps[0], last: seps[seps.length - 1],
           double: seps.some((s, i) => s && seps[i + 1]) };
};
""" + code)

    def test_no_stray_separators_in_actions(self):
        out = self.run_page(
            "asRole('viewer'); __done(lines('context-menu-sep', menuButtons(moreItems(), MORE_GROUPS, () => {})));")
        self.assertEqual(out, {"first": False, "last": False, "double": False})

    def test_more_on_a_phone(self):
        out = self.run_page(
            "asRole('viewer'); els.moreBody = fake('div');"
            "renderMoreView(); const parts = els.moreBody.children;"
            "__done({ sep: lines('more-sep', parts),"
            "  keys: parts.map((p) => p.getAttribute && p.getAttribute('data-key')).filter(Boolean) });")
        self.assertEqual(out["sep"], {"first": False, "last": False, "double": False})
        self.assertNotIn("arrange", out["keys"])
        self.assertNotIn("rescan", out["keys"])
        self.assertIn("about", out["keys"])

    def test_an_empty_node_menu_opens_with_one_grey_line(self):
        out = self.run_page(
            "asRole('viewer'); els.nodeMenu = fake('div');"
            "els.nodeMenu.getBoundingClientRect = () => ({ width: 100, height: 50 });"
            "renderNodeMenu([HOST, 'host:02:ee:00:00:00:06'],"
            "  menuItemsFor([HOST, 'host:02:ee:00:00:00:06'], null, tools), { x: 1, y: 1 });"
            "__done(els.nodeMenu.children.map((c) => [c.className, c.textContent]));")
        self.assertEqual(out[-1], ["context-menu-none", "No actions for the role “Viewer”"])
        self.assertEqual(len(out), 2)

    def test_the_header_arrange_button(self):
        out = self.run_page(
            "els.arrangeBtn = fake('button'); asRole('viewer'); applyArrangeVisibility();"
            "const viewer = els.arrangeBtn.classList.contains('hidden');"
            "localStorage.setItem('moonlan-hide-unavailable', '0'); applyArrangeVisibility();"
            "const off = [els.arrangeBtn.classList.contains('hidden'), els.arrangeBtn.classList.contains('off')];"
            "asRole('user'); applyArrangeVisibility();"
            "__done([viewer, off, els.arrangeBtn.classList.contains('hidden')]);")
        self.assertEqual(out, [True, [False, True], False])

    def test_the_account_card_switch(self):
        out = self.run_page(
            "asRole('viewer'); const box = deviceSettings();"
            # the box's label: the format of times has one too (v0.8.18)
            "const input = box.children.find((c) => c.tag === 'label' && c.children[0].tag === 'input').children[0];"
            "els.arrangeBtn = fake('button'); fitHeader = () => {};"
            "els.moreMenu = fake('div'); els.moreMenu.classList.add('hidden');"
            "input.checked = false; input.dispatch = null;"
            "setHideUnavailable(false);"
            "__done([box.children[0].textContent, input.type || input.getAttribute('type'),"
            "        localStorage.getItem('moonlan-hide-unavailable')]);")
        self.assertEqual(out, ["On this device", "checkbox", "0"])


if __name__ == "__main__":
    unittest.main()
