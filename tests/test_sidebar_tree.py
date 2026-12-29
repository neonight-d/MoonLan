"""Node-based unit tests for sidebar List|Tree infrastructure tree builder (v0.9.0)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from web_source import NODE, run_page

SCRIPT = r"""
lang = "en";
const topoStp = {
  switches: [
    {
      ip: "192.0.2.1", name: "core-sw", ping_up: true,
      ports_up: 10, stp_root: true, state: "fresh",
    },
    {
      ip: "192.0.2.2", name: "sw-a", ping_up: true,
      ports_up: 6, stp_root: false, state: "fresh",
    },
    {
      ip: "192.0.2.3", name: "sw-b", ping_up: true,
      ports_up: 4, stp_root: false, state: "fresh",
    },
    {
      ip: "192.0.2.9", name: "island-sw", ping_up: false,
      ports_up: 2, stp_root: false, state: "fresh",
    },
  ],
  links: [
    {
      a: "192.0.2.1", a_port: "Po1", b: "192.0.2.2", b_port: "Po1",
      speed_mbps: 2000, stp_blocking: false, lag: { count: 2, active: 1 },
    },
    {
      a: "192.0.2.2", a_port: "Gi0/2", b: "192.0.2.3", b_port: "Gi0/1",
      speed_mbps: 1000, stp_blocking: false,
    },
    // Ring backup link (STP blocking) -> must NOT duplicate sw-b subtree
    {
      a: "192.0.2.1", a_port: "Gi0/10", b: "192.0.2.3", b_port: "Gi0/2",
      speed_mbps: 1000, stp_blocking: true,
    },
  ],
  hosts: [
    {
      mac: "02:00:00:00:00:aa", router_ip: "198.51.100.1", name: "gw-1",
      switch: "192.0.2.1", port: "Gi0/21", ping_up: true,
      router: { interfaces: [{ name: "bond1" }] },
    },
  ],
  bridges: [],
};
const treeStp = buildInfraTree(topoStp);

// Search matching sw-b keeps its ancestors core-sw and sw-a
const hit = markTreeSearchMatches(treeStp, "sw-b");

// Fallback to max-degree switch when no stp_root is set
const topoNoRoot = {
  switches: [
    { ip: "192.0.2.10", name: "leaf-1", ping_up: true, ports_up: 2, state: "fresh" },
    { ip: "192.0.2.20", name: "hub", ping_up: true, ports_up: 2, state: "fresh" },
    { ip: "192.0.2.30", name: "leaf-2", ping_up: true, ports_up: 2, state: "fresh" },
  ],
  links: [
    { a: "192.0.2.10", a_port: "Gi0/1", b: "192.0.2.20", b_port: "Gi0/1" },
    { a: "192.0.2.20", a_port: "Gi0/2", b: "192.0.2.30", b_port: "Gi0/1" },
  ],
  hosts: [],
  bridges: [],
};
const treeNoRoot = buildInfraTree(topoNoRoot);

__done({
  treeStp,
  matched: [...hit.matched],
  ancestors: [...hit.ancestors],
  treeNoRoot,
});
"""


@unittest.skipUnless(NODE, "needs node to run the page's JavaScript")
class SidebarTreeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = run_page(SCRIPT, {})

    def test_stp_root_multi_component_ring_and_router(self):
        roots = self.out["treeStp"]
        # Two components: core-sw (STP root) and disconnected island-sw
        self.assertEqual([r["ip"] for r in roots], ["192.0.2.1", "192.0.2.9"])
        core = roots[0]
        self.assertTrue(core["stpRoot"])
        # core has child sw-a and router gw-1 (sw-b is under sw-a, not duplicated)
        child_ids = [c["id"] for c in core["children"]]
        self.assertIn("sw:192.0.2.2", child_ids)
        self.assertIn("host:02:00:00:00:00:aa", child_ids)
        self.assertNotIn("sw:192.0.2.3", child_ids)

        sw_a = next(c for c in core["children"] if c["id"] == "sw:192.0.2.2")
        self.assertEqual((sw_a["parentPort"], sw_a["nodePort"]), ("Po1", "Po1"))
        self.assertTrue(sw_a["lag"]["degraded"])
        self.assertEqual(sw_a["lag"]["active"], 1)
        self.assertEqual(sw_a["lag"]["total"], 2)

        sw_b = sw_a["children"][0]
        self.assertEqual(sw_b["id"], "sw:192.0.2.3")
        # STP blocking ring link attached as backupLink badge, no loop
        self.assertEqual(len(sw_b["backupLinks"]), 1)
        self.assertTrue(sw_b["backupLinks"][0]["blocking"])

        router = next(c for c in core["children"] if c["kind"] == "router")
        self.assertEqual(router["parentPort"], "Gi0/21")
        self.assertEqual(router["nodePort"], "bond1")

    def test_search_matches_child_and_keeps_ancestors(self):
        self.assertEqual(self.out["matched"], ["sw:192.0.2.3"])
        self.assertEqual(
            set(self.out["ancestors"]), {"sw:192.0.2.1", "sw:192.0.2.2"}
        )

    def test_max_degree_fallback_without_stp_root(self):
        roots = self.out["treeNoRoot"]
        self.assertEqual(len(roots), 1)
        self.assertEqual(roots[0]["ip"], "192.0.2.20")
        self.assertEqual(len(roots[0]["children"]), 2)


if __name__ == "__main__":
    unittest.main()
