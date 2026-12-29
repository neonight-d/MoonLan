"""Tests for traffic history storage, migrations, rollups, retention, and config."""

from __future__ import annotations

import math
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from moonlan import traffic
from moonlan.config import TrafficHistoryConfig, load_config
from moonlan.db import Database


class TrafficDbMigrationTest(unittest.TestCase):
    def test_idempotent_migration_on_legacy_db(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "legacy.db"
            # Build a minimal pre-v0.9.0 database without traffic tables
            conn = sqlite3.connect(str(db_path))
            conn.executescript(
                """
                CREATE TABLE hosts (
                    mac TEXT PRIMARY KEY,
                    ip TEXT DEFAULT '',
                    name TEXT DEFAULT '',
                    switch_ip TEXT DEFAULT '',
                    port TEXT DEFAULT '',
                    first_seen REAL NOT NULL,
                    last_seen REAL NOT NULL
                );
                CREATE TABLE journal (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts REAL NOT NULL,
                    event TEXT NOT NULL,
                    mac TEXT NOT NULL,
                    details TEXT DEFAULT ''
                );
                CREATE TABLE layout (
                    node_id TEXT PRIMARY KEY,
                    x REAL NOT NULL,
                    y REAL NOT NULL,
                    pinned INTEGER DEFAULT 0,
                    updated_at REAL NOT NULL
                );
                CREATE TABLE users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    name_key TEXT NOT NULL UNIQUE,
                    role TEXT NOT NULL,
                    password TEXT NOT NULL,
                    totp_secret TEXT DEFAULT '',
                    totp_enabled INTEGER DEFAULT 0,
                    recovery TEXT DEFAULT '',
                    must_change INTEGER DEFAULT 0,
                    disabled INTEGER DEFAULT 0,
                    created_at REAL NOT NULL,
                    last_login REAL DEFAULT 0
                );
                CREATE TABLE subscriptions (
                    user_id INTEGER NOT NULL,
                    channel TEXT NOT NULL,
                    address TEXT NOT NULL,
                    confirmed_at REAL NOT NULL,
                    enabled INTEGER DEFAULT 1,
                    alarm_types TEXT DEFAULT NULL,
                    PRIMARY KEY (user_id, channel)
                );
                """
            )
            conn.close()

            db = Database(db_path)
            try:
                tables = {
                    row[0]
                    for row in db._conn.execute(
                        "SELECT name FROM sqlite_master WHERE type = 'table'"
                    )
                }
                self.assertIn("traffic_raw", tables)
                self.assertIn("traffic_rollup", tables)
                raw_idx = {
                    row[1]
                    for row in db._conn.execute("PRAGMA index_list(traffic_raw)")
                }
                rollup_idx = {
                    row[1]
                    for row in db._conn.execute("PRAGMA index_list(traffic_rollup)")
                }
                self.assertIn("idx_traffic_raw_ts", raw_idx)
                self.assertIn("idx_traffic_rollup_tier_ts", rollup_idx)
                self.assertEqual(
                    db.traffic_extent(), {"raw": 0, "agg_5m": 0, "agg_1h": 0}
                )

                # Simulate calling _migrate() directly on a pre-existing DB
                with db._lock, db._conn:
                    db._conn.execute("DROP TABLE traffic_raw")
                    db._conn.execute("DROP TABLE traffic_rollup")
                with self.assertLogs("moonlan.db", level="INFO") as logs:
                    db._migrate()
                joined = "\n".join(logs.output)
                self.assertIn("traffic_raw", joined)
                self.assertIn("traffic_rollup", joined)
                self.assertIn("idx_traffic_raw_ts", joined)
                self.assertIn("idx_traffic_rollup_tier_ts", joined)
            finally:
                db.close()

            # Re-opening is completely idempotent (no duplicate migrations)
            db2 = Database(db_path)
            try:
                self.assertEqual(
                    db2.traffic_extent(), {"raw": 0, "agg_5m": 0, "agg_1h": 0}
                )
            finally:
                db2.close()


class TrafficRollupAndRetentionTest(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")

    def tearDown(self):
        self.db.close()

    def test_record_batch_idempotent_and_null_safe_max(self):
        base = 1_800_000_000  # divisible by 300 and 3600? let's align explicitly
        b_ts = traffic.bucket_ts(base, traffic.TIER_5M)
        samples = [
            ("192.0.2.1", "Gi0/1", b_ts + 10, 100, None),
            ("192.0.2.1", "Gi0/1", b_ts + 70, None, 200),
            ("192.0.2.1", "Gi0/1", b_ts + 130, 50, 300),
            ("192.0.2.1", "Gi0/1", b_ts + 190, None, None),  # ignored
        ]
        self.assertEqual(self.db.record_traffic_batch(samples), 3)
        # Re-inserting exact same samples must not double-count rollups
        self.assertEqual(self.db.record_traffic_batch(samples), 0)

        m5 = self.db.query_traffic_rollup(
            traffic.TIER_5M, "192.0.2.1", "Gi0/1", b_ts - 1
        )
        self.assertEqual(len(m5), 1)
        # rx values: [100, 50] -> avg 75, max 100 (NOT wiped to NULL!)
        # tx values: [200, 300] -> avg 250, max 300 (NOT wiped to NULL!)
        self.assertEqual(m5[0]["rx_avg"], 75)
        self.assertEqual(m5[0]["rx_max"], 100)
        self.assertEqual(m5[0]["tx_avg"], 250)
        self.assertEqual(m5[0]["tx_max"], 300)
        self.assertEqual(m5[0]["samples"], 2)

        raw = self.db.query_traffic_raw("192.0.2.1", "Gi0/1", b_ts)
        self.assertEqual(len(raw), 3)

    def test_independent_single_direction_stays_none(self):
        b_ts = traffic.bucket_ts(1_800_003_600, traffic.TIER_1H)
        self.db.record_traffic_batch([
            ("192.0.2.2", "Gi0/5", b_ts + 60, 400_000, None),
            ("192.0.2.2", "Gi0/5", b_ts + 120, 600_000, None),
        ])
        h1 = self.db.query_traffic_rollup(
            traffic.TIER_1H, "192.0.2.2", "Gi0/5", b_ts
        )
        self.assertEqual(len(h1), 1)
        self.assertEqual(h1[0]["rx_avg"], 500_000)
        self.assertEqual(h1[0]["rx_max"], 600_000)
        self.assertIsNone(h1[0]["tx_avg"])
        self.assertIsNone(h1[0]["tx_max"])

    def test_batched_purge_respects_per_tier_cutoffs(self):
        base = 1_800_000_000
        raw_rows = [
            ("192.0.2.1", "Gi0/1", base + i * 60, 100, 200)
            for i in range(7)
        ]
        self.db.seed_traffic_raw_batch(raw_rows)
        m5_rows = [
            (300, "192.0.2.1", "Gi0/1", base + i * 300, 100, 1, 100, 200, 1, 200)
            for i in range(7)
        ]
        h1_rows = [
            (3600, "192.0.2.1", "Gi0/1", base + i * 3600, 100, 1, 100, 200, 1, 200)
            for i in range(5)
        ]
        self.db.seed_traffic_rollup_batch(m5_rows + h1_rows)

        deleted = self.db.purge_traffic(
            raw_cutoff=base + 5 * 60,       # deletes 5 rows in batches of 2
            agg_5m_cutoff=base + 4 * 300,   # deletes 4 rows
            agg_1h_cutoff=base + 2 * 3600,  # deletes 2 rows
            batch=2,
        )
        self.assertEqual(deleted, (5, 4, 2))
        self.assertEqual(
            self.db.traffic_extent(), {"raw": 2, "agg_5m": 3, "agg_1h": 3}
        )


class TrafficHelpersAndConfigTest(unittest.TestCase):
    def test_validate_rate_bps_bounds_and_outliers(self):
        self.assertIsNone(traffic.validate_rate_bps(None, 1000))
        self.assertIsNone(traffic.validate_rate_bps(-1.0, 1000))
        self.assertIsNone(traffic.validate_rate_bps(math.nan, 1000))
        self.assertIsNone(traffic.validate_rate_bps(math.inf, 1000))
        # 1.09x of 1000M accepted; 1.11x rejected
        self.assertEqual(traffic.validate_rate_bps(1090.0, 1000), 1_090_000_000)
        self.assertIsNone(traffic.validate_rate_bps(1110.0, 1000))
        # Unknown speed uses MAX_SANE_BPS (100 Gbit/s)
        self.assertEqual(traffic.validate_rate_bps(500.0, 0), 500_000_000)
        self.assertIsNone(traffic.validate_rate_bps(101_000.0, 0))
        # Huge/spoofed ifHighSpeed is still capped at ABSOLUTE_MAX_BPS (1 Tbit/s)
        self.assertEqual(
            traffic.validate_rate_bps(900_000.0, 2_000_000),
            900_000_000_000,
        )
        self.assertIsNone(traffic.validate_rate_bps(1_050_000.0, 2_000_000))

    def test_resolve_range_dynamic_retention_fallback(self):
        default_cfg = TrafficHistoryConfig()
        self.assertEqual(traffic.resolve_range("1h", default_cfg, 60)[0], "raw")
        self.assertEqual(traffic.resolve_range("24h", default_cfg, 60)[0], "raw")
        self.assertEqual(traffic.resolve_range("7d", default_cfg, 60)[0], "5m")
        self.assertEqual(traffic.resolve_range("30d", default_cfg, 60)[0], "1h")

        short_cfg = TrafficHistoryConfig(raw_hours=6, agg_5m_days=3, agg_1h_days=30)
        self.assertEqual(traffic.resolve_range("1h", short_cfg, 60)[0], "raw")
        self.assertEqual(traffic.resolve_range("24h", short_cfg, 60)[0], "5m")
        self.assertEqual(traffic.resolve_range("7d", short_cfg, 60)[0], "1h")
        self.assertEqual(traffic.resolve_range("30d", short_cfg, 60)[0], "1h")

        with self.assertRaises(ValueError):
            traffic.resolve_range("90d", default_cfg, 60)

        # Extreme retention + short poll interval still escalates off raw
        extreme_cfg = TrafficHistoryConfig(
            raw_hours=168, agg_5m_days=90, agg_1h_days=365
        )
        self.assertEqual(traffic.resolve_range("7d", extreme_cfg, 5)[0], "5m")
        self.assertEqual(traffic.resolve_range("24h", extreme_cfg, 5)[0], "5m")

    def test_downsample_sparkline_preserves_gaps(self):
        pts = [
            {"ts": 0, "rx_bps": 100, "tx_bps": 200},
            {"ts": 50, "rx_bps": 300, "tx_bps": None},
            {"ts": 990, "rx_bps": 500, "tx_bps": 600},
        ]
        sp = traffic.downsample_sparkline(pts, from_ts=0, to_ts=1000, buckets=10)
        self.assertEqual(len(sp), 10)
        self.assertEqual(sp[0], {"ts": 0, "rx": 200, "tx": 200})
        self.assertIsNone(sp[5]["rx"])
        self.assertIsNone(sp[5]["tx"])
        self.assertEqual(sp[9], {"ts": 900, "rx": 500, "tx": 600})

    def test_config_loads_and_clamps_traffic_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg_file = Path(tmp) / "config.yaml"
            cfg_file.write_text(
                "traffic_history:\n"
                "  enabled: false\n"
                "  raw_hours: 0\n"
                "  agg_5m_days: 999\n"
                "  agg_1h_days: 14\n",
                encoding="utf-8",
            )
            with mock.patch.dict(os.environ, {"MOONLAN_CONFIG": str(cfg_file)}):
                cfg = load_config()
        self.assertFalse(cfg.traffic_history.enabled)
        self.assertEqual(cfg.traffic_history.raw_hours, 24.0)
        self.assertEqual(cfg.traffic_history.agg_5m_days, 7.0)
        self.assertEqual(cfg.traffic_history.agg_1h_days, 14.0)
        self.assertGreaterEqual(len(cfg.report.problems), 2)


if __name__ == "__main__":
    unittest.main()
