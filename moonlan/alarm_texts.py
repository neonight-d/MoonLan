"""The words of the alarms, as keys and parameters (v0.8.15).

The alarm engine used to build its texts as finished English strings,
and the one string went everywhere: alarms.message, the journal, the
log and every notification. A notification could therefore never be
in another language or name a device by what the notes call it.

Now a text is a `Text(key, **params)`: a key of the catalogue below and
the values it is built from. The devices and switches among them are
references (`Device`, `Switch`, a list of devices as `Devices`), not
finished names, so one Text is written two ways:

- `plain()` — English with bare addresses, byte for byte the words the
  engine wrote before. It goes to alarms.message, the journal and the
  log, and nothing there changes. A Text is a str whose value is its
  plain() form, so everything that stores, compares or logs the text
  goes on seeing the same string;
- `render(lang, names)` — for a notification, in its language, with
  `names(ref)` naming the references (None — as in plain()).

Template fields are str.format fields with conversions of this module's
own: !w a moment ("2026-11-30 14:05"), !S a moment with seconds, !T the
time of day or "?" for none, !D a date, !W a configured window ("2h",
"10m"), !H how long something held ("1 m 12 s"). A Text among the
parameters is written in the same language as the one holding it.

Layer 0: nothing here reads the running service.
"""

from __future__ import annotations

import string
import time
from dataclasses import dataclass
from typing import Callable

# How a notification names a reference; None — as plain() does
Names = Callable[[object], "str | None"]


@dataclass(frozen=True)
class Device:
    """A device: its MAC and address, and `plain` — the label the
    engine wrote for it (its DNS name, else its address, else the MAC)"""

    mac: str
    ip: str = ""
    plain: str = ""

    def __str__(self) -> str:
        return self.plain or self.ip or self.mac


@dataclass(frozen=True)
class Switch:
    """A switch by its address; `plain` — how the engine wrote it"""

    ip: str
    plain: str = ""

    def __str__(self) -> str:
        return self.plain or self.ip


@dataclass(frozen=True)
class Devices:
    """A list of devices: the first LIST_SHOWN of them, then "…" """

    items: tuple[Device, ...]

    def __len__(self) -> int:
        return len(self.items)

    def __str__(self) -> str:
        return written_list([str(d) for d in self.items])


LIST_SHOWN = 5


def written_list(names: list[str]) -> str:
    return ", ".join(names[:LIST_SHOWN]) + (" …" if len(names) > LIST_SHOWN else "")


# ---------- the catalogue ----------

EN: dict[str, str] = {
    # host_down
    "host_down.raise": "{device} has not answered ping since {since!w}",
    "host_down.clear": "{device} answers ping again",
    "host_down.removed": "host removed from the inventory",
    # port_hosts_down
    "port_hosts_down.raise": (
        "{devices} devices went silent at once at {at!w}; still silent: "
        "{count} of {devices}: {silent}"
    ),
    "port_hosts_down.clear": "{answering} of {devices} devices answer again",
    # switch_down
    "switch_down.raise": "{switch} has not answered SNMP since {since!w}",
    "switch_down.clear": "SNMP polling restored",
    # switch_stale
    "switch_stale.raise": "{head}. {tail}",
    "switch_stale.since_poll": (
        "{switch} {did} finished a full poll since {at!w}; the map shows {shown}"
    ),
    "switch_stale.since_start": (
        "{switch} {did} finished a full poll since the service started at "
        "{at!w}; the map shows an empty node"
    ),
    "switch_stale.did_not": "has not",
    "switch_stale.did_answer": "has answered but not",
    "switch_stale.shown_saved": "the reading of that poll saved before the restart",
    "switch_stale.shown_run": "that poll, made by this run of the service",
    "switch_stale.tail_unknown": (
        "The budget ran out before its first answer came back, so whether "
        "it is reachable is not known — give it more time to tell"
    ),
    "switch_stale.tail_reachable": (
        "It is reachable — this is a poll budget too small for it, not a "
        "switch that is down"
    ),
    "switch_stale.unlisted": "no longer in switches:",
    "switch_stale.silent": (
        "it stopped answering — switch_down follows it from the second "
        "missed poll"
    ),
    "switch_stale.polled": "a full poll finished again",
    # port counters
    "port_discards.raise": (
        "{discards:.0f} discards per minute (in: {in_rate:.0f}, out: "
        "{out_rate:.0f}) at {at!w} (threshold {limit:g} per minute)"
    ),
    "port_util.raise": (
        "utilization {util:.0f}% of {speed} Mbit/s at {at!w} (threshold {limit:g}%)"
    ),
    "port_errors.raise": (
        "{errors:.1f} errors per minute (in: {in_rate:.1f}, out: "
        "{out_rate:.1f}{share}) at {at!w} (threshold {limit})"
    ),
    "port_errors.share": ", {percent:.3f}% of frames",
    "port_errors.limit": "{per_minute:g} per minute",
    "port_errors.limit_share": "{per_minute:g} per minute and {percent:g}% of frames",
    "threshold.clear": "back below the threshold",
    # lag_degraded
    "lag_degraded.raise": "{up} of {total} LAG members are up",
    "lag_degraded.clear": "all {total} LAG members are up",
    # port_frame_corruption
    "port_frame_corruption.raise": "{finding}{errors}{confirmed}",
    "port_frame_corruption.one": (
        "{count} distorted copies of {sample}{maker} in the MAC table "
        "({copies}) — all of one address: its network adapter is the "
        "likelier fault; try the device through another adapter"
    ),
    "port_frame_corruption.maker": " ({maker})",
    "port_frame_corruption.many": (
        "{count} distorted copies of {addresses} addresses in the MAC table "
        "({copies}) — likelier the cable, the patch cord, the port or an "
        "unmanaged switch behind it"
    ),
    "port_frame_corruption.errors": "; inbound errors in {minutes:g} min: {errors}",
    "port_frame_corruption.confirmed": "; confirmed by the port's error counters",
    "port_frame_corruption.clear": "no distorted MAC in {window!W}",
    # port_flapping
    "port_flapping.raise": (
        "the link changed state {flaps} times in {window:g} min, last at {last!T}"
    ),
    "port_flapping.clear": "no link transition in {window:g} min",
    # unmanaged_bridge_detected
    "unmanaged_bridge_detected.raise": (
        "{name} ({chassis}{address}) announces itself as a bridge behind "
        "{switch} port {port} — a switch nobody polls"
    ),
    "unmanaged_bridge_detected.assumed": (
        "{name} ({chassis}{address}) behind {switch} port {port} is probably "
        "a bridge — the switch reports no capabilities for any neighbour, "
        "so this is an inference, not its own claim"
    ),
    "unmanaged_bridge_detected.address": ", {ip}",
    "unmanaged_bridge_detected.clear": "gone from LLDP for {window!W}",
    "unmanaged_bridge_detected.uplink": "{switch} {port} is listed in uplink_ports",
    "unmanaged_bridge_detected.known": "listed in known_bridges",
    "unmanaged_bridge_detected.router": "it is a router MoonLan polls",
    "unmanaged_bridge_detected.switch": "it is a switch MoonLan polls",
    "unmanaged_bridge_detected.polled": "it is {switch}, a switch MoonLan polls",
    # spanning tree
    "stp_root_changed.raise": "{switch} now follows root {root} (was {was})",
    "stp_root_changed.clear": "root {root} is stable again",
    "stp_topology_change.raise": (
        "{switch} at {at!w}: {delta} topology changes in one scan (limit {limit})"
    ),
    "stp_topology_change.clear": "{delta} topology changes since the previous scan",
    "stp.no_tree": "the switch is no longer in a tree",
    "stp_fragmented.raise": (
        "{count} separate spanning trees — {detail}. Not necessarily a "
        "fault: BPDUs are untagged and handled in the VLAN of the port they "
        "arrive on, so segments whose trunk ports sit in different VLANs "
        "form separate trees by design. Check the VLAN membership of the "
        "trunks before treating it as one"
    ),
    "stp_fragmented.single": "one tree",
    "stp_fragmented.none": "no switch is running a spanning tree",
    # loop detection
    "loop_detection_disabled.raise": (
        "{switch}: Loop Detection is switched off globally and {stp} — "
        "nothing is watching for loops on it"
    ),
    "loop_detection_disabled.stp_hidden": (
        "spanning tree on this switch is not visible over SNMP"
    ),
    "loop_detection_disabled.stp_off": "spanning tree is not running on this switch",
    "loop_detection_disabled.stp_on": "spanning tree is running on this switch",
    "loop_detection_disabled.clear": "Loop Detection is switched on again",
    "loop_detected.raise": (
        "{switch}, port {port}: Loop Detection reports a loop (raw status "
        "{raw}) since {since!S}. The port is blocked by the switch{recovery}"
    ),
    "loop_detected.recovery": (
        ", the switch releases it {seconds} s after the loop is gone"
    ),
    "loop_detected.clear": "the loop is gone{held}; the port reports {raw} again",
    "loop_detected.held": " after {seconds!H}",
    # new_mac
    "new_mac.by": "new device by {maker}",
    "new_mac.unregistered": "new device, its maker not in the IEEE register,",
    "new_mac.local": "new device with a random or hand-set address",
    "new_mac.unknown": "new device",
    "new_mac.on_switch": "{who} on {switch}",
    "new_mac.on_port": "{who} on {switch} {port}",
    "new_mac.none": "",
    # about MoonLan itself
    "tls_cert_expiring.raise": (
        "the certificate MoonLan serves expires on {ends!D}. Replace {path} "
        "and restart MoonLan: the certificate is read at startup, so a new "
        "file alone changes nothing"
    ),
    "tls_cert_expiring.clear": "a certificate valid until {ends!D} is being served",
    "passkey_clone_suspected.raise": (
        "key {label!r} of {account} answered with signature counter "
        "{counter} after {stored} (from {address}): a copy of the key may "
        "exist. Signing in with it was refused; if the key is not with its "
        "owner, remove it — python -m moonlan.users remove-passkey "
        "{account} {number}"
    ),
    # any alarm
    "manual.clear": "cleared manually",
    "janitor.gone": "subject no longer present",
    "legacy.subject": "legacy subject key",
    "legacy.errors": "raised on errors+discards combined",
    "flapping.raise": "{count} raises in {window!W}, notifications muted",
    "flapping.ended": "flapping ended",
}

TEMPLATES: dict[str, dict[str, str]] = {"en": EN}
LANGUAGES = tuple(TEMPLATES)

# The title of each alarm type, the page's al_<type> (web/i18n.js)
TITLES: dict[str, dict[str, str]] = {
    "en": {
        "host_down": "Host down",
        "switch_down": "Switch down",
        "switch_stale": "Switch data not refreshing",
        "port_errors": "Port errors",
        "port_discards": "Port discards",
        "port_util": "High port load",
        "new_mac": "New device",
        "port_hosts_down": "Mass host outage",
        "lag_degraded": "LAG degraded",
        "port_frame_corruption": "Frame corruption",
        "unmanaged_bridge_detected": "Unmanaged bridge",
        "stp_root_changed": "STP root changed",
        "stp_topology_change": "STP topology changes",
        "stp_fragmented": "STP fragmented",
        "port_flapping": "Port flapping",
        "loop_detected": "Loop detected",
        "loop_detection_disabled": "Loop detection off",
        "tls_cert_expiring": "Certificate ending",
        "passkey_clone_suspected": "Key may be copied",
    },
}

# The head word of a notification line
HEADS: dict[str, dict[str, str]] = {
    "en": {
        "critical": "CRITICAL", "warning": "WARNING", "info": "INFO",
        "cleared": "CLEARED", "flapping": "FLAPPING",
    },
}


# ---------- units ----------

def window(seconds: float, lang: str = "en") -> str:
    """A configured window: whole hours or whole minutes"""
    seconds = int(seconds)
    if seconds % 3600 == 0:
        return f"{seconds // 3600}h"
    return f"{seconds // 60}m"


def held(seconds: float, lang: str = "en") -> str:
    """How long something lasted, to the second under a minute"""
    seconds = max(0, int(seconds))
    if seconds < 60:
        return f"{seconds} s"
    if seconds < 3600:
        return f"{seconds // 60} m {seconds % 60} s"
    return f"{seconds // 3600} h {(seconds % 3600) // 60} m"


def moment(ts: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))


# ---------- Text ----------

class _Writer(string.Formatter):
    """str.format with this module's conversions and references"""

    def __init__(self, lang: str, names: Names | None):
        self.lang = lang
        self.names = names

    def convert_field(self, value, conversion):
        if conversion == "w":
            return moment(value)
        if conversion == "S":
            return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(value))
        if conversion == "T":
            return time.strftime("%H:%M:%S", time.localtime(value)) if value else "?"
        if conversion == "D":
            return time.strftime("%Y-%m-%d", time.localtime(value))
        if conversion == "W":
            return window(value, self.lang)
        if conversion == "H":
            return held(value, self.lang)
        return super().convert_field(value, conversion)

    def format_field(self, value, format_spec):
        if isinstance(value, Text):
            return value.render(self.lang, self.names)
        if isinstance(value, (Device, Switch)):
            return self.name(value)
        if isinstance(value, Devices):
            return written_list([self.name(d) for d in value.items])
        return super().format_field(value, format_spec)

    def name(self, ref) -> str:
        named = self.names(ref) if self.names is not None else None
        return named or str(ref)


def _write(key: str, params: dict, lang: str, names: Names | None) -> str:
    templates = TEMPLATES.get(lang, EN)
    template = templates.get(key, EN[key])
    return _Writer(lang, names).vformat(template, (), params)


class Text(str):
    """An alarm text: a catalogue key and its parameters. Its value as
    a str is plain(), the words alarms.message and the journal keep."""

    key: str
    params: dict

    def __new__(cls, key: str, /, **params):
        self = super().__new__(cls, _write(key, params, "en", None))
        self.key = key
        self.params = params
        return self

    def __getnewargs_ex__(self):
        return (self.key,), self.params

    def plain(self) -> str:
        return str.__str__(self)

    def render(self, lang: str = "en", names: Names | None = None) -> str:
        if lang == "en" and names is None:
            return self.plain()
        return _write(self.key, self.params, lang, names)


def title(alarm_type: str, lang: str = "en") -> str:
    return TITLES.get(lang, TITLES["en"]).get(alarm_type) or alarm_type


def head(word: str, lang: str = "en") -> str:
    return HEADS.get(lang, HEADS["en"]).get(word, word.upper())


def fields(template: str) -> set[str]:
    """The parameter names a template uses"""
    return {
        name for _text, name, _spec, _conv in string.Formatter().parse(template)
        if name
    }
