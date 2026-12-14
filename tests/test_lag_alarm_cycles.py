"""Separate hysteresis threshold `thresholds.lag_alarm_cycles` tests (v0.8.21)."""

from __future__ import annotations

import logging
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import service_fixture  # noqa: F401  (sets MOONLAN_CONFIG first)
from asgi_client import call
from test_settings import Snapshot

from moonlan import alarms, server, settings
from moonlan.alarms import AlarmEngine
from moonlan.config import Config, load_config
from moonlan.db import Database
from moonlan.notify import Notifier

SWITCH_IP = "192.0.2.10"
LAG_PORT = "lag[Gi0/15+Gi0/16]"
LAG_SUBJECT = f"{SWITCH_IP}:{LAG_PORT}"
PORT_NAME = "Gi0/5"
PORT_SUBJECT = f"{SWITCH_IP}:{PORT_NAME}"


def _lag_metrics(up: int, total: int = 2) -> list[dict]:
    return [
        {
            "port": LAG_PORT,
            "speed_mbps": 2000,
            "in_mbps": 10.0,
            "out_mbps": 10.0,
            "in_errors_per_min": 0.0,
            "out_errors_per_min": 0.0,
            "in_discards_per_min": 0.0,
            "out_discards_per_min": 0.0,
            "error_ratio": 0.0,
            "lag_up": up,
            "lag_total": total,
        }
    ]


def _port_error_metrics() -> list[dict]:
    return [
        {
            "port": PORT_NAME,
            "speed_mbps": 1000,
            "in_mbps": 10.0,
            "out_mbps": 10.0,
            "in_errors_per_min": 50.0,
            "out_errors_per_min": 0.0,
            "in_discards_per_min": 0.0,
            "out_discards_per_min": 0.0,
            "error_ratio": 0.05,
        }
    ]


class LagAlarmCyclesEngineTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.db = Database(":memory:")
        self.addCleanup(self.db.close)
        self.cfg = Config()
        self.notifier = Notifier(self.cfg)
        self.engine = AlarmEngine(
            self.db, self.notifier, self.cfg.thresholds, self.cfg.notifications
        )

    async def test_default_raises_and_clears_in_one_cycle_while_port_alarms_wait_three(self):
        self.assertEqual(self.cfg.thresholds.lag_alarm_cycles, 1)
        self.assertEqual(self.cfg.thresholds.port_alarm_cycles, 3)

        with self.assertLogs("moonlan", logging.WARNING):
            await self.engine.on_counters(SWITCH_IP, _lag_metrics(1, 2) + _port_error_metrics())
        self.assertIn(("lag_degraded", LAG_SUBJECT), self.engine._active)
        self.assertNotIn(("port_errors", PORT_SUBJECT), self.engine._active)

        # Clears in 1 healthy cycle while port_errors still rises only after 3
        with self.assertLogs("moonlan", logging.INFO):
            await self.engine.on_counters(SWITCH_IP, _lag_metrics(2, 2) + _port_error_metrics())
        self.assertNotIn(("lag_degraded", LAG_SUBJECT), self.engine._active)
        self.assertNotIn(("port_errors", PORT_SUBJECT), self.engine._active)

        with self.assertLogs("moonlan", logging.WARNING):
            await self.engine.on_counters(SWITCH_IP, _lag_metrics(2, 2) + _port_error_metrics())
        self.assertIn(("port_errors", PORT_SUBJECT), self.engine._active)
        # Healthy inactive LAG does not accumulate _lag_under entries
        self.assertNotIn(LAG_SUBJECT, self.engine._lag_under)
        self.assertNotIn(LAG_SUBJECT, self.engine._lag_over)

    async def test_custom_cycles_and_interrupted_streak_reset(self):
        self.cfg.thresholds.lag_alarm_cycles = 2
        self.cfg.thresholds.port_alarm_cycles = 4

        # Degraded -> healthy breaks streak before 2 cycles
        await self.engine.on_counters(SWITCH_IP, _lag_metrics(1, 2))
        self.assertNotIn(("lag_degraded", LAG_SUBJECT), self.engine._active)
        await self.engine.on_counters(SWITCH_IP, _lag_metrics(2, 2))
        self.assertNotIn(("lag_degraded", LAG_SUBJECT), self.engine._active)
        self.assertNotIn(LAG_SUBJECT, self.engine._lag_over)
        self.assertNotIn(LAG_SUBJECT, self.engine._lag_under)

        # 2 consecutive degraded cycles raise
        await self.engine.on_counters(SWITCH_IP, _lag_metrics(1, 2))
        self.assertNotIn(("lag_degraded", LAG_SUBJECT), self.engine._active)
        with self.assertLogs("moonlan", logging.WARNING):
            await self.engine.on_counters(SWITCH_IP, _lag_metrics(1, 2))
        self.assertIn(("lag_degraded", LAG_SUBJECT), self.engine._active)

        # Healthy -> degraded resets recovery streak before 2 cycles
        await self.engine.on_counters(SWITCH_IP, _lag_metrics(2, 2))
        self.assertIn(("lag_degraded", LAG_SUBJECT), self.engine._active)
        await self.engine.on_counters(SWITCH_IP, _lag_metrics(1, 2))
        self.assertIn(("lag_degraded", LAG_SUBJECT), self.engine._active)
        self.assertNotIn(LAG_SUBJECT, self.engine._lag_under)

        # 2 consecutive healthy cycles clear
        await self.engine.on_counters(SWITCH_IP, _lag_metrics(2, 2))
        self.assertIn(("lag_degraded", LAG_SUBJECT), self.engine._active)
        with self.assertLogs("moonlan", logging.INFO):
            await self.engine.on_counters(SWITCH_IP, _lag_metrics(2, 2))
        self.assertNotIn(("lag_degraded", LAG_SUBJECT), self.engine._active)
        self.assertNotIn(LAG_SUBJECT, self.engine._lag_under)

    async def test_manual_clear_and_janitor_clean_lag_streaks(self):
        self.cfg.thresholds.lag_alarm_cycles = 2
        await self.engine.on_counters(SWITCH_IP, _lag_metrics(1, 2))
        with self.assertLogs("moonlan", logging.WARNING):
            await self.engine.on_counters(SWITCH_IP, _lag_metrics(1, 2))
        self.assertIn(LAG_SUBJECT, self.engine._lag_over)
        alarm = self.db.alarms(active=True)[0]
        await self.engine.manual_clear(alarm["id"], "operator")
        self.assertNotIn(LAG_SUBJECT, self.engine._lag_over)
        self.assertNotIn(LAG_SUBJECT, self.engine._lag_under)

        # Raise again and clear via janitor (subjects missing repeatedly)
        await self.engine.on_counters(SWITCH_IP, _lag_metrics(1, 2))
        with self.assertLogs("moonlan", logging.WARNING):
            await self.engine.on_counters(SWITCH_IP, _lag_metrics(1, 2))
        for _ in range(alarms.JANITOR_CYCLES):
            await self.engine.janitor(set())
        self.assertNotIn(("lag_degraded", LAG_SUBJECT), self.engine._active)
        self.assertNotIn(LAG_SUBJECT, self.engine._lag_over)
        self.assertNotIn(LAG_SUBJECT, self.engine._lag_under)


class LagAlarmCyclesConfigAndApiTest(unittest.TestCase):
    def test_legacy_yaml_without_key_defaults_to_one_and_invalid_range_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            legacy_cfg = root / "legacy.yaml"
            legacy_cfg.write_text("thresholds:\n  port_alarm_cycles: 4\n", encoding="utf-8")
            with mock.patch.dict(os.environ, {"MOONLAN_CONFIG": str(legacy_cfg)}):
                cfg = load_config()
            self.assertEqual(cfg.thresholds.port_alarm_cycles, 4)
            self.assertEqual(cfg.thresholds.lag_alarm_cycles, 1)

            db = Database(root / "moonlan.db")
            self.addCleanup(db.close)
            custom_cfg = root / "custom.yaml"
            custom_cfg.write_text("thresholds:\n  lag_alarm_cycles: 3\n", encoding="utf-8")
            with mock.patch.dict(os.environ, {"MOONLAN_CONFIG": str(custom_cfg)}):
                cfg3 = load_config()
                rep3 = settings.load(cfg3, db)
            self.assertEqual(cfg3.thresholds.lag_alarm_cycles, 3)
            self.assertEqual(rep3.invalid, [])

            for bad_val in (0, 101):
                db_bad = Database(root / f"bad_{bad_val}.db")
                self.addCleanup(db_bad.close)
                bad_cfg = root / f"bad_{bad_val}.yaml"
                bad_cfg.write_text(
                    f"thresholds:\n  lag_alarm_cycles: {bad_val}\n", encoding="utf-8"
                )
                with mock.patch.dict(os.environ, {"MOONLAN_CONFIG": str(bad_cfg)}):
                    loaded = load_config()
                    rep = settings.load(loaded, db_bad)
                self.assertEqual(loaded.thresholds.lag_alarm_cycles, 1)
                self.assertEqual([k for k, _, _ in rep.invalid], ["thresholds.lag_alarm_cycles"])

    def test_settings_api_updates_live_engine_and_rejects_out_of_range(self):
        Snapshot(self)
        bad = call(server.app, "PUT", "/api/settings", json_body={"thresholds.lag_alarm_cycles": 0})
        self.assertEqual(bad.status, 400)
        self.assertEqual(
            bad.json()["errors"]["thresholds.lag_alarm_cycles"],
            {"code": "range", "min": 1, "max": 100},
        )
        ok = call(server.app, "PUT", "/api/settings", json_body={"thresholds.lag_alarm_cycles": 2})
        self.assertEqual(ok.status, 200)
        self.assertEqual(server.rt.config.thresholds.lag_alarm_cycles, 2)
        self.assertEqual(server.rt.alarm_engine._thresholds.lag_alarm_cycles, 2)


if __name__ == "__main__":
    unittest.main()
