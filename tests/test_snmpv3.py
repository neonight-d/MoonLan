"""SNMPv3 secret loading and configuration tests (v0.8.21)."""

from __future__ import annotations

import ast
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from moonlan.config import (
    SECRET_KEYS,
    Config,
    HostSnmp,
    SnmpConfig,
    load_config,
    parse_routers,
    parse_switches,
)
from moonlan.secrets import (
    MAX_SECRET_BYTES,
    SecretConfigError,
    SecretValue,
    load_secret_ref,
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
            for ip in ("192.0.2.30", "192.0.2.31", "192.0.2.32", "192.0.2.33"):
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


if __name__ == "__main__":
    unittest.main()
