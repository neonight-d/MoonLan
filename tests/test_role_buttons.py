"""The buttons of the cards and panels by role (v0.8.16).

"Hide what my role cannot use" (v0.8.15) hid menu items and Arrange;
the buttons of the cards and panels stayed greyed. Now they follow the
same rule through one helper, roleButton(): hidden when the setting is
on and the role may not use the button, unless something else stops it
too — then greyed with that reason; greyed with the role it needs when
the setting is off; there and ready for a role that may.

Each button of the table runs on the page's own code through `node`.

Run with:  python -m unittest discover -s tests
"""

import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_lag_fold import DOM  # noqa: E402
from web_source import APP, NODE, function, run_page  # noqa: E402

HOST = "02:ee:00:00:07:01"
TRUNK = "trunk:10.1.0.10:Gi0/24"

PAGE = r"""
lang = "en";
const made = [];
const byId = {};
const make = (tag) => { const el = fake(tag); made.push(el); return el; };
__define("document", new Proxy(
  { createElement: make, getElementById: (id) => byId[id] || (byId[id] = make(id === "note-slot" ? "div" : "button")) },
  { get: (target, key) => (key in target ? target[key] : stubDocument[key]) }));
const deep = (el) => (el.children || []).flatMap((c) => (typeof c === "object" ? [c, ...deep(c)] : []));
const state = (button) => button
  ? { shown: !button.classList.contains("hidden"), off: button.classList.contains("off"), why: button.dataset.why }
  : null;
const button = (found) => state(found || null);
topology = {
  switches: [{ ip: "10.1.0.10", name: "core-sw" }],
  hosts: [{ mac: "__HOST__", ip: "10.1.5.7", switch: "10.1.0.10", port: "Gi0/5", monitored: false }],
  trunk_groups: [{ id: "__TRUNK__", switch: "10.1.0.10", port: "Gi0/24", count: 3 }],
  pseudo_switches: [], offline_groups: [], bridges: [], external_networks: [], unlocated: [], links: [],
};
savedLayout = { "host:__HOST__": { x: 0, y: 0, pinned: true } };

function look(role, hide) {
  me = { sign_in: true, name: "anna", role };
  localStorage.setItem(HIDE_UNAVAILABLE_KEY, hide ? "1" : "0");
  const out = {};
  // the device's card: unpin, monitor, name and note
  for (const id of Object.keys(byId)) delete byId[id];
  showDetails("host:__HOST__");
  out.unpin = state(byId["unpin-btn"]);
  out.monitor = state(byId["monitor-btn"]);
  out.note = button(deep(byId["note-slot"]).find((el) => el.getAttribute("id") === "note-btn"));
  // a trunk group's note: a reason that is not the role's
  for (const id of Object.keys(byId)) delete byId[id];
  showDetails("__TRUNK__");
  out.trunkNote = button(deep(byId["note-slot"]).find((el) => el.getAttribute("id") === "note-btn"));
  // the alarm card's Clear
  made.length = 0;
  lastAlarms = { active: [{ id: 1, type: "switch_down", severity: "critical", subject: "10.1.0.10",
                            switch_ip: "10.1.0.10", display: "core-sw", message: "m", ts: 1 }], cleared: [] };
  renderAlarms();
  out.clear = button(made.find((el) => el.classList.contains("alarm-clear")));
  // Notes without a node: Delete
  out.remove = button(deep(orphanRow({ node_id: "pseudo:10.1.0.10:Gi0/9", label: "Room", note: "",
                                      state: "missing" })).concat([]).find((el) => el.classList && el.classList.contains("danger")));
  // Settings -> Polling: Scan now
  settingsData = { sections: ["polling"], settings: [], can_edit: true };
  settingsScanAsk = "polling";
  made.length = 0;
  settingsSection("polling", new Set(["polling"]));
  out.scan = button(made.find((el) => el.textContent === t("setScanNowBtn")));
  return out;
}
__done({ viewerHidden: look("viewer", true), viewerGrey: look("viewer", false),
         user: look("user", true), need: fmt("reasonNeedRole", { role: t("role_user") }),
         trunk: t("reasonTrunkGroup") });
""".replace("__HOST__", HOST).replace("__TRUNK__", TRUNK)

BUTTONS = ("clear", "note", "unpin", "monitor", "remove", "scan")


@unittest.skipUnless(NODE, "node is not installed")
class RoleButtonsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = run_page(DOM + PAGE)

    def test_a_viewer_with_the_setting_sees_none_of_them(self):
        for name in BUTTONS:
            with self.subTest(name):
                self.assertFalse(self.out["viewerHidden"][name]["shown"])

    def test_without_the_setting_they_are_greyed_with_the_role(self):
        for name in BUTTONS:
            with self.subTest(name):
                self.assertEqual(self.out["viewerGrey"][name],
                                 {"shown": True, "off": True, "why": self.out["need"]})

    def test_a_user_has_them(self):
        for name in BUTTONS:
            with self.subTest(name):
                self.assertEqual(self.out["user"][name], {"shown": True, "off": False, "why": ""})

    def test_another_reason_keeps_it_greyed(self):
        trunk = {"shown": True, "off": True, "why": self.out["trunk"]}
        self.assertEqual(self.out["user"]["trunkNote"], trunk)
        # the role's reason does not hide what is stopped by another
        self.assertEqual(self.out["viewerHidden"]["trunkNote"], trunk)


class SourceTest(unittest.TestCase):
    def test_one_helper_for_all_of_them(self):
        self.assertNotRegex(APP, r"gateButton\([^;]*needRole\(")
        self.assertNotIn("disabled: Boolean(needRole(", APP)
        self.assertEqual(len(re.findall(r"roleButton\(", APP)), 7)  # the helper and six buttons

    def test_the_setting_redraws_cards_and_panels(self):
        body = function("setHideUnavailable")
        for what in ("showDetails(shownDetails.id)", "renderAlarms()", "renderOrphans()",
                     "renderSettings()"):
            self.assertIn(what, body)


if __name__ == "__main__":
    unittest.main()
