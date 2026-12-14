"""SNMPv3 secret loading and configuration tests (v0.8.21)."""

from __future__ import annotations

import ast
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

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


if __name__ == "__main__":
    unittest.main()
