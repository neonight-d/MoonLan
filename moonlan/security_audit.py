"""Shared read-only security and setup audit checks (Layer 0).

Single source of truth reused by `diag --config`, startup checks, and
the admin-only `GET /api/security` endpoint. Strictly zero-leak: never
returns credentials, SNMP communities, SNMPv3 usernames, passphrases,
MoonLan login names, filesystem paths, or raw helper exception strings.
"""

from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass

from . import __version__, https, passkeys, snmp_collector, updates

CERT_WARN_DAYS = 30
OUI_STALE_DAYS = 180
MAX_UNKNOWN_KEYS = 20
CATEGORIES = ("access", "transport", "snmp", "setup")


@dataclass(frozen=True)
class AccountsSnapshot:
    """Aggregate account security counts with no usernames or secrets."""

    sign_in_on: bool
    enabled_admins: int
    bare_admins: int
    locked_accounts: int
    unconfirmed_passkeys: int
    db_available: bool = True


def summarize_accounts(
    users: list[dict],
    key_counts: dict[int, int],
    unconfirmed_counts: dict[int, int],
    now: float,
) -> AccountsSnapshot:
    """Compute security counts from raw account rows (pure, no I/O)."""
    enabled = [u for u in users if not u.get("disabled")]
    admins = [u for u in enabled if u.get("role") == "admin"]
    bare_admins = sum(
        1
        for u in admins
        if not u.get("totp_enabled") and not key_counts.get(u.get("id"))
    )
    locked_accounts = sum(
        1 for u in users if (u.get("locked_until") or 0) > now
    )
    unconfirmed_passkeys = sum(int(v) for v in unconfirmed_counts.values())
    return AccountsSnapshot(
        sign_in_on=bool(admins),
        enabled_admins=len(admins),
        bare_admins=bare_admins,
        locked_accounts=locked_accounts,
        unconfirmed_passkeys=unconfirmed_passkeys,
        db_available=True,
    )


def accounts_from_db(db, now: float | None = None) -> AccountsSnapshot:
    """Read an AccountsSnapshot from Database (rt.accounts, never rt.db)."""
    ts = time.time() if now is None else now
    if db is None:
        return AccountsSnapshot(False, 0, 0, 0, 0, db_available=False)
    try:
        users = db.users()
        key_counts = db.passkey_counts()
        unconfirmed_counts = db.unconfirmed_passkey_counts()
    except sqlite3.Error:
        return AccountsSnapshot(False, 0, 0, 0, 0, db_available=False)
    return summarize_accounts(users, key_counts, unconfirmed_counts, ts)


def inspect_https(cfg, now: float | None = None) -> dict:
    """Inspect TLS, public URL, HSTS, and passkey readiness without leaks."""
    ts = time.time() if now is None else now
    public, public_problems = https.parse_public_url(cfg.listen_public_url)
    trusted, proxy_problems = https.parse_trusted_proxies(
        cfg.listen_trusted_proxies
    )
    mode = https.transport_mode(cfg.listen_tls_cert, trusted, public)
    tls_configured = bool(cfg.listen_tls_cert or cfg.listen_tls_key)

    cert_status = "none"
    cert_days_left: int | None = None
    cert_key_open = False
    cert_host_mismatch = False

    if tls_configured:
        cert, key = cfg.listen_tls_cert, cfg.listen_tls_key
        try:
            https.check_tls_files(cert, key)
            info = https.read_certificate(cert)
            left = (info.not_after - ts) / 86400
            cert_days_left = int(left)
            if public is not None and not https.covers(info.names, public.host):
                cert_host_mismatch = True
            if https.key_mode_too_open(key) is not None:
                cert_key_open = True
            if left < 0:
                cert_status = "expired"
            elif cert_host_mismatch:
                cert_status = "host_mismatch"
            elif cert_key_open:
                cert_status = "key_open"
            elif left < CERT_WARN_DAYS:
                cert_status = "expiring"
            else:
                cert_status = "ok"
        except (https.TlsProblem, OSError, ValueError):
            cert_status = "unreadable"

    return {
        "mode": mode,
        "public_set": public is not None,
        "public_secure": bool(public is not None and public.secure),
        "public_rp_id_ok": bool(public is not None and public.rp_id),
        "public_problem_count": len(public_problems),
        "proxy_problem_count": len(proxy_problems),
        "https_without_tls_or_proxy": bool(
            mode == "http" and public is not None and public.secure
        ),
        "tls_configured": tls_configured,
        "cert_status": cert_status,
        "cert_days_left": cert_days_left,
        "cert_key_open": cert_key_open,
        "cert_host_mismatch": cert_host_mismatch,
        "hsts_max_age": int(cfg.listen_hsts_max_age or 0),
        "fido2_installed": passkeys.fido2_version() is not None,
        "passkey_unavailable": passkeys.unavailable(public),
    }


def inspect_snmp(cfg) -> dict:
    """Inspect SNMPv2c/SNMPv3 posture across deduplicated hosts without leaks."""
    v3_count = 0
    v2c_count = 0
    fail_closed_hosts: list[str] = []

    hosts = (*cfg.switches, *cfg.routers)
    if not hosts:
        profile = cfg.host_snmp("")
        if profile.error:
            fail_closed_hosts.append("snmp")
        elif profile.version == "3":
            v3_count = 1
    else:
        seen: set[str] = set()
        for ip in hosts:
            if ip in seen:
                continue
            seen.add(ip)
            profile = cfg.host_snmp(ip)
            if profile.error:
                fail_closed_hosts.append(ip)
            elif profile.version == "3":
                v3_count += 1
            else:
                v2c_count += 1

    legacy_sha1_hosts = [
        target for target, _ in cfg.snmpv3_legacy_auth_targets()
    ]
    return {
        "uses_v3": bool(cfg.uses_snmpv3()),
        "has_cryptography": bool(snmp_collector.has_cryptography()),
        "v3_count": v3_count,
        "v2c_count": v2c_count,
        "fail_closed_hosts": fail_closed_hosts,
        "legacy_sha1_hosts": legacy_sha1_hosts,
    }


def inspect_setup(
    cfg,
    *,
    vendors=None,
    tools: dict | None = None,
    settings_loaded=None,
    demo: bool = False,
    now: float | None = None,
    update_status: dict | None = None,
) -> dict:
    """Inspect configuration hygiene, poll budgets, OUI age, and tools."""
    ts = time.time() if now is None else now
    report = getattr(cfg, "report", None)
    config_exists = bool(report.exists) if report is not None else False
    raw_unknown = list(report.unknown) if report is not None else []
    unknown_keys = [str(k) for k in raw_unknown[:MAX_UNKNOWN_KEYS]]

    unused_keys: list[str] = []
    invalid_keys: list[str] = []
    stale_keys: list[str] = []
    if settings_loaded is not None:
        unused_keys = [str(k) for k in getattr(settings_loaded, "unused", ())]
        invalid_keys = [
            str(item[0]) for item in getattr(settings_loaded, "invalid", ())
        ]
        stale_keys = [
            str(item[0]) for item in getattr(settings_loaded, "stale", ())
        ]

    starved_hosts = [ip for ip, _ in cfg.starved_counters()]

    oui_loaded = False
    oui_age_days: int | None = None
    if vendors is not None and getattr(vendors, "loaded", False):
        oui_loaded = True
        oldest = vendors.oldest()
        if oldest is not None:
            oui_age_days = max(0, int((ts - oldest) / 86400))

    ping_available = bool(tools.get("ping")) if tools else False
    traceroute_available = bool(tools.get("traceroute")) if tools else False

    return {
        "config_exists": config_exists,
        "unknown_keys": unknown_keys,
        "unknown_keys_count": len(raw_unknown),
        "unused_settings_keys": unused_keys,
        "invalid_settings_keys": invalid_keys,
        "stale_settings_keys": stale_keys,
        "starved_hosts": starved_hosts,
        "oui_loaded": oui_loaded,
        "oui_age_days": oui_age_days,
        "ping_available": ping_available,
        "traceroute_available": traceroute_available,
        "demo": bool(demo),
    }


def _check(
    check_id: str,
    category: str,
    status: str,
    code: str,
    params: dict | None = None,
    remediation: str | None = None,
    action: str | None = None,
) -> dict:
    return {
        "id": check_id,
        "category": category,
        "status": status,
        "code": code,
        "params": params or {},
        "remediation": remediation,
        "action": action,
    }


def evaluate_security(
    cfg,
    *,
    accounts: AccountsSnapshot,
    vendors=None,
    tools: dict | None = None,
    settings_loaded=None,
    demo: bool = False,
    now: float | None = None,
    update_status: dict | None = None,
) -> dict:
    """Build the complete zero-leak security & setup report for the API."""
    ts = time.time() if now is None else now
    https_info = inspect_https(cfg, ts)
    snmp_info = inspect_snmp(cfg)
    setup_info = inspect_setup(
        cfg,
        vendors=vendors,
        tools=tools,
        settings_loaded=settings_loaded,
        demo=demo,
        now=ts,
    )

    checks: list[dict] = []

    # ---- access ----
    if not accounts.db_available:
        checks.append(_check(
            "sign_in", "access", "warning", "accounts_unavailable",
            remediation="run_diag_config",
        ))
    elif not accounts.sign_in_on:
        checks.append(_check(
            "sign_in", "access", "critical", "sign_in_off",
            remediation="create_first_admin",
        ))
    else:
        checks.append(_check(
            "sign_in", "access", "ok", "sign_in_on",
            params={"admins": accounts.enabled_admins},
        ))
        if accounts.bare_admins > 0:
            checks.append(_check(
                "admin_2fa", "access", "critical", "admin_no_2fa",
                params={"count": accounts.bare_admins},
                remediation="bind_admin_2fa",
                action="users",
            ))
        else:
            checks.append(_check("admin_2fa", "access", "ok", "admin_2fa_ok"))

    if accounts.db_available and accounts.sign_in_on:
        if accounts.locked_accounts > 0:
            checks.append(_check(
                "locked_accounts", "access", "warning", "accounts_locked",
                params={"count": accounts.locked_accounts},
                remediation="unlock_accounts",
                action="users",
            ))
        else:
            checks.append(_check(
                "locked_accounts", "access", "ok", "accounts_unlocked"
            ))

    # ---- transport ----
    if https_info["https_without_tls_or_proxy"]:
        checks.append(_check(
            "https_mode", "transport", "critical", "https_misconfigured",
            remediation="configure_https",
        ))
    elif https_info["mode"] == "http":
        if accounts.sign_in_on:
            checks.append(_check(
                "https_mode", "transport", "critical", "http_with_signin",
                remediation="configure_https",
            ))
        else:
            checks.append(_check(
                "https_mode", "transport", "warning", "http_without_signin",
                remediation="configure_https",
            ))
    elif https_info["mode"] == "tls":
        checks.append(_check("https_mode", "transport", "ok", "https_own"))
    else:
        checks.append(_check("https_mode", "transport", "ok", "https_proxy"))

    if https_info["tls_configured"]:
        cs = https_info["cert_status"]
        days = https_info["cert_days_left"]
        if cs == "unreadable":
            checks.append(_check(
                "tls_certificate", "transport", "critical", "cert_unreadable",
                remediation="check_tls_files",
            ))
        elif cs == "expired":
            checks.append(_check(
                "tls_certificate", "transport", "critical", "cert_expired",
                params={"days": abs(days or 0)},
                remediation="renew_cert",
            ))
        elif cs == "host_mismatch":
            checks.append(_check(
                "tls_certificate", "transport", "critical", "cert_host_mismatch",
                remediation="renew_cert",
            ))
        elif cs == "key_open":
            checks.append(_check(
                "tls_certificate", "transport", "critical", "cert_key_open",
                remediation="chmod_tls_key",
            ))
        elif cs == "expiring":
            checks.append(_check(
                "tls_certificate", "transport", "warning", "cert_expiring",
                params={"days": days or 0},
                remediation="renew_cert",
            ))
        else:
            checks.append(_check(
                "tls_certificate", "transport", "ok", "cert_ok",
                params={"days": days or 0},
            ))

    if https_info["mode"] in ("tls", "proxy"):
        if https_info["hsts_max_age"] > 0:
            checks.append(_check(
                "hsts", "transport", "ok", "hsts_on",
                params={"max_age": https_info["hsts_max_age"]},
            ))
        else:
            checks.append(_check(
                "hsts", "transport", "warning", "hsts_off",
                remediation="enable_hsts",
            ))

    listen_issues = (
        https_info["public_problem_count"] + https_info["proxy_problem_count"]
    )
    if listen_issues > 0:
        checks.append(_check(
            "listen_problems", "transport", "warning", "listen_config_problems",
            params={"count": listen_issues},
            remediation="run_diag_config",
        ))

    if accounts.unconfirmed_passkeys > 0:
        checks.append(_check(
            "passkeys", "transport", "warning", "passkeys_unconfirmed",
            params={"count": accounts.unconfirmed_passkeys},
            remediation="readd_passkeys",
            action="users",
        ))
    elif https_info["passkey_unavailable"] is not None:
        checks.append(_check(
            "passkeys", "transport", "warning", "passkeys_unavailable",
            params={"reason": https_info["passkey_unavailable"]},
            remediation="configure_passkeys",
        ))
    else:
        checks.append(_check("passkeys", "transport", "ok", "passkeys_ok"))

    # ---- snmp ----
    v3_count = snmp_info["v3_count"]
    v2c_count = snmp_info["v2c_count"]
    if v3_count > 0 and v2c_count > 0:
        checks.append(_check(
            "snmp_mode", "snmp", "ok", "snmp_mixed",
            params={"v3": v3_count, "v2c": v2c_count},
        ))
    elif v3_count > 0:
        checks.append(_check(
            "snmp_mode", "snmp", "ok", "snmp_v3_only",
            params={"v3": v3_count},
        ))
    elif v2c_count > 0:
        checks.append(_check(
            "snmp_mode", "snmp", "ok", "snmp_v2c_only",
            params={"v2c": v2c_count},
        ))
    else:
        checks.append(_check("snmp_mode", "snmp", "ok", "snmp_no_devices"))

    if snmp_info["uses_v3"]:
        if not snmp_info["has_cryptography"]:
            checks.append(_check(
                "snmpv3_cryptography", "snmp", "critical",
                "snmpv3_no_cryptography",
                remediation="install_cryptography",
            ))
        else:
            checks.append(_check(
                "snmpv3_cryptography", "snmp", "ok", "snmpv3_cryptography_ok"
            ))

    if snmp_info["fail_closed_hosts"]:
        checks.append(_check(
            "snmpv3_fail_closed", "snmp", "critical", "snmpv3_fail_closed",
            params={
                "count": len(snmp_info["fail_closed_hosts"]),
                "hosts": snmp_info["fail_closed_hosts"],
            },
            remediation="run_diag_config",
        ))
    else:
        checks.append(_check(
            "snmpv3_fail_closed", "snmp", "ok", "snmpv3_fail_closed_ok"
        ))

    if snmp_info["uses_v3"]:
        if snmp_info["legacy_sha1_hosts"]:
            checks.append(_check(
                "snmpv3_legacy_sha1", "snmp", "warning", "snmpv3_legacy_sha1",
                params={
                    "count": len(snmp_info["legacy_sha1_hosts"]),
                    "hosts": snmp_info["legacy_sha1_hosts"],
                },
                remediation="upgrade_snmpv3_sha2",
            ))
        else:
            checks.append(_check(
                "snmpv3_legacy_sha1", "snmp", "ok", "snmpv3_sha2_ok"
            ))

    # ---- setup ----
    if not setup_info["demo"]:
        if not setup_info["config_exists"]:
            checks.append(_check(
                "config_file", "setup", "warning", "config_missing",
                remediation="create_config",
            ))
        else:
            checks.append(_check("config_file", "setup", "ok", "config_loaded"))

    if setup_info["unknown_keys_count"] > 0:
        checks.append(_check(
            "unknown_config_keys", "setup", "warning", "config_unknown_keys",
            params={
                "count": setup_info["unknown_keys_count"],
                "keys": setup_info["unknown_keys"],
            },
            remediation="run_diag_config",
        ))
    else:
        checks.append(_check(
            "unknown_config_keys", "setup", "ok", "config_keys_ok"
        ))

    issue_keys: list[str] = []
    for k in (
        *setup_info["unused_settings_keys"],
        *setup_info["invalid_settings_keys"],
        *setup_info["stale_settings_keys"],
    ):
        if k not in issue_keys:
            issue_keys.append(k)
    if issue_keys:
        checks.append(_check(
            "moved_settings", "setup", "warning", "settings_issues",
            params={
                "unused": len(setup_info["unused_settings_keys"]),
                "invalid": len(setup_info["invalid_settings_keys"]),
                "stale": len(setup_info["stale_settings_keys"]),
                "keys": issue_keys[:MAX_UNKNOWN_KEYS],
            },
            remediation="check_settings",
            action="settings",
        ))
    else:
        checks.append(_check("moved_settings", "setup", "ok", "settings_ok"))

    if setup_info["starved_hosts"]:
        checks.append(_check(
            "poll_budget", "setup", "warning", "poll_budget_starved",
            params={
                "count": len(setup_info["starved_hosts"]),
                "hosts": setup_info["starved_hosts"],
            },
            remediation="adjust_poll_budget",
            action="settings",
        ))
    else:
        checks.append(_check("poll_budget", "setup", "ok", "poll_budget_ok"))

    if not setup_info["oui_loaded"]:
        checks.append(_check(
            "oui_registry", "setup", "warning", "oui_missing",
            remediation="update_oui",
        ))
    elif (
        setup_info["oui_age_days"] is not None
        and setup_info["oui_age_days"] >= OUI_STALE_DAYS
    ):
        checks.append(_check(
            "oui_registry", "setup", "warning", "oui_stale",
            params={"days": setup_info["oui_age_days"]},
            remediation="update_oui",
        ))
    else:
        checks.append(_check(
            "oui_registry", "setup", "ok", "oui_ok",
            params={"days": setup_info["oui_age_days"] or 0},
        ))

    if setup_info["demo"]:
        checks.append(_check("diagnostic_tools", "setup", "ok", "tools_demo"))
    elif setup_info["ping_available"] and setup_info["traceroute_available"]:
        checks.append(_check("diagnostic_tools", "setup", "ok", "tools_ok"))
    else:
        checks.append(_check(
            "diagnostic_tools", "setup", "warning", "tools_missing",
            params={
                "ping": setup_info["ping_available"],
                "traceroute": setup_info["traceroute_available"],
            },
            remediation="install_net_tools",
        ))

    upd = (
        update_status
        if update_status is not None
        else updates.UpdateState().public_dict(
            __version__, cfg.updates.enabled, demo=demo
        )
    )
    if upd.get("update_available") and upd.get("latest"):
        checks.append(_check(
            "update_check", "setup", "warning", "update_available",
            params={"current": __version__, "latest": upd["latest"]},
            remediation="upgrade_moonlan",
        ))
    elif upd.get("enabled"):
        checks.append(_check(
            "update_check", "setup", "ok", "update_check_on"
        ))
    else:
        checks.append(_check(
            "update_check", "setup", "ok", "update_check_off",
            params={"reason": upd.get("disabled_reason") or "config"},
        ))

    summary = {"critical": 0, "warning": 0, "ok": 0}
    for item in checks:
        summary[item["status"]] = summary.get(item["status"], 0) + 1

    return {
        "demo": bool(demo),
        "summary": summary,
        "categories": list(CATEGORIES),
        "checks": checks,
    }
