""""Show on map" in an alarm's card (v0.8.15).

alarmTargets(alarm) finds on the current map what an alarm is about —
a device (or the node it is drawn as), a switch, everything drawn on a
port, an aggregate's link and both its ends, a bridge — and nothing for
an alarm that is no place on the map. The button brings the map to it
and selects it; on a computer the alarms panel stays open, on a phone
the map's tab is shown first.

Run with:  python -m unittest discover -s tests
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_lag_fold import DOM  # noqa: E402
from web_source import NODE, run_page  # noqa: E402

CORE, ACCESS, OTHER = "10.1.0.10", "10.1.0.21", "10.1.0.22"
TOPOLOGY = {
    "switches": [{"ip": CORE}, {"ip": ACCESS}, {"ip": OTHER}],
    "links": [
        {"a": CORE, "b": ACCESS, "a_port": "Gi0/1", "b_port": "Gi0/25"},
        {"a": CORE, "b": OTHER, "a_port": "LAG Gi0/3+Gi0/4", "b_port": "Gi0/26",
         "lag": {"count": 2}},
    ],
    "hosts": [
        {"mac": "02:ee:00:00:00:01", "switch": ACCESS, "port": "Gi0/5"},
        {"mac": "02:ee:00:00:00:02", "switch": ACCESS, "port": "Gi0/8", "via": "pseudo:10.1.0.21:Gi0/8"},
        {"mac": "02:ee:00:00:00:03", "switch": ACCESS, "port": "Gi0/8", "via": "pseudo:10.1.0.21:Gi0/8"},
        {"mac": "02:ee:00:00:00:04", "switch": ACCESS, "port": "Gi0/9",
         "merged_into": "bridge:02:ee:00:00:55:01"},
    ],
    "pseudo_switches": [{"id": "pseudo:10.1.0.21:Gi0/8", "switch": ACCESS, "port": "Gi0/8"}],
    "offline_groups": [{"id": "offline:10.1.0.21:Gi0/8", "switch": ACCESS, "port": "Gi0/8"}],
    "trunk_groups": [], "external_networks": [],
    "bridges": [{"id": "bridge:02:ee:00:00:55:01", "chassis_id": "02:ee:00:00:55:01",
                 "switch": ACCESS, "port": "Gi0/9"}],
    "unlocated": [{"mac": "02:ee:00:00:00:09"}],
}

CASES = {
    "host": {"type": "host_down", "subject": "02:ee:00:00:00:01"},
    "merged": {"type": "new_mac", "subject": "02:ee:00:00:00:04"},
    "offmap": {"type": "host_down", "subject": "02:ee:00:00:00:09"},
    "gone": {"type": "host_down", "subject": "02:ee:00:00:00:77"},
    "switch": {"type": "switch_down", "subject": ACCESS, "switch_ip": ACCESS},
    "stale_unknown": {"type": "switch_stale", "subject": "10.1.0.99", "switch_ip": "10.1.0.99"},
    # as /api/alarms gives it since v0.8.16: switch_ip is the subject
    "stale": {"type": "switch_stale", "subject": ACCESS, "switch_ip": ACCESS},
    "port": {"type": "port_hosts_down", "subject": ACCESS + ":Gi0/8", "switch_ip": ACCESS, "port": "Gi0/8"},
    "uplink": {"type": "port_errors", "subject": ACCESS + ":Gi0/25", "switch_ip": ACCESS, "port": "Gi0/25"},
    "lag": {"type": "port_util", "subject": CORE + ":lag[Gi0/3+Gi0/4]", "switch_ip": CORE,
            "port": "LAG Gi0/3+Gi0/4"},
    "degraded": {"type": "lag_degraded", "subject": CORE + ":lag[Gi0/3+Gi0/4]", "switch_ip": CORE,
                 "port": "LAG Gi0/3+Gi0/4"},
    "bridge": {"type": "unmanaged_bridge_detected", "subject": "02:ee:00:00:55:01",
               "switch_ip": ACCESS, "port": "Gi0/9"},
    "fragmented": {"type": "stp_fragmented", "subject": "network"},
    "cert": {"type": "tls_cert_expiring", "subject": "moonlan.test"},
}


@unittest.skipUnless(NODE, "node is not installed")
class TargetsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = run_page(
            "topology = __DATA.topology; const out = {};"
            "for (const [k, a] of Object.entries(__DATA.cases)) out[k] = alarmTargets(a);"
            "__done(out);",
            {"topology": TOPOLOGY, "cases": CASES},
        )

    def test_a_device(self):
        self.assertEqual(self.out["host"], {"nodes": ["host:02:ee:00:00:00:01"], "edges": []})
        self.assertEqual(self.out["merged"]["nodes"], ["bridge:02:ee:00:00:55:01"])
        self.assertEqual(self.out["offmap"], {"nodes": [], "edges": [], "card": "unloc:02:ee:00:00:00:09"})
        self.assertIsNone(self.out["gone"])

    def test_a_switch(self):
        self.assertEqual(self.out["switch"]["nodes"], ["sw:" + ACCESS])
        self.assertEqual(self.out["stale"]["nodes"], ["sw:" + ACCESS])
        self.assertIsNone(self.out["stale_unknown"])

    def test_a_port_and_everything_on_it(self):
        self.assertEqual(set(self.out["port"]["nodes"]), {
            "sw:" + ACCESS, "host:02:ee:00:00:00:02", "host:02:ee:00:00:00:03",
            "pseudo:10.1.0.21:Gi0/8", "offline:10.1.0.21:Gi0/8",
        })
        self.assertEqual(set(self.out["uplink"]["nodes"]), {"sw:" + ACCESS, "sw:" + CORE})
        self.assertEqual(self.out["uplink"]["edges"], [f"link:{CORE}|{ACCESS}"])

    def test_an_aggregate_is_its_link_and_both_ends(self):
        for key in ("lag", "degraded"):
            with self.subTest(key):
                self.assertEqual(set(self.out[key]["nodes"]), {"sw:" + CORE, "sw:" + OTHER})
                self.assertEqual(self.out[key]["edges"], [f"link:{CORE}|{OTHER}"])

    def test_a_bridge(self):
        self.assertEqual(self.out["bridge"]["nodes"], ["bridge:02:ee:00:00:55:01"])

    def test_no_place_on_the_map(self):
        self.assertIsNone(self.out["fragmented"])
        self.assertIsNone(self.out["cert"])


SHOW = DOM + r"""
topology = __DATA.topology;
const calls = [];
// a view that moves as vis's does: at once, unless animated
const view = { position: { x: 0, y: 0 }, scale: 1 };
network = __visNetwork({
  setSelection: (s) => calls.push(["select", s.nodes, s.edges]),
  getViewPosition: () => ({ ...view.position }), getScale: () => view.scale,
  getPositions: (ids) => Object.fromEntries(ids.map((id) => [id, { x: 10, y: 20 }])),
  fit: (o) => { calls.push(["fit", o.nodes]); view.position = { x: 5, y: 5 }; view.scale = 0.9; },
  moveTo: (o) => {
    calls.push(["moveTo", o.position, o.scale, !!o.animation]);
    if (!o.animation) { view.position = { ...o.position }; view.scale = o.scale; }
  },
  redraw() {}, canvas: { frame: { canvas: { clientWidth: 1200 } } },
});
els.alarms = fake("div");
els.alarms.getBoundingClientRect = () => ({ width: 400 });
showToast = (text) => calls.push(["toast", text]);
showDetails = (id) => calls.push(["card", id]);
phoneGoTab = async (tab) => calls.push(["tab", tab]);
"""


@unittest.skipUnless(NODE, "node is not installed")
class ShowTest(unittest.TestCase):
    def test_a_computer_fits_beside_the_open_panel(self):
        out = run_page(SHOW + r"""
(async () => {
  await showAlarmOnMap(__DATA.cases.port);
  __done({ calls, open: !els.alarms.classList.contains("hidden") });
})();
""", {"topology": TOPOLOGY, "cases": CASES})
        kinds = [c[0] for c in out["calls"]]
        self.assertEqual(kinds, ["select", "fit", "moveTo", "moveTo"])
        self.assertEqual(set(out["calls"][1][1]), set(out["calls"][0][1]))
        last = out["calls"][-1]
        # the scale shrinks to what the panel leaves, the middle moves
        self.assertAlmostEqual(last[2], 0.9 * 800 / 1200)
        self.assertAlmostEqual(last[1]["x"], 5 + 200 / (0.9 * 800 / 1200))
        self.assertTrue(last[3])
        self.assertTrue(out["open"])
        self.assertNotIn("card", kinds)

    def test_one_target_is_centred_without_its_card(self):
        out = run_page(SHOW + r"""
(async () => { await showAlarmOnMap(__DATA.cases.switch); __done(calls); })();
""", {"topology": TOPOLOGY, "cases": CASES})
        self.assertEqual([c[0] for c in out], ["select", "moveTo", "moveTo", "moveTo"])
        self.assertEqual(out[-1][2], 1.2)
        self.assertAlmostEqual(out[-1][1]["x"], 10 + 200 / 1.2)

    def test_a_phone_shows_the_map_first(self):
        out = run_page(SHOW + r"""
__define('matchMedia', (q) => ({ matches: true, media: q, addEventListener() {}, removeEventListener() {} }));
(async () => { await showAlarmOnMap(__DATA.cases.host); __done(calls); })();
""", {"topology": TOPOLOGY, "cases": CASES})
        self.assertEqual(out[0], ["tab", "map"])

    def test_a_device_off_the_map_opens_its_card(self):
        out = run_page(SHOW + r"""
(async () => { await showAlarmOnMap(__DATA.cases.offmap); __done(calls); })();
""", {"topology": TOPOLOGY, "cases": CASES})
        self.assertEqual(out, [["toast", "The device is not on the map now"],
                               ["card", "unloc:02:ee:00:00:00:09"]])

    def test_the_button_is_there_or_not(self):
        out = run_page(DOM + r"""
topology = __DATA.topology;
lastAlarms = { active: [__DATA.cases.port, __DATA.cases.fragmented].map((a, i) => ({ ...a, id: i, severity: "warning", ts_raised: 1 })), cleared: [] };
els.alarmsBody = fake("div");
renderAlarms();
const findAll = (el, cls, out = []) => {
  if (el.classList && el.classList.contains(cls)) out.push(el);
  for (const c of el.children || []) findAll(c, cls, out);
  return out;
};
__done(findAll(els.alarmsBody, "alarm-map").length);
""", {"topology": TOPOLOGY, "cases": CASES})
        self.assertEqual(out, 1)


class MetaTest(unittest.TestCase):
    """switch_stale is a switch's alarm in /api/alarms too (v0.8.16)"""

    def test_the_switch_is_the_subject(self):
        from moonlan.routes import alarms
        names = {ACCESS: "access-sw-1"}
        for kind in ("switch_stale", "switch_down"):
            with self.subTest(kind):
                meta = alarms._alarm_meta({"type": kind, "subject": ACCESS}, {}, names)
                self.assertEqual(meta, {"display": "access-sw-1", "switch_ip": ACCESS,
                                        "switch_name": "access-sw-1", "port": ""})
        # a switch with no name yet: its address, as before
        meta = alarms._alarm_meta({"type": "switch_stale", "subject": OTHER}, {}, names)
        self.assertEqual((meta["display"], meta["switch_ip"]), (OTHER, OTHER))


if __name__ == "__main__":
    unittest.main()
