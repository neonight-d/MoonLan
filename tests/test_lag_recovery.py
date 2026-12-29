"""Targeted port speed & oper_status refresh during counters recovery."""

from __future__ import annotations

import asyncio
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import service_fixture  # noqa: F401  (sets MOONLAN_CONFIG first)
from asgi_client import call
from web_source import NODE, function

from moonlan import counters, poller, server
from moonlan.snmp_collector import (
    OID_IF_HIGH_SPEED,
    OID_IF_OPER_STATUS,
    OID_IF_SPEED,
    PortInfo,
    SwitchData,
    WalkStatus,
)

SW_A = "192.0.2.10"
SW_B = "192.0.2.20"


class FakeSpeedCollector:
    """Minimal collector serving counter walks and targeted speed/oper GETs."""

    def __init__(
        self,
        *,
        oper: dict[int, int],
        hc_speeds: dict[int, int | None] | None = None,
        speeds32: dict[int, int | None] | None = None,
        paused: set[tuple[str, str]] | None = None,
        truncated_oper_at: int | None = None,
    ):
        self.oper = dict(oper)
        self.hc_speeds = dict(hc_speeds or {})
        self.speeds32 = dict(speeds32 or {})
        self.paused = set(paused or ())
        self.truncated_oper_at = truncated_oper_at
        self.gets: list[str] = []

    def begin_scan_cycle(self) -> None:
        pass

    def is_oid_paused(self, host: str, oid: str) -> bool:
        return (host, oid) in self.paused

    async def _walk(self, host: str, oid: str):
        if oid == OID_IF_OPER_STATUS:
            for if_index, val in sorted(self.oper.items()):
                if (
                    self.truncated_oper_at is not None
                    and if_index > self.truncated_oper_at
                ):
                    break
                yield (if_index,), val
            return
        if oid in (
            counters.OID_HC_IN_OCTETS,
            counters.OID_HC_OUT_OCTETS,
        ):
            for if_index in sorted(self.oper):
                yield (if_index,), 1000 * if_index

    def last_walk_status(self, host: str, oid: str) -> WalkStatus:
        if oid == OID_IF_OPER_STATUS and self.truncated_oper_at is not None:
            rows = sum(1 for i in self.oper if i <= self.truncated_oper_at)
            return WalkStatus(
                oid=oid,
                rows=rows,
                error="No SNMP response received before timeout",
                truncated=True,
                last_oid=f"{oid}.{self.truncated_oper_at}",
            )
        rows = len(self.oper) if oid in (
            OID_IF_OPER_STATUS, counters.OID_HC_IN_OCTETS, counters.OID_HC_OUT_OCTETS,
        ) else 0
        return WalkStatus(oid=oid, rows=rows)

    async def _get(self, host: str, oid: str):
        self.gets.append(oid)
        base, _, raw_idx = oid.rpartition(".")
        idx = int(raw_idx)
        if base == OID_IF_HIGH_SPEED:
            return self.hc_speeds.get(idx)
        if base == OID_IF_SPEED:
            return self.speeds32.get(idx)
        if base == OID_IF_OPER_STATUS:
            return self.oper.get(idx)
        return None


def _make_lag_switch(ip: str, *, p16_up: bool, p16_speed: int) -> SwitchData:
    sw = SwitchData(ip=ip, reachable=True, sys_name="sw1.example.test")
    sw.ports[15] = PortInfo(if_index=15, name="Gi0/15", oper_up=True, speed_mbps=1000)
    sw.ports[16] = PortInfo(
        if_index=16, name="Gi0/16", oper_up=p16_up, speed_mbps=p16_speed
    )
    sw.ports[-15] = PortInfo(
        if_index=-15, name="LAG Gi0/15+Gi0/16", oper_up=False, is_physical=False
    )
    sw.lag_groups = {15: [15, 16]}
    return sw


class LagRecoveryCountersTest(unittest.TestCase):
    def test_member_down_to_up_refreshes_speed_and_renders_2x1g(self):
        sw_a = _make_lag_switch(SW_A, p16_up=False, p16_speed=0)
        sw_b = _make_lag_switch(SW_B, p16_up=True, p16_speed=1000)
        collector = FakeSpeedCollector(
            oper={15: 1, 16: 1},
            hc_speeds={16: 1000},
        )
        raw_state = {
            "switches": [
                {"ip": SW_A, "name": "sw1.example.test", "port_prefix": "Gi0/"},
                {"ip": SW_B, "name": "sw2.example.test", "port_prefix": "Gi0/"},
            ],
            "links": [
                {
                    "a": SW_A,
                    "b": SW_B,
                    "a_port": "LAG Gi0/15+Gi0/16",
                    "b_port": "LAG Gi0/15+Gi0/16",
                    "speed_mbps": 1000,
                    "source": "both",
                    "lag": {
                        "members": ["Gi0/15", "Gi0/16"],
                        "count": 2,
                        "active": 1,
                        "a_members": ["Gi0/15", "Gi0/16"],
                        "b_members": ["Gi0/15", "Gi0/16"],
                        "a_states": [True, False],
                        "b_states": [True, True],
                        "trunk": True,
                    },
                }
            ],
            "hosts": [],
            "pseudo_switches": [],
            "offline_groups": [],
            "trunk_groups": [],
            "bridges": [],
            "external_networks": [],
            "unlocated": [],
            "stp": None,
        }
        fake_state = mock.MagicMock()
        fake_state.as_dict.return_value = raw_state

        with (
            mock.patch.object(poller, "get_collector", return_value=collector),
            mock.patch.object(server.rt, "switch_data", {SW_A: sw_a, SW_B: sw_b}),
            mock.patch.object(server.rt, "state", fake_state),
            mock.patch.object(server.rt.config, "switches", [SW_A]),
            mock.patch.object(server.rt.config, "demo", False),
            mock.patch.object(server.rt.config.loop_detection, "enabled", False),
        ):
            asyncio.run(poller.run_counters())

            self.assertTrue(sw_a.ports[16].oper_up)
            self.assertEqual(sw_a.ports[16].speed_mbps, 1000)
            # Only recovered port 16 was queried — never steady port 15 or synthetic -15
            self.assertEqual(
                [g for g in collector.gets if g != counters.OID_SYS_UPTIME],
                [f"{OID_IF_HIGH_SPEED}.16"],
            )

            ports_resp = call(server.app, "GET", f"/api/switch/{SW_A}/ports")
            self.assertEqual(ports_resp.status, 200)
            by_name = {p["name"]: p for p in ports_resp.json()["ports"]}
            self.assertTrue(by_name["Gi0/16"]["oper_up"])
            self.assertEqual(by_name["Gi0/16"]["speed_mbps"], 1000)
            self.assertTrue(by_name["LAG Gi0/15+Gi0/16"]["oper_up"])
            self.assertEqual(by_name["LAG Gi0/15+Gi0/16"]["speed_mbps"], 2000)

            topo_resp = call(server.app, "GET", "/api/topology")
            self.assertEqual(topo_resp.status, 200)
            link = topo_resp.json()["links"][0]
            self.assertEqual(link["speed_mbps"], 2000)
            self.assertEqual(link["lag"]["active"], 2)
            self.assertEqual(link["lag"]["a_states"], [True, True])

        if NODE:
            import json
            import subprocess
            script = (
                "const t = (k) => k === 'lacp' ? 'LACP' : k;\n"
                "const fmt = (k, v) => k === 'lagMembersShort'"
                " ? v.active + '/' + v.total : k;\n"
                + function("fmtSpeed")
                + "\n"
                + function("linkLabel")
                + f"\nconsole.log(linkLabel({json.dumps(link)}, false));"
            )
            done = subprocess.run(
                [NODE, "-e", script],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            self.assertEqual(done.returncode, 0, done.stderr)
            label = done.stdout.strip()
            self.assertIn("2×1", label)
            self.assertNotIn("500", label)

    def test_steady_up_ports_skip_speed_queries(self):
        sw = _make_lag_switch(SW_A, p16_up=True, p16_speed=1000)
        collector = FakeSpeedCollector(
            oper={15: 1, 16: 1}, hc_speeds={15: 1000, 16: 1000}
        )
        with (
            mock.patch.object(poller, "get_collector", return_value=collector),
            mock.patch.object(server.rt, "switch_data", {SW_A: sw}),
            mock.patch.object(server.rt.config, "switches", [SW_A]),
            mock.patch.object(server.rt.config, "demo", False),
            mock.patch.object(server.rt.config.loop_detection, "enabled", False),
        ):
            asyncio.run(poller.run_counters())
        self.assertEqual(
            [g for g in collector.gets if g != counters.OID_SYS_UPTIME], []
        )

    def test_up_port_with_zero_speed_refreshes_with_ifspeed_fallback(self):
        sw = _make_lag_switch(SW_A, p16_up=True, p16_speed=0)
        collector = FakeSpeedCollector(
            oper={15: 1, 16: 1},
            hc_speeds={16: 0},
            speeds32={16: 1_000_000_000},
        )
        with (
            mock.patch.object(poller, "get_collector", return_value=collector),
            mock.patch.object(server.rt, "switch_data", {SW_A: sw}),
            mock.patch.object(server.rt.config, "switches", [SW_A]),
            mock.patch.object(server.rt.config, "demo", False),
            mock.patch.object(server.rt.config.loop_detection, "enabled", False),
        ):
            asyncio.run(poller.run_counters())
        self.assertEqual(sw.ports[16].speed_mbps, 1000)
        self.assertEqual(
            [g for g in collector.gets if g != counters.OID_SYS_UPTIME],
            [f"{OID_IF_HIGH_SPEED}.16", f"{OID_IF_SPEED}.16"],
        )

    def test_collect_port_speeds_respects_dead_oid_pause_and_skips_negative(self):
        collector = FakeSpeedCollector(
            oper={16: 1},
            hc_speeds={16: 1000},
            speeds32={16: 100_000_000},
            paused={(SW_A, OID_IF_HIGH_SPEED)},
        )
        got = asyncio.run(
            counters.collect_port_speeds(collector, SW_A, [-15, 0, 16, 16])
        )
        self.assertEqual(got, {16: 100})
        self.assertEqual(collector.gets, [f"{OID_IF_SPEED}.16"])

    def test_collect_samples_fills_truncated_oper_status(self):
        collector = FakeSpeedCollector(
            oper={15: 1, 16: 1},
            truncated_oper_at=15,
        )
        _samples, oper, _cols = asyncio.run(
            counters.collect_samples(collector, SW_A, {15, 16, -15})
        )
        self.assertEqual(oper, {15: True, 16: True})
        self.assertEqual(
            [g for g in collector.gets if g != counters.OID_SYS_UPTIME],
            [f"{OID_IF_OPER_STATUS}.16"],
        )


if __name__ == "__main__":
    unittest.main()
