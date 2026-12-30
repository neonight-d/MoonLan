"""Tests for Stage 2B traffic polling, anomaly guards, RBAC API, and demo seed."""

from __future__ import annotations

import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import service_fixture  # noqa: F401  (sets MOONLAN_CONFIG first)
from asgi_client import call

from moonlan import auth, counters, demo, poller, server, signin
from moonlan.counters import CounterStore, PortRates, Sample
from moonlan.db import Database
from moonlan.snmp_collector import PortInfo, SwitchData


def _port(
    if_index: int,
    name: str,
    *,
    oper_up: bool = True,
    speed_mbps: int = 1000,
    is_physical: bool = True,
) -> PortInfo:
    return PortInfo(
        if_index=if_index,
        name=name,
        oper_up=oper_up,
        speed_mbps=speed_mbps,
        is_physical=is_physical,
    )


class CounterAnomalyGuardsTest(unittest.TestCase):
    def test_sys_uptime_reboot_clears_all_baselines_for_device(self):
        store = CounterStore()
        ip = "192.0.2.10"
        t0 = 1_800_000_000.0
        # Baseline has both port 1 and port 2
        store.update(
            ip,
            {
                1: Sample(
                    ts=t0, in_octets=10_000, out_octets=20_000, sys_uptime=500_000
                ),
                2: Sample(
                    ts=t0, in_octets=30_000, out_octets=40_000, sys_uptime=500_000
                ),
            },
            {1: 1000, 2: 1000},
        )
        # Reboot poll reports ONLY port 1 with lower sysUpTime -> clears port 2 too!
        r_reboot = store.update(
            ip,
            {
                1: Sample(
                    ts=t0 + 60, in_octets=1_000, out_octets=2_000, sys_uptime=1_000
                )
            },
            {1: 1000, 2: 1000},
        )
        self.assertEqual(r_reboot, {})
        self.assertNotIn((ip, 2), store._last)
        # Next poll seeing port 2 again starts a fresh baseline (no stale spike)
        r_after = store.update(
            ip,
            {
                1: Sample(
                    ts=t0 + 120,
                    in_octets=751_000,
                    out_octets=2_000,
                    sys_uptime=7_000,
                ),
                2: Sample(
                    ts=t0 + 120,
                    in_octets=500_000,
                    out_octets=500_000,
                    sys_uptime=7_000,
                ),
            },
            {1: 1000, 2: 1000},
        )
        self.assertIn(1, r_after)
        self.assertNotIn(2, r_after)

    def test_sys_uptime_32bit_wrap_is_not_treated_as_reboot(self):
        store = CounterStore()
        ip = "192.0.2.11"
        t0 = 1_800_000_000.0
        near_wrap = counters.UPTIME_WRAP32 - 10_000
        store.update(
            ip,
            {1: Sample(ts=t0, in_octets=0, out_octets=0, sys_uptime=near_wrap)},
            {1: 1000},
        )
        r = store.update(
            ip,
            {1: Sample(ts=t0 + 60, in_octets=7_500_000, out_octets=0, sys_uptime=500)},
            {1: 1000},
        )
        self.assertIn(1, r)
        self.assertAlmostEqual(r[1].in_mbps, 1.0, places=3)

    def test_max_dt_gap_drops_stretched_rate_and_resets_baseline(self):
        store = CounterStore()
        ip = "192.0.2.12"
        t0 = 1_800_000_000.0
        store.update(ip, {1: Sample(ts=t0, in_octets=0, out_octets=0)}, {1: 1000})
        r_gap = store.update(
            ip,
            {1: Sample(ts=t0 + 1200, in_octets=100_000_000, out_octets=0)},
            {1: 1000},
            max_dt=600,
        )
        self.assertEqual(r_gap, {})
        r_next = store.update(
            ip,
            {1: Sample(ts=t0 + 1260, in_octets=107_500_000, out_octets=0)},
            {1: 1000},
            max_dt=600,
        )
        self.assertIn(1, r_next)
        self.assertAlmostEqual(r_next[1].in_mbps, 1.0, places=3)


class SwitchTrafficRecordingTest(unittest.TestCase):
    def _rate(
        self, ts: float, rx_mbps: float | None, tx_mbps: float | None
    ) -> PortRates:
        return PortRates(
            ts=ts, in_mbps=rx_mbps, out_mbps=tx_mbps,
            in_errors_per_min=0.0, out_errors_per_min=0.0,
            in_discards_per_min=0.0, out_discards_per_min=0.0,
        )

    def test_physical_outlier_filtered_and_degraded_lag_recorded(self):
        ts = 1_800_000_000
        sw = SwitchData(
            ip="192.0.2.20",
            reachable=True,
            ports={
                1: _port(1, "Gi0/1", speed_mbps=1000),
                2: _port(2, "Gi0/2", speed_mbps=1000),
                3: _port(3, "Gi0/3", oper_up=False, speed_mbps=1000),
                4: _port(4, "Gi0/4", oper_up=True, speed_mbps=1000),
                -3: _port(
                    -3, "LAG Gi0/3+Gi0/4",
                    oper_up=True, speed_mbps=0, is_physical=False,
                ),
            },
            lag_groups={3: [3, 4]},
        )
        rates = {
            1: self._rate(ts, 120.0, 1150.0),  # tx > 1.1x (1100M) -> None
            2: self._rate(ts, 1120.0, 1120.0), # both > 1.1x -> omitted
            4: self._rate(ts, 300.0, 200.0),   # only active member of degraded LAG
        }
        rows = poller._record_switch_traffic(sw, rates, ts)
        by_port = {r[1]: r for r in rows}
        self.assertEqual(
            by_port["Gi0/1"], ("192.0.2.20", "Gi0/1", ts, 120_000_000, None)
        )
        self.assertNotIn("Gi0/2", by_port)
        self.assertEqual(
            by_port["LAG Gi0/3+Gi0/4"],
            ("192.0.2.20", "LAG Gi0/3+Gi0/4", ts, 300_000_000, 200_000_000),
        )

    def test_lag_missing_live_member_or_all_down_is_skipped(self):
        ts = 1_800_000_000
        sw = SwitchData(
            ip="192.0.2.21",
            reachable=True,
            ports={
                3: _port(3, "Gi0/3", oper_up=True, speed_mbps=1000),
                4: _port(4, "Gi0/4", oper_up=True, speed_mbps=1000),
                -3: _port(
                    -3, "LAG Gi0/3+Gi0/4",
                    oper_up=True, speed_mbps=0, is_physical=False,
                ),
                5: _port(5, "Gi0/5", oper_up=False, speed_mbps=1000),
                6: _port(6, "Gi0/6", oper_up=False, speed_mbps=1000),
                -5: _port(
                    -5, "LAG Gi0/5+Gi0/6",
                    oper_up=False, speed_mbps=0, is_physical=False,
                ),
            },
            lag_groups={3: [3, 4], 5: [5, 6]},
        )
        # Member 3 is up but missing from rates -> honest gap for LAG Gi0/3+Gi0/4
        rows = poller._record_switch_traffic(
            sw, {4: self._rate(ts, 100.0, 100.0)}, ts
        )
        ports = {r[1] for r in rows}
        self.assertNotIn("LAG Gi0/3+Gi0/4", ports)
        self.assertNotIn("LAG Gi0/5+Gi0/6", ports)

    def test_real_lag_emitted_once_and_falls_back_only_when_direct_empty(self):
        ts = 1_800_000_000
        sw = SwitchData(
            ip="192.0.2.22",
            reachable=True,
            ports={
                1: _port(1, "Gi0/1", speed_mbps=1000),
                2: _port(2, "Gi0/2", speed_mbps=1000),
                100: _port(100, "Po1", speed_mbps=2000, is_physical=False),
            },
            lag_members={1: 100, 2: 100},
        )
        # Direct rate present -> emitted ONCE with direct value (not member sum)
        rows_direct = poller._record_switch_traffic(
            sw,
            {
                1: self._rate(ts, 100.0, 100.0),
                2: self._rate(ts, 150.0, 150.0),
                100: self._rate(ts, 260.0, 240.0),
            },
            ts,
        )
        po1_rows = [r for r in rows_direct if r[1] == "Po1"]
        self.assertEqual(len(po1_rows), 1)
        self.assertEqual(po1_rows[0][3:], (260_000_000, 240_000_000))

        # Direct rate present but both directions None -> falls back to member sum
        rows_fallback = poller._record_switch_traffic(
            sw,
            {
                1: self._rate(ts, 100.0, 50.0),
                2: self._rate(ts, 150.0, 70.0),
                100: self._rate(ts, None, None),
            },
            ts,
        )
        po1_fb = [r for r in rows_fallback if r[1] == "Po1"]
        self.assertEqual(len(po1_fb), 1)
        self.assertEqual(po1_fb[0][3:], (250_000_000, 120_000_000))

    def test_lag_with_unknown_member_speed_does_not_lower_cap(self):
        ts = 1_800_000_000
        sw = SwitchData(
            ip="192.0.2.23",
            reachable=True,
            ports={
                1: _port(1, "Gi0/1", speed_mbps=1000),
                2: _port(2, "Gi0/2", speed_mbps=0),  # unknown speed
                -1: _port(
                    -1, "LAG Gi0/1+Gi0/2",
                    oper_up=True, speed_mbps=0, is_physical=False,
                ),
            },
            lag_groups={1: [1, 2]},
        )
        rows = poller._record_switch_traffic(
            sw,
            {
                1: self._rate(ts, 800.0, 400.0),
                2: self._rate(ts, 700.0, 300.0),
            },
            ts,
        )
        lag_rows = [r for r in rows if r[1] == "LAG Gi0/1+Gi0/2"]
        self.assertEqual(len(lag_rows), 1)
        # Total 1.5 Gbit/s must NOT be capped against partial 1 Gbit/s speed
        self.assertEqual(lag_rows[0][3:], (1_500_000_000, 700_000_000))


class TrafficApiAndDemoTest(unittest.TestCase):
    def setUp(self):
        self.accounts = server.rt.accounts
        self.db = server.rt.db
        self._clean()
        self.addCleanup(self._clean)

    def _clean(self):
        with self.accounts._lock, self.accounts._conn:
            self.accounts._conn.execute("DELETE FROM sessions")
            self.accounts._conn.execute("DELETE FROM users")
        with self.db._lock, self.db._conn:
            self.db._conn.execute("DELETE FROM traffic_raw")
            self.db._conn.execute("DELETE FROM traffic_rollup")

    def _account(self, name: str, role: str) -> str:
        row = self.accounts.add_user(name, role, auth.hash_password("x" * 12))
        token = auth.new_token()
        self.accounts.add_session(
            auth.token_hash(token), row["id"], time.time(), second_factor=True
        )
        return f"{signin.SESSION_COOKIE}={token}"

    def test_rbac_validation_clamping_and_disabled_mode(self):
        # Open mode while sign-in is off
        self.assertEqual(
            call(
                server.app, "GET",
                "/api/traffic/history?device=192.0.2.1&port=Gi0/1&range=1h",
            ).status,
            200,
        )
        self.assertEqual(
            call(server.app, "GET", "/api/traffic/sparklines?range=1h").status,
            200,
        )

        admin = self._account("adm", "admin")
        user = self._account("usr", "user")
        viewer = self._account("vwr", "viewer")

        # Unauthenticated rejected when sign-in is on
        self.assertEqual(
            call(
                server.app, "GET",
                "/api/traffic/history?device=192.0.2.1&port=Gi0/1&range=1h",
            ).status,
            401,
        )
        self.assertEqual(
            call(server.app, "GET", "/api/traffic/sparklines?range=1h").status,
            401,
        )
        # Viewer, user, admin all allowed
        for cookie in (viewer, user, admin):
            self.assertEqual(
                call(
                    server.app, "GET",
                    "/api/traffic/history?device=192.0.2.1&port=Gi0/1&range=24h",
                    cookie=cookie,
                ).status,
                200,
            )
            self.assertEqual(
                call(
                    server.app, "GET",
                    "/api/traffic/sparklines?range=24h&buckets=500",
                    cookie=cookie,
                ).status,
                200,
            )
        # Validation errors
        self.assertEqual(
            call(
                server.app, "GET",
                "/api/traffic/history?device=&port=Gi0/1&range=1h",
                cookie=viewer,
            ).status,
            400,
        )
        self.assertEqual(
            call(
                server.app, "GET",
                f"/api/traffic/history?device={'a' * 129}&port=Gi0/1&range=1h",
                cookie=viewer,
            ).status,
            400,
        )
        self.assertEqual(
            call(
                server.app, "GET",
                "/api/traffic/history?device=192.0.2.1&port=Gi0/1&range=99d",
                cookie=viewer,
            ).status,
            400,
        )
        self.assertEqual(
            call(
                server.app, "GET",
                "/api/traffic/sparklines?range=7d",
                cookie=viewer,
            ).status,
            400,
        )
        # Disabled short-circuit
        orig_enabled = server.rt.config.traffic_history.enabled
        server.rt.config.traffic_history.enabled = False
        try:
            with mock.patch.object(self.db, "query_traffic_raw") as q_raw:
                res = call(
                    server.app, "GET",
                    "/api/traffic/history?device=192.0.2.1&port=Gi0/1&range=1h",
                    cookie=viewer,
                )
                self.assertEqual(res.status, 200)
                self.assertFalse(res.json()["enabled"])
                self.assertEqual(res.json()["points"], [])
                q_raw.assert_not_called()
            sp = call(
                server.app, "GET",
                "/api/traffic/sparklines?range=1h",
                cookie=viewer,
            )
            self.assertEqual(sp.status, 200)
            self.assertFalse(sp.json()["enabled"])
            self.assertEqual(sp.json()["items"], {})
        finally:
            server.rt.config.traffic_history.enabled = orig_enabled

    def test_demo_seed_populates_all_tiers_gap_and_single_direction(self):
        mem = Database(":memory:")
        try:
            now = 1_800_000_000.0
            demo.seed_traffic_history(mem, now=now)
            ext = mem.traffic_extent()
            self.assertGreater(ext["raw"], 1000)
            self.assertGreater(ext["agg_5m"], 1000)
            self.assertGreater(ext["agg_1h"], 1000)

            # Single-direction switch has tx=None
            no_out = mem.query_traffic_raw(
                demo.DemoCounters.NO_OUT_OCTETS_SWITCH,
                "LAG Gi0/23+Gi0/24",
                int(now - 3600),
                int(now),
            )
            self.assertTrue(no_out)
            self.assertTrue(all(p["tx_bps"] is None for p in no_out))

            # Intentional 15m gap ~2h ago on core-sw Po1; uniform 60s step elsewhere
            po1_raw = mem.query_traffic_raw(
                "10.0.0.10", "Po1", int(now - 24 * 3600), int(now)
            )
            gap_start = (int(now) // 60) * 60 - 2 * 3600
            gap_end = gap_start + 15 * 60
            in_gap = [p for p in po1_raw if gap_start <= p["ts"] < gap_end]
            self.assertEqual(in_gap, [])
            wide_gaps = [
                po1_raw[i]["ts"] - po1_raw[i - 1]["ts"]
                for i in range(1, len(po1_raw))
                if po1_raw[i]["ts"] - po1_raw[i - 1]["ts"] > 150
            ]
            # Exactly one wide gap (the intentional 15m outage) across all 24h
            self.assertEqual(len(wide_gaps), 1)
            self.assertGreaterEqual(wide_gaps[0], 15 * 60)

            # Sparklines endpoint clamps buckets and returns `points`
            orig_db = server.rt.db
            orig_sw = server.rt.switch_data
            orig_state = server.rt.state
            switches = demo.demo_network(advance=False)
            server.rt.db = mem
            server.rt.switch_data = {sw.ip: sw for sw in switches}
            try:
                with mock.patch.object(
                    orig_state, "as_dict",
                    return_value={
                        "switches": [
                            {"ip": "10.0.0.10", "stp_root": True},
                            {"ip": "10.0.0.21", "stp_root": False},
                        ],
                        "links": [
                            {
                                "a": "10.0.0.10", "a_port": "Po1",
                                "b": "10.0.0.21", "b_port": "Po1",
                                "speed_mbps": 2000, "stp_blocking": False,
                            }
                        ],
                        "hosts": [], "bridges": [],
                    },
                ):
                    res = call(
                        server.app, "GET",
                        "/api/traffic/sparklines?range=1h&buckets=500",
                    )
                self.assertEqual(res.status, 200)
                body = res.json()
                self.assertTrue(body["enabled"])
                self.assertIn("sw:10.0.0.21", body["items"])
                item = body["items"]["sw:10.0.0.21"]
                self.assertEqual(item["port"], "Po1")
                self.assertEqual(len(item["points"]), 120)
                self.assertIn("rx_last", item)
                self.assertIn("rx_peak", item)

                # Deduplication, merged_into skip & missing-mac guard in sparklines
                with (
                    mock.patch.object(
                        orig_state, "as_dict",
                        return_value={
                            "switches": [],
                            "links": [],
                            "hosts": [
                                {
                                    "mac": "02:00:00:00:00:01",
                                    "router_ip": "198.51.100.1",
                                    "switch": "10.0.0.10",
                                    "port": "Po1",
                                },
                                {
                                    "mac": "02:00:00:00:00:02",
                                    "router_ip": "198.51.100.2",
                                    "switch": "10.0.0.10",
                                    "port": "Po1",
                                },
                                {
                                    "mac": "02:00:00:00:00:06",
                                    "router_ip": "198.51.100.1",
                                    "switch": "10.0.0.10",
                                    "port": "Po1",
                                    "merged_into": "host:02:00:00:00:00:01",
                                },
                                {
                                    "mac": "",
                                    "router_ip": "198.51.100.3",
                                    "switch": "10.0.0.10",
                                    "port": "Po1",
                                },
                            ],
                            "bridges": [],
                        },
                    ),
                    mock.patch.object(
                        mem, "query_traffic_raw", wraps=mem.query_traffic_raw
                    ) as spy_raw,
                ):
                    res2 = call(
                        server.app, "GET",
                        "/api/traffic/sparklines?range=1h&buckets=10",
                    )
                self.assertEqual(res2.status, 200)
                items2 = res2.json()["items"]
                self.assertNotIn("host:", items2)
                self.assertNotIn("host:02:00:00:00:00:06", items2)
                self.assertIn("host:02:00:00:00:00:01", items2)
                self.assertEqual(spy_raw.call_count, 1)
            finally:
                server.rt.db = orig_db
                server.rt.switch_data = orig_sw
        finally:
            mem.close()


class LagSparklineSpeedTest(unittest.TestCase):
    def test_real_ieee_lag_sums_active_members_before_own_speed(self):
        from moonlan.routes import traffic as traffic_routes

        sw = SwitchData(
            ip="192.0.2.50",
            reachable=True,
            ports={
                1: _port(1, "Gi0/1", oper_up=True, speed_mbps=1000),
                2: _port(2, "Gi0/2", oper_up=True, speed_mbps=1000),
                100: _port(
                    100, "Po1", oper_up=True, speed_mbps=1000, is_physical=False
                ),
            },
            lag_members={1: 100, 2: 100},
        )
        with mock.patch.dict(server.rt.switch_data, {sw.ip: sw}, clear=False):
            self.assertEqual(
                traffic_routes._resolve_port_speed_bps(sw.ip, "Po1"),
                2_000_000_000,
            )

    def test_router_on_2g_lag_uses_2g_scale_even_if_bond_or_members_report_1g(self):
        from moonlan.routes import traffic as traffic_routes

        sw = SwitchData(
            ip="192.0.2.51",
            reachable=True,
            ports={
                15: _port(15, "Gi0/15", oper_up=True, speed_mbps=1000),
                16: _port(16, "Gi0/16", oper_up=True, speed_mbps=1000),
                -15: _port(
                    -15, "LAG Gi0/15+Gi0/16",
                    oper_up=True, speed_mbps=0, is_physical=False,
                ),
            },
            lag_groups={15: [15, 16]},
        )
        r_bond_1g = {
            "198.51.100.10": {
                1: _port(1, "ether1", oper_up=True, speed_mbps=1000, is_physical=True),
                10: _port(
                    10, "bond1", oper_up=True, speed_mbps=1000, is_physical=False
                ),
            }
        }
        r_phys_only = {
            "198.51.100.11": {
                1: _port(1, "ether1", oper_up=True, speed_mbps=1000, is_physical=True),
                2: _port(2, "ether2", oper_up=True, speed_mbps=1000, is_physical=True),
            }
        }
        node_bond = {"router": {"interfaces": [{"name": "bond1", "kind": "bond"}]}}
        with (
            mock.patch.dict(server.rt.switch_data, {sw.ip: sw}, clear=False),
            mock.patch.dict(
                server.rt.router_ports, {**r_bond_1g, **r_phys_only}, clear=False
            ),
        ):
            # Bond interface reporting 1G on a 2G switch LAG -> promoted to 2G
            self.assertEqual(
                traffic_routes._pick_router_port(
                    "198.51.100.10", sw.ip, "LAG Gi0/15+Gi0/16", node=node_bond
                ),
                ("198.51.100.10", "bond1", 2_000_000_000),
            )
            # No bond interface UP on router -> falls back to switch LAG port & 2G
            self.assertEqual(
                traffic_routes._pick_router_port(
                    "198.51.100.11", sw.ip, "LAG Gi0/15+Gi0/16", node={}
                ),
                (sw.ip, "LAG Gi0/15+Gi0/16", 2_000_000_000),
            )


if __name__ == "__main__":
    unittest.main()
