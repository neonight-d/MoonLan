"""The switch's own number of a LAG group (v0.8.15).

A D-Link aggregate is inferred from the bridge-ports missing from
dot1dBasePortIfIndex and named by its members. Where the model's
private MIB has the table of groups (moonlan/lag_ids.py), the group
number is read in the scan, given to the aggregate whose members are
exactly the group's, and shown beside the name — never instead of it.

tests/fixtures/lag-ids-dgs1210-f1.txt is the members column of a
DGS-1210-26/F1: group 1 is ports 1 and 2, group 2 ports 15 and 16.

Run with:  python -m unittest discover -s tests
"""

import asyncio
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from service_fixture import SWITCHES  # noqa: E402,F401

from asgi_client import call  # noqa: E402
from web_source import NODE, run_page  # noqa: E402

from moonlan import derived, lag_ids, server, topology  # noqa: E402
from moonlan.routes import alarms as routes_alarms  # noqa: E402
from moonlan.routes import topology as routes_topology  # noqa: E402
from moonlan.snmp_collector import (  # noqa: E402
    PortInfo, SnmpCollector, SwitchData, lag_port_name,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures"
DGS_1210_F1 = "1.3.6.1.4.1.171.10.153.6.1"
DES_1210_28 = "1.3.6.1.4.1.171.10.75.15.2"
NOT_DLINK = "1.3.6.1.4.1.14988.1"
MEMBERS_OID = "1.3.6.1.4.1.171.11.153.1000.8.1.3.1.2"


class Octets(bytes):
    """An OctetString the way pysnmp hands one over."""

    def asOctets(self) -> bytes:
        return bytes(self)


def load_walk(name: str) -> dict[str, Octets]:
    """A diag walk dump -> {full OID: octets}, from its hex lines"""
    rows: dict[str, Octets] = {}
    oid = None
    for line in (FIXTURES / name).read_text(encoding="utf-8").splitlines():
        if line.startswith("#") or not line.strip():
            continue
        if line.strip().startswith("hex:"):
            rows[oid] = Octets(bytes.fromhex(line.split(":", 1)[1].strip()))
        else:
            oid = line.split("  (", 1)[0].strip()
    return rows


class Replay:
    """Walks out of a captured column; counts what was asked"""

    def __init__(self, rows):
        self.rows = rows
        self.walks = []

    async def _walk(self, host, oid):
        self.walks.append(oid)
        prefix = oid + "."
        for full in sorted((o for o in self.rows if o.startswith(prefix)),
                           key=lambda o: [int(p) for p in o.split(".")]):
            yield tuple(int(p) for p in full[len(prefix):].split(".")), self.rows[full]


def dlink(ip="10.1.0.21", sys_object_id=DGS_1210_F1, groups=None):
    """A D-Link switch of 26 ports with inferred aggregates"""
    sw = SwitchData(ip=ip, reachable=True, sys_name="access-sw",
                    sys_object_id=sys_object_id)
    for i in range(1, 27):
        sw.ports[i] = PortInfo(if_index=i, name=f"Gi0/{i}", oper_up=True,
                               speed_mbps=1000)
    sw.lag_groups = groups if groups is not None else {1: [1, 2], 15: [15, 16]}
    for bp, members in sw.lag_groups.items():
        sw.ports[-bp] = PortInfo(if_index=-bp, name=lag_port_name(sw, members),
                                 is_physical=False)
    return sw


class MaskTest(unittest.TestCase):
    def test_the_high_bit_of_the_first_byte_is_port_one(self):
        self.assertEqual(lag_ids.ports_of(bytes.fromhex("c0000000")), {1, 2})
        self.assertEqual(lag_ids.ports_of(bytes.fromhex("00030000")), {15, 16})
        self.assertEqual(lag_ids.ports_of(bytes.fromhex("00000000")), set())
        self.assertEqual(lag_ids.ports_of(b""), set())

    def test_a_mask_longer_than_the_ports(self):
        self.assertEqual(
            lag_ids.ports_of(bytes.fromhex("c0" + "00" * 15)), {1, 2}
        )

    def test_the_label(self):
        self.assertEqual(lag_ids.label("LAG Gi0/1+Gi0/2", 1), "LAG 1 · Gi0/1+Gi0/2")
        self.assertEqual(lag_ids.label("LAG Gi0/1+Gi0/2", None), "LAG Gi0/1+Gi0/2")


class ProfileTest(unittest.TestCase):
    def test_dgs_1210_f1_has_one(self):
        profile = lag_ids.profile_for(DGS_1210_F1)
        self.assertEqual(profile.name, "D-Link DGS-1210 F1")
        self.assertEqual(profile.members_oid, MEMBERS_OID)

    def test_another_dlink_and_another_vendor_have_none(self):
        self.assertIsNone(lag_ids.profile_for(DES_1210_28))
        self.assertIsNone(lag_ids.profile_for(NOT_DLINK))
        self.assertIsNone(lag_ids.profile_for(""))


class MatchTest(unittest.TestCase):
    def test_the_captured_groups_number_the_aggregates(self):
        replay = Replay(load_walk("lag-ids-dgs1210-f1.txt"))
        groups = asyncio.run(lag_ids.read_groups(
            replay, "10.1.0.21", lag_ids.profile_for(DGS_1210_F1)))
        self.assertEqual(groups, {1: {1, 2}, 2: {15, 16}})
        self.assertEqual(replay.walks, [MEMBERS_OID])
        numbered, unmatched = lag_ids.match(groups, {1: [1, 2], 15: [15, 16]})
        self.assertEqual(numbered, {1: 1, 15: 2})
        self.assertEqual(unmatched, {})

    def test_only_the_same_set_of_members(self):
        groups = {1: {1, 2}, 2: {15, 16, 17}, 3: {30, 31}}
        numbered, unmatched = lag_ids.match(groups, {1: [1, 2], 15: [15, 16]})
        self.assertEqual(numbered, {1: 1})
        self.assertEqual(unmatched, {2: {15, 16, 17}, 3: {30, 31}})


class CollectorTest(unittest.TestCase):
    def collector(self, rows):
        collector = SnmpCollector.__new__(SnmpCollector)
        replay = Replay(rows)
        collector._walk = replay._walk
        return collector, replay

    def test_a_matching_switch_gets_its_numbers(self):
        collector, replay = self.collector(load_walk("lag-ids-dgs1210-f1.txt"))
        sw = dlink()
        asyncio.run(collector._number_lag_groups(sw.ip, sw))
        self.assertEqual(sw.lag_ids, {1: 1, 15: 2})
        self.assertEqual(replay.walks, [MEMBERS_OID])

    def test_another_switch_is_asked_nothing(self):
        for oid in (DES_1210_28, NOT_DLINK, ""):
            with self.subTest(oid):
                collector, replay = self.collector(load_walk("lag-ids-dgs1210-f1.txt"))
                sw = dlink(sys_object_id=oid)
                asyncio.run(collector._number_lag_groups(sw.ip, sw))
                self.assertEqual(replay.walks, [])
                self.assertEqual(sw.lag_ids, {})

    def test_a_mismatch_has_no_number_and_one_line_for_life(self):
        collector, _ = self.collector(load_walk("lag-ids-dgs1210-f1.txt"))
        sw = dlink(groups={1: [1, 2], 15: [15, 16, 17]})
        with self.assertLogs("moonlan.snmp_collector", "INFO") as logs:
            asyncio.run(collector._number_lag_groups(sw.ip, sw))
        self.assertEqual(sw.lag_ids, {1: 1})
        lines = [line for line in logs.output if "LAG group" in line]
        self.assertEqual(len(lines), 1)
        self.assertIn("LAG group 2", lines[0])
        self.assertIn("15, 16", lines[0])
        with self.assertNoLogs("moonlan.snmp_collector", "INFO"):
            asyncio.run(collector._number_lag_groups(sw.ip, dlink(
                groups={1: [1, 2], 15: [15, 16, 17]})))

    def test_no_answer_is_no_number(self):
        collector, _ = self.collector({})
        sw = dlink()
        asyncio.run(collector._number_lag_groups(sw.ip, sw))
        self.assertEqual(sw.lag_ids, {})


class ReadingTest(unittest.TestCase):
    def test_without_numbers_the_reading_is_as_before(self):
        sw = dlink()
        reading = sw.to_dict()
        self.assertNotIn("lag_ids", reading)
        self.assertEqual(list(reading)[-1], "poll_seconds")

    def test_with_numbers_the_key_is_there_and_read_back(self):
        sw = dlink()
        sw.lag_ids = {1: 1, 15: 2}
        reading = json.loads(json.dumps(sw.to_dict()))
        self.assertEqual(reading["lag_ids"], {"1": 1, "15": 2})
        self.assertEqual(SwitchData.from_dict(reading).lag_ids, {1: 1, 15: 2})

    def test_a_v0814_reading_loads_without_numbers(self):
        reading = dlink().to_dict()
        self.assertEqual(SwitchData.from_dict(reading).lag_ids, {})


class ApiTest(unittest.TestCase):
    def setUp(self):
        self.sw = dlink()
        self.sw.lag_ids = {1: 1}
        self.other = dlink(ip="10.1.0.10", groups={})

    def test_the_link_carries_the_numbers_it_knows(self):
        link = topology._make_link(self.sw, -1, self.other, 25)
        self.assertEqual(link["lag"]["a_id"], 1)
        self.assertNotIn("b_id", link["lag"])
        bare = topology._make_link(dlink(), -1, self.other, 25)
        self.assertNotIn("a_id", bare["lag"])

    def test_ports_and_alarms(self):
        with mock.patch.dict(server.rt.switch_data, {self.sw.ip: self.sw}):
            answer = asyncio.run(routes_topology.api_switch_ports(self.sw.ip))
            rows = {p["name"]: p for p in answer["ports"]}
            self.assertEqual(rows["LAG Gi0/1+Gi0/2"]["lag_id"], 1)
            self.assertEqual(rows["Gi0/1"]["lag_id"], 1)
            self.assertNotIn("lag_id", rows["LAG Gi0/15+Gi0/16"])
            self.assertNotIn("lag_id", rows["Gi0/15"])
            self.assertNotIn("lag_id", rows["Gi0/3"])
            self.assertEqual(derived.lag_number(self.sw.ip, "LAG Gi0/1+Gi0/2"), 1)
            meta = routes_alarms._alarm_meta(
                {"type": "port_errors", "subject": f"{self.sw.ip}:lag[Gi0/1+Gi0/2]"},
                {}, {self.sw.ip: "access-sw"},
            )
            self.assertEqual(meta["port"], "LAG Gi0/1+Gi0/2")
            self.assertEqual(meta["lag_id"], 1)
            plain = routes_alarms._alarm_meta(
                {"type": "port_errors", "subject": f"{self.sw.ip}:lag[Gi0/15+Gi0/16]"},
                {}, {self.sw.ip: "access-sw"},
            )
            self.assertNotIn("lag_id", plain)


MAP_STATE = ("hosts", "unlocated", "pseudo_switches", "offline_groups",
             "trunk_groups", "bridges", "external_networks")


class TopologyNodesTest(unittest.TestCase):
    """A node on a numbered aggregate gets lag_id in /api/topology, at
    request time (v0.8.16)"""

    def setUp(self):
        self.sw = dlink()
        self.sw.lag_ids = {1: 1}
        state = server.rt.state
        self._saved = {key: getattr(state, key) for key in MAP_STATE}
        self.addCleanup(lambda: [setattr(state, k, v) for k, v in self._saved.items()])
        ip = self.sw.ip
        numbered, bare = "LAG Gi0/1+Gi0/2", "LAG Gi0/15+Gi0/16"
        state.hosts = [
            {"mac": "02:ee:00:00:01:01", "switch": ip, "port": numbered},
            {"mac": "02:ee:00:00:01:02", "switch": ip, "port": bare},
            {"mac": "02:ee:00:00:01:03", "switch": ip, "port": "Gi0/3"},
            {"mac": "02:ee:00:00:01:04", "switch": "10.1.0.99", "port": numbered},
        ]
        state.unlocated = [{"mac": "02:ee:00:00:01:05", "switch": ip, "port": numbered}]
        state.pseudo_switches = [{"id": f"pseudo:{ip}:{numbered}", "switch": ip, "port": numbered}]
        state.offline_groups = [{"id": f"offline:{ip}:{numbered}", "switch": ip, "port": numbered}]
        state.trunk_groups = [{"id": f"trunk:{ip}:{numbered}", "switch": ip, "port": numbered,
                               "count": 2}]
        state.bridges = [{"id": "bridge:02:ee:00:00:55:01", "chassis_id": "02:ee:00:00:55:01",
                          "switch": ip, "port": numbered}]
        state.external_networks = [{"id": f"external:{ip}:{bare}", "switch": ip, "port": bare}]

    def topology(self):
        with mock.patch.dict(server.rt.switch_data, {self.sw.ip: self.sw}):
            return call(server.app, "GET", "/api/topology").json()

    def test_the_number_where_the_switch_has_one(self):
        topo = self.topology()
        hosts = {h["mac"]: h for h in topo["hosts"]}
        self.assertEqual(hosts["02:ee:00:00:01:01"]["lag_id"], 1)
        for section in ("unlocated", "pseudo_switches", "offline_groups", "trunk_groups",
                        "bridges"):
            with self.subTest(section):
                self.assertEqual(topo[section][0]["lag_id"], 1)
        # an aggregate without a number, a port, a switch nobody polls
        for mac in ("02:ee:00:00:01:02", "02:ee:00:00:01:03", "02:ee:00:00:01:04"):
            self.assertNotIn("lag_id", hosts[mac])
        self.assertNotIn("lag_id", topo["external_networks"][0])

    def test_never_into_the_maps_state(self):
        self.topology()
        state = server.rt.state.as_dict()
        for section in MAP_STATE:
            with self.subTest(section):
                self.assertFalse(any("lag_id" in node for node in state[section]))


@unittest.skipUnless(NODE, "node is not installed")
class CardTest(unittest.TestCase):
    """The card's "Port" line of a node on a numbered aggregate"""

    def test_lag_n_in_the_cards(self):
        from test_lag_fold import DOM
        out = run_page(DOM + r"""
const ip = "10.1.0.21", port = "LAG Gi0/1+Gi0/2";
const ps = { id: "pseudo:" + ip + ":" + port, switch: ip, port, lag_id: 2 };
const host = { mac: "02:ee:00:00:01:01", switch: ip, port, lag_id: 2, ip: "10.1.5.5" };
const plain = { mac: "02:ee:00:00:01:02", switch: ip, port: "Gi0/3" };
__done({ ps: nodePort(ps), host: nodePort(host), plain: nodePort(plain),
         none: nodePort({ switch: ip, port: "" }), bare: nodePort({ switch: ip, port }) });
""")
        self.assertEqual(out, {"ps": "LAG 2 · Gi0/1+Gi0/2", "host": "LAG 2 · Gi0/1+Gi0/2",
                               "plain": "Gi0/3", "none": "", "bare": "LAG Gi0/1+Gi0/2"})

    def test_every_port_line_of_a_card_goes_through_it(self):
        from web_source import function
        card = function("showDetails")
        self.assertNotRegex(card, r'portLabel"\)\}</dt><dd>\$\{\w+\.port\b')
        for item in ("group", "bridge", "external", "ps", "host"):
            self.assertIn(f"nodePort({item})", card)


class DiagTest(unittest.TestCase):
    def test_the_aggregate_lines_carry_the_number(self):
        from moonlan import diag
        speeds = {15: 1000, 16: 1000}
        self.assertEqual(
            diag._lag_group_line(15, [15, 16], speeds, "LAG Gi0/15+Gi0/16", 2),
            "LAG on bridge-port 15: members 15, 16 (2×1000 Mbit/s) — "
            "LAG 2 · Gi0/15+Gi0/16",
        )
        self.assertEqual(
            diag._lag_group_line(15, [15, 16], speeds, "LAG Gi0/15+Gi0/16"),
            "LAG on bridge-port 15: members 15, 16 (2×1000 Mbit/s) — "
            "LAG Gi0/15+Gi0/16",
        )
        self.assertTrue(diag._lag_group_line(15, [15, 16], speeds, number=2)
                        .endswith(" — LAG 2 on the switch"))

    def test_the_numbers_come_from_the_same_walk(self):
        from moonlan import diag
        replay = Replay(load_walk("lag-ids-dgs1210-f1.txt"))
        numbers = asyncio.run(diag._lag_numbers(
            replay, "10.1.0.21", DGS_1210_F1, {1: [1, 2], 15: [15, 16]}))
        self.assertEqual(numbers, {1: 1, 15: 2})
        replay = Replay(load_walk("lag-ids-dgs1210-f1.txt"))
        self.assertEqual(asyncio.run(diag._lag_numbers(
            replay, "10.1.0.21", NOT_DLINK, {1: [1, 2]})), {})
        self.assertEqual(replay.walks, [])


if __name__ == "__main__":
    unittest.main()
