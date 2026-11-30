"""Spanning tree state (BRIDGE-MIB, 1.3.6.1.2.1.17.2) — honestly read.

The trap this module exists to avoid: a switch with STP **disabled**
still answers every dot1dStp* object. It reports priority 0, root cost
0 and, most misleadingly, itself as the designated root. Read
uncritically, five such switches look like five root bridges of five
trees; that is exactly the false diagnosis this project started from.

So the root, the cost and the root port are used ONLY for a switch
that passes `is_operating`:

- at least one port has dot1dStpPortEnable = enabled(1), and
- at least one port is in a state other than disabled(1), and
- the tree has actually converged at some point: either
  dot1dStpTopChanges > 0, or dot1dStpTimeSinceTopologyChange is
  meaningfully younger than sysUpTime (a topology change happened
  after boot).

Everything else is reported as `stp_not_operating`, with the raw
values kept for `diag --stp` so the verdict can be checked.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from .snmpval import as_octets

log = logging.getLogger(__name__)

OID_SYS_UPTIME = "1.3.6.1.2.1.1.3.0"

OID_STP_PROTOCOL_SPEC = "1.3.6.1.2.1.17.2.1.0"
OID_STP_PRIORITY = "1.3.6.1.2.1.17.2.2.0"
OID_STP_TIME_SINCE_CHANGE = "1.3.6.1.2.1.17.2.3.0"
OID_STP_TOP_CHANGES = "1.3.6.1.2.1.17.2.4.0"
OID_STP_DESIGNATED_ROOT = "1.3.6.1.2.1.17.2.5.0"
OID_STP_ROOT_COST = "1.3.6.1.2.1.17.2.6.0"
OID_STP_ROOT_PORT = "1.3.6.1.2.1.17.2.7.0"

OID_STP_PORT_STATE = "1.3.6.1.2.1.17.2.15.1.3"
OID_STP_PORT_ENABLE = "1.3.6.1.2.1.17.2.15.1.4"
OID_STP_PORT_PATH_COST = "1.3.6.1.2.1.17.2.15.1.5"
OID_STP_PORT_DESIGNATED_ROOT = "1.3.6.1.2.1.17.2.15.1.6"
OID_STP_PORT_DESIGNATED_COST = "1.3.6.1.2.1.17.2.15.1.7"
OID_STP_PORT_DESIGNATED_BRIDGE = "1.3.6.1.2.1.17.2.15.1.8"

# RSTP extension — optional, absent on plain 802.1D agents
OID_STP_VERSION = "1.3.6.1.2.1.17.2.16.0"
OID_STP_EXT_ADMIN_EDGE = "1.3.6.1.2.1.17.2.19.1.2"
OID_STP_EXT_OPER_EDGE = "1.3.6.1.2.1.17.2.19.1.3"

PROTOCOL_SPEC = {1: "unknown", 2: "decLb100", 3: "ieee8021d"}
PORT_STATES = {
    1: "disabled", 2: "blocking", 3: "listening",
    4: "learning", 5: "forwarding", 6: "broken",
}
STP_VERSIONS = {0: "stpCompatible", 2: "rstp", 3: "mstp"}

STATE_DISABLED = 1
STATE_BLOCKING = 2
STATE_FORWARDING = 5

# How much younger than sysUpTime dot1dStpTimeSinceTopologyChange has
# to be before it counts as evidence that the tree ever converged.
# TimeTicks are hundredths of a second; 60 s covers the clock skew
# between two GETs and a switch that changed topology right at boot.
CONVERGED_MARGIN_TICKS = 6000


@dataclass
class StpPort:
    """One row of dot1dStpPortTable, keyed by bridge-port."""

    bridge_port: int
    if_index: int | None = None
    name: str = ""
    state: int = 0
    enabled: bool = False
    path_cost: int = 0
    designated_root: str = ""
    designated_cost: int = 0
    designated_bridge: str = ""
    admin_edge: bool | None = None
    oper_edge: bool | None = None
    # ifOperStatus of this port's interface, filled in by the caller.
    # None means the interface table said nothing about it.
    link_up: bool | None = None

    @property
    def state_name(self) -> str:
        # access-sw-5 answers dot1dStpPortState with 0, which is outside the
        # enum. Printing the raw number invites it to be read as a
        # state; it is the absence of one.
        return PORT_STATES.get(self.state, "n/a")

    @property
    def blocking(self) -> bool:
        """In the blocking state AND actually plugged in.

        RouterOS reports blocking(2) on ports with nothing in them —
        ether3 and ether4 of a four-port box — and drawing that would
        put a blocked link on every empty socket of every MikroTik on
        the map. A port with no link is not held down by the tree; it
        is dark, and there is no edge there to draw.
        """
        return self.state == STATE_BLOCKING and self.link_up is not False

    def to_dict(self) -> dict:
        return {
            "bridge_port": self.bridge_port, "if_index": self.if_index,
            "name": self.name, "state": self.state, "enabled": self.enabled,
            "path_cost": self.path_cost,
            "designated_root": self.designated_root,
            "designated_cost": self.designated_cost,
            "designated_bridge": self.designated_bridge,
            "admin_edge": self.admin_edge, "oper_edge": self.oper_edge,
            "link_up": self.link_up,
        }

    @classmethod
    def from_dict(cls, raw: dict) -> "StpPort":
        if_index = raw.get("if_index")
        return cls(
            bridge_port=int(raw["bridge_port"]),
            if_index=int(if_index) if if_index is not None else None,
            name=str(raw.get("name", "")),
            state=int(raw.get("state", 0)),
            enabled=bool(raw.get("enabled", False)),
            path_cost=int(raw.get("path_cost", 0)),
            designated_root=str(raw.get("designated_root", "")),
            designated_cost=int(raw.get("designated_cost", 0)),
            designated_bridge=str(raw.get("designated_bridge", "")),
            admin_edge=raw.get("admin_edge"),
            oper_edge=raw.get("oper_edge"),
            link_up=raw.get("link_up"),
        )


@dataclass
class StpData:
    """dot1dStp* of one switch plus the verdict on whether it means anything."""

    supported: bool = False
    protocol_spec: int = 0
    priority: int = 0
    time_since_change: int = 0   # TimeTicks
    top_changes: int = 0
    designated_root: str = ""    # "32768/34:0a:33:e0:69:f0"
    # the agent put the priority in the low byte and MoonLan corrected
    # it — a property of the hardware, kept so the panel can say so
    root_nonstandard: bool = False
    root_cost: int = 0
    root_port: int = 0
    version: int | None = None
    sys_uptime: int = 0
    # Every MAC this switch answers to. The "did it accept somebody
    # else's root" test is a comparison against these, and a switch is
    # known by more than its bridge base address.
    own_macs: set[str] = field(default_factory=set)
    ports: dict[int, StpPort] = field(default_factory=dict)
    operating: bool = False
    # judge_network concluded this switch is the root because its
    # neighbours follow it. Its own numbers cannot say so — a bridge
    # with no tree names itself too — and without this the switch we
    # just proved to be the root would be drawn as an ordinary member.
    confirmed_root: bool = False
    # which of its own addresses the neighbours named, so the network
    # verdict can group this switch under the root it actually is
    confirmed_root_mac: str = ""
    reason: str = ""             # why it is not operating, for diagnostics
    # The same verdict for the page (v0.8.2): which of the branches of
    # judge() / judge_network() decided, and the numbers in it. `reason`
    # stays the English sentence for the log and diag --stp; the page
    # words it from these, in its own language.
    reason_code: str = ""
    reason_params: dict = field(default_factory=dict)

    @property
    def protocol_name(self) -> str:
        return PROTOCOL_SPEC.get(self.protocol_spec, str(self.protocol_spec))

    @property
    def version_name(self) -> str:
        if self.version is None:
            return ""
        return STP_VERSIONS.get(self.version, str(self.version))

    @property
    def effective_root_mac(self) -> str:
        """The root's MAC as the network knows it.

        For a switch whose neighbours confirmed it as the root that is
        its own address, not the zeros it reports about itself — and
        the difference is a false stp_fragmented, because the root
        would otherwise be a group of one beside everyone following it.
        """
        return self.confirmed_root_mac or self.root_mac

    @property
    def root_mac(self) -> str:
        return self.designated_root.partition("/")[2]

    def is_root(self, own_macs: set[str] | None = None) -> bool:
        """True when this switch itself is the designated root.

        Only meaningful for an operating switch: a disabled one always
        names itself. Falls back to the MACs collected with the data
        when the caller has none of its own.
        """
        macs = own_macs if own_macs is not None else self.own_macs
        if self.operating and self.confirmed_root:
            return True
        return bool(self.operating and self.root_mac and self.root_mac in macs)

    def blocking_ports(self) -> list[StpPort]:
        return [p for p in self.ports.values() if p.blocking]

    def to_dict(self) -> dict:
        """For a saved reading (v0.8.7), the verdict included: a reading
        drawn in place of a poll is drawn the way it was judged."""
        return {
            "supported": self.supported,
            "protocol_spec": self.protocol_spec,
            "priority": self.priority,
            "time_since_change": self.time_since_change,
            "top_changes": self.top_changes,
            "designated_root": self.designated_root,
            "root_nonstandard": self.root_nonstandard,
            "root_cost": self.root_cost,
            "root_port": self.root_port,
            "version": self.version,
            "sys_uptime": self.sys_uptime,
            "own_macs": sorted(self.own_macs),
            "ports": [p.to_dict() for _, p in sorted(self.ports.items())],
            "operating": self.operating,
            "confirmed_root": self.confirmed_root,
            "confirmed_root_mac": self.confirmed_root_mac,
            "reason": self.reason,
            "reason_code": self.reason_code,
            "reason_params": dict(self.reason_params),
        }

    @classmethod
    def from_dict(cls, raw: dict) -> "StpData":
        version = raw.get("version")
        ports = (StpPort.from_dict(p) for p in raw.get("ports") or ())
        return cls(
            supported=bool(raw.get("supported", False)),
            protocol_spec=int(raw.get("protocol_spec", 0)),
            priority=int(raw.get("priority", 0)),
            time_since_change=int(raw.get("time_since_change", 0)),
            top_changes=int(raw.get("top_changes", 0)),
            designated_root=str(raw.get("designated_root", "")),
            root_nonstandard=bool(raw.get("root_nonstandard", False)),
            root_cost=int(raw.get("root_cost", 0)),
            root_port=int(raw.get("root_port", 0)),
            version=int(version) if version is not None else None,
            sys_uptime=int(raw.get("sys_uptime", 0)),
            own_macs=set(raw.get("own_macs") or ()),
            ports={p.bridge_port: p for p in ports},
            operating=bool(raw.get("operating", False)),
            confirmed_root=bool(raw.get("confirmed_root", False)),
            confirmed_root_mac=str(raw.get("confirmed_root_mac", "")),
            reason=str(raw.get("reason", "")),
            reason_code=str(raw.get("reason_code", "")),
            reason_params=dict(raw.get("reason_params") or {}),
        )


# A Bridge ID is 8 bytes: two of identifier, six of MAC. The two are
# not one number — 802.1t splits them into a priority in the high 4
# bits, which is therefore always a multiple of 4096, and a 12-bit
# system id extension carrying the MSTI or VLAN number.
PRIORITY_MASK = 0xF000
SYS_ID_EXT_MASK = 0x0FFF
PRIORITY_STEP = 4096


@dataclass(frozen=True)
class BridgeId:
    """dot1dStpDesignatedRoot, taken apart.

    `nonstandard` marks an agent that put the priority in the low byte
    and left the high byte zero. Two of the six switches on the network
    this was written for do exactly that, which is why one root showed
    up as "4096/34:0a:..." from one switch and "16/34:0a:..." from
    another, and why the network was reported as having two trees.
    """

    priority: int
    sys_id_ext: int
    mac: str
    nonstandard: bool = False

    def __str__(self) -> str:
        if not self.mac:
            return ""
        # the extension is shown only when it carries something: on a
        # single tree it is zero, and printing "+0" everywhere would
        # bury the one case where it matters
        ext = f"+{self.sys_id_ext}" if self.sys_id_ext else ""
        return f"{self.priority}{ext}/{self.mac}"


def parse_bridge_id(raw: bytes) -> BridgeId | None:
    """Eight bytes of Bridge ID, read the way the standard writes them.

    With one allowance. An Edge-Core ES3528M answers
    `00 10 34 0a 33 e0 69 f0` where an HPE 1820 on the same network,
    for the same root, answers `10 00 34 0a 33 e0 69 f0`: the priority
    is in the wrong byte. Read honestly that is 16, and 16 and 4096 are
    two different roots as far as any comparison is concerned.

    So a high byte of zero beside a low byte that is a whole number of
    priority steps is read as the shifted encoding it is. The
    alternative reading — priority 0, system id extension 16 — is a
    per-VLAN tree numbered 16, which `dot1dStpDesignatedRoot` does not
    carry. The caller logs the correction rather than applying it
    quietly: it is a property of the hardware, and the operator has to
    be able to see it.
    """
    if len(raw) != 8:
        return None
    mac = ":".join(f"{b:02x}" for b in raw[2:])
    value = (raw[0] << 8) | raw[1]
    if raw[0] == 0 and raw[1] and raw[1] % (PRIORITY_STEP >> 8) == 0:
        return BridgeId(raw[1] << 8, 0, mac, nonstandard=True)
    return BridgeId(value & PRIORITY_MASK, value & SYS_ID_EXT_MASK, mac)


def format_bridge_id(raw: bytes) -> str:
    """dot1dStpDesignatedRoot as text, or the raw hex if it is not one."""
    parsed = parse_bridge_id(raw)
    if parsed is None:
        return raw.hex() if raw else ""
    return str(parsed)


ZERO_MAC = "00:00:00:00:00:00"


def reports_nothing(data: StpData) -> bool:
    """The agent answers dot1dStp* and says nothing with it.

    Four D-Link switches on the network this was written for run RSTP —
    their CLI names the root, the root port and the cost — and answer
    every BRIDGE-MIB object with a zero: designated root
    `00 00 00 00 00 00 00 00`, priority 0, no topology changes, and
    either an empty dot1dStpPortTable or one where every port is
    disabled. That is not a tree that failed to converge, which is what
    the heuristic below would have called it. It is a switch whose
    spanning tree is simply not on the wire, and saying so is the
    difference between a diagnosis and a guess.
    """
    if data.root_mac not in ("", ZERO_MAC):
        return False
    if data.top_changes:
        return False
    active = [p for p in data.ports.values() if p.state != STATE_DISABLED]
    return not active


def judge(data: StpData) -> StpData:
    """Fills in `operating` and `reason` — the whole point of the module.

    Three ways to decide, in order of how much they prove:

    1. the bridge accepted somebody else's root. A switch with its tree
       off names itself, at cost zero, always; one that names another
       bridge at a cost above zero has processed a BPDU. Nothing else
       produces that;
    2. a neighbour confirms this switch as the root (judge_network,
       run once the whole network is in hand). "I am the root" reads
       the same from the real root and from a switch with STP off —
       from inside one device they cannot be told apart. From outside
       they can;
    3. the old heuristic: enabled ports, ports out of the disabled
       state, and evidence that the tree converged at some point.

    The first two were added because the third is history-based, and
    history is exactly what a tree switched on an hour ago does not
    have: dot1dStpTimeSinceTopologyChange equals the uptime and
    TopChanges is zero, so a freshly converged tree reads as one that
    never converged.
    """
    if not data.supported:
        data.operating = False
        data.reason = "the switch does not answer dot1dStp* at all"
        data.reason_code, data.reason_params = "not_supported", {}
        return data
    foreign = (
        data.root_mac
        and data.root_mac != ZERO_MAC
        and data.root_mac not in data.own_macs
        and data.root_cost > 0
    )
    if foreign:
        data.operating = True
        data.reason = (
            f"accepted an external root ({data.designated_root}) at cost "
            f"{data.root_cost} — only a bridge processing BPDUs does that"
        )
        data.reason_code = "foreign_root"
        data.reason_params = {"root": data.designated_root, "cost": data.root_cost}
        return data
    if reports_nothing(data):
        data.operating = False
        data.reason = (
            "answers dot1dStp* with nothing at all: zero Bridge ID, no "
            "topology changes and no port out of the disabled state. The "
            "tree may well be running — this model does not put it in "
            "BRIDGE-MIB. Check the switch's own CLI."
        )
        data.reason_code, data.reason_params = "reports_nothing", {}
        return data
    enabled = [p for p in data.ports.values() if p.enabled]
    active = [p for p in data.ports.values() if p.state != STATE_DISABLED]
    if not enabled:
        data.operating = False
        data.reason = "no port has dot1dStpPortEnable = enabled"
        data.reason_code, data.reason_params = "no_port_enabled", {}
        return data
    if not active:
        data.operating = False
        data.reason = "every port is in state disabled(1)"
        data.reason_code, data.reason_params = "all_disabled", {}
        return data
    if data.root_mac in ("", ZERO_MAC):
        # A bridge in a tree knows its root — itself or somebody else.
        # There is no third option, so the historical heuristic below
        # has nothing to work with here and must not be allowed to
        # guess. RouterOS implements dot1dStpPortTable and none of the
        # dot1dStp scalars past priority, so it answers "no root" with
        # a TimeSinceTopologyChange of zero against a six-week uptime —
        # which reads as "the tree converged long ago". Three of those
        # became a second spanning tree called "unknown" and a
        # stp_fragmented alarm that raised, cleared and raised again.
        data.operating = False
        data.reason = (
            "answers dot1dStp* and names no root at all (designated root "
            f"{data.designated_root or 'empty'}, cost {data.root_cost}). "
            "A bridge taking part in a tree knows its root, its own "
            "address or another's; this agent implements the port table "
            "and not the scalars around it"
        )
        data.reason_code = "no_root"
        data.reason_params = {"root": data.designated_root, "cost": data.root_cost}
        return data
    converged = data.top_changes > 0 or (
        data.sys_uptime > 0
        and data.sys_uptime - data.time_since_change > CONVERGED_MARGIN_TICKS
    )
    if not converged:
        data.operating = False
        data.reason = (
            f"the tree never converged: topology changes "
            f"{data.top_changes}, time since change "
            f"{data.time_since_change} ticks vs uptime {data.sys_uptime}"
        )
        data.reason_code = "never_converged"
        data.reason_params = _history(data)
        return data
    data.operating = True
    data.reason = (
        f"the tree converged: {data.top_changes} topology change(s), "
        f"last one {data.time_since_change} ticks ago against an uptime "
        f"of {data.sys_uptime}"
    )
    data.reason_code = "converged"
    data.reason_params = _history(data)
    return data


def _history(data: StpData) -> dict:
    """The numbers the history-based verdict rests on, in seconds"""
    return {
        "changes": data.top_changes,
        "since": data.time_since_change / 100.0,
        "uptime": data.sys_uptime / 100.0,
    }


def judge_network(per_switch: dict[str, StpData]) -> dict[str, StpData]:
    """The second test, which needs more than one switch to apply.

    The real root and a switch with its tree switched off both answer
    "the root is me, at cost zero". Inside one device that is the end
    of the matter. Across the network it is not: if another switch —
    one already known to be operating because it accepted an external
    root — names this switch's MAC as its root, then this switch is
    the root, and its own zeros stop being ambiguous.

    A single polled switch has no such witness and keeps whatever the
    per-switch test decided.
    """
    if len(per_switch) < 2:
        return per_switch
    witnesses: dict[str, list[str]] = {}
    for ip, data in per_switch.items():
        if not data.operating or not data.root_mac:
            continue
        witnesses.setdefault(data.root_mac, []).append(ip)
    for ip, data in per_switch.items():
        if data.operating:
            continue
        confirming: list[str] = []
        matched = ""
        for mac in sorted(data.own_macs):
            others = [o for o in witnesses.get(mac, []) if o != ip]
            if others:
                matched = matched or mac
                confirming.extend(others)
        if not confirming:
            continue
        data.operating = True
        data.confirmed_root = True
        data.confirmed_root_mac = matched
        data.reason = (
            f"the root: {len(confirming)} neighbour(s) "
            f"({', '.join(sorted(confirming))}) follow this switch's own "
            f"address, so its zeros are the root's, not a disabled tree's"
        )
        data.reason_code = "root_confirmed"
        data.reason_params = {"count": len(confirming), "neighbours": sorted(confirming)}
    return per_switch


async def collect_stp(
    collector, host: str, port_to_ifindex: dict[int, int],
    own_macs: set[str] | None = None,
    oper_status: dict[int, bool] | None = None,
):
    """Walks BRIDGE-MIB dot1dStp* of one switch and judges the result.

    A switch without the objects (or with SNMP access to them denied)
    comes back with supported=False, which reads as "not operating"
    everywhere downstream.
    """
    data = StpData(own_macs=set(own_macs or ()))

    uptime = await collector._get(host, OID_SYS_UPTIME)
    if uptime is not None:
        try:
            data.sys_uptime = int(uptime)
        except (TypeError, ValueError):
            data.sys_uptime = 0

    spec = await collector._get(host, OID_STP_PROTOCOL_SPEC)
    if spec is None:
        return judge(data)
    try:
        data.protocol_spec = int(spec)
    except (TypeError, ValueError):
        return judge(data)
    data.supported = True

    for oid, attr in (
        (OID_STP_PRIORITY, "priority"),
        (OID_STP_TIME_SINCE_CHANGE, "time_since_change"),
        (OID_STP_TOP_CHANGES, "top_changes"),
        (OID_STP_ROOT_COST, "root_cost"),
        (OID_STP_ROOT_PORT, "root_port"),
    ):
        value = await collector._get(host, oid)
        if value is not None:
            try:
                setattr(data, attr, int(value))
            except (TypeError, ValueError):
                pass
    root = await collector._get(host, OID_STP_DESIGNATED_ROOT)
    if root is not None:
        parsed = parse_bridge_id(as_octets(root))
        if parsed is not None:
            data.designated_root = str(parsed)
            data.root_nonstandard = parsed.nonstandard
        else:
            data.designated_root = as_octets(root).hex()
    version = await collector._get(host, OID_STP_VERSION)
    if version is not None:
        try:
            data.version = int(version)
        except (TypeError, ValueError):
            data.version = None

    def port(bridge_port: int) -> StpPort:
        entry = data.ports.get(bridge_port)
        if entry is None:
            if_index = port_to_ifindex.get(bridge_port)
            entry = StpPort(
                bridge_port=bridge_port,
                if_index=if_index,
                link_up=(oper_status or {}).get(if_index),
            )
            data.ports[bridge_port] = entry
        return entry

    async for suffix, value in collector._walk(host, OID_STP_PORT_STATE):
        port(suffix[0]).state = int(value)
    async for suffix, value in collector._walk(host, OID_STP_PORT_ENABLE):
        port(suffix[0]).enabled = int(value) == 1
    async for suffix, value in collector._walk(host, OID_STP_PORT_PATH_COST):
        port(suffix[0]).path_cost = int(value)
    async for suffix, value in collector._walk(host, OID_STP_PORT_DESIGNATED_ROOT):
        parsed = parse_bridge_id(as_octets(value))
        port(suffix[0]).designated_root = (
            str(parsed) if parsed is not None else ""
        )
        if parsed is not None and parsed.nonstandard:
            data.root_nonstandard = True
    async for suffix, value in collector._walk(host, OID_STP_PORT_DESIGNATED_COST):
        port(suffix[0]).designated_cost = int(value)
    async for suffix, value in collector._walk(host, OID_STP_PORT_DESIGNATED_BRIDGE):
        port(suffix[0]).designated_bridge = format_bridge_id(as_octets(value))
    # RSTP extension: present only on agents that implement it
    async for suffix, value in collector._walk(host, OID_STP_EXT_ADMIN_EDGE):
        port(suffix[0]).admin_edge = int(value) == 1
    async for suffix, value in collector._walk(host, OID_STP_EXT_OPER_EDGE):
        port(suffix[0]).oper_edge = int(value) == 1

    if data.root_nonstandard:
        # Once per host per poll, and loudly: silently repairing a
        # vendor's encoding would leave the operator wondering why
        # MoonLan and the switch's own web interface disagree.
        log.warning(
            "%s encodes the Bridge ID with the priority in the low byte "
            "(its own reading of the root would be %d times smaller); "
            "MoonLan corrects it to %s",
            host, 256, data.designated_root or "an unreadable value",
        )
    return judge(data)


def rootless(per_switch: dict[str, StpData]) -> list[str]:
    """Switches that answer dot1dStp* and name no root.

    Not the same as `reports_nothing`, where the whole subtree is
    zeros: these have a real port table with real states and costs,
    and simply do not implement the scalars that hold the root. They
    have to be listed rather than counted — a switch with no root is
    not a tree of its own, and treating it as one is how three
    RouterOS boxes became a second spanning tree called "unknown".
    """
    return sorted(
        ip for ip, data in per_switch.items()
        if data.supported
        and not data.effective_root_mac
        and not reports_nothing(data)
    )


def network_verdict(per_switch: dict[str, StpData]) -> dict:
    """The one-line answer for the whole network.

    verdict: "not_operating" — nobody is running a tree;
             "single" — every operating switch agrees on one root;
             "fragmented" — operating switches report different roots.

    A switch that names no root is in none of those counts. It is
    listed under `rootless` instead, because it is still worth seeing.
    """
    operating = {ip: s for ip, s in per_switch.items() if s.operating}
    no_root = rootless(per_switch)
    if not operating:
        return {
            "verdict": "not_operating",
            "roots": {},
            "operating": [],
            "rootless": no_root,
            "total": len(per_switch),
        }
    # Grouped by the root's MAC, not by the text of its Bridge ID. The
    # MAC is the identity; the priority beside it is a number two
    # agents can disagree about (see parse_bridge_id), and grouping by
    # the string turned one root into two and raised stp_fragmented on
    # a network with a single tree.
    by_mac: dict[str, list[str]] = {}
    labels: dict[str, str] = {}
    for ip, data in sorted(operating.items()):
        mac = data.effective_root_mac
        if not mac:
            # It used to be filed under the string "unknown", which
            # then lived on as a perfectly good group key and counted
            # as a second tree. The absence of a value is not a value —
            # the same rule v0.6.4 applied to zero and v0.6.11 to the
            # Bridge ID, arrived at here for the third time.
            continue
        by_mac.setdefault(mac, []).append(ip)
        # A switch that reports the standard encoding names the group:
        # where two spellings of one root meet, the right one wins, and
        # a confirmed root — which reports zeros about itself — never
        # gets to name anything.
        if data.confirmed_root:
            continue
        if mac not in labels or not data.root_nonstandard:
            labels[mac] = data.designated_root or "unknown"
    roots = {
        labels.get(mac, mac): ips for mac, ips in by_mac.items()
    }
    return {
        # Fragmentation means two or more real, named roots. One root
        # and a handful of switches that name none is one tree.
        "verdict": (
            "not_operating" if not by_mac
            else "single" if len(by_mac) == 1
            else "fragmented"
        ),
        "roots": roots,
        "operating": sorted(operating),
        "rootless": no_root,
        "total": len(per_switch),
    }
