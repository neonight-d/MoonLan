"""Device & router LAG members, degradation cues, and Show-on-map targets (v0.8.21)."""

from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import service_fixture  # noqa: F401  (sets MOONLAN_CONFIG first)
from asgi_client import call
from test_alarm_on_map import DOM
from web_source import NODE, run_page

from moonlan import server
from moonlan.routes import topology as routes_topology
from moonlan.snmp_collector import PortInfo, SwitchData
from moonlan.topology import merge_lldp_links

SW = "192.0.2.10"
RTR_MAC = "02:aa:bb:cc:dd:01"
PLAIN_MAC = "02:aa:bb:cc:dd:02"


def _make_switch(port16_up: bool = True) -> SwitchData:
    sw = SwitchData(ip=SW, reachable=True, sys_name="sw1.example.test")
    sw.ports[15] = PortInfo(if_index=15, name="Gi0/15", oper_up=True, speed_mbps=1000)
    sw.ports[16] = PortInfo(if_index=16, name="Gi0/16", oper_up=port16_up, speed_mbps=1000)
    sw.ports[5] = PortInfo(if_index=5, name="Gi0/5", oper_up=True, speed_mbps=1000)
    sw.ports[-15] = PortInfo(if_index=-15, name="LAG Gi0/15+Gi0/16", oper_up=False)
    sw.lag_groups = {15: [15, 16]}
    return sw


class DeviceLagTopologyApiTest(unittest.TestCase):
    def _topology_with(self, sw: SwitchData) -> tuple[dict, dict]:
        raw_state = {
            "switches": [{"ip": SW, "name": "sw1.example.test", "port_prefix": "Gi0/"}],
            "links": [],
            "hosts": [
                {
                    "mac": RTR_MAC,
                    "ip": "198.51.100.1",
                    "name": "gw.example.test",
                    "switch": SW,
                    "port": "LAG Gi0/15+Gi0/16",
                    "router_ip": "198.51.100.1",
                },
                {
                    "mac": PLAIN_MAC,
                    "ip": "198.51.100.50",
                    "name": "pc.example.test",
                    "switch": SW,
                    "port": "Gi0/5",
                },
            ],
            "pseudo_switches": [
                {"id": f"pseudo:{SW}:LAG", "switch": SW, "port": "LAG Gi0/15+Gi0/16"},
            ],
            "offline_groups": [
                {"id": f"offline:{SW}:LAG", "switch": SW, "port": "LAG Gi0/15+Gi0/16"},
            ],
            "trunk_groups": [
                {"id": f"trunk:{SW}:LAG", "switch": SW, "port": "LAG Gi0/15+Gi0/16"},
            ],
            "bridges": [
                {
                    "id": "bridge:02:aa:bb:cc:ff:01",
                    "chassis_id": "02:aa:bb:cc:ff:01",
                    "name": "sw-unmanaged",
                    "switch": SW,
                    "port": "LAG Gi0/15+Gi0/16",
                },
            ],
            "external_networks": [
                {"id": f"ext:{SW}:LAG", "switch": SW, "port": "LAG Gi0/15+Gi0/16", "count": 2},
                {"id": f"ext:{SW}:Gi0/5", "switch": SW, "port": "Gi0/5", "count": 1},
            ],
            "unlocated": [],
            "stp": None,
        }
        snapshot = copy.deepcopy(raw_state)
        fake_state = mock.MagicMock()
        fake_state.as_dict.side_effect = lambda: dict(raw_state)
        with (
            mock.patch.object(server.rt, "state", fake_state),
            mock.patch.object(server.rt, "switch_data", {SW: sw}),
        ):
            resp = call(server.app, "GET", "/api/topology")
        self.assertEqual(resp.status, 200)
        return resp.json(), snapshot

    def test_topology_attaches_lag_on_all_collections_normal_and_degraded_without_mutating_state(self):
        # Normal: 2 of 2 up
        topo_ok, snapshot_ok = self._topology_with(_make_switch(port16_up=True))
        hosts_ok = {h["mac"]: h for h in topo_ok["hosts"]}
        self.assertEqual(
            hosts_ok[RTR_MAC]["lag"],
            {
                "members": [
                    {"name": "Gi0/15", "up": True},
                    {"name": "Gi0/16", "up": True},
                ],
                "up": 2,
                "total": 2,
                "degraded": False,
            },
        )
        # Plain ports omit the `lag` key completely
        self.assertNotIn("lag", hosts_ok[PLAIN_MAC])
        ext_ok = {e["id"]: e for e in topo_ok["external_networks"]}
        self.assertIn("lag", ext_ok[f"ext:{SW}:LAG"])
        self.assertNotIn("lag", ext_ok[f"ext:{SW}:Gi0/5"])
        for section in ("pseudo_switches", "offline_groups", "trunk_groups", "bridges"):
            self.assertEqual(topo_ok[section][0]["lag"]["up"], 2)
            self.assertFalse(topo_ok[section][0]["lag"]["degraded"])
        # rt.state dictionary was not mutated
        self.assertNotIn("lag", snapshot_ok["hosts"][0])

        # Degraded: Gi0/16 down -> 1 of 2
        topo_deg, _ = self._topology_with(_make_switch(port16_up=False))
        hosts_deg = {h["mac"]: h for h in topo_deg["hosts"]}
        self.assertEqual(
            hosts_deg[RTR_MAC]["lag"],
            {
                "members": [
                    {"name": "Gi0/15", "up": True},
                    {"name": "Gi0/16", "up": False},
                ],
                "up": 1,
                "total": 2,
                "degraded": True,
            },
        )
        for section in ("pseudo_switches", "offline_groups", "trunk_groups", "bridges"):
            self.assertTrue(topo_deg[section][0]["lag"]["degraded"])
            self.assertEqual(topo_deg[section][0]["lag"]["up"], 1)

    def test_links_and_trunk_groups_stay_in_sync_on_live_flips(self):
        peer = "192.0.2.20"
        sw_a = _make_switch(port16_up=True)
        sw_b = SwitchData(ip=peer, reachable=True, sys_name="sw2.example.test")
        sw_b.ports[25] = PortInfo(
            if_index=25, name="1/25", oper_up=True, speed_mbps=1000
        )
        sw_b.ports[26] = PortInfo(
            if_index=26, name="1/26", oper_up=True, speed_mbps=1000
        )
        sw_b.ports[-25] = PortInfo(if_index=-25, name="LAG 1/25+1/26", oper_up=False)
        sw_b.lag_groups = {25: [25, 26]}
        raw_state = {
            "switches": [
                {"ip": SW, "name": "sw1.example.test", "port_prefix": "Gi0/"},
                {"ip": peer, "name": "sw2.example.test", "port_prefix": "1/"},
            ],
            "links": [
                {
                    "a": SW,
                    "b": peer,
                    "a_port": "LAG Gi0/15+Gi0/16",
                    "b_port": "LAG 1/25+1/26",
                    "speed_mbps": 2000,
                    "source": "both",
                    "lag": {
                        "members": ["Gi0/15", "Gi0/16"],
                        "count": 2,
                        "active": 2,
                        "a_members": ["Gi0/15", "Gi0/16"],
                        "b_members": ["1/25", "1/26"],
                        "a_states": [True, True],
                        "b_states": [True, True],
                        "trunk": True,
                    },
                }
            ],
            "hosts": [
                {
                    "mac": RTR_MAC,
                    "ip": "198.51.100.1",
                    "name": "gw.example.test",
                    "switch": SW,
                    "port": "LAG Gi0/15+Gi0/16",
                },
                {
                    "mac": PLAIN_MAC,
                    "ip": "198.51.100.50",
                    "name": "pc.example.test",
                    "switch": SW,
                    "port": "Gi0/5",
                },
            ],
            "trunk_groups": [
                {"id": f"trunk:{SW}:LAG", "switch": SW, "port": "LAG Gi0/15+Gi0/16"},
            ],
            "pseudo_switches": [],
            "offline_groups": [],
            "bridges": [],
            "external_networks": [],
            "unlocated": [],
            "stp": None,
        }
        snapshot = copy.deepcopy(raw_state)
        fake_state = mock.MagicMock()
        fake_state.as_dict.side_effect = lambda: dict(raw_state)

        with (
            mock.patch.object(server.rt, "state", fake_state),
            mock.patch.object(server.rt, "switch_data", {SW: sw_a, peer: sw_b}),
        ):
            for p16_up, expected_up, expected_degraded in (
                (False, 1, True),
                (True, 2, False),
            ):
                sw_a.ports[16].oper_up = p16_up
                resp = call(server.app, "GET", "/api/topology")
                self.assertEqual(resp.status, 200)
                topo = resp.json()
                link = topo["links"][0]
                host_lag = next(h for h in topo["hosts"] if h["mac"] == RTR_MAC)["lag"]
                plain_host = next(h for h in topo["hosts"] if h["mac"] == PLAIN_MAC)
                trunk_lag = topo["trunk_groups"][0]["lag"]

                self.assertEqual(link["lag"]["active"], expected_up)
                self.assertEqual(link["lag"]["count"], 2)
                self.assertEqual(link["lag"]["a_states"], [True, p16_up])
                for node_lag in (host_lag, trunk_lag):
                    self.assertEqual(node_lag["up"], expected_up)
                    self.assertEqual(node_lag["total"], 2)
                    self.assertEqual(node_lag["degraded"], expected_degraded)
                    self.assertEqual(
                        [m["up"] for m in node_lag["members"]],
                        link["lag"]["a_states"],
                    )
                self.assertNotIn("lag", plain_host)
        self.assertEqual(raw_state, snapshot)

    def test_stale_host_and_narrowed_lag_members_and_stub_attached(self):
        peer = "192.0.2.20"
        stub_ip = "192.0.2.30"
        stale_mac = "02:aa:bb:cc:dd:77"
        sw_a = _make_switch(port16_up=False)
        sw_b = SwitchData(ip=peer, reachable=True, sys_name="sw2.example.test")
        sw_b.ports[25] = PortInfo(
            if_index=25, name="1/25", oper_up=True, speed_mbps=1000
        )
        sw_b.ports[26] = PortInfo(
            if_index=26, name="1/26", oper_up=True, speed_mbps=1000
        )
        sw_b.ports[-25] = PortInfo(if_index=-25, name="LAG 1/25+1/26", oper_up=False)
        sw_b.lag_groups = {25: [25, 26]}
        raw_state = {
            "switches": [
                {"ip": SW, "name": "sw1.example.test", "port_prefix": "Gi0/"},
                {"ip": peer, "name": "sw2.example.test", "port_prefix": "1/"},
                {
                    "ip": stub_ip,
                    "name": stub_ip,
                    "state": "never",
                    "attached": {"switch": SW, "port": "LAG Gi0/15+Gi0/16"},
                },
            ],
            "links": [
                {
                    "a": SW,
                    "b": peer,
                    "a_port": "LAG Gi0/15+Gi0/16",
                    "b_port": "LAG 1/25+1/26",
                    "speed_mbps": 1000,
                    "source": "both",
                    "lag": {
                        "members": ["Gi0/15", "Gi0/16"],
                        "count": 2,
                        "active": 1,
                        "a_members": ["Gi0/15", "Gi0/16"],
                        "b_members": ["1/25", "1/26"],
                        "a_states": [True, False],
                        "b_states": [True, True],
                        "trunk": True,
                    },
                }
            ],
            "hosts": [
                {
                    "mac": stale_mac,
                    "ip": "198.51.100.77",
                    "name": "quiet.example.test",
                    "switch": SW,
                    "port": "LAG Gi0/15+Gi0/16",
                    "stale": True,
                }
            ],
            "trunk_groups": [
                {"id": f"trunk:{SW}:LAG", "switch": SW, "port": "LAG Gi0/15+Gi0/16"},
            ],
            "pseudo_switches": [],
            "offline_groups": [],
            "bridges": [],
            "external_networks": [],
            "unlocated": [],
            "stp": None,
        }
        snapshot = copy.deepcopy(raw_state)
        fake_state = mock.MagicMock()
        fake_state.as_dict.side_effect = lambda: dict(raw_state)

        with (
            mock.patch.object(server.rt, "state", fake_state),
            mock.patch.object(server.rt, "switch_data", {SW: sw_a, peer: sw_b}),
        ):
            # Case 1: degraded 1/2 -> stale host, trunk_group, stub attached match link
            resp = call(server.app, "GET", "/api/topology")
            self.assertEqual(resp.status, 200)
            topo = resp.json()
            stale_host = topo["hosts"][0]
            stub_sw = next(s for s in topo["switches"] if s["ip"] == stub_ip)
            expected_deg = {
                "members": [
                    {"name": "Gi0/15", "up": True},
                    {"name": "Gi0/16", "up": False},
                ],
                "up": 1,
                "total": 2,
                "degraded": True,
            }
            self.assertEqual(stale_host["lag"], expected_deg)
            self.assertEqual(topo["trunk_groups"][0]["lag"], expected_deg)
            self.assertEqual(stub_sw["attached"]["lag"], expected_deg)
            self.assertEqual(topo["links"][0]["lag"]["a_states"], [True, False])

            # Case 2: IEEE8023-LAG-MIB drops the down member from sw_a.lag_members,
            # leaving only Gi0/15 (up), while the link still knows both members.
            sw_a.lag_groups = {}
            sw_a.lag_members = {15: 90}
            sw_a.ports[90] = PortInfo(
                if_index=90, name="LAG Gi0/15+Gi0/16", oper_up=True, speed_mbps=1000
            )
            resp_narrow = call(server.app, "GET", "/api/topology")
            self.assertEqual(resp_narrow.status, 200)
            topo_narrow = resp_narrow.json()
            self.assertEqual(topo_narrow["hosts"][0]["lag"], expected_deg)
            self.assertEqual(topo_narrow["trunk_groups"][0]["lag"], expected_deg)
            stub_narrow = next(s for s in topo_narrow["switches"] if s["ip"] == stub_ip)
            self.assertEqual(stub_narrow["attached"]["lag"], expected_deg)

            # Case 3: recovered 2/2
            sw_a.lag_members = {15: 90, 16: 90}
            sw_a.ports[16].oper_up = True
            resp_ok = call(server.app, "GET", "/api/topology")
            self.assertEqual(resp_ok.status, 200)
            topo_ok = resp_ok.json()
            self.assertFalse(topo_ok["hosts"][0]["lag"]["degraded"])
            self.assertEqual(topo_ok["hosts"][0]["lag"]["up"], 2)
            self.assertFalse(topo_ok["trunk_groups"][0]["lag"]["degraded"])
            stub_ok = next(s for s in topo_ok["switches"] if s["ip"] == stub_ip)
            self.assertFalse(stub_ok["attached"]["lag"]["degraded"])

        # rt.state untouched
        self.assertEqual(raw_state, snapshot)


@unittest.skipUnless(NODE, "node is not installed")
class DeviceLagWebTest(unittest.TestCase):
    def _topo_payload(self, *, degraded: bool = False, looped: bool = False) -> dict:
        members = [
            {"name": "Gi0/15", "up": True},
            {"name": "Gi0/16", "up": not degraded},
        ]
        lag_obj = {
            "members": members,
            "up": 1 if degraded else 2,
            "total": 2,
            "degraded": degraded,
        }
        return {
            "switches": [
                {
                    "ip": SW,
                    "name": "sw1.example.test",
                    "port_prefix": "Gi0/",
                    "state": "fresh",
                    "loop": {"status": "loop" if looped else "ok", "looped_ports": ["LAG Gi0/15+Gi0/16"] if looped else []},
                }
            ],
            "links": [],
            "hosts": [
                {
                    "mac": RTR_MAC,
                    "ip": "198.51.100.1",
                    "name": "gw.example.test",
                    "switch": SW,
                    "port": "LAG Gi0/15+Gi0/16",
                    "router_ip": "198.51.100.1",
                    "lag": lag_obj,
                },
                {
                    "mac": "02:aa:bb:cc:dd:99",
                    "ip": "198.51.100.99",
                    "name": "behind.example.test",
                    "switch": SW,
                    "port": "LAG Gi0/15+Gi0/16",
                    "via": f"pseudo:{SW}:LAG",
                },
            ],
            "pseudo_switches": [
                {"id": f"pseudo:{SW}:LAG", "switch": SW, "port": "LAG Gi0/15+Gi0/16", "lag": lag_obj},
            ],
            "offline_groups": [],
            "trunk_groups": [],
            "bridges": [],
            "external_networks": [
                {"id": f"ext:{SW}:Gi0/5", "switch": SW, "port": "Gi0/5", "count": 1},
                {"id": f"ext:{SW}:LAG", "switch": SW, "port": "LAG Gi0/15+Gi0/16", "count": 3, "lag": lag_obj},
            ],
            "unlocated": [],
        }

    def test_port_tags_labels_dashes_recovery_and_loop_precedence(self):
        script = DOM + r"""
localStorage.setItem(PORT_LABELS_KEY, "all");
localStorage.setItem(PORT_NUMBERS_KEY, "1");
portLabelMode = "all";
portNumbersOnly = true;

const summarize = (topo, language) => {
  lang = language;
  topology = topo;
  const { edges } = buildGraphData();
  const byId = Object.fromEntries(edges.map((e) => [e.id, e]));
  const rtrEdge = byId["hostedge:" + __DATA.rtrMac];
  const extPlain = byId["extedge:ext:" + __DATA.sw + ":Gi0/5"];
  const extLag = byId["extedge:ext:" + __DATA.sw + ":LAG"];
  const rtrEnd = rtrEdge.portAt["sw:" + __DATA.sw];
  const pe = portEdges.get(rtrEdge.id);
  const peExtPlain = portEdges.get(extPlain.id);
  return {
    rtrTagText: portTagText(rtrEnd.port, rtrEnd.members, rtrEnd.prefix, true),
    rtrTagTextFallback: portTagText(rtrEnd.port, rtrEnd.members, rtrEnd.prefix, false),
    rtrParts: portTagParts(rtrEnd.port, rtrEnd.members, rtrEnd.prefix, true, rtrEnd.states),
    rtrPartsFallback: portTagParts(rtrEnd.port, rtrEnd.members, rtrEnd.prefix, false, rtrEnd.states),
    partsLong4: portTagParts("LAG 1/1+1/2+1/3+1/4", ["1/1", "1/2", "1/3", "1/4"], null, false, [true, false, true, true]),
    rtrLabel: rtrEdge.label,
    rtrDashes: rtrEdge.dashes,
    rtrColor: rtrEdge.color.color,
    rtrWarn: !!pe.warn,
    rtrAlarm: !!pe.alarm,
    extPlainWarn: !!peExtPlain.warn,
    extLagDashes: extLag.dashes,
    extLagLabel: extLag.label,
  };
};

// Also exercise drawPortTags on a degraded router LAG tag
topology = __DATA.degraded;
buildGraphData();
network = __visNetwork({
  getScale: () => 1,
  getViewPosition: () => ({ x: 0, y: 0 }),
  getSelectedNodes: () => ["host:" + __DATA.rtrMac],
  getSelectedEdges: () => [],
  getPositions: () => ({
    ["sw:" + __DATA.sw]: { x: 0, y: 0 },
    ["host:" + __DATA.rtrMac]: { x: 200, y: 0 },
  }),
  getBoundingBox: (id) => id.startsWith("sw:")
    ? { left: -20, right: 20, top: -15, bottom: 15 }
    : { left: 185, right: 215, top: -15, bottom: 15 },
  findNode: () => [],
  getConnectedEdges: () => ["hostedge:" + __DATA.rtrMac],
  body: {
    edges: {
      ["hostedge:" + __DATA.rtrMac]: {
        edgeType: { getPoint: (t) => ({ x: t * 200, y: 0 }) },
      },
    },
  },
});
const drawn = [];
const ctx = {
  font: "", textAlign: "", textBaseline: "", fillStyle: "", strokeStyle: "", lineWidth: 1,
  save() {}, restore() {},
  measureText: (s) => ({ width: String(s).length * 7 }),
  beginPath() {}, moveTo(x, y) { drawn.push(["move", x, y]); },
  lineTo(x, y) { drawn.push(["line", x, y]); }, stroke() { drawn.push(["stroke"]); },
  arcTo() {},
  fill() { drawn.push(["fill", ctx.fillStyle]); },
  quadraticCurveTo() {}, closePath() {},
  fillText(text) { drawn.push(["text", text]); },
};
lang = "ru";
portTagPlacement = { key: "", tags: [] };
drawPortTags(ctx);

__done({
  okEn: summarize(__DATA.ok, "en"),
  degEn: summarize(__DATA.degraded, "en"),
  degRu: summarize(__DATA.degraded, "ru"),
  recovered: summarize(__DATA.ok, "ru"),
  looped: summarize(__DATA.looped, "en"),
  drawn,
});
"""
        out = run_page(
            script,
            {
                "sw": SW,
                "rtrMac": RTR_MAC,
                "ok": self._topo_payload(degraded=False),
                "degraded": self._topo_payload(degraded=True),
                "looped": self._topo_payload(degraded=True, looped=True),
            },
        )
        # Healthy LAG: 15,16 tag (never LAG), no degraded label/dashes, healthy extedge not warn
        self.assertEqual(out["okEn"]["rtrTagText"], "15,16")
        self.assertEqual(out["okEn"]["rtrLabel"], "")
        self.assertFalse(out["okEn"]["rtrDashes"])
        self.assertFalse(out["okEn"]["rtrWarn"])
        self.assertFalse(out["okEn"]["extPlainWarn"])

        # Degraded LAG: 1 of 2 (EN) / 1 из 2 (RU), dashes [6, 4], warn=true, down part struck
        self.assertEqual(out["degEn"]["rtrLabel"], "1 of 2")
        self.assertEqual(out["degRu"]["rtrLabel"], "1 из 2")
        self.assertEqual(out["degEn"]["rtrDashes"], [6, 4])
        self.assertTrue(out["degEn"]["rtrWarn"])
        self.assertEqual(out["degEn"]["extLagDashes"], [6, 4])
        self.assertEqual(out["degEn"]["extLagLabel"], "1 of 2")
        self.assertEqual(
            out["degEn"]["rtrParts"],
            [
                {"text": "15", "down": False},
                {"text": ",", "down": False},
                {"text": "16", "down": True},
            ],
        )
        # Combined text identical to portTagText even in non-numbers mode
        self.assertEqual(
            "".join(p["text"] for p in out["degEn"]["rtrPartsFallback"]),
            out["degEn"]["rtrTagTextFallback"],
        )
        self.assertEqual(
            out["degEn"]["partsLong4"],
            [{"text": "1/1", "down": False}, {"text": "+3", "down": True}],
        )
        # drawPortTags drew warning pill and vector strikethrough for down "16"
        texts = [item[1] for item in out["drawn"] if item[0] == "text"]
        self.assertEqual(texts, ["15", ",", "16"])
        self.assertIn(["stroke"], out["drawn"])

        # Recovery explicitly resets label="" and dashes=false
        self.assertEqual(out["recovered"]["rtrLabel"], "")
        self.assertFalse(out["recovered"]["rtrDashes"])
        self.assertFalse(out["recovered"]["extLagDashes"])

        # Loop wins over LAG warning
        self.assertTrue(out["looped"]["rtrAlarm"])

    def test_alarm_targets_finds_router_device_lag_edge_and_both_ends(self):
        script = DOM + r"""
topology = __DATA.degraded;
const aSynth = alarmTargets({
  type: "lag_degraded",
  subject: __DATA.sw + ":lag[Gi0/15+Gi0/16]",
  switch_ip: __DATA.sw,
  port: "lag[Gi0/15+Gi0/16]",
});
const aReadable = alarmTargets({
  type: "lag_degraded",
  subject: __DATA.sw + ":lag[Gi0/15+Gi0/16]",
  switch_ip: __DATA.sw,
  port: "LAG Gi0/15+Gi0/16",
});
__done({ aSynth, aReadable });
"""
        out = run_page(
            script,
            {
                "sw": SW,
                "degraded": self._topo_payload(degraded=True),
            },
        )
        for key in ("aSynth", "aReadable"):
            with self.subTest(key=key):
                res = out[key]
                self.assertIn("sw:" + SW, res["nodes"])
                self.assertIn("host:" + RTR_MAC, res["nodes"])
                self.assertIn(f"pseudo:{SW}:LAG", res["nodes"])
                self.assertIn(f"ext:{SW}:LAG", res["nodes"])
                self.assertIn("hostedge:" + RTR_MAC, res["edges"])
                self.assertIn(f"psedge:pseudo:{SW}:LAG", res["edges"])
                self.assertIn(f"extedge:ext:{SW}:LAG", res["edges"])
                # Host behind pseudo (.via) gets NO bogus hostedge in alarm edges
                self.assertNotIn("hostedge:02:aa:bb:cc:dd:99", res["edges"])

    def test_degraded_inter_switch_lag_keeps_member_tags_on_both_sides(self):
        peer = "192.0.2.20"
        sw_a = _make_switch(port16_up=False)
        sw_b = SwitchData(ip=peer, reachable=True, sys_name="sw2.example.test")
        sw_b.ports[25] = PortInfo(
            if_index=25, name="1/25", oper_up=True, speed_mbps=1000
        )
        sw_b.ports[26] = PortInfo(
            if_index=26, name="1/26", oper_up=True, speed_mbps=1000
        )
        sw_b.ports[-25] = PortInfo(
            if_index=-25, name="LAG 1/25+1/26", oper_up=False
        )
        sw_b.lag_groups = {25: [25, 26]}

        # merge_lldp_links resolving "?" -> "LAG 1/25+1/26" must populate both sides
        link = {
            "a": SW,
            "b": peer,
            "a_port": "LAG Gi0/15+Gi0/16",
            "b_port": "?",
            "speed_mbps": 1000,
            "source": "fdb",
            "lag": {
                "members": ["Gi0/15", "Gi0/16"],
                "count": 2,
                "active": 1,
                "a_members": ["Gi0/15", "Gi0/16"],
                "b_members": [],
                "a_states": [True, False],
                "b_states": [],
                "trunk": True,
            },
        }
        lldp_pairs = {
            frozenset({SW, peer}): {
                SW: {
                    "if_index": -15,
                    "name": "LAG Gi0/15+Gi0/16",
                    "matched_by": "name",
                },
                peer: {
                    "if_index": -25,
                    "name": "LAG 1/25+1/26",
                    "matched_by": "name",
                },
            }
        }
        merge_lldp_links([link], lldp_pairs, {SW: sw_a, peer: sw_b})
        self.assertEqual(link["lag"]["a_members"], ["Gi0/15", "Gi0/16"])
        self.assertEqual(link["lag"]["b_members"], ["1/25", "1/26"])
        self.assertEqual(link["lag"]["a_states"], [True, False])
        self.assertEqual(link["lag"]["b_states"], [True, True])
        self.assertEqual(link["lag"]["count"], 2)
        self.assertEqual(link["lag"]["active"], 1)

        # Unindexed side port (None) must preserve previously known members
        keep_link = {
            "a": SW,
            "b": peer,
            "a_port": "LAG Gi0/15+Gi0/16",
            "b_port": "?",
            "speed_mbps": 1000,
            "source": "fdb",
            "lag": {
                "members": ["1/25", "1/26"],
                "count": 2,
                "active": 1,
                "a_members": [],
                "b_members": ["1/25", "1/26"],
                "a_states": [],
                "b_states": [True, False],
                "trunk": True,
            },
        }
        keep_lldp = {
            frozenset({SW, peer}): {
                SW: {
                    "if_index": -15,
                    "name": "LAG Gi0/15+Gi0/16",
                    "matched_by": "name",
                },
                peer: {
                    "if_index": None,
                    "name": "?",
                    "matched_by": "remote",
                },
            }
        }
        merge_lldp_links([keep_link], keep_lldp, {SW: sw_a, peer: sw_b})
        self.assertEqual(keep_link["lag"]["a_members"], ["Gi0/15", "Gi0/16"])
        self.assertEqual(keep_link["lag"]["b_members"], ["1/25", "1/26"])
        self.assertEqual(keep_link["lag"]["b_states"], [True, False])
        self.assertEqual(keep_link["lag"]["count"], 2)

        # _refresh_link_lag must also rescue empty side b_members from live switch_data
        partial_link = {
            **link,
            "lag": {
                "trunk": True,
                "a_members": ["Gi0/15", "Gi0/16"],
                "b_members": [],
            },
        }
        with mock.patch.object(server.rt, "switch_data", {SW: sw_a, peer: sw_b}):
            routes_topology._refresh_link_lag(partial_link)
        self.assertEqual(partial_link["lag"]["b_members"], ["1/25", "1/26"])
        self.assertEqual(partial_link["lag"]["a_states"], [True, False])
        self.assertEqual(partial_link["lag"]["b_states"], [True, True])

        # Node check: both sides keep member numbers (never bare "LAG")
        # when side a degrades and then when side b degrades.
        link_a_down = copy.deepcopy(link)
        link_b_down = copy.deepcopy(link)
        link_b_down["lag"]["a_states"] = [True, True]
        link_b_down["lag"]["b_states"] = [True, False]
        link_b_down["lag"]["active"] = 1
        link_empty = {
            "a": SW,
            "b": peer,
            "a_port": "LAG Gi0/15+Gi0/16",
            "b_port": "LAG 1/25+1/26",
            "speed_mbps": 0,
            "source": "both",
            "lag": {"trunk": True},
        }
        base_topo = {
            "switches": [
                {"ip": SW, "name": "sw1.example.test", "port_prefix": "Gi0/"},
                {"ip": peer, "name": "sw2.example.test", "port_prefix": "1/"},
            ],
            "hosts": [],
            "pseudo_switches": [],
            "offline_groups": [],
            "trunk_groups": [],
            "bridges": [],
            "external_networks": [],
            "unlocated": [],
        }
        script = DOM + r"""
localStorage.setItem(PORT_LABELS_KEY, "all");
localStorage.setItem(PORT_NUMBERS_KEY, "1");
portLabelMode = "all";
portNumbersOnly = true;

const inspect = (lnk) => {
  topology = { ...__DATA.base, links: [lnk] };
  const { edges } = buildGraphData();
  const edge = edges[0];
  const aEnd = edge.portAt["sw:" + __DATA.swA];
  const bEnd = edge.portAt["sw:" + __DATA.swB];
  network = __visNetwork({
    getScale: () => 1,
    getViewPosition: () => ({ x: 0, y: 0 }),
    DOMtoCanvas: (p) => p,
    getSelectedNodes: () => [],
    getSelectedEdges: () => [],
    getPositions: () => ({
      ["sw:" + __DATA.swA]: { x: 0, y: 0 },
      ["sw:" + __DATA.swB]: { x: 240, y: 0 },
    }),
    getBoundingBox: (id) => id === "sw:" + __DATA.swA
      ? { left: -20, right: 20, top: -15, bottom: 15 }
      : { left: 220, right: 260, top: -15, bottom: 15 },
    findNode: () => [],
    getConnectedEdges: () => [edge.id],
    body: {
      edges: {
        [edge.id]: { edgeType: { getPoint: (t) => ({ x: t * 240, y: 0 }) } },
      },
    },
  });
  const drawn = [];
  const ctx = {
    font: "", textAlign: "", textBaseline: "", fillStyle: "", strokeStyle: "",
    lineWidth: 1,
    save() {}, restore() {},
    measureText: (s) => ({ width: String(s).length * 7 }),
    beginPath() {}, moveTo() {}, lineTo() {}, stroke() { drawn.push("stroke"); },
    arcTo() {}, fill() {}, quadraticCurveTo() {}, closePath() {},
    fillText(text) { drawn.push(["text", text]); },
  };
  portTagPlacement = { key: "", tags: [] };
  drawPortTags(ctx);
  return {
    aText: portTagText(aEnd.port, aEnd.members, aEnd.prefix, true),
    bText: portTagText(bEnd.port, bEnd.members, bEnd.prefix, true),
    aParts: portTagParts(aEnd.port, aEnd.members, aEnd.prefix, true, aEnd.states),
    bParts: portTagParts(bEnd.port, bEnd.members, bEnd.prefix, true, bEnd.states),
    drawn,
  };
};

__done({
  aDown: inspect(__DATA.aDown),
  bDown: inspect(__DATA.bDown),
  empty: inspect(__DATA.empty),
});
"""
        out = run_page(
            script,
            {
                "swA": SW,
                "swB": peer,
                "base": base_topo,
                "aDown": link_a_down,
                "bDown": link_b_down,
                "empty": link_empty,
            },
        )
        for key, down_side in (("aDown", "aParts"), ("bDown", "bParts")):
            with self.subTest(case=key):
                self.assertEqual(out[key]["aText"], "15,16")
                self.assertEqual(out[key]["bText"], "25,26")
                self.assertNotIn("LAG", (out[key]["aText"], out[key]["bText"]))
                self.assertTrue(any(p["down"] for p in out[key][down_side]))
                self.assertIn("stroke", out[key]["drawn"])
        # Empty member list keeps the "LAG" fallback
        self.assertEqual(out["empty"]["aText"], "LAG")
        self.assertEqual(out["empty"]["bText"], "LAG")

    def test_stale_host_and_stub_edge_show_degraded_lag_and_recover(self):
        stale_mac = "02:aa:bb:cc:dd:77"
        stub_ip = "192.0.2.30"
        make_topo = lambda degraded: {
            "switches": [
                {
                    "ip": SW,
                    "name": "sw1.example.test",
                    "port_prefix": "Gi0/",
                    "state": "fresh",
                },
                {
                    "ip": stub_ip,
                    "name": stub_ip,
                    "state": "never",
                    "attached": {
                        "switch": SW,
                        "port": "LAG Gi0/15+Gi0/16",
                        "lag": {
                            "members": [
                                {"name": "Gi0/15", "up": True},
                                {"name": "Gi0/16", "up": not degraded},
                            ],
                            "up": 1 if degraded else 2,
                            "total": 2,
                            "degraded": degraded,
                        },
                    },
                },
            ],
            "links": [],
            "hosts": [
                {
                    "mac": stale_mac,
                    "ip": "198.51.100.77",
                    "name": "quiet.example.test",
                    "switch": SW,
                    "port": "LAG Gi0/15+Gi0/16",
                    "stale": True,
                    "lag": {
                        "members": [
                            {"name": "Gi0/15", "up": True},
                            {"name": "Gi0/16", "up": not degraded},
                        ],
                        "up": 1 if degraded else 2,
                        "total": 2,
                        "degraded": degraded,
                    },
                }
            ],
            "pseudo_switches": [],
            "offline_groups": [],
            "trunk_groups": [],
            "bridges": [],
            "external_networks": [],
            "unlocated": [],
        }
        script = DOM + r"""
localStorage.setItem(PORT_LABELS_KEY, "all");
localStorage.setItem(PORT_NUMBERS_KEY, "1");
portLabelMode = "all";
portNumbersOnly = true;

const inspect = (topo, language) => {
  lang = language;
  topology = topo;
  const { edges } = buildGraphData();
  const byId = Object.fromEntries(edges.map((e) => [e.id, e]));
  const staleEdge = byId["hostedge:" + __DATA.staleMac];
  const stubEdge = byId["stubedge:" + __DATA.stubIp];
  const stalePe = portEdges.get(staleEdge.id);
  const stubPe = portEdges.get(stubEdge.id);
  const at = staleEdge.portAt["sw:" + __DATA.sw];
  network = __visNetwork({
    getScale: () => 1,
    getViewPosition: () => ({ x: 0, y: 0 }),
    DOMtoCanvas: (p) => p,
    getSelectedNodes: () => ["host:" + __DATA.staleMac],
    getSelectedEdges: () => [],
    getPositions: () => ({
      ["sw:" + __DATA.sw]: { x: 0, y: 0 },
      ["host:" + __DATA.staleMac]: { x: 200, y: 0 },
      ["sw:" + __DATA.stubIp]: { x: 0, y: 200 },
    }),
    getBoundingBox: () => ({ left: -15, right: 15, top: -15, bottom: 15 }),
    findNode: () => [],
    getConnectedEdges: () => [staleEdge.id, stubEdge.id],
    body: {
      edges: {
        [staleEdge.id]: { edgeType: { getPoint: (t) => ({ x: t * 200, y: 0 }) } },
        [stubEdge.id]: { edgeType: { getPoint: (t) => ({ x: 0, y: t * 200 }) } },
      },
    },
  });
  const drawn = [];
  const ctx = {
    font: "", textAlign: "", textBaseline: "", fillStyle: "", strokeStyle: "", lineWidth: 1,
    save() {}, restore() {},
    measureText: (s) => ({ width: String(s).length * 7 }),
    beginPath() {}, moveTo() {}, lineTo() {}, stroke() { drawn.push("stroke"); },
    arcTo() {}, fill() { drawn.push(["fill", ctx.fillStyle]); },
    quadraticCurveTo() {}, closePath() {},
    fillText(text) { drawn.push(["text", text]); },
  };
  portTagPlacement = { key: "", tags: [] };
  drawPortTags(ctx);
  return {
    warnColor: colors.warn,
    staleColor: staleEdge.color.color,
    staleDashes: staleEdge.dashes,
    staleLabel: staleEdge.label,
    staleWarn: !!stalePe.warn,
    staleParts: portTagParts(at.port, at.members, at.prefix, true, at.states),
    stubColor: stubEdge.color.color,
    stubDashes: stubEdge.dashes,
    stubLabel: stubEdge.label,
    stubWarn: !!stubPe.warn,
    drawn,
  };
};

__done({
  degRu: inspect(__DATA.deg, "ru"),
  degEn: inspect(__DATA.deg, "en"),
  recovered: inspect(__DATA.ok, "ru"),
});
"""
        out = run_page(
            script,
            {
                "sw": SW,
                "staleMac": stale_mac,
                "stubIp": stub_ip,
                "deg": make_topo(True),
                "ok": make_topo(False),
            },
        )
        self.assertEqual(out["degRu"]["staleColor"], out["degRu"]["warnColor"])
        self.assertEqual(out["degRu"]["staleDashes"], [6, 4])
        self.assertEqual(out["degRu"]["staleLabel"], "1 из 2")
        self.assertEqual(out["degEn"]["staleLabel"], "1 of 2")
        self.assertTrue(out["degRu"]["staleWarn"])
        self.assertEqual(
            out["degRu"]["staleParts"],
            [
                {"text": "15", "down": False},
                {"text": ",", "down": False},
                {"text": "16", "down": True},
            ],
        )
        self.assertIn("stroke", out["degRu"]["drawn"])
        self.assertIn(["fill", out["degRu"]["warnColor"]], out["degRu"]["drawn"])
        self.assertEqual(out["degRu"]["stubColor"], out["degRu"]["warnColor"])
        self.assertEqual(out["degRu"]["stubLabel"], "1 из 2")
        self.assertTrue(out["degRu"]["stubWarn"])

        # Recovery resets stale host back to dashed [3, 3], green tag, no strikethrough
        self.assertEqual(out["recovered"]["staleDashes"], [3, 3])
        self.assertEqual(out["recovered"]["staleLabel"], "")
        self.assertFalse(out["recovered"]["staleWarn"])
        self.assertNotIn("stroke", out["recovered"]["drawn"])
        self.assertEqual(out["recovered"]["stubDashes"], [5, 4])
        self.assertEqual(out["recovered"]["stubLabel"], "")
        self.assertFalse(out["recovered"]["stubWarn"])


if __name__ == "__main__":
    unittest.main()
