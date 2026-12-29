"""Building the network topology from data collected from switches.

Algorithm (v0.4.4) — a tree grown from the root:

1. LACP: the ifIndex of every physical member port is mapped to the
   aggregate's ifIndex, so the aggregate takes part in all computations
   (links, uplinks, host binding) as a single logical port.
2. A switch is recognized in neighbors' FDB tables by any MAC from its
   own_macs set (bridge base MAC, interface MACs, management-IP MAC),
   not only by dot1dBaseBridgeAddress: real frames are sent from
   interface MACs.
3. Root selection: the switch that sees the largest number of other
   switches in its FDB; ties are broken by FDB size. In practice this
   is the core of the star — it sees everyone, while access switches
   often do not see the core at all (one-way visibility is a permanent
   property of some networks, not a glitch).
4. Branch split: every switch X != root belongs to the branch of the
   root port where the root sees X. A single-switch branch produces a
   direct link root—X. Inside a multi-switch branch the switch nearest
   to the root is the one that sees the other members on ports other
   than its own uplink; it becomes the sub-root for the rest. If the
   order cannot be determined, all members are linked to the root
   directly with a WARNING.
5. Links between different branches are FORBIDDEN — this invariant
   removes false ray-to-ray links (a ray can see stray MACs of another
   ray through the core) and the flicker they cause.
6. Uplink of X: the port where X sees own_macs of anyone OUTSIDE its
   own branch (the root and other branches are all visible only through
   the uplink). It becomes b_port of the link to X ("?" if X sees
   nobody). Uplink and trunk ports are excluded from host binding.
7. A switch the root does not see is attached through its own
   sightings (of the root or of a branch member); if it sees nobody,
   it is left unlinked with a WARNING.
8. End devices. MACs on non-trunk ports are hosts; a host is bound to
   the port with the fewest other MACs. More than unmanaged_threshold
   hosts on one port become a "switch without SNMP" pseudo node.
9. A MAC seen ONLY on trunk ports sits behind equipment nobody polls.
   It is placed on the trunk of the switch that has the best claim to
   it — a downlink before an uplink, the deeper switch before the
   shallower one — and marked approximate, instead of disappearing.

v0.6 adds LLDP on top of steps 3-7. Where two polled switches name
each other over LLDP, the link and both its ports come from LLDP and
carry source="lldp"/"both"; the FDB inference then only fills the gaps
(source="fdb"). Ports carrying forwarded LLDP frames are excluded —
see lldp.analyse_ports. Disagreements between the two sources are
collected in info["lldp_mismatches"] and printed by `diag --topology`
rather than silently resolved.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from collections import Counter
from dataclasses import dataclass, field
from typing import Iterable

from .snmp_collector import STATE_UNREACHABLE, SwitchData, aggregate_port

log = logging.getLogger(__name__)

UNMANAGED_THRESHOLD = 3  # hosts per port; more — draw a pseudo-switch
AUX_SWITCH_MAC_MIN_BLOCK = 4  # minimum contiguous own_macs block length
AUX_SWITCH_MAC_MAX_OFFSET = 8  # max distance above block_max (1..8)


@dataclass
class TopologyState:
    """Thread-safe storage of the current topology."""

    switches: list[dict] = field(default_factory=list)
    links: list[dict] = field(default_factory=list)
    hosts: list[dict] = field(default_factory=list)
    pseudo_switches: list[dict] = field(default_factory=list)
    # switches LLDP found behind our ports that nobody polls
    bridges: list[dict] = field(default_factory=list)
    # one node per port that leaves the network (config.uplink_ports)
    external_networks: list[dict] = field(default_factory=list)
    vlan_names: dict[int, str] = field(default_factory=dict)
    # known devices that sit on no port of a polled switch: they are
    # inventory and search results, but nothing is drawn for them
    unlocated: list[dict] = field(default_factory=list)
    # one node per port whose devices are all offline right now
    offline_groups: list[dict] = field(default_factory=list)
    # one node per trunk carrying devices that have no place of their
    # own: seen through that cable, somewhere past it
    trunk_groups: list[dict] = field(default_factory=list)
    # spanning tree: the per-switch report and the network verdict
    stp: dict = field(default_factory=dict)
    last_scan: float = 0.0
    # A scan that raises leaves the previous map in place. Without
    # these three the UI showed "no data yet" — the same thing it shows
    # a second after startup — and a crash in the topology builder was
    # indistinguishable from a service that had only just come up.
    last_scan_ok: float = 0.0
    last_error: str = ""
    last_error_ts: float = 0.0
    scanning: bool = False
    # Progress of the scan running right now, and what the last one
    # could not finish. Ten minutes of a map that did not move, with
    # nothing in the interface saying so, sent the operator to
    # journalctl to find out whether anything was happening at all.
    scan_started_at: float = 0.0
    scan_total: int = 0
    scan_done: int = 0
    scan_over_budget: list[str] = field(default_factory=list)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def scan_started(self, total: int) -> None:
        with self._lock:
            self.scanning = True
            self.scan_started_at = time.time()
            self.scan_total = total
            self.scan_done = 0

    def host_polled(self) -> None:
        """One more switch has answered, or run out of budget."""
        with self._lock:
            self.scan_done += 1

    def scan_ended(self, over_budget: list[str]) -> None:
        with self._lock:
            self.scanning = False
            self.scan_over_budget = list(over_budget)

    def scan_progress(self) -> dict:
        with self._lock:
            return {
                "scanning": self.scanning,
                "scan_started_at": self.scan_started_at,
                "scan_total": self.scan_total,
                "scan_done": self.scan_done,
                "scan_over_budget": list(self.scan_over_budget),
            }

    def update(
        self,
        switches: list[dict],
        links: list[dict],
        hosts: list[dict],
        pseudo_switches: list[dict],
        vlan_names: dict[int, str],
        unlocated: list[dict] | None = None,
        offline_groups: list[dict] | None = None,
        bridges: list[dict] | None = None,
        stp: dict | None = None,
        external_networks: list[dict] | None = None,
        trunk_groups: list[dict] | None = None,
        scanned_at: float | None = None,
    ) -> None:
        """`scanned_at` is when the map's data is from, if not now: the
        map drawn at the start from saved readings is as old as the
        newest of them (v0.8.7), not as new as the start."""
        with self._lock:
            self.switches = switches
            self.links = links
            self.hosts = hosts
            self.pseudo_switches = pseudo_switches
            self.vlan_names = vlan_names
            self.unlocated = unlocated or []
            self.offline_groups = offline_groups or []
            self.trunk_groups = trunk_groups or []
            self.bridges = bridges or []
            self.external_networks = external_networks or []
            self.stp = stp or {}
            self.last_scan = scanned_at or time.time()
            self.last_scan_ok = self.last_scan
            self.last_error = ""
            self.last_error_ts = 0.0

    def scan_failed(self, error: BaseException) -> None:
        """Records a failed scan without touching the map it produced
        last time: stale data with a visible warning beats an empty
        screen that says nothing."""
        with self._lock:
            self.last_error = f"{type(error).__name__}: {error}"
            self.last_error_ts = time.time()

    def as_dict(self) -> dict:
        with self._lock:
            return {
                "switches": self.switches,
                "links": self.links,
                "hosts": self.hosts,
                "pseudo_switches": self.pseudo_switches,
                "bridges": self.bridges,
                "external_networks": self.external_networks,
                "vlan_names": self.vlan_names,
                "unlocated": self.unlocated,
                "offline_groups": self.offline_groups,
                "trunk_groups": self.trunk_groups,
                "stp": self.stp,
                "last_scan": self.last_scan,
                "last_scan_ok": self.last_scan_ok,
                "last_error": self.last_error,
                "last_error_ts": self.last_error_ts,
                "scanning": self.scanning,
                "scan_started_at": self.scan_started_at,
                "scan_total": self.scan_total,
                "scan_done": self.scan_done,
                "scan_over_budget": list(self.scan_over_budget),
            }

    def search(self, query: str) -> list[dict]:
        q = query.strip().lower()
        if not q:
            return []
        found: list[dict] = []
        with self._lock:
            for sw in self.switches:
                haystack = f"{sw['name']} {sw['ip']} {sw.get('mac', '')}".lower()
                if q in haystack:
                    found.append({"type": "switch", **sw})
            for host in self.hosts + self.unlocated:
                haystack = (
                    f"{host['mac']} {host.get('name', '')} {host.get('ip', '')}"
                ).lower()
                if q in haystack:
                    found.append({"type": "host", **host})
        return found


class FdbStability:
    """Smoothing of FDB aging between polls.

    A neighbor's MAC can age out of the FDB by the time of a poll, which
    makes the link set flicker. An entry from previous polls lives for
    ttl cycles until confirmed by fresh data; confirmation resets the
    countdown. The merged FDB is used only for computing links and
    uplink ports; host binding and last_seen use fresh data.
    """

    def __init__(self, ttl: int = 3):
        self.ttl = ttl
        # ip -> mac -> [if_index, polls remaining]
        self._cache: dict[str, dict[str, list[int]]] = {}

    def merge(
        self, sw_ip: str, fresh: dict[str, int], confirm: bool = True,
        ports: set[int] | None = None,
    ) -> dict[str, int]:
        """Merges this poll's table with the smoothed one.

        `confirm=False` says the table is not this poll's: it is the
        last reading that did arrive, kept because the switch ran out
        of its poll budget. Then the countdown still runs — a
        three-poll smoothing that is refreshed from a copy of itself
        never expires, and stops being smoothing and starts being
        permanent memory — but the entries are not stamped fresh.

        The links behind that switch are still drawn from the saved
        reading: it is returned alongside the cache. Smoothing the
        aging of a table and drawing what the table said are two
        different things, and only the first must not be fed a copy.

        `ports` are the switch's ports in this poll. A remembered entry
        on any other index is dropped (v0.8.6): a synthetic port can be
        gone from the next poll — an aggregate that came apart, or a
        bridge-port that was never one — and an entry still pointing at
        it is how "-402792706" came to be a port name.
        """
        cache = self._cache.setdefault(sw_ip, {})
        for mac in list(cache):
            cache[mac][1] -= 1
            if cache[mac][1] < 0:  # survived ttl unconfirmed polls
                del cache[mac]
            elif ports is not None and cache[mac][0] not in ports:
                del cache[mac]
        if not confirm:
            merged = {mac: entry[0] for mac, entry in cache.items()}
            merged.update(fresh)
            return merged
        for mac, if_index in fresh.items():
            cache[mac] = [if_index, self.ttl]
        return {mac: entry[0] for mac, entry in cache.items()}


# (switch, ifIndex) pairs already reported as having no port — once each
_nameless_ports: set[tuple[str, int]] = set()


def port_name(sw: SwitchData, if_index: int) -> str:
    """The port's name; its ifIndex when the interface has none.

    Never a negative number (v0.8.6). A negative index is a synthetic
    port, and one that is not in this poll's port table has no name to
    give: "" — the caller places nothing on it and draws a link end as
    "?". It used to come back as str(if_index), and that is how
    "-402792706" became the port of three devices in the database.
    """
    port = sw.ports.get(if_index)
    if port and port.name:
        return port.name
    if if_index < 0:
        key = (sw.ip, if_index)
        if key not in _nameless_ports:
            _nameless_ports.add(key)
            log.warning(
                "%s: synthetic port %d is not in this poll's port table — "
                "nothing is placed on it", sw.ip, if_index,
            )
        return ""
    return str(if_index)


def _lag_info(sw: SwitchData, port: int) -> tuple[list[str], list[bool], int]:
    """The aggregate's physical members: names, oper states and the
    total speed of the ACTIVE members only — a degraded LAG must not
    pretend to have its full capacity.

    A positive port is an IEEE8023-LAG-MIB aggregate ifIndex; a negative
    one is a synthetic bridge-port whose members were inferred from the
    dot1dBasePortIfIndex gaps (SwitchData.lag_groups).
    """
    if port < 0:
        members = sorted(sw.lag_groups.get(-port, []))
    else:
        members = sorted(m for m, agg in sw.lag_members.items() if agg == port)
    names = [port_name(sw, m) for m in members]
    states = [bool(sw.ports[m].oper_up) if m in sw.ports else False
              for m in members]
    speed = sum(
        sw.ports[m].speed_mbps
        for m, up in zip(members, states) if up and m in sw.ports
    )
    return names, states, speed


def port_up(sw: SwitchData, if_index: int) -> bool:
    """A port's state as the ports panel shows it (v0.8.11).

    An aggregate is up while one of its members is: a synthetic port
    has no state of its own at all (its oper_up stays False), and an
    IEEE8023-LAG-MIB aggregate's says less than its members do.
    `diag --topology` printed [LAG Gi0/1+Gi0/2 DOWN] with both
    members working.
    """
    if if_index < 0:
        members = sw.lag_groups.get(-if_index, [])
    else:
        members = [m for m, agg in sw.lag_members.items() if agg == if_index]
    known = [sw.ports[m] for m in members if m in sw.ports]
    if known:
        return any(port.oper_up for port in known)
    port = sw.ports.get(if_index)
    return bool(port and port.oper_up)


def _make_link(
    a: SwitchData, pa: int | None, b: SwitchData, pb: int | None,
    source: str = "fdb",
) -> dict:
    """Link A(pA)—B(pB); a None port means that side is unknown ("?").

    `source` says where the link came from: "fdb" — inferred from the
    MAC tables, "lldp" — the two devices told us about each other,
    "both" — inferred and then confirmed. A reader deserves to know
    which of the two it is looking at.
    """
    link = {
        "a": a.ip,
        "b": b.ip,
        "a_port": (port_name(a, pa) or "?") if pa is not None else "?",
        "b_port": (port_name(b, pb) or "?") if pb is not None else "?",
        "speed_mbps": 0,
        "lag": None,
        "source": source,
    }
    a_members, a_states, a_speed = (
        _lag_info(a, pa) if pa is not None else ([], [], 0)
    )
    b_members, b_states, b_speed = (
        _lag_info(b, pb) if pb is not None else ([], [], 0)
    )
    if a_members or b_members:
        members = a_members if len(a_members) >= len(b_members) else b_members
        # traffic flows only through members that are up on both ends;
        # with one side unknown, trust the side we can see
        active_counts = [sum(s) for m, s in ((a_members, a_states),
                                             (b_members, b_states)) if m]
        link["lag"] = {
            "members": members,
            "count": len(members),
            "active": min(active_counts),
            "a_members": a_members,
            "b_members": b_members,
            "a_states": a_states,
            "b_states": b_states,
        }
        # the slower side limits the aggregate when both are known;
        # speeds already count only the active members
        if a_members and b_members:
            link["speed_mbps"] = min(a_speed, b_speed)
        else:
            link["speed_mbps"] = a_speed or b_speed
    else:
        port = None
        if pa is not None:
            port = a.ports.get(pa)
        if port is None and pb is not None:
            port = b.ports.get(pb)
        link["speed_mbps"] = port.speed_mbps if port else 0
    # A synthetic bridge-port (negative ifIndex, absent from
    # dot1dBasePortIfIndex) on either side means a LAG trunk on switches
    # that do not expose IEEE8023-LAG-MIB (e.g. D-Link)
    if (pa is not None and pa < 0) or (pb is not None and pb < 0):
        if link["lag"] is None:
            link["lag"] = {"trunk": True}
        else:
            link["lag"]["trunk"] = True
    # the number each end's switch gives the aggregate, where it says
    # (v0.8.15); no key at all where it does not
    for side, sw, port in (("a", a, pa), ("b", b, pb)):
        if port is not None and port < 0 and link["lag"] is not None:
            number = sw.lag_ids.get(-port)
            if number is not None:
                link["lag"][f"{side}_id"] = number
    return link


def resolve_remote_port(
    sw: SwitchData, port_id: str, port_desc: str
) -> tuple[int | None, str]:
    """A neighbour's port id, as OUR port table knows it.

    LLDP reports the far end's port the way that device names it
    (ifName, a port MAC, or a private "local" string). When it can be
    matched to a real interface of the polled switch, the ifIndex comes
    with it — links then get speeds and LAG composition. Otherwise the
    raw string is kept: naming the port wrongly is worse than quoting
    the neighbour.
    """
    for candidate in (port_id, port_desc):
        key = (candidate or "").strip().lower()
        if not key:
            continue
        for port in sw.ports.values():
            if port.if_index < 0:
                continue
            if key in {
                (port.name or "").lower(), str(port.if_index), port.mac
            }:
                return port.if_index, port.name or str(port.if_index)
    return None, (port_id or port_desc or "?")


def _stp_blocking_names(sw: SwitchData) -> set[str]:
    """Ports a running spanning tree holds in blocking on this switch."""
    stp = getattr(sw, "stp", None)
    if stp is None or not getattr(stp, "operating", False):
        return set()
    return {p.name for p in stp.blocking_ports() if p.name}


def second_cables(switches: list[SwitchData]) -> dict[str, set[int]]:
    """Ports `lldp.analyse_ports` took for forwarded LLDP that are a
    second cable to the same switch (v0.7.9).

    One neighbour on two ports of a switch is the first sign of LLDP
    forwarding, and from one end alone it is the right reading. Two
    cables between two switches with no LAG look exactly the same from
    either end; both ends together tell them apart. It is a second
    cable when all of this holds:

    - both switches are polled and each names the other on the same
      number of ports, two or more;
    - each cable is reported port for port from both ends: our port
      names their port, and their port names ours back;
    - nobody else talks on any of these ports;
    - where a MAC table has the other switch at all, it is behind one
      of these ports;
    - spanning tree holds one of the cables in blocking at one end:
      two cables with nothing blocked would be a loop.

    Forwarding brings a neighbour's frames to a port it is not cabled
    to, and that port has a cable — and a neighbour — of its own. The
    mutual agreement alone proves nothing (forwarding is symmetric);
    together with one talker per port and a blocked cable it does.

    Returns switch ip -> the physical ports to take off its
    `lldp_forwarded`.
    """
    mac_to_switch: dict[str, SwitchData] = {}
    for sw in switches:
        for mac in sw.own_macs | ({sw.bridge_mac} if sw.bridge_mac else set()):
            mac_to_switch.setdefault(mac, sw)
    by_ip = {sw.ip: sw for sw in switches}
    # ip -> logical port -> chassis ids heard on it
    talkers: dict[str, dict[int, set[str]]] = {}
    # ip -> logical port -> its physical ports with LLDP on them
    physical: dict[str, dict[int, set[int]]] = {}
    # ip -> other ip -> our logical port -> the other's ports it names
    names: dict[str, dict[str, dict[int, set[int | None]]]] = {}
    for sw in switches:
        for neighbor in sw.lldp_neighbors:
            if neighbor.local_ifindex is None:
                continue
            local = aggregate_port(sw, neighbor.local_ifindex)
            talkers.setdefault(sw.ip, {}).setdefault(local, set()).add(
                neighbor.chassis_id
            )
            physical.setdefault(sw.ip, {}).setdefault(local, set()).add(
                neighbor.local_ifindex
            )
            other = mac_to_switch.get(neighbor.chassis_id)
            if other is None or other.ip == sw.ip:
                continue
            remote, _ = resolve_remote_port(
                other, neighbor.port_id, neighbor.port_desc
            )
            if remote is not None:
                remote = aggregate_port(other, remote)
            names.setdefault(sw.ip, {}).setdefault(other.ip, {}).setdefault(
                local, set()
            ).add(remote)

    def macs_behind(sw: SwitchData, other: SwitchData) -> set[int]:
        macs = other.own_macs | ({other.bridge_mac} if other.bridge_mac else set())
        return {aggregate_port(sw, sw.fdb[m]) for m in macs if m in sw.fdb}

    released: dict[str, set[int]] = {}
    for ip, others in names.items():
        sw = by_ip[ip]
        for other_ip, ours in others.items():
            theirs = names.get(other_ip, {}).get(ip, {})
            if len(ours) < 2 or len(theirs) != len(ours):
                continue
            cables = _port_for_port(ours, theirs)
            if cables is None:
                continue
            other = by_ip[other_ip]
            if any(len(talkers[ip][port]) != 1 for port, _ in cables):
                continue
            if any(len(talkers[other_ip][remote]) != 1 for _, remote in cables):
                continue
            if not macs_behind(sw, other) <= set(ours):
                continue
            if not macs_behind(other, sw) <= set(theirs):
                continue
            ours_blocked = _stp_blocking_names(sw)
            theirs_blocked = _stp_blocking_names(other)
            if not any(
                port_name(sw, port) in ours_blocked
                or port_name(other, remote) in theirs_blocked
                for port, remote in cables
            ):
                continue
            for port, remote in cables:
                released.setdefault(ip, set()).update(physical[ip][port])
                released.setdefault(other_ip, set()).update(
                    physical[other_ip][remote]
                )
    return released


def _port_for_port(
    ours: dict[int, set[int | None]], theirs: dict[int, set[int | None]]
) -> list[tuple[int, int]] | None:
    """(our port, their port) for every cable, when each of our ports
    names exactly one of theirs and that one names it back; else None."""
    cables = []
    for port, named in ours.items():
        remote = next(iter(named)) if len(named) == 1 else None
        if remote is None or theirs.get(remote) != {port}:
            return None
        cables.append((port, remote))
    if len({remote for _, remote in cables}) != len(theirs):
        return None
    return cables


def lldp_link_candidates(
    switches: list[SwitchData],
) -> dict[frozenset, dict]:
    """Switch-to-switch links CONFIRMED by LLDP, keyed by the pair.

    A candidate needs one LLDP neighbour on the local port whose chassis
    id belongs to another polled switch. Ports carrying forwarded
    frames are skipped outright: `lldp.analyse_ports` has shown the
    neighbour is not on the port it claims, so there is nothing to
    build on.

    Ports with several LLDP devices behind them are skipped too: they
    are all real, but which of them is on the cable is not knowable.

    Being named by both ends does NOT rescue such a port, tempting as
    it looks. On the network this was written for, the RouterOS bridges
    of one segment forward LLDP frames in both directions, so access-sw-1 and
    an access switch two hops apart name each other, each on a port of its
    own, as confidently as two devices sharing a cable. Forwarding is
    symmetric; mutual agreement is therefore not evidence of adjacency,
    and reading it as such drew the link straight back.

    Each side's own end comes from its own local port table, which is
    the reliable half of the exchange; the far end is resolved from
    lldpRemPortId and only falls back to the raw string.
    """
    mac_to_switch: dict[str, SwitchData] = {}
    for sw in switches:
        for mac in sw.own_macs | ({sw.bridge_mac} if sw.bridge_mac else set()):
            mac_to_switch.setdefault(mac, sw)

    candidates: dict[frozenset, dict] = {}
    for sw in switches:
        for neighbor in sw.lldp_neighbors:
            if neighbor.local_ifindex is None:
                continue
            if neighbor.local_ifindex in sw.lldp_forwarded:
                continue
            if neighbor.local_ifindex in sw.lldp_crowded:
                continue
            other = mac_to_switch.get(neighbor.chassis_id)
            if other is None or other.ip == sw.ip:
                continue
            key = frozenset({sw.ip, other.ip})
            entry = candidates.setdefault(key, {})
            # An aggregate is one link, not one per member: both members
            # of a LACP bundle see the neighbour, and naming the link
            # after whichever member came last would contradict the LAG
            # the rest of the map draws.
            local = aggregate_port(sw, neighbor.local_ifindex)
            # Two cables to the same switch (no LAG): the link is the one
            # carrying traffic — not the one STP blocks — else the lower
            # port, not whichever LLDP listed last. The other cable is
            # drawn beside it (parallel_links).
            held = entry.get(sw.ip)
            if held is not None and held["if_index"] != local:
                blocked = _stp_blocking_names(sw)
                rank = lambda index: (port_name(sw, index) in blocked, index)
                if rank(held["if_index"]) <= rank(local):
                    continue
            entry[sw.ip] = {
                "if_index": local,
                "name": port_name(sw, local),
                "matched_by": neighbor.port_matched_by,
            }
            # what this switch says the far end's port is — used only
            # when the far end does not report the link itself
            remote_index, remote_name = resolve_remote_port(
                other, neighbor.port_id, neighbor.port_desc
            )
            if remote_index is not None:
                remote_index = aggregate_port(other, remote_index)
                remote_name = port_name(other, remote_index)
            # the far end as seen from the cable chosen above
            entry["remote:" + other.ip] = {
                "if_index": remote_index,
                "name": remote_name,
                "matched_by": "remote",
            }
    resolved: dict[frozenset, dict] = {}
    for key, entry in candidates.items():
        sides = {}
        for ip in key:
            sides[ip] = entry.get(ip) or entry.get("remote:" + ip)
        if all(sides.values()):
            resolved[key] = sides
    return resolved


# LLDP capability -> what to call the device, most specific first. The
# order matters: a MikroTik announces bridge, router and sometimes
# wlanAccessPoint at once, and "router" is what an operator calls it.
DEVICE_KINDS = (
    ("router", "router"),
    ("wlanAccessPoint", "access_point"),
    ("telephone", "phone"),
    ("bridge", "bridge"),
    ("repeater", "repeater"),
    ("stationOnly", "station"),
)


# sysDescr runs from a bare model name to a paragraph of firmware
# build details. The first clause of the first line is the part a
# person would call the model.
MODEL_MAX_CHARS = 40


def short_model(sys_descr: str) -> str:
    """The model out of sysDescr, for a switch whose sysName is empty.

    Cut at the first line break and the first separator, because that
    is where the useful half ends on every device this has been tried
    on: "ES3528M ..." keeps the model, and a D-Link that answers with
    its whole firmware banner keeps the first clause of it.
    """
    text = (sys_descr or "").strip().splitlines()
    if not text:
        return ""
    head = text[0]
    for sep in (",", ";"):
        head = head.split(sep)[0]
    head = " ".join(head.split())
    if len(head) > MODEL_MAX_CHARS:
        head = head[:MODEL_MAX_CHARS - 1].rstrip() + "…"
    return head


# a port name split into its beginning and the number it ends with
PORT_NUMBER = re.compile(r"^(.*?)(\d+)$")


def port_prefix(sw: SwitchData) -> str | None:
    """The beginning every physical port of this switch has before its
    number — "GigabitEthernet1/0/" of "GigabitEthernet1/0/3", "ether"
    of "ether1", "1/" of "1/3" — or None (v0.7.10).

    The map's "numbers only" shows the bare number of a port only on a
    switch where that number names one port. None when there are no
    physical ports, when a name does not end in a number, and when the
    beginnings differ: a stack's "1/5" and "2/5" would both be "5", and
    a MikroTik's "ether1" and "sfp-sfpplus1" both "1". Aggregates, VLAN
    interfaces and synthetic bridge-ports are not physical and do not
    count — the same ports as `ports_total`.
    """
    prefix = None
    for if_index, port in sw.ports.items():
        if if_index <= 0 or not port.is_physical:
            continue
        match = PORT_NUMBER.match(port.name or "")
        if match is None:
            return None
        if prefix is None:
            prefix = match.group(1)
        elif match.group(1) != prefix:
            return None
    return prefix


def device_kind(capabilities: set[str], cap_known: bool) -> str:
    """What the neighbour says it is: "router", "phone", … or "unknown".

    "unknown" means it sent no capabilities TLV, not that MoonLan
    failed to work something out.
    """
    if not cap_known:
        return "unknown"
    for capability, kind in DEVICE_KINDS:
        if capability in capabilities:
            return kind
    return "other"


# RFC 1918 plus the addresses that are never a device of ours
_PRIVATE_PREFIXES = ("10.", "192.168.", "127.", "169.254.")


def is_private_ipv4(ip: str) -> bool:
    """True for an address that belongs inside a network, not outside."""
    if not ip or ":" in ip:
        return True  # IPv6: not judged here
    if ip.startswith(_PRIVATE_PREFIXES):
        return True
    parts = ip.split(".")
    if len(parts) != 4:
        return True
    try:
        first, second = int(parts[0]), int(parts[1])
    except ValueError:
        return True
    return first == 172 and 16 <= second <= 31


def _subnet24(ip: str) -> str:
    parts = ip.split(".")
    return ".".join(parts[:3]) if len(parts) == 4 else ""


def suspect_uplink_ports(
    switches: list[SwitchData],
    host_ips: list[tuple[str, str, str]],
    configured: set[tuple[str, str]],
    infrastructure: set[str] | None = None,
    infrastructure_macs: set[str] | None = None,
) -> dict[tuple[str, str], dict]:
    """Ports that look like a way out of the network, and why.

    `uplink_ports` works, but the only way to learn it exists is to
    read config.example.yaml — and meanwhile the branch to the provider
    sits on the map unmarked, with a public address behind it. Two
    signs, either of which is enough for a hint (never an alarm):

    - a device behind the port holds a public address;
    - an LLDP neighbour there is managed from a subnet MoonLan sees
      nowhere else, which is what a provider handover looks like from
      the inside.

    host_ips is (switch ip, port, address) for everything the map
    knows, which is also where the set of "subnets we can see" comes
    from. `infrastructure` is config.switches plus config.routers, and
    `infrastructure_macs` the MACs ARP ties to those addresses.

    A reason is returned as {kind, ip, name, text}: the parts so the UI
    can say it in the operator's language, and the English sentence for
    the log and for `diag`.
    """
    infrastructure = infrastructure or set()
    infrastructure_macs = infrastructure_macs or set()
    known_subnets = {
        _subnet24(ip) for _sw, _port, ip in host_ips if ip
    } | {_subnet24(sw.ip) for sw in switches}
    known_subnets.discard("")

    # A port with devices of ours behind it leads inward, whatever the
    # box on the cable is managed at: a MikroTik reachable at 10.1.5.6
    # with four of our own hosts behind it is a remote segment, not a
    # way out. Only the address of the neighbour itself is left to
    # judge by when nothing of ours answers there.
    leads_inward: set[tuple[str, str]] = set()
    for sw_ip, port, ip in host_ips:
        if ip and is_private_ipv4(ip) and _subnet24(ip) in known_subnets:
            leads_inward.add((sw_ip, port))
    # A port with our own kit behind it leads inward whatever addresses
    # that kit announces. Routers are deliberately kept out of the host
    # inventory, so core-sw Gi0/21 — the port to the main router — had no
    # host to speak for it and was flagged as a way OUT of the network,
    # which is the exact opposite of what it is.
    for sw in switches:
        for neighbor in sw.lldp_neighbors:
            if neighbor.local_ifindex is None:
                continue
            if (
                neighbor.chassis_id in infrastructure_macs
                or set(neighbor.mgmt_ips) & infrastructure
            ):
                leads_inward.add(
                    (sw.ip, port_name(sw, neighbor.local_ifindex))
                )

    suspects: dict[tuple[str, str], dict] = {}
    for sw_ip, port, ip in host_ips:
        if (sw_ip, port) in configured or (sw_ip, port) in suspects:
            continue
        if ip and not is_private_ipv4(ip):
            suspects[(sw_ip, port)] = {
                "kind": "public_address",
                "ip": ip,
                "name": "",
                "text": f"a device behind it answers at {ip}",
            }
    for sw in switches:
        for neighbor in sw.lldp_neighbors:
            if neighbor.local_ifindex is None:
                continue
            key = (sw.ip, port_name(sw, neighbor.local_ifindex))
            if key in configured or key in suspects or key in leads_inward:
                continue
            # A handover announces one address or two; our own router
            # announces one per VLAN, and some of those VLANs have no
            # device on the map. One foreign-looking address out of
            # dozens says nothing — a majority of them does.
            addresses = [a for a in neighbor.mgmt_ips if _subnet24(a)]
            foreign = [
                a for a in addresses if _subnet24(a) not in known_subnets
            ]
            if addresses and len(foreign) * 2 > len(addresses):
                name = neighbor.sys_name or neighbor.chassis_id
                where = (
                    foreign[0] if len(foreign) == 1
                    else f"{foreign[0]} and {len(foreign) - 1} more"
                )
                suspects[key] = {
                    "kind": "foreign_subnet",
                    # the first address, and how many more: the page
                    # says "and 3 more" in its own language
                    "ip": foreign[0],
                    "more": len(foreign) - 1,
                    "name": name,
                    "text": (
                        f"{name} is managed at {where}, in subnets "
                        f"MoonLan sees nowhere else, and nothing of "
                        f"ours answers behind this port"
                    ),
                }
    return suspects


def detect_bridges(
    switches: list[SwitchData],
    own_macs: set[str],
    trunks: dict[str, dict[int, str]],
) -> tuple[list[dict], list[dict], list[dict]]:
    """LLDP neighbours split by what they say about themselves.

    Three lists, not two: (bridges, other identified devices,
    unidentified). A MikroTik that announces `router` has identified
    itself perfectly well — calling it "an unidentified LLDP device",
    as v0.6.1 did, threw away the only description of it anyone had.
    Unidentified means one thing: no capabilities TLV at all.

    A bridge is a neighbour that SAYS it is one: `lldpRemSysCapEnabled`
    with the bridge bit, and a chassis id belonging to no polled switch
    — the six MikroTik boxes the September survey found, none of which
    answers SNMP.

    v0.6.0 also made a node out of every neighbour that sent no
    capabilities TLV, on the grounds that the absence proves nothing.
    On the real network that is a hundred and thirty IP cameras and
    desk phones: they would have been drawn as bridges and each would
    have raised an alarm. The absence still proves nothing — which is
    why such a device is returned separately and shown as an
    unidentified LLDP device, on its port and in its host card, with no
    node and no alarm.

    One exception, and it is about the switch rather than the
    neighbour: some agents (the HPE 1820 among them) never fill
    lldpRemSysCapEnabled for ANYONE. There the empty column says
    nothing about any particular neighbour, so a device that announces
    both a system name and a management address — a managed box, not a
    bare camera MAC — is taken as a bridge and marked `cap_assumed`.
    On the production network that is exactly one device,
    RouterOS-D behind access-sw-5, and no cameras: every one of them
    is a bare MAC with neither name nor address.

    One node per chassis id: a switch that forwards foreign LLDP frames
    would otherwise scatter the same device over several ports. The
    placement with the strongest claim wins — an untainted port before
    a forwarded one, an access port before a trunk.

    `port` is the port the map knows the neighbour on (v0.8.11). LLDP
    arrives on a physical member, while the devices behind an aggregate
    are on the aggregate: a router moved onto a LAG came in on Gi0/16
    while its MACs were under "LAG Gi0/15+Gi0/16", and nothing
    keyed by (switch, port) put the two together — no bridge took over
    its port, no name reached its host. The member is kept in
    `member_port` ("" when the port is no aggregate's); the ports panel
    reads the LLDP table itself and still shows it on the member's row.
    """
    best: dict[str, tuple] = {}
    found: dict[str, dict] = {}
    others: list[dict] = []
    unidentified: list[dict] = []
    for sw in switches:
        # does this agent fill the capabilities column at all?
        reports_caps = any(n.cap_known for n in sw.lldp_neighbors)
        for neighbor in sw.lldp_neighbors:
            if neighbor.local_ifindex is None:
                continue
            if neighbor.chassis_id in own_macs:
                continue  # a switch we poll ourselves — already a node
            if_index = neighbor.local_ifindex
            forwarded = if_index in sw.lldp_forwarded
            aggregate = aggregate_port(sw, if_index)
            is_trunk = aggregate in trunks.get(sw.ip, {})
            entry = {
                "lldp_crowded": if_index in sw.lldp_crowded,
                "chassis_id": neighbor.chassis_id,
                "name": neighbor.sys_name or neighbor.chassis_id,
                "sys_desc": neighbor.sys_desc,
                "mgmt_ip": neighbor.mgmt_ip,
                "mgmt_ips": list(neighbor.mgmt_ips),
                "switch": sw.ip,
                # the port the map knows: an aggregate's devices are on
                # the aggregate, and so is what LLDP found on a member
                "port": (
                    port_name(sw, aggregate) or port_name(sw, if_index)
                    if aggregate != if_index else port_name(sw, if_index)
                ),
                # the cable it came in on, for whoever needs to know
                "member_port": (
                    port_name(sw, if_index) if aggregate != if_index else ""
                ),
                "remote_port": neighbor.port_id or neighbor.port_desc,
                "port_matched_by": neighbor.port_matched_by,
                "capabilities": sorted(neighbor.cap_enabled),
                "cap_known": neighbor.cap_known,
                "kind": device_kind(neighbor.cap_enabled, neighbor.cap_known),
                "lldp_forwarded": forwarded,
                "trunk": is_trunk,
            }
            if neighbor.cap_known:
                claims_bridge = neighbor.is_bridge
                assumed = False
            else:
                claims_bridge = (
                    not reports_caps
                    and bool(neighbor.sys_name)
                    and bool(neighbor.mgmt_ip)
                )
                assumed = claims_bridge
            if not claims_bridge:
                entry["unidentified"] = not neighbor.cap_known
                if neighbor.cap_known:
                    others.append(entry)
                else:
                    unidentified.append(entry)
                continue
            entry["unidentified"] = False
            entry["cap_assumed"] = assumed
            entry["id"] = "bridge:" + neighbor.chassis_id
            claim = (forwarded, is_trunk, sw.ip, if_index)
            if neighbor.chassis_id in best and claim >= best[neighbor.chassis_id]:
                continue
            best[neighbor.chassis_id] = claim
            found[neighbor.chassis_id] = entry
    return (
        [found[chassis] for chassis in sorted(found)], others, unidentified
    )


def lldp_metadata(device: dict) -> dict:
    """What a host card shows of the LLDP neighbour the host is: a
    neighbour that is no bridge gets no node, and its name goes onto
    the host it belongs to."""
    return {
        "sys_name": device["name"] if device["name"] != device["chassis_id"]
        else "",
        "sys_desc": device["sys_desc"],
        "port_id": device["remote_port"],
        "mgmt_ips": device["mgmt_ips"],
        "capabilities": device["capabilities"],
        "cap_known": device["cap_known"],
        "kind": device["kind"],
    }


def normalized_fdb(switches: list[SwitchData]) -> dict[str, dict[str, int]]:
    """FDB per switch with aggregate members mapped to the aggregate.

    Both kinds, as aggregate_port() resolves them (v0.8.11): an
    IEEE8023-LAG-MIB member to its aggregate ifIndex, a member of a
    D-Link trunk to the synthetic port. A D-Link agent hands the trunk's
    FDB on the synthetic port already; the members are resolved anyway,
    so the FDB and LLDP agree on where an aggregate's devices are
    whatever the agent does.
    """
    normalized: dict[str, dict[str, int]] = {}
    for sw in switches:
        members = {
            member: -bridge_port
            for bridge_port, group in sw.lag_groups.items()
            for member in group
        }
        members.update(sw.lag_members)  # aggregate_port's order
        normalized[sw.ip] = {
            mac: members.get(if_index, if_index)
            for mac, if_index in sw.fdb.items()
        }
    return normalized


def switch_sightings(
    switches: list[SwitchData], fdb: dict[str, dict[str, int]]
) -> tuple[dict[str, dict[int, set[str]]], dict[str, dict[str, int]]]:
    """Who sees whom and where.

    Returns (switches_on_port, sees):
    switches_on_port[A][p] — set of switch IPs visible on A's port p;
    sees[A][B] — the port where A sees B (the most frequent one if several).
    """
    # Any MAC from own_macs identifies the switch; bridge_mac is a
    # fallback in case own_macs is empty (e.g. old data)
    mac_to_switch: dict[str, SwitchData] = {}
    for sw in switches:
        for mac in sw.own_macs | ({sw.bridge_mac} if sw.bridge_mac else set()):
            mac_to_switch.setdefault(mac, sw)

    switches_on_port: dict[str, dict[int, set[str]]] = {}
    sees: dict[str, dict[str, int]] = {}
    for sw in switches:
        per_port: dict[int, set[str]] = {}
        sightings: dict[str, Counter] = {}
        for mac, if_index in fdb[sw.ip].items():
            neighbor = mac_to_switch.get(mac)
            if neighbor is None or neighbor.ip == sw.ip:
                continue
            per_port.setdefault(if_index, set()).add(neighbor.ip)
            sightings.setdefault(neighbor.ip, Counter())[if_index] += 1
        switches_on_port[sw.ip] = per_port
        sees[sw.ip] = {
            ip: counts.most_common(1)[0][0] for ip, counts in sightings.items()
        }
    return switches_on_port, sees


def lldp_adjacency(
    lldp_pairs: dict[frozenset, dict] | None,
) -> dict[str, dict[str, int]]:
    """ip -> {neighbour ip: this switch's own ifIndex toward it}.

    Only the half each switch reports about itself. The far end's
    opinion of which port it is on is a separate, weaker statement and
    lives in the pair entry, not here.
    """
    adjacency: dict[str, dict[str, int]] = {}
    for key, sides in (lldp_pairs or {}).items():
        for ip in key:
            other = next(o for o in key if o != ip)
            if_index = (sides.get(ip) or {}).get("if_index")
            if if_index is not None:
                adjacency.setdefault(ip, {})[other] = if_index
    return adjacency


def places_behind(
    adjacency: dict[str, dict[str, int]],
    uplinks: dict[str, int | None],
    near: str,
    far: str,
    root: str | None = None,
) -> bool:
    """Does LLDP put `far` behind `near` rather than beside it?

    A MAC table says a device is *reachable through* a port. LLDP says
    a device is *on the cable*. The second is the stronger statement,
    and this is where it is worth the most: if `near` names a port of
    its own for `far`, and that port is not the one `near` reaches the
    root through, then `far` sits further from the root than `near`
    does — so `far` cannot also hang off whatever `near` hangs off.

    An unknown uplink yields False rather than a guess. The root is the
    one switch that has no uplink, and there every port leads away —
    which is why it has to be named rather than inferred from a missing
    dictionary entry.
    """
    port = adjacency.get(near, {}).get(far)
    if port is None:
        return False
    if root is not None and near == root:
        return True
    uplink = uplinks.get(near)
    if uplink is None:
        return False  # no idea which way is up: claim nothing
    return port != uplink


def infer_tree(
    switches: list[SwitchData],
    switches_on_port: dict[str, dict[int, set[str]]],
    sees: dict[str, dict[str, int]],
    lldp_pairs: dict[frozenset, dict] | None = None,
) -> tuple[list[dict], dict[str, int | None], dict]:
    """Root-based tree inference of switch-to-switch links.

    LLDP takes part in this, it does not decorate the result. The MAC
    tables place a switch in a branch; inside the branch, what the
    devices say about each other decides the order. On a network where
    three switches of nine barely fill their forwarding tables, the
    other way round produced a bunch of boxes hanging off one port and
    a false ring on top of it.

    Returns (links, uplinks, info). uplinks[ip] is the computed uplink
    port of every non-root switch (None if unknown). info holds the
    intermediate picture for diagnostics: the root, the branch split by
    root port and the list of switches left unplaced.
    """
    if not switches:
        return [], {}, {"root": None, "branches": {}, "unplaced": []}

    by_ip = {sw.ip: sw for sw in switches}

    # Root: sees the most other switches; ties broken by FDB size
    root = max(
        switches,
        key=lambda sw: (len(sees[sw.ip]), len(sw.fdb), sw.ip),
    )
    log.info(
        "Topology root: %s (%s), sees %d of %d switches",
        root.sys_name or root.ip, root.ip,
        len(sees[root.ip]), len(switches) - 1,
    )

    # Branch split: everything the root sees on one port is one subtree
    branches: dict[int, list[SwitchData]] = {}
    unseen: list[SwitchData] = []
    for sw in switches:
        if sw is root:
            continue
        port = sees[root.ip].get(sw.ip)
        if port is None:
            unseen.append(sw)
        else:
            branches.setdefault(port, []).append(sw)
    branch_of = {
        member.ip: port
        for port, members in branches.items()
        for member in members
    }

    # Uplink of X: the port where X sees switches outside its own branch
    # (the root and other branches are only reachable through the uplink)
    def uplink_of(sw: SwitchData) -> int | None:
        inside = {
            m.ip for m in branches.get(branch_of.get(sw.ip), [])
        }
        counts: Counter = Counter()
        for other_ip, port in sees[sw.ip].items():
            if other_ip not in inside:
                counts[port] += 1
        return counts.most_common(1)[0][0] if counts else None

    uplinks: dict[str, int | None] = {
        sw.ip: uplink_of(sw) for sw in switches if sw is not root
    }

    links: list[dict] = []
    adjacency = lldp_adjacency(lldp_pairs)

    def child_port(parent: SwitchData, child: SwitchData) -> int | None:
        """The child's port toward the parent: direct sighting, else uplink."""
        direct = sees[child.ip].get(parent.ip)
        return direct if direct is not None else uplinks.get(child.ip)

    def branch_uplinks(
        parent: SwitchData, members: list[SwitchData]
    ) -> dict[str, int | None]:
        """Which way is up, for the members of one branch.

        `uplinks` is computed from sightings of switches outside the
        branch, and a whole branch can fail that test: the three
        RouterOS boxes behind access-sw-1 1/28 see nothing but each other and
        access-sw-1, all of which are inside their own branch, so every one of
        them came back with an unknown uplink — and "unknown uplink"
        disarms every rule that needs to know which way the root is.

        Inside a branch there is a better answer and it was already
        being used to draw the far end of a link: the port a member
        sees its parent on. That is the way out of the branch by
        definition.
        """
        local = dict(uplinks)
        for member in members:
            toward_parent = sees[member.ip].get(parent.ip)
            if toward_parent is not None:
                local[member.ip] = toward_parent
        return local

    def lldp_chain(
        parent: SwitchData,
        members: list[SwitchData],
        local_uplinks: dict[str, int | None],
    ) -> tuple[dict[str, SwitchData], dict[str, list[SwitchData]]]:
        """Which members LLDP puts behind which, inside one branch.

        Returns (ip -> the member it sits behind, ip -> its members).
        A mutual claim — each naming a non-uplink port for the other —
        is two statements that cannot both be true, so both are dropped
        rather than resolved by coin toss.
        """
        behind: dict[str, SwitchData] = {}
        for near in members:
            for far in members:
                if far is near:
                    continue
                if not places_behind(
                    adjacency, local_uplinks, near.ip, far.ip, root.ip
                ):
                    continue
                if places_behind(
                    adjacency, local_uplinks, far.ip, near.ip, root.ip
                ):
                    log.warning(
                        "LLDP: %s and %s each report the other on a port "
                        "that is not their uplink — they cannot both be "
                        "the further one, so neither claim is used",
                        near.ip, far.ip,
                    )
                    continue
                behind[far.ip] = near
        children: dict[str, list[SwitchData]] = {}
        for ip, host in behind.items():
            child = next(m for m in members if m.ip == ip)
            children.setdefault(host.ip, []).append(child)
        return behind, children

    def attach(parent: SwitchData, port: int, members: list[SwitchData]) -> None:
        """Links members (one branch behind the parent's port) to the tree.

        LLDP goes first. Whatever it puts behind another member of this
        branch is not on the parent's cable at all, so it is taken out
        of the contest for "nearest" and hung off its own host
        afterwards. What is left — the front of the branch — is ordered
        by the MAC tables exactly as before.
        """
        if not members:
            return
        local_uplinks = branch_uplinks(parent, members)
        behind, children = lldp_chain(parent, members, local_uplinks)
        front = [m for m in members if m.ip not in behind]
        if not front:
            log.warning(
                "LLDP puts every member of the branch behind %s port %s "
                "behind another one; the chain has no head, so the "
                "claims are set aside", parent.ip, port_name(parent, port),
            )
            behind, children, front = {}, {}, list(members)

        def descend(host: SwitchData) -> None:
            """Hangs everything LLDP puts behind `host` off `host`."""
            for child in sorted(children.get(host.ip, []), key=lambda c: c.ip):
                local = adjacency[host.ip][child.ip]
                log.info(
                    "LLDP: %s is behind %s (on its %s, which is not its "
                    "uplink) — placed there rather than beside it",
                    child.ip, host.ip, port_name(host, local),
                )
                links.append(
                    _make_link(host, local, child, child_port(host, child))
                )
                descend(child)

        _attach_front(parent, port, front, local_uplinks)
        for member in front:
            descend(member)

    def _attach_front(
        parent: SwitchData, port: int, members: list[SwitchData],
        local_uplinks: dict[str, int | None],
    ) -> None:
        """The MAC-table ordering, over the members LLDP left in front."""
        if len(members) == 1:
            child = members[0]
            links.append(_make_link(parent, port, child, child_port(parent, child)))
            return
        # The member nearest to the parent sees all the other members
        # on ports different from its own uplink
        def is_nearest(c: SwitchData) -> bool:
            up = local_uplinks.get(c.ip)
            return all(
                sees[c.ip].get(m.ip) is not None and sees[c.ip][m.ip] != up
                for m in members
                if m is not c
            )

        candidates = [c for c in members if is_nearest(c)]
        if len(candidates) > 1:
            # Symmetric sightings pass the test vacuously when uplinks are
            # unknown; trust only candidates with a known uplink
            strong = [
                c for c in candidates if local_uplinks.get(c.ip) is not None
            ]
            candidates = strong
        if not candidates:
            log.warning(
                "Branch order behind %s port %s is undetermined (%s); "
                "connecting all members to %s directly",
                parent.ip, port_name(parent, port),
                ", ".join(m.ip for m in members), parent.ip,
            )
            for child in members:
                link = _make_link(parent, port, child, child_port(parent, child))
                # "I do not know the order" must not be drawn like a
                # measured cable (see the dashed edges in the UI)
                link["order_unknown"] = True
                links.append(link)
            return
        nearest = max(candidates, key=lambda c: (len(sees[c.ip]), c.ip))
        links.append(_make_link(parent, port, nearest, child_port(parent, nearest)))
        rest = [m for m in members if m is not nearest]
        subgroups: dict[int, list[SwitchData]] = {}
        stranded: list[SwitchData] = []
        for m in rest:
            p = sees[nearest.ip].get(m.ip)
            if p is None:
                stranded.append(m)
            else:
                subgroups.setdefault(p, []).append(m)
        for p, group in sorted(subgroups.items()):
            attach(nearest, p, group)
        for m in stranded:
            log.warning(
                "%s belongs to the branch of %s but is not visible from it; "
                "connecting to %s directly",
                m.ip, nearest.ip, parent.ip,
            )
            link = _make_link(parent, port, m, child_port(parent, m))
            link["order_unknown"] = True
            links.append(link)

    for port, members in sorted(branches.items()):
        attach(root, port, members)

    # Switches the root does not see: attach through their own sightings
    for sw in unseen:
        port_to_root = sees[sw.ip].get(root.ip)
        if port_to_root is not None:
            links.append(_make_link(root, None, sw, port_to_root))
            continue
        anchors = [
            (ip, port) for ip, port in sorted(sees[sw.ip].items()) if ip in by_ip
        ]
        if anchors:
            anchor_ip, port = anchors[0]
            log.info(
                "%s is not visible from the root; attached via its own "
                "sighting of %s", sw.ip, anchor_ip,
            )
            links.append(_make_link(by_ip[anchor_ip], None, sw, port))
        else:
            log.warning(
                "Switch %s is not visible from the root and sees no other "
                "switches — left unlinked", sw.ip,
            )

    info = {
        "root": root.ip,
        "branches": {port: [m.ip for m in members] for port, members in branches.items()},
        "unplaced": [sw.ip for sw in unseen],
    }
    return links, uplinks, info


def _port_ifindex(sw: SwitchData | None, name: str) -> int | None:
    if sw is None or not name or name == "?":
        return None
    for if_index, port in sw.ports.items():
        if port.name == name:
            return if_index
    return None


def merge_lldp_links(
    links: list[dict],
    lldp_pairs: dict[frozenset, dict],
    by_ip: dict[str, SwitchData],
) -> list[dict]:
    """Applies LLDP to the tree the MAC tables produced.

    LLDP wins where the two disagree: it is a direct statement by both
    devices, while the FDB tree is an inference. But the disagreement
    is never swallowed — every difference is returned so the operator
    can see it in `diag --topology` and in the log.
    """
    mismatches: list[dict] = []
    matched: set[frozenset] = set()
    for link in links:
        key = frozenset({link["a"], link["b"]})
        sides = lldp_pairs.get(key)
        if sides is None:
            link.setdefault("source", "fdb")
            continue
        matched.add(key)
        link["source"] = "both"
        was = (link["a_port"], link["b_port"])
        now = []
        side_indexes: dict[str, int | None] = {}
        for side in ("a", "b"):
            reported = sides[link[side]]
            sw = by_ip.get(link[side])
            # A port taken from lldpRemLocalPortNum is a convention, not
            # a statement; where the MAC tables say otherwise they win.
            # This is the HPE 1820 insurance: it named port 1 for a
            # neighbour the forwarding table clearly had on port 24.
            weak = reported.get("matched_by") in ("num", "remote", "")
            if weak and reported["name"] != link[f"{side}_port"]:
                mismatches.append({
                    "kind": "weak_port",
                    "a": link["a"], "b": link["b"],
                    "fdb_ports": (link[f"{side}_port"],),
                    "lldp_ports": (reported["name"],),
                    "side": link[side],
                    "matched_by": reported.get("matched_by") or "unmatched",
                })
                chosen = link[f"{side}_port"]
                side_indexes[side] = _port_ifindex(sw, chosen)
                now.append(chosen)
            else:
                chosen = reported["name"]
                rep_idx = reported.get("if_index")
                if sw is not None and rep_idx is not None:
                    side_indexes[side] = aggregate_port(sw, rep_idx)
                else:
                    side_indexes[side] = _port_ifindex(sw, chosen)
                now.append(chosen)
        now = tuple(now)
        if was != now:
            mismatches.append({
                "kind": "ports",
                "a": link["a"], "b": link["b"],
                "fdb_ports": was, "lldp_ports": now,
            })
        link["a_port"], link["b_port"] = now
        a_sw, b_sw = by_ip.get(link["a"]), by_ip.get(link["b"])
        if a_sw is not None and b_sw is not None:
            rebuilt = _make_link(
                a_sw, side_indexes["a"], b_sw, side_indexes["b"], source="both"
            )
            cur_lag = link.get("lag")
            rebuilt_lag = rebuilt["lag"]
            fills_missing = rebuilt_lag is not None and any(
                rebuilt_lag.get(f"{side}_members")
                and not (cur_lag and cur_lag.get(f"{side}_members"))
                for side in ("a", "b")
            )
            if was != now or fills_missing:
                if rebuilt_lag is not None or cur_lag:
                    merged_lag = dict(rebuilt_lag or {})
                    if cur_lag:
                        for key in ("trunk", "a_id", "b_id"):
                            if key in cur_lag and key not in merged_lag:
                                merged_lag[key] = cur_lag[key]
                        for side in ("a", "b"):
                            if (
                                side_indexes[side] is None
                                and cur_lag.get(f"{side}_members")
                                and not merged_lag.get(f"{side}_members")
                            ):
                                merged_lag[f"{side}_members"] = list(
                                    cur_lag[f"{side}_members"]
                                )
                                merged_lag[f"{side}_states"] = list(
                                    cur_lag.get(f"{side}_states") or []
                                )
                    a_m = merged_lag.get("a_members") or []
                    b_m = merged_lag.get("b_members") or []
                    if a_m or b_m:
                        members = a_m if len(a_m) >= len(b_m) else b_m
                        merged_lag["members"] = members
                        merged_lag["count"] = len(members)
                        active_counts = [
                            sum(merged_lag.get(f"{s}_states") or ())
                            for s, m in (("a", a_m), ("b", b_m))
                            if m
                        ]
                        if active_counts:
                            merged_lag["active"] = min(active_counts)
                    link["lag"] = merged_lag or None
                else:
                    link["lag"] = None
                if (
                    rebuilt_lag is not None
                    or rebuilt["speed_mbps"]
                    or not link.get("speed_mbps")
                ):
                    link["speed_mbps"] = rebuilt["speed_mbps"]
    for key, sides in sorted(lldp_pairs.items(), key=lambda kv: sorted(kv[0])):
        if key in matched:
            continue
        a_ip, b_ip = sorted(key)
        a, b = by_ip.get(a_ip), by_ip.get(b_ip)
        if a is None or b is None:
            continue
        # the aggregate, when the LLDP port is a LACP member: the link
        # then carries the members and the real capacity
        pa = sides[a_ip]["if_index"]
        pb = sides[b_ip]["if_index"]
        link = _make_link(
            a, aggregate_port(a, pa), b, aggregate_port(b, pb),
            source="lldp",
        )
        link["a_port"] = sides[a_ip]["name"]
        link["b_port"] = sides[b_ip]["name"]
        links.append(link)
        mismatches.append({
            "kind": "missing_in_fdb",
            "a": a_ip, "b": b_ip,
            "fdb_ports": None,
            "lldp_ports": (link["a_port"], link["b_port"]),
        })
    for m in mismatches:
        if m["kind"] == "weak_port":
            log.info(
                "LLDP vs FDB: %s reports port %s for the link to its "
                "neighbour, but only from lldpRemLocalPortNum (%s); the "
                "MAC tables say %s and are taken instead",
                m["side"], m["lldp_ports"][0], m["matched_by"],
                m["fdb_ports"][0],
            )
        elif m["kind"] == "ports":
            log.info(
                "LLDP vs FDB: %s—%s is on %s/%s per LLDP, the MAC tables "
                "suggested %s/%s — LLDP wins",
                m["a"], m["b"], *m["lldp_ports"], *m["fdb_ports"],
            )
        else:
            log.info(
                "LLDP vs FDB: %s [%s] — %s [%s] is reported by LLDP only; "
                "the MAC tables do not show this link",
                m["a"], m["lldp_ports"][0], m["b"], m["lldp_ports"][1],
            )
    return mismatches


def mark_stp_blocking(
    switches: list[SwitchData], links: list[dict]
) -> None:
    """Marks the links a spanning tree is holding in discarding.

    A port STP blocks carries no traffic, and a reader deserves to see
    that on the edge rather than work it out from the STP panel. Only
    switches whose tree actually operates count — a disabled one still
    answers dot1dStp* and names itself root.

    It runs before the cycle check on purpose: a physical ring with a
    blocked port is a correct picture of a correct network, and the one
    thing that tells it apart from a ring MoonLan invented.
    """
    for sw in switches:
        if sw.stp is None or not sw.stp.operating:
            continue
        blocking = {p.name for p in sw.stp.blocking_ports() if p.name}
        if not blocking:
            continue
        for link in links:
            for side in ("a", "b"):
                if link[side] == sw.ip and link[f"{side}_port"] in blocking:
                    link["stp_blocking"] = True
                    link["stp_blocking_side"] = sw.ip


def parallel_links(
    switches: list[SwitchData], links: list[dict]
) -> list[dict]:
    """The second (third…) cable between two switches that already have
    a link (v0.7.9).

    LLDP is collected per pair of switches, so two cables between the
    same two — no LAG, spanning tree holding one of them in blocking —
    came out as one link, whichever LLDP listed last, and the other
    cable was on no map. Every further cable LLDP shows between a pair
    that has a link is returned here as a link of its own, marked
    `parallel`: drawn beside the first, with its own ports and its own
    STP state. A LACP bundle stays one link — its members are one
    aggregate port — and a cable that shares a port with the link
    already drawn is that link.

    Each side's own end comes from its own port table; the far end is
    its report about the other switch, taken from the other side's own
    report of the same cable where there is one.
    """
    by_pair = {frozenset({link["a"], link["b"]}): link for link in links}
    by_ip = {sw.ip: sw for sw in switches}
    mac_to_switch: dict[str, SwitchData] = {}
    for sw in switches:
        for mac in sw.own_macs | ({sw.bridge_mac} if sw.bridge_mac else set()):
            mac_to_switch.setdefault(mac, sw)
    # pair -> switch ip -> {its own port: the other switch's port or None}
    reported: dict[frozenset, dict[str, dict[int, int | None]]] = {}
    for sw in switches:
        for neighbor in sw.lldp_neighbors:
            if neighbor.local_ifindex is None:
                continue
            if neighbor.local_ifindex in sw.lldp_forwarded:
                continue
            if neighbor.local_ifindex in sw.lldp_crowded:
                continue
            other = mac_to_switch.get(neighbor.chassis_id)
            if other is None or other.ip == sw.ip:
                continue
            key = frozenset({sw.ip, other.ip})
            if key not in by_pair:
                continue
            remote, _ = resolve_remote_port(
                other, neighbor.port_id, neighbor.port_desc
            )
            if remote is not None:
                remote = aggregate_port(other, remote)
            local = aggregate_port(sw, neighbor.local_ifindex)
            reported.setdefault(key, {}).setdefault(sw.ip, {})[local] = remote
    extra: list[dict] = []
    for key, sides in sorted(reported.items(), key=lambda kv: sorted(kv[0])):
        link = by_pair[key]
        a, b = by_ip[link["a"]], by_ip[link["b"]]
        a_said = sides.get(a.ip, {})
        b_said = sides.get(b.ip, {})
        # cables as (a's port, b's port): a's own reports first, the far
        # end filled in from b's own report where b names a's port
        cables: set[tuple[int | None, int | None]] = set()
        for pa, pb in a_said.items():
            mine = [qb for qb, qa in b_said.items() if qa == pa]
            cables.add((pa, mine[0] if mine else pb))
        for pb, pa in b_said.items():
            if not any(c[1] == pb for c in cables) and pa not in a_said:
                cables.add((pa, pb))
        drawn = (link["a_port"], link["b_port"])
        for pa, pb in sorted(cables, key=lambda c: (c[0] or 0, c[1] or 0)):
            names = ((port_name(a, pa) or "?") if pa is not None else "?",
                     (port_name(b, pb) or "?") if pb is not None else "?")
            # the cable already drawn, seen from either end
            if names[0] == drawn[0] or names[1] == drawn[1]:
                continue
            if "?" in names and "?" in drawn:
                continue
            cable = _make_link(a, pa, b, pb, source="lldp")
            cable["parallel"] = True
            extra.append(cable)
    return extra


# How much a link is worth when one of a ring has to go. A statement by
# both devices beats a statement by one beats an inference from the
# forwarding tables.
LINK_STRENGTH = {"lldp": 3, "both": 2, "fdb": 1}


def _link_key(link: dict) -> tuple:
    return (link["a"], link["b"], link["a_port"], link["b_port"])


def _path_between(forest: list[dict], a: str, b: str) -> list[dict] | None:
    """The links joining a to b inside an acyclic link set."""
    adjacency: dict[str, list[tuple[str, dict]]] = {}
    for link in forest:
        adjacency.setdefault(link["a"], []).append((link["b"], link))
        adjacency.setdefault(link["b"], []).append((link["a"], link))
    queue = [(a, [])]
    seen = {a}
    while queue:
        node, path = queue.pop(0)
        if node == b:
            return path
        for other, link in adjacency.get(node, ()):
            if other in seen:
                continue
            seen.add(other)
            queue.append((other, path + [link]))
    return None


def find_cycle(links: list[dict], skip: set | None = None) -> list[dict] | None:
    """One cycle in the link graph, as the links that form it.

    Cycles whose every edge is in `skip` are stepped over — those have
    been looked at already and either accepted or given up on.
    """
    skip = skip or set()
    parent: dict[str, str] = {}

    def find(node: str) -> str:
        parent.setdefault(node, node)
        while parent[node] != node:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    forest: list[dict] = []
    for link in links:
        root_a, root_b = find(link["a"]), find(link["b"])
        if root_a == root_b:
            path = _path_between(forest, link["a"], link["b"])
            if path is None:
                continue
            cycle = path + [link]
            if all(_link_key(c) in skip for c in cycle):
                continue  # already decided; look for another one
            return cycle
        parent[root_a] = root_b
        forest.append(link)
    return None


def resolve_cycles(
    links: list[dict],
    lldp_pairs: dict[frozenset, dict] | None = None,
    uplinks: dict[str, int | None] | None = None,
    root: str | None = None,
) -> list[dict]:
    """The link graph over polled switches has to be acyclic, or explained.

    A real ring is a fine thing to draw — as long as the spanning tree
    is holding one of its ports in discarding, which is what a real
    ring on a working network looks like. Those are left exactly as
    they are, and the blocked edge says so.

    A ring with no blocked port anywhere in it is an error of
    inference, and one of its edges has to go: the weakest, where
    weakest means a plain forwarding-table guess against a statement by
    one device against a statement by both. Where several are equally
    weak, the one "behind, not beside" calls impossible goes. Where
    nothing tells them apart, nothing is removed — but every edge is
    marked, so a ring nobody can account for does not get drawn as a
    fact.

    Returns the removals, and mutates `links` in place.
    """
    adjacency = lldp_adjacency(lldp_pairs)
    uplinks = uplinks or {}
    removed: list[dict] = []
    skip: set = set()
    while True:
        cycle = find_cycle(links, skip)
        if cycle is None:
            return removed
        names = ", ".join(
            f"{link['a']} [{link['a_port']}] — {link['b']} [{link['b_port']}]"
            for link in cycle
        )
        blocked = [link for link in cycle if link.get("stp_blocking")]
        if blocked:
            log.info(
                "A ring among polled switches (%s) has a port the "
                "spanning tree holds in discarding (%s) — it is a real "
                "ring on a working network and is drawn as one",
                names, blocked[0].get("stp_blocking_side", "?"),
            )
            for link in cycle:
                skip.add(_link_key(link))
            continue
        weakest = min(
            LINK_STRENGTH.get(link.get("source", "fdb"), 1) for link in cycle
        )
        weak = [
            link for link in cycle
            if LINK_STRENGTH.get(link.get("source", "fdb"), 1) == weakest
        ]
        victim = None
        if len(weak) == 1:
            victim = weak[0]
        else:
            impossible = [
                link for link in weak
                if any(
                    near not in (link["a"], link["b"])
                    and places_behind(
                        adjacency, uplinks, near, link["b"], root
                    )
                    for near in adjacency
                )
            ]
            if len(impossible) == 1:
                victim = impossible[0]
        if victim is None:
            log.warning(
                "A ring among polled switches (%s) has no port in "
                "discarding and no weakest link — nothing is removed, and "
                "every edge of it is marked as unaccounted for rather "
                "than drawn as a measured cable", names,
            )
            for link in cycle:
                link["cycle_unresolved"] = True
                skip.add(_link_key(link))
            continue
        links.remove(victim)
        removed.append({
            "a": victim["a"], "b": victim["b"],
            "a_port": victim["a_port"], "b_port": victim["b_port"],
            "source": victim.get("source", "fdb"),
            "reason": "cycle",
            "cycle": names,
        })
        log.warning(
            "Dropping the link %s [%s] — %s [%s] (%s): it closes a ring "
            "among polled switches (%s) in which no port is held in "
            "discarding, so the ring is an error of inference and this "
            "is its weakest edge",
            victim["a"], victim["a_port"], victim["b"], victim["b_port"],
            victim.get("source", "fdb"), names,
        )


def drop_impossible_links(
    links: list[dict],
    lldp_pairs: dict[frozenset, dict] | None,
    uplinks: dict[str, int | None],
    root: str | None = None,
) -> list[dict]:
    """Removes links the "behind, not beside" rule forbids.

    If LLDP says Y is behind X — X names a port of its own for Y, and
    that port is not X's uplink — then Y is further from the root than
    X. So Y cannot also hang off whatever X hangs off, and a MAC-table
    link saying it does is an inference beaten by a statement.

    Only links inferred from the MAC tables alone are candidates, only
    where the link the rule prefers is actually present (removing the
    one and not having the other would orphan the switch), and only
    where the switch in question is the far end: a link from Y to
    something further out is Y's own downlink and none of this rule's
    business.

    `infer_tree` already orders a branch this way, so on a healthy
    network this finds nothing. It earns its keep where the two ends
    landed in different branches of the root, which `attach` cannot
    see, and on the paths that bypass `attach` entirely.

    Returns the removals, and mutates `links` in place.
    """
    adjacency = lldp_adjacency(lldp_pairs)
    if not adjacency:
        return []
    present = {frozenset({link["a"], link["b"]}) for link in links}
    removed: list[dict] = []
    for link in list(links):
        if link.get("source") != "fdb":
            continue
        parent, child = link["a"], link["b"]
        for near in adjacency:
            if near == parent or near == child:
                continue
            if not places_behind(adjacency, uplinks, near, child, root):
                continue
            if frozenset({near, child}) not in present:
                continue
            links.remove(link)
            present.discard(frozenset({parent, child}))
            removed.append({
                "a": parent, "b": child,
                "a_port": link["a_port"], "b_port": link["b_port"],
                "source": link.get("source", "fdb"),
                "reason": "behind",
                "behind": near,
            })
            log.warning(
                "Dropping the link %s [%s] — %s [%s]: it was inferred from "
                "the MAC tables, and LLDP puts %s behind %s, which is "
                "somewhere else. A MAC table says a device is reachable "
                "through a port; LLDP says it is on the cable, and that "
                "is the stronger statement.",
                parent, link["a_port"], child, link["b_port"], child, near,
            )
            break
    return removed


def trunk_ports(
    switches: list[SwitchData],
    switches_on_port: dict[str, dict[int, set[str]]],
    uplinks: dict[str, int | None],
    lldp_pairs: dict[frozenset, dict] | None = None,
) -> dict[str, dict[int, str]]:
    """Ports leading to other switches: ip -> {ifIndex: why it is a trunk}.

    A port is a trunk only when it structurally is one — another polled
    switch is visible on it, or the tree inference chose it as the
    uplink toward the root. Until v0.5.7 a port with more than eight
    MACs behind it also counted, a leftover from the naive v0.1 link
    algorithm. Trunks are excluded from host binding and from
    pseudo-switch detection, so on a real network that heuristic swept
    every device behind an unmanaged switch off the map and into the
    "not on map" list. Many devices on one port is exactly what
    unmanaged_threshold is for.
    """
    trunks: dict[str, dict[int, str]] = {}
    for sw in switches:
        ports: dict[int, str] = {}
        for if_index, neighbors in switches_on_port.get(sw.ip, {}).items():
            ports[if_index] = "sees " + ", ".join(sorted(neighbors))
        uplink = uplinks.get(sw.ip)
        if uplink is not None:
            ports.setdefault(uplink, "uplink toward the root")
        # A port LLDP confirms as a switch-to-switch link is a trunk
        # even when the MAC tables never showed the neighbour there —
        # one-way visibility is exactly the case LLDP was added for
        for key, sides in (lldp_pairs or {}).items():
            if sw.ip not in key:
                continue
            other = next(ip for ip in key if ip != sw.ip)
            if_index = sides[sw.ip]["if_index"]
            if if_index is None:
                continue
            ports.setdefault(
                aggregate_port(sw, if_index), f"LLDP neighbour {other}"
            )
        trunks[sw.ip] = ports
    return trunks


def tree_depth(root: str | None, links: list[dict]) -> dict[str, int]:
    """Hops from the root to every switch of the inferred tree."""
    if root is None:
        return {}
    neighbors: dict[str, list[str]] = {}
    for link in links:
        neighbors.setdefault(link["a"], []).append(link["b"])
        neighbors.setdefault(link["b"], []).append(link["a"])
    depth = {root: 0}
    queue = [root]
    while queue:
        current = queue.pop(0)
        for other in neighbors.get(current, []):
            if other not in depth:
                depth[other] = depth[current] + 1
                queue.append(other)
    return depth


def _mac_to_int(mac: str) -> int | None:
    """Parse canonical 6-octet MAC address into a 48-bit int, else None."""
    parts = mac.strip().lower().split(":")
    if len(parts) != 6 or any(len(p) != 2 for p in parts):
        return None
    try:
        return int("".join(parts), 16)
    except ValueError:
        return None


def switch_mac_blocks(own_macs: Iterable[str]) -> list[tuple[int, int]]:
    """Return maximal contiguous unicast MAC blocks of length >= 4 within
    the same 24-bit OUI: list of ``(block_min, block_max)`` integers."""
    vals = sorted({
        v for mac in own_macs
        if (v := _mac_to_int(mac)) is not None and ((v >> 40) & 1) == 0
    })
    if not vals:
        return []
    blocks: list[tuple[int, int]] = []
    start = end = vals[0]
    for v in vals[1:]:
        if v == end + 1 and (v >> 24) == (end >> 24):
            end = v
        else:
            if end - start + 1 >= AUX_SWITCH_MAC_MIN_BLOCK:
                blocks.append((start, end))
            start = end = v
    if end - start + 1 >= AUX_SWITCH_MAC_MIN_BLOCK:
        blocks.append((start, end))
    return blocks


def match_auxiliary_switch_mac(
    mac: str,
    blocks_by_switch: dict[str, list[tuple[int, int]]],
) -> list[tuple[str, int, int]]:
    """Match a candidate unicast MAC against contiguous own_macs blocks.

    Returns at most one ``(switch_ip, offset, block_len)`` tuple per switch,
    where ``offset = mac_int - block_max`` satisfies ``1 <= offset <= 8`` and
    the 24-bit OUI matches ``block_max``.
    """
    m = _mac_to_int(mac)
    if m is None or ((m >> 40) & 1) != 0:
        return []
    oui_prefix = m >> 24
    matches: list[tuple[str, int, int]] = []
    for sw_ip, blocks in sorted(blocks_by_switch.items()):
        best: tuple[int, int] | None = None
        for start, end in blocks:
            if (end >> 24) != oui_prefix:
                continue
            offset = m - end
            if 1 <= offset <= AUX_SWITCH_MAC_MAX_OFFSET:
                cand = (offset, end - start + 1)
                if best is None or cand[0] < best[0] or (
                    cand[0] == best[0] and cand[1] > best[1]
                ):
                    best = cand
        if best is not None:
            matches.append((sw_ip, best[0], best[1]))
    return matches


def infer_auxiliary_switch_macs(
    collected: Iterable[SwitchData],
    switches: list[SwitchData],
    fdb: dict[str, dict[str, int]],
    links: list[dict],
    parallel: list[dict],
    switches_on_port: dict[str, dict[int, set[str]]],
    arp_macs: set[str] | None = None,
    remembered_locations: dict[str, tuple[str, str]] | None = None,
) -> dict[str, str]:
    """Identify phantom auxiliary/LAG MACs belonging to polled switches.

    A candidate MAC is mapped to switch ``S`` only when ALL hold:
    (a) ``S`` is reachable (not ``STATE_UNREACHABLE``) and has a contiguous
        unicast ``own_macs`` block of length >= 4; the candidate has the same
        24-bit OUI and lies ``1..8`` above ``block_max`` (unique single owner
        ``S``).
    (b) The candidate is not in ``own_macs``/``bridge_mac`` of any switch
        in ``collected`` and is not in ``arp_macs`` (router ARP / confirmed IP).
    (c) The candidate appears at least once in FDB (or in ``remembered_locations``
        from an earlier version after FDB aging), is absent from ``S``'s own
        FDB, and every sighting ``(X, port)`` is on a confirmed inter-switch
        link port (``links + parallel``) leading to ``S``.
    """
    all_switch_macs: set[str] = set()
    for sw in collected:
        all_switch_macs |= sw.own_macs
        if sw.bridge_mac:
            all_switch_macs.add(sw.bridge_mac)
    excluded = all_switch_macs | set(arp_macs or ())

    blocks_by_switch: dict[str, list[tuple[int, int]]] = {}
    for sw in switches:
        # Skip switches that did not answer this scan; keep STATE_RESTORED
        # and STATE_OVER_BUDGET so live auxiliary MACs do not blink back.
        if sw.map_state == STATE_UNREACHABLE:
            continue
        macs = sw.own_macs | ({sw.bridge_mac} if sw.bridge_mac else set())
        blocks = switch_mac_blocks(macs)
        if blocks:
            blocks_by_switch[sw.ip] = blocks
    if not blocks_by_switch:
        return {}

    port_index_by_name: dict[str, dict[str, int]] = {}
    for sw in switches:
        name_map: dict[str, int] = {}
        for idx in set(sw.ports) | set(fdb.get(sw.ip, {}).values()):
            name = port_name(sw, idx)
            if name and name != "?":
                name_map.setdefault(name, idx)
        port_index_by_name[sw.ip] = name_map

    confirmed_link_peers: dict[tuple[str, int], set[str]] = {}
    confirmed_link_peers_by_name: dict[tuple[str, str], set[str]] = {}
    for link in (*links, *parallel):
        a_ip, b_ip = link["a"], link["b"]
        a_port, b_port = link["a_port"], link["b_port"]
        if a_port:
            confirmed_link_peers_by_name.setdefault((a_ip, a_port), set()).add(b_ip)
        if b_port:
            confirmed_link_peers_by_name.setdefault((b_ip, b_port), set()).add(a_ip)
        a_idx = port_index_by_name.get(a_ip, {}).get(a_port)
        b_idx = port_index_by_name.get(b_ip, {}).get(b_port)
        if a_idx is not None:
            confirmed_link_peers.setdefault((a_ip, a_idx), set()).add(b_ip)
        if b_idx is not None:
            confirmed_link_peers.setdefault((b_ip, b_idx), set()).add(a_ip)

    active_tree_adj: dict[str, set[str]] = {}
    for link in links:
        if link.get("stp_blocking"):
            continue
        a_ip, b_ip = link["a"], link["b"]
        active_tree_adj.setdefault(a_ip, set()).add(b_ip)
        active_tree_adj.setdefault(b_ip, set()).add(a_ip)

    def _peers_lead_to(sw_ip: str, peers: set[str], target_ip: str) -> bool:
        if target_ip in peers:
            return True
        visited = {sw_ip}
        queue = list(peers)
        while queue:
            cur = queue.pop(0)
            if cur == target_ip:
                return True
            if cur in visited:
                continue
            visited.add(cur)
            for nxt in active_tree_adj.get(cur, ()):
                if nxt not in visited:
                    queue.append(nxt)
        return False

    def _port_leads_to(sw_ip: str, if_index: int, target_ip: str) -> bool:
        peers = confirmed_link_peers.get((sw_ip, if_index))
        if not peers:
            return False
        if target_ip in peers:
            return True
        if target_ip in switches_on_port.get(sw_ip, {}).get(if_index, ()):
            return True
        return _peers_lead_to(sw_ip, peers, target_ip)

    def _port_name_leads_to(sw_ip: str, port: str, target_ip: str) -> bool:
        idx = port_index_by_name.get(sw_ip, {}).get(port)
        if idx is not None:
            return _port_leads_to(sw_ip, idx, target_ip)
        peers = confirmed_link_peers_by_name.get((sw_ip, port))
        if not peers:
            return False
        return _peers_lead_to(sw_ip, peers, target_ip)

    sightings: dict[str, list[tuple[str, int]]] = {}
    for sw in switches:
        for mac, if_index in fdb.get(sw.ip, {}).items():
            if mac in excluded:
                continue
            sightings.setdefault(mac, []).append((sw.ip, if_index))

    inferred: dict[str, str] = {}
    for mac in sorted(sightings):
        candidates = match_auxiliary_switch_mac(mac, blocks_by_switch)
        if not candidates:
            continue
        where = sightings[mac]
        valid_owners = [
            sw_ip
            for sw_ip, _offset, _block_len in candidates
            if mac not in fdb.get(sw_ip, {})
            and all(
                x_ip != sw_ip and _port_leads_to(x_ip, idx, sw_ip)
                for x_ip, idx in where
            )
        ]
        if len(valid_owners) == 1:
            inferred[mac] = valid_owners[0]

    for mac, location in sorted((remembered_locations or {}).items()):
        if mac in excluded or mac in sightings or not location:
            continue
        rem_sw, rem_port = location
        if not rem_sw or not rem_port:
            continue
        candidates = match_auxiliary_switch_mac(mac, blocks_by_switch)
        if not candidates:
            continue
        valid_owners = [
            sw_ip
            for sw_ip, _offset, _block_len in candidates
            if sw_ip != rem_sw
            and mac not in fdb.get(sw_ip, {})
            and _port_name_leads_to(rem_sw, rem_port, sw_ip)
        ]
        if len(valid_owners) == 1:
            inferred[mac] = valid_owners[0]
    return inferred


def build_topology(
    collected: Iterable[SwitchData],
    unmanaged_threshold: int = UNMANAGED_THRESHOLD,
    fdb_stability: FdbStability | None = None,
    known_hosts_per_port: dict[tuple[str, str], int] | None = None,
    sticky_pseudo_ports: set[tuple[str, str]] | None = None,
    unconfirmed_macs: set[str] | None = None,
    place_trunk_only: bool = True,
    uplink_ports: set[tuple[str, str]] | None = None,
    remembered_locations: dict[str, tuple[str, str]] | None = None,
    arp_macs: set[str] | None = None,
) -> tuple[
    list[dict], list[dict], list[dict], list[dict], dict[int, str],
    list[dict], dict,
]:
    """Turns poll data into nodes and links for the map.

    known_hosts_per_port ((switch ip, port name) -> count) is how many
    devices the database knows behind a port, stale ones inside the
    grace window included; the caller computes it. Without it the
    unmanaged-switch threshold would only see this poll's FDB, which
    ages out in minutes, and pseudo-switch groups would form and
    dissolve from scan to scan. sticky_pseudo_ports are ports that had
    a pseudo node last time: they keep it while at least one device is
    still answering there.

    unconfirmed_macs are addresses too new to count as devices: they
    are still bound to their port (the caller stores them), but marked
    and left out of the per-port device counts.
    """
    known_hosts_per_port = known_hosts_per_port or {}
    sticky_pseudo_ports = sticky_pseudo_ports or set()
    uplink_ports = uplink_ports or set()
    remembered_locations = remembered_locations or {}
    unconfirmed_macs = unconfirmed_macs or set()
    switches = [sw for sw in collected if sw.reachable]
    fdb = normalized_fdb(switches)

    # For links and uplinks — FDB merged with previous polls (protection
    # against aging); host binding below uses the fresh fdb
    if fdb_stability is not None:
        link_fdb = {
            sw.ip: fdb_stability.merge(
                sw.ip, fdb[sw.ip],
                confirm=not getattr(sw, "from_reading", False),
                ports=set(sw.ports),
            )
            for sw in switches
        }
    else:
        link_fdb = fdb

    switches_on_port, sees = switch_sightings(switches, link_fdb)
    switch_by_ip = {sw.ip: sw for sw in switches}

    # 1. Switch-to-switch links: a tree grown from the root, then
    #    corrected where LLDP has the two devices naming each other.
    #    LLDP is a statement, the FDB tree an inference — but the
    #    disagreements are reported, never quietly "fixed".
    # LLDP is read BEFORE the tree is inferred, not after it is drawn.
    # It used to arrive as a correction pass that could add a link and
    # refine ports but never remove anything — so a branch the MAC
    # tables had spread into a star kept its star, and the LLDP edge
    # laid on top closed a ring that does not exist.
    # …and before that, the second cables between two switches are told
    # apart from forwarded LLDP. The switch's own answer changes with
    # it, so the ports panel and the cards say the same as the map.
    for ip, ports in second_cables(switches).items():
        sw = switch_by_ip[ip]
        sw.lldp_forwarded = sw.lldp_forwarded - ports
    lldp_pairs = lldp_link_candidates(switches)
    links, uplinks, info = infer_tree(
        switches, switches_on_port, sees, lldp_pairs
    )
    info["lldp_mismatches"] = merge_lldp_links(links, lldp_pairs, switch_by_ip)
    # Anything the two passes above left that LLDP says cannot be. On a
    # branch `attach` owns this finds nothing; it is for the pairs whose
    # ends fell into different branches of the root.
    dropped = drop_impossible_links(
        links, lldp_pairs, uplinks, info.get("root")
    )
    # The blocked edges have to be known before the ring check: a ring
    # with a port in discarding is a correct picture, and it is the one
    # thing that tells it apart from a ring MoonLan invented.
    mark_stp_blocking(switches, links)
    dropped += resolve_cycles(links, lldp_pairs, uplinks, info.get("root"))
    info["dropped_links"] = dropped
    # A second cable between two switches already linked: a link of its
    # own, with its STP state — but only on the map. It joins `links`
    # at the very end: everything below reads the links as the tree
    # (depths, uplinks), and a blocked cable is no part of the tree.
    parallel = parallel_links(switches, links)
    mark_stp_blocking(switches, parallel)
    info["lldp_forwarded"] = {
        sw.ip: sorted(port_name(sw, i) for i in sw.lldp_forwarded)
        for sw in switches if sw.lldp_forwarded
    }

    # 2. Trunk ports: they lead to other switches and carry no hosts
    trunks = trunk_ports(switches, switches_on_port, uplinks, lldp_pairs)
    # …the ports of a second cable as well
    for cable in parallel:
        for side in ("a", "b"):
            sw = switch_by_ip[cable[side]]
            index = next((i for i, p in sw.ports.items()
                          if p.name == cable[f"{side}_port"]), None)
            if index is not None:
                trunks.setdefault(sw.ip, {}).setdefault(index, "parallel")
    # ifIndexes of every trunk port per switch — NOT config.uplink_ports,
    # which is about ports leaving the network
    trunk_port_ids: dict[str, set[int]] = {
        ip: set(ports) for ip, ports in trunks.items()
    }
    for ip, ports in sorted(trunks.items()):
        # one line per poll: a device silently vanishing from the map
        # is almost always a port that became a trunk by mistake
        log.debug(
            "%s trunk ports: %s", ip,
            ", ".join(
                f"{port_name(switch_by_ip[ip], i)} ({why})"
                for i, why in sorted(ports.items())
            ) or "none",
        )

    # 3. End devices: pick the port with the fewest MAC "neighbors"
    mac_to_switch: dict[str, SwitchData] = {}
    for sw in switches:
        for mac in sw.own_macs | ({sw.bridge_mac} if sw.bridge_mac else set()):
            mac_to_switch.setdefault(mac, sw)
    best_location: dict[str, tuple[int, str, int]] = {}  # mac -> (macs_on_port, sw_ip, ifIndex)
    aux_macs = infer_auxiliary_switch_macs(
        collected, switches, fdb, links, parallel, switches_on_port,
        arp_macs=arp_macs,
        remembered_locations=remembered_locations,
    )
    if aux_macs:
        log.info(
            "Ignored %d auxiliary switch MAC(s) seen only on confirmed "
            "trunks: %s",
            len(aux_macs),
            ", ".join(f"{mac}->{ip}" for mac, ip in sorted(aux_macs.items())),
        )
    info["auxiliary_switch_macs"] = aux_macs
    switch_macs = set(mac_to_switch) | set(aux_macs)
    for sw in switches:
        macs_per_port = Counter(fdb[sw.ip].values())
        for mac, if_index in fdb[sw.ip].items():
            if mac in switch_macs or if_index in trunk_port_ids[sw.ip]:
                continue
            candidate = (macs_per_port[if_index], sw.ip, if_index)
            if mac not in best_location or candidate < best_location[mac]:
                best_location[mac] = candidate

    # 3a. Devices every switch sees only through a trunk: they hang off
    # equipment nobody polls, and there is no port of ours to bind them
    # to. Dropping them left real, pinging devices in the "not on map"
    # list, so they are placed somewhere — but the database is asked
    # first.
    #
    # A device that has aged out of its own switch's table while it is
    # still in the core's table on the trunk toward that switch is not
    # "behind the core": it is where it has always been, quiet. Before
    # v0.6.4 the heuristic put it on the core's trunk, wrote that
    # location into the database and then drew the offline group there
    # — which is how the devices of one subnet ended up split between
    # access-sw-2 1/3 and core-sw Gi0/3, with the card claiming they were "shown
    # where they were last seen".
    approximate: set[str] = set()
    remembered_at: set[str] = set()
    # Devices every sighting of which was on an uplink: nobody knows
    # where they are, and the caller lists them off the map
    uplink_only: dict[str, list[tuple[str, str]]] = {}
    if place_trunk_only:
        depth = tree_depth(info["root"], links)
        port_index = {
            sw.ip: {port_name(sw, i): i for i in sw.ports} for sw in switches
        }
        # Which port of each switch points at the root.
        #
        # infer_tree's `uplinks` answers that only for a switch that
        # can see past its own branch, because that is all it needs it
        # for. A leaf two hops down sees nothing but its parent, which
        # is in the same branch, and comes back None — and None here
        # would mean "no uplink", so every one of its trunks would
        # count as pointing away from the root. That is exactly the
        # switch this version is about: an access switch behind access-sw-1, whose
        # one live port is the cable to access-sw-1.
        #
        # The tree that was just inferred knows the answer: on every
        # link the deeper end is the child, and the port at that end is
        # its uplink. Where both agree, they agree; where they do not,
        # the link is the one actually drawn on the map.
        uplink_index: dict[str, int | None] = dict(uplinks)
        for link in links:
            a, b = link["a"], link["b"]
            da, db = depth.get(a), depth.get(b)
            if da is None or db is None or da == db:
                continue
            child, port = (b, link["b_port"]) if db > da else (a, link["a_port"])
            index = port_index.get(child, {}).get(port)
            if index is not None:
                uplink_index[child] = index
        claims: dict[str, tuple] = {}
        seen_on: dict[str, list[tuple[str, int]]] = {}
        for sw in switches:
            for mac, if_index in fdb[sw.ip].items():
                if mac in switch_macs or mac in best_location:
                    continue
                if if_index not in trunk_port_ids[sw.ip]:
                    continue
                # Direction decides FIRST, depth only among equals.
                # A MAC on an uplink says the device is on the far side
                # of that cable — the opposite of "behind this switch".
                # With depth first, the deepest leaf won every claim it
                # could make, and an access switch whose only live port was
                # its own uplink collected twenty devices belonging to
                # the rest of the network.
                #
                # The root has no uplink, and that is not the same as
                # "direction unknown": nothing sits above the root in
                # this picture, so all of its trunks point down. Safe
                # now that depth comes second — the root, at depth 0,
                # loses to any downlink claim from any deeper switch.
                uplink = uplink_index.get(sw.ip)
                downlink = if_index != uplink if uplink is not None else True
                claim = (downlink, depth.get(sw.ip, 0), sw.ip, if_index)
                if mac not in claims or claim > claims[mac]:
                    claims[mac] = claim
                if not downlink:
                    seen_on.setdefault(mac, []).append((sw.ip, if_index))
        for mac, (downlink, _depth, sw_ip, if_index) in claims.items():
            place = remembered_locations.get(mac)
            if place and place[0] in port_index:
                known_index = port_index[place[0]].get(place[1])
                if (
                    known_index is not None
                    and known_index not in trunk_port_ids[place[0]]
                ):
                    # the database remembers a real port of a switch we
                    # still poll: that is the promise the offline group
                    # card makes, and it can be kept
                    best_location[mac] = (0, place[0], known_index)
                    remembered_at.add(mac)
                    continue
            if not downlink:
                # Every switch that saw it, saw it on the way out. That
                # tells us where the device is NOT — hanging it off
                # somebody's uplink would be a statement about the one
                # place it cannot be.
                uplink_only[mac] = [
                    (ip, port_name(switch_by_ip[ip], index))
                    for ip, index in seen_on.get(mac, [])
                ]
                continue
            best_location[mac] = (0, sw_ip, if_index)
            approximate.add(mac)
        if approximate or remembered_at or uplink_only:
            log.info(
                "%d device(s) visible only through trunks: %d kept at the "
                "port the database remembers, %d placed on the downlink "
                "they were seen through, %d seen on uplinks only and left "
                "off the map",
                len(claims), len(remembered_at), len(approximate),
                len(uplink_only),
            )

    hosts = []
    # keyed by port NAME, the same key the database and the caller use
    hosts_per_port: dict[tuple[str, str], list[dict]] = {}
    for mac, (_, sw_ip, if_index) in sorted(best_location.items()):
        sw = switch_by_ip[sw_ip]
        port = port_name(sw, if_index)
        if not port:
            # a synthetic port this poll does not have: no place to
            # draw it at, so it is a device without one (v0.8.6)
            continue
        host = {
            "mac": mac,
            "switch": sw_ip,
            "port": port,
            "vlan": sw.port_pvid.get(if_index, 0),
            "name": "",  # names and IPs are added from the DB (ARP/DNS)
        }
        if getattr(sw, "from_reading", False):
            # This switch ran out of its poll budget, or did not answer,
            # or has not been polled since the start (v0.8.7), so its
            # table is the last one that did arrive rather than this
            # poll's. The device is drawn where that table put it —
            # cables do not move every ten minutes — but nobody looked
            # for it just now, and the caller must not record a sighting.
            host["from_saved"] = True
            host["reading_at"] = float(getattr(sw, "polled_at", 0.0))
        if mac in approximate:
            host["approximate"] = True
        elif mac in remembered_at:
            # seen only through a trunk, but the database knows the port
            # it has always been on — that is knowledge, not a guess
            host["remembered"] = True
        hosts.append(host)
        if mac in unconfirmed_macs:
            host["unconfirmed"] = True
        if mac in approximate or mac in unconfirmed_macs:
            # neither votes on whether a switch hides behind the port:
            # one is not a device yet, the other is not really there
            continue
        hosts_per_port.setdefault((sw_ip, host["port"]), []).append(host)

    # 4. Many devices on a non-trunk port — an unmanaged switch behind
    # it. The count is the larger of what this poll sees and what the
    # database knows about the port, so a group does not dissolve when
    # half its devices go quiet and their MACs age out of the FDB. A
    # port where nothing answers at all is a different story: those
    # devices are only remembered, not seen, and the caller groups them
    # as an offline "temporary location" instead.
    pseudo_switches: list[dict] = []
    if unmanaged_threshold > 0:
        uplink_names = {
            sw.ip: {port_name(sw, i) for i in trunk_port_ids[sw.ip]}
            for sw in switches
        }
        candidates = set(hosts_per_port) | {
            key for key in known_hosts_per_port if key[0] in switch_by_ip
        }
        for sw_ip, port in sorted(candidates):
            if port in uplink_names.get(sw_ip, set()):
                continue  # a trunk, whatever the database remembers
            if (sw_ip, port) in uplink_ports:
                continue  # it leaves the network: grouped separately
            port_hosts = hosts_per_port.get((sw_ip, port), [])
            if not port_hosts:
                # Nothing is confirmed behind this port right now, so
                # there is no evidence of a switch: the caller draws
                # the devices as an offline group instead
                continue
            known = known_hosts_per_port.get((sw_ip, port), 0)
            total = max(len(port_hosts), known)
            sticky = (sw_ip, port) in sticky_pseudo_ports
            if total <= unmanaged_threshold and not sticky:
                continue
            pseudo_id = f"pseudo:{sw_ip}:{port}"
            for host in port_hosts:
                host["via"] = pseudo_id
            pseudo_switches.append({
                "id": pseudo_id,
                "switch": sw_ip,
                "port": port,
                "host_count": total,
                "host_count_live": len(port_hosts),
                "host_count_known": known,
            })

    hosts_on_port_all: dict[tuple[str, str], list[dict]] = {}
    for host in hosts:
        hosts_on_port_all.setdefault(
            (host["switch"], host["port"]), []
        ).append(host)

    # 4b. Ports that leave the network. Behind core-sw Gi0/25 sits the
    #     provider's equipment and, past it, the internet: those devices
    #     are not ours to place on an L2 map one dot at a time, and the
    #     switch there is a boundary rather than something someone
    #     forgot to configure. They are collected under one node.
    external_networks: list[dict] = []
    for sw_ip, port in sorted(uplink_ports):
        if sw_ip not in switch_by_ip:
            log.warning(
                "uplink_ports names %s:%s, but %s is not a polled switch",
                sw_ip, port, sw_ip,
            )
            continue
        if port not in {
            port_name(switch_by_ip[sw_ip], i)
            for i in switch_by_ip[sw_ip].ports
        }:
            # a typo would otherwise show up as an empty node rather
            # than as something to fix
            log.warning(
                "uplink_ports names %s:%s, but %s has no port called %s "
                "— the name must match the ports panel exactly",
                sw_ip, port, sw_ip, port,
            )
            continue
        members = hosts_on_port_all.get((sw_ip, port), [])
        external_networks.append({
            "id": f"external:{sw_ip}:{port}",
            "switch": sw_ip,
            "port": port,
            "count": len(members),
        })
    for external in external_networks:
        for host in hosts_on_port_all.get(
            (external["switch"], external["port"]), []
        ):
            host["via"] = external["id"]
    if external_networks:
        log.info(
            "%d port(s) leave the network: %s", len(external_networks),
            "; ".join(
                f"{e['switch']} {e['port']} ({e['count']} device(s))"
                for e in external_networks
            ),
        )

    # 5. Bridges nobody polls, named by LLDP.
    #
    #    One bridge behind a port: it IS the box on that cable, so it
    #    replaces the anonymous pseudo-switch there and inherits its
    #    devices — one node with a name beats two without.
    #
    #    Several bridges behind one port: an unmanaged box sits on the
    #    cable and the bridges hang off it (access-sw-1 port 28 is a chain of
    #    RouterOS-A -> RouterOS-B -> 10.1.6.124). The pseudo-switch keeps its
    #    devices and the bridges are drawn as separate nodes on the same
    #    port. Replacing it with one of them would claim the other
    #    bridges' devices belong to whichever bridge happened to sort
    #    first.
    bridges, other_devices, unidentified = detect_bridges(
        switches, switch_macs, trunks
    )
    bridges_on_port: dict[tuple[str, str], list[dict]] = {}
    for bridge in bridges:
        bridges_on_port.setdefault(
            (bridge["switch"], bridge["port"]), []
        ).append(bridge)
    pseudo_by_port = {(p["switch"], p["port"]): p for p in pseudo_switches}
    hosts_on_port = hosts_on_port_all
    for key, group in bridges_on_port.items():
        port_hosts = hosts_on_port.get(key, [])
        alone = len(group) == 1 and not group[0]["trunk"]
        replaced = pseudo_by_port.pop(key, None) if alone else None
        if replaced is not None and replaced in pseudo_switches:
            pseudo_switches.remove(replaced)
        for bridge in group:
            if replaced is not None:
                bridge["host_count"] = replaced["host_count"]
                bridge["host_count_live"] = replaced["host_count_live"]
            if bridge["trunk"]:
                continue  # a trunk: its devices belong to the switch behind it
            if alone and (bridge["switch"], bridge["port"]) not in uplink_ports:
                for host in port_hosts:
                    host["via"] = bridge["id"]
            bridge.setdefault("host_count", len(port_hosts) if alone else 0)
            # several bridges share the port: their devices stay on the
            # pseudo-switch, because nothing says which bridge they are
            # behind
            bridge["shares_port"] = not alone
            bridge["external"] = (
                bridge["switch"], bridge["port"]
            ) in uplink_ports
    host_by_location = {
        (h["switch"], h["port"], h["mac"]): h for h in hosts
    }
    # One device, one node. A bridge that also sources frames — the
    # provider's CE6851 behind core-sw Gi0/25 does — is in the MAC table
    # of the very port LLDP found it on, so it was drawn twice: once as
    # a named bridge and once as a bare MAC beside it. The host record
    # stays (it is what keeps last_seen and the ping going); what goes
    # is its separate node, and its identity moves onto the bridge.
    merged = 0
    for bridge in bridges:
        twin = host_by_location.get(
            (bridge["switch"], bridge["port"], bridge["chassis_id"])
        )
        if twin is None:
            continue
        twin["merged_into"] = bridge["id"]
        bridge["mac"] = bridge["chassis_id"]
        bridge["vlan"] = twin.get("vlan", 0)
        merged += 1
        if bridge.get("host_count"):
            # it was counted among the devices behind its own port
            bridge["host_count"] = max(0, bridge["host_count"] - 1)
    for external in external_networks:
        # a bridge merged into its own node is not one of the devices
        # behind the boundary; it IS the boundary
        external["count"] = sum(
            1 for h in hosts_on_port_all.get(
                (external["switch"], external["port"]), []
            ) if not h.get("merged_into")
        )
        # …and if it is on the map, the outside world hangs off IT, not
        # off our switch. Two nodes side by side on one port read as
        # two separate things on one cable; the truth is a chain.
        gateway = next(
            (
                b for b in bridges
                if (b["switch"], b["port"])
                == (external["switch"], external["port"])
            ),
            None,
        )
        if gateway is not None:
            external["via"] = gateway["id"]
            external["via_name"] = gateway["name"]
    if merged:
        log.info(
            "%d bridge(s) are also in the MAC table of their own port — "
            "drawn as one node each, not two", merged,
        )

    # A neighbour that is not a bridge gets no node of its own — it is
    # already on the map as a host. What it does get is its name: the
    # main router used to be drawn as a pale dot labelled
    # 00:0e:04:eb:da:ab while LLDP knew it as "MikroTik" with 38
    # addresses. The data goes onto the host it belongs to, and the UI
    # falls back to it when neither DNS nor ARP has anything.
    attached = 0
    for device in other_devices + unidentified:
        host = host_by_location.get(
            (device["switch"], device["port"], device["chassis_id"])
        )
        if host is None:
            continue
        host["lldp"] = lldp_metadata(device)
        attached += 1
    if bridges:
        log.info(
            "LLDP found %d bridge(s) behind our ports that we do not "
            "poll: %s", len(bridges),
            "; ".join(
                f"{b['name']} on {b['switch']} {b['port']}"
                + (" (capability assumed)" if b.get("cap_assumed") else "")
                for b in bridges
            ),
        )
    if other_devices or unidentified:
        log.info(
            "LLDP: %d neighbour(s) are not bridges (%d of them sent no "
            "capabilities TLV); %d matched a host we already draw and "
            "gave it a name", len(other_devices) + len(unidentified),
            len(unidentified), attached,
        )
    info["bridges"] = bridges
    info["other_devices"] = other_devices
    info["unidentified"] = unidentified

    switch_dicts = [{
        "ip": sw.ip,
        "name": sw.sys_name or sw.ip,
        # A switch that answers sysName with an empty string is named
        # by its address, and a map caption of the address over the
        # address says nothing twice. The model out of sysDescr is the
        # second line for those.
        "named": bool(sw.sys_name),
        "model": short_model(sw.sys_descr),
        "mac": sw.bridge_mac,
        "descr": sw.sys_descr,
        "stp_operating": bool(sw.stp and sw.stp.operating),
        "stp_root": bool(sw.stp and sw.stp.is_root(sw.own_macs)),
        # This switch did not finish its poll inside the budget, so
        # everything above it is the last reading that did arrive, and
        # `polled_at` says when that was. Drawn as an old reading, not
        # as a switch that has gone quiet — those are different faults
        # and they get different fixes.
        "over_budget": bool(getattr(sw, "over_budget", False)),
        "polled_at": float(getattr(sw, "polled_at", 0.0)),
        # Where all of the above comes from (v0.8.7): this scan, or a
        # reading — over budget, not answering, from before the restart.
        # `answered` is this scan's fact, true / false / null (unknown),
        # and `down_since` when it stopped answering.
        "state": sw.map_state,
        "answered": sw.answered,
        "down_since": float(sw.down_since),
        # Scans in a row that ended without a complete reading of this
        # switch. One is a slow moment; thirty in a row, which is what
        # 10.1.7.10 managed, is a switch whose numbers stopped moving
        # six hours ago while it went on looking alive.
        "over_budget_scans": int(getattr(sw, "over_budget_scans", 0)),
        # Physical ports only (ifType 6/62/69/117): aggregates, CPU and
        # VLAN interfaces must not inflate the counters
        "ports_total": sum(1 for p in sw.ports.values() if p.is_physical),
        "ports_up": sum(
            1 for p in sw.ports.values() if p.is_physical and p.oper_up
        ),
        # what all of them have before their number, for "numbers only"
        "port_prefix": port_prefix(sw),
    } for sw in switches]

    # VLAN names from all switches (first switch wins on ID conflicts)
    vlan_names: dict[int, str] = {}
    for sw in switches:
        for vlan_id, name in sw.vlan_names.items():
            if name:
                vlan_names.setdefault(vlan_id, name)

    info["external_networks"] = external_networks
    info["trunk_names"] = {
        sw.ip: sorted(port_name(sw, i) for i in trunk_port_ids[sw.ip])
        for sw in switches
    }
    # mac -> where it was seen, all of them uplinks. The caller keeps
    # these off the map however recently the database saw them
    # somewhere: a location written down by an earlier guess is still
    # a guess.
    info["uplink_only"] = uplink_only
    return (
        switch_dicts, links + parallel, hosts, pseudo_switches, vlan_names,
        bridges, info,
    )


def group_beyond_trunk(
    hosts: list[dict],
    trunk_names: dict[str, list[str]],
    threshold: int,
    nodes_on_port: dict[tuple[str, str], dict] | None = None,
    silent: set[str] | None = None,
) -> list[dict]:
    """Collects the devices of one trunk port under a single node.

    A device seen only through a trunk is placed on that trunk, marked
    approximate — the port is right, the place behind it is unknown.
    Drawn one dot at a time, twenty of them make a trunk port look like
    twenty computers plugged into a switch, mixed in with that port's
    real neighbours. On access-sw-1 1/28 that is a cable into a segment, and
    the devices are somewhere past it.

    So they get a container. It is deliberately NOT a "switch without
    SNMP": that node claims a switch is there, and here nobody knows
    what is there. The claim this one makes is the weaker, true one —
    these addresses are visible through this port.

    Pseudo-switches are still never created on a trunk (many MACs on a
    trunk is what a trunk is for, not evidence of anything). This is
    the other half of that rule: the devices whose placement has
    already been decided, and only their drawing is at issue.

    A group hangs off the node standing on that cable when there is
    one — an unpolled bridge or a pseudo-switch, the way an offline
    group does. Never off a switch MoonLan polls: if the devices were
    behind it they would be on its downlink ports, and believing
    otherwise is the defect v0.6.9 exists to close. The caller keeps
    polled devices out of `nodes_on_port`.

    Members get `via` set, so the offline grouping that runs afterwards
    leaves them alone: "we do not know where this is" outranks "this
    has been quiet for a while", and one segment belongs in one place.
    `silent` are the MACs not answering right now, for the count the
    card shows.
    """
    if threshold <= 0:
        return []
    nodes_on_port = nodes_on_port or {}
    silent = silent or set()
    by_port: dict[tuple[str, str], list[dict]] = {}
    for host in hosts:
        if host.get("merged_into") or host.get("via"):
            continue  # already drawn as, or behind, something else
        key = (host["switch"], host["port"])
        if host["port"] not in trunk_names.get(host["switch"], ()):
            continue
        by_port.setdefault(key, []).append(host)
    groups: list[dict] = []
    for (sw_ip, port), members in sorted(by_port.items()):
        if len(members) < threshold:
            continue  # two or three dots read perfectly well alone
        group_id = f"trunk:{sw_ip}:{port}"
        for host in members:
            host["via"] = group_id
        parent = nodes_on_port.get((sw_ip, port))
        groups.append({
            "id": group_id,
            "switch": sw_ip,
            "port": port,
            "count": len(members),
            "silent": sum(1 for m in members if m["mac"] in silent),
            "via": parent["id"] if parent else "",
            "via_name": parent["name"] if parent else "",
        })
    if groups:
        log.info(
            "%d trunk port(s) carry devices with no place of their own: %s",
            len(groups),
            "; ".join(
                f"{g['switch']} {g['port']} ({g['count']} device(s))"
                for g in groups
            ),
        )
    return groups
