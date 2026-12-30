"""Loading the MoonLan configuration from a YAML file."""

from __future__ import annotations

import math
import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from moonlan import menu
from moonlan.secrets import SecretConfigError, SecretValue, load_secret_ref

DEFAULT_CONFIG_PATH = Path("config.yaml")
# Point a second instance at its own file: the service runs out of the
# project directory, so anything started there for a quick check would
# otherwise load the production config — and with it the production
# db_path and port, which is how a demo run writes demo hosts into the
# real inventory.
CONFIG_PATH_ENV = "MOONLAN_CONFIG"


@dataclass
class SnmpConfig:
    community: str = "public"
    # A mean timeout does not look like a timeout further down the
    # line: it looks like a switch that does not implement the OID.
    # Two seconds and one retry produced empty and truncated tables on
    # the network this service was written for, and a wrong diagnosis
    # ("the DGS-1210 does not answer ifHCOutOctets") came straight out
    # of them — the switch answers it fine, given five seconds. A
    # generous timeout costs a healthy agent nothing at all.
    timeout: int = 5
    retries: int = 2
    # How many times a walk that stops answering mid-table is picked
    # back up from the last OID that did arrive. Not the same as
    # `retries`, which re-sends a single request.
    retries_on_break: int = 2
    # The whole poll of one switch, start to finish. `timeout` bounds a
    # single request; nothing bounded the sum of them, so one slow
    # agent held up the entire scan — and, because a scan already
    # running makes the next one return at once, every scan after it
    # as well. Two minutes is several times what the slowest healthy
    # switch on the network this was written for needs.
    host_budget_seconds: int = 120
    # An agent that does not implement a table is supposed to say so
    # (noSuchObject), and that answer is cheap. Some simply go quiet,
    # and the walk pays the full timeout budget for nothing — every
    # cycle, forever. After this many walks in a row that returned no
    # rows AND ended in a timeout, the OID is left alone on that host
    # for `dead_oid_cooldown_scans` scans, then tried again: firmware
    # gets updated. Only that one outcome counts. A partial answer is
    # picked back up (retries_on_break), and an honest noSuchObject
    # costs nothing to keep asking for.
    dead_oid_strikes: int = 3
    dead_oid_cooldown_scans: int = 30
    version: str = "2c"
    username: str = ""
    auth_protocol: str = "SHA-256"
    priv_protocol: str = "AES-128"
    auth_key_file: str = ""
    auth_key_env: str = ""
    priv_key_file: str = ""
    priv_key_env: str = ""


SNMP_VERSIONS = ("2c", "3")
SNMP_V3_AUTH_PROTOCOLS = ("SHA-256", "SHA-384", "SHA-512", "SHA-1")
SNMP_V3_LEGACY_AUTH_PROTOCOLS = ("SHA-1",)
SNMP_V3_PRIV_PROTOCOLS = ("AES-128", "AES-256")
FORBIDDEN_SNMP_SECRET_KEYS = ("auth_key", "priv_key")
V3_CREDENTIAL_KEYS = (
    "username",
    "auth_protocol",
    "priv_protocol",
    "auth_key_file",
    "auth_key_env",
    "priv_key_file",
    "priv_key_env",
)


@dataclass(frozen=True)
class SnmpV3Config:
    """Validated SNMPv3 USM credentials (authPriv only)."""

    username: str
    auth_key: SecretValue
    priv_key: SecretValue
    auth_protocol: str = "SHA-256"
    priv_protocol: str = "AES-128"


@dataclass
class Thresholds:
    # Errors are damaged frames — rare and worth a warning. Discards
    # are usually normal filtering (VLAN rules, storm control, a full
    # buffer during a burst), so they have their own, much higher bar.
    errors_per_minute: float = 5.0
    error_ratio_percent: float = 0.01  # of all frames on the port
    discards_per_minute: float = 500.0
    port_utilization_percent: float = 90.0
    port_alarm_cycles: int = 3  # counter cycles over/under a threshold
    lag_alarm_cycles: int = 1  # counter cycles for lag_degraded raise/clear
    mass_down_hosts: int = 3  # port_hosts_down: newly silent hosts per port
    # Frame corruption: how far a MAC may sit from a confirmed one on
    # the same port and still be read as a damaged copy of it, and how
    # many such copies raise port_frame_corruption within the flap window
    corruption_hamming_bits: int = 8
    corruption_macs_threshold: int = 5
    # Spanning tree: how many topology changes inside one scan cycle
    # are still routine. A converging tree produces a handful; a
    # flapping link produces a stream.
    stp_changes_per_cycle: int = 3
    # A port that goes up and down this many times inside the window
    # is flapping, whatever the counters say about it
    flaps_per_window: int = 4
    flap_window_minutes: float = 10.0


@dataclass
class LoopDetectionConfig:
    """Loop Detection read from the vendors' private MIBs.

    `profiles` adds model families or replaces a built-in one by name;
    the shape of an entry is documented in config.example.yaml and
    parsed by loopdetect.parse_profiles.
    """

    enabled: bool = True
    profiles: list = field(default_factory=list)


@dataclass
class ContextMenuConfig:
    """The node menu: its diagnostic actions and the operator's links.

    Parsed links only — an entry that could not be used is dropped by
    menu.parse_links with a reason in ConfigReport.menu_problems.
    """

    # Nodes one action may name. Double-clicking a switch selects a
    # hundred hosts; a hundred processes from one click is not a
    # diagnostic, it is a load test.
    max_targets: int = 64
    # Diagnostic requests running on the server at once; one more is
    # refused with a reason rather than queued without end
    max_running: int = 4
    # How a switch's own web interface is opened, unless the switch
    # says otherwise with web_scheme: in its switches: entry
    web_scheme: str = "http"
    # Link schemes beyond http, https, ssh and telnet — winbox, say.
    # javascript: and data: are refused whatever is written here.
    allowed_schemes: list = field(default_factory=list)
    links: list = field(default_factory=list)  # list[menu.MenuLink]


@dataclass
class AuthConfig:
    """Sessions after signing in (v0.7.4). Sign-in itself switches on
    with the first administrator, not with a setting."""

    # Signed out after this long without a request. The map refreshes
    # itself every thirty seconds, and that counts: an open page never
    # goes idle.
    session_idle_hours: float = 12.0
    # …and after this long whatever happens. A wall monitor signed in
    # as a viewer has to stay signed in for weeks — a day would have
    # somebody typing a password into it every morning.
    session_max_days: float = 30.0


@dataclass
class EmailConfig:
    enabled: bool = False
    smtp_host: str = ""
    smtp_port: int = 587
    starttls: bool = True
    username: str = ""
    password: str = ""
    mail_from: str = ""
    mail_to: list[str] = field(default_factory=list)


@dataclass
class TelegramConfig:
    enabled: bool = False
    bot_token: str = ""
    chat_ids: list[str] = field(default_factory=list)
    # Where the Bot API is: Telegram's own, or a local Bot API server
    # (v0.8.4) — "" is https://api.telegram.org
    api_url: str = ""


@dataclass
class SyslogConfig:
    enabled: bool = False
    host: str = "127.0.0.1"
    port: int = 514


@dataclass
class NotificationsConfig:
    cooldown_seconds: int = 300  # anti-spam per (type, subject)
    # Flap damping: >= flap_count raises of one (type, subject) within
    # flap_window_seconds mute its notifications until it stays quiet
    # for flap_quiet_seconds (alarms keep flowing to the DB/journal)
    flap_count: int = 3
    flap_window_seconds: int = 7200
    flap_quiet_seconds: int = 3600
    # the language of the shared recipients' notifications, and of a
    # personal subscription that has none of its own (v0.8.15)
    language: str = "en"
    email: EmailConfig = field(default_factory=EmailConfig)
    telegram: TelegramConfig = field(default_factory=TelegramConfig)
    syslog: SyslogConfig = field(default_factory=SyslogConfig)


# Which alarm types go to which channels (a channel still has to be
# enabled in the notifications section to actually send anything)
DEFAULT_ALARM_NOTIFY: dict[str, list[str]] = {
    "host_down": ["email", "telegram", "syslog"],
    "switch_down": ["email", "telegram", "syslog"],
    # Nobody needs waking for a switch that is answering; the operator
    # does need to know its numbers stopped moving
    "switch_stale": ["syslog"],
    "port_errors": ["syslog"],
    # discards are noisy and usually harmless: syslog only, never
    # Telegram or email
    "port_discards": ["syslog"],
    "port_util": ["telegram", "syslog"],
    "new_mac": ["syslog"],
    "port_hosts_down": ["email", "telegram", "syslog"],
    "lag_degraded": ["telegram", "syslog"],
    # a physical fault: worth waking someone, but not by email
    "port_frame_corruption": ["telegram", "syslog"],
    # a switch appeared behind an access port and nobody put it there
    "unmanaged_bridge_detected": ["telegram", "syslog"],
    "stp_root_changed": ["telegram", "syslog"],
    "stp_topology_change": ["telegram", "syslog"],
    "stp_fragmented": ["telegram", "syslog"],
    "port_flapping": ["telegram", "syslog"],
    # A loop takes a segment down; with STP off it is the only thing
    # standing between the network and a broadcast storm
    "loop_detected": ["email", "telegram", "syslog"],
    # …and its silent disappearance is worth a line in the log
    "loop_detection_disabled": ["syslog"],
    # The certificate MoonLan serves runs out within two weeks
    "tls_cert_expiring": ["telegram", "syslog"],
    # A key's signature counter went back: somebody may hold a copy
    "passkey_clone_suspected": ["email", "telegram", "syslog"],
}


@dataclass
class TrafficHistoryConfig:
    """Retention and downsampling policy for port traffic history (v0.9.0)."""

    enabled: bool = True
    raw_hours: float = 24.0
    agg_5m_days: float = 7.0
    agg_1h_days: float = 30.0


@dataclass
class UpdatesConfig:
    """Periodic update check & anonymous installation counter (v0.9.0)."""

    enabled: bool = True


@dataclass
class Config:
    listen_host: str = "0.0.0.0"
    listen_port: int = 8080
    # The address people open the map at, e.g. https://example.local:8443
    # (v0.7.6). What signing in with a key binds to and what requests
    # are checked against; unset, everything works as in v0.7.5 and
    # signing in with a key is off.
    listen_public_url: str = ""
    # TLS served by MoonLan itself: PEM certificate and key. Both, or
    # neither (then plain HTTP, or a proxy in front holds the TLS).
    listen_tls_cert: str = ""
    listen_tls_key: str = ""
    # A second port answering only with a redirect to public_url
    # (0 — none)
    listen_http_redirect_port: int = 0
    # Reverse proxies whose X-Forwarded-For / X-Forwarded-Proto are
    # believed (addresses or networks); nobody's when empty
    listen_trusted_proxies: list[str] = field(default_factory=list)
    # Strict-Transport-Security max-age on HTTPS answers, seconds;
    # 0 — not sent (see docs/HTTPS.md before switching it on)
    listen_hsts_max_age: int = 0
    snmp: SnmpConfig = field(default_factory=SnmpConfig)
    switches: list[str] = field(default_factory=list)
    # Per-switch SNMP settings, one entry per address in `switches`.
    # Everything not written for that switch is inherited from `snmp:`,
    # so this is always complete and nothing has to fall back to the
    # global section at the point of use.
    switch_snmp: dict = field(default_factory=dict)
    routers: list[str] = field(default_factory=list)
    router_snmp: dict = field(default_factory=dict)
    scan_interval_minutes: int = 10
    ping_interval_seconds: int = 60
    counters_interval_seconds: int = 60
    db_path: str = "moonlan.db"
    unmanaged_threshold: int = 3  # hosts per port; 0 disables pseudo-switches
    monitored_by_default: bool = False  # True = every host raises host_down
    # A host stays on the map this long after its MAC left the FDB
    # (FDB entries age out in minutes; quiet devices must not blink)
    host_grace_hours: float = 24.0
    host_retention_days: float = 30.0  # then it is deleted from the DB
    # The journal is kept this long (v0.8.7); 0 — for good. The ping
    # group (host_down, host_up) has its own, shorter term: nine events
    # in ten are pings, and a month-old one is worth the least; 0 —
    # the same as everything else.
    journal_keep_days: float = 365.0
    journal_ping_keep_days: float = 30.0
    # Offline devices on one port are drawn as a single group node
    # instead of a cloud of grey dots around the switch
    offline_group_threshold: int = 2   # 0 disables the grouping
    # Devices visible only through a trunk are drawn as one "Beyond the
    # trunk" node rather than as dots on the trunk itself: the port is
    # known, the place behind it is not
    trunk_group_threshold: int = 3     # 0 disables the grouping
    # A stale host whose IP ARP has not confirmed for this long
    # gives the address up: it may belong to another device now
    ip_confirm_hours: float = 6.0
    # A measured rate is shown however old it is, with its age beside
    # it — until this many minutes, past which it stops being data and
    # becomes a memory. "—" is reserved for "never measured".
    stale_rate_hide_minutes: float = 30.0
    # How long a saved node position outlives the node itself. A
    # device switched off for the night is not a device that was taken
    # away: coming back, it belongs where it was. Only a position that
    # is BOTH older than this and has no node on the current map is
    # forgotten, and only at startup.
    layout_keep_days: float = 90.0
    # Scans in a row a switch may miss its poll budget before its card
    # says so and switch_stale is raised. It is reachable; its data is
    # not being refreshed, which is a different thing from both
    # "answering" and "down".
    stale_switch_scans: int = 5
    # Polls a brand-new MAC must appear in before it becomes a device
    # (a MAC ARP already knows by IP is taken at once). Damaged frames
    # invent addresses that live for one poll — this is what keeps them
    # off the map, out of the journal and out of the alarms.
    new_host_confirm_scans: int = 2
    # Keep MACs that look like damaged copies of a real address off the
    # map; false draws them, which is a way to see the damage itself
    filter_suspect_macs: bool = True
    # A device no switch sees on a host port is placed on the trunk
    # with the best claim to it, marked approximate, rather than
    # dropped off the map
    place_trunk_only_hosts: bool = True
    # Bridges that are known and expected behind an access port, by
    # chassis id (MAC) or management IP: no unmanaged_bridge_detected
    known_bridges: list[str] = field(default_factory=list)
    # Ports that leave the network — a provider handover, an uplink to
    # someone else's equipment — as "<switch ip>:<port name>". What is
    # behind them is not ours to map or to alarm about.
    uplink_ports: list[str] = field(default_factory=list)
    # Loop detection: which models to read it from, and whether to
    # read it at all
    loop_detection: LoopDetectionConfig = field(
        default_factory=LoopDetectionConfig
    )
    context_menu: ContextMenuConfig = field(default_factory=ContextMenuConfig)
    auth: AuthConfig = field(default_factory=AuthConfig)
    # switch address -> "http" | "https", for the switches whose own
    # entry says how their web interface is reached
    switch_web_scheme: dict = field(default_factory=dict)
    thresholds: Thresholds = field(default_factory=Thresholds)
    notifications: NotificationsConfig = field(default_factory=NotificationsConfig)
    alarm_notify: dict[str, list[str]] = field(
        default_factory=lambda: dict(DEFAULT_ALARM_NOTIFY)
    )
    # The folder with the IEEE register of MAC blocks (v0.7.8); "" —
    # `oui/` next to the database (see oui_folder)
    oui_path: str = ""
    traffic_history: TrafficHistoryConfig = field(
        default_factory=TrafficHistoryConfig
    )
    updates: UpdatesConfig = field(default_factory=UpdatesConfig)
    demo: bool = False
    # filled in by load_config: which settings came from the file
    report: ConfigReport | None = None
    _global_host_snmp_cache: tuple | None = field(
        default=None, repr=False, compare=False
    )

    def _snmp_snapshot(self) -> tuple:
        s = self.snmp
        return (
            s.community,
            s.timeout,
            s.retries,
            s.retries_on_break,
            s.host_budget_seconds,
            s.version,
            s.username,
            s.auth_protocol,
            s.priv_protocol,
            s.auth_key_file,
            s.auth_key_env,
            s.priv_key_file,
            s.priv_key_env,
        )

    def host_snmp(self, ip: str) -> HostSnmp:
        """The settings this switch or router is polled with, inheritance applied.

        Lookup order: switch_snmp -> router_snmp -> global SnmpConfig.
        """
        found = self.switch_snmp.get(ip)
        if found is not None:
            return found
        found = self.router_snmp.get(ip)
        if found is not None:
            return found
        snap = self._snmp_snapshot()
        if (
            self._global_host_snmp_cache is not None
            and self._global_host_snmp_cache[0] == snap
        ):
            return self._global_host_snmp_cache[1]
        resolved, _ = resolve_host_snmp(self.snmp, {}, label="snmp")
        self._global_host_snmp_cache = (snap, resolved)
        return resolved

    def uses_snmpv3(self) -> bool:
        """True if global snmp: or any configured switch/router uses SNMPv3."""
        if _normalize_snmp_version(self.snmp.version) == "3":
            return True
        return any(
            h.version == "3"
            for mapping in (self.switch_snmp, self.router_snmp)
            for h in mapping.values()
        )

    def snmpv3_legacy_auth_targets(self) -> list[tuple[str, str]]:
        """Resolved active SNMPv3 targets using a legacy auth_protocol.

        Deduplicates hosts listed in both `switches` and `routers` using
        `host_snmp(ip)` precedence (`switch_snmp > router_snmp > global`).
        Falls back to `"snmp"` only when no switches or routers are listed.
        Excludes fail-closed entries (`error` set or `v3 is None`) and never
        returns usernames or secrets.
        """
        targets: list[tuple[str, str]] = []
        hosts = (*self.switches, *self.routers)
        if not hosts:
            profile = self.host_snmp("")
            if (
                not profile.error
                and profile.version == "3"
                and profile.v3 is not None
                and profile.v3.auth_protocol in SNMP_V3_LEGACY_AUTH_PROTOCOLS
            ):
                targets.append(("snmp", profile.v3.auth_protocol))
            return targets
        seen: set[str] = set()
        for ip in hosts:
            if ip in seen:
                continue
            seen.add(ip)
            profile = self.host_snmp(ip)
            if (
                not profile.error
                and profile.version == "3"
                and profile.v3 is not None
                and profile.v3.auth_protocol in SNMP_V3_LEGACY_AUTH_PROTOCOLS
            ):
                targets.append((ip, profile.v3.auth_protocol))
        return targets

    def host_budget(self, ip: str) -> int:
        return self.host_snmp(ip).host_budget_seconds

    def web_scheme(self, ip: str) -> str:
        """How this switch's web interface is opened from the menu."""
        return self.switch_web_scheme.get(ip) or self.context_menu.web_scheme

    def oui_folder(self) -> Path:
        """Where the IEEE register lives: oui.path, or `oui/` beside the
        database — the service's own data, kept where its data is."""
        if self.oui_path:
            return Path(self.oui_path)
        return Path(self.db_path).resolve().parent / "oui"

    def users_db_path(self) -> str:
        """Where the accounts live: the database itself — or, in demo
        mode, whose database is in memory and gone with the process, a
        file of their own beside it. That is what lets
        `MOONLAN_DEMO=1 python -m moonlan.users` reach the demo's
        accounts, and keeps demo accounts out of the real ones."""
        if not self.demo:
            return self.db_path
        return str(Path(self.db_path).with_name("demo-users.db"))

    def starved_counters(self) -> list[tuple[str, int]]:
        """Switches whose poll budget outlasts their counters cycle.

        A scan holds a switch for as long as its budget allows, and a
        counters cycle that finds it held gives up after a short wait.
        At two intervals or more that is not an occasional miss: it is
        every scan, and the switch's rates age visibly between them.

        Not forbidden — a genuinely slow agent may need the budget —
        but the operator should be told rather than left to work it out
        from a panel full of stale values.
        """
        if self.counters_interval_seconds <= 0:
            return []
        limit = self.counters_interval_seconds * 2
        return [
            (ip, self.host_snmp(ip).host_budget_seconds)
            for ip in self.switches
            if self.host_snmp(ip).host_budget_seconds >= limit
        ]

    def custom_switches(self) -> list[str]:
        """Addresses whose settings differ from the global section."""
        return [
            ip for ip in self.switches
            if self.switch_snmp.get(ip)
            and self.switch_snmp[ip].explicit
        ]

    def custom_routers(self) -> list[str]:
        """Router addresses whose settings differ from the global section."""
        return [
            ip for ip in self.routers
            if self.router_snmp.get(ip)
            and self.router_snmp[ip].explicit
        ]


def parse_uplink_ports(entries: list[str]) -> set[tuple[str, str]]:
    """"10.0.0.10:Gi0/25" -> {("10.0.0.10", "Gi0/25")}.

    Split on the first colon: switch addresses have none and port names
    ("Gi0/25", "1/25", "24") have none either.
    """
    parsed: set[tuple[str, str]] = set()
    for entry in entries:
        ip, sep, port = entry.partition(":")
        if sep and ip.strip() and port.strip():
            parsed.add((ip.strip(), port.strip()))
    return parsed


@dataclass(frozen=True)
class HostSnmp:
    """The SNMP settings one switch is actually polled with.

    A network is never made of one kind of hardware. Five seconds with
    two retries is a sensible compromise for a D-Link; on an RB941 it
    means every request it does not answer costs fifteen seconds, and a
    poll holds thirteen of those. Until now the only way to account for
    that was to make the setting worse for every switch at once.

    `explicit` names the keys this switch was given of its own; the
    rest are inherited from the global `snmp:` section, and
    `diag --config` prints which is which.
    """

    community: str
    timeout: int
    retries: int
    retries_on_break: int
    host_budget_seconds: int
    explicit: frozenset = frozenset()
    version: str = "2c"
    v3: SnmpV3Config | None = None
    error: str = ""


# Per-host keys, and where each one is read from a switches:/routers: entry
HOST_SNMP_KEYS = (
    "community",
    "timeout",
    "retries",
    "retries_on_break",
    "host_budget_seconds",
    "version",
    "username",
    "auth_protocol",
    "priv_protocol",
    "auth_key_file",
    "auth_key_env",
    "priv_key_file",
    "priv_key_env",
)
_HOST_INT_KEYS = frozenset({
    "timeout",
    "retries",
    "retries_on_break",
    "host_budget_seconds",
})
_HOST_SNMP_CAST = {
    "community": str,
    "timeout": int,
    "retries": int,
    "retries_on_break": int,
    "host_budget_seconds": int,
    "version": str,
    "username": str,
    "auth_protocol": str,
    "priv_protocol": str,
    "auth_key_file": str,
    "auth_key_env": str,
    "priv_key_file": str,
    "priv_key_env": str,
}


def _normalize_snmp_version(raw: object) -> str:
    if isinstance(raw, bool):
        return str(raw).lower()
    return str(raw).strip().lower()


_PROTOCOL_ALIASES = {
    "SHA1": "SHA-1",
    "SHA256": "SHA-256",
    "SHA384": "SHA-384",
    "SHA512": "SHA-512",
    "AES128": "AES-128",
    "AES256": "AES-256",
}


def _normalize_protocol(raw: object) -> str:
    text = str(raw).strip().upper()
    return _PROTOCOL_ALIASES.get(text, text)


def _resolve_key_source(
    defaults: SnmpConfig,
    overrides: dict[str, object],
    prefix: str,
    label: str,
) -> tuple[str, str, str]:
    """Resolve (file_path, env_var, error) with host-level override clearing global."""
    file_key = f"{prefix}_file"
    env_key = f"{prefix}_env"
    host_file = str(overrides.get(file_key, "")).strip() if file_key in overrides else ""
    host_env = str(overrides.get(env_key, "")).strip() if env_key in overrides else ""
    if host_file and host_env:
        return "", "", f"{label}: specify either {file_key} or {env_key}, not both"
    if host_file:
        return host_file, "", ""
    if host_env:
        return "", host_env, ""
    global_file = str(getattr(defaults, file_key, "") or "").strip()
    global_env = str(getattr(defaults, env_key, "") or "").strip()
    if global_file and global_env:
        return "", "", f"{label}: specify either {file_key} or {env_key}, not both"
    return global_file, global_env, ""


def resolve_host_snmp(
    defaults: SnmpConfig,
    overrides: dict[str, object],
    *,
    label: str = "snmp",
    explicit: frozenset = frozenset(),
    forbidden: tuple[str, ...] = (),
    global_forbidden: tuple[str, ...] = (),
    global_v3_explicit: frozenset = frozenset(),
) -> tuple[HostSnmp, list[str]]:
    """Validate and resolve SNMPv2c/SNMPv3 settings fail-closed."""
    community = str(overrides.get("community", defaults.community))
    timeout = int(overrides.get("timeout", defaults.timeout))
    retries = int(overrides.get("retries", defaults.retries))
    retries_on_break = int(
        overrides.get("retries_on_break", defaults.retries_on_break)
    )
    host_budget_seconds = int(
        overrides.get("host_budget_seconds", defaults.host_budget_seconds)
    )

    version_raw = overrides.get("version", defaults.version)
    version = _normalize_snmp_version(version_raw)
    errors: list[str] = []

    if forbidden:
        errors.append(
            f"{label}: plaintext {', '.join(forbidden)} in YAML is forbidden; "
            f"use *_file or *_env"
        )
    elif "version" not in overrides and global_forbidden:
        errors.append(
            f"{label}: inherited plaintext {', '.join(global_forbidden)} in YAML "
            f"is forbidden; use *_file or *_env"
        )

    if version not in SNMP_VERSIONS:
        errors.append(
            f"{label}: unsupported snmp.version {version!r} "
            f"(expected one of {', '.join(SNMP_VERSIONS)})"
        )
        problems = list(errors)
        return (
            HostSnmp(
                community=community,
                timeout=timeout,
                retries=retries,
                retries_on_break=retries_on_break,
                host_budget_seconds=host_budget_seconds,
                explicit=explicit,
                version=version,
                v3=None,
                error="; ".join(errors),
            ),
            problems,
        )

    if version == "2c":
        host_v3_keys = sorted(k for k in V3_CREDENTIAL_KEYS if k in overrides)
        if host_v3_keys:
            errors.append(
                f"{label}: SNMPv3 key(s) {', '.join(host_v3_keys)} require "
                "version: \"3\""
            )
        elif "version" not in overrides:
            global_v3_set = sorted(
                k
                for k in (
                    "username",
                    "auth_key_file",
                    "auth_key_env",
                    "priv_key_file",
                    "priv_key_env",
                )
                if getattr(defaults, k, "")
            )
            for proto_key in ("auth_protocol", "priv_protocol"):
                if proto_key in global_v3_explicit and proto_key not in global_v3_set:
                    global_v3_set.append(proto_key)
            if global_v3_set:
                errors.append(
                    f"{label}: SNMPv3 key(s) {', '.join(sorted(global_v3_set))} "
                    "require version: \"3\""
                )
        problems = list(errors)
        return (
            HostSnmp(
                community=community,
                timeout=timeout,
                retries=retries,
                retries_on_break=retries_on_break,
                host_budget_seconds=host_budget_seconds,
                explicit=explicit,
                version="2c",
                v3=None,
                error="; ".join(errors),
            ),
            problems,
        )

    # version == "3" (authPriv only)
    username = str(overrides.get("username", defaults.username)).strip()
    if not username:
        errors.append(f"{label}: SNMPv3 requires username")

    auth_protocol = _normalize_protocol(
        overrides.get("auth_protocol", defaults.auth_protocol)
    )
    if auth_protocol not in SNMP_V3_AUTH_PROTOCOLS:
        errors.append(
            f"{label}: unsupported auth_protocol {auth_protocol!r} "
            f"(allowed: {', '.join(SNMP_V3_AUTH_PROTOCOLS)})"
        )

    priv_protocol = _normalize_protocol(
        overrides.get("priv_protocol", defaults.priv_protocol)
    )
    if priv_protocol not in SNMP_V3_PRIV_PROTOCOLS:
        errors.append(
            f"{label}: unsupported priv_protocol {priv_protocol!r} "
            f"(allowed: {', '.join(SNMP_V3_PRIV_PROTOCOLS)})"
        )

    auth_file, auth_env, auth_src_err = _resolve_key_source(
        defaults, overrides, "auth_key", label
    )
    if auth_src_err:
        errors.append(auth_src_err)

    priv_file, priv_env, priv_src_err = _resolve_key_source(
        defaults, overrides, "priv_key", label
    )
    if priv_src_err:
        errors.append(priv_src_err)

    auth_secret: SecretValue | None = None
    if not auth_src_err:
        try:
            auth_secret = load_secret_ref(
                auth_file, auth_env, f"{label} auth_key"
            )
        except SecretConfigError as exc:
            errors.append(str(exc))

    priv_secret: SecretValue | None = None
    if not priv_src_err:
        try:
            priv_secret = load_secret_ref(
                priv_file, priv_env, f"{label} priv_key"
            )
        except SecretConfigError as exc:
            errors.append(str(exc))

    v3_cfg: SnmpV3Config | None = None
    if not errors and auth_secret is not None and priv_secret is not None:
        v3_cfg = SnmpV3Config(
            username=username,
            auth_key=auth_secret,
            priv_key=priv_secret,
            auth_protocol=auth_protocol,
            priv_protocol=priv_protocol,
        )

    problems = list(errors)
    return (
        HostSnmp(
            community=community,
            timeout=timeout,
            retries=retries,
            retries_on_break=retries_on_break,
            host_budget_seconds=host_budget_seconds,
            explicit=explicit,
            version="3",
            v3=v3_cfg,
            error="; ".join(errors),
        ),
        problems,
    )


# Keys of a switches: entry that are not about polling it; read by
# parse_switch_web rather than parse_switches
SWITCH_MENU_KEYS = ("web_scheme",)
WEB_SCHEMES = ("http", "https")


def parse_switch_web(value) -> tuple[dict[str, str], list[str]]:
    """`web_scheme:` of the switches: entries -> ({ip: scheme}, problems).

    Part of a fleet serves its web interface over https only, and a
    menu item that opens http:// on those is a menu item that fails.
    """
    schemes: dict[str, str] = {}
    problems: list[str] = []
    if not isinstance(value, (list, tuple)):
        return schemes, problems
    for entry in value:
        if not isinstance(entry, dict) or "web_scheme" not in entry:
            continue
        ip = str(entry.get("ip") or entry.get("address") or "").strip()
        scheme = str(entry["web_scheme"]).strip().lower()
        if scheme not in WEB_SCHEMES:
            problems.append(
                f"{ip}: web_scheme {entry['web_scheme']!r} is not one of "
                f"{', '.join(WEB_SCHEMES)} — context_menu.web_scheme is used"
            )
            continue
        if ip:
            schemes[ip] = scheme
    return schemes, problems


def parse_hosts(
    value,
    defaults: SnmpConfig,
    *,
    section: str = "switches",
    skip_keys: tuple[str, ...] = (),
    global_forbidden: tuple[str, ...] = (),
    global_v3_explicit: frozenset = frozenset(),
) -> tuple[list[str], dict[str, HostSnmp], list[str]]:
    """`switches:` or `routers:` -> (addresses, per-host settings, complaints).

    An entry is either an address string or a mapping with `ip:` and SNMP keys.
    Misconfigured hosts are kept in addresses/settings with `HostSnmp.error`
    set (fail-closed without deleting DB history), and complaints never print
    raw mapping contents.
    """
    problems: list[str] = []
    addresses: list[str] = []
    settings: dict[str, HostSnmp] = {}
    if value is None:
        return [], {}, []
    if not isinstance(value, (list, tuple)):
        value = [value]
    for entry in value:
        forbidden: list[str] = []
        if isinstance(entry, dict):
            ip = str(entry.get("ip") or entry.get("address") or "").strip()
            if not ip:
                keys = ", ".join(sorted(str(k) for k in entry)) or "(empty)"
                problems.append(
                    f"a {section}: entry has no ip (keys: {keys}) — skipped"
                )
                continue
            overrides: dict[str, object] = {}
            explicit_keys: set[str] = set()
            for key, raw in entry.items():
                if key in ("ip", "address") or key in skip_keys:
                    continue
                if key in FORBIDDEN_SNMP_SECRET_KEYS:
                    forbidden.append(str(key))
                    continue
                if key not in _HOST_SNMP_CAST:
                    problems.append(
                        f"{ip}: unknown per-host key {key!r} — ignored"
                    )
                    continue
                if key in _HOST_INT_KEYS:
                    try:
                        overrides[key] = _HOST_SNMP_CAST[key](raw)
                        explicit_keys.add(key)
                    except (TypeError, ValueError):
                        problems.append(
                            f"{ip}: {key} is not a number: {raw!r} — "
                            f"the global value is used"
                        )
                elif key == "version":
                    if raw is None or isinstance(raw, (bool, dict, list)):
                        overrides[key] = raw
                    else:
                        overrides[key] = str(raw).strip().lower()
                    explicit_keys.add(key)
                else:
                    if raw is None or isinstance(raw, (dict, list)):
                        problems.append(
                            f"{ip}: {key} must be a scalar value — "
                            f"the global value is used"
                        )
                        continue
                    overrides[key] = str(raw)
                    explicit_keys.add(key)
        else:
            ip = str(entry).strip()
            overrides = {}
            explicit_keys = set()
        if not ip:
            continue
        addresses.append(ip)
        host_cfg, host_problems = resolve_host_snmp(
            defaults,
            overrides,
            label=ip,
            explicit=frozenset(explicit_keys),
            forbidden=tuple(sorted(forbidden)),
            global_forbidden=global_forbidden,
            global_v3_explicit=global_v3_explicit,
        )
        settings[ip] = host_cfg
        problems.extend(host_problems)
    return addresses, settings, problems


def parse_switches(
    value,
    defaults: SnmpConfig,
    *,
    global_forbidden: tuple[str, ...] = (),
    global_v3_explicit: frozenset = frozenset(),
) -> tuple[list[str], dict[str, HostSnmp], list[str]]:
    """`switches:` -> (addresses, per-switch settings, complaints)."""
    return parse_hosts(
        value,
        defaults,
        section="switches",
        skip_keys=SWITCH_MENU_KEYS,
        global_forbidden=global_forbidden,
        global_v3_explicit=global_v3_explicit,
    )


def parse_routers(
    value,
    defaults: SnmpConfig,
    *,
    global_forbidden: tuple[str, ...] = (),
    global_v3_explicit: frozenset = frozenset(),
) -> tuple[list[str], dict[str, HostSnmp], list[str]]:
    """`routers:` -> (addresses, per-router settings, complaints)."""
    return parse_hosts(
        value,
        defaults,
        section="routers",
        skip_keys=(),
        global_forbidden=global_forbidden,
        global_v3_explicit=global_v3_explicit,
    )


def _as_str_list(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return [str(v) for v in value]
    return [str(value)]


_MISSING = object()
# Keys `diag --config` prints as *** rather than as themselves. Not
# only the credentials: chat_ids is a Telegram account and mail_to is
# a person, and both went into a published report in the clear. The
# test here is "would this identify someone", not "is this a
# password". Addresses are a separate matter — the operator needs to
# see their own switch list in an audit of their own config, so
# `--anonymize` rewrites those instead of hiding them.
SECRET_KEYS = (
    "password", "bot_token", "community", "chat_ids", "mail_to",
    "username", "mail_from", "auth_key", "priv_key",
)


def sanitize_report_value(value):
    """Mask secrets inside nested dicts/lists stored in ConfigReport.values."""
    if isinstance(value, SecretValue):
        return "***"
    if isinstance(value, dict):
        return {
            key: (
                "***"
                if str(key) in SECRET_KEYS and item
                else sanitize_report_value(item)
            )
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [sanitize_report_value(item) for item in value]
    if isinstance(value, tuple):
        return tuple(sanitize_report_value(item) for item in value)
    return value


@dataclass
class ConfigReport:
    """Where every setting came from, for `diag --config` and the log.

    Working config.yaml files fall behind the example: new keys are
    missing (so silent defaults apply) and stale ones keep overriding
    them. The loader records what it read, so both cases are visible.
    """

    path: str = ""
    exists: bool = False
    # (dotted key, value, "config.yaml" | "default")
    values: list[tuple[str, object, str]] = field(default_factory=list)
    unknown: list[str] = field(default_factory=list)
    # Entries the loader could read but not use: a switches: mapping
    # with no ip:, a per-switch key nobody implements, a timeout that
    # is not a number. Silently dropping any of those leaves an
    # operator convinced a setting is in force when it is not.
    problems: list[str] = field(default_factory=list)
    # The same for context_menu: a link with a scheme that is not
    # allowed, a placeholder nobody fills in. The item is left out of
    # the menu and the service starts; this is where it says why.
    menu_problems: list[str] = field(default_factory=list)

    @property
    def overrides(self) -> list[tuple[str, object, str]]:
        return [v for v in self.values if v[2] == "config.yaml"]

    @property
    def defaults(self) -> list[tuple[str, object, str]]:
        return [v for v in self.values if v[2] == "default"]


def _leaf_paths(node, prefix: str = "") -> list[str]:
    """Dotted paths of every scalar or list in a parsed YAML tree."""
    if not isinstance(node, dict):
        return [prefix] if prefix else []
    paths: list[str] = []
    for key, value in node.items():
        path = f"{prefix}.{key}" if prefix else str(key)
        if isinstance(value, dict) and value:
            paths.extend(_leaf_paths(value, path))
        else:
            paths.append(path)
    return paths


class _Reader:
    """Reads settings out of the parsed YAML and remembers the source."""

    def __init__(self, raw: dict):
        self._raw = raw
        self._asked: list[str] = []
        self.values: list[tuple[str, object, str]] = []

    def get(self, path: str, default, cast=None):
        self._asked.append(path)
        node = self._raw
        for part in path.split("."):
            if isinstance(node, dict) and node.get(part) is not None:
                node = node[part]
            else:
                node = _MISSING
                break
        if node is _MISSING:
            self.values.append((path, default, "default"))
            return default
        value = cast(node) if cast else node
        self.values.append((path, sanitize_report_value(value), "config.yaml"))
        return value

    def unknown_keys(self) -> list[str]:
        """Keys the file has but the loader never asked for: typos and
        settings dropped in an earlier version."""
        return [
            path
            for path in _leaf_paths(self._raw)
            if not any(
                path == asked or path.startswith(asked + ".")
                for asked in self._asked
            )
        ]


def config_path(path: Path | None = None) -> Path:
    """Which config.yaml to read: the argument, then MOONLAN_CONFIG,
    then config.yaml in the working directory."""
    if path is not None:
        return path
    from_env = os.environ.get(CONFIG_PATH_ENV)
    return Path(from_env) if from_env else DEFAULT_CONFIG_PATH


def load_config(path: Path | None = None) -> Config:
    """Reads config.yaml; missing fields get default values.

    The MOONLAN_DEMO=1 environment variable enables demo mode
    regardless of the configuration, and MOONLAN_CONFIG points at an
    alternative file.
    """
    cfg = Config()
    path = config_path(path)
    raw: dict = {}
    exists = path.exists()
    if exists:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}

    r = _Reader(raw)
    d = Config()  # the defaults every "not in the file" answer comes from

    cfg.listen_host = r.get("listen.host", d.listen_host, str)
    cfg.listen_port = r.get("listen.port", d.listen_port, int)
    cfg.listen_public_url = r.get(
        "listen.public_url", d.listen_public_url, str
    )
    cfg.listen_tls_cert = r.get("listen.tls_cert", d.listen_tls_cert, str)
    cfg.listen_tls_key = r.get("listen.tls_key", d.listen_tls_key, str)
    cfg.listen_http_redirect_port = r.get(
        "listen.http_redirect_port", d.listen_http_redirect_port, int
    )
    cfg.listen_trusted_proxies = r.get(
        "listen.trusted_proxies", d.listen_trusted_proxies, _as_str_list
    )
    cfg.listen_hsts_max_age = max(
        0, r.get("listen.hsts_max_age", d.listen_hsts_max_age, int)
    )

    raw_snmp = raw.get("snmp") if isinstance(raw.get("snmp"), dict) else {}
    global_forbidden = tuple(
        sorted(k for k in FORBIDDEN_SNMP_SECRET_KEYS if k in raw_snmp)
    )
    global_v3_explicit = frozenset(
        k
        for k in V3_CREDENTIAL_KEYS
        if k in raw_snmp and raw_snmp.get(k) is not None
    )

    cfg.snmp = SnmpConfig(
        community=r.get("snmp.community", d.snmp.community, str),
        timeout=r.get("snmp.timeout", d.snmp.timeout, int),
        retries=r.get("snmp.retries", d.snmp.retries, int),
        retries_on_break=r.get(
            "snmp.retries_on_break", d.snmp.retries_on_break, int
        ),
        host_budget_seconds=r.get(
            "snmp.host_budget_seconds", d.snmp.host_budget_seconds, int
        ),
        dead_oid_strikes=r.get(
            "snmp.dead_oid_strikes", d.snmp.dead_oid_strikes, int
        ),
        dead_oid_cooldown_scans=r.get(
            "snmp.dead_oid_cooldown_scans", d.snmp.dead_oid_cooldown_scans,
            int,
        ),
        version=r.get(
            "snmp.version", d.snmp.version, _normalize_snmp_version
        ),
        username=r.get("snmp.username", d.snmp.username, str),
        auth_protocol=r.get(
            "snmp.auth_protocol", d.snmp.auth_protocol, _normalize_protocol
        ),
        priv_protocol=r.get(
            "snmp.priv_protocol", d.snmp.priv_protocol, _normalize_protocol
        ),
        auth_key_file=r.get("snmp.auth_key_file", d.snmp.auth_key_file, str),
        auth_key_env=r.get("snmp.auth_key_env", d.snmp.auth_key_env, str),
        priv_key_file=r.get("snmp.priv_key_file", d.snmp.priv_key_file, str),
        priv_key_env=r.get("snmp.priv_key_env", d.snmp.priv_key_env, str),
    )

    global_host_snmp, snmp_problems = resolve_host_snmp(
        cfg.snmp,
        {},
        label="snmp",
        forbidden=global_forbidden,
        global_v3_explicit=global_v3_explicit,
    )
    cfg._global_host_snmp_cache = (cfg._snmp_snapshot(), global_host_snmp)

    raw_switches = r.get("switches", d.switches)
    cfg.switches, cfg.switch_snmp, switch_problems = parse_switches(
        raw_switches,
        cfg.snmp,
        global_forbidden=global_forbidden,
        global_v3_explicit=global_v3_explicit,
    )
    cfg.switch_web_scheme, web_problems = parse_switch_web(raw_switches)
    raw_routers = r.get("routers", d.routers)
    cfg.routers, cfg.router_snmp, router_problems = parse_routers(
        raw_routers,
        cfg.snmp,
        global_forbidden=global_forbidden,
        global_v3_explicit=global_v3_explicit,
    )
    config_problems = (
        snmp_problems + switch_problems + web_problems + router_problems
    )
    cfg.scan_interval_minutes = r.get(
        "scan_interval_minutes", d.scan_interval_minutes, int
    )
    cfg.ping_interval_seconds = r.get(
        "ping_interval_seconds", d.ping_interval_seconds, int
    )
    cfg.counters_interval_seconds = r.get(
        "counters_interval_seconds", d.counters_interval_seconds, int
    )
    cfg.db_path = r.get("db_path", d.db_path, str)
    cfg.unmanaged_threshold = r.get(
        "unmanaged_threshold", d.unmanaged_threshold, int
    )
    cfg.monitored_by_default = r.get(
        "monitored_by_default", d.monitored_by_default, bool
    )
    cfg.host_grace_hours = r.get("host_grace_hours", d.host_grace_hours, float)
    cfg.host_retention_days = r.get(
        "host_retention_days", d.host_retention_days, float
    )
    cfg.journal_keep_days = r.get(
        "journal_keep_days", d.journal_keep_days, float
    )
    cfg.journal_ping_keep_days = r.get(
        "journal_ping_keep_days", d.journal_ping_keep_days, float
    )
    cfg.offline_group_threshold = r.get(
        "offline_group_threshold", d.offline_group_threshold, int
    )
    cfg.trunk_group_threshold = r.get(
        "trunk_group_threshold", d.trunk_group_threshold, int
    )
    cfg.ip_confirm_hours = r.get(
        "ip_confirm_hours", d.ip_confirm_hours, float
    )
    cfg.stale_rate_hide_minutes = r.get(
        "stale_rate_hide_minutes", d.stale_rate_hide_minutes, float
    )
    cfg.layout_keep_days = r.get(
        "layout_keep_days", d.layout_keep_days, float
    )
    cfg.stale_switch_scans = r.get(
        "stale_switch_scans", d.stale_switch_scans, int
    )
    cfg.new_host_confirm_scans = r.get(
        "new_host_confirm_scans", d.new_host_confirm_scans, int
    )
    cfg.filter_suspect_macs = r.get(
        "filter_suspect_macs", d.filter_suspect_macs, bool
    )
    cfg.place_trunk_only_hosts = r.get(
        "place_trunk_only_hosts", d.place_trunk_only_hosts, bool
    )
    cfg.known_bridges = [
        entry.strip().lower()
        for entry in r.get("known_bridges", d.known_bridges, _as_str_list)
        if entry.strip()
    ]
    cfg.uplink_ports = [
        entry.strip()
        for entry in r.get("uplink_ports", d.uplink_ports, _as_str_list)
        if entry.strip()
    ]

    cfg.loop_detection = LoopDetectionConfig(
        enabled=r.get(
            "loop_detection.enabled", d.loop_detection.enabled, bool
        ),
        profiles=r.get("loop_detection.profiles", [], list),
    )

    m = d.context_menu
    web_scheme = r.get("context_menu.web_scheme", m.web_scheme, str).lower()
    menu_problems: list[str] = []
    if web_scheme not in WEB_SCHEMES:
        menu_problems.append(
            f"web_scheme {web_scheme!r} is not one of "
            f"{', '.join(WEB_SCHEMES)} — http is used"
        )
        web_scheme = "http"
    allowed, scheme_problems = menu.allowed_schemes(
        r.get("context_menu.allowed_schemes", m.allowed_schemes)
    )
    links, link_problems = menu.parse_links(
        r.get("context_menu.links", m.links), allowed
    )
    menu_problems += scheme_problems + link_problems
    cfg.context_menu = ContextMenuConfig(
        max_targets=r.get("context_menu.max_targets", m.max_targets, int),
        max_running=r.get("context_menu.max_running", m.max_running, int),
        web_scheme=web_scheme,
        allowed_schemes=sorted(allowed),
        links=links,
    )

    cfg.oui_path = r.get("oui.path", d.oui_path, str)

    th = d.traffic_history

    def _clamped_retention(
        key: str, default: float, low: float, high: float
    ) -> float:
        value = r.get(key, default, float)
        if not math.isfinite(value) or value < low or value > high:
            config_problems.append(
                f"{key} {value!r} is outside [{low:g}, {high:g}] "
                f"— using default {default:g}"
            )
            return default
        return value

    cfg.traffic_history = TrafficHistoryConfig(
        enabled=r.get("traffic_history.enabled", th.enabled, bool),
        raw_hours=_clamped_retention(
            "traffic_history.raw_hours", th.raw_hours, 1.0, 168.0
        ),
        agg_5m_days=_clamped_retention(
            "traffic_history.agg_5m_days", th.agg_5m_days, 1.0, 90.0
        ),
        agg_1h_days=_clamped_retention(
            "traffic_history.agg_1h_days", th.agg_1h_days, 1.0, 365.0
        ),
    )

    cfg.updates = UpdatesConfig(
        enabled=r.get("updates.enabled", d.updates.enabled, bool),
    )

    cfg.auth = AuthConfig(
        session_idle_hours=r.get(
            "auth.session_idle_hours", d.auth.session_idle_hours, float
        ),
        session_max_days=r.get(
            "auth.session_max_days", d.auth.session_max_days, float
        ),
    )

    t = d.thresholds
    cfg.thresholds = Thresholds(
        errors_per_minute=r.get(
            "thresholds.errors_per_minute", t.errors_per_minute, float
        ),
        error_ratio_percent=r.get(
            "thresholds.error_ratio_percent", t.error_ratio_percent, float
        ),
        discards_per_minute=r.get(
            "thresholds.discards_per_minute", t.discards_per_minute, float
        ),
        port_utilization_percent=r.get(
            "thresholds.port_utilization_percent",
            t.port_utilization_percent, float,
        ),
        port_alarm_cycles=r.get(
            "thresholds.port_alarm_cycles", t.port_alarm_cycles, int
        ),
        lag_alarm_cycles=r.get(
            "thresholds.lag_alarm_cycles", t.lag_alarm_cycles, int
        ),
        mass_down_hosts=r.get(
            "thresholds.mass_down_hosts", t.mass_down_hosts, int
        ),
        corruption_hamming_bits=r.get(
            "thresholds.corruption_hamming_bits", t.corruption_hamming_bits, int
        ),
        corruption_macs_threshold=r.get(
            "thresholds.corruption_macs_threshold",
            t.corruption_macs_threshold, int,
        ),
        stp_changes_per_cycle=r.get(
            "thresholds.stp_changes_per_cycle", t.stp_changes_per_cycle, int
        ),
        flaps_per_window=r.get(
            "thresholds.flaps_per_window", t.flaps_per_window, int
        ),
        flap_window_minutes=r.get(
            "thresholds.flap_window_minutes", t.flap_window_minutes, float
        ),
    )

    n = d.notifications
    cfg.notifications = NotificationsConfig(
        cooldown_seconds=r.get(
            "notifications.cooldown_seconds", n.cooldown_seconds, int
        ),
        flap_count=r.get("notifications.flap_count", n.flap_count, int),
        flap_window_seconds=r.get(
            "notifications.flap_window_seconds", n.flap_window_seconds, int
        ),
        flap_quiet_seconds=r.get(
            "notifications.flap_quiet_seconds", n.flap_quiet_seconds, int
        ),
        language=r.get("notifications.language", n.language, str),
        email=EmailConfig(
            enabled=r.get("notifications.email.enabled", n.email.enabled, bool),
            smtp_host=r.get(
                "notifications.email.smtp_host", n.email.smtp_host, str
            ),
            smtp_port=r.get(
                "notifications.email.smtp_port", n.email.smtp_port, int
            ),
            starttls=r.get(
                "notifications.email.starttls", n.email.starttls, bool
            ),
            username=r.get(
                "notifications.email.username", n.email.username, str
            ),
            password=r.get(
                "notifications.email.password", n.email.password, str
            ),
            mail_from=r.get(
                "notifications.email.mail_from", n.email.mail_from, str
            ),
            mail_to=r.get(
                "notifications.email.mail_to", n.email.mail_to, _as_str_list
            ),
        ),
        telegram=TelegramConfig(
            enabled=r.get(
                "notifications.telegram.enabled", n.telegram.enabled, bool
            ),
            bot_token=r.get(
                "notifications.telegram.bot_token", n.telegram.bot_token, str
            ),
            chat_ids=r.get(
                "notifications.telegram.chat_ids", n.telegram.chat_ids,
                _as_str_list,
            ),
            api_url=r.get(
                "notifications.telegram.api_url", n.telegram.api_url, str
            ),
        ),
        syslog=SyslogConfig(
            enabled=r.get(
                "notifications.syslog.enabled", n.syslog.enabled, bool
            ),
            host=r.get("notifications.syslog.host", n.syslog.host, str),
            port=r.get("notifications.syslog.port", n.syslog.port, int),
        ),
    )

    # Routing is read per alarm type, so a misspelled type shows up as
    # an unknown key instead of quietly never matching anything
    for alarm_type, channels in DEFAULT_ALARM_NOTIFY.items():
        cfg.alarm_notify[alarm_type] = r.get(
            f"alarm_notify.{alarm_type}", list(channels), _as_str_list
        )

    cfg.report = ConfigReport(
        path=str(path.resolve() if exists else path), exists=exists,
        values=r.values,
        unknown=r.unknown_keys(),
        problems=config_problems,
        menu_problems=menu_problems,
    )

    if os.environ.get("MOONLAN_DEMO") == "1":
        cfg.demo = True

    return cfg
