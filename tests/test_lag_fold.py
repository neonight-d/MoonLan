"""An aggregate's members folded under its row in the ports panel (v0.8.15).

renderPorts used to draw an aggregate and its members as rows of their
own in the general order: three rows about one cable. Now the members
go right under the aggregate, indented and folded; the folded row says
how many members are up and warns of one that is not, shows a member's
loop, and the switch's own number of the group when it gave one. What
was unfolded stays unfolded through the redraws of the rates.

The page's own renderPorts runs through node (tests/web_source.py) on a
small DOM of the test's own.

Run with:  python -m unittest discover -s tests
"""

import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from web_source import NODE, STYLE, function, run_js, run_page  # noqa: E402

LAG = "LAG Gi0/1+Gi0/2"

DOM = r"""
function fake(tag) {
  const set = new Set();
  const attrs = {};
  const listeners = {};
  const el = {
    tag, children: [], title: "", type: "", style: {}, dataset: {},
    classList: {
      add: (...c) => c.forEach((x) => set.add(x)), remove: (...c) => c.forEach((x) => set.delete(x)),
      contains: (c) => set.has(c),
      toggle: (c, on) => ((on === undefined ? !set.has(c) : on) ? set.add(c) : set.delete(c)),
    },
    setAttribute: (k, v) => { attrs[k] = String(v); },
    getAttribute: (k) => (k in attrs ? attrs[k] : null),
    addEventListener: (type, fn) => { (listeners[type] = listeners[type] || []).push(fn); },
    click: () => { for (const fn of listeners.click || []) fn({ target: el }); },
    append: (...nodes) => { for (const n of nodes) el.children.push(typeof n === "object" ? n : { text: String(n) }); },
    insertBefore: (node, before) => { el.children.splice(Math.max(0, el.children.indexOf(before)), 0, node); },
    replaceChildren: (...nodes) => { el.children = nodes; },
    remove: () => { el.removed = true; },
    scrollIntoView: () => { el.scrolled = true; },
    get lastChild() { return el.children[el.children.length - 1]; },
    get childNodes() { return el.children; },
    get textContent() {
      return el.own !== undefined ? el.own
        : el.children.filter((c) => !c.removed).map((c) => (c.text !== undefined ? c.text : c.textContent)).join("");
    },
    set textContent(v) { el.own = String(v); el.children = []; },
  };
  Object.defineProperty(el, "className", {
    get: () => [...set].join(" "),
    set: (v) => { set.clear(); String(v).split(/\s+/).filter(Boolean).forEach((c) => set.add(c)); },
  });
  return el;
}
const stubDocument = document;
__define("document", new Proxy({ createElement: (tag) => fake(tag) },
  { get: (target, key) => (key in target ? target[key] : stubDocument[key]) }));
els.portsBody = fake("tbody");
els.portsTitle = fake("h3");
markSilentColumns = () => {};
const find = (el, cls) => el.classList && el.classList.contains(cls) ? el
  : (el.children || []).map((c) => find(c, cls)).find(Boolean) || null;
const all = (el) => (el.children || []).flatMap((c) => [c, ...all(c)]);
const rows = () => els.portsBody.children.map((tr) => {
  const fold = find(tr, "port-fold");
  const marks = find(tr, "port-marks");
  const cells = tr.children;
  return {
    name: find(tr, "port-name").textContent,
    member: tr.classList.contains("port-member"),
    highlight: tr.classList.contains("highlight"),
    scrolled: !!tr.scrolled,
    fold: fold ? fold.getAttribute("aria-expanded") : null,
    marks: marks && !marks.removed ? marks.textContent.trim() : "",
    // the warning sits with the members since v0.8.16, a level down
    warn: marks ? all(marks).filter((c) => c.className === "chip warn").map((c) => c.title) : [],
    order: marks ? all(marks).map((c) => c.className).filter(Boolean) : [],
    title: cells[0].title,
    loop: cells[cells.length - 1].textContent,
    loopTitle: cells[cells.length - 1].title,
  };
});
const clickFold = (name) => {
  const tr = els.portsBody.children.find((r) => find(r, "port-name").textContent.startsWith(name));
  find(tr, "port-fold").click();
};
"""


def port(name, **more):
    row = {
        "if_index": more.pop("if_index", 1), "name": name, "oper_up": True,
        "is_physical": True, "speed_mbps": 1000, "lag": "", "aggregate": False,
        "members": [], "in_mbps": 1.0, "out_mbps": 1.0, "errors_per_min": 0,
        "discards_per_min": 0, "rate_ts": 1, "rate_age_seconds": 1, "hosts": 0,
        "monitored_hosts": 0, "suspect_macs": [], "suspect_samples": [],
        "flaps": 0, "flaps_last": 0, "lldp": [], "lldp_forwarded": False,
        "lldp_crowded": False, "label": "", "loop": {"state": "ok"},
        "external": False, "uplink_hint": None,
    }
    row.update(more)
    return row


def ports(down=False, loop=False, lag_id=None):
    aggregate = port(LAG, if_index=-1, is_physical=False, aggregate=True,
                     members=["Gi0/1", "Gi0/2"], loop=None)
    if lag_id is not None:
        aggregate["lag_id"] = lag_id
    member_extra = {"lag_id": lag_id} if lag_id is not None else {}
    return {
        "switch": "10.1.0.10", "name": "core-sw", "columns": {}, "thresholds": {},
        "rates": {}, "loop_detection": {"polled": True},
        "ports": [
            port("Gi0/1", if_index=1, lag=LAG, **member_extra),
            aggregate,
            port("Gi0/3", if_index=3),
            port("Gi0/2", if_index=2, lag=LAG, oper_up=not down,
                 loop={"state": "loop", "raw": "2"} if loop else {"state": "ok"},
                 **member_extra),
            port("Gi0/9", if_index=9, lag="LAG Gi0/7+Gi0/8"),
        ],
    }


@unittest.skipUnless(NODE, "node is not installed")
class FoldTest(unittest.TestCase):
    def run_ports(self, code, data=None):
        return run_page(DOM + code, data or ports())

    def test_folded_by_default(self):
        out = self.run_ports("renderPorts(__DATA); __done(rows());")
        self.assertEqual([r["name"] for r in out], [LAG, "Gi0/3", "Gi0/9 (LAG Gi0/7+Gi0/8)"])
        self.assertEqual(out[0]["fold"], "false")
        self.assertIn("2 of 2 members up", out[0]["marks"])
        self.assertEqual(out[0]["warn"], [])
        # the member of an aggregate not in the table stays where it was
        self.assertFalse(out[2]["member"])

    def test_unfolding_puts_the_members_under_it_in_its_order(self):
        out = self.run_ports(
            "renderPorts(__DATA); clickFold('LAG'); __done(rows());"
        )
        self.assertEqual([r["name"] for r in out][:3], [LAG, "Gi0/1", "Gi0/2"])
        self.assertEqual(out[0]["fold"], "true")
        self.assertTrue(out[1]["member"] and out[2]["member"])
        self.assertEqual(out[1]["title"], "member of " + LAG)

    def test_unfolded_survives_the_redraw_and_folds_again(self):
        out = self.run_ports(
            "renderPorts(__DATA); clickFold('LAG'); renderPorts(__DATA); const kept = rows();"
            "clickFold('LAG'); renderPorts(__DATA); __done([kept, rows()]);"
        )
        self.assertEqual(len(out[0]), 5)
        self.assertEqual(len(out[1]), 3)

    def test_the_highlighted_member_unfolds_its_aggregate_once(self):
        out = self.run_ports(
            "portsHighlight = 'Gi0/2'; renderPorts(__DATA); const first = rows();"
            "clickFold('LAG'); renderPorts(__DATA); __done([first, rows()]);"
        )
        first, folded = out
        member = next(r for r in first if r["name"] == "Gi0/2")
        self.assertTrue(member["member"] and member["highlight"] and member["scrolled"])
        self.assertEqual(len(folded), 3)

    def test_a_member_down_warns_on_the_folded_row(self):
        out = self.run_ports("renderPorts(__DATA); __done(rows());", ports(down=True))
        self.assertIn("1 of 2 members up", out[0]["marks"])
        self.assertIn("1 of 2 down", out[0]["marks"])
        self.assertEqual(out[0]["warn"], ["Gi0/2"])

    def test_a_members_loop_shows_on_the_folded_row(self):
        out = self.run_ports(
            "renderPorts(__DATA); const folded = rows(); clickFold('LAG');"
            "__done([folded, rows()]);", ports(loop=True))
        folded, unfolded = out
        self.assertEqual(folded[0]["loop"], "LOOP")
        self.assertTrue(folded[0]["loopTitle"].startswith("Gi0/2"))
        self.assertEqual(unfolded[0]["loop"], "")
        self.assertEqual(unfolded[2]["loop"], "LOOP")

    def test_the_switchs_number_of_the_group(self):
        out = self.run_ports(
            "renderPorts(__DATA); clickFold('LAG'); __done(rows());", ports(lag_id=1))
        self.assertEqual(out[0]["name"], "LAG 1 · Gi0/1+Gi0/2")
        self.assertEqual(out[1]["title"], "member of LAG 1 · Gi0/1+Gi0/2")

    def test_russian(self):
        out = self.run_ports(
            "lang = 'ru'; renderPorts(__DATA); __done(rows());", ports(down=True))
        self.assertIn("участников 1 из 2", out[0]["marks"])
        self.assertIn("1 из 2 не в работе", out[0]["marks"])

    def test_a_phone_draws_the_same_rows(self):
        out = self.run_ports(
            "__define('matchMedia', (q) => ({ matches: true, media: q, addEventListener() {}, removeEventListener() {} }));"
            "renderPorts(__DATA); clickFold('LAG'); __done(rows());")
        self.assertEqual([r["name"] for r in out][:3], [LAG, "Gi0/1", "Gi0/2"])
        self.assertIn("2 of 2 members up", out[0]["marks"])


@unittest.skipUnless(NODE, "node is not installed")
class NumberTest(unittest.TestCase):
    def test_the_link_and_its_ports(self):
        link = {"a": "10.1.0.10", "b": "10.1.0.21", "a_port": LAG,
                "b_port": "LAG Gi0/15+Gi0/16",
                "lag": {"count": 2, "a_id": 1}}
        out = run_js(["lagLabel", "linkPortLabel"],
                     f"[linkPortLabel({json.dumps(link)}, {json.dumps(LAG)}),"
                     f" linkPortLabel({json.dumps(link)}, 'LAG Gi0/15+Gi0/16'),"
                     f" lagLabel('bond1', null)]")
        self.assertEqual(out, ["LAG 1 · Gi0/1+Gi0/2", "LAG Gi0/15+Gi0/16", "bond1"])

    def test_the_link_card_and_the_alarm_card(self):
        self.assertIn('"LAG " + id', function("showLinkDetails"))
        self.assertIn("lagLabel(a.port, a.lag_id)", function("renderAlarms"))


@unittest.skipUnless(NODE, "node is not installed")
class MarksTest(unittest.TestCase):
    """An aggregate's row never runs into the next column (v0.8.16)"""

    def test_the_members_come_first(self):
        out = run_page(DOM + "renderPorts(__DATA); __done(rows());", ports(down=True))
        self.assertEqual(out[0]["order"][:4], ["port-lag-state", "port-members", "chip warn", "chip"])
        self.assertEqual(out[0]["marks"], "1 of 2 members up 1 of 2 down aggregate")

    def test_the_name_cell_wraps_and_keeps_within_itself(self):
        rule = re.search(r"\n\.ports-table tbody td:first-child \{([^}]*)\}", STYLE).group(1)
        self.assertIn("white-space: normal", rule)
        self.assertIn("overflow: hidden", rule)
        self.assertRegex(STYLE, r"\.ports-table \.port-name \{ overflow-wrap: anywhere; \}")
        # each mark whole: the cell breaks between them
        self.assertRegex(STYLE, r"\.ports-table \.port-marks \.chip,\s*\.ports-table "
                                r"\.port-marks \.port-members \{ white-space: nowrap; \}")
        # a phone: the members on lines of their own, the rest cut short
        phone = STYLE[STYLE.index("@media (max-width: 720px)"):]
        self.assertIn(".ports-table .port-lag-state { display: block; white-space: normal; }", phone)
        self.assertIn("text-overflow: ellipsis;", phone[:phone.index(".port-lag-state")])


class SourceTest(unittest.TestCase):
    def test_the_fold_is_a_button_with_aria_expanded(self):
        source = function("renderPorts")
        self.assertIn('fold.setAttribute("aria-expanded"', source)
        self.assertIn('document.createElement("button")', source)
        self.assertIn("portsUnfolded", source)


if __name__ == "__main__":
    unittest.main()
