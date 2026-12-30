"""SQLite storage: hosts and the event journal.

Plain sqlite3, no ORM. All methods are synchronous; call them from
async code via asyncio.to_thread. A single connection is shared between
threads (check_same_thread=False), access is serialized with a Lock.
"""

from __future__ import annotations

import logging
import os
import sqlite3
import threading
import time
from collections.abc import Callable, Iterable
from contextlib import contextmanager
from pathlib import Path

from .auth import name_key

log = logging.getLogger(__name__)

DEFAULT_DB_PATH = Path("moonlan.db")


# Keys per account (v0.7.6): enough for a key on the ring, one in the
# drawer and the phones; a list nobody can review is not a list
PASSKEYS_MAX = 10


class AccountError(Exception):
    """An account change refused, with a code the caller words:
    "exists", "unknown", "last_admin"; for keys "too_many_keys",
    "key_exists", "unknown_key" and "last_factor"."""

    def __init__(self, code: str, name: str = ""):
        super().__init__(f"{code}: {name}" if name else code)
        self.code = code
        self.name = name

_SCHEMA = """
CREATE TABLE IF NOT EXISTS hosts (
    mac        TEXT PRIMARY KEY,          -- lowercase, colon-separated
    ip         TEXT DEFAULT '',
    name       TEXT DEFAULT '',           -- from reverse DNS
    switch_ip  TEXT DEFAULT '',
    port       TEXT DEFAULT '',
    first_seen REAL NOT NULL,             -- unix time
    last_seen  REAL NOT NULL,             -- last seen in FDB
    last_ping_ok REAL DEFAULT 0,          -- last successful ping
    ping_up    INTEGER DEFAULT 0,         -- 1 = replying right now
    vlan       INTEGER DEFAULT 0,         -- PVID of the port the host is on
    monitored  INTEGER DEFAULT 0,         -- 1 = host_down alarms wanted
    last_arp   REAL DEFAULT 0,            -- last seen in a router's ARP table
    ip_confirmed REAL DEFAULT 0,          -- when ARP last tied this IP to this MAC
    seen_count INTEGER DEFAULT 0,         -- polls this MAC was in an FDB
    confirmed  INTEGER DEFAULT 0,         -- 1 = real enough to go on the map
    -- a damaged copy of this address, confirmed before v0.8.5 held
    -- copies back: off the map, deleted at the next daily cleanup
    corrupt_of TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS journal (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    ts      REAL NOT NULL,
    event   TEXT NOT NULL,                -- 'new_mac' | 'host_down' | 'host_up'
                                          -- | 'alarm_raised' | 'alarm_cleared'
    mac     TEXT NOT NULL,                -- alarm events store the subject here
    details TEXT DEFAULT '',
    -- Who did it, for what a person does: pins, releases, a reset, a
    -- cleared alarm, a sign-in. '' for what MoonLan did itself (and for
    -- everything while sign-in is off); "@console" for what was done
    -- with python -m moonlan.users on the server.
    user    TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS lldp_neighbors (
    switch_ip  TEXT NOT NULL,             -- the polled switch
    local_port TEXT NOT NULL,             -- its port, by name
    chassis_id TEXT NOT NULL,             -- normalized MAC where possible
    port_id    TEXT DEFAULT '',           -- the neighbour's own port id
    port_desc  TEXT DEFAULT '',
    sys_name   TEXT DEFAULT '',
    sys_desc   TEXT DEFAULT '',
    capabilities TEXT DEFAULT '',         -- comma separated, '' = no TLV
    mgmt_ip    TEXT DEFAULT '',
    first_seen REAL NOT NULL,
    last_seen  REAL NOT NULL,
    PRIMARY KEY (switch_ip, local_port, chassis_id)
);
CREATE TABLE IF NOT EXISTS bridges (
    chassis_id TEXT PRIMARY KEY,          -- a switch nobody polls
    sys_name   TEXT DEFAULT '',
    sys_desc   TEXT DEFAULT '',
    mgmt_ip    TEXT DEFAULT '',
    switch_ip  TEXT DEFAULT '',           -- where it is currently seen
    port       TEXT DEFAULT '',
    capabilities TEXT DEFAULT '',
    first_seen REAL NOT NULL,
    last_seen  REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS layout (
    -- Where a node sits on the map. The key is the node id the
    -- topology already builds out of what the device IS — sw:<ip>,
    -- host:<mac>, bridge:<chassis id> — and not out of anything a
    -- person typed.
    --
    -- Four of those ids carry a port NAME (pseudo:, trunk:, offline:,
    -- external:), so renaming a port in the switch's firmware orphans
    -- that row. It breaks safely: the node simply comes back without a
    -- saved position, and the old row is cleaned up by age. Worth
    -- knowing before somebody goes looking for the bug.
    node_id    TEXT PRIMARY KEY,
    x          REAL NOT NULL,
    y          REAL NOT NULL,
    pinned     INTEGER DEFAULT 0,          -- 1 = pinned by hand, physics off
    updated_at REAL NOT NULL,
    -- Set on a row that is not a position but an offset: x and y are
    -- relative to this pinned node, which the node hangs off directly.
    -- Absolute rows (the pinned ones) leave it empty.
    anchor     TEXT DEFAULT NULL
);
CREATE TABLE IF NOT EXISTS users (
    -- The people who sign in to the map (v0.7.4). While no enabled
    -- admin is in here, sign-in is off and the map is open to all, as
    -- it was before.
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    name         TEXT NOT NULL,             -- as typed when created
    name_key     TEXT NOT NULL UNIQUE,      -- casefold(name): "Anton" is "anton"
    role         TEXT NOT NULL,             -- viewer | user | admin
    password     TEXT NOT NULL,             -- scrypt$n$r$p$salt$hash
    totp_secret  TEXT DEFAULT '',           -- base32; '' = none bound
    totp_enabled INTEGER DEFAULT 0,
    -- A secret shown in the browser and not yet confirmed with a code
    -- from it: a mistake while scanning must not lock anybody out
    totp_pending TEXT DEFAULT '',
    totp_last_step INTEGER DEFAULT 0,       -- last 30 s step accepted: a code works once
    recovery     TEXT DEFAULT '',           -- hashes of unused recovery codes, one per line
    must_change  INTEGER DEFAULT 0,         -- 1 = a new password before anything else
    disabled     INTEGER DEFAULT 0,
    locked_until REAL DEFAULT 0,            -- too many wrong passwords in a row
    created_at   REAL NOT NULL,
    last_login   REAL DEFAULT 0,
    -- What a key keeps to say whose it is (v0.7.6): 32 random bytes,
    -- made at the first key. Not the name — a key shows its handle to
    -- whoever holds it — and not the row id, which is only a counter.
    webauthn_user_id BLOB DEFAULT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    -- Signed-in browsers. The cookie carries a random token and this
    -- table only its SHA-256: a copy of the database signs nobody in.
    token_hash    TEXT PRIMARY KEY,
    user_id       INTEGER NOT NULL,
    created_at    REAL NOT NULL,
    last_seen     REAL NOT NULL,
    second_factor INTEGER DEFAULT 0,        -- 1 = a TOTP or recovery code was given
    address       TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS sessions_user ON sessions (user_id);
CREATE TABLE IF NOT EXISTS passkeys (
    -- Keys a person signs in with (v0.7.6): passkeys and security keys.
    -- Only the public halves are kept: a copy of the database signs
    -- nobody in.
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id       INTEGER NOT NULL,
    credential_id BLOB NOT NULL UNIQUE,     -- the key's id for this credential
    public_key    BLOB NOT NULL,            -- COSE_Key, CBOR-encoded
    sign_count    INTEGER DEFAULT 0,        -- the key's counter at its last use
    aaguid        TEXT DEFAULT '',          -- the model, if the key says
    transports    TEXT DEFAULT '',          -- usb,nfc,ble,hybrid,internal: hints for the browser
    discoverable  INTEGER DEFAULT NULL,     -- credProps.rk: 1 kept on the key, 0 not, NULL unknown
    user_verified INTEGER DEFAULT 0,        -- a PIN or a finger when it was added
    passwordless  INTEGER DEFAULT 0,        -- 1 may sign in alone; 0 only after the password
    label         TEXT DEFAULT '',
    created_at    REAL NOT NULL,
    last_used     REAL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS passkeys_user ON passkeys (user_id);
CREATE TABLE IF NOT EXISTS alarms (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    type TEXT NOT NULL,        -- host_down|switch_down|port_errors|port_util|new_mac
    subject TEXT NOT NULL,     -- mac / switch_ip / switch_ip:port
    severity TEXT NOT NULL,    -- info|warning|critical
    message TEXT DEFAULT '',
    ts_raised REAL NOT NULL,
    ts_cleared REAL DEFAULT 0, -- 0 = active
    notified INTEGER DEFAULT 0
);
-- Every open map asks "when was the layout last reset?" every thirty
-- seconds, and the journal only grows
CREATE INDEX IF NOT EXISTS journal_event_ts ON journal (event, ts);
-- A name and a note a person gave a node (v0.8.0), by the node id the
-- layout uses. Never deleted by MoonLan: what is written here is known
-- nowhere else. A note whose node is gone is counted in scans
-- (missing_scans) and dated (missing_since); `seen_at` is the last
-- scan the node was there, NULL for an import whose device has not
-- been found yet.
CREATE TABLE IF NOT EXISTS notes (
    node_id       TEXT PRIMARY KEY,
    label         TEXT DEFAULT '',
    note          TEXT DEFAULT '',
    source        TEXT DEFAULT 'manual',   -- manual | import
    updated_at    REAL NOT NULL,
    updated_by    TEXT DEFAULT '',
    missing_since REAL DEFAULT NULL,
    missing_scans INTEGER DEFAULT 0,
    seen_at       REAL DEFAULT NULL
);
-- Settings changed from the page (v0.8.4): what the map shows and how
-- alarms rise. No row — the default (moonlan/settings.py); the value
-- is JSON. updated_by is the account, or "config.yaml" for a value
-- moved from the file at a start.
CREATE TABLE IF NOT EXISTS settings (
    key        TEXT PRIMARY KEY,
    value      TEXT,
    updated_at REAL,
    updated_by TEXT
);
-- A person's own notifications (v0.8.4), beside the accounts: one row
-- per account and channel, and only once the address is confirmed —
-- an address nobody confirmed is not in here and gets nothing.
CREATE TABLE IF NOT EXISTS subscriptions (
    user_id      INTEGER NOT NULL,
    channel      TEXT NOT NULL,            -- email | telegram
    address      TEXT NOT NULL,            -- the email, or the Telegram chat id
    confirmed_at REAL NOT NULL,
    enabled      INTEGER DEFAULT 1,
    -- JSON list of alarm types; NULL — as the shared table says for
    -- this channel, and following it when an administrator changes it
    alarm_types  TEXT DEFAULT NULL,
    -- "en" | "ru"; NULL — as the shared channels (v0.8.15)
    lang         TEXT DEFAULT NULL,
    PRIMARY KEY (user_id, channel)
);
-- …and what waits to be confirmed: an email's code or a Telegram
-- link's key, as a hash only. One per account and channel.
CREATE TABLE IF NOT EXISTS subscription_codes (
    user_id    INTEGER NOT NULL,
    channel    TEXT NOT NULL,
    address    TEXT DEFAULT '',            -- the email being confirmed
    secret     TEXT NOT NULL,              -- salt$sha256 of a code; sha256 of a key
    expires_at REAL NOT NULL,
    attempts   INTEGER DEFAULT 0,          -- wrong codes so far
    lang       TEXT DEFAULT 'en',          -- of the page that asked: the bot answers in it
    created_at REAL NOT NULL,
    refused    TEXT DEFAULT '',            -- "group": the link was opened in a group
    PRIMARY KEY (user_id, channel)
);
-- Port traffic history (v0.9.0): raw samples at the counters cycle step
-- plus 5-minute (tier=300) and 1-hour (tier=3600) avg/max rollups.
CREATE TABLE IF NOT EXISTS traffic_raw (
    device_ip TEXT NOT NULL,
    port      TEXT NOT NULL,
    ts        INTEGER NOT NULL,
    rx_bps    INTEGER,
    tx_bps    INTEGER,
    PRIMARY KEY (device_ip, port, ts)
);
CREATE INDEX IF NOT EXISTS idx_traffic_raw_ts ON traffic_raw (ts);
CREATE TABLE IF NOT EXISTS traffic_rollup (
    tier      INTEGER NOT NULL,
    device_ip TEXT NOT NULL,
    port      TEXT NOT NULL,
    bucket_ts INTEGER NOT NULL,
    rx_sum    INTEGER NOT NULL DEFAULT 0,
    rx_count  INTEGER NOT NULL DEFAULT 0,
    rx_max    INTEGER,
    tx_sum    INTEGER NOT NULL DEFAULT 0,
    tx_count  INTEGER NOT NULL DEFAULT 0,
    tx_max    INTEGER,
    PRIMARY KEY (tier, device_ip, port, bucket_ts)
);
CREATE INDEX IF NOT EXISTS idx_traffic_rollup_tier_ts
    ON traffic_rollup (tier, bucket_ts);
-- Small internal key/value store (v0.9.0), e.g. anonymous install_id.
-- Kept separate from `settings` so unknown keys never warn in #security.
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def _silent(*_args) -> None:
    pass


class Database:
    """SQLite with room for a second process.

    The service runs out of the project directory and development
    happens in the same one, so a `diag` run, a test or a demo start
    regularly opens the same file. With the default rollback journal a
    reader blocks the writer and a five-second wait fails outright, so
    an experiment on the side would hand the running service
    `database is locked`. WAL lets readers and the writer coexist, and
    a ten-second busy timeout turns a genuine collision into a pause
    rather than an error.
    """

    def __init__(self, path: Path | str = DEFAULT_DB_PATH):
        self.path = str(path)
        self._conn = sqlite3.connect(
            self.path, check_same_thread=False, timeout=10
        )
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock, self._conn:
            if self.path != ":memory:":
                # WAL is a property of the file and survives; setting it
                # on an in-memory database is meaningless
                mode = self._conn.execute(
                    "PRAGMA journal_mode=WAL"
                ).fetchone()[0]
                if mode.lower() != "wal":
                    log.warning(
                        "Could not switch %s to WAL (journal_mode=%s): a "
                        "second process opening this database may block "
                        "the service", self.path, mode,
                    )
            self._conn.execute("PRAGMA busy_timeout=5000")
            # A new database gets the newest tables from _SCHEMA and the
            # rest from _migrate, which then has nothing to report: its
            # lines are for a database brought up to date (v0.8.16, now
            # that they reach the log)
            new = not self._conn.execute(
                "SELECT 1 FROM sqlite_master LIMIT 1"
            ).fetchone()
            self._conn.executescript(_SCHEMA)
            self._migrate(say=_silent if new else log.info)

    def _migrate(self, say=log.info) -> None:
        """Brings an old database up to date: adds missing columns."""
        columns = {
            row[1] for row in self._conn.execute("PRAGMA table_info(hosts)")
        }
        if "vlan" not in columns:
            self._conn.execute(
                "ALTER TABLE hosts ADD COLUMN vlan INTEGER DEFAULT 0"
            )
            say("DB migration: added hosts.vlan column")
        if "monitored" not in columns:
            self._conn.execute(
                "ALTER TABLE hosts ADD COLUMN monitored INTEGER DEFAULT 0"
            )
            say("DB migration: added hosts.monitored column")
        if "last_arp" not in columns:
            self._conn.execute(
                "ALTER TABLE hosts ADD COLUMN last_arp REAL DEFAULT 0"
            )
            say("DB migration: added hosts.last_arp column")
        if "ip_confirmed" not in columns:
            self._conn.execute(
                "ALTER TABLE hosts ADD COLUMN ip_confirmed REAL DEFAULT 0"
            )
            say("DB migration: added hosts.ip_confirmed column")
        if "seen_count" not in columns:
            self._conn.execute(
                "ALTER TABLE hosts ADD COLUMN seen_count INTEGER DEFAULT 0"
            )
            # Everything already in the database has been seen at least
            # once; anything with an IP or an FDB sighting is a device
            # the operator has been looking at, not a fresh guess.
            self._conn.execute(
                "UPDATE hosts SET seen_count = 1 "
                "WHERE ip <> '' OR last_seen > 0"
            )
            say("DB migration: added hosts.seen_count column")
        if "confirmed" not in columns:
            self._conn.execute(
                "ALTER TABLE hosts ADD COLUMN confirmed INTEGER DEFAULT 0"
            )
            self._conn.execute(
                "UPDATE hosts SET confirmed = 1 WHERE ip <> '' OR last_seen > 0"
            )
            say("DB migration: added hosts.confirmed column")
        if "corrupt_of" not in columns:
            self._conn.execute(
                "ALTER TABLE hosts ADD COLUMN corrupt_of TEXT DEFAULT ''"
            )
            say("DB migration: added hosts.corrupt_of column")
        # An IP belongs to exactly one MAC. Stale ARP pairs (a device
        # changed its MAC, DHCP reassigned the address) used to leave
        # the same IP on several host rows, and then one unreachable
        # address tripped the mass-outage threshold all by itself.
        freed = self._dedupe_ips()
        if freed:
            say(
                "DB migration: cleared duplicate IPs on %d host records", freed
            )
        self._conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_hosts_ip "
            "ON hosts(ip) WHERE ip <> ''"
        )
        layout_columns = {
            row[1] for row in self._conn.execute("PRAGMA table_info(layout)")
        }
        if "anchor" not in layout_columns:
            self._conn.execute(
                "ALTER TABLE layout ADD COLUMN anchor TEXT DEFAULT NULL"
            )
            say("DB migration: added layout.anchor column")
        journal_columns = {
            row[1] for row in self._conn.execute("PRAGMA table_info(journal)")
        }
        if "user" not in journal_columns:
            self._conn.execute(
                "ALTER TABLE journal ADD COLUMN user TEXT DEFAULT ''"
            )
            say("DB migration: added journal.user column")
        # the language of one's own notifications (v0.8.15): the code
        # had it, the subscription lost it at the confirmation
        subscription_columns = {
            row[1] for row in self._conn.execute(
                "PRAGMA table_info(subscriptions)")
        }
        if "lang" not in subscription_columns:
            self._conn.execute(
                "ALTER TABLE subscriptions ADD COLUMN lang TEXT DEFAULT NULL"
            )
            say("DB migration: added subscriptions.lang column")
        # The journal's filters (v0.8.6) read one event at a time, newest
        # first: (event, ts) orders a group's rows by time, and these
        # pages go by id
        indexed = {
            row[1] for row in self._conn.execute("PRAGMA index_list(journal)")
        }
        if "journal_event_id" not in indexed:
            self._conn.execute(
                "CREATE INDEX journal_event_id ON journal (event, id)"
            )
            say("DB migration: added the journal (event, id) index")
        # The last full reading of every switch (v0.8.7): one row each,
        # replaced after every full poll. A restart used to start from
        # nothing, and a switch that then never finished a poll was
        # simply gone from the map.
        tables = {
            row[0] for row in self._conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        if "switch_readings" not in tables:
            self._conn.execute(
                "CREATE TABLE switch_readings ("
                " ip        TEXT PRIMARY KEY,"
                " polled_at REAL,"
                " format    INTEGER,"
                " version   TEXT,"
                " data      TEXT)"
            )
            say("DB migration: added the switch_readings table")
        if "traffic_raw" not in tables:
            self._conn.execute(
                "CREATE TABLE traffic_raw ("
                " device_ip TEXT NOT NULL,"
                " port      TEXT NOT NULL,"
                " ts        INTEGER NOT NULL,"
                " rx_bps    INTEGER,"
                " tx_bps    INTEGER,"
                " PRIMARY KEY (device_ip, port, ts))"
            )
            say("DB migration: added the traffic_raw table")
        raw_indexes = {
            row[1] for row in self._conn.execute("PRAGMA index_list(traffic_raw)")
        }
        if "idx_traffic_raw_ts" not in raw_indexes:
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_traffic_raw_ts "
                "ON traffic_raw (ts)"
            )
            say("DB migration: added idx_traffic_raw_ts index")
        if "traffic_rollup" not in tables:
            self._conn.execute(
                "CREATE TABLE traffic_rollup ("
                " tier      INTEGER NOT NULL,"
                " device_ip TEXT NOT NULL,"
                " port      TEXT NOT NULL,"
                " bucket_ts INTEGER NOT NULL,"
                " rx_sum    INTEGER NOT NULL DEFAULT 0,"
                " rx_count  INTEGER NOT NULL DEFAULT 0,"
                " rx_max    INTEGER,"
                " tx_sum    INTEGER NOT NULL DEFAULT 0,"
                " tx_count  INTEGER NOT NULL DEFAULT 0,"
                " tx_max    INTEGER,"
                " PRIMARY KEY (tier, device_ip, port, bucket_ts))"
            )
            say("DB migration: added the traffic_rollup table")
        rollup_indexes = {
            row[1] for row in self._conn.execute("PRAGMA index_list(traffic_rollup)")
        }
        if "idx_traffic_rollup_tier_ts" not in rollup_indexes:
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_traffic_rollup_tier_ts "
                "ON traffic_rollup (tier, bucket_ts)"
            )
            say("DB migration: added idx_traffic_rollup_tier_ts index")
        if "meta" not in tables:
            self._conn.execute(
                "CREATE TABLE meta ("
                " key   TEXT PRIMARY KEY,"
                " value TEXT NOT NULL)"
            )
            say("DB migration: added the meta table")
        user_columns = {
            row[1] for row in self._conn.execute("PRAGMA table_info(users)")
        }
        for column, kind in (
            ("totp_pending", "TEXT DEFAULT ''"),
            ("totp_last_step", "INTEGER DEFAULT 0"),
            ("locked_until", "REAL DEFAULT 0"),
            ("webauthn_user_id", "BLOB DEFAULT NULL"),
        ):
            if column not in user_columns:
                self._conn.execute(
                    f"ALTER TABLE users ADD COLUMN {column} {kind}"
                )
                say("DB migration: added users.%s column", column)

    def _dedupe_ips(self) -> int:
        """Leaves each non-empty IP on its most recently seen host only."""
        cur = self._conn.execute(
            "UPDATE hosts SET ip = '' WHERE ip <> '' AND mac <> ("
            "  SELECT h2.mac FROM hosts h2 WHERE h2.ip = hosts.ip"
            "  ORDER BY MAX(h2.last_seen, COALESCE(h2.last_arp, 0)) DESC,"
            "           h2.mac LIMIT 1)"
        )
        return cur.rowcount

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # ---------- hosts ----------

    def upsert_hosts(
        self, hosts: list[dict], confirm_scans: int = 1,
        hold: set[str] | None = None,
        vouched: set[str] | None = None,
    ) -> list[str]:
        """Updates hosts after an FDB poll; returns the MACs CONFIRMED now.

        seen_count counts the polls a MAC was present in some MAC table
        — once per call, since one call is one poll. A MAC becomes a
        device (and gets its new_mac journal event) only after
        confirm_scans sightings, or at once if ARP already gave it an
        IP. A damaged frame invents an address that is gone by the next
        poll; making it wait costs nothing and keeps those out of the
        map, the journal and the alarms.

        hold are MACs that must not be confirmed by sightings however
        many they accumulate — the ones that look like damaged copies
        of a real address. An IP still confirms them: ARP answers come
        back only from a device that exists.

        A host marked `approximate` was placed on a trunk by guesswork
        because nothing better was available. Its sighting is recorded,
        but it does NOT overwrite a location the database already
        holds: doing so replaced "access-sw-2 port 1/3", which was true, with
        "core-sw Gi0/3", which was a guess — and the guess then became
        what the next scan remembered.

        vouched are MACs a router of `routers:` reports as its own
        (v0.8.11): confirmed at once, the way an IP confirms, and
        quietly — no new_mac and not in what this returns. A router's
        interface is not a new device in the network.
        """
        now = time.time()
        hold = hold or set()
        vouched = vouched or set()
        confirmed: list[str] = []
        with self._lock, self._conn:
            for h in hosts:
                if h.get("approximate"):
                    cur = self._conn.execute(
                        "UPDATE hosts SET last_seen = ?, "
                        "seen_count = seen_count + 1, "
                        "switch_ip = CASE WHEN switch_ip = '' THEN ? "
                        "ELSE switch_ip END, "
                        "port = CASE WHEN port = '' THEN ? ELSE port END "
                        "WHERE mac = ?",
                        (now, h["switch"], h["port"], h["mac"]),
                    )
                else:
                    cur = self._conn.execute(
                        "UPDATE hosts SET last_seen = ?, switch_ip = ?, "
                        "port = ?, vlan = ?, seen_count = seen_count + 1 "
                        "WHERE mac = ?",
                        (now, h["switch"], h["port"], h.get("vlan", 0),
                         h["mac"]),
                    )
                if cur.rowcount == 0:
                    self._conn.execute(
                        "INSERT INTO hosts (mac, switch_ip, port, vlan, "
                        "first_seen, last_seen, seen_count) "
                        "VALUES (?, ?, ?, ?, ?, ?, 1)",
                        (h["mac"], h["switch"], h["port"], h.get("vlan", 0), now, now),
                    )
                row = self._conn.execute(
                    "SELECT seen_count, ip, confirmed FROM hosts WHERE mac = ?",
                    (h["mac"],),
                ).fetchone()
                if row["confirmed"]:
                    continue
                if h["mac"] in vouched:
                    self._conn.execute(
                        "UPDATE hosts SET confirmed = 1 WHERE mac = ?",
                        (h["mac"],),
                    )
                    continue
                if row["ip"]:
                    pass  # ARP vouches for it whatever else is true
                elif h["mac"] in hold or row["seen_count"] < confirm_scans:
                    continue
                self._confirm(h["mac"], now, f"{h['switch']} / {h['port']}")
                confirmed.append(h["mac"])
        for mac in confirmed:
            log.info("New MAC address: %s", mac)
        return confirmed

    def _confirm(self, mac: str, ts: float, details: str) -> None:
        """Marks a MAC real and journals it (call inside the lock)."""
        self._conn.execute(
            "UPDATE hosts SET confirmed = 1 WHERE mac = ?", (mac,)
        )
        self._conn.execute(
            "INSERT INTO journal (ts, event, mac, details) VALUES (?, ?, ?, ?)",
            (ts, "new_mac", mac, details),
        )

    def vouch_for(self, macs, held_after: int) -> list[dict]:
        """MACs a router reports as its own, released from what the
        damaged-copy rules did to them (v0.8.11): the mark of a copy is
        cleared, and a record still unconfirmed is confirmed — quietly,
        as upsert_hosts confirms `vouched`.

        Returns what was released, {mac, was, sample}: was "copy" for a
        record marked as a copy of `sample`, "held" for one seen in at
        least `held_after` polls and still unconfirmed — held back as a
        possible copy — and "new" for one simply seen too few times.
        """
        macs = sorted(set(macs))
        released: list[dict] = []
        if not macs:
            return released
        with self._lock, self._conn:
            for start in range(0, len(macs), 500):
                chunk = macs[start:start + 500]
                marks = ",".join("?" for _ in chunk)
                rows = self._conn.execute(
                    "SELECT mac, corrupt_of, confirmed, seen_count "
                    f"FROM hosts WHERE mac IN ({marks}) AND "
                    "(corrupt_of <> '' OR confirmed = 0)",
                    chunk,
                ).fetchall()
                for row in rows:
                    if row["corrupt_of"]:
                        was = "copy"
                    elif row["seen_count"] >= held_after:
                        was = "held"
                    else:
                        was = "new"
                    released.append({
                        "mac": row["mac"], "was": was,
                        "sample": row["corrupt_of"] or "",
                    })
                    self._conn.execute(
                        "UPDATE hosts SET corrupt_of = '', confirmed = 1 "
                        "WHERE mac = ?", (row["mac"],),
                    )
        return released

    def confirm_hosts_with_ip(self) -> list[str]:
        """Confirms unconfirmed hosts ARP has given an IP.

        An address that answers ARP belongs to a device that exists —
        there is nothing to wait for. Called after the ARP pass, so a
        real newcomer reaches the map on its very first poll.
        """
        now = time.time()
        with self._lock, self._conn:
            rows = self._conn.execute(
                "SELECT mac, ip, switch_ip, port FROM hosts "
                "WHERE confirmed = 0 AND ip <> ''"
            ).fetchall()
            for row in rows:
                self._confirm(
                    row["mac"], now,
                    row["ip"] or f"{row['switch_ip']} / {row['port']}",
                )
        for row in rows:
            log.info("New MAC address: %s (%s, confirmed by ARP)",
                     row["mac"], row["ip"])
        return [row["mac"] for row in rows]

    def unconfirmed_macs(self) -> set[str]:
        """MACs stored but not yet accepted as devices."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT mac FROM hosts WHERE confirmed = 0"
            ).fetchall()
        return {row["mac"] for row in rows}

    def projected_unconfirmed(
        self, fdb_macs: set[str], confirm_scans: int
    ) -> set[str]:
        """Which of the MACs in this poll will still be unconfirmed
        after it — the same verdict upsert_hosts is about to reach.

        The topology needs the answer BEFORE the hosts are written, so
        that unconfirmed addresses take part in neither the map nor the
        per-port device counts.
        """
        if confirm_scans <= 1:
            return set()
        rows: dict[str, sqlite3.Row] = {}
        macs = list(fdb_macs)
        with self._lock:
            # SQLite has a finite parameter limit. Small batches keep the
            # query bounded while still avoiding a full inventory scan.
            for start in range(0, len(macs), 500):
                chunk = macs[start:start + 500]
                placeholders = ",".join("?" for _ in chunk)
                rows.update(
                    (row["mac"], row)
                    for row in self._conn.execute(
                        "SELECT mac, seen_count, ip, confirmed "
                        f"FROM hosts WHERE mac IN ({placeholders})",
                        chunk,
                    ).fetchall()
                )
        pending: set[str] = set()
        for mac in fdb_macs:
            row = rows.get(mac)
            if row is None:
                pending.add(mac)  # brand new: seen_count becomes 1
            elif not row["confirmed"] and not row["ip"] and (
                row["seen_count"] + 1 < confirm_scans
            ):
                pending.add(mac)
        return pending

    def set_ips(
        self, mac_to_ip: dict[str, str], create_missing: bool = False
    ) -> int:
        """Applies ARP data (MAC -> IP); returns the number of hosts created.

        An IP ends up on exactly one MAC: the address is taken away
        from its previous owner first, so the later ARP entry wins
        (the merged ARP table is iterated in source order), and
        ip_confirmed records that ARP still ties the two together. With
        create_missing, MACs that are in ARP but on no switch port are
        stored with an empty switch_ip — the "not on map" inventory;
        their last_seen stays 0 (never seen in an FDB) and last_arp
        carries their liveness instead.
        """
        now = time.time()
        created = 0
        with self._lock, self._conn:
            for mac, ip in mac_to_ip.items():
                if not ip:
                    continue
                self._conn.execute(
                    "UPDATE hosts SET ip = '' WHERE ip = ? AND mac <> ?",
                    (ip, mac),
                )
                # an address that answers ARP is a device, whatever it
                # looked like a copy of
                cur = self._conn.execute(
                    "UPDATE hosts SET ip = ?, last_arp = ?, ip_confirmed = ?, "
                    "corrupt_of = '' WHERE mac = ?",
                    (ip, now, now, mac),
                )
                if cur.rowcount == 0 and create_missing:
                    self._conn.execute(
                        "INSERT INTO hosts (mac, ip, switch_ip, port, "
                        "first_seen, last_seen, last_arp, ip_confirmed) "
                        "VALUES (?, ?, '', '', ?, 0, ?, ?)",
                        (mac, ip, now, now, now),
                    )
                    created += 1
        return created

    def set_ip_confirmed(self, mac: str, ts: float) -> None:
        """Overrides when ARP last confirmed the host's IP (demo seeding)."""
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE hosts SET ip_confirmed = ? WHERE mac = ?", (ts, mac)
            )

    def seed_host(
        self, mac: str, switch_ip: str, port: str, vlan: int, *,
        first_seen: float, last_seen: float, seen_count: int,
    ) -> None:
        """Writes a confirmed host record as an older version left it,
        with no journal entry of its own (demo seeding)."""
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO hosts (mac, switch_ip, port, vlan, "
                "first_seen, last_seen, seen_count, confirmed) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, 1)",
                (mac, switch_ip, port, vlan, first_seen, last_seen,
                 seen_count),
            )

    def set_last_seen(self, mac: str, ts: float) -> None:
        """Overrides when the host was last seen in an FDB (demo seeding)."""
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE hosts SET last_seen = ? WHERE mac = ?", (ts, mac)
            )

    def set_last_arp(self, mac: str, ts: float) -> None:
        """Overrides when ARP last showed the host (demo seeding)."""
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE hosts SET last_arp = ? WHERE mac = ?", (ts, mac)
            )

    def release_ip(self, mac: str, ts: float, note: str = "") -> bool:
        """Takes the IP away from a host and logs it.

        A host whose MAC no longer appears in any MAC table and whose
        address ARP stopped confirming must not keep pinging that
        address: another device may hold it now, and its replies would
        make the dead record look alive.
        """
        with self._lock, self._conn:
            row = self._conn.execute(
                "SELECT ip FROM hosts WHERE mac = ? AND ip != ''", (mac,)
            ).fetchone()
            if row is None:
                return False
            self._conn.execute(
                "UPDATE hosts SET ip = '', ip_confirmed = 0, ping_up = 0 "
                "WHERE mac = ?",
                (mac,),
            )
            self._conn.execute(
                "INSERT INTO journal (ts, event, mac, details) VALUES (?, ?, ?, ?)",
                (ts, "ip_released", mac, f"{row['ip']} {note}".strip()),
            )
        return True

    def delete_hosts(self, macs: list[str]) -> int:
        """Removes host records outright (invalid MACs left by old scans)."""
        if not macs:
            return 0
        with self._lock, self._conn:
            cur = self._conn.executemany(
                "DELETE FROM hosts WHERE mac = ?", [(m,) for m in macs]
            )
        return cur.rowcount

    def mark_copies(self, sample: str, macs: list[str]) -> int:
        """Marks confirmed records as damaged copies of `sample`; returns
        how many were marked. They stay in the table until the next
        cleanup (delete_copies), off the map meanwhile."""
        if not macs:
            return 0
        with self._lock, self._conn:
            cur = self._conn.executemany(
                "UPDATE hosts SET corrupt_of = ? "
                "WHERE mac = ? AND corrupt_of = '' AND ip = ''",
                [(sample, mac) for mac in macs],
            )
        return cur.rowcount

    def delete_copies(self) -> int:
        """Removes every record marked as a damaged copy."""
        with self._lock, self._conn:
            cur = self._conn.execute(
                "DELETE FROM hosts WHERE corrupt_of <> ''"
            )
        return cur.rowcount

    def purge_old_hosts(self, cutoff: float) -> int:
        """Deletes hosts not seen — in any FDB or ARP table — since cutoff."""
        with self._lock, self._conn:
            cur = self._conn.execute(
                "DELETE FROM hosts WHERE "
                "MAX(last_seen, COALESCE(last_arp, 0)) < ?",
                (cutoff,),
            )
        return cur.rowcount

    def set_monitored(self, mac: str, monitored: bool) -> bool:
        """Sets the host_down alarm flag; False if the MAC is unknown."""
        with self._lock, self._conn:
            cur = self._conn.execute(
                "UPDATE hosts SET monitored = ? WHERE mac = ?",
                (int(monitored), mac),
            )
        return cur.rowcount > 0

    def set_name(self, mac: str, name: str) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE hosts SET name = ? WHERE mac = ?", (name, mac)
            )

    # ---------- map layout ----------

    def retire_port_names(
        self, switch_ip: str, renames: dict[str, str]
    ) -> dict[str, int]:
        """Port names one switch's full poll no longer has (v0.8.6).

        Before v0.8.6 a synthetic port was called "bridge-port N", and a
        port the poll had no name for came out as its negative ifIndex.
        On this switch:

        - `hosts.port` named "bridge-port N" where `renames` has it (an
          aggregate of this poll) takes the new name; any other
          "bridge-port N", and any "-N", is reset to '' — a device
          without a place, listed off the map until it is seen again;
        - the layout and notes keys of this switch's `trunk:`,
          `offline:` and `pseudo:` nodes are renamed where `renames`
          knows the new name, anchors included. The others are left: a
          note goes to "Notes without a node", a position ages out.
          A key whose new name is already taken is left as it is.

        Returns the counts: renamed and reset hosts, renamed keys.
        """
        counts = {"renamed": 0, "reset": 0, "keys": 0}
        with self._lock, self._conn:
            rows = self._conn.execute(
                "SELECT mac, port FROM hosts WHERE switch_ip = ? AND "
                "(port LIKE 'bridge-port %' OR port GLOB '-[0-9]*')",
                (switch_ip,),
            ).fetchall()
            for row in rows:
                port = row["port"]
                stale = (port.startswith("-") and port[1:].isdigit()) or (
                    port.startswith("bridge-port ")
                    and port[len("bridge-port "):].isdigit()
                )
                if not stale:
                    continue
                new = renames.get(port, "")
                self._conn.execute(
                    "UPDATE hosts SET port = ? WHERE mac = ?",
                    (new, row["mac"]),
                )
                counts["renamed" if new else "reset"] += 1
            for old, new in renames.items():
                if not new or new == old:
                    continue
                for kind in ("trunk", "offline", "pseudo"):
                    old_id = f"{kind}:{switch_ip}:{old}"
                    new_id = f"{kind}:{switch_ip}:{new}"
                    for table in ("layout", "notes"):
                        taken = self._conn.execute(
                            f"SELECT 1 FROM {table} WHERE node_id = ?",
                            (new_id,),
                        ).fetchone()
                        if taken:
                            continue
                        cur = self._conn.execute(
                            f"UPDATE {table} SET node_id = ? "
                            f"WHERE node_id = ?",
                            (new_id, old_id),
                        )
                        counts["keys"] += cur.rowcount
                    self._conn.execute(
                        "UPDATE layout SET anchor = ? WHERE anchor = ?",
                        (new_id, old_id),
                    )
        return counts

    def layout(self) -> dict[str, dict]:
        """node id -> {x, y, pinned, updated_at, anchor}.

        The map is a shared object, not a personal setting. Two people
        looking at one network have to see one picture, or "the switch
        at the bottom left" stops meaning anything — which is why this
        lives here and not in somebody's localStorage.

        A row with an `anchor` holds an offset from that pinned node,
        not a position.
        """
        with self._lock:
            rows = self._conn.execute("SELECT * FROM layout").fetchall()
        return {
            row["node_id"]: {
                "x": row["x"], "y": row["y"],
                "pinned": bool(row["pinned"]),
                "updated_at": row["updated_at"],
                "anchor": row["anchor"],
            }
            for row in rows
        }

    def save_layout(self, positions: dict[str, dict]) -> int:
        """Writes a whole snapshot; returns how many nodes were stored.

        A node already pinned stays pinned unless the caller says
        otherwise: a full save records where everything is, and does
        not quietly un-place what somebody put by hand.
        """
        now = time.time()
        with self._lock, self._conn:
            for node_id, pos in positions.items():
                pinned = pos.get("pinned")
                if pinned is None:
                    row = self._conn.execute(
                        "SELECT pinned FROM layout WHERE node_id = ?",
                        (node_id,),
                    ).fetchone()
                    pinned = row["pinned"] if row else 0
                self._conn.execute(
                    "INSERT INTO layout (node_id, x, y, pinned, updated_at) "
                    "VALUES (?, ?, ?, ?, ?) "
                    "ON CONFLICT(node_id) DO UPDATE SET "
                    "x = excluded.x, y = excluded.y, "
                    "pinned = excluded.pinned, "
                    "updated_at = excluded.updated_at, anchor = NULL",
                    (node_id, float(pos["x"]), float(pos["y"]),
                     int(bool(pinned)), now),
                )
        return len(positions)

    def add_new_positions(
        self, positions: dict[str, dict]
    ) -> tuple[list[str], dict[str, dict]]:
        """Stores positions only for nodes that have none yet.

        Returns (the ids stored, the rows that were already there). A
        page that has just drawn a node for the first time writes where
        it ended up — but "for the first time" is that page's view,
        taken when it was opened. Another page may have placed and
        pinned the same node since, and an ordinary save would put the
        pin back to false and the node back where this page's physics
        left it. Deciding "is there a row?" here, inside one
        transaction, closes that race instead of narrowing it.
        """
        now = time.time()
        stored: list[str] = []
        existing: dict[str, dict] = {}
        with self._lock, self._conn:
            for node_id, pos in positions.items():
                cur = self._conn.execute(
                    "INSERT INTO layout (node_id, x, y, pinned, updated_at) "
                    "VALUES (?, ?, ?, ?, ?) "
                    "ON CONFLICT(node_id) DO NOTHING",
                    (node_id, float(pos["x"]), float(pos["y"]),
                     int(bool(pos.get("pinned"))), now),
                )
                if cur.rowcount:
                    stored.append(node_id)
                    continue
                row = self._conn.execute(
                    "SELECT * FROM layout WHERE node_id = ?", (node_id,)
                ).fetchone()
                existing[node_id] = {
                    "x": row["x"], "y": row["y"],
                    "pinned": bool(row["pinned"]),
                    "updated_at": row["updated_at"],
                }
        return stored, existing

    def set_node_position(
        self, node_id: str, x: float, y: float, pinned: bool = True
    ) -> None:
        """One node, moved by hand."""
        self.save_layout({node_id: {"x": x, "y": y, "pinned": pinned}})

    def move_position(self, source: str, target: str) -> bool:
        """The pinned position of `source` becomes `target`'s (v0.8.11):
        a router drawn as one node where the operator had pinned another
        of its MACs. The target's own row, if any, is replaced; the
        source's goes, and the nodes placed around the source are placed
        around the target. False — the source has no pinned position."""
        now = time.time()
        with self._lock, self._conn:
            row = self._conn.execute(
                "SELECT x, y FROM layout WHERE node_id = ? AND pinned = 1",
                (source,),
            ).fetchone()
            if row is None:
                return False
            self._conn.execute(
                "INSERT INTO layout (node_id, x, y, pinned, updated_at) "
                "VALUES (?, ?, ?, 1, ?) "
                "ON CONFLICT(node_id) DO UPDATE SET "
                "x = excluded.x, y = excluded.y, pinned = 1, "
                "updated_at = excluded.updated_at, anchor = NULL",
                (target, row["x"], row["y"], now),
            )
            self._conn.execute(
                "DELETE FROM layout WHERE node_id = ?", (source,)
            )
            self._conn.execute(
                "UPDATE layout SET anchor = ? WHERE anchor = ?",
                (target, source),
            )
        return True

    def forget_node_position(self, node_id: str) -> bool:
        """Forgets one node, and the offsets of the nodes around it: with
        nothing pinned to measure from, they mean nothing."""
        with self._lock, self._conn:
            cur = self._conn.execute(
                "DELETE FROM layout WHERE node_id = ?", (node_id,)
            )
            self._conn.execute(
                "DELETE FROM layout WHERE anchor = ?", (node_id,)
            )
        return cur.rowcount > 0

    def forget_positions(self, node_ids) -> int:
        """Forgets several nodes at once, with the offsets measured from
        them; returns how many of the nodes had a row."""
        ids = [(node_id,) for node_id in node_ids]
        with self._lock, self._conn:
            cur = self._conn.executemany(
                "DELETE FROM layout WHERE node_id = ?", ids
            )
            removed = cur.rowcount
            self._conn.executemany("DELETE FROM layout WHERE anchor = ?", ids)
        return removed

    def set_neighbours(self, anchor: str, offsets: dict[str, dict]) -> int:
        """Records how the nodes around a pinned one stand; returns how
        many were stored.

        `offsets` is the whole set for this anchor, as a person saw it
        when placing it — it replaces what was recorded before. Nothing
        is stored for an anchor that is not pinned (there is nothing to
        measure from), and a node that is itself pinned keeps its pin.
        """
        now = time.time()
        stored = 0
        with self._lock, self._conn:
            row = self._conn.execute(
                "SELECT pinned FROM layout WHERE node_id = ?", (anchor,)
            ).fetchone()
            if not row or not row["pinned"]:
                return 0
            self._conn.execute(
                "DELETE FROM layout WHERE anchor = ? AND pinned = 0", (anchor,)
            )
            for node_id, offset in offsets.items():
                if node_id == anchor:
                    continue
                cur = self._conn.execute(
                    "INSERT INTO layout (node_id, x, y, pinned, updated_at, "
                    "anchor) VALUES (?, ?, ?, 0, ?, ?) "
                    "ON CONFLICT(node_id) DO UPDATE SET "
                    "x = excluded.x, y = excluded.y, "
                    "updated_at = excluded.updated_at, anchor = excluded.anchor "
                    "WHERE layout.pinned = 0",
                    (node_id, float(offset["x"]), float(offset["y"]), now,
                     anchor),
                )
                stored += cur.rowcount
        return stored

    def drop_misplaced_offsets(self, anchors: dict[str, str]) -> list[str]:
        """Drops offsets that no longer describe the map; returns whose.

        `anchors` is what each node on the map hangs off right now. An
        offset stays only while its node still hangs off the same node
        and that one is still pinned. A device that moved to another
        switch keeps nothing of the old one; a node gone from the map
        keeps its offset, like a pin, until age takes it.
        """
        with self._lock, self._conn:
            rows = self._conn.execute(
                "SELECT l.node_id, l.anchor, a.pinned AS anchor_pinned "
                "FROM layout l LEFT JOIN layout a ON a.node_id = l.anchor "
                "WHERE l.anchor IS NOT NULL"
            ).fetchall()
            gone = [
                row["node_id"] for row in rows
                if not row["anchor_pinned"]
                or (row["node_id"] in anchors
                    and anchors[row["node_id"]] != row["anchor"])
            ]
            self._conn.executemany(
                "DELETE FROM layout WHERE node_id = ?",
                [(node_id,) for node_id in gone],
            )
        return gone

    def drop_unpinned_positions(self) -> int:
        """Forgets every position nobody pinned; returns how many.

        Up to v0.7.2 the page wrote down where the physics engine had
        left each unpinned node, once, and never again. That position
        went stale the moment somebody moved what the node hangs off:
        after a reload a cloud of hosts started where its switch used to
        be and was dragged across half the map. Only what a person placed
        is kept now: the pins, and the offsets recorded around a pin when
        it was placed (`anchor` set), which move with it. Run at every
        start, because a page still open with an older script may go on
        writing such rows until it is reloaded.
        """
        with self._lock, self._conn:
            cur = self._conn.execute(
                "DELETE FROM layout WHERE pinned = 0 AND anchor IS NULL"
            )
        return cur.rowcount

    def clear_layout(self) -> int:
        with self._lock, self._conn:
            cur = self._conn.execute("DELETE FROM layout")
        return cur.rowcount

    def layout_saved_at(self) -> float:
        with self._lock:
            row = self._conn.execute(
                "SELECT MAX(updated_at) AS ts FROM layout"
            ).fetchone()
        return row["ts"] or 0.0

    def layout_cleared_at(self) -> float:
        """When the whole layout was last reset; 0.0 if it never was.

        Read from the journal, which already records every reset. An
        open page cannot tell a reset from the rows it sees — rows also
        go when a node is released by an older page or forgotten by
        age — so it is told outright.
        """
        with self._lock:
            row = self._conn.execute(
                "SELECT MAX(ts) AS ts FROM journal "
                "WHERE event = 'layout_cleared'"
            ).fetchone()
        return row["ts"] or 0.0

    def purge_layout(self, keep_days: float, present: set[str]) -> list[str]:
        """Drops positions of nodes that are old AND gone.

        A device switched off for the night is not a device that was
        taken away: coming back, it belongs where it was. Only age
        decides, and only for a node the current topology no longer
        has — a row for something still on the map is never touched,
        however long ago it was placed.
        """
        if keep_days <= 0:
            return []
        cutoff = time.time() - keep_days * 86400
        with self._lock, self._conn:
            rows = self._conn.execute(
                "SELECT node_id FROM layout WHERE updated_at < ?", (cutoff,)
            ).fetchall()
            gone = [
                row["node_id"] for row in rows if row["node_id"] not in present
            ]
            for node_id in gone:
                self._conn.execute(
                    "DELETE FROM layout WHERE node_id = ?", (node_id,)
                )
        return gone

    # ---------- names and notes on nodes ----------

    def notes(self) -> dict[str, dict]:
        """node id -> its note, with or without a node on the map."""
        with self._lock:
            rows = self._conn.execute("SELECT * FROM notes").fetchall()
        return {row["node_id"]: dict(row) for row in rows}

    def note(self, node_id: str) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM notes WHERE node_id = ?", (node_id,)
            ).fetchone()
        return dict(row) if row else None

    def set_note(
        self, node_id: str, label: str, note: str, source: str, by: str,
        ts: float, *, seen: bool = True,
    ) -> dict | None:
        """Writes a node's name and note; both empty deletes it — "no
        note" and "an empty note" are one thing. `seen` is false for an
        import whose device is not on the map yet: it is counted as
        missing from the start. Returns the row, None when deleted."""
        with self._lock, self._conn:
            if not label and not note:
                self._conn.execute(
                    "DELETE FROM notes WHERE node_id = ?", (node_id,)
                )
                return None
            self._conn.execute(
                "INSERT INTO notes (node_id, label, note, source, updated_at, "
                "updated_by, missing_since, missing_scans, seen_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?) "
                "ON CONFLICT(node_id) DO UPDATE SET label = excluded.label, "
                "note = excluded.note, source = excluded.source, "
                "updated_at = excluded.updated_at, "
                "updated_by = excluded.updated_by",
                (node_id, label, note, source, ts, by,
                 None if seen else ts, ts if seen else None),
            )
            row = self._conn.execute(
                "SELECT * FROM notes WHERE node_id = ?", (node_id,)
            ).fetchone()
        return dict(row)

    def delete_note(self, node_id: str) -> bool:
        with self._lock, self._conn:
            cur = self._conn.execute(
                "DELETE FROM notes WHERE node_id = ?", (node_id,)
            )
        return cur.rowcount > 0

    def move_note(self, source: str, target: str, by: str, ts: float) -> dict | None:
        """Puts the note of `source` on `target`, replacing whatever note
        the target had; the target is on the map, so it counts as seen."""
        with self._lock, self._conn:
            row = self._conn.execute(
                "SELECT * FROM notes WHERE node_id = ?", (source,)
            ).fetchone()
            if row is None:
                return None
            self._conn.execute("DELETE FROM notes WHERE node_id = ?", (target,))
            self._conn.execute(
                "UPDATE notes SET node_id = ?, updated_at = ?, updated_by = ?, "
                "missing_since = NULL, missing_scans = 0, seen_at = ? "
                "WHERE node_id = ?",
                (target, ts, by, ts, source),
            )
            moved = self._conn.execute(
                "SELECT * FROM notes WHERE node_id = ?", (target,)
            ).fetchone()
        return dict(moved)

    def mark_note_missing(self, node_id: str, since: float) -> None:
        """A note whose node has been gone since `since` and long enough
        to count as without one — for the demo, which starts with one."""
        from .notes import MISSING_SCANS
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE notes SET missing_since = ?, missing_scans = ?, "
                "seen_at = ? WHERE node_id = ?",
                (since, MISSING_SCANS, since, node_id),
            )

    def reconcile_notes(self, present: set[str], ts: float) -> dict[str, list[str]]:
        """After a scan: a note whose node is on the map is seen now; one
        whose node is not counts another scan without it, dated from the
        first. Nothing is deleted. Returns the node ids that came back
        and those that have just gone missing for `scans` in a row —
        for the log."""
        from .notes import MISSING_SCANS
        back, lost = [], []
        with self._lock, self._conn:
            rows = self._conn.execute(
                "SELECT node_id, missing_scans, seen_at FROM notes"
            ).fetchall()
            for row in rows:
                node_id = row["node_id"]
                if node_id in present:
                    if row["missing_scans"] >= MISSING_SCANS or row["seen_at"] is None:
                        back.append(node_id)
                    self._conn.execute(
                        "UPDATE notes SET missing_since = NULL, "
                        "missing_scans = 0, seen_at = ? WHERE node_id = ?",
                        (ts, node_id),
                    )
                else:
                    scans = row["missing_scans"] + 1
                    if scans == MISSING_SCANS and row["seen_at"] is not None:
                        lost.append(node_id)
                    self._conn.execute(
                        "UPDATE notes SET missing_scans = ?, "
                        "missing_since = COALESCE(missing_since, ?) "
                        "WHERE node_id = ?",
                        (scans, ts, node_id),
                    )
        return {"back": back, "lost": lost}

    def save_switch_reading(
        self, ip: str, polled_at: float, fmt: int, version: str, data: str
    ) -> None:
        """The last full reading of a switch, in place of the one before"""
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO switch_readings "
                "(ip, polled_at, format, version, data) "
                "VALUES (?, ?, ?, ?, ?)",
                (ip, polled_at, fmt, version, data),
            )

    def switch_readings(self) -> dict[str, dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT ip, polled_at, format, version, data "
                "FROM switch_readings"
            ).fetchall()
        return {row["ip"]: dict(row) for row in rows}

    def delete_switch_readings(self, ips) -> int:
        ips = list(ips)
        if not ips:
            return 0
        with self._lock, self._conn:
            cur = self._conn.executemany(
                "DELETE FROM switch_readings WHERE ip = ?",
                [(ip,) for ip in ips],
            )
            return cur.rowcount

    def hosts_by_mac(self) -> dict[str, dict]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM hosts").fetchall()
        return {row["mac"]: dict(row) for row in rows}

    def hosts_by_macs(self, macs: set[str] | list[str]) -> dict[str, dict]:
        """Return only the requested host rows.

        Ping monitoring and other hot paths often need metadata for a
        small subset of the inventory. Reading the whole hosts table
        for every cycle turns an O(number of targets) operation into an
        O(number of inventory records) one.
        """
        macs = list(dict.fromkeys(macs))
        if not macs:
            return {}
        result: dict[str, dict] = {}
        with self._lock:
            for start in range(0, len(macs), 500):
                chunk = macs[start:start + 500]
                placeholders = ",".join("?" for _ in chunk)
                rows = self._conn.execute(
                    f"SELECT * FROM hosts WHERE mac IN ({placeholders})",
                    chunk,
                ).fetchall()
                result.update((row["mac"], dict(row)) for row in rows)
        return result

    def host_by_ip(self, ip: str) -> dict | None:
        """Return the host currently holding an IP, if any."""
        if not ip:
            return None
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM hosts WHERE ip = ?", (ip,)
            ).fetchone()
        return dict(row) if row else None

    def hosts_with_ip(self) -> list[tuple[str, str]]:
        """(mac, ip) pairs of all hosts with a known IP."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT mac, ip FROM hosts WHERE ip != ''"
            ).fetchall()
        return [(row["mac"], row["ip"]) for row in rows]

    def hosts_with_name(self) -> list[tuple[str, str, str]]:
        """(mac, ip, name) of hosts with an IP and a name from reverse
        DNS — what the daily recheck asks about again (v0.8.19)."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT mac, ip, name FROM hosts WHERE ip != '' AND name != ''"
            ).fetchall()
        return [(row["mac"], row["ip"], row["name"]) for row in rows]

    def recently_cleared_names(self, since: float) -> dict[str, dict[str, float]]:
        """mac -> {name: time} of the names the daily recheck took off
        since `since` (dns_name_cleared events, their details the name),
        the latest time of each (v0.8.20). Read by the index on
        (event, ts)."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT mac, details, ts FROM journal "
                "WHERE event = 'dns_name_cleared' AND ts >= ? ORDER BY ts",
                (since,),
            ).fetchall()
        held: dict[str, dict[str, float]] = {}
        for row in rows:
            if row["mac"] and row["details"]:
                held.setdefault(row["mac"], {})[row["details"].lower()] = row["ts"]
        return held

    def hosts_without_name(self) -> list[tuple[str, str]]:
        """(mac, ip) pairs of hosts with an IP but no name — reverse DNS candidates."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT mac, ip FROM hosts WHERE ip != '' AND name = ''"
            ).fetchall()
        return [(row["mac"], row["ip"]) for row in rows]

    # ---------- LLDP neighbours and unmanaged bridges ----------

    def upsert_lldp(self, rows: list[dict], ts: float) -> None:
        """Records this poll's LLDP neighbours, keeping first_seen.

        The table is history, not state: the map is drawn from the
        current poll. What it adds is "since when" — the first and last
        time a neighbour was seen behind a port, which is what turns a
        newly appeared bridge into a dated fact.
        """
        with self._lock, self._conn:
            for row in rows:
                key = (row["switch_ip"], row["local_port"], row["chassis_id"])
                cur = self._conn.execute(
                    "UPDATE lldp_neighbors SET port_id = ?, port_desc = ?, "
                    "sys_name = ?, sys_desc = ?, capabilities = ?, "
                    "mgmt_ip = ?, last_seen = ? "
                    "WHERE switch_ip = ? AND local_port = ? AND chassis_id = ?",
                    (
                        row.get("port_id", ""), row.get("port_desc", ""),
                        row.get("sys_name", ""), row.get("sys_desc", ""),
                        row.get("capabilities", ""), row.get("mgmt_ip", ""),
                        ts, *key,
                    ),
                )
                if cur.rowcount == 0:
                    self._conn.execute(
                        "INSERT INTO lldp_neighbors (switch_ip, local_port, "
                        "chassis_id, port_id, port_desc, sys_name, sys_desc, "
                        "capabilities, mgmt_ip, first_seen, last_seen) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (
                            *key, row.get("port_id", ""),
                            row.get("port_desc", ""), row.get("sys_name", ""),
                            row.get("sys_desc", ""),
                            row.get("capabilities", ""), row.get("mgmt_ip", ""),
                            ts, ts,
                        ),
                    )

    def upsert_bridges(self, rows: list[dict], ts: float) -> list[str]:
        """Stores the bridges LLDP found; returns the ones seen first now."""
        fresh: list[str] = []
        with self._lock, self._conn:
            for row in rows:
                cur = self._conn.execute(
                    "UPDATE bridges SET sys_name = ?, sys_desc = ?, "
                    "mgmt_ip = ?, switch_ip = ?, port = ?, capabilities = ?, "
                    "last_seen = ? WHERE chassis_id = ?",
                    (
                        row.get("sys_name", ""), row.get("sys_desc", ""),
                        row.get("mgmt_ip", ""), row.get("switch_ip", ""),
                        row.get("port", ""), row.get("capabilities", ""),
                        ts, row["chassis_id"],
                    ),
                )
                if cur.rowcount == 0:
                    self._conn.execute(
                        "INSERT INTO bridges (chassis_id, sys_name, sys_desc, "
                        "mgmt_ip, switch_ip, port, capabilities, first_seen, "
                        "last_seen) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (
                            row["chassis_id"], row.get("sys_name", ""),
                            row.get("sys_desc", ""), row.get("mgmt_ip", ""),
                            row.get("switch_ip", ""), row.get("port", ""),
                            row.get("capabilities", ""), ts, ts,
                        ),
                    )
                    fresh.append(row["chassis_id"])
        for chassis_id in fresh:
            log.info("LLDP: a bridge we do not poll appeared — %s", chassis_id)
        return fresh

    def bridges(self) -> dict[str, dict]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM bridges").fetchall()
        return {row["chassis_id"]: dict(row) for row in rows}

    def lldp_neighbors(self, switch_ip: str = "") -> list[dict]:
        with self._lock:
            if switch_ip:
                rows = self._conn.execute(
                    "SELECT * FROM lldp_neighbors WHERE switch_ip = ? "
                    "ORDER BY local_port", (switch_ip,),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM lldp_neighbors ORDER BY switch_ip, local_port"
                ).fetchall()
        return [dict(row) for row in rows]

    def purge_lldp(self, cutoff: float) -> int:
        """Drops LLDP rows nothing has seen since cutoff."""
        with self._lock, self._conn:
            cur = self._conn.execute(
                "DELETE FROM lldp_neighbors WHERE last_seen < ?", (cutoff,)
            )
        return cur.rowcount

    # ---------- ping ----------

    def update_ping(self, results: dict[str, bool], ts: float) -> None:
        """Applies ping results (mac -> replied or not).

        Writes host_up/host_down journal events on state changes. The very
        first successful ping in a host's life is not an event — otherwise
        the journal would be flooded with host_up for every live host
        right after startup.
        """
        with self._lock, self._conn:
            for mac, up in results.items():
                row = self._conn.execute(
                    "SELECT ping_up, last_ping_ok, ip, name FROM hosts WHERE mac = ?",
                    (mac,),
                ).fetchone()
                if row is None:
                    continue
                was_up = bool(row["ping_up"])
                if up:
                    self._conn.execute(
                        "UPDATE hosts SET ping_up = 1, last_ping_ok = ? WHERE mac = ?",
                        (ts, mac),
                    )
                else:
                    self._conn.execute(
                        "UPDATE hosts SET ping_up = 0 WHERE mac = ?", (mac,)
                    )
                first_ever = not was_up and row["last_ping_ok"] == 0
                if up != was_up and not (up and first_ever):
                    self._conn.execute(
                        "INSERT INTO journal (ts, event, mac, details) VALUES (?, ?, ?, ?)",
                        (ts, "host_up" if up else "host_down",
                         mac, row["name"] or row["ip"]),
                    )

    def set_ping_state(self, mac: str, up: bool, last_ok: float) -> None:
        """Sets the ping state directly, no journal event (demo mode)."""
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE hosts SET ping_up = ?, last_ping_ok = ? WHERE mac = ?",
                (int(up), last_ok, mac),
            )

    def touch_ping_ok(self, ts: float) -> None:
        """Refreshes last_ping_ok of live hosts (demo mode)."""
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE hosts SET last_ping_ok = ? WHERE ping_up = 1", (ts,)
            )

    # ---------- settings (v0.8.4) ----------

    def settings(self) -> dict[str, dict]:
        """key -> {value (JSON), updated_at, updated_by}"""
        with self._lock:
            rows = self._conn.execute(
                "SELECT key, value, updated_at, updated_by FROM settings"
            ).fetchall()
        return {row["key"]: dict(row) for row in rows}

    def save_settings(self, values: dict[str, str], ts: float,
                      user: str) -> None:
        """Several settings in one transaction: all of them or none"""
        with self._lock, self._conn:
            self._conn.executemany(
                "INSERT INTO settings (key, value, updated_at, updated_by) "
                "VALUES (?, ?, ?, ?) ON CONFLICT(key) DO UPDATE SET "
                "value = excluded.value, updated_at = excluded.updated_at, "
                "updated_by = excluded.updated_by",
                [(key, value, ts, user) for key, value in values.items()],
            )

    def delete_setting(self, key: str) -> bool:
        with self._lock, self._conn:
            cur = self._conn.execute("DELETE FROM settings WHERE key = ?",
                                     (key,))
        return cur.rowcount > 0

    # ---------- personal notifications (v0.8.4) ----------

    def subscriptions_of(self, user_id: int) -> dict[str, dict]:
        """channel -> the confirmed subscription of one account"""
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM subscriptions WHERE user_id = ?", (user_id,)
            ).fetchall()
        return {row["channel"]: dict(row) for row in rows}

    def active_subscriptions(self, channel: str) -> list[dict]:
        """Confirmed, switched on, of an account that is not disabled"""
        with self._lock:
            rows = self._conn.execute(
                "SELECT s.*, u.name FROM subscriptions s "
                "JOIN users u ON u.id = s.user_id "
                "WHERE s.channel = ? AND s.enabled = 1 AND u.disabled = 0 "
                "ORDER BY s.user_id", (channel,),
            ).fetchall()
        return [dict(row) for row in rows]

    def subscription_counts(self) -> dict[int, set[str]]:
        """account id -> the channels it has confirmed"""
        with self._lock:
            rows = self._conn.execute(
                "SELECT user_id, channel FROM subscriptions"
            ).fetchall()
        out: dict[int, set[str]] = {}
        for row in rows:
            out.setdefault(row["user_id"], set()).add(row["channel"])
        return out

    def confirm_subscription(self, user_id: int, channel: str, address: str,
                             ts: float, lang: str | None = None) -> None:
        """A confirmed address: the subscription made, or its address
        replaced (its choice of alarms kept), the code's language taken
        over, and the code gone"""
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO subscriptions (user_id, channel, address, "
                "confirmed_at, enabled, lang) VALUES (?, ?, ?, ?, 1, ?) "
                "ON CONFLICT(user_id, channel) DO UPDATE SET "
                "address = excluded.address, "
                "confirmed_at = excluded.confirmed_at, enabled = 1, "
                "lang = excluded.lang",
                (user_id, channel, address, ts, lang),
            )
            self._conn.execute(
                "DELETE FROM subscription_codes WHERE user_id = ? "
                "AND channel = ?", (user_id, channel),
            )

    def change_subscription(self, user_id: int, channel: str,
                            **fields) -> bool:
        """enabled (bool), alarm_types (JSON text or None) and/or lang
        ("en", "ru" or None)"""
        names = [n for n in ("enabled", "alarm_types", "lang") if n in fields]
        if not names:
            return False
        with self._lock, self._conn:
            cur = self._conn.execute(
                "UPDATE subscriptions SET "
                + ", ".join(f"{n} = ?" for n in names)
                + " WHERE user_id = ? AND channel = ?",
                [int(fields[n]) if n == "enabled" else fields[n]
                 for n in names] + [user_id, channel],
            )
        return cur.rowcount > 0

    def delete_subscription(self, user_id: int, channel: str | None = None) -> int:
        """One channel's subscription and code, or all of an account's"""
        where = "user_id = ?" + (" AND channel = ?" if channel else "")
        args = (user_id, channel) if channel else (user_id,)
        with self._lock, self._conn:
            removed = self._conn.execute(
                f"DELETE FROM subscriptions WHERE {where}", args
            ).rowcount
            removed += self._conn.execute(
                f"DELETE FROM subscription_codes WHERE {where}", args
            ).rowcount
        return removed

    def put_code(self, user_id: int, channel: str, address: str, secret: str,
                 expires_at: float, lang: str, ts: float) -> None:
        """A new code or link key: the one before it is gone"""
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO subscription_codes (user_id, channel, "
                "address, secret, expires_at, attempts, lang, created_at, "
                "refused) VALUES (?, ?, ?, ?, ?, 0, ?, ?, '')",
                (user_id, channel, address, secret, expires_at, lang, ts),
            )

    def code_of(self, user_id: int, channel: str) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM subscription_codes WHERE user_id = ? "
                "AND channel = ?", (user_id, channel),
            ).fetchone()
        return dict(row) if row else None

    def code_by_secret(self, channel: str, secret: str) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT c.*, u.name FROM subscription_codes c "
                "JOIN users u ON u.id = c.user_id "
                "WHERE c.channel = ? AND c.secret = ?", (channel, secret),
            ).fetchone()
        return dict(row) if row else None

    def code_failed(self, user_id: int, channel: str) -> int:
        """One more wrong code; how many there have been"""
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE subscription_codes SET attempts = attempts + 1 "
                "WHERE user_id = ? AND channel = ?", (user_id, channel),
            )
            row = self._conn.execute(
                "SELECT attempts FROM subscription_codes WHERE user_id = ? "
                "AND channel = ?", (user_id, channel),
            ).fetchone()
        return row["attempts"] if row else 0

    def drop_code(self, user_id: int, channel: str) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "DELETE FROM subscription_codes WHERE user_id = ? "
                "AND channel = ?", (user_id, channel),
            )

    def refuse_code(self, user_id: int, channel: str, why: str) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE subscription_codes SET refused = ? WHERE user_id = ? "
                "AND channel = ?", (why, user_id, channel),
            )

    def waiting_links(self, now: float) -> list[dict]:
        """Telegram links not used and not expired yet"""
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM subscription_codes WHERE channel = 'telegram' "
                "AND expires_at > ?", (now,),
            ).fetchall()
        return [dict(row) for row in rows]

    # ---------- journal ----------

    def purge_journal(
        self, events: list[str], cutoff: float, keep: bool = False,
        batch: int = 10_000,
    ) -> tuple[int, int]:
        """Deletes journal rows older than `cutoff` whose event is in
        `events` — or, with `keep`, is NOT in them. A batch at a time,
        each in a transaction of its own, so the service writing its
        scan never waits behind one long delete. Returns (rows deleted,
        batches that deleted any)."""
        if not events:
            return 0, 0
        marks = ", ".join("?" * len(events))
        where = f"ts < ? AND event {'NOT IN' if keep else 'IN'} ({marks})"
        # counted first, so that the last batch is the last transaction:
        # nothing newer than the cutoff can join while this runs
        with self._lock:
            due = self._conn.execute(
                f"SELECT COUNT(*) FROM journal WHERE {where}",
                (cutoff, *events),
            ).fetchone()[0]
        total = batches = 0
        while total < due:
            with self._lock, self._conn:
                done = self._conn.execute(
                    "DELETE FROM journal WHERE id IN ("
                    f" SELECT id FROM journal WHERE {where}"
                    " ORDER BY id LIMIT ?)",
                    (cutoff, *events, batch),
                ).rowcount
            if not done:
                break
            total += done
            batches += 1
        return total, batches

    def journal_extent(self) -> tuple[int, float]:
        """(rows in the journal, ts of the oldest; 0 when empty)"""
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*), MIN(ts) FROM journal"
            ).fetchone()
        return row[0], row[1] or 0.0

    def add_event(
        self, ts: float, event: str, mac: str, details: str = "",
        user: str = "",
    ) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO journal (ts, event, mac, details, user) "
                "VALUES (?, ?, ?, ?, ?)",
                (ts, event, mac, details, user),
            )

    # ---------- alarms ----------

    def raise_alarm(
        self,
        alarm_type: str,
        subject: str,
        severity: str,
        message: str,
        ts: float,
        auto_clear: bool = False,
    ) -> bool:
        """Inserts an alarm; False if one is already active for (type, subject).

        auto_clear inserts an instantly cleared alarm (new_mac): a pure
        notification event that never stays active.
        """
        with self._lock, self._conn:
            if not auto_clear:
                row = self._conn.execute(
                    "SELECT id FROM alarms WHERE type = ? AND subject = ? "
                    "AND ts_cleared = 0",
                    (alarm_type, subject),
                ).fetchone()
                if row is not None:
                    return False
            self._conn.execute(
                "INSERT INTO alarms (type, subject, severity, message, "
                "ts_raised, ts_cleared, notified) VALUES (?, ?, ?, ?, ?, ?, 1)",
                (alarm_type, subject, severity, message, ts,
                 ts if auto_clear else 0),
            )
        return True

    def escalate_alarm(
        self, alarm_type: str, subject: str, severity: str, message: str
    ) -> bool:
        """Raises the severity of an alarm that is already active.

        Evidence can arrive after the alarm: frame corruption is
        suspected from the MAC table, then the port's error counters
        confirm it. Clearing and re-raising would send a misleading
        CLEARED, so the standing alarm is upgraded in place.
        """
        with self._lock, self._conn:
            cur = self._conn.execute(
                "UPDATE alarms SET severity = ?, message = ? "
                "WHERE type = ? AND subject = ? AND ts_cleared = 0 "
                "AND severity <> ?",
                (severity, message, alarm_type, subject, severity),
            )
        return cur.rowcount > 0

    def refresh_alarm_message(
        self, alarm_type: str, subject: str, message: str
    ) -> bool:
        """Brings the text of an active alarm up to date (v0.8.8).

        Like escalate_alarm, without touching the severity: a text that
        says how things stand must say how they stand now, not at the
        moment of the raise. False when there is no such alarm, or its
        text already is this one.
        """
        with self._lock, self._conn:
            cur = self._conn.execute(
                "UPDATE alarms SET message = ? WHERE type = ? AND subject = ? "
                "AND ts_cleared = 0 AND message <> ?",
                (message, alarm_type, subject, message),
            )
        return cur.rowcount > 0

    def clear_alarm(
        self, alarm_type: str, subject: str, ts: float, note: str = ""
    ) -> bool:
        """Closes the active alarm for (type, subject); False if none was.

        A non-empty note is appended to the alarm's message (used by
        the stale-alarm janitor and manual clears).
        """
        with self._lock, self._conn:
            cur = self._conn.execute(
                "UPDATE alarms SET ts_cleared = ?, message = message || ? "
                "WHERE type = ? AND subject = ? AND ts_cleared = 0",
                (ts, f" — {note}" if note else "", alarm_type, subject),
            )
        return cur.rowcount > 0

    def clear_alarm_by_id(
        self, alarm_id: int, ts: float, note: str = ""
    ) -> dict | None:
        """Closes one active alarm by id; returns its row or None."""
        with self._lock, self._conn:
            row = self._conn.execute(
                "SELECT * FROM alarms WHERE id = ? AND ts_cleared = 0",
                (alarm_id,),
            ).fetchone()
            if row is None:
                return None
            self._conn.execute(
                "UPDATE alarms SET ts_cleared = ?, message = message || ? "
                "WHERE id = ?",
                (ts, f" — {note}" if note else "", alarm_id),
            )
        return dict(row)

    def alarms(self, active: bool, limit: int = 50) -> list[dict]:
        """Active alarms (newest first) or the latest cleared ones."""
        with self._lock:
            if active:
                rows = self._conn.execute(
                    "SELECT * FROM alarms WHERE ts_cleared = 0 "
                    "ORDER BY ts_raised DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM alarms WHERE ts_cleared > 0 "
                    "ORDER BY ts_cleared DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [dict(row) for row in rows]

    # ---------- journal ----------

    def journal(
        self, limit: int = 100, *, events: list[str] | None = None,
        not_events: list[str] | None = None, before: int | None = None,
    ) -> list[dict]:
        """Latest events, newest first; each with the host's name and IP.

        `events` keeps those events, `not_events` keeps everything
        else; given both, an event passes either (v0.8.6: a group and
        "other" chosen together). `before` keeps the ids below it —
        the page after the one that ended there.

        A filtered page is read one event at a time, each a short walk
        down journal_event_id from `before`, and the walks merged. The
        one query `event IN (…) ORDER BY id DESC` reads like that and
        does not run like that: SQLite takes every row of the group out
        of the index and sorts them, 350 ms for the pings of a 500 000
        row journal, every page.
        """
        select = (
            "SELECT j.id, j.ts, j.event, j.mac, j.details, j.user, "
            "h.name, h.ip FROM journal j LEFT JOIN hosts h ON h.mac = j.mac "
        )
        top = before if before is not None else 2 ** 63 - 1
        with self._lock:
            if events is None and not_events is None:
                rows = self._conn.execute(
                    select + "WHERE j.id < ? ORDER BY j.id DESC LIMIT ?",
                    (top, limit),
                ).fetchall()
                return [dict(row) for row in rows]
            chosen = set(events or [])
            if not_events is not None:
                excluded = set(not_events)
                chosen |= {
                    event for event in self._journal_event_names()
                    if event not in excluded
                }
            ids: list[int] = []
            for event in sorted(chosen):
                ids += [
                    row[0] for row in self._conn.execute(
                        "SELECT id FROM journal WHERE event = ? AND id < ? "
                        "ORDER BY id DESC LIMIT ?",
                        (event, top, limit),
                    )
                ]
            ids = sorted(ids, reverse=True)[:limit]
            if not ids:
                return []
            rows = self._conn.execute(
                select + "WHERE j.id IN (" + ",".join("?" * len(ids)) + ") "
                "ORDER BY j.id DESC",
                ids,
            ).fetchall()
        return [dict(row) for row in rows]

    def _journal_event_names(self) -> list[str]:
        """Every event name in the journal: one index seek per name, not
        a pass over the rows. Called holding the lock."""
        return [
            row[0] for row in self._conn.execute(
                "WITH RECURSIVE e(x) AS ("
                " SELECT (SELECT MIN(event) FROM journal)"
                " UNION ALL"
                " SELECT (SELECT MIN(event) FROM journal WHERE event > e.x)"
                " FROM e WHERE e.x IS NOT NULL"
                ") SELECT x FROM e WHERE x IS NOT NULL"
            )
        ]

    # ---------- users ----------

    def add_user(
        self, name: str, role: str, password_hash: str,
        must_change: bool = False, ts: float | None = None,
    ) -> dict:
        """A new account; AccountError("exists") when the name is taken
        in any letter case."""
        key = name_key(name)
        with self._lock, self._conn:
            try:
                self._conn.execute(
                    "INSERT INTO users (name, name_key, role, password, "
                    "must_change, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (name, key, role, password_hash, int(must_change),
                     time.time() if ts is None else ts),
                )
            except sqlite3.IntegrityError:
                raise AccountError("exists", name) from None
            row = self._conn.execute(
                "SELECT * FROM users WHERE name_key = ?", (key,)
            ).fetchone()
        return dict(row)

    def user(self, name: str) -> dict | None:
        """One account by name, in any letter case, or None."""
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM users WHERE name_key = ?", (name_key(name),)
            ).fetchone()
        return dict(row) if row else None

    def users(self) -> list[dict]:
        """Every account, in the order they were created."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM users ORDER BY id"
            ).fetchall()
        return [dict(row) for row in rows]

    # ---------- account changes ----------
    #
    # One rule holds for the console and the browser alike: the last
    # enabled administrator cannot be removed, disabled or demoted.
    # Without one, sign-in switches off and the map is open to everyone
    # — so it must not be something a slip of the hand can do.

    @contextmanager
    def _account_change(self):
        """A write that reads first. BEGIN IMMEDIATE takes the write
        lock before the check, so the console and the service cannot
        both find "another admin is left" and both act on it."""
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                yield
            except BaseException:
                self._conn.rollback()
                raise
            self._conn.commit()

    def _account(self, name: str) -> sqlite3.Row:
        row = self._conn.execute(
            "SELECT * FROM users WHERE name_key = ?", (name_key(name),)
        ).fetchone()
        if row is None:
            raise AccountError("unknown", name)
        return row

    def _keep_an_admin(self, row: sqlite3.Row) -> None:
        if row["role"] != "admin" or row["disabled"]:
            return
        others = self._conn.execute(
            "SELECT COUNT(*) FROM users WHERE role = 'admin' "
            "AND disabled = 0 AND id <> ?", (row["id"],),
        ).fetchone()[0]
        if not others:
            raise AccountError("last_admin", row["name"])

    def _close_sessions(self, user_id: int, keep: str = "") -> int:
        return self._conn.execute(
            "DELETE FROM sessions WHERE user_id = ? AND token_hash <> ?",
            (user_id, keep),
        ).rowcount

    def active_admins(self) -> int:
        """Enabled administrators. Zero means sign-in is off."""
        with self._lock:
            return self._conn.execute(
                "SELECT COUNT(*) FROM users WHERE role = 'admin' "
                "AND disabled = 0"
            ).fetchone()[0]

    def set_password(
        self, name: str, password_hash: str, must_change: bool = False,
        keep_session: str = "",
    ) -> int:
        """A new password. Every session of the account is closed —
        except `keep_session`, the browser that changed it itself.
        Returns how many were closed."""
        with self._account_change():
            row = self._account(name)
            self._conn.execute(
                "UPDATE users SET password = ?, must_change = ? WHERE id = ?",
                (password_hash, int(must_change), row["id"]),
            )
            return self._close_sessions(row["id"], keep_session)

    def set_role(self, name: str, role: str) -> tuple[str, int]:
        """(the role it had, sessions closed)."""
        with self._account_change():
            row = self._account(name)
            if role != "admin":
                self._keep_an_admin(row)
            self._conn.execute(
                "UPDATE users SET role = ? WHERE id = ?", (role, row["id"])
            )
            return row["role"], self._close_sessions(row["id"])

    def set_disabled(self, name: str, disabled: bool) -> int:
        """Disables or enables an account; sessions closed."""
        with self._account_change():
            row = self._account(name)
            if disabled:
                self._keep_an_admin(row)
            self._conn.execute(
                "UPDATE users SET disabled = ? WHERE id = ?",
                (int(disabled), row["id"]),
            )
            return self._close_sessions(row["id"])

    def delete_user(self, name: str) -> int:
        """Removes an account and its sessions; sessions closed."""
        with self._account_change():
            row = self._account(name)
            self._keep_an_admin(row)
            closed = self._close_sessions(row["id"])
            for table in ("passkeys", "subscriptions", "subscription_codes"):
                self._conn.execute(
                    f"DELETE FROM {table} WHERE user_id = ?", (row["id"],)
                )
            self._conn.execute("DELETE FROM users WHERE id = ?", (row["id"],))
            return closed

    def reset_totp(self, name: str) -> int:
        """Forgets the second factor and its recovery codes. An admin
        binds a new one at the next sign-in. Sessions closed."""
        with self._account_change():
            row = self._account(name)
            self._conn.execute(
                "UPDATE users SET totp_secret = '', totp_enabled = 0, "
                "totp_pending = '', totp_last_step = 0, recovery = '' "
                "WHERE id = ?", (row["id"],),
            )
            return self._close_sessions(row["id"])

    def enable_totp(
        self, name: str, secret: str, recovery: str, last_step: int = 0,
        keep_session: str = "",
    ) -> int:
        """Binds a second factor. Every session but `keep_session` is
        closed: they were opened without one, and an administrator's
        session opened on a password alone must not turn into a full
        one because a secret was bound somewhere else meanwhile."""
        with self._account_change():
            row = self._account(name)
            self._conn.execute(
                "UPDATE users SET totp_secret = ?, totp_enabled = 1, "
                "totp_pending = '', totp_last_step = ?, recovery = ? "
                "WHERE id = ?", (secret, last_step, recovery, row["id"]),
            )
            if keep_session:
                self._conn.execute(
                    "UPDATE sessions SET second_factor = 1 "
                    "WHERE token_hash = ?", (keep_session,),
                )
            return self._close_sessions(row["id"], keep_session)

    def unlock(self, name: str) -> bool:
        """Lifts a lock after wrong passwords; False if there was none."""
        with self._account_change():
            row = self._account(name)
            self._conn.execute(
                "UPDATE users SET locked_until = 0 WHERE id = ?", (row["id"],)
            )
            return row["locked_until"] > time.time()

    def close_sessions(self, name: str) -> int:
        """Signs an account out everywhere."""
        with self._account_change():
            return self._close_sessions(self._account(name)["id"])

    def session_counts(self) -> dict[int, int]:
        """user id -> open sessions."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT user_id, COUNT(*) FROM sessions "
                "WHERE user_id IS NOT NULL GROUP BY user_id"
            ).fetchall()
        return {row[0]: row[1] for row in rows}

    # ---------- sessions ----------

    def add_session(
        self, token_hash: str, user_id: int, ts: float,
        second_factor: bool = False, address: str = "",
    ) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO sessions (token_hash, user_id, created_at, "
                "last_seen, second_factor, address) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (token_hash, user_id, ts, ts, int(second_factor), address),
            )

    def sessions_of(self, name: str) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT s.* FROM sessions s JOIN users u ON u.id = s.user_id "
                "WHERE u.name_key = ? ORDER BY s.created_at",
                (name_key(name),),
            ).fetchall()
        return [dict(row) for row in rows]

    def session_row(self, token_hash: str) -> dict | None:
        """A session with what the guard needs of its account; the
        account fields are None when the account is gone."""
        with self._lock:
            row = self._conn.execute(
                "SELECT s.token_hash, s.user_id, s.created_at, s.last_seen, "
                "s.second_factor, s.address, u.name, u.role, u.disabled, "
                "u.must_change, u.totp_enabled, "
                "(SELECT COUNT(*) FROM passkeys p WHERE p.user_id = s.user_id)"
                " AS passkeys "
                "FROM sessions s LEFT JOIN users u ON u.id = s.user_id "
                "WHERE s.token_hash = ?", (token_hash,),
            ).fetchone()
        return dict(row) if row else None

    def touch_session(self, token_hash: str, ts: float) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE sessions SET last_seen = ? WHERE token_hash = ?",
                (ts, token_hash),
            )

    def drop_session(self, token_hash: str) -> bool:
        with self._lock, self._conn:
            return self._conn.execute(
                "DELETE FROM sessions WHERE token_hash = ?", (token_hash,)
            ).rowcount > 0

    def user_by_id(self, user_id: int) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM users WHERE id = ?", (user_id,)
            ).fetchone()
        return dict(row) if row else None

    def record_login(
        self, user_id: int, ts: float, rehashed: str | None = None
    ) -> None:
        """A successful sign-in; with a password hash made with today's
        parameters when the stored one was made with older ones."""
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE users SET last_login = ? WHERE id = ?", (ts, user_id)
            )
            if rehashed:
                self._conn.execute(
                    "UPDATE users SET password = ? WHERE id = ?",
                    (rehashed, user_id),
                )

    def spend_totp_step(self, user_id: int, step: int) -> bool:
        """Takes one 30-second step of this person's codes; False when
        it — or a later one — was taken already.

        One UPDATE with the comparison in its WHERE, so two requests
        carrying the same code cannot both get through: a code read off
        the wire or over a shoulder has been spent by its owner.
        """
        with self._lock, self._conn:
            return self._conn.execute(
                "UPDATE users SET totp_last_step = ? "
                "WHERE id = ? AND totp_last_step < ?",
                (step, user_id, step),
            ).rowcount > 0

    def purge_sessions(self, idle_before: float, created_before: float) -> int:
        """Sessions past either limit; a browser that never came back
        leaves its row behind otherwise."""
        with self._lock, self._conn:
            return self._conn.execute(
                "DELETE FROM sessions WHERE last_seen < ? OR created_at < ?",
                (idle_before, created_before),
            ).rowcount

    def lock(self, user_id: int, until: float) -> None:
        """Too many wrong passwords in a row: no sign-in until `until`,
        or until python -m moonlan.users unlock."""
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE users SET locked_until = ? WHERE id = ?",
                (until, user_id),
            )

    def set_totp_pending(self, user_id: int, secret: str) -> None:
        """A secret shown in the browser, bound only once a code from it
        has been typed back."""
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE users SET totp_pending = ? WHERE id = ?",
                (secret, user_id),
            )

    def use_recovery_code(self, user_id: int, before: str, after: str) -> bool:
        """Replaces the recovery hashes only if nobody changed them in
        between: two requests with one code cannot both spend it."""
        with self._lock, self._conn:
            return self._conn.execute(
                "UPDATE users SET recovery = ? WHERE id = ? AND recovery = ?",
                (after, user_id, before),
            ).rowcount > 0

    # ---------- keys (v0.7.6) ----------
    #
    # An administrator must keep a second factor: TOTP or a key. Taking
    # away the last one is refused — the console's reset-passkeys and
    # reset-totp are the way back in for somebody who lost it, and they
    # leave the binding of a new one as the first thing at sign-in.

    def webauthn_user_id(self, user_id: int) -> bytes:
        """This person's handle in their keys, made on first use."""
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE users SET webauthn_user_id = ? "
                "WHERE id = ? AND webauthn_user_id IS NULL",
                (os.urandom(32), user_id),
            )
            row = self._conn.execute(
                "SELECT webauthn_user_id FROM users WHERE id = ?", (user_id,)
            ).fetchone()
        return bytes(row[0]) if row and row[0] is not None else b""

    def passkeys(self, user_id: int) -> list[dict]:
        """An account's keys, oldest first, each with its number in
        that list — what the console and the page call it by."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM passkeys WHERE user_id = ? ORDER BY id",
                (user_id,),
            ).fetchall()
        return [dict(row, number=n) for n, row in enumerate(rows, 1)]

    def passkey_by_credential(self, credential_id: bytes) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM passkeys WHERE credential_id = ?",
                (credential_id,),
            ).fetchone()
        return dict(row) if row else None

    def passkey_counts(self) -> dict[int, int]:
        """user id -> keys."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT user_id, COUNT(*) FROM passkeys GROUP BY user_id"
            ).fetchall()
        return {row[0]: row[1] for row in rows}

    def unconfirmed_passkey_counts(self) -> dict[int, int]:
        """user id -> passwordless passkeys not confirmed discoverable (pre-v0.7.7)."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT user_id, COUNT(*) FROM passkeys "
                "WHERE passwordless AND (discoverable IS NULL OR discoverable <> 1) "
                "GROUP BY user_id"
            ).fetchall()
        return {row[0]: row[1] for row in rows}

    def add_passkey(
        self, user_id: int, key: dict, recovery: str | None = None,
        keep_session: str = "", ts: float | None = None,
    ) -> tuple[int, int]:
        """Stores a key: `key` holds the passkeys columns. (its number,
        sessions closed). With `recovery`, the account gets those
        recovery codes if it has none. The session that added the key has
        given a second factor now; when this is the account's first,
        every other session is closed — they were opened without one."""
        with self._account_change():
            row = self._conn.execute(
                "SELECT * FROM users WHERE id = ?", (user_id,)
            ).fetchone()
            if row is None:
                raise AccountError("unknown")
            count = self._conn.execute(
                "SELECT COUNT(*) FROM passkeys WHERE user_id = ?", (user_id,)
            ).fetchone()[0]
            if count >= PASSKEYS_MAX:
                raise AccountError("too_many_keys", row["name"])
            try:
                self._conn.execute(
                    "INSERT INTO passkeys (user_id, credential_id, public_key, "
                    "sign_count, aaguid, transports, discoverable, "
                    "user_verified, passwordless, label, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (user_id, key["credential_id"], key["public_key"],
                     key.get("sign_count", 0), key.get("aaguid", ""),
                     key.get("transports", ""), key.get("discoverable"),
                     int(bool(key.get("user_verified"))),
                     int(bool(key.get("passwordless"))),
                     key.get("label", ""), time.time() if ts is None else ts),
                )
            except sqlite3.IntegrityError:
                raise AccountError("key_exists", row["name"]) from None
            if recovery is not None:
                self._conn.execute(
                    "UPDATE users SET recovery = ? "
                    "WHERE id = ? AND recovery = ''", (recovery, user_id),
                )
            if keep_session:
                self._conn.execute(
                    "UPDATE sessions SET second_factor = 1 "
                    "WHERE token_hash = ?", (keep_session,),
                )
            first = count == 0 and not row["totp_enabled"]
            closed = self._close_sessions(user_id, keep_session) if first else 0
            return count + 1, closed

    def _keep_a_factor(self, row: sqlite3.Row, removing: int) -> None:
        """An administrator without TOTP keeps at least one key."""
        if row["role"] != "admin" or row["totp_enabled"]:
            return
        count = self._conn.execute(
            "SELECT COUNT(*) FROM passkeys WHERE user_id = ?", (row["id"],)
        ).fetchone()[0]
        if count - removing < 1:
            raise AccountError("last_factor", row["name"])

    def remove_passkey(
        self, name: str, key_id: int, keep_session: str = ""
    ) -> tuple[dict, int]:
        """(the key removed, sessions closed). Every session of the
        account but `keep_session` is closed: a key is removed because
        it was lost, and whoever found it may have signed in with it."""
        with self._account_change():
            row = self._account(name)
            key = self._conn.execute(
                "SELECT * FROM passkeys WHERE id = ? AND user_id = ?",
                (key_id, row["id"]),
            ).fetchone()
            if key is None:
                raise AccountError("unknown_key", row["name"])
            self._keep_a_factor(row, 1)
            self._conn.execute("DELETE FROM passkeys WHERE id = ?", (key_id,))
            return dict(key), self._close_sessions(row["id"], keep_session)

    def reset_passkeys(self, name: str) -> tuple[int, int]:
        """Removes every key of an account — for the owner who lost
        them. (keys removed, sessions closed). Allowed for an
        administrator without TOTP too: they bind a new second factor
        at the next sign-in, before anything else."""
        with self._account_change():
            row = self._account(name)
            removed = self._conn.execute(
                "DELETE FROM passkeys WHERE user_id = ?", (row["id"],)
            ).rowcount
            return removed, self._close_sessions(row["id"])

    def use_passkey(self, key_id: int, sign_count: int, ts: float) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE passkeys SET sign_count = ?, last_used = ? "
                "WHERE id = ?", (sign_count, ts, key_id),
            )

    # ---------- traffic history (v0.9.0) ----------

    def record_traffic_batch(
        self,
        samples: Iterable[tuple[str, str, int, int | None, int | None]],
    ) -> int:
        """Persist raw traffic samples and incrementally update 5m/1h rollups.

        Runs in one short write transaction. Duplicate `(device_ip, port, ts)`
        rows are ignored via `INSERT OR IGNORE` and never double-counted in
        `traffic_rollup`. `rx_max`/`tx_max` updates use NULL-safe `CASE` so an
        independent NULL direction never wipes an existing maximum.
        """
        inserted = 0
        rollup_sql = (
            "INSERT INTO traffic_rollup ("
            "  tier, device_ip, port, bucket_ts,"
            "  rx_sum, rx_count, rx_max, tx_sum, tx_count, tx_max"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT (tier, device_ip, port, bucket_ts) DO UPDATE SET "
            "  rx_sum = traffic_rollup.rx_sum + excluded.rx_sum,"
            "  rx_count = traffic_rollup.rx_count + excluded.rx_count,"
            "  rx_max = CASE"
            "    WHEN traffic_rollup.rx_max IS NULL THEN excluded.rx_max"
            "    WHEN excluded.rx_max IS NULL THEN traffic_rollup.rx_max"
            "    ELSE MAX(traffic_rollup.rx_max, excluded.rx_max) END,"
            "  tx_sum = traffic_rollup.tx_sum + excluded.tx_sum,"
            "  tx_count = traffic_rollup.tx_count + excluded.tx_count,"
            "  tx_max = CASE"
            "    WHEN traffic_rollup.tx_max IS NULL THEN excluded.tx_max"
            "    WHEN excluded.tx_max IS NULL THEN traffic_rollup.tx_max"
            "    ELSE MAX(traffic_rollup.tx_max, excluded.tx_max) END"
        )
        with self._lock, self._conn:
            for device_ip, port, ts, rx_bps, tx_bps in samples:
                if rx_bps is None and tx_bps is None:
                    continue
                ts_i = int(ts)
                cur = self._conn.execute(
                    "INSERT OR IGNORE INTO traffic_raw "
                    "(device_ip, port, ts, rx_bps, tx_bps) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (device_ip, port, ts_i, rx_bps, tx_bps),
                )
                if cur.rowcount != 1:
                    continue
                inserted += 1
                rx_sum = rx_bps if rx_bps is not None else 0
                rx_cnt = 1 if rx_bps is not None else 0
                tx_sum = tx_bps if tx_bps is not None else 0
                tx_cnt = 1 if tx_bps is not None else 0
                for tier in (300, 3600):
                    b_ts = (ts_i // tier) * tier
                    self._conn.execute(
                        rollup_sql,
                        (
                            tier, device_ip, port, b_ts,
                            rx_sum, rx_cnt, rx_bps,
                            tx_sum, tx_cnt, tx_bps,
                        ),
                    )
        return inserted

    def seed_traffic_raw_batch(
        self,
        rows: Iterable[tuple[str, str, int, int | None, int | None]],
    ) -> int:
        """Insert prebuilt raw rows idempotently (demo seeding)."""
        with self._lock, self._conn:
            cur = self._conn.executemany(
                "INSERT OR IGNORE INTO traffic_raw "
                "(device_ip, port, ts, rx_bps, tx_bps) "
                "VALUES (?, ?, ?, ?, ?)",
                rows,
            )
            return max(cur.rowcount, 0)

    def seed_traffic_rollup_batch(
        self,
        rows: Iterable[
            tuple[
                int, str, str, int,
                int, int, int | None,
                int, int, int | None,
            ]
        ],
    ) -> int:
        """Insert prebuilt rollup rows idempotently (demo seeding)."""
        with self._lock, self._conn:
            cur = self._conn.executemany(
                "INSERT OR IGNORE INTO traffic_rollup ("
                "  tier, device_ip, port, bucket_ts,"
                "  rx_sum, rx_count, rx_max, tx_sum, tx_count, tx_max"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                rows,
            )
            return max(cur.rowcount, 0)

    def query_traffic_raw(
        self,
        device_ip: str,
        port: str,
        since_ts: int,
        until_ts: int | None = None,
    ) -> list[dict]:
        """Raw points ordered by ascending timestamp."""
        with self._lock:
            if until_ts is not None:
                rows = self._conn.execute(
                    "SELECT ts, rx_bps, tx_bps FROM traffic_raw "
                    "WHERE device_ip = ? AND port = ? "
                    "AND ts >= ? AND ts <= ? ORDER BY ts",
                    (device_ip, port, int(since_ts), int(until_ts)),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT ts, rx_bps, tx_bps FROM traffic_raw "
                    "WHERE device_ip = ? AND port = ? "
                    "AND ts >= ? ORDER BY ts",
                    (device_ip, port, int(since_ts)),
                ).fetchall()
        return [
            {"ts": r[0], "rx_bps": r[1], "tx_bps": r[2]} for r in rows
        ]

    def query_traffic_rollup(
        self,
        tier: int,
        device_ip: str,
        port: str,
        since_ts: int,
        until_ts: int | None = None,
    ) -> list[dict]:
        """Aggregated avg/max points for `tier` (300 or 3600)."""
        with self._lock:
            if until_ts is not None:
                rows = self._conn.execute(
                    "SELECT bucket_ts, rx_sum, rx_count, rx_max, "
                    "tx_sum, tx_count, tx_max FROM traffic_rollup "
                    "WHERE tier = ? AND device_ip = ? AND port = ? "
                    "AND bucket_ts >= ? AND bucket_ts <= ? "
                    "ORDER BY bucket_ts",
                    (int(tier), device_ip, port, int(since_ts), int(until_ts)),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT bucket_ts, rx_sum, rx_count, rx_max, "
                    "tx_sum, tx_count, tx_max FROM traffic_rollup "
                    "WHERE tier = ? AND device_ip = ? AND port = ? "
                    "AND bucket_ts >= ? ORDER BY bucket_ts",
                    (int(tier), device_ip, port, int(since_ts)),
                ).fetchall()
        return [
            {
                "ts": r[0],
                "rx_avg": (r[1] // r[2]) if r[2] > 0 else None,
                "rx_max": r[3],
                "tx_avg": (r[4] // r[5]) if r[5] > 0 else None,
                "tx_max": r[6],
                "samples": max(r[2], r[5]),
            }
            for r in rows
        ]

    def purge_traffic(
        self,
        raw_cutoff: int,
        agg_5m_cutoff: int,
        agg_1h_cutoff: int,
        batch: int = 5000,
    ) -> tuple[int, int, int]:
        """Delete expired traffic rows in bounded batches.

        Each batch is its own short transaction and releases `self._lock`
        between iterations so polling and HTTP reads never stall behind
        cleanup. No VACUUM is run: SQLite reuses freed pages in WAL mode.
        """
        step = max(int(batch), 1)

        def _delete_batched(sql_delete: str, params: tuple) -> int:
            deleted = 0
            while True:
                with self._lock, self._conn:
                    cur = self._conn.execute(sql_delete, (*params, step))
                    done = cur.rowcount
                if not done:
                    break
                deleted += done
                if done < step:
                    break
            return deleted

        raw_del = _delete_batched(
            "DELETE FROM traffic_raw WHERE rowid IN ("
            "SELECT rowid FROM traffic_raw WHERE ts < ? LIMIT ?)",
            (int(raw_cutoff),),
        )
        m5_del = _delete_batched(
            "DELETE FROM traffic_rollup WHERE rowid IN ("
            "SELECT rowid FROM traffic_rollup "
            "WHERE tier = 300 AND bucket_ts < ? LIMIT ?)",
            (int(agg_5m_cutoff),),
        )
        h1_del = _delete_batched(
            "DELETE FROM traffic_rollup WHERE rowid IN ("
            "SELECT rowid FROM traffic_rollup "
            "WHERE tier = 3600 AND bucket_ts < ? LIMIT ?)",
            (int(agg_1h_cutoff),),
        )
        return raw_del, m5_del, h1_del

    def traffic_extent(self) -> dict[str, int]:
        """Row counts per traffic history tier."""
        with self._lock:
            raw_n = self._conn.execute(
                "SELECT COUNT(*) FROM traffic_raw"
            ).fetchone()[0]
            m5_n = self._conn.execute(
                "SELECT COUNT(*) FROM traffic_rollup WHERE tier = 300"
            ).fetchone()[0]
            h1_n = self._conn.execute(
                "SELECT COUNT(*) FROM traffic_rollup WHERE tier = 3600"
            ).fetchone()[0]
        return {"raw": int(raw_n), "agg_5m": int(m5_n), "agg_1h": int(h1_n)}

    # ---------- internal metadata (v0.9.0) ----------

    def get_meta(self, key: str) -> str | None:
        """Read a metadata value by key, or None if absent."""
        with self._lock:
            row = self._conn.execute(
                "SELECT value FROM meta WHERE key = ?", (key,)
            ).fetchone()
        return row["value"] if row is not None else None

    def get_or_create_meta(
        self, key: str, factory: Callable[[], str]
    ) -> str:
        """Return existing metadata value (read-only) or atomically store one."""
        with self._lock:
            row = self._conn.execute(
                "SELECT value FROM meta WHERE key = ?", (key,)
            ).fetchone()
            if row is not None:
                return row["value"]
            new_value = factory()
            with self._conn:
                self._conn.execute(
                    "INSERT OR IGNORE INTO meta (key, value) VALUES (?, ?)",
                    (key, new_value),
                )
                row = self._conn.execute(
                    "SELECT value FROM meta WHERE key = ?", (key,)
                ).fetchone()
            return row["value"] if row is not None else new_value
