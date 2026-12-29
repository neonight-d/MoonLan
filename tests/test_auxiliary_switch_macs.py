"""Tests for auxiliary/LAG switch MAC inference on confirmed inter-switch trunks."""

from __future__ import annotations

import asyncio
import contextlib
import io
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import service_fixture  # noqa: F401  (sets MOONLAN_CONFIG first)

from moonlan import diag
from moonlan.config import Config
from moonlan.lldp import LldpNeighbor
from moonlan.mapping import hosts as mapping_hosts
from moonlan.snmp_collector import (
    STATE_OVER_BUDGET,
    STATE_RESTORED,
    STATE_UNREACHABLE,
    PortInfo,
    SwitchData,
)
from moonlan.topology import (
    AUX_SWITCH_MAC_MAX_OFFSET,
    build_topology,
    match_auxiliary_switch_mac,
    switch_mac_blocks,
)


def _mac(oui: str, tail: int) -> str:
    return f"{oui}:{(tail >> 16) & 0xff:02x}:{(tail >> 8) & 0xff:02x}:{tail & 0xff:02x}"


def _port(if_index: int, name: str, speed: int = 1000) -> PortInfo:
    return PortInfo(
        if_index=if_index,
        name=name,
        oper_up=True,
        speed_mbps=speed,
        is_physical=True,
    )


def _nbr(local_ifindex: int, chassis_id: str, sys_name: str, port_id: str) -> LldpNeighbor:
    return LldpNeighbor(
        local_ifindex=local_ifindex,
        local_port_num=local_ifindex,
        port_matched_by="loc_id",
        chassis_id=chassis_id,
        chassis_subtype=4,
        port_id=port_id,
        sys_name=sys_name,
        cap_enabled={"bridge"},
    )


def _make_switch(
    ip: str,
    name: str,
    bridge_mac: str,
    own_macs: set[str],
    ports: dict[int, PortInfo],
    fdb: dict[str, int] | None = None,
    lldp: list[LldpNeighbor] | None = None,
) -> SwitchData:
    sw = SwitchData(ip=ip)
    sw.reachable = True
    sw.sys_name = name
    sw.bridge_mac = bridge_mac
    sw.own_macs = set(own_macs)
    sw.ports = dict(ports)
    sw.fdb = dict(fdb or {})
    sw.lldp_neighbors = list(lldp or [])
    return sw


def _three_switch_chain(
    *,
    edge_block_len: int = 29,
    edge_oui: str = "02:aa:bb",
    edge_base: int = 0x001000,
    candidate_mac: str | None = None,
    include_on_core_trunk: bool = True,
    include_on_mid_trunk: bool = True,
    include_on_edge_own_fdb: bool = False,
    include_on_mid_access: bool = False,
    include_on_unrelated_trunk: bool = False,
) -> list[SwitchData]:
    """Build Core (192.0.2.1) -- Mid (192.0.2.2) -- Edge (192.0.2.3),
    plus an optional Other (192.0.2.4) hanging off Core."""
    core_mac = "02:11:11:00:00:01"
    mid_mac = "02:22:22:00:00:01"
    other_mac = "02:44:44:00:00:01"
    edge_own = {_mac(edge_oui, edge_base + i) for i in range(edge_block_len)}
    edge_mac = _mac(edge_oui, edge_base)
    cand = candidate_mac or _mac(edge_oui, edge_base + edge_block_len)

    core_fdb = {mid_mac: 1, edge_mac: 1, other_mac: 2}
    mid_fdb = {core_mac: 1, edge_mac: 2}
    edge_fdb = {core_mac: 1, mid_mac: 1}
    other_fdb = {core_mac: 1}

    if include_on_core_trunk:
        core_fdb[cand] = 1
    if include_on_mid_trunk:
        mid_fdb[cand] = 2
    if include_on_edge_own_fdb:
        edge_fdb[cand] = 5
    if include_on_mid_access:
        mid_fdb[cand] = 10
    if include_on_unrelated_trunk:
        core_fdb[cand] = 2

    core = _make_switch(
        "192.0.2.1",
        "core-sw",
        core_mac,
        {core_mac},
        {1: _port(1, "Gi0/1"), 2: _port(2, "Gi0/2")},
        core_fdb,
        lldp=[
            _nbr(1, mid_mac, "mid-sw", "Gi0/1"),
            _nbr(2, other_mac, "other-sw", "Gi0/1"),
        ],
    )
    mid = _make_switch(
        "192.0.2.2",
        "mid-sw",
        mid_mac,
        {mid_mac},
        {1: _port(1, "Gi0/1"), 2: _port(2, "Gi0/2"), 10: _port(10, "Gi0/10")},
        mid_fdb,
        lldp=[
            _nbr(1, core_mac, "core-sw", "Gi0/1"),
            _nbr(2, edge_mac, "edge-sw", "Gi0/1"),
        ],
    )
    edge = _make_switch(
        "192.0.2.3",
        "edge-sw",
        edge_mac,
        edge_own,
        {1: _port(1, "Gi0/1"), 5: _port(5, "Gi0/5")},
        edge_fdb,
        lldp=[_nbr(1, mid_mac, "mid-sw", "Gi0/2")],
    )
    other = _make_switch(
        "192.0.2.4",
        "other-sw",
        other_mac,
        {other_mac},
        {1: _port(1, "Gi0/1")},
        other_fdb,
        lldp=[_nbr(1, core_mac, "core-sw", "Gi0/2")],
    )
    return [core, mid, edge, other]


class AuxiliarySwitchMacBlocksTest(unittest.TestCase):
    def test_contiguous_blocks_and_oui_boundary(self):
        # 28-port switch block of 29 MACs (base..base+28)
        own = {_mac("02:aa:bb", 0x001000 + i) for i in range(29)}
        # Plus a short run of 3 (must be ignored) and a multicast MAC
        own |= {"02:aa:bb:00:20:00", "02:aa:bb:00:20:01", "02:aa:bb:00:20:02"}
        own |= {"03:aa:bb:00:30:00", "03:aa:bb:00:30:01", "03:aa:bb:00:30:02", "03:aa:bb:00:30:03"}
        blocks = switch_mac_blocks(own)
        self.assertEqual(blocks, [(0x02AABB001000, 0x02AABB00101C)])

        # Deduplicates multiple blocks on one switch to a single match tuple
        blocks_by_sw = {
            "192.0.2.3": [
                (0x02AABB001000, 0x02AABB001003),
                (0x02AABB001005, 0x02AABB001008),
            ]
        }
        # Candidate 0x02AABB001009 is +1 above second block and +6 above first block
        matches = match_auxiliary_switch_mac("02:aa:bb:00:10:09", blocks_by_sw)
        self.assertEqual(matches, [("192.0.2.3", 1, 4)])

        # OUI boundary rollover must NOT match (02:aa:bb:ff:ff:ff -> 02:aa:bc:00:00:00)
        boundary_blocks = {"192.0.2.3": [(0x02AABBFFFFFC, 0x02AABBFFFFFF)]}
        self.assertEqual(
            match_auxiliary_switch_mac("02:aa:bc:00:00:00", boundary_blocks),
            [],
        )


class AuxiliarySwitchMacTopologyTest(unittest.TestCase):
    def test_phantom_lag_mac_on_confirmed_trunk_and_multihop(self):
        # 29 own_macs (base..base+28), candidate base+29 (+1), seen on Mid and Core trunks
        cand = _mac("02:aa:bb", 0x001000 + 29)
        collected = _three_switch_chain(candidate_mac=cand)
        _sw, _links, hosts, _pseudo, _vlans, _bridges, info = build_topology(collected)
        self.assertEqual(info["auxiliary_switch_macs"], {cand: "192.0.2.3"})
        self.assertNotIn(cand, {h["mac"] for h in hosts})
        self.assertNotIn(cand, info["uplink_only"])

    def test_offset_8_matches_and_offset_9_does_not(self):
        cand_ok = _mac("02:aa:bb", 0x001000 + 28 + AUX_SWITCH_MAC_MAX_OFFSET)
        collected_ok = _three_switch_chain(candidate_mac=cand_ok)
        _sw, _links, hosts_ok, _p, _v, _b, info_ok = build_topology(collected_ok)
        self.assertEqual(info_ok["auxiliary_switch_macs"], {cand_ok: "192.0.2.3"})
        self.assertNotIn(cand_ok, {h["mac"] for h in hosts_ok})

        cand_far = _mac("02:aa:bb", 0x001000 + 28 + AUX_SWITCH_MAC_MAX_OFFSET + 1)
        collected_far = _three_switch_chain(candidate_mac=cand_far)
        _sw, _links, hosts_far, _p, _v, _b, info_far = build_topology(collected_far)
        self.assertEqual(info_far["auxiliary_switch_macs"], {})
        self.assertIn(cand_far, {h["mac"] for h in hosts_far})

    def test_negative_cases_do_not_hide_real_devices(self):
        cand = _mac("02:aa:bb", 0x001000 + 29)

        # 1. Seen in S's own FDB -> real host behind S, must stay visible
        sw_own_fdb = _three_switch_chain(
            candidate_mac=cand, include_on_edge_own_fdb=True
        )
        _s, _l, hosts, _p, _v, _b, info = build_topology(sw_own_fdb)
        self.assertEqual(info["auxiliary_switch_macs"], {})
        self.assertIn(cand, {h["mac"] for h in hosts})

        # 2. Confirmed ARP/IP -> must NOT be hidden
        sw_arp = _three_switch_chain(candidate_mac=cand)
        _s, _l, hosts, _p, _v, _b, info = build_topology(sw_arp, arp_macs={cand})
        self.assertEqual(info["auxiliary_switch_macs"], {})
        self.assertIn(cand, {h["mac"] for h in hosts})

        # 3. Seen on an access port of neighbor -> must NOT be hidden
        sw_access = _three_switch_chain(
            candidate_mac=cand, include_on_mid_access=True, include_on_mid_trunk=False
        )
        _s, _l, hosts, _p, _v, _b, info = build_topology(sw_access)
        self.assertEqual(info["auxiliary_switch_macs"], {})
        self.assertIn(cand, {h["mac"] for h in hosts})

        # 4. Seen on a trunk leading to a DIFFERENT switch -> must NOT be hidden
        sw_wrong_trunk = _three_switch_chain(
            candidate_mac=cand,
            include_on_core_trunk=False,
            include_on_mid_trunk=False,
            include_on_unrelated_trunk=True,
        )
        _s, _l, hosts, _p, _v, _b, info = build_topology(sw_wrong_trunk)
        self.assertEqual(info["auxiliary_switch_macs"], {})
        self.assertIn(cand, {h["mac"] for h in hosts})

        # 5. Block shorter than 4 -> must NOT match
        short_cand = _mac("02:aa:bb", 0x001000 + 3)
        sw_short = _three_switch_chain(edge_block_len=3, candidate_mac=short_cand)
        _s, _l, hosts, _p, _v, _b, info = build_topology(sw_short)
        self.assertEqual(info["auxiliary_switch_macs"], {})
        self.assertIn(short_cand, {h["mac"] for h in hosts})

        # 6. Belongs to another switch's own_macs -> excluded from auxiliary inference
        sw_other_own = _three_switch_chain(candidate_mac=cand)
        sw_other_own[3].own_macs.add(cand)
        _s, _l, hosts, _p, _v, _b, info = build_topology(sw_other_own)
        self.assertEqual(info["auxiliary_switch_macs"], {})
        self.assertNotIn(cand, {h["mac"] for h in hosts})

        # 7. Ambiguous owner (two reachable switches behind core Gi0/1 both match)
        sw_ambig = _three_switch_chain(
            candidate_mac=cand,
            include_on_core_trunk=True,
            include_on_mid_trunk=False,
        )
        sw_ambig[1].own_macs |= {_mac("02:aa:bb", 0x001000 + i) for i in range(29)}
        _s, _l, hosts, _p, _v, _b, info = build_topology(sw_ambig)
        self.assertEqual(info["auxiliary_switch_macs"], {})
        self.assertIn(cand, {h["mac"] for h in hosts})

    def test_preexisting_sqlite_row_excluded_from_map_and_groups(self):
        cand = _mac("02:aa:bb", 0x001000 + 29)
        now = 1_800_000_000.0
        db_rows = {
            cand: {
                "mac": cand,
                "ip": "",
                "switch_ip": "192.0.2.2",
                "port": "Gi0/2",
                "vlan": 1,
                "last_seen": now - 60,
                "last_arp": 0,
                "ip_confirmed": 0,
                "ping_up": 0,
            }
        }
        with (
            mock.patch.object(mapping_hosts.rt, "config", Config()),
            mock.patch.object(mapping_hosts, "switch_macs", return_value=set()),
        ):
            on_map, offline, unlocated, trunk_groups = mapping_hosts.assemble_host_lists(
                fresh=[],
                db_rows=db_rows,
                pseudo_switches=[],
                switch_ips={"192.0.2.1", "192.0.2.2", "192.0.2.3"},
                unconfirmed=set(),
                auxiliary_switch_macs={cand},
            )
        self.assertEqual(on_map, [])
        self.assertEqual(offline, [])
        self.assertEqual(unlocated, [])
        self.assertEqual(trunk_groups, [])

    def test_aged_ip_less_remembered_location_on_trunk_is_inferred(self):
        cand = _mac("02:aa:bb", 0x001000 + 29)
        switches = _three_switch_chain(
            candidate_mac=cand,
            include_on_core_trunk=False,
            include_on_mid_trunk=False,
        )
        # Aged out of current FDB, remembered as an IP-less row on confirmed trunk
        _s, _l, hosts, _p, _v, _b, info = build_topology(
            switches,
            remembered_locations={cand: ("192.0.2.2", "Gi0/2")},
        )
        self.assertEqual(info["auxiliary_switch_macs"], {cand: "192.0.2.3"})
        self.assertNotIn(cand, {h["mac"] for h in hosts})

        # Same remembered location on an access port must NOT be inferred
        _s, _l, _h, _p, _v, _b, info_access = build_topology(
            switches,
            remembered_locations={cand: ("192.0.2.2", "Gi0/10")},
        )
        self.assertEqual(info_access["auxiliary_switch_macs"], {})

        # IP-bearing MAC in arp_macs must NOT be inferred even on a trunk
        _s, _l, _h, _p, _v, _b, info_arp = build_topology(
            switches,
            arp_macs={cand},
            remembered_locations={cand: ("192.0.2.2", "Gi0/2")},
        )
        self.assertEqual(info_arp["auxiliary_switch_macs"], {})

        # Exclude from assemble_host_lists when passed inferred set
        now = 1_800_000_000.0
        db_rows = {
            cand: {
                "mac": cand,
                "ip": "",
                "switch_ip": "192.0.2.2",
                "port": "Gi0/2",
                "vlan": 1,
                "last_seen": now - 600,
                "last_arp": 0,
                "ip_confirmed": 0,
                "ping_up": 0,
            }
        }
        with (
            mock.patch.object(mapping_hosts.rt, "config", Config()),
            mock.patch.object(mapping_hosts, "switch_macs", return_value=set()),
        ):
            on_map, offline, unlocated, trunk_groups = mapping_hosts.assemble_host_lists(
                fresh=[],
                db_rows=db_rows,
                pseudo_switches=[],
                switch_ips={"192.0.2.1", "192.0.2.2", "192.0.2.3"},
                unconfirmed=set(),
                auxiliary_switch_macs=set(info["auxiliary_switch_macs"]),
            )
        self.assertEqual((on_map, offline, unlocated, trunk_groups), ([], [], [], []))

    def test_blocks_by_switch_skips_unreachable_only(self):
        cand = _mac("02:aa:bb", 0x001000 + 29)
        for state, expected in (
            (STATE_UNREACHABLE, {}),
            (STATE_RESTORED, {cand: "192.0.2.3"}),
            (STATE_OVER_BUDGET, {cand: "192.0.2.3"}),
        ):
            with self.subTest(state=state):
                switches = _three_switch_chain(candidate_mac=cand)
                switches[2].state = state
                _s, _l, _h, _p, _v, _b, info = build_topology(switches)
                self.assertEqual(info["auxiliary_switch_macs"], expected)


class AuxiliarySwitchMacDiagTest(unittest.TestCase):
    def test_diag_host_explains_auxiliary_mac_and_rejects_negatives(self):
        cand = _mac("02:aa:bb", 0x001000 + 29)
        edge_own = {_mac("02:aa:bb", 0x001000 + i) for i in range(29)}
        kwargs = {
            "mac": cand,
            "record": None,
            "switch_macs": edge_own | {"02:22:22:00:00:01"},
            "vouched": set(),
            "arp_says_ip": "",
            "per_switch_own": {"192.0.2.2": {"02:22:22:00:00:01"}, "192.0.2.3": edge_own},
            "per_switch_name": {"192.0.2.2": "mid-sw", "192.0.2.3": "edge-sw"},
            "reachable_switches": {"192.0.2.2", "192.0.2.3"},
            "seen_switches": {"192.0.2.2"},
            "saw_mac_on": [("192.0.2.2", 2)],
            "peers_on_bport": {("192.0.2.2", 2): {"192.0.2.3"}},
        }
        owner = diag.auxiliary_switch_match(**kwargs)
        self.assertEqual(owner, ("192.0.2.3", "edge-sw", 1, 29))
        summary = diag._host_summary(
            None, cand, "", ["192.0.2.2 port Gi0/2 (a trunk)"], "", None,
            trunk_only=True, auxiliary_owner=owner,
        )
        self.assertIn("auxiliary/LAG MAC", summary)
        self.assertIn("192.0.2.3 (edge-sw)", summary)
        self.assertNotIn("switch MoonLan does not poll", summary)

        # Negative: seen in owner's own FDB
        self.assertIsNone(
            diag.auxiliary_switch_match(**{**kwargs, "seen_switches": {"192.0.2.2", "192.0.2.3"}})
        )
        # Negative: ARP record exists
        self.assertIsNone(
            diag.auxiliary_switch_match(**{**kwargs, "arp_says_ip": "198.51.100.42"})
        )
        # Negative: DB record holds IP
        self.assertIsNone(
            diag.auxiliary_switch_match(**{**kwargs, "record": {"ip": "198.51.100.42"}})
        )
        # Negative: sighting port does not lead to owner
        self.assertIsNone(
            diag.auxiliary_switch_match(**{**kwargs, "peers_on_bport": {("192.0.2.2", 2): {"192.0.2.4"}}})
        )

    def test_diag_host_formats_synthetic_lag_name_instead_of_none(self):
        cand = _mac("02:aa:bb", 0x001000 + 29)
        edge_own = {_mac("02:aa:bb", 0x001000 + i) for i in range(29)}
        cfg = Config(switches=["192.0.2.2", "192.0.2.3"], routers=[], db_path=":memory:")

        class FakeCollector:
            async def collect_arp(self, _router):
                return {}

            async def collect_router_identity(self, _router):
                return None

        async def fake_own_macs(_collector, sw):
            if sw == "192.0.2.2":
                return "mid-sw", {"02:22:22:00:00:01"}
            return "edge-sw", edge_own

        async def fake_port_maps(_collector, sw):
            # Missing bridge-ports 15 and 16 -> synthetic 15 is LAG Gi0/15+Gi0/16
            names = {1: "Gi0/1", 15: "Gi0/15", 16: "Gi0/16"}
            return {1: 1}, names, {1: 1, 15: 1, 16: 1}

        async def fake_fdb_rows(_collector, sw):
            if sw == "192.0.2.2":
                return [
                    {
                        "table": "dot1q", "oid": "1.3.6.1.2.1.17.7.1.2.2.1.2.1",
                        "suffix_len": 7, "mac": _mac("02:aa:bb", 0x001000),
                        "bridge_port": 15, "reason": "",
                    },
                    {
                        "table": "dot1q", "oid": "1.3.6.1.2.1.17.7.1.2.2.1.2.2",
                        "suffix_len": 7, "mac": cand,
                        "bridge_port": 15, "reason": "",
                    },
                ]
            return []

        async def fake_physical(_collector, _sw):
            return {1, 15, 16}

        buf = io.StringIO()
        with (
            mock.patch.object(diag, "_db_snapshot", return_value=[]),
            mock.patch.object(diag, "_make_collector", return_value=FakeCollector()),
            mock.patch.object(diag, "_own_macs_light", side_effect=fake_own_macs),
            mock.patch.object(diag, "_port_maps", side_effect=fake_port_maps),
            mock.patch.object(diag, "_fdb_rows", side_effect=fake_fdb_rows),
            mock.patch.object(diag, "_physical_ports", side_effect=fake_physical),
            contextlib.redirect_stdout(buf),
        ):
            asyncio.run(diag.run_host_diag(cand, "public", 1, cfg))
        out = buf.getvalue()
        self.assertIn("LAG Gi0/15+Gi0/16", out)
        self.assertNotIn("port None", out)
        self.assertIn("auxiliary/LAG MAC", out)
        self.assertIn("192.0.2.2 port LAG Gi0/15+Gi0/16 (a trunk)", out)


if __name__ == "__main__":
    unittest.main()
