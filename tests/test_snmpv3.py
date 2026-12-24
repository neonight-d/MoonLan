"""SNMPv3 secret loading and configuration tests (v0.8.21)."""

from __future__ import annotations

import ast
import asyncio
import contextlib
import io
import json
import os
import sys
import tempfile
import time
import unittest
import warnings
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from moonlan import derived, diag, pinger, poller, snmp_collector, startup
from moonlan.config import (
    SECRET_KEYS,
    Config,
    HostSnmp,
    SnmpConfig,
    SnmpV3Config,
    load_config,
    parse_routers,
    parse_switches,
)
from moonlan.db import Database
from moonlan.mapping import build as map_build
from moonlan.secrets import (
    MAX_SECRET_BYTES,
    SecretConfigError,
    SecretValue,
    load_secret_ref,
)
from moonlan.snmp_collector import (
    OID_SYS_DESCR,
    OID_SYS_NAME,
    READING_FORMAT,
    SILENCE_CONFIG,
    SILENCE_USM,
    STATE_RESTORED,
    SnmpCollector,
    SwitchData,
    diagnose_silence,
)

ROOT = Path(__file__).resolve().parent.parent


class SecretValueTest(unittest.TestCase):
    def test_masking_in_repr_str_and_format(self):
        secret = SecretValue("super-secret-auth-key")
        self.assertEqual(repr(secret), "***")
        self.assertEqual(str(secret), "***")
        self.assertEqual(f"{secret}", "***")
        self.assertEqual(f"{secret!r}", "***")
        self.assertEqual(f"{secret:10s}", "***")
        self.assertEqual(secret.get(), "super-secret-auth-key")

    def test_immutability_equality_and_hashing(self):
        a = SecretValue("alpha-key-123")
        b = SecretValue("alpha-key-123")
        c = SecretValue("other-key-456")
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)
        self.assertNotEqual(a, "alpha-key-123")
        self.assertEqual(len({a, b, c}), 2)
        self.assertEqual({a: 1}[b], 1)
        u1 = SecretValue("ключ-доступа")
        u2 = SecretValue("ключ-доступа")
        u3 = SecretValue("другой-ключ!")
        self.assertEqual(u1, u2)
        self.assertNotEqual(u1, u3)
        self.assertEqual(len({u1, u2, u3}), 2)
        self.assertTrue(bool(a))
        self.assertFalse(bool(SecretValue("")))
        with self.assertRaises(AttributeError):
            a._value = "changed"  # type: ignore[misc]
        with self.assertRaises(AttributeError):
            del a._value  # type: ignore[misc]


class SecretLoaderTest(unittest.TestCase):
    def test_load_from_file_0600_0400_and_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "auth.key"
            path.write_text("  my-auth-key-value  \r\n", encoding="utf-8")
            os.chmod(path, 0o600)
            loaded = load_secret_ref(path, None, "snmp.auth_key")
            self.assertEqual(loaded.get(), "  my-auth-key-value  ")

            os.chmod(path, 0o400)
            self.assertEqual(
                load_secret_ref(path, None, "snmp.auth_key").get(),
                "  my-auth-key-value  ",
            )

            link = Path(tmp) / "auth-link.key"
            os.symlink(path, link)
            self.assertEqual(
                load_secret_ref(link, None, "snmp.auth_key").get(),
                "  my-auth-key-value  ",
            )

    def test_load_from_env(self):
        with mock.patch.dict(os.environ, {"MOONLAN_V3_AUTH": "env-secret-key\n"}):
            loaded = load_secret_ref(None, "MOONLAN_V3_AUTH", "snmp.auth_key")
            self.assertEqual(loaded.get(), "env-secret-key")

    def test_rejects_open_permissions_without_leaking_secret(self):
        secret_text = "VERY-SENSITIVE-KEY-12345"
        with tempfile.TemporaryDirectory() as tmp:
            for mode in (0o644, 0o640, 0o604):
                with self.subTest(mode=oct(mode)):
                    path = Path(tmp) / f"key_{mode:o}"
                    path.write_text(secret_text, encoding="utf-8")
                    os.chmod(path, mode)
                    with self.assertRaises(SecretConfigError) as ctx:
                        load_secret_ref(path, None, "snmp.auth_key")
                    self.assertNotIn(secret_text, str(ctx.exception))

    def test_rejects_directory_oversized_empty_and_short_secrets(self):
        short_secret = "short7!"
        long_secret = "x" * (MAX_SECRET_BYTES + 1)
        with tempfile.TemporaryDirectory() as tmp:
            # Directory
            with self.assertRaises(SecretConfigError):
                load_secret_ref(tmp, None, "snmp.auth_key")

            # Oversized file
            big = Path(tmp) / "big.key"
            big.write_text(long_secret, encoding="utf-8")
            os.chmod(big, 0o600)
            with self.assertRaises(SecretConfigError) as ctx:
                load_secret_ref(big, None, "snmp.auth_key")
            self.assertNotIn(long_secret[:32], str(ctx.exception))

            # Empty file
            empty = Path(tmp) / "empty.key"
            empty.write_text("\n", encoding="utf-8")
            os.chmod(empty, 0o600)
            with self.assertRaises(SecretConfigError):
                load_secret_ref(empty, None, "snmp.auth_key")

            # Short (< 8 UTF-8 bytes)
            short = Path(tmp) / "short.key"
            short.write_text(short_secret, encoding="utf-8")
            os.chmod(short, 0o600)
            with self.assertRaises(SecretConfigError) as ctx:
                load_secret_ref(short, None, "snmp.auth_key")
            self.assertNotIn(short_secret, str(ctx.exception))

            # Non-UTF-8 bytes never leak
            bad_bytes = Path(tmp) / "bad.key"
            bad_bytes.write_bytes(b"\xff\xfe\xfd\xfc\x00\x01\x02\x03")
            os.chmod(bad_bytes, 0o600)
            with self.assertRaises(SecretConfigError) as ctx:
                load_secret_ref(bad_bytes, None, "snmp.auth_key")
            self.assertIn("UTF-8", str(ctx.exception))

        # Oversized / short env var never leaks
        with mock.patch.dict(os.environ, {"MOONLAN_LONG": long_secret}):
            with self.assertRaises(SecretConfigError) as ctx:
                load_secret_ref(None, "MOONLAN_LONG", "snmp.priv_key")
            self.assertNotIn(long_secret[:32], str(ctx.exception))
        with mock.patch.dict(os.environ, {"MOONLAN_SHORT": short_secret}):
            with self.assertRaises(SecretConfigError) as ctx:
                load_secret_ref(None, "MOONLAN_SHORT", "snmp.priv_key")
            self.assertNotIn(short_secret, str(ctx.exception))

        # Missing / both / neither
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("MOONLAN_MISSING_KEY", None)
            with self.assertRaises(SecretConfigError):
                load_secret_ref(None, "MOONLAN_MISSING_KEY", "snmp.auth_key")
        with self.assertRaises(SecretConfigError):
            load_secret_ref("/nonexistent/key", "SOME_ENV", "snmp.auth_key")
        with self.assertRaises(SecretConfigError):
            load_secret_ref("", "", "snmp.auth_key")

    def test_utf8_byte_length_and_stdlib_only(self):
        # 4 two-byte UTF-8 characters = 8 bytes (RFC 3414 minimum)
        with mock.patch.dict(os.environ, {"MOONLAN_UTF8_KEY": "бббб"}):
            self.assertEqual(
                load_secret_ref(None, "MOONLAN_UTF8_KEY", "snmp.auth_key").get(),
                "бббб",
            )
        source = (ROOT / "moonlan" / "secrets.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        stdlib = sys.stdlib_module_names
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                self.assertEqual(node.level, 0)
                if node.module:
                    imported.add(node.module.split(".")[0])
        self.assertLessEqual(imported, stdlib)


def _write_key_file(folder: Path, name: str, value: str, mode: int = 0o600) -> Path:
    path = folder / name
    path.write_text(value + "\n", encoding="utf-8")
    os.chmod(path, mode)
    return path


def _load_yaml(folder: Path, text: str) -> Config:
    cfg_path = folder / "config.yaml"
    cfg_path.write_text(text, encoding="utf-8")
    with mock.patch.dict(os.environ, {"MOONLAN_CONFIG": str(cfg_path)}):
        return load_config()


class SnmpV3ConfigTest(unittest.TestCase):
    def test_backward_compatible_v2c_config_without_v3_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = _load_yaml(
                Path(tmp),
                "snmp:\n  community: legacy-ro\n  timeout: 7\n"
                "switches:\n  - 192.0.2.10\n"
                "routers:\n  - 192.0.2.1\n",
            )
            self.assertEqual(cfg.snmp.version, "2c")
            self.assertEqual(cfg.switches, ["192.0.2.10"])
            self.assertEqual(cfg.routers, ["192.0.2.1"])
            self.assertFalse(cfg.uses_snmpv3())
            self.assertEqual(cfg.report.problems, [])
            sw = cfg.host_snmp("192.0.2.10")
            rt = cfg.host_snmp("192.0.2.1")
            self.assertEqual((sw.version, sw.community, sw.timeout, sw.error), ("2c", "legacy-ro", 7, ""))
            self.assertIsNone(sw.v3)
            self.assertEqual((rt.version, rt.community, rt.error), ("2c", "legacy-ro", ""))
            # Positional HostSnmp call still works
            legacy = HostSnmp("pub", 5, 2, 2, 120)
            self.assertEqual((legacy.version, legacy.v3, legacy.error), ("2c", None, ""))

    def test_global_v3_inheritance_mixed_fleet_and_int_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            g_auth = _write_key_file(root, "g_auth.key", "global-auth-key-123")
            g_priv = _write_key_file(root, "g_priv.key", "global-priv-key-123")
            r_auth = _write_key_file(root, "r_auth.key", "router-auth-key-456")
            cfg = _load_yaml(
                root,
                f"snmp:\n"
                f"  version: 3\n"
                f"  username: netmon\n"
                f"  auth_protocol: SHA-256\n"
                f"  priv_protocol: AES-256\n"
                f"  auth_key_file: {g_auth}\n"
                f"  priv_key_file: {g_priv}\n"
                f"switches:\n"
                f"  - 192.0.2.10\n"
                f"  - ip: 192.0.2.11\n"
                f"    version: 2c\n"
                f"    community: old-switch-ro\n"
                f"routers:\n"
                f"  - ip: 192.0.2.1\n"
                f"    version: \"3\"\n"
                f"    username: rtrmon\n"
                f"    auth_key_file: {r_auth}\n",
            )
            self.assertEqual(cfg.report.problems, [])
            self.assertTrue(cfg.uses_snmpv3())
            sw_v3 = cfg.host_snmp("192.0.2.10")
            self.assertEqual((sw_v3.version, sw_v3.error), ("3", ""))
            self.assertEqual(sw_v3.v3.username, "netmon")
            self.assertEqual(sw_v3.v3.priv_protocol, "AES-256")
            self.assertEqual(sw_v3.v3.auth_key.get(), "global-auth-key-123")

            sw_v2 = cfg.host_snmp("192.0.2.11")
            self.assertEqual((sw_v2.version, sw_v2.community, sw_v2.error), ("2c", "old-switch-ro", ""))
            self.assertIsNone(sw_v2.v3)

            rtr = cfg.host_snmp("192.0.2.1")
            self.assertEqual((rtr.version, rtr.error), ("3", ""))
            self.assertEqual(rtr.v3.username, "rtrmon")
            self.assertEqual(rtr.v3.auth_key.get(), "router-auth-key-456")
            self.assertEqual(rtr.v3.priv_key.get(), "global-priv-key-123")
            self.assertEqual(cfg.routers, ["192.0.2.1"])
            self.assertIn("192.0.2.1", cfg.router_snmp)

    def test_host_key_source_override_file_vs_env_and_same_level_conflict(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            g_auth = _write_key_file(root, "g_auth.key", "global-auth-key-123")
            g_priv = _write_key_file(root, "g_priv.key", "global-priv-key-123")
            h_priv = _write_key_file(root, "h_priv.key", "host-priv-file-789")
            with mock.patch.dict(
                os.environ,
                {
                    "GLOBAL_PRIV_ENV": "global-priv-env-123",
                    "HOST_AUTH_ENV": "host-auth-env-456",
                },
            ):
                cfg = _load_yaml(
                    root,
                    f"snmp:\n"
                    f"  version: 3\n"
                    f"  username: netmon\n"
                    f"  auth_key_file: {g_auth}\n"
                    f"  priv_key_env: GLOBAL_PRIV_ENV\n"
                    f"switches:\n"
                    f"  - ip: 192.0.2.20\n"
                    f"    auth_key_env: HOST_AUTH_ENV\n"
                    f"    priv_key_file: {h_priv}\n"
                    f"  - ip: 192.0.2.21\n"
                    f"    auth_key_file: {g_auth}\n"
                    f"    auth_key_env: HOST_AUTH_ENV\n"
                    f"    priv_key_file: {g_priv}\n",
                )
            ok = cfg.host_snmp("192.0.2.20")
            self.assertEqual(ok.error, "")
            self.assertEqual(ok.v3.auth_key.get(), "host-auth-env-456")
            self.assertEqual(ok.v3.priv_key.get(), "host-priv-file-789")

            bad = cfg.host_snmp("192.0.2.21")
            self.assertIsNone(bad.v3)
            self.assertIn("not both", bad.error)
            self.assertIn("192.0.2.21", cfg.switches)

    def test_fail_closed_invalid_configs_and_no_secret_leak_in_report(self):
        secret_auth = "PLAINTEXT-AUTH-SECRET-XYZ"
        secret_priv = "PLAINTEXT-PRIV-SECRET-XYZ"
        secret_comm = "SECRET-COMM-XYZ"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            open_key = _write_key_file(root, "open.key", secret_auth, mode=0o644)
            ok_key = _write_key_file(root, "ok.key", "valid-secret-key-999", mode=0o600)
            cfg = _load_yaml(
                root,
                f"snmp:\n"
                f"  version: 2c\n"
                f"  auth_key: {secret_auth}\n"
                f"  auth_key_file: {ok_key}\n"
                f"switches:\n"
                f"  - community: {secret_comm}\n"
                f"    auth_key: {secret_auth}\n"
                f"  - ip: 192.0.2.30\n"
                f"    version: 3\n"
                f"    username: u1\n"
                f"    auth_protocol: MD5\n"
                f"    auth_key_file: {ok_key}\n"
                f"    priv_key_file: {ok_key}\n"
                f"  - ip: 192.0.2.31\n"
                f"    version: 3\n"
                f"    username: u2\n"
                f"    auth_protocol: SHA-1\n"
                f"    priv_protocol: DES\n"
                f"    auth_key_file: {open_key}\n"
                f"    priv_key_file: {ok_key}\n"
                f"  - ip: 192.0.2.34\n"
                f"    version: 3\n"
                f"    username: u4\n"
                f"    auth_protocol: SHA-1\n"
                f"    priv_protocol: AES-128\n"
                f"    auth_key_file: {ok_key}\n"
                f"  - ip: 192.0.2.32\n"
                f"    version: 3\n"
                f"    username: u3\n"
                f"    auth_key: {secret_auth}\n"
                f"    priv_key: {secret_priv}\n"
                f"  - ip: 192.0.2.33\n"
                f"    version: 2c\n"
                f"    username: leftover\n"
                f"routers:\n"
                f"  - ip: 198.51.100.1\n"
                f"    version: 3\n"
                f"    username: r1\n"
                f"    auth_key_file: {ok_key}\n",
            )
            # Misconfigured hosts stay in cfg.switches / cfg.routers with error set
            # (192.0.2.31 fails closed due to DES and 0644; 192.0.2.34 lacks priv_key)
            for ip in ("192.0.2.30", "192.0.2.31", "192.0.2.32", "192.0.2.33", "192.0.2.34"):
                self.assertIn(ip, cfg.switches)
                h = cfg.host_snmp(ip)
                self.assertTrue(h.error, ip)
                self.assertIsNone(h.v3, ip)
            self.assertIn("198.51.100.1", cfg.routers)
            self.assertTrue(cfg.host_snmp("198.51.100.1").error)
            self.assertIsNone(cfg.host_snmp("198.51.100.1").v3)

            # Plaintext auth_key/priv_key never added as config keys in ConfigReport.values
            report_keys = {k for k, _, _ in cfg.report.values}
            self.assertNotIn("snmp.auth_key", report_keys)
            self.assertNotIn("snmp.priv_key", report_keys)
            self.assertIn("auth_key", SECRET_KEYS)
            self.assertIn("priv_key", SECRET_KEYS)

            # No secret value appears anywhere in ConfigReport.values or ConfigReport.problems
            dumped = json.dumps(
                {"values": cfg.report.values, "problems": cfg.report.problems},
                default=str,
            )
            for forbidden_val in (secret_auth, secret_priv, secret_comm, "valid-secret-key-999"):
                self.assertNotIn(forbidden_val, dumped)

    def test_host_snmp_lookup_order_and_parse_routers(self):
        cfg = Config()
        cfg.snmp = SnmpConfig(community="global-ro", timeout=5)
        cfg.switch_snmp["192.0.2.10"] = HostSnmp("sw-ro", 2, 1, 1, 60)
        cfg.router_snmp["192.0.2.10"] = HostSnmp("rtr-ro", 9, 1, 1, 60)
        cfg.router_snmp["192.0.2.1"] = HostSnmp("rtr-ro", 9, 1, 1, 60)
        self.assertEqual(cfg.host_snmp("192.0.2.10").community, "sw-ro")
        self.assertEqual(cfg.host_snmp("192.0.2.1").community, "rtr-ro")
        self.assertEqual(cfg.host_snmp("192.0.2.99").community, "global-ro")

        addrs, r_snmp, probs = parse_routers(["192.0.2.1"], SnmpConfig())
        self.assertEqual(addrs, ["192.0.2.1"])
        self.assertEqual(probs, [])
        self.assertEqual(r_snmp["192.0.2.1"].version, "2c")

        # Backward-compatible 2-arg parse_switches
        s_addrs, _, _ = parse_switches(["192.0.2.10"], SnmpConfig())
        self.assertEqual(s_addrs, ["192.0.2.10"])


def _v3_host(
    auth_key: str,
    priv_key: str,
    *,
    username: str = "netmon",
    auth_protocol: str = "SHA-256",
    priv_protocol: str = "AES-128",
) -> HostSnmp:
    return HostSnmp(
        community="public",
        timeout=2,
        retries=1,
        retries_on_break=2,
        host_budget_seconds=120,
        version="3",
        v3=SnmpV3Config(
            username=username,
            auth_key=SecretValue(auth_key),
            priv_key=SecretValue(priv_key),
            auth_protocol=auth_protocol,
            priv_protocol=priv_protocol,
        ),
        error="",
    )


class SnmpV3CollectorTest(unittest.IsolatedAsyncioTestCase):
    async def test_fail_closed_sends_zero_pdus_and_logs_once(self):
        err_host = HostSnmp("public", 2, 1, 2, 120, version="3", v3=None, error="bad key file")
        incomplete = HostSnmp("public", 2, 1, 2, 120, version="3", v3=None, error="")
        valid_v3 = _v3_host("auth-secret-111", "priv-secret-111")
        collector = SnmpCollector(
            "public",
            per_host={
                "192.0.2.40": err_host,
                "192.0.2.41": incomplete,
                "192.0.2.42": valid_v3,
            },
        )
        self.addCleanup(collector.close)

        with mock.patch.object(snmp_collector, "get_cmd") as get_cmd, \
                mock.patch.object(snmp_collector, "walk_cmd") as walk_cmd:
            with self.assertLogs("moonlan.snmp_collector", "ERROR") as logs:
                self.assertIsNone(await collector._get("192.0.2.40", OID_SYS_NAME))
                self.assertIsNone(await collector._get("192.0.2.40", OID_SYS_NAME))
                rows = [r async for r in collector._walk("192.0.2.41", OID_SYS_NAME)]
                self.assertEqual(rows, [])
                with mock.patch.object(snmp_collector, "has_cryptography", return_value=False):
                    self.assertIsNone(await collector._get("192.0.2.42", OID_SYS_NAME))
                    verdict, why = await diagnose_silence(collector, "192.0.2.42", OID_SYS_NAME)
            get_cmd.assert_not_called()
            walk_cmd.assert_not_called()
            self.assertEqual(verdict, SILENCE_CONFIG)
            self.assertIn("cryptography", why)
            self.assertEqual(
                len([r for r in logs.records if "192.0.2.40" in r.getMessage()]),
                1,
            )

    async def test_concurrent_same_username_different_keys_isolated_engines(self):
        h1 = _v3_host("auth-key-host-one", "priv-key-host-one", username="shareduser")
        h2 = _v3_host(
            "auth-key-host-two",
            "priv-key-host-two",
            username="shareduser",
            priv_protocol="AES-256",
        )
        h3 = _v3_host("auth-key-host-one", "priv-key-host-one", username="shareduser")
        collector = SnmpCollector(
            "public",
            per_host={
                "192.0.2.51": h1,
                "192.0.2.52": h2,
                "192.0.2.53": h3,
            },
        )
        self.addCleanup(collector.close)

        seen_calls: list[tuple[str, object, object, object]] = []

        async def fake_get_cmd(engine, auth_data, target, ctx, var_bind):
            await asyncio.sleep(0.01)
            seen_calls.append((target.transport_address[0], engine, auth_data, target))
            return None, 0, 0, [(OID_SYS_NAME, "sw-ok")]

        with mock.patch.object(snmp_collector, "get_cmd", side_effect=fake_get_cmd):
            res = await asyncio.gather(
                collector._get("192.0.2.51", OID_SYS_NAME),
                collector._get("192.0.2.52", OID_SYS_NAME),
                collector._get("192.0.2.53", OID_SYS_NAME),
            )
            self.assertEqual(res, ["sw-ok", "sw-ok", "sw-ok"])
            # Second scan reuses cached engines and transport targets
            await asyncio.gather(
                collector._get("192.0.2.51", OID_SYS_NAME),
                collector._get("192.0.2.52", OID_SYS_NAME),
            )

        self.assertEqual(len(seen_calls), 5)
        first_scan = {host: (eng, usr, tgt) for host, eng, usr, tgt in seen_calls[:3]}
        e1, u1, t1 = first_scan["192.0.2.51"]
        e2, u2, t2 = first_scan["192.0.2.52"]
        e3, u3, t3 = first_scan["192.0.2.53"]
        self.assertIsNot(e1, e2)
        self.assertIsNot(u1, u2)
        self.assertIs(e1, e3)
        self.assertIs(u1, u3)
        self.assertIsNot(t1, t3)
        # Reused on repeat scan
        second_scan = {host: (eng, usr, tgt) for host, eng, usr, tgt in seen_calls[3:]}
        self.assertIs(second_scan["192.0.2.51"][0], e1)
        self.assertIs(second_scan["192.0.2.51"][2], t1)
        self.assertIs(second_scan["192.0.2.52"][0], e2)
        self.assertIs(second_scan["192.0.2.52"][2], t2)

    async def test_diagnose_silence_usm_errors_and_clear_on_success(self):
        from pysnmp.proto import errind

        v3 = _v3_host("auth-secret-111", "priv-secret-111")
        collector = SnmpCollector("public", per_host={"192.0.2.60": v3})
        self.addCleanup(collector.close)

        for err_ind, expected in (
            (errind.wrongDigest, "WrongDigest"),
            (errind.unknownUserName, "UnknownUserName"),
            (errind.decryptionError, "DecryptionError"),
            (errind.notInTimeWindow, "NotInTimeWindow"),
        ):
            with self.subTest(err_ind=type(err_ind).__name__):
                async def fail_get(*_args, err=err_ind):
                    return err, 0, 0, []

                with mock.patch.object(snmp_collector, "get_cmd", side_effect=fail_get) as mocked_get, \
                        mock.patch.object(pinger, "ping", return_value=True) as mocked_ping:
                    self.assertIsNone(await collector._get("192.0.2.60", OID_SYS_NAME))
                    verdict, why = await diagnose_silence(
                        collector, "192.0.2.60", "1.3.6.1.4.1.9.9.999"
                    )
                    self.assertEqual(verdict, SILENCE_USM)
                    self.assertIn(expected, why)
                    # No redundant OID_SYS_DESCR probe or ping needed
                    self.assertEqual(mocked_get.call_count, 1)
                    mocked_ping.assert_not_called()

        # Walk also records real errind and clears on successful walk
        async def fail_walk(*_args, **_kwargs):
            yield errind.wrongDigest, 0, 0, []

        with mock.patch.object(snmp_collector, "walk_cmd", side_effect=fail_walk):
            rows = [r async for r in collector._walk("192.0.2.60", OID_SYS_NAME)]
        self.assertEqual(rows, [])
        verdict, why = await diagnose_silence(collector, "192.0.2.60", "1.3.6.1.4.1.9.9.999")
        self.assertEqual(verdict, SILENCE_USM)
        self.assertIn("WrongDigest", why)

        # Successful response clears recorded USM error
        async def ok_get(*_args):
            return None, 0, 0, [(OID_SYS_DESCR, "RouterOS")]

        with mock.patch.object(snmp_collector, "get_cmd", side_effect=ok_get):
            val = await collector._get("192.0.2.60", OID_SYS_DESCR)
        self.assertEqual(val, "RouterOS")
        self.assertEqual(collector.last_error("192.0.2.60"), "")

    async def test_collector_new_without_init_safe(self):
        bare = SnmpCollector.__new__(SnmpCollector)
        self.assertIsNone(bare.host_profile("192.0.2.70"))
        self.assertEqual(bare.host_error("192.0.2.70"), "")
        self.assertEqual(bare.last_error("192.0.2.70"), "")
        bare.close()


class SnmpV3IntegrationTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        saved_snmp = {
            **diag._SNMP,
            "per_host": dict(diag._SNMP["per_host"]),
        }
        self.addCleanup(self._restore_diag_snmp, saved_snmp)

    @staticmethod
    def _restore_diag_snmp(saved_snmp):
        diag._SNMP.clear()
        diag._SNMP.update(saved_snmp)

    def _write_0600_keys(self, folder: Path, prefix: str = "k") -> tuple[Path, Path]:
        auth = folder / f"{prefix}_auth"
        priv = folder / f"{prefix}_priv"
        auth.write_text("auth-secret-0123\n", encoding="utf-8")
        priv.write_text("priv-secret-4567\n", encoding="utf-8")
        os.chmod(auth, 0o600)
        os.chmod(priv, 0o600)
        return auth, priv

    def test_poller_get_collector_passes_default_snmp_and_merged_per_host(self):
        global_v3 = _v3_host("global-auth-111", "global-priv-111", username="globuser")
        router_v3 = _v3_host("router-auth-222", "router-priv-222", username="rtruser")
        sw_v2 = HostSnmp(
            community="sw-comm",
            timeout=3,
            retries=1,
            retries_on_break=1,
            host_budget_seconds=60,
            explicit=frozenset({"version", "community"}),
            version="2c",
        )
        cfg = Config()
        cfg.snmp = SnmpConfig(community="public", version="3", timeout=5)
        cfg.switches = ["192.0.2.10"]
        cfg.routers = ["198.51.100.1", "192.0.2.10"]
        cfg.switch_snmp = {"192.0.2.10": sw_v2}
        cfg.router_snmp = {"198.51.100.1": router_v3, "192.0.2.10": router_v3}
        cfg._global_host_snmp_cache = (cfg._snmp_snapshot(), global_v3)

        fake_rt = SimpleNamespace(_collector=None, config=cfg)
        with mock.patch.object(poller, "rt", fake_rt):
            collector = poller.get_collector()
        self.addCleanup(collector.close)

        self.assertIs(collector.default_snmp, global_v3)
        self.assertIs(collector.host_profile("198.51.100.1"), router_v3)
        self.assertIs(collector.host_profile("192.0.2.10"), sw_v2)
        self.assertIs(collector.host_profile("203.0.113.5"), global_v3)

    async def test_restore_readings_keeps_db_history_for_fail_closed_switch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bad_auth = root / "bad_auth"
            priv = root / "priv"
            bad_auth.write_text("auth-secret-0123", encoding="utf-8")
            priv.write_text("priv-secret-4567", encoding="utf-8")
            os.chmod(bad_auth, 0o644)
            os.chmod(priv, 0o600)

            cfg_file = root / "config.yaml"
            cfg_file.write_text(
                f"db_path: {root / 'moonlan.db'}\n"
                "switches:\n"
                "  - ip: 192.0.2.40\n"
                "    version: '3'\n"
                "    username: ops\n"
                f"    auth_key_file: {bad_auth}\n"
                f"    priv_key_file: {priv}\n",
                encoding="utf-8",
            )
            cfg = load_config(cfg_file)
            self.assertEqual(cfg.switches, ["192.0.2.40"])
            self.assertTrue(cfg.host_snmp("192.0.2.40").error)

            db = Database(root / "moonlan.db")
            self.addCleanup(db.close)
            saved = SwitchData(ip="192.0.2.40", reachable=True, sys_name="sw-40")
            saved.polled_at = time.time() - 60
            db.save_switch_reading(
                "192.0.2.40",
                saved.polled_at,
                READING_FORMAT,
                "saved",
                json.dumps(saved.to_dict()),
            )
            fake_rt = SimpleNamespace(
                config=cfg,
                db=db,
                switch_data={},
                readings_from_database=set(),
            )
            with (
                mock.patch.object(poller, "rt", fake_rt),
                mock.patch.object(derived, "rt", fake_rt),
                mock.patch.object(poller, "_build_map", return_value=None) as build_mock,
            ):
                await poller.restore_readings()
            build_mock.assert_awaited_once()
            self.assertIn("192.0.2.40", db.switch_readings())
            self.assertIn("192.0.2.40", fake_rt.switch_data)
            self.assertEqual(fake_rt.switch_data["192.0.2.40"].map_state, STATE_RESTORED)

    def test_startup_log_config_v3_warning_and_v2c_unchanged_and_routers(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            auth, priv = self._write_0600_keys(root)

            v2c_cfg_file = root / "v2c.yaml"
            v2c_cfg_file.write_text(
                f"db_path: {root / 'v2c.db'}\n"
                "switches:\n"
                "  - 192.0.2.10\n",
                encoding="utf-8",
            )
            v2c_cfg = load_config(v2c_cfg_file)
            v2c_db = Database(root / "v2c.db")
            self.addCleanup(v2c_db.close)
            fake_v2c_rt = SimpleNamespace(
                config=v2c_cfg, db=v2c_db, public_url="", vendors=None, tools={},
            )
            with (
                mock.patch.object(startup, "rt", fake_v2c_rt),
                mock.patch.object(startup.passkeys, "log_state"),
                mock.patch.object(startup.oui, "log_state"),
                mock.patch.object(startup, "_log_settings"),
                mock.patch.object(startup, "_log_public_url"),
                mock.patch.object(startup.snmp_collector, "has_cryptography", return_value=False),
                self.assertLogs("moonlan", "INFO") as v2_logs,
            ):
                startup.log_config()
            self.assertNotIn("SNMPv3", "\n".join(v2_logs.output))

            v3_cfg_file = root / "v3.yaml"
            v3_cfg_file.write_text(
                f"db_path: {root / 'v3.db'}\n"
                "routers:\n"
                "  - ip: 198.51.100.1\n"
                "    version: 3\n"
                "    username: secret-router-user\n"
                f"    auth_key_file: {auth}\n"
                f"    priv_key_file: {priv}\n",
                encoding="utf-8",
            )
            v3_cfg = load_config(v3_cfg_file)
            v3_db = Database(root / "v3.db")
            self.addCleanup(v3_db.close)
            fake_v3_rt = SimpleNamespace(
                config=v3_cfg, db=v3_db, public_url="", vendors=None, tools={},
            )
            with (
                mock.patch.object(startup, "rt", fake_v3_rt),
                mock.patch.object(startup.passkeys, "log_state"),
                mock.patch.object(startup.oui, "log_state"),
                mock.patch.object(startup, "_log_settings"),
                mock.patch.object(startup, "_log_public_url"),
                mock.patch.object(startup.snmp_collector, "has_cryptography", return_value=False),
                self.assertLogs("moonlan", "INFO") as v3_logs,
            ):
                startup.log_config()
            joined = "\n".join(v3_logs.output)
            self.assertIn("ERROR", joined)
            self.assertIn("cryptography", joined)
            self.assertIn("198.51.100.1", joined)
            self.assertIn("router(s)", joined)
            self.assertNotIn("secret-router-user", joined)
            self.assertNotIn("auth-secret-0123", joined)
            self.assertNotIn("priv-secret-4567", joined)

    def test_diag_mask_and_config_audit_v3_no_secret_leak(self):
        masked = diag._mask(
            "routers",
            [
                {
                    "ip": "198.51.100.1",
                    "username": "rtr-user-secret",
                    "auth_key": "raw-auth-secret",
                    "priv_key": SecretValue("raw-priv-secret"),
                    "community": "comm-secret",
                }
            ],
        )
        self.assertIn("198.51.100.1", masked)
        for leak in ("rtr-user-secret", "raw-auth-secret", "raw-priv-secret", "comm-secret"):
            self.assertNotIn(leak, masked)
        self.assertIn("***", masked)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            auth, priv = self._write_0600_keys(root)
            bad_auth = root / "bad_auth"
            bad_auth.write_text("bad-auth-secret-99", encoding="utf-8")
            os.chmod(bad_auth, 0o644)

            cfg_file = root / "config.yaml"
            cfg_file.write_text(
                f"db_path: {root / 'moonlan.db'}\n"
                "snmp:\n"
                "  community: v2c-top-secret\n"
                "switches:\n"
                "  - ip: 192.0.2.10\n"
                "    version: 3\n"
                "    username: sw-usm-user\n"
                f"    auth_key_file: {auth}\n"
                f"    priv_key_file: {priv}\n"
                "  - ip: 192.0.2.11\n"
                "    version: 3\n"
                "    username: bad-sw-user\n"
                f"    auth_key_file: {bad_auth}\n"
                f"    priv_key_file: {priv}\n"
                "routers:\n"
                "  - ip: 198.51.100.1\n"
                "    version: 3\n"
                "    username: rtr-usm-user\n"
                "    priv_protocol: AES-256\n"
                f"    auth_key_file: {auth}\n"
                f"    priv_key_file: {priv}\n",
                encoding="utf-8",
            )
            cfg = load_config(cfg_file)
            buf = io.StringIO()
            with (
                mock.patch.object(diag, "has_cryptography", return_value=False),
                mock.patch.object(diag, "_print_journal"),
                mock.patch.object(diag, "_print_node_menu"),
                mock.patch.object(diag, "_print_oui"),
                mock.patch.object(diag, "_print_https"),
                mock.patch.object(diag, "_print_sign_in"),
                mock.patch.object(diag, "_print_poll_times"),
                contextlib.redirect_stdout(buf),
            ):
                diag.run_config_audit(cfg, {})
            out = buf.getvalue()
            self.assertIn("WARNING: SNMPv3 is configured", out)
            self.assertIn("SNMP settings per switch", out)
            self.assertIn("SNMP settings per router", out)
            self.assertIn("v3 SHA-256/AES-128", out)
            self.assertIn("v3 SHA-256/AES-256", out)
            self.assertIn("fail-closed:", out)
            for secret in (
                "v2c-top-secret",
                "sw-usm-user",
                "bad-sw-user",
                "rtr-usm-user",
                "auth-secret-0123",
                "priv-secret-4567",
                "bad-auth-secret-99",
            ):
                self.assertNotIn(secret, out)

    def test_diag_configure_snmp_options_and_no_raw_key_cli_flags(self):
        diag_src = (ROOT / "moonlan" / "diag.py").read_text(encoding="utf-8")
        self.assertNotIn('"--v3-auth-key"', diag_src)
        self.assertNotIn('"--v3-priv-key"', diag_src)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            auth, priv = self._write_0600_keys(root)
            cfg_file = root / "config.yaml"
            cfg_file.write_text(
                f"db_path: {root / 'moonlan.db'}\n"
                "snmp:\n"
                "  community: cfg-comm\n"
                "  timeout: 5\n"
                "switches:\n"
                "  - ip: 192.0.2.10\n"
                "    version: 3\n"
                "    username: sw-user\n"
                f"    auth_key_file: {auth}\n"
                f"    priv_key_file: {priv}\n"
                "routers:\n"
                "  - ip: 198.51.100.1\n"
                "    version: 3\n"
                "    username: rtr-user\n"
                f"    auth_key_file: {auth}\n"
                f"    priv_key_file: {priv}\n",
                encoding="utf-8",
            )
            cfg = load_config(cfg_file)

            # --timeout preserves v3 profiles and only overrides timeout
            comm, tmo = diag.configure_snmp_options(cfg, SimpleNamespace(timeout=12))
            self.assertEqual((comm, tmo), ("cfg-comm", 12))
            self.assertEqual(diag._SNMP["default_snmp"].timeout, 12)
            self.assertEqual(diag._SNMP["per_host"]["192.0.2.10"].version, "3")
            self.assertEqual(diag._SNMP["per_host"]["192.0.2.10"].timeout, 12)
            self.assertEqual(diag._SNMP["per_host"]["198.51.100.1"].version, "3")
            self.assertEqual(diag._SNMP["per_host"]["198.51.100.1"].timeout, 12)

            # --community forces SNMPv2c
            comm, tmo = diag.configure_snmp_options(cfg, SimpleNamespace(community="diag-ro", timeout=3))
            self.assertEqual((comm, tmo), ("diag-ro", 3))
            self.assertEqual(diag._SNMP["default_snmp"].version, "2c")
            self.assertEqual(diag._SNMP["default_snmp"].community, "diag-ro")
            self.assertEqual(diag._SNMP["per_host"], {})

            # --snmp-version 3 + --v3-* builds v3 profile from key files
            comm, tmo = diag.configure_snmp_options(
                cfg,
                SimpleNamespace(
                    snmp_version="3",
                    v3_user="cli-user",
                    v3_auth_key_file=str(auth),
                    v3_priv_key_file=str(priv),
                    v3_auth_protocol="SHA-256",
                    v3_priv_protocol="AES-256",
                    timeout=9,
                ),
            )
            self.assertEqual(tmo, 9)
            prof = diag._SNMP["default_snmp"]
            self.assertEqual(prof.version, "3")
            self.assertEqual(prof.v3.username, "cli-user")
            self.assertEqual(prof.v3.priv_protocol, "AES-256")
            self.assertEqual(diag._SNMP["per_host"], {})

            # Fail-closed on weak protocol (DES/MD5) or conflicting CLI flags
            with self.assertRaises(ValueError):
                diag.configure_snmp_options(
                    cfg,
                    SimpleNamespace(
                        snmp_version="3",
                        v3_user="cli-user",
                        v3_auth_key_file=str(auth),
                        v3_priv_key_file=str(priv),
                        v3_auth_protocol="SHA-1",
                        v3_priv_protocol="DES",
                    ),
                )
            with self.assertRaises(ValueError):
                diag.configure_snmp_options(
                    cfg,
                    SimpleNamespace(
                        snmp_version="3",
                        v3_user="cli-user",
                        v3_auth_key_file=str(auth),
                        v3_priv_key_file=str(priv),
                        v3_auth_protocol="MD5",
                        v3_priv_protocol="AES-128",
                    ),
                )
            with self.assertRaises(ValueError):
                diag.configure_snmp_options(
                    cfg, SimpleNamespace(community="diag-ro", snmp_version="3")
                )
            with self.assertRaises(ValueError):
                diag.configure_snmp_options(
                    cfg, SimpleNamespace(snmp_version="2c", v3_user="cli-user")
                )

    def test_diag_v3_cli_flags_scope_only_to_target_ip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            auth, priv = self._write_0600_keys(root)
            cfg_file = root / "config.yaml"
            cfg_file.write_text(
                f"db_path: {root / 'moonlan.db'}\n"
                "snmp:\n"
                "  community: cfg-comm\n"
                "  timeout: 5\n"
                "switches:\n"
                "  - 192.0.2.10\n"
                "  - ip: 192.0.2.20\n"
                "    community: sw2-comm\n"
                "    timeout: 4\n"
                "routers:\n"
                "  - 198.51.100.1\n",
                encoding="utf-8",
            )
            cfg = load_config(cfg_file)

            comm, tmo = diag.configure_snmp_options(
                cfg,
                SimpleNamespace(
                    ip="192.0.2.10",
                    snmp_version="3",
                    v3_user="target-user",
                    v3_auth_key_file=str(auth),
                    v3_priv_key_file=str(priv),
                    v3_auth_protocol="SHA-256",
                    v3_priv_protocol="AES-128",
                    timeout=9,
                ),
            )
            self.assertEqual((comm, tmo), ("cfg-comm", 9))
            collector = diag._make_collector(comm, tmo)
            try:
                target_prof = collector.host_profile("192.0.2.10")
                other_sw = collector.host_profile("192.0.2.20")
                other_rtr = collector.host_profile("198.51.100.1")
                self.assertEqual(target_prof.version, "3")
                self.assertEqual(target_prof.v3.username, "target-user")
                self.assertEqual(target_prof.timeout, 9)
                # Other switches and routers retain their v2c profiles (timeout updated)
                self.assertEqual(other_sw.version, "2c")
                self.assertEqual(other_sw.community, "sw2-comm")
                self.assertEqual(other_sw.timeout, 9)
                self.assertEqual(other_rtr.version, "2c")
                self.assertEqual(other_rtr.community, "cfg-comm")
                self.assertEqual(other_rtr.timeout, 9)
            finally:
                collector.close()

            # --port, --fdb, and --walk also scope v3 overrides to their target IP
            for extra in (
                {"port": "192.0.2.10"},
                {"fdb": "192.0.2.10"},
                {"walk": ["192.0.2.10", "1.3.6.1.2.1.1"]},
            ):
                with self.subTest(mode=extra):
                    diag.configure_snmp_options(
                        cfg,
                        SimpleNamespace(
                            snmp_version="3",
                            v3_user="target-user",
                            v3_auth_key_file=str(auth),
                            v3_priv_key_file=str(priv),
                            **extra,
                        ),
                    )
                    self.assertEqual(
                        diag._SNMP["per_host"]["192.0.2.10"].version, "3"
                    )
                    self.assertEqual(diag._SNMP["default_snmp"].version, "2c")
                    self.assertEqual(
                        diag._SNMP["per_host"]["192.0.2.20"].community, "sw2-comm"
                    )

            # Multi-host flags keep global scope even if a positional ip is present
            diag.configure_snmp_options(
                cfg,
                SimpleNamespace(
                    ip="192.0.2.10",
                    topology=True,
                    snmp_version="3",
                    v3_user="global-user",
                    v3_auth_key_file=str(auth),
                    v3_priv_key_file=str(priv),
                ),
            )
            self.assertEqual(diag._SNMP["default_snmp"].version, "3")
            self.assertEqual(diag._SNMP["per_host"], {})

    async def test_build_map_all_silent_v2c_unchanged_and_v3_mentions_usm(self):
        v2_only = Config()
        v2_only.switches = ["192.0.2.10"]
        v3_cfg = Config()
        v3_cfg.switches = ["192.0.2.10"]
        v3_cfg.switch_snmp = {"192.0.2.10": _v3_host("auth-12345678", "priv-12345678")}

        for label, cfg, expected_substr, forbidden_substr in (
            (
                "v2c",
                v2_only,
                "SNMPv2c does not answer a wrong one at all",
                "SNMPv3",
            ),
            (
                "v3",
                v3_cfg,
                "SNMPv3 USM credentials/algorithms",
                "SNMPv2c does not answer",
            ),
        ):
            with self.subTest(mode=label):
                fake_rt = SimpleNamespace(
                    config=cfg,
                    alarm_engine=SimpleNamespace(
                        on_scan=mock.AsyncMock(),
                        on_stale_switches=mock.AsyncMock(),
                    ),
                    readings_from_database=set(),
                )
                sw = SwitchData(ip="192.0.2.10", reachable=False)
                sw.answered = False
                sw.over_budget = False
                p = map_build.MapPass(collected=[sw], arp={}, observe=False, over_budget=[])
                with mock.patch.object(map_build, "rt", fake_rt), \
                        self.assertLogs("moonlan", "ERROR") as logs:
                    await map_build.report_switches(p)
                joined = "\n".join(logs.output)
                self.assertIn(expected_substr, joined)
                self.assertNotIn(forbidden_substr, joined)

    def test_pysnmp_cfb_warning_filter_is_narrow(self):
        from moonlan.snmp_collector import install_pysnmp_warning_filter

        cfb_msg = (
            "CFB has been moved to "
            "cryptography.hazmat.decrepit.ciphers.modes.CFB "
            "and will be removed from "
            "cryptography.hazmat.primitives.ciphers.modes in 49.0.0."
        )
        categories = [UserWarning]
        try:
            from cryptography.utils import CryptographyDeprecationWarning
            categories.append(CryptographyDeprecationWarning)
        except ImportError:
            pass

        def emit_from(module_name: str, msg: str, category: type[Warning]) -> None:
            warnings.warn_explicit(
                msg,
                category,
                f"{module_name.replace('.', '/')}.py",
                1,
                module=module_name,
            )

        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            install_pysnmp_warning_filter()
            # Matching CFB warnings from pysnmp AES module are suppressed
            for cat in categories:
                emit_from("pysnmp.proto.secmod.rfc3826.priv.aes", cfb_msg, cat)
            # Unrelated warnings and CFB warnings from other modules pass through
            emit_from(
                "pysnmp.proto.secmod.rfc3826.priv.aes",
                "other warning in aes module",
                UserWarning,
            )
            emit_from("moonlan.other", cfb_msg, categories[-1])
            emit_from("moonlan.other", "generic deprecation", DeprecationWarning)

        seen = [(w.category, str(w.message)) for w in caught]
        self.assertEqual(
            seen,
            [
                (UserWarning, "other warning in aes module"),
                (categories[-1], cfb_msg),
                (DeprecationWarning, "generic deprecation"),
            ],
        )

    def test_auth_protocols_normalization_and_legacy_targets(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            auth = root / "auth.key"
            priv = root / "priv.key"
            bad = root / "bad.key"
            for path, text, mode in (
                (auth, "auth-secret-0123", 0o600),
                (priv, "priv-secret-4567", 0o600),
                (bad, "bad-secret-99999", 0o644),
            ):
                path.write_text(text, encoding="utf-8")
                os.chmod(path, mode)

            # Hyphenated and hyphenless forms normalize uniformly
            cases = [
                ("192.0.2.40", "sha-1", "aes128", "SHA-1", "AES-128"),
                ("192.0.2.41", "SHA1", "AES-256", "SHA-1", "AES-256"),
                ("192.0.2.42", "sha-384", "aes-128", "SHA-384", "AES-128"),
                ("192.0.2.43", "SHA384", "AES256", "SHA-384", "AES-256"),
                ("192.0.2.44", "sha-512", "aes-128", "SHA-512", "AES-128"),
                ("192.0.2.45", "SHA512", "AES256", "SHA-512", "AES-256"),
                ("192.0.2.46", "SHA256", "AES-128", "SHA-256", "AES-128"),
            ]
            switches_yaml = "\n".join(
                f"  - ip: {ip}\n"
                f"    version: 3\n"
                f"    username: user-{ip.rsplit('.', 1)[-1]}\n"
                f"    auth_protocol: {ap}\n"
                f"    priv_protocol: {pp}\n"
                f"    auth_key_file: {auth}\n"
                f"    priv_key_file: {priv}"
                for ip, ap, pp, _, _ in cases
            )
            cfg_file = root / "config.yaml"
            cfg_file.write_text(
                f"db_path: {root / 'm.db'}\n"
                "switches:\n"
                f"{switches_yaml}\n"
                "  - ip: 192.0.2.47\n"
                "    version: 3\n"
                "    username: bad-sha1-user\n"
                "    auth_protocol: SHA-1\n"
                "    priv_protocol: DES\n"
                f"    auth_key_file: {bad}\n"
                f"    priv_key_file: {priv}\n"
                # L3 switch listed in both switches and routers: switch_snmp wins,
                # deduplicated to one entry.
                "  - ip: 192.0.2.50\n"
                "    version: 3\n"
                "    username: l3-sw-user\n"
                "    auth_protocol: SHA-1\n"
                f"    auth_key_file: {auth}\n"
                f"    priv_key_file: {priv}\n"
                "routers:\n"
                "  - ip: 192.0.2.50\n"
                "    version: 3\n"
                "    username: l3-rtr-user\n"
                "    auth_protocol: SHA-256\n"
                f"    auth_key_file: {auth}\n"
                f"    priv_key_file: {priv}\n",
                encoding="utf-8",
            )
            cfg = load_config(cfg_file)
            for ip, _, _, exp_ap, exp_pp in cases:
                prof = cfg.host_snmp(ip)
                self.assertEqual(prof.error, "", ip)
                self.assertEqual(prof.v3.auth_protocol, exp_ap, ip)
                self.assertEqual(prof.v3.priv_protocol, exp_pp, ip)
            # Fail-closed entry excluded from legacy targets; L3 deduplicated once
            self.assertEqual(
                cfg.snmpv3_legacy_auth_targets(),
                [
                    ("192.0.2.40", "SHA-1"),
                    ("192.0.2.41", "SHA-1"),
                    ("192.0.2.50", "SHA-1"),
                ],
            )

            # Global fallback "snmp" only when no switches/routers are listed
            global_only = root / "global_only.yaml"
            global_only.write_text(
                f"db_path: {root / 'g.db'}\n"
                "snmp:\n"
                "  version: 3\n"
                "  username: global-sha1-user\n"
                "  auth_protocol: SHA1\n"
                f"  auth_key_file: {auth}\n"
                f"  priv_key_file: {priv}\n",
                encoding="utf-8",
            )
            self.assertEqual(
                load_config(global_only).snmpv3_legacy_auth_targets(),
                [("snmp", "SHA-1")],
            )

            # When hosts override global SHA-1 back to SHA-256, no legacy warning
            override_file = root / "override.yaml"
            override_file.write_text(
                f"db_path: {root / 'o.db'}\n"
                "snmp:\n"
                "  version: 3\n"
                "  username: global-sha1-user\n"
                "  auth_protocol: SHA-1\n"
                f"  auth_key_file: {auth}\n"
                f"  priv_key_file: {priv}\n"
                "switches:\n"
                "  - ip: 192.0.2.60\n"
                "    auth_protocol: SHA-256\n",
                encoding="utf-8",
            )
            self.assertEqual(
                load_config(override_file).snmpv3_legacy_auth_targets(), []
            )

            # Startup and diag --config emit WARNING without secrets/usernames
            db = Database(root / "m.db")
            self.addCleanup(db.close)
            fake_rt = SimpleNamespace(
                config=cfg, db=db, public_url="", vendors=None, tools={},
            )
            with (
                mock.patch.object(startup, "rt", fake_rt),
                mock.patch.object(startup.passkeys, "log_state"),
                mock.patch.object(startup.oui, "log_state"),
                mock.patch.object(startup, "_log_settings"),
                mock.patch.object(startup, "_log_public_url"),
                mock.patch.object(startup.snmp_collector, "has_cryptography", return_value=True),
                self.assertLogs("moonlan", "WARNING") as warn_logs,
            ):
                startup.log_config()
            log_text = "\n".join(warn_logs.output)
            legacy_lines = [
                line for line in warn_logs.output
                if "legacy auth_protocol SHA-1" in line
            ]
            self.assertEqual(len(legacy_lines), 1)
            self.assertIn("192.0.2.40", legacy_lines[0])
            self.assertIn("192.0.2.41", legacy_lines[0])
            self.assertIn("192.0.2.50", legacy_lines[0])
            self.assertNotIn("192.0.2.47", legacy_lines[0])
            self.assertNotIn("user-40", log_text)
            self.assertNotIn("auth-secret-0123", log_text)

            buf = io.StringIO()
            with (
                mock.patch.object(diag, "has_cryptography", return_value=True),
                mock.patch.object(diag, "_print_journal"),
                mock.patch.object(diag, "_print_node_menu"),
                mock.patch.object(diag, "_print_oui"),
                mock.patch.object(diag, "_print_https"),
                mock.patch.object(diag, "_print_sign_in"),
                mock.patch.object(diag, "_print_poll_times"),
                contextlib.redirect_stdout(buf),
            ):
                diag.run_config_audit(cfg, {})
            audit_out = buf.getvalue()
            self.assertIn("WARNING: SNMPv3 legacy auth_protocol SHA-1", audit_out)
            self.assertIn("v3 SHA-384/AES-128", audit_out)
            self.assertIn("v3 SHA-512/AES-256", audit_out)
            self.assertIn("v3 SHA-1/AES-128", audit_out)
            self.assertNotIn("user-40", audit_out)
            self.assertNotIn("auth-secret-0123", audit_out)

            # diag CLI stderr warning omits IP, username, and secrets
            err_buf = io.StringIO()
            with contextlib.redirect_stderr(err_buf):
                diag.configure_snmp_options(
                    load_config(override_file),
                    SimpleNamespace(
                        ip="192.0.2.99",
                        snmp_version="3",
                        v3_user="cli-legacy-user",
                        v3_auth_key_file=str(auth),
                        v3_priv_key_file=str(priv),
                        v3_auth_protocol="SHA1",
                        v3_priv_protocol="AES128",
                    ),
                )
            err_text = err_buf.getvalue()
            self.assertIn("WARNING: SNMPv3 auth_protocol SHA-1", err_text)
            self.assertNotIn("192.0.2.99", err_text)
            self.assertNotIn("cli-legacy-user", err_text)
            self.assertNotIn("auth-secret-0123", err_text)

    async def test_auth_protocol_oids_and_engine_isolation(self):
        h_sha1 = _v3_host("auth-same-123456", "priv-same-123456", username="same", auth_protocol="SHA-1")
        h_sha256 = _v3_host("auth-same-123456", "priv-same-123456", username="same", auth_protocol="SHA-256")
        h_sha384 = _v3_host("auth-same-123456", "priv-same-123456", username="same", auth_protocol="SHA-384")
        h_sha512 = _v3_host("auth-same-123456", "priv-same-123456", username="same", auth_protocol="SHA-512")
        collector = SnmpCollector(
            "public",
            per_host={
                "192.0.2.71": h_sha1,
                "192.0.2.72": h_sha256,
                "192.0.2.73": h_sha384,
                "192.0.2.74": h_sha512,
            },
        )
        self.addCleanup(collector.close)
        seen: dict[str, tuple[object, object]] = {}

        async def fake_get_cmd(engine, auth_data, target, ctx, var_bind):
            seen[target.transport_address[0]] = (engine, auth_data)
            return None, 0, 0, [(OID_SYS_NAME, "ok")]

        with mock.patch.object(snmp_collector, "get_cmd", side_effect=fake_get_cmd):
            for ip in ("192.0.2.71", "192.0.2.72", "192.0.2.73", "192.0.2.74"):
                await collector._get(ip, OID_SYS_NAME)

        engines = [seen[ip][0] for ip in sorted(seen)]
        self.assertEqual(len({id(e) for e in engines}), 4)
        self.assertEqual(seen["192.0.2.71"][1].authProtocol, snmp_collector.usmHMACSHAAuthProtocol)
        self.assertEqual(seen["192.0.2.72"][1].authProtocol, snmp_collector.usmHMAC192SHA256AuthProtocol)
        self.assertEqual(seen["192.0.2.73"][1].authProtocol, snmp_collector.usmHMAC256SHA384AuthProtocol)
        self.assertEqual(seen["192.0.2.74"][1].authProtocol, snmp_collector.usmHMAC384SHA512AuthProtocol)


if __name__ == "__main__":
    unittest.main()
