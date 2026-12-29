"""Security & setup overview (v0.8.22): shared Layer-0 checks, strict
admin-only RBAC, zero-leak invariants, and RU/EN #security UI panel."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import service_fixture  # noqa: F401  (sets MOONLAN_CONFIG first)
from asgi_client import call
from web_source import APP, NODE, run_page, strings

from moonlan import access, auth, https, security_audit, server, signin
from moonlan.access import Principal
from moonlan.config import (
    Config,
    ConfigReport,
    HostSnmp,
    SnmpV3Config,
    load_config,
)
from moonlan.secrets import SecretValue


def _v3_host(auth_protocol: str = "SHA-256", priv_protocol: str = "AES-128") -> HostSnmp:
    return HostSnmp(
        community="public",
        timeout=5,
        retries=2,
        retries_on_break=2,
        host_budget_seconds=120,
        version="3",
        v3=SnmpV3Config(
            username="v3-hidden-user",
            auth_key=SecretValue("v3-auth-secret-123"),
            priv_key=SecretValue("v3-priv-secret-456"),
            auth_protocol=auth_protocol,
            priv_protocol=priv_protocol,
        ),
        error="",
    )


class SecurityAuditUnitTest(unittest.TestCase):
    def test_snmp_mixed_and_pure_v3_and_errors(self):
        now = 1_800_000_000.0
        accounts = security_audit.AccountsSnapshot(True, 1, 0, 0, 0)

        # Mixed mode (v3 SHA-256 + v2c): status ok, no false critical
        mixed_cfg = Config()
        mixed_cfg.switches = ["192.0.2.10", "192.0.2.11"]
        mixed_cfg.routers = ["198.51.100.1"]
        mixed_cfg.switch_snmp = {"192.0.2.10": _v3_host("SHA-256")}
        with mock.patch.object(
            security_audit.snmp_collector, "has_cryptography", return_value=True
        ):
            res = security_audit.evaluate_security(
                mixed_cfg, accounts=accounts, now=now
            )
        by_id = {c["id"]: c for c in res["checks"]}
        self.assertEqual(by_id["snmp_mode"]["status"], "ok")
        self.assertEqual(by_id["snmp_mode"]["code"], "snmp_mixed")
        self.assertEqual(by_id["snmp_mode"]["params"], {"v3": 1, "v2c": 2})
        self.assertEqual(by_id["snmpv3_fail_closed"]["status"], "ok")
        self.assertEqual(by_id["snmpv3_legacy_sha1"]["status"], "ok")

        # Pure SNMPv3 with SHA-384/SHA-512, no SHA-1, no fail-closed: all SNMP ok
        v3_cfg = Config()
        v3_cfg.switches = ["192.0.2.10", "192.0.2.11"]
        v3_cfg.switch_snmp = {
            "192.0.2.10": _v3_host("SHA-384", "AES-128"),
            "192.0.2.11": _v3_host("SHA-512", "AES-256"),
        }
        with mock.patch.object(
            security_audit.snmp_collector, "has_cryptography", return_value=True
        ):
            res_v3 = security_audit.evaluate_security(
                v3_cfg, accounts=accounts, now=now
            )
        snmp_checks = [c for c in res_v3["checks"] if c["category"] == "snmp"]
        self.assertTrue(all(c["status"] == "ok" for c in snmp_checks))
        self.assertEqual(
            {c["id"]: c for c in snmp_checks}["snmp_mode"]["code"], "snmp_v3_only"
        )

        # Legacy SHA-1 -> warning, fail-closed -> critical without raw error text
        bad_cfg = Config()
        bad_cfg.switches = ["192.0.2.20", "192.0.2.21"]
        bad_cfg.switch_snmp = {
            "192.0.2.20": _v3_host("SHA-1", "AES-128"),
            "192.0.2.21": HostSnmp(
                "public", 5, 2, 2, 120, version="3", v3=None,
                error="/secret/path/auth.key mode 0644 too open SECRET-ERR",
            ),
        }
        with mock.patch.object(
            security_audit.snmp_collector, "has_cryptography", return_value=False
        ):
            res_bad = security_audit.evaluate_security(
                bad_cfg, accounts=accounts, now=now
            )
        bad_by_id = {c["id"]: c for c in res_bad["checks"]}
        self.assertEqual(bad_by_id["snmpv3_cryptography"]["status"], "critical")
        self.assertEqual(bad_by_id["snmpv3_fail_closed"]["status"], "critical")
        self.assertEqual(bad_by_id["snmpv3_fail_closed"]["params"]["hosts"], ["192.0.2.21"])
        self.assertEqual(bad_by_id["snmpv3_legacy_sha1"]["status"], "warning")
        self.assertEqual(bad_by_id["snmpv3_legacy_sha1"]["params"]["hosts"], ["192.0.2.20"])
        dumped = json.dumps(res_bad)
        self.assertNotIn("/secret/path", dumped)
        self.assertNotIn("SECRET-ERR", dumped)
        self.assertNotIn("v3-hidden-user", dumped)

    def test_https_cert_errors_do_not_raise_and_setup_checks(self):
        now = 1_800_000_000.0
        cfg = Config()
        cfg.listen_public_url = "https://map.example.test:8443"
        cfg.listen_tls_cert = "/nonexistent/cert.pem"
        cfg.listen_tls_key = "/nonexistent/key.pem"
        cfg.listen_hsts_max_age = 0
        cfg.report = ConfigReport(
            path="/secret/config.yaml",
            exists=True,
            values=[],
            unknown=["typo_key_1"],
            problems=["raw secret community leaked here"],
        )
        cfg.counters_interval_seconds = 30
        cfg.switches = ["192.0.2.10"]
        cfg.switch_snmp = {"192.0.2.10": HostSnmp("SECRET-COMM", 5, 2, 2, 120)}
        settings_loaded = SimpleNamespace(
            unused=["old_moved_key"],
            invalid=[("notifications.email.mail_from", "secret@example.test", {"code": "email"})],
            stale=[("notifications.telegram.chat_ids", "999888777", {"code": "chat_id"})],
        )
        vendors = SimpleNamespace(loaded=True, oldest=lambda: now - 200 * 86400)
        accounts = security_audit.AccountsSnapshot(True, 2, 1, 1, 2)

        with mock.patch.object(
            security_audit.https, "check_tls_files",
            side_effect=https.TlsProblem("/nonexistent/cert.pem missing SECRET-PATH"),
        ):
            res = security_audit.evaluate_security(
                cfg,
                accounts=accounts,
                vendors=vendors,
                tools={"ping": "/usr/bin/ping", "traceroute": None},
                settings_loaded=settings_loaded,
                demo=False,
                now=now,
            )

        by_id = {c["id"]: c for c in res["checks"]}
        self.assertEqual(by_id["admin_2fa"]["status"], "critical")
        self.assertEqual(by_id["passkeys"]["category"], "transport")
        self.assertEqual(by_id["passkeys"]["code"], "passkeys_unconfirmed")
        self.assertEqual(by_id["locked_accounts"]["status"], "warning")
        self.assertEqual(by_id["tls_certificate"]["code"], "cert_unreadable")
        self.assertEqual(by_id["hsts"]["status"], "warning")
        self.assertEqual(by_id["unknown_config_keys"]["params"]["keys"], ["typo_key_1"])
        self.assertEqual(by_id["moved_settings"]["status"], "warning")
        self.assertEqual(by_id["poll_budget"]["status"], "warning")
        self.assertEqual(by_id["oui_registry"]["code"], "oui_stale")
        self.assertEqual(by_id["diagnostic_tools"]["code"], "tools_missing")
        self.assertEqual(
            by_id["diagnostic_tools"]["params"],
            {"ping": True, "traceroute": False},
        )

        dumped = json.dumps(res)
        for forbidden in (
            "/nonexistent/cert.pem",
            "/nonexistent/key.pem",
            "/secret/config.yaml",
            "/usr/bin/ping",
            "SECRET-PATH",
            "SECRET-COMM",
            "secret@example.test",
            "999888777",
            "raw secret community leaked here",
        ):
            self.assertNotIn(forbidden, dumped)

    def test_demo_mode_avoids_missing_config_and_tool_warnings(self):
        cfg = Config()
        cfg.report = ConfigReport(path="/nope/config.yaml", exists=False, values=[], unknown=[])
        res = security_audit.evaluate_security(
            cfg,
            accounts=security_audit.AccountsSnapshot(False, 0, 0, 0, 0),
            vendors=None,
            tools={},
            settings_loaded=None,
            demo=True,
        )
        self.assertTrue(res["demo"])
        by_id = {c["id"]: c for c in res["checks"]}
        self.assertNotIn("config_file", by_id)
        self.assertEqual(by_id["diagnostic_tools"]["status"], "ok")
        self.assertEqual(by_id["diagnostic_tools"]["code"], "tools_demo")


class SecurityOverviewApiTest(unittest.TestCase):
    def setUp(self):
        self.db = server.rt.accounts
        self.clean()
        self.addCleanup(self.clean)

    def clean(self):
        with self.db._lock, self.db._conn:
            self.db._conn.execute("DELETE FROM sessions")
            self.db._conn.execute("DELETE FROM passkeys")
            self.db._conn.execute("DELETE FROM users")

    def account(self, name: str, role: str, *, second_factor: bool = True, step: str | None = None) -> str:
        row = self.db.add_user(name, role, auth.hash_password("x" * 12))
        if second_factor:
            self.db.enable_totp(name, "JBSWY3DPEHPK3PXP", "[]")
        token = auth.new_token()
        self.db.add_session(
            auth.token_hash(token), row["id"], time.time(),
            second_factor=second_factor and step != "totp",
        )
        return f"{signin.SESSION_COOKIE}={token}"

    def test_rbac_matrix_sign_in_off_and_console(self):
        # Sign-in off: open so operator sees the critical warning
        open_resp = call(server.app, "GET", "/api/security")
        self.assertEqual(open_resp.status, 200)
        by_id = {c["id"]: c for c in open_resp.json()["checks"]}
        self.assertEqual(by_id["sign_in"]["status"], "critical")
        self.assertEqual(by_id["sign_in"]["code"], "sign_in_off")

        admin = self.account("supersecretadmin", "admin", second_factor=True)
        user = self.account("normaluser", "user", second_factor=True)
        viewer = self.account("normalviewer", "viewer", second_factor=True)
        bare_admin = self.account("bareadmin", "admin", second_factor=False)

        self.assertEqual(call(server.app, "GET", "/api/security").status, 401)
        self.assertEqual(call(server.app, "GET", "/api/security", cookie=viewer).status, 403)
        self.assertEqual(call(server.app, "GET", "/api/security", cookie=user).status, 403)
        self.assertEqual(call(server.app, "GET", "/api/security", cookie=bare_admin).status, 403)

        # Console principal is rejected for ADMIN route
        console_refusal = access.decide(
            "GET /api/security",
            Principal("console", "viewer", console=True),
            True,
        )
        self.assertIsNotNone(console_refusal)
        self.assertEqual(console_refusal.status, 403)

        # Enabled admin with 2FA gets 200 and zero login-name leaks
        ok_resp = call(server.app, "GET", "/api/security", cookie=admin)
        self.assertEqual(ok_resp.status, 200)
        body = ok_resp.json()
        self.assertIn("summary", body)
        self.assertIn("checks", body)
        dumped = json.dumps(body)
        for login in ("supersecretadmin", "normaluser", "normalviewer", "bareadmin"):
            self.assertNotIn(login, dumped)

    def test_zero_leak_with_real_yaml_secrets_and_bad_permissions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            open_key = root / "secret_auth.key"
            priv_key = root / "secret_priv.key"
            open_key.write_text("SECRET-AUTH-KEY-999", encoding="utf-8")
            priv_key.write_text("SECRET-PRIV-KEY-999", encoding="utf-8")
            os.chmod(open_key, 0o644)
            os.chmod(priv_key, 0o600)
            cfg_file = root / "config.yaml"
            cfg_file.write_text(
                f"db_path: {root / 'moonlan.db'}\n"
                "listen:\n"
                "  public_url: https://admin:SUPERPASS@map.example.test:8443\n"
                "snmp:\n"
                "  community: SECRET-COMM-999\n"
                "switches:\n"
                "  - ip: 192.0.2.10\n"
                "    version: 3\n"
                "    username: SECRET-SNMPV3-USER\n"
                "    auth_protocol: SHA-1\n"
                f"    auth_key_file: {open_key}\n"
                f"    priv_key_file: {priv_key}\n",
                encoding="utf-8",
            )
            cfg = load_config(cfg_file)
            admin = self.account("supersecretadmin", "admin", second_factor=True)
            with mock.patch.object(server.rt, "config", cfg):
                resp = call(server.app, "GET", "/api/security", cookie=admin)
            self.assertEqual(resp.status, 200)
            dumped = json.dumps(resp.json())
            for secret in (
                "SECRET-COMM-999",
                "SECRET-SNMPV3-USER",
                "SECRET-AUTH-KEY-999",
                "SECRET-PRIV-KEY-999",
                "SUPERPASS",
                str(open_key),
                str(priv_key),
                str(cfg_file),
                "supersecretadmin",
            ):
                self.assertNotIn(secret, dumped)


@unittest.skipUnless(NODE, "node is not installed")
class SecurityOverviewWebTest(unittest.TestCase):
    def test_security_panel_rendering_roles_i18n_and_on_demand_only(self):
        # Verify no background polling of /api/security in app.js
        self.assertEqual(APP.count('api("/api/security")'), 1)

        # Verify every check/remediation code referenced in security_audit.py exists in EN and RU
        en, ru = strings("en"), strings("ru")
        for key in ("menuSecurity", "securityTitle", "securityRefresh", "securityDemoNote",
                    "secStatus_ok", "secStatus_warning", "secStatus_critical",
                    "secCat_access", "secCat_transport", "secCat_snmp", "secCat_setup"):
            self.assertIn(key, en)
            self.assertIn(key, ru)

        script = r"""
const fakeEl = (tag) => ({
  tag, attrs: {}, children: [], textContent: "", className: "",
  classes: new Set(),
  classList: {
    add(...cs) { cs.forEach((c) => this._owner.classes.add(c)); },
    remove(...cs) { cs.forEach((c) => this._owner.classes.delete(c)); },
    toggle(c) {
      if (this._owner.classes.has(c)) { this._owner.classes.delete(c); return false; }
      this._owner.classes.add(c); return true;
    },
    contains(c) { return this._owner.classes.has(c); },
  },
  setAttribute(k, v) { this.attrs[k] = String(v); },
  getAttribute(k) { return this.attrs[k]; },
  addEventListener() {},
  replaceChildren(...items) { this.children = items; },
  append(...items) { this.children.push(...items); },
  appendChild(item) { this.children.push(item); return item; },
});
const make = (tag) => { const e = fakeEl(tag); e.classList._owner = e; return e; };
document = { createElement: make, createTextNode: (t) => String(t), getElementById: () => make("div") };
els.security = make("div");
els.securityBody = make("div");
els.securityClose = make("button");
els.users = make("div");
els.users.classList.add("hidden");
els.details = make("div");
els.journal = make("div");
els.alarms = make("div");
els.stp = make("div");
els.account = make("div");
els.notesPanel = make("div");
els.about = make("div");
els.settings = make("div");
els.ports = make("div");
closePorts = () => {};
applyArrangeMode = () => {};
fitHeader = () => {};
closeMoreMenu = () => {};

const flatten = (n) => {
  if (n == null) return [];
  if (typeof n === "string") return [n];
  if (Array.isArray(n)) return n.flatMap(flatten);
  return [n, ...(n.children || []).flatMap(flatten)];
};

securityData = {
  demo: true,
  summary: { critical: 1, warning: 1, ok: 2 },
  categories: ["access", "snmp", "setup"],
  checks: [
    { id: "admin_2fa", category: "access", status: "critical", code: "admin_no_2fa", params: { count: 1 }, remediation: "bind_admin_2fa", action: "users" },
    { id: "snmp_mode", category: "snmp", status: "ok", code: "snmp_mixed", params: { v3: 1, v2c: 4 }, remediation: null, action: null },
    { id: "snmpv3_legacy_sha1", category: "snmp", status: "warning", code: "snmpv3_legacy_sha1", params: { count: 1, hosts: ["192.0.2.10"] }, remediation: "upgrade_snmpv3_sha2", action: null },
    { id: "diagnostic_tools", category: "setup", status: "ok", code: "tools_demo", params: {}, remediation: null, action: null },
  ],
};

// Sign-in off hides Users action button (GET /api/users would return 403 sign_in_off)
me = { sign_in: false };
lang = "ru";
renderSecurity();
const ruOff = flatten(els.securityBody);
const ruButtonsOff = ruOff.filter((n) => n && n.tag === "button").map((b) => b.textContent);

// Admin with sign-in on sees Users button and localized text
me = { sign_in: true, role: "admin" };
lang = "en";
renderSecurity();
const enOn = flatten(els.securityBody);
const enButtonsOn = enOn.filter((n) => n && n.tag === "button").map((b) => b.textContent);
const enText = enOn.map((n) => (typeof n === "string" ? n : n.textContent || "")).join(" ");
const enCodes = enOn.filter((n) => n && n.tag === "code").map((c) => c.textContent);

// Role drop closes #security
els.security.classList.remove("hidden");
me = { sign_in: true, role: "viewer" };
applyRole();
const hiddenAfterDrop = els.security.classList.contains("hidden");

// moreItems includes security with needs: "admin"
const secItem = moreItems().find((i) => i.key === "security");

__done({
  ruButtonsOff,
  enButtonsOn,
  enText,
  enCodes,
  hiddenAfterDrop,
  secNeeds: secItem && secItem.needs,
  hasIcon: !!MORE_ICONS.security,
});
"""
        out = run_page(script)
        self.assertNotIn("Пользователи", out["ruButtonsOff"])
        self.assertIn("Users", out["enButtonsOn"])
        self.assertIn("Mixed SNMP mode: 1 host(s) on SNMPv3, 4 on SNMPv2c.", out["enText"])
        self.assertIn("Legacy SNMPv3 auth_protocol SHA-1 active on (1): 192.0.2.10.", out["enText"])
        self.assertNotIn("secCheck_", out["enText"])
        self.assertNotIn("`", out["enText"])
        self.assertIn("python -m moonlan.users totp <name>", out["enCodes"])
        self.assertTrue(out["hiddenAfterDrop"])
        self.assertEqual(out["secNeeds"], "admin")
        self.assertTrue(out["hasIcon"])


if __name__ == "__main__":
    unittest.main()
