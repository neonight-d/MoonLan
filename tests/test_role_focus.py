"""The focus after a user's role changed from the keyboard (v0.8.20).

Users is drawn again after the server answers, so the role list a
keyboard user had just changed was a new element and the focus fell to
<body>. Now it goes to the role list of the same user — found by
data-user, not by place: the list may have changed order meanwhile —
and to the panel's first field when that user is gone.

The page runs in node on test_select_box's small DOM.

Run with:  python -m unittest discover -s tests
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_select_box import MINI_DOM  # noqa: E402
from web_source import NODE, page_script  # noqa: E402

PAGE = MINI_DOM + r"""
els.usersBody = new El("div");
page.append(els.usersBody);
showToast = () => {};
const users = (names) => names.map((name) => ({
  name, role: name === "boris" ? "user" : "viewer", sessions: 0, notifications: [], passkeys: [],
}));
let next = users(["anna", "boris", "vera"]);
const sent = [];
api = async (path, options) => { sent.push([path, options && JSON.parse(options.body).role]); return { ok: true, json: async () => ({}) }; };
refreshUsers = async () => renderUsers(next, "anna");
const roleOf = (name) => els.usersBody.querySelectorAll(".select-box").find((b) => b.dataset.user === name);
const out = {};
(async () => {
  renderUsers(next, "anna");
  out.marked = els.usersBody.querySelectorAll(".select-box").map((b) => b.dataset.user || null);
  // boris's role from the keyboard; the server answers with the list in
  // another order
  const before = roleOf("boris");
  before.button.focus();
  next = users(["vera", "boris", "anna"]);
  next[1].role = "admin";
  before.button.key("Enter");
  before.button.key("End");
  before.button.key("Enter");
  await new Promise((r) => setTimeout(r, 0));
  await new Promise((r) => setTimeout(r, 0));
  const after = roleOf("boris");
  out.changed = { sent: [...sent], focusOnBoris: focused === after.button, newElement: after !== before,
                  value: after.select.value };
  // vera's role, and vera deleted meanwhile
  roleOf("vera").button.focus();
  next = users(["anna", "boris"]);
  roleOf("vera").button.key("Enter");
  roleOf("vera").button.key("Home");
  roleOf("vera").button.key("ArrowDown");
  roleOf("vera").button.key("Enter");
  await new Promise((r) => setTimeout(r, 0));
  await new Promise((r) => setTimeout(r, 0));
  out.gone = { tag: focused && focused.tag, inPanel: !!focused && els.usersBody.contains(focused),
               onBody: focused === body };
  // a change by mouse — the focus elsewhere — moves nothing
  const elsewhere = new El("button");
  page.append(elsewhere);
  elsewhere.focus();
  roleOf("anna").select.value = "user";
  roleOf("anna").select.dispatchEvent({ type: "change" });
  await new Promise((r) => setTimeout(r, 0));
  await new Promise((r) => setTimeout(r, 0));
  out.mouse = focused === elsewhere;
  __done(out);
})();
"""


@unittest.skipUnless(NODE, "node is not installed")
class RoleFocusTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "page.js"
            path.write_text(page_script("{\n" + PAGE + "\n}"), encoding="utf-8")
            done = subprocess.run([NODE, str(path)], capture_output=True, text=True, timeout=60)
        if done.returncode:
            raise AssertionError(done.stderr)
        cls.out = json.loads(done.stdout.strip().splitlines()[-1])

    def test_every_role_list_names_its_user(self):
        # the new user's list first, then one per user
        self.assertEqual(self.out["marked"], [None, "anna", "boris", "vera"])

    def test_back_on_the_same_user_s_list(self):
        changed = self.out["changed"]
        self.assertEqual(changed["sent"], [["/api/users/boris", "admin"]])
        self.assertTrue(changed["newElement"])
        self.assertTrue(changed["focusOnBoris"])
        self.assertEqual(changed["value"], "admin")

    def test_the_user_gone_the_panel_s_first_field(self):
        gone = self.out["gone"]
        self.assertEqual((gone["tag"], gone["inPanel"], gone["onBody"]), ("input", True, False))

    def test_a_mouse_change_moves_no_focus(self):
        self.assertTrue(self.out["mouse"])


if __name__ == "__main__":
    unittest.main()
