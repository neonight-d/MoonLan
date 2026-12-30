"""Unit tests for Stage 4 update check & anonymous installation counter."""

from __future__ import annotations

import asyncio
import contextlib
import io
import json
import logging
import ssl
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import service_fixture  # noqa: F401  (sets MOONLAN_CONFIG & MOONLAN_UPDATE_CHECK=0)
from asgi_client import call
from web_source import NODE, run_page

from moonlan import __version__, diag, housekeeping, security_audit, server, updates
from moonlan.config import Config, ConfigReport
from moonlan.db import Database


class _FakeResponse:
    def __init__(self, body: bytes, status: int = 200):
        self._body = body
        self.status = status

    def read(self, n: int = -1) -> bytes:
        return self._body if n < 0 else self._body[:n]

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False


class _RecordingOpener:
    def __init__(self, response=None, error: Exception | None = None):
        self.response = response
        self.error = error
        self.calls: list[tuple[urllib.request.Request, float]] = []

    def open(self, req: urllib.request.Request, timeout: float = 0):
        self.calls.append((req, timeout))
        if self.error is not None:
            raise self.error
        return self.response


class SemverAndUrlTest(unittest.TestCase):
    def test_parse_and_compare_semver(self):
        self.assertEqual(updates.parse_semver("0.9.0"), (0, 9, 0))
        self.assertEqual(updates.parse_semver("0.10.0"), (0, 10, 0))
        self.assertTrue(updates.is_newer("0.10.0", "0.9.0"))
        self.assertTrue(updates.is_newer("1.0.0", "0.9.9"))
        self.assertFalse(updates.is_newer("0.9.0", "0.9.0"))
        self.assertFalse(updates.is_newer("0.8.22", "0.9.0"))

        for bad in (
            None, "", 123, "v0.10.0", "0.10", "0.10.0-rc1",
            "0.10.0+build1", "0.10.0\n", "../evil", "1.2.3/foo",
        ):
            self.assertIsNone(updates.parse_semver(bad), repr(bad))
            self.assertFalse(updates.is_newer(bad, "0.9.0"), repr(bad))
            self.assertIsNone(updates.release_url(bad), repr(bad))

    def test_release_url_built_locally(self):
        self.assertEqual(
            updates.release_url("0.10.0"),
            "https://github.com/neonight-d/MoonLan/releases/tag/v0.10.0",
        )


class EffectiveStatusTest(unittest.TestCase):
    def test_priority_and_opt_outs(self):
        self.assertEqual(
            updates.effective_status(True, demo=False, environ={}), (True, None)
        )
        self.assertEqual(
            updates.effective_status(True, demo=True, environ={}),
            (False, "demo"),
        )
        self.assertEqual(
            updates.effective_status(False, demo=False, environ={}),
            (False, "config"),
        )
        self.assertEqual(
            updates.effective_status(True, environ={"DO_NOT_TRACK": "1"}),
            (False, "do_not_track"),
        )
        self.assertEqual(
            updates.effective_status(True, environ={"MOONLAN_UPDATE_CHECK": "0"}),
            (False, "env"),
        )
        self.assertEqual(
            updates.effective_status(
                True, environ={"DO_NOT_TRACK": "1", "MOONLAN_UPDATE_CHECK": "1"}
            ),
            (False, "do_not_track"),
        )


class PingUpdatesTest(unittest.TestCase):
    def test_valid_post_payload_headers_and_response(self):
        opener = _RecordingOpener(_FakeResponse(b'{"latest": "0.10.0"}', 200))
        got = updates.ping_updates(
            "11111111-2222-4333-8444-555555555555",
            "0.9.0",
            "docker",
            opener=opener,
        )
        self.assertEqual(got, "0.10.0")
        self.assertEqual(len(opener.calls), 1)
        req, timeout = opener.calls[0]
        self.assertEqual(req.full_url, updates.UPDATE_PING_URL)
        self.assertEqual(req.get_method(), "POST")
        self.assertEqual(timeout, updates.TIMEOUT_SECONDS)
        self.assertEqual(req.get_header("User-agent"), "MoonLan/0.9.0")
        body = json.loads(req.data.decode("utf-8"))
        self.assertEqual(
            body,
            {
                "id": "11111111-2222-4333-8444-555555555555",
                "version": "0.9.0",
                "deployment": "docker",
            },
        )

    def test_non_https_and_redirect_and_bad_responses_fail_silently(self):
        opener = _RecordingOpener(_FakeResponse(b'{"latest": "0.10.0"}', 200))
        with self.assertLogs("moonlan.updates", level=logging.DEBUG):
            self.assertIsNone(
                updates.ping_updates(
                    "id", "0.9.0", "source",
                    url="http://example.invalid/ping", opener=opener,
                )
            )
            self.assertIsNone(
                updates.ping_updates(
                    "id", "0.9.0", "source",
                    url="file:///etc/passwd", opener=opener,
                )
            )
        self.assertEqual(opener.calls, [])

        # Redirect handler blocks 3xx
        handler = updates._NoRedirectHandler()
        req = urllib.request.Request(updates.UPDATE_PING_URL, method="POST")
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            handler.redirect_request(
                req, None, 302, "Found", {}, "https://evil.example/x"
            )
        self.assertEqual(ctx.exception.code, 302)

        # Oversize, non-200, malformed JSON, non-dict, invalid SemVer, network errors
        bad_cases = [
            _RecordingOpener(_FakeResponse(b"x" * (updates.MAX_RESPONSE_BYTES + 1))),
            _RecordingOpener(_FakeResponse(b'{"latest": "0.10.0"}', status=500)),
            _RecordingOpener(_FakeResponse(b"not json")),
            _RecordingOpener(_FakeResponse(b'["0.10.0"]')),
            _RecordingOpener(_FakeResponse(b'{"latest": "v0.10.0"}')),
            _RecordingOpener(error=urllib.error.URLError("dns failed")),
            _RecordingOpener(error=ssl.SSLError("tls failed")),
            _RecordingOpener(error=TimeoutError("timed out")),
        ]
        for bad_opener in bad_cases:
            with self.assertLogs("moonlan.updates", level=logging.DEBUG):
                self.assertIsNone(
                    updates.ping_updates(
                        "id", "0.9.0", "source", opener=bad_opener
                    )
                )

    def test_default_opener_has_only_https_handlers(self):
        opener = updates._build_https_opener()
        handler_types = {type(h) for h in opener.handlers}
        self.assertIn(urllib.request.HTTPSHandler, handler_types)
        self.assertIn(urllib.request.HTTPErrorProcessor, handler_types)
        self.assertIn(urllib.request.HTTPDefaultErrorHandler, handler_types)
        self.assertIn(updates._NoRedirectHandler, handler_types)
        for forbidden in (
            urllib.request.FileHandler,
            urllib.request.FTPHandler,
            urllib.request.HTTPHandler,
            urllib.request.ProxyHandler,
        ):
            self.assertNotIn(forbidden, handler_types)


class MetaDbAndCheckTest(unittest.TestCase):
    def test_meta_table_persists_read_first_and_migrates_idempotently(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.db"
            db = Database(path)
            # Empty on fresh DB creation (lazy install_id)
            self.assertIsNone(db.get_meta("install_id"))
            calls = []

            def factory():
                calls.append(1)
                return "uuid-1"

            self.assertEqual(db.get_or_create_meta("install_id", factory), "uuid-1")
            self.assertEqual(db.get_or_create_meta("install_id", factory), "uuid-1")
            self.assertEqual(len(calls), 1)
            db.close()

            # Reopen and verify idempotent migration & persistence
            db2 = Database(path)
            self.assertEqual(db2.get_meta("install_id"), "uuid-1")
            db2._migrate()
            self.assertEqual(db2.get_meta("install_id"), "uuid-1")
            db2.close()

    def test_check_for_updates_respects_opt_outs_and_preserves_state(self):
        mem = Database(":memory:")
        orig_db = server.rt.db
        orig_state = server.rt.update_state
        orig_demo = server.rt.config.demo
        orig_enabled = server.rt.config.updates.enabled
        server.rt.db = mem
        server.rt.update_state = updates.UpdateState()
        try:
            with (
                mock.patch.object(updates, "ping_updates") as spy_ping,
                mock.patch.dict("os.environ", {"MOONLAN_UPDATE_CHECK": "0"}),
            ):
                asyncio.run(housekeeping.check_for_updates())
                spy_ping.assert_not_called()
                self.assertIsNone(mem.get_meta("install_id"))

            with (
                mock.patch.object(updates, "ping_updates") as spy_ping,
                mock.patch.dict("os.environ", {"DO_NOT_TRACK": "1"}),
            ):
                asyncio.run(housekeeping.check_for_updates())
                spy_ping.assert_not_called()
                self.assertIsNone(mem.get_meta("install_id"))

            server.rt.config.demo = True
            with (
                mock.patch.object(updates, "ping_updates") as spy_ping,
                mock.patch.dict("os.environ", {}, clear=False),
            ):
                asyncio.run(housekeeping.check_for_updates())
                spy_ping.assert_not_called()
                self.assertIsNone(mem.get_meta("install_id"))
            server.rt.config.demo = False

            # Enabled run saves state; later failure does not wipe it
            env = {"MOONLAN_UPDATE_CHECK": "1", "DO_NOT_TRACK": "0"}
            with (
                mock.patch.dict("os.environ", env),
                mock.patch.object(updates, "ping_updates", return_value="9.9.9"),
            ):
                asyncio.run(housekeeping.check_for_updates())
            saved = server.rt.update_state
            self.assertEqual(saved.latest, "9.9.9")
            self.assertIsNotNone(saved.checked_at)
            install_id = mem.get_meta("install_id")
            self.assertTrue(install_id)

            with (
                mock.patch.dict("os.environ", env),
                mock.patch.object(updates, "ping_updates", return_value=None),
            ):
                asyncio.run(housekeeping.check_for_updates())
            self.assertIs(server.rt.update_state, saved)
        finally:
            server.rt.db = orig_db
            server.rt.update_state = orig_state
            server.rt.config.demo = orig_demo
            server.rt.config.updates.enabled = orig_enabled
            mem.close()


class ApiAuditAndDiagTest(unittest.TestCase):
    def test_zero_leak_in_about_security_and_diag(self):
        secret_id = "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"
        mem = Database(":memory:")
        mem.get_or_create_meta("install_id", lambda: secret_id)
        orig_db = server.rt.db
        orig_state = server.rt.update_state
        server.rt.db = mem
        server.rt.update_state = updates.UpdateState(
            latest="99.0.0", checked_at=time.time()
        )
        try:
            with mock.patch.dict(
                "os.environ", {"MOONLAN_UPDATE_CHECK": "1", "DO_NOT_TRACK": "0"}
            ):
                about_res = call(server.app, "GET", "/api/about")
                sec_res = call(server.app, "GET", "/api/security")
            self.assertEqual(about_res.status, 200)
            self.assertEqual(sec_res.status, 200)
            self.assertNotIn(secret_id, about_res.body.decode("utf-8"))
            self.assertNotIn(secret_id, sec_res.body.decode("utf-8"))

            upd = about_res.json()["updates"]
            self.assertNotIn("install_id", upd)
            self.assertTrue(upd["enabled"])
            self.assertTrue(upd["update_available"])
            self.assertEqual(
                upd["release_url"],
                "https://github.com/neonight-d/MoonLan/releases/tag/v99.0.0",
            )

            sec_by_id = {c["id"]: c for c in sec_res.json()["checks"]}
            self.assertEqual(sec_by_id["update_check"]["status"], "warning")
            self.assertEqual(sec_by_id["update_check"]["code"], "update_available")

            # diag --config prints updates.enabled without install_id
            buf = io.StringIO()
            cfg = Config()
            with (
                mock.patch.dict(
                    "os.environ", {"DO_NOT_TRACK": "1"}, clear=False
                ),
                contextlib.redirect_stdout(buf),
            ):
                diag._print_updates(cfg)
            out = buf.getvalue()
            self.assertIn("updates.enabled        = true", out)
            self.assertIn("DO_NOT_TRACK=1", out)
            self.assertNotIn(secret_id, out)
        finally:
            server.rt.db = orig_db
            server.rt.update_state = orig_state
            mem.close()

    def test_security_audit_ok_states(self):
        cfg = Config()
        cfg.report = ConfigReport(
            path="config.yaml", exists=True, values=[], unknown=[]
        )
        snap = security_audit.AccountsSnapshot(False, 0, 0, 0, 0)
        res_on = security_audit.evaluate_security(
            cfg,
            accounts=snap,
            update_status={
                "enabled": True,
                "disabled_reason": None,
                "update_available": False,
                "latest": __version__,
                "release_url": None,
                "checked_at": 1.0,
            },
        )
        c_on = {c["id"]: c for c in res_on["checks"]}["update_check"]
        self.assertEqual(c_on["status"], "ok")
        self.assertEqual(c_on["code"], "update_check_on")

        res_off = security_audit.evaluate_security(
            cfg,
            accounts=snap,
            update_status={
                "enabled": False,
                "disabled_reason": "do_not_track",
                "update_available": False,
                "latest": None,
                "release_url": None,
                "checked_at": None,
            },
        )
        c_off = {c["id"]: c for c in res_off["checks"]}["update_check"]
        self.assertEqual(c_off["status"], "ok")
        self.assertEqual(c_off["code"], "update_check_off")
        self.assertEqual(c_off["params"]["reason"], "do_not_track")


ABOUT_SCRIPT = r"""
const baseAbout = {
  version: "0.9.0",
  build: "abc1234",
  copyright: "2026 neonight-d",
  components: [],
  ieee: { loaded: true, date: 1700000000, command: "python -m moonlan.oui update" },
};
let captured = [];
const mk = (tag, attrs, ...children) => ({
  tag,
  attrs: attrs || {},
  children: children.flat().filter((c) => c != null && c !== false),
});
const oldH = h;
h = (tag, attrs, ...children) => mk(tag, attrs, ...children);
els.aboutBody = { replaceChildren(...nodes) { captured = nodes; } };
const textOf = (node) => {
  if (node == null) return "";
  if (typeof node === "string") return node;
  return (node.attrs && node.attrs.text ? node.attrs.text : "")
    + (node.children || []).map(textOf).join("");
};
const linksOf = (node, out = []) => {
  if (!node || typeof node !== "object") return out;
  if (node.tag === "a" && node.attrs && node.attrs.href) out.push(node.attrs.href);
  for (const ch of node.children || []) linksOf(ch, out);
  return out;
};
const runCase = (l, upd) => {
  lang = l;
  aboutData = { ...baseAbout, updates: upd };
  renderAbout();
  return {
    text: captured.map(textOf).join(" | "),
    links: captured.flatMap((n) => linksOf(n)),
  };
};
__done({
  notCheckedRu: runCase(
    "ru", { enabled: true, checked_at: null, update_available: false }
  ),
  notCheckedEn: runCase(
    "en", { enabled: true, checked_at: null, update_available: false }
  ),
  upToDateRu: runCase(
    "ru", { enabled: true, checked_at: 1700000000, update_available: false }
  ),
  upToDateEn: runCase(
    "en", { enabled: true, checked_at: 1700000000, update_available: false }
  ),
  disabledRu: runCase(
    "ru", {
      enabled: false,
      disabled_reason: "do_not_track",
      update_available: false,
    }
  ),
  availGood: runCase("en", {
    enabled: true, checked_at: 1700000000, update_available: true, latest: "0.10.0",
    release_url: "https://github.com/neonight-d/MoonLan/releases/tag/v0.10.0",
  }),
  availEvil: runCase("en", {
    enabled: true, checked_at: 1700000000, update_available: true, latest: "0.10.0",
    release_url: "https://evil.example/payload",
  }),
});
"""


@unittest.skipUnless(NODE, "needs node to run the page's JavaScript")
class AboutUpdatesUiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = run_page(ABOUT_SCRIPT, {})

    def test_honest_states_and_release_link_guard(self):
        self.assertIn("Ещё не проверялось", self.out["notCheckedRu"]["text"])
        self.assertNotIn("Актуальная версия", self.out["notCheckedRu"]["text"])
        self.assertIn("Not checked yet", self.out["notCheckedEn"]["text"])
        self.assertNotIn("Up to date", self.out["notCheckedEn"]["text"])
        self.assertIn("Актуальная версия", self.out["upToDateRu"]["text"])
        self.assertIn("Up to date", self.out["upToDateEn"]["text"])
        self.assertIn("Отключено (DO_NOT_TRACK=1)", self.out["disabledRu"]["text"])
        self.assertIn("v0.10.0 available", self.out["availGood"]["text"])
        self.assertIn(
            "https://github.com/neonight-d/MoonLan/releases/tag/v0.10.0",
            self.out["availGood"]["links"],
        )
        self.assertNotIn("https://evil.example/payload", self.out["availEvil"]["links"])


if __name__ == "__main__":
    unittest.main()
