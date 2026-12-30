"""SNMP diagnostics for a switch: how MoonLan sees the device.

Usage:  python -m moonlan.diag <ip> [--community public] [--timeout 2]
        python -m moonlan.diag --topology
        python -m moonlan.diag --hosts
        python -m moonlan.diag --port <ip> [--iface Gi0/1] [--watch 3]
        python -m moonlan.diag --config
        python -m moonlan.diag --host <ip|mac>
        python -m moonlan.diag --oui <mac>
        python -m moonlan.diag --fdb <ip> [--iface 1/3]
        python -m moonlan.diag --stp
        python -m moonlan.diag --loop
        python -m moonlan.diag --walk <ip> <oid> [--limit 500]
        python -m moonlan.diag --topology --anonymize

Community and timeout default to the values from config.yaml. The tool
writes nothing to the database and does not need the running service.
The output is meant for debugging topology inference: unmapped
bridge-ports, LAG-MIB support, visibility of neighboring switches in
the FDB. --topology polls every switch from config.yaml and prints the
inferred tree: the root, the branch split, the uplinks and the links.
--hosts compares the FDB, the routers' ARP tables and the database to
show how complete the host inventory is. --port prints the raw error,
discard, octet and packet counters of a switch's ports and, with
--watch, the very rates the alarm engine works with. --host explains
one device (database, FDB, ARP, ping) and --fdb dumps a switch's raw
MAC table with the verdict on every row. --stp prints the raw
dot1dStp* values of every switch next to the verdict they produce, so
"STP is not running here" can be checked rather than believed.
--loop prints the loop-detection state of every switch: the matched
profile, the raw scalars and the raw per-port values, plus the
sysObjectID of every switch no profile covers — which is exactly what
adding a new model needs. --walk dumps any OID subtree, which is how a
private MIB (D-Link 1.3.6.1.4.1.171, HPE 1.3.6.1.4.1.11) gets explored
before it becomes a feature.

--anonymize may be added to any of them. Every report here is a map of
somebody's network — addresses, MAC tables, host names, the port
labels a previous administrator typed in — and that is exactly what
makes it useful in a bug report and exactly what nobody wants
published. The flag rewrites all of it through a table that stays
consistent for the run, so the report still reads as a report. See
moonlan/anonymize.py for what it covers and what it cannot.
"""

from __future__ import annotations

import argparse
import asyncio
import http.client
import importlib.metadata
import json
import sqlite3
import ssl
import sys
import time
from collections import Counter
from dataclasses import replace
from pathlib import Path

from . import (
    counters, https, loopdetect, oui, passkeys, pinger, probes,
    security_audit, settings, stp, updates,
)
from . import lag_ids as lag_ids_mod
from .anonymize import Anonymizer, AnonymizingWriter
from .config import (
    SECRET_KEYS,
    SNMP_V3_LEGACY_AUTH_PROTOCOLS,
    HostSnmp,
    SnmpConfig,
    load_config,
    parse_uplink_ports,
    resolve_host_snmp,
)
from .secrets import SecretValue
from .snmpval import as_octets, is_octets
from .textio import use_utf8
from .corruption import (
    candidates, find_suspects, hamming_distance, sample_mac,
    samples_by_switch,
)
from .routers import RouterIdentity, own_macs as router_own_macs
from .counters import CounterStore, Sample
from .topology import (
    port_up,
    detect_bridges,
    drop_impossible_links,
    match_auxiliary_switch_mac,
    suspect_uplink_ports,
    infer_tree,
    lldp_link_candidates,
    mark_stp_blocking,
    merge_lldp_links,
    normalized_fdb,
    resolve_cycles,
    switch_mac_blocks,
    switch_sightings,
    trunk_ports,
)
from .snmp_collector import (
    PHYSICAL_IF_TYPES,
    OID_BRIDGE_ADDRESS,
    OID_FDB_PORT,
    OID_IF_DESCR,
    OID_IF_HIGH_SPEED,
    OID_IF_NAME,
    OID_IF_OPER_STATUS,
    OID_IF_PHYS_ADDRESS,
    OID_IF_TYPE,
    OID_LAG_ATTACHED_ID,
    OID_PORT_IFINDEX,
    OID_PVID,
    OID_Q_FDB_PORT,
    OID_SYS_DESCR,
    OID_SYS_NAME,
    OID_SYS_OBJECT_ID,
    SnmpCollector,
    SwitchData,
    fmt_mac,
    diagnose_silence,
    infer_lag_groups,
    is_random_mac,
    parse_fdb_entry,
    unknown_bridge_port_reason,
    has_cryptography,
)

MAX_IF_ROWS = 40

# Retry settings are not passed through every diagnostic function; they
# come from config.yaml once, in main(), and every collector built here
# uses them. A CLI run must retry exactly the way the service does, or
# it diagnoses a different machine than the one that is running.
_SNMP = {
    "retries": SnmpConfig.retries,
    "retries_on_break": SnmpConfig.retries_on_break,
    # Per-host settings from config.yaml (switches + routers), so a device
    # with its own timeout or SNMPv3 profile is diagnosed with it.
    # Emptied when --community or explicit v3 CLI overrides are given.
    "per_host": {},
    "default_snmp": None,
}

# Set by --anonymize. Every collector built here then registers the
# names it learns, and stdout rewrites them on the way out.
_ANON: Anonymizer | None = None


class _RegisteringCollector(SnmpCollector):
    """A collector that tells the anonymizer what it just learned.

    One hook rather than a call in each of the eight report
    functions: the names worth hiding are exactly the ones the tool
    reads off the devices, and they all come through here. A report
    added later is anonymised without its author having to remember.
    """

    async def _get(self, host: str, oid: str):
        value = await super()._get(host, oid)
        if oid == OID_SYS_NAME and value is not None and _ANON is not None:
            _ANON.register_switch(str(value))
        return value

    async def collect(self, host: str):
        data = await super().collect(host)
        if _ANON is not None:
            _ANON.register_switch(data.sys_name)
            _ANON.register_names(
                n.sys_name for n in data.lldp_neighbors if n.sys_name
            )
        return data


def _make_collector(community: str, timeout: int) -> SnmpCollector:
    factory = _RegisteringCollector if _ANON is not None else SnmpCollector
    return factory(
        community=community,
        timeout=timeout,
        retries=_SNMP["retries"],
        retries_on_break=_SNMP["retries_on_break"],
        per_host=_SNMP["per_host"],
        default_snmp=_SNMP["default_snmp"],
    )


def _addresses(addresses: list[str], limit: int = 3) -> str:
    """'10.0.0.1 and 37 more' — a MikroTik announces one per VLAN."""
    if not addresses:
        return ""
    if len(addresses) <= limit:
        return ", ".join(addresses)
    return f"{', '.join(addresses[:limit])} and {len(addresses) - limit} more"


def _section(title: str) -> None:
    print(f"\n=== {title} ===")


def _lag_group_line(
    bridge_port: int, members: list[int], speeds: dict[int, int],
    name: str = "", number: int | None = None,
) -> str:
    """'LAG on bridge-port 1: members 1, 2 (2×1000 Mbit/s)', with the
    port's name when the poll gave it one: '… — LAG 1/1+1/2', and the
    switch's own number of the group where it says (v0.8.15):
    '… — LAG 1 · 1/1+1/2', or '… — LAG 1 on the switch' unnamed."""
    member_speeds = [speeds.get(m, 0) for m in members]
    if member_speeds and len(set(member_speeds)) == 1 and member_speeds[0]:
        speed = f"{len(members)}×{member_speeds[0]} Mbit/s"
    else:
        speed = f"total {sum(member_speeds)} Mbit/s"
    member_list = ", ".join(str(m) for m in members)
    if name:
        named = f" — {lag_ids_mod.label(name, number)}"
    else:
        named = f" — LAG {number} on the switch" if number is not None else ""
    return (
        f"LAG on bridge-port {bridge_port}: members {member_list} "
        f"({speed}){named}"
    )


async def _lag_numbers(
    collector: SnmpCollector, ip: str, sys_object_id: str,
    groups: dict[int, list[int]],
) -> dict[int, int]:
    """The switch's own numbers of the inferred aggregates (bridge-port
    -> number), for a model with a profile in lag_ids.py — the same
    walk and the same exact match as the scan; {} for any other, and
    nothing is asked of it"""
    profile = lag_ids_mod.profile_for(sys_object_id)
    if profile is None or not groups:
        return {}
    table = await lag_ids_mod.read_groups(collector, ip, profile)
    numbers, unmatched = lag_ids_mod.match(table, groups)
    for number, ports in sorted(unmatched.items()):
        print(f"  ({profile.name}: LAG group {number} is ports "
              f"{', '.join(map(str, sorted(ports)))} — no inferred "
              f"aggregate has these members, so it gets no number)")
    return numbers


async def _own_macs_light(
    collector: SnmpCollector, ip: str
) -> tuple[str | None, set[str]]:
    """A neighbor's sysName and own_macs (bridge MAC + ifPhysAddress), no FDB."""
    sys_name = await collector._get(ip, OID_SYS_NAME)
    if sys_name is None:
        return None, set()
    macs: set[str] = set()
    bridge = await collector._get(ip, OID_BRIDGE_ADDRESS)
    if bridge is not None:
        macs.add(fmt_mac(as_octets(bridge)))
    async for _suffix, value in collector._walk(ip, OID_IF_PHYS_ADDRESS):
        raw = as_octets(value)
        if len(raw) == 6 and any(raw):
            macs.add(fmt_mac(raw))
    return str(sys_name), macs


async def run_diag(
    ip: str, community: str, timeout: int, config_switches: list[str]
) -> None:
    collector = _make_collector(community, timeout)

    sys_name = await collector._get(ip, OID_SYS_NAME)
    if sys_name is None:
        _verdict, why = await diagnose_silence(collector, ip, OID_SYS_NAME)
        sys.exit(f"{ip} does not respond to SNMP: {why}")

    # 1. General information
    _section("1. General information")
    print(f"sysName:    {sys_name}")
    sys_descr = await collector._get(ip, OID_SYS_DESCR)
    print(f"sysDescr:   {sys_descr if sys_descr is not None else '—'}")
    # the vendor's model identifier — it is what the loop-detection
    # profiles are keyed by, so --loop needs it and so does anyone
    # adding a new model
    sys_object_id = await collector._get(ip, OID_SYS_OBJECT_ID)
    print(f"sysObjectID: {sys_object_id if sys_object_id is not None else '—'}")
    bridge = await collector._get(ip, OID_BRIDGE_ADDRESS)
    bridge_mac = fmt_mac(as_octets(bridge)) if bridge is not None else ""
    print(f"bridge MAC: {bridge_mac or '—'}")

    # 2. Interfaces
    _section("2. Interfaces (ifTable)")
    if_types: dict[int, int] = {}
    if_names: dict[int, str] = {}
    if_oper: dict[int, int] = {}
    async for suffix, value in collector._walk(ip, OID_IF_DESCR):
        if_names[suffix[0]] = str(value).strip()
    async for suffix, value in collector._walk(ip, OID_IF_NAME):
        name = str(value).strip()
        if name:
            if_names[suffix[0]] = name
    async for suffix, value in collector._walk(ip, OID_IF_TYPE):
        if_types[suffix[0]] = int(value)
    async for suffix, value in collector._walk(ip, OID_IF_OPER_STATUS):
        if_oper[suffix[0]] = int(value)
    if_speeds: dict[int, int] = {}
    async for suffix, value in collector._walk(ip, OID_IF_HIGH_SPEED):
        if_speeds[suffix[0]] = int(value)
    indexes = sorted(set(if_names) | set(if_types) | set(if_oper))
    physical = [i for i in indexes if if_types.get(i) in PHYSICAL_IF_TYPES]
    types_str = "/".join(str(t) for t in sorted(PHYSICAL_IF_TYPES))
    print(
        f"ifTable entries: {len(indexes)}, "
        f"physical (ifType {types_str}): {len(physical)}"
    )
    for i in indexes[:MAX_IF_ROWS]:
        oper = {1: "up", 2: "down"}.get(if_oper.get(i, 0), "?")
        print(
            f"  ifIndex {i:>4}  type {if_types.get(i, '?'):>4}  "
            f"oper {oper:<4}  {if_names.get(i, '')}"
        )
    if len(indexes) > MAX_IF_ROWS:
        print(f"  … and {len(indexes) - MAX_IF_ROWS} more rows")

    # 3. dot1dBasePortIfIndex
    _section("3. dot1dBasePortIfIndex (bridge-port -> ifIndex)")
    port_map: dict[int, int] = {}
    async for suffix, value in collector._walk(ip, OID_PORT_IFINDEX):
        port_map[suffix[0]] = int(value)
    if not port_map:
        print("the table is empty")
    for bridge_port in sorted(port_map):
        print(f"  bridge-port {bridge_port:>4} -> ifIndex {port_map[bridge_port]}")

    # 4. own_macs
    _section("4. own_macs")
    own_macs: set[str] = set()
    if bridge_mac:
        own_macs.add(bridge_mac)
    async for _suffix, value in collector._walk(ip, OID_IF_PHYS_ADDRESS):
        raw = as_octets(value)
        if len(raw) == 6 and any(raw):
            own_macs.add(fmt_mac(raw))
    print(f"total: {len(own_macs)} (the management-IP MAC from ARP is not included)")
    for mac in sorted(own_macs)[:10]:
        print(f"  {mac}")
    if len(own_macs) > 10:
        print(f"  … and {len(own_macs) - 10} more")

    # 5. FDB
    _section("5. FDB (MAC address table)")
    fdb: dict[str, int] = {}  # MAC -> bridge-port (first occurrence)
    for label, oid in (("BRIDGE-MIB", OID_FDB_PORT), ("Q-BRIDGE-MIB", OID_Q_FDB_PORT)):
        count = 0
        async for suffix, value in collector._walk(ip, oid):
            count += 1
            mac = ":".join(f"{octet:02x}" for octet in suffix[-6:])
            fdb.setdefault(mac, int(value))
        print(f"{label}: {count} entries")
    print(f"unique MACs: {len(fdb)}")
    per_port = Counter(fdb.values())
    # the service's rule (v0.8.6): an unmapped bridge-port is a port only
    # when it is an inferred aggregate; its rows are dropped otherwise
    physical = {i for i in indexes if if_types.get(i) in PHYSICAL_IF_TYPES}
    synthetic = {bp for bp in per_port if bp != 0 and bp not in port_map}
    groups = infer_lag_groups(physical, set(port_map), synthetic)
    for bridge_port in sorted(per_port):
        if bridge_port == 0:
            mapped = "port 0 (CPU / the switch itself)"
        elif bridge_port in port_map:
            mapped = f"ifIndex {port_map[bridge_port]}"
        elif bridge_port in groups:
            mapped = "NOT in dot1dBasePortIfIndex: an aggregate, "
            mapped += f"synthetic ifIndex {-bridge_port}"
        else:
            mapped = "DROPPED: " + unknown_bridge_port_reason(bridge_port)
        print(f"  bridge-port {bridge_port:>4}: {per_port[bridge_port]:>4} MACs, {mapped}")

    # 6. LAG-MIB
    _section("6. IEEE8023-LAG-MIB (dot3adAggPortAttachedAggID)")
    lag: dict[int, int] = {}
    async for suffix, value in collector._walk(ip, OID_LAG_ATTACHED_ID):
        lag[suffix[0]] = int(value)
    if not lag:
        print("no entries — LAG-MIB is not supported or not available")
    else:
        print(f"entries: {len(lag)}")
        for member in sorted(lag):
            note = (
                "  <- aggregate member"
                if lag[member] not in (0, member)
                else ""
            )
            print(f"  ifIndex {member:>4} -> aggregate {lag[member]}{note}")
    # LAG composition inferred from the dot1dBasePortIfIndex gaps
    print("inferred LAG groups (from missing bridge-ports):")
    if not groups:
        print("  none")
    numbers = await _lag_numbers(
        collector, ip, str(sys_object_id or ""), groups
    )
    for bridge_port, members in sorted(groups.items()):
        print("  " + _lag_group_line(
            bridge_port, members, if_speeds, number=numbers.get(bridge_port)
        ))

    # 7. Other switches from config.switches
    _section("7. Other switches from config.yaml in this device's FDB")
    others = [other for other in config_switches if other != ip]
    if not others:
        print("no other switches in config.yaml")
    for other_ip in others:
        other_name, other_macs = await _own_macs_light(collector, other_ip)
        if other_name is None:
            print(f"{other_ip}: does not respond to SNMP — skipped")
            continue
        seen = {mac: fdb[mac] for mac in other_macs if mac in fdb}
        if seen:
            where = ", ".join(
                f"{mac} on bridge-port {bp}" for mac, bp in sorted(seen.items())
            )
            print(f"{other_ip} ({other_name}): VISIBLE — {where}")
        else:
            print(
                f"{other_ip} ({other_name}): NOT visible in the FDB "
                f"(MACs checked: {len(other_macs)})"
            )


async def _collect_all(collector, cfg) -> tuple[list, list[tuple[str, int]]]:
    """Polls every configured switch under the same budget as the service.

    v0.6.12 gave each host a time budget so one slow agent could not
    hold the whole scan. The diagnostics kept a bare `asyncio.gather`,
    so `diag --topology` on this network waited eight minutes for a
    RouterOS box while the service it is meant to explain had long
    since moved on. A tool that behaves differently from the thing it
    diagnoses is diagnosing something else.
    """

    async def one(ip: str):
        try:
            return await asyncio.wait_for(
                collector.collect(ip), cfg.host_budget(ip)
            )
        except asyncio.TimeoutError:
            return None

    results = await asyncio.gather(*(one(ip) for ip in cfg.switches))
    collected = []
    over_budget: list[tuple[str, int]] = []
    for ip, data in zip(cfg.switches, results):
        if data is None:
            over_budget.append((ip, cfg.host_budget(ip)))
            continue
        collected.append(data)
    return collected, over_budget


async def run_topology_view(community: str, timeout: int, cfg) -> None:
    """Section 8: poll every configured switch and print the inferred tree."""
    _section("8. Topology view")
    if not cfg.switches:
        sys.exit("no switches in config.yaml")
    collector = _make_collector(community, timeout)
    print(f"polling {len(cfg.switches)} switches from config.yaml…")
    collected, over_budget = await _collect_all(collector, cfg)
    for ip, budget in over_budget:
        print(
            f"{ip}: did not finish inside its {budget} s poll budget — "
            f"excluded from this view"
        )
    # Like the server: add the management-IP MAC from the routers' ARP
    arp_by_mac: dict[str, str] = {}
    if cfg.routers:
        for table in await asyncio.gather(
            *(collector.collect_arp(ip) for ip in cfg.routers)
        ):
            arp_by_mac.update(table)
        ip_to_mac = {ip: mac for mac, ip in arp_by_mac.items()}
        for sw in collected:
            mac = ip_to_mac.get(sw.ip)
            if mac:
                sw.own_macs.add(mac)

    switches = [sw for sw in collected if sw.reachable]
    for sw in collected:
        if not sw.reachable:
            print(f"{sw.ip}: does not respond to SNMP — excluded")
    if not switches:
        sys.exit("no reachable switches")

    by_ip = {sw.ip: sw for sw in switches}
    fdb = normalized_fdb(switches)
    switches_on_port, sees = switch_sightings(switches, fdb)
    lldp_pairs = lldp_link_candidates(switches)
    links, uplinks, info = infer_tree(
        switches, switches_on_port, sees, lldp_pairs
    )
    mismatches = merge_lldp_links(links, lldp_pairs, by_ip)
    # The same two passes the service runs, in the same order, or this
    # view would explain a map nobody is looking at
    info["dropped_links"] = drop_impossible_links(
        links, lldp_pairs, uplinks, info.get("root")
    )
    mark_stp_blocking(switches, links)
    info["dropped_links"] += resolve_cycles(
        links, lldp_pairs, uplinks, info.get("root")
    )

    def label(ip: str) -> str:
        sw = by_ip.get(ip)
        return f"{sw.sys_name} ({ip})" if sw and sw.sys_name else ip

    def port_name(ip: str, port) -> str:
        if port is None:
            return "?"
        sw = by_ip[ip]
        p = sw.ports.get(port)
        return p.name if p and p.name else str(port)

    root_ip = info["root"]
    print(f"root: {label(root_ip)}, "
          f"sees {len(sees[root_ip])} of {len(switches) - 1} switches")
    print("branches by root port:")
    if not info["branches"]:
        print("  none")
    for port, members in sorted(info["branches"].items()):
        names = ", ".join(label(ip) for ip in members)
        print(f"  {port_name(root_ip, port)}: {names}")
    print("uplinks:")
    for ip, port in sorted(uplinks.items()):
        print(f"  {label(ip)}: {port_name(ip, port)}")
    # Everything else carries hosts. A port wrongly listed here takes
    # every device behind it off the map, so the reason is spelled out.
    print("trunk ports (excluded from host binding):")
    for ip, ports in sorted(
        trunk_ports(switches, switches_on_port, uplinks, lldp_pairs).items()
    ):
        listed = ", ".join(
            f"{port_name(ip, i)} ({why})" for i, why in sorted(ports.items())
        )
        print(f"  {label(ip)}: {listed or 'none'}")
    print("LAG groups:")
    any_groups = False
    for sw in switches:
        speeds = {p.if_index: p.speed_mbps for p in sw.ports.values()}
        for bridge_port, members in sorted(sw.lag_groups.items()):
            any_groups = True
            trunk = sw.ports.get(-bridge_port)
            line = _lag_group_line(
                bridge_port, members, speeds, trunk.name if trunk else "",
                sw.lag_ids.get(bridge_port),
            )
            print(f"  {label(sw.ip)}: {line}")
    if not any_groups:
        print("  none")
    # Every line the map would draw, with what is known about it: a
    # link whose ports are down, or whose source is a guess, or that
    # only exists because nothing better was available, reads very
    # differently from one both devices confirmed.
    # an aggregate by its members, as the ports panel shows it (v0.8.11)
    oper = {
        sw.ip: {
            (p.name or str(p.if_index)): port_up(sw, p.if_index)
            for p in sw.ports.values()
        }
        for sw in switches
    }

    def port_state(ip: str, name: str) -> str:
        if name in ("?", ""):
            return "?"
        up = oper.get(ip, {}).get(name)
        return "?" if up is None else ("up" if up else "DOWN")

    print("links:")
    if not links:
        print("  none")
    for link in links:
        trunk = "  (LAG trunk)" if link["lag"] and link["lag"].get("trunk") else ""
        lacp = (
            f"  (LACP ×{link['lag']['count']})"
            if link["lag"] and link["lag"].get("count", 0) > 1
            else ""
        )
        speed = (
            f"{link['speed_mbps'] / 1000:g} Gbit/s"
            if link["speed_mbps"] >= 1000
            else f"{link['speed_mbps']} Mbit/s" if link["speed_mbps"]
            else "speed unknown"
        )
        flags = "".join(
            mark for mark, on in (
                ("  [STP BLOCKING]", link.get("stp_blocking")),
                ("  [branch order unknown]", link.get("order_unknown")),
                ("  [in an unresolved ring]", link.get("cycle_unresolved")),
            ) if on
        )
        print(
            f"  {label(link['a'])} [{link['a_port']} "
            f"{port_state(link['a'], link['a_port'])}] — "
            f"{label(link['b'])} [{link['b_port']} "
            f"{port_state(link['b'], link['b_port'])}]"
            f"  {speed}  source: {link.get('source', 'fdb')}"
            f"{trunk}{lacp}{flags}"
        )

    # What the inference took back, and what it could not settle. Both
    # change the picture, and neither is visible in the picture itself.
    print("\nlinks withdrawn by the inference:")
    dropped = info.get("dropped_links") or []
    if not dropped:
        print("  none")
    for entry in dropped:
        why = (
            f"LLDP puts {entry['b']} behind {entry['behind']}"
            if entry.get("reason") == "behind"
            else f"closes a ring with no blocked port: {entry.get('cycle', '')}"
        )
        print(
            f"  {label(entry['a'])} [{entry['a_port']}] — "
            f"{label(entry['b'])} [{entry['b_port']}] "
            f"({entry.get('source', 'fdb')}): {why}"
        )
    unresolved = [link for link in links if link.get("cycle_unresolved")]
    print("rings left standing (no blocked port, nothing to choose by):")
    if not unresolved:
        print("  none")
    for link in unresolved:
        print(
            f"  {label(link['a'])} [{link['a_port']}] — "
            f"{label(link['b'])} [{link['b_port']}] "
            f"({link.get('source', 'fdb')})"
        )
    if info["unplaced"]:
        print("unplaced (not visible from the root):")
        for ip in info["unplaced"]:
            print(f"  {label(ip)}")

    # LLDP: what the devices say about each other, and where that
    # disagrees with what the MAC tables implied
    print("\nLLDP neighbours:")
    any_lldp = False
    for sw in switches:
        for neighbor in sw.lldp_neighbors:
            any_lldp = True
            where = (
                f"{port_name(sw.ip, neighbor.local_ifindex)}"
                f" via {neighbor.port_matched_by}"
                if neighbor.local_ifindex is not None
                else f"lldpLocPortNum {neighbor.local_port_num} (UNMATCHED)"
            )
            caps = ", ".join(sorted(neighbor.cap_enabled)) or "no capabilities TLV"
            if neighbor.local_ifindex in sw.lldp_forwarded:
                flag = "  <- did not come from this cable, not used for links"
            elif neighbor.local_ifindex in sw.lldp_crowded:
                flag = "  <- several devices on this port, no link inferred"
            else:
                flag = ""
            rows = (
                f", {neighbor.rows} table rows merged"
                if neighbor.rows > 1 else ""
            )
            print(
                f"  {label(sw.ip)} [{where}] -> "
                f"{neighbor.sys_name or neighbor.chassis_id} "
                f"({neighbor.chassis_id}) port {neighbor.port_id or '?'}"
                + (f", {_addresses(neighbor.mgmt_ips)}"
                   if neighbor.mgmt_ips else "")
                + f", {caps}{rows}{flag}"
            )
    if not any_lldp:
        print("  none — no switch reports an LLDP neighbour")

    print("\nLLDP vs FDB mismatches:")
    if not mismatches:
        print("  none — every LLDP-confirmed link matches the inference")
    for m in mismatches:
        if m["kind"] == "weak_port":
            print(
                f"  {label(m['side'])}: LLDP puts the link on "
                f"{m['lldp_ports'][0]}, but only from lldpRemLocalPortNum "
                f"({m['matched_by']}); the MAC tables say "
                f"{m['fdb_ports'][0]} and are taken instead"
            )
        elif m["kind"] == "ports":
            print(
                f"  {label(m['a'])} — {label(m['b'])}: LLDP says "
                f"{m['lldp_ports'][0]}/{m['lldp_ports'][1]}, the MAC tables "
                f"suggested {m['fdb_ports'][0]}/{m['fdb_ports'][1]}"
            )
        else:
            print(
                f"  {label(m['a'])} [{m['lldp_ports'][0]}] — "
                f"{label(m['b'])} [{m['lldp_ports'][1]}]: reported by LLDP "
                f"only, the MAC tables do not show this link"
            )

    switch_macs = {mac for sw in switches for mac in sw.own_macs}
    bridges, other_devices, unidentified = detect_bridges(
        switches, switch_macs,
        trunk_ports(switches, switches_on_port, uplinks, lldp_pairs),
    )
    # A way out of the network that nobody has told MoonLan about: the
    # branch to the provider looks like any other access port until it
    # is listed in uplink_ports.
    print("\nports that look like a way out of the network:")
    host_ips: list[tuple[str, str, str]] = []
    for sw in switches:
        for mac, if_index in fdb[sw.ip].items():
            address = arp_by_mac.get(mac, "")
            if address:
                host_ips.append((sw.ip, port_name(sw.ip, if_index), address))
    infrastructure = set(cfg.switches) | set(cfg.routers)
    suspects = suspect_uplink_ports(
        switches, host_ips, parse_uplink_ports(cfg.uplink_ports),
        infrastructure=infrastructure,
        infrastructure_macs={
            mac for mac, ip in arp_by_mac.items() if ip in infrastructure
        },
    )
    if not suspects:
        print("  none")
    for (sw_ip, port), why in sorted(suspects.items()):
        print(f"  {label(sw_ip)} {port}: {why['text']}")
        print(f'    add "{sw_ip}:{port}" to uplink_ports in config.yaml')

    print("\nbridges (LLDP capability 'bridge'):")
    if not bridges:
        print("  none")
    for bridge in bridges:
        print(
            f"  {bridge['name']} ({bridge['chassis_id']})"
            + (f" {_addresses(bridge['mgmt_ips'])}" if bridge["mgmt_ips"] else "")
            + f" behind {label(bridge['switch'])} {bridge['port']}"
            + ("  [trunk port]" if bridge["trunk"] else "")
            + ("  [capability assumed: this agent reports none for anyone]"
               if bridge.get("cap_assumed") else "")
        )
    # These are NOT bridges, and they are not anonymous either: they
    # said what they are. Only the section below is unidentified.
    print("\nother identified LLDP devices (routers, phones, stations):")
    if not other_devices:
        print("  none")
    for device in other_devices:
        print(
            f"  {device['name']} ({device['chassis_id']}) — {device['kind']}"
            + (f", {_addresses(device['mgmt_ips'])}"
               if device["mgmt_ips"] else "")
            + f" behind {label(device['switch'])} {device['port']}"
        )

    print("\nunidentified LLDP devices (no capabilities TLV):")
    if not unidentified:
        print("  none")
    for device in unidentified:
        print(
            f"  {device['name']} ({device['chassis_id']})"
            + (f" {_addresses(device['mgmt_ips'])}" if device["mgmt_ips"] else "")
            + f" behind {label(device['switch'])} {device['port']}"
        )
    if unidentified:
        print(
            "  ^ these sent no capabilities TLV. That proves nothing about "
            "what they are, so they get no node on the map and raise no "
            "alarm — most of them are cameras and phones."
        )


def _subnet(ip: str) -> str:
    parts = ip.split(".")
    return ".".join(parts[:3]) + ".0/24" if len(parts) == 4 else ip


def _db_snapshot(path: str) -> list[dict] | None:
    """Reads the hosts table without touching it (read-only URI)."""
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    except sqlite3.OperationalError:
        return None
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute("SELECT * FROM hosts").fetchall()
    except sqlite3.DatabaseError:
        return None
    finally:
        conn.close()
    hosts = [dict(row) for row in rows]
    if _ANON is not None:
        # reverse-DNS names out of the inventory: the other half of
        # what a report gives away, and the half no pattern can find
        _ANON.register_names(row.get("name") or "" for row in hosts)
    return hosts


async def run_host_inventory(community: str, timeout: int, cfg) -> None:
    """Section 9: how complete the host inventory is and what is missing.

    Polls the FDB of every configured switch and the ARP tables of
    every configured router, then compares the two: devices behind a
    router (or behind an unpolled switch) show up in ARP only and can
    never appear on an L2 map.
    """
    _section("9. Host inventory")
    if not cfg.switches:
        sys.exit("no switches in config.yaml")
    collector = _make_collector(community, timeout)
    collected, over_budget = await _collect_all(collector, cfg)
    for ip, budget in over_budget:
        print(
            f"{ip}: did not finish inside its {budget} s poll budget — its "
            f"MAC table is missing from every comparison below, so the "
            f"devices behind it will read as \"known but not in any FDB\". "
            f"That is this poll giving up, not the devices going away."
        )
    switch_macs = {mac for sw in collected for mac in sw.own_macs}

    print("MAC addresses in the FDB (switch MACs excluded):")
    fdb_macs: set[str] = set()
    for sw in collected:
        if not sw.reachable:
            print(f"  {sw.ip}: does not respond to SNMP")
            continue
        macs = set(sw.fdb) - switch_macs
        fdb_macs |= macs
        print(f"  {sw.sys_name or sw.ip} ({sw.ip}): {len(macs)}")
    print(f"  unique across all switches: {len(fdb_macs)}")

    print("\nARP sources:")
    arp: dict[str, str] = {}
    if not cfg.routers:
        print("  none configured — host IP addresses are unknown")
    for ip in cfg.routers:
        table = await collector.collect_arp(ip)
        print(f"  {ip}: {len(table)} entries")
        arp.update(table)
    arp_macs = set(arp) - switch_macs
    if cfg.routers:
        print(f"  unique MACs from all sources: {len(arp_macs)}")

    print("\nFDB vs ARP:")
    both = fdb_macs & arp_macs
    print(f"  on a switch port and in ARP (located, IP known): {len(both)}")
    print(f"  on a switch port only (no IP known): {len(fdb_macs - arp_macs)}")
    print(
        f"  in ARP only (not on any polled port): {len(arp_macs - fdb_macs)}"
    )

    print("\nKnown IP addresses by subnet:")
    per_subnet: dict[str, list[int]] = {}
    for mac, ip in arp.items():
        if mac in switch_macs:
            continue
        counts = per_subnet.setdefault(_subnet(ip), [0, 0])
        counts[0] += 1
        if mac in fdb_macs:
            counts[1] += 1
    if not per_subnet:
        print("  no ARP data")
    for subnet, (total, located) in sorted(
        per_subnet.items(), key=lambda kv: (-kv[1][0], kv[0])
    ):
        note = "" if located else "   <- no device of this subnet is on any port"
        print(f"  {subnet}: {total} devices, {located} on switch ports{note}")

    _print_makers(cfg, fdb_macs | arp_macs)

    print(f"\nDatabase ({cfg.db_path}):")
    rows = _db_snapshot(cfg.db_path)
    if rows is None:
        print("  not readable (the service has not created it yet)")
        return
    grace = cfg.host_grace_hours * 3600
    now = time.time()
    missing = [r for r in rows if r["mac"] not in fdb_macs]
    in_grace = [
        r for r in missing
        if r["switch_ip"] and now - r["last_seen"] < grace
    ]
    print(f"  hosts: {len(rows)}")
    print(
        f"  not in any current FDB: {len(missing)} "
        f"(still within the {cfg.host_grace_hours:g} h grace window: "
        f"{len(in_grace)})"
    )
    print(f"  never located (no switch port): "
          f"{sum(1 for r in rows if not r['switch_ip'])}")
    # Seen too few times to be called a device: stored, but on no map
    # and in no alarm. A large number here means damaged frames.
    print(
        f"  unconfirmed (fewer than {cfg.new_host_confirm_scans} sightings, "
        f"no IP): {sum(1 for r in rows if not r.get('confirmed'))}"
    )
    print(f"  without an IP: {sum(1 for r in rows if not r['ip'])}")
    print(f"  without a name: {sum(1 for r in rows if not r['name'])}")


def _maker_line(registry, mac: str) -> str:
    """Who made it, in one line for a report."""
    maker = registry.lookup(mac)
    if maker.status == "found":
        return f"{maker.name}  ({maker.registry}, {maker.prefix})"
    return {
        "unregistered": "not in the IEEE register",
        "local": "none — a random or hand-set (locally administered) address",
        "group": "none — a group (multicast or broadcast) address",
        "no_registry": f"unknown — no IEEE register in {registry.folder}; "
                       f"{oui.UPDATE_COMMAND}",
        "invalid": "not a MAC address",
    }[maker.status]


def _print_makers(cfg, macs: set[str], top: int = 15) -> None:
    """Part of --hosts: who made the devices in the FDB and ARP tables —
    the makers, most first, and how many have none to name."""
    registry = oui.Registry.load(cfg.oui_folder())
    print(f"\nMakers of these devices (IEEE register, {len(macs)} MACs):")
    if not registry.loaded:
        print(f"  no IEEE register in {registry.folder} — "
              f"{oui.UPDATE_COMMAND} fetches it")
        return
    names: Counter = Counter()
    other: Counter = Counter()
    for mac in macs:
        maker = registry.lookup(mac)
        if maker.status == "found":
            names[maker.name] += 1
        else:
            other[maker.status] += 1
    width = max((len(name) for name, _ in names.most_common(top)), default=0)
    for name, count in names.most_common(top):
        print(f"  {name:<{width}}  {count}")
    if len(names) > top:
        rest = sum(names.values()) - sum(c for _, c in names.most_common(top))
        print(f"  … {len(names) - top} more makers: {rest}")
    if other["local"]:
        print(f"  random or hand-set addresses (no maker): {other['local']}")
    if other["unregistered"]:
        print(f"  not in the IEEE register: {other['unregistered']}")


def run_oui_lookup(target: str, cfg) -> None:
    """Section 17: who made a device, and why the register says so —
    which register, which prefix, and what the shorter prefix over it
    would have said."""
    _section(f"17. Maker of {target}")
    digits = oui.normalize(target)
    if digits is None:
        sys.exit(f"{target!r} is not a MAC address (12 hex digits, any "
                 f"separators)")
    registry = oui.Registry.load(cfg.oui_folder())
    pretty = ":".join(digits[i:i + 2] for i in range(0, 12, 2))
    print(f"address:   {pretty}")
    if registry.files:
        print(f"register:  {registry.folder} — " + ", ".join(
            f"{f.source.registry} {f.rows}" for f in registry.files
        ) + ", files from " + time.strftime(
            "%Y-%m-%d", time.localtime(registry.oldest())))
    else:
        print(f"register:  none in {registry.folder}")
    maker = registry.lookup(digits)
    print(f"maker:     {_maker_line(registry, digits)}")
    if maker.status == "found":
        print(f"matched:   {maker.registry}, {len(maker.prefix)} hex digits "
              f"({len(maker.prefix) * 4} bits): {maker.prefix}")
        if len(maker.prefix) > 6:
            # the block it is carved from, which a lookup by the first
            # three bytes alone would have reported
            parent = registry.tables[6].get(digits[:6])
            if parent:
                print(f"carved from the MA-L block {digits[:6]}: "
                      f"{parent[0]}")
    elif maker.status in ("local", "group"):
        first = int(digits[:2], 16)
        print(f"first byte {digits[:2]} = {first:08b}: "
              + ("bit 0 (group) is set" if maker.status == "group"
                 else "bit 1 (locally administered) is set")
              + " — such an address is not looked up")
    elif maker.status == "unregistered":
        print(f"looked up: {digits[:9]} (MA-S, IAB), {digits[:7]} (MA-M), "
              f"{digits[:6]} (MA-L) — none listed")


def _print_oui(cfg) -> None:
    """Part of --config: the IEEE register — where, how much, how old."""
    registry = oui.Registry.load(cfg.oui_folder())
    print(f"\nIEEE register of MAC blocks (oui.path): {registry.folder}")
    have = {f.source.registry: f for f in registry.files}
    now = time.time()
    for source in oui.SOURCES:
        loaded = have.get(source.registry)
        if loaded is None:
            print(f"  {source.registry:<5} {source.file:<10} missing")
            continue
        age = (now - loaded.modified) / 86400
        print(
            f"  {source.registry:<5} {source.file:<10} {loaded.rows:>6} rows, "
            f"{time.strftime('%Y-%m-%d', time.localtime(loaded.modified))} "
            f"({age:.0f} days)"
            + ("  <- older than " + str(oui.STALE_DAYS) + " days"
               if age > oui.STALE_DAYS else "")
        )
    for problem in registry.problems:
        print(f"    ^ {problem} — not used")
    if not registry.loaded:
        print(f"  no register: devices show no maker. {oui.UPDATE_COMMAND} "
              f"fetches it, or copy the four files there by hand "
              f"(docs/OPERATIONS.md)")
    elif len(registry.files) < len(oui.SOURCES):
        print("  ^ a register is missing: devices from its blocks show the "
              "block's owner, or none")
    elif (now - (registry.oldest() or now)) / 86400 > oui.STALE_DAYS:
        print(f"  ^ old: the newest makers are missing — {oui.UPDATE_COMMAND}")


def _mask_item(value):
    if isinstance(value, SecretValue):
        return "***" if value else ""
    if isinstance(value, dict):
        return {
            k: ("***" if str(k) in SECRET_KEYS and v else _mask_item(v))
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [_mask_item(v) for v in value]
    if isinstance(value, tuple):
        return tuple(_mask_item(v) for v in value)
    return value


def _mask(key: str, value) -> str:
    """Credentials are not printed, only whether they are set."""
    if isinstance(value, SecretValue):
        return "***" if value else ""
    if key.rsplit(".", 1)[-1] in SECRET_KEYS and value:
        return "***"
    if isinstance(value, list):
        return "[" + ", ".join(str(_mask_item(v)) for v in value) + "]"
    if isinstance(value, dict):
        return str(_mask_item(value))
    return str(value)


def _host_snmp_status(polled: HostSnmp) -> str:
    if polled.error:
        return f"fail-closed: {polled.error}"
    if polled.version == "3" and polled.v3 is not None:
        return f"v3 {polled.v3.auth_protocol}/{polled.v3.priv_protocol}"
    return f"v{polled.version}"


def _print_host_snmp_table(label: str, plural: str, ips: list[str], cfg) -> None:
    print(f"\nSNMP settings per {label} (* = set for this {label}, "
          "the rest inherited from snmp:):")
    if not ips:
        print(f"  no {plural} configured")
        return
    columns = ("version", "timeout", "retries", "retries_on_break",
               "host_budget_seconds", "community")
    header = f"  {label:<18}" + "".join(
        f"{name:>21}" for name in columns
    ) + "  status"
    print(header)
    for ip in ips:
        polled = cfg.host_snmp(ip)
        cells = []
        for name in columns:
            value = getattr(polled, name)
            is_explicit = name in polled.explicit
            if name == "community" and polled.version == "3":
                value = "-"
                is_explicit = False
            elif name in SECRET_KEYS:
                value = _mask(name, value)
            mark = "*" if is_explicit else " "
            cells.append(f"{str(value) + mark:>21}")
        print(f"  {ip:<18}" + "".join(cells) + f"  {_host_snmp_status(polled)}")


def run_config_audit(cfg, settings_rows: dict | None = None) -> None:
    """Section 11: the effective configuration and where it came from.

    A config.yaml written for an older version keeps overriding
    settings whose meaning has changed (errors_per_minute: 10 used to
    count discards too) and misses the ones added since, which then
    apply their defaults silently. Both are visible here.
    """
    _section("11. Effective configuration")
    report = cfg.report
    if report is None:
        sys.exit("configuration report is not available")
    print(
        f"config.yaml: {report.path}"
        + ("" if report.exists else "  (not found — every setting is a default)")
    )
    # the keys that are Settings now have a section of their own below
    values = [v for v in report.values if v[0] not in settings.MOVED_PATHS]
    print(f"\n{'setting':<42} {'value':<28} source")
    for key, value, source in values:
        print(f"{key:<42} {_mask(key, value):<28} {source}")

    print(
        f"\nfrom config.yaml: "
        f"{sum(1 for v in values if v[2] == 'config.yaml')}, "
        f"defaults: {sum(1 for v in values if v[2] == 'default')}"
    )

    print("\nkeys in config.yaml MoonLan does not know (ignored):")
    if report.unknown:
        for key in report.unknown:
            print(f"  {key}")
        print("  ^ a typo, or a setting removed in a later version")
    else:
        print("  none")

    print("\nkeys missing from config.yaml (defaults apply):")
    missing = [v for v in values if v[2] == "default"] if report.exists else []
    if missing:
        for key, value, _ in missing:
            print(f"  {key} = {_mask(key, value)}")
    else:
        print("  none")

    starved = cfg.starved_counters()
    if starved:
        print(
            f"\npoll budget at or above twice counters_interval_seconds "
            f"({cfg.counters_interval_seconds} s):"
        )
        for ip, budget in starved:
            print(f"  {ip}: host_budget_seconds = {budget}")
        print(
            "  ^ while a scan holds one of these, its counters cycle is\n"
            "    skipped, so its rates age visibly between scans. Not an\n"
            "    error — the panel shows them with their age — but lower\n"
            "    the budget for those devices if you can."
        )

    if report.problems:
        print("\nentries in switches: / routers: / snmp: that could not be used:")
        for problem in report.problems:
            print(f"  {problem}")

    if cfg.uses_snmpv3() and not has_cryptography():
        print(
            "\nWARNING: SNMPv3 is configured, but `cryptography` is not "
            "installed — SNMPv3 hosts stay fail-closed (no PDUs sent)."
        )

    legacy_v3 = cfg.snmpv3_legacy_auth_targets()
    if legacy_v3:
        print(
            "\nWARNING: SNMPv3 legacy auth_protocol SHA-1 is active for: "
            + ", ".join(target for target, _ in legacy_v3)
            + ". Prefer SHA-256, SHA-384, or SHA-512 when the device supports it."
        )

    _print_settings(cfg, settings_rows or {})
    _print_journal(cfg)
    _print_updates(cfg)
    _print_node_menu(cfg)
    _print_oui(cfg)
    _print_https(cfg)
    _print_sign_in(cfg)

    # The settings each switch is actually polled with. The global
    # section is only half the answer once a switch may carry keys of
    # its own, and "which timeout is this device on" is the first
    # question asked of a device that polls slowly.
    _print_host_snmp_table("switch", "switches", cfg.switches, cfg)
    if cfg.routers:
        _print_host_snmp_table("router", "routers", cfg.routers, cfg)

    _print_poll_times(cfg)


def _setting_value(entry_key: str, value) -> str:
    if entry_key in settings.PERSONAL:
        return f"{len(value)} address(es)"
    if entry_key == "alarm_notify":
        changed = [t for t, ch in value.items()
                   if ch != settings.BY_KEY["alarm_notify"].default().get(t)]
        return f"{len(changed)} type(s) not as by default" if changed else "as by default"
    if isinstance(value, float):
        return f"{value:g}"
    return str(value)


def _print_settings(cfg, rows: dict) -> None:
    """Part of `--config` (v0.8.4): the settings changed from the page —
    each with its value, where it comes from, who changed it and when —
    and the keys config.yaml still has that nothing reads any more."""
    print("\nSettings (the Actions menu → Settings; kept in the database):")
    if cfg.demo:
        answer = _ask_service(cfg, "/api/settings")
        if answer is None:
            print("  demo mode: the settings live in the running demo's memory")
            return
        rows = {
            e["key"]: {"updated_at": e["updated_at"],
                       "updated_by": e["updated_by"]}
            for e in answer["settings"] if e["source"] == "database"
        }
    print(f"  {'setting':<42} {'value':<24} {'source':<9} changed")
    for s in settings.SETTINGS:
        row = rows.get(s.key)
        changed = ""
        if row:
            when = time.strftime("%Y-%m-%d %H:%M",
                                 time.localtime(row["updated_at"] or 0))
            changed = f"{when} by {row['updated_by'] or '(sign-in off)'}"
        print(f"  {s.key:<42} "
              f"{_setting_value(s.key, settings.current(cfg, s.key)):<24} "
              f"{'database' if row else 'default':<9} {changed}")
    unused = sorted({
        settings.setting_of(key) for key, _, source in cfg.report.values
        if source == "config.yaml" and key in settings.MOVED_PATHS
    })
    print("\nkeys in config.yaml that are Settings now (not read — remove them):")
    print("  " + (", ".join(unused) if unused else "none"))


def _print_journal(cfg) -> None:
    """Part of `--config` (v0.8.7): how long the journal is kept, and
    how big it is — read from the database file, read-only."""
    keep = cfg.journal_keep_days
    ping = cfg.journal_ping_keep_days
    print("\njournal:")
    print(f"  journal_keep_days      = {keep:g}"
          + ("  (kept for good)" if keep <= 0 else ""))
    print(f"  journal_ping_keep_days = {ping:g}"
          + ("  (as journal_keep_days)" if ping <= 0 else ""))
    try:
        conn = sqlite3.connect(f"file:{cfg.db_path}?mode=ro", uri=True)
        try:
            rows, oldest = conn.execute(
                "SELECT COUNT(*), MIN(ts) FROM journal"
            ).fetchone()
        finally:
            conn.close()
    except sqlite3.Error:
        print(f"  {cfg.db_path}: no journal to read")
        return
    when = (time.strftime("%Y-%m-%d %H:%M", time.localtime(oldest))
            if oldest else "—")
    print(f"  {rows} event(s), the oldest from {when}")
    print("  ^ cleaned at the start and once a day; the file is not "
          "vacuumed —\n    SQLite reuses the freed pages")


def _print_updates(cfg) -> None:
    """Part of `--config` (v0.9.0): configured & effective update check state."""
    enabled, reason = updates.effective_status(
        cfg.updates.enabled, demo=cfg.demo
    )
    why = {
        "demo": "demo mode",
        "config": "config.yaml",
        "do_not_track": "DO_NOT_TRACK=1",
        "env": "MOONLAN_UPDATE_CHECK=0",
    }.get(reason or "", reason or "")
    state = "enabled" if enabled else f"disabled ({why})"
    print("\nupdates:")
    print(f"  updates.enabled        = {str(cfg.updates.enabled).lower()}")
    print(f"  effective status       = {state}")


def _print_node_menu(cfg) -> None:
    """Part of `--config`: what the right-click menu can do here.

    Ping and traceroute run on this machine, so whether they exist is a
    fact about this machine, not about the config — and a menu item
    greyed out as "no traceroute on the server" should be explainable
    from here.
    """
    menu_cfg = cfg.context_menu
    found = probes.find_tools()
    trace = found["traceroute"]
    print("\nnode menu (context_menu):")
    print(
        "  ping:        "
        + (found["ping"] or "NOT FOUND — Ping is disabled in the menu")
    )
    print(
        "  traceroute:  "
        + (f"{trace[0]} at {trace[1]}" if trace else
           "NOT FOUND (neither traceroute nor tracepath) — Traceroute "
           "is disabled in the menu")
    )
    print(
        f"  at most {menu_cfg.max_targets} node(s) per action, "
        f"{menu_cfg.max_running} action(s) running at once"
    )
    print(f"  switch web interface: {menu_cfg.web_scheme}://"
          + "".join(f", {ip} {scheme}://"
                    for ip, scheme in sorted(cfg.switch_web_scheme.items())))
    print(f"  link schemes allowed: {', '.join(menu_cfg.allowed_schemes)}")
    if menu_cfg.links:
        print("  links of your own:")
        for link in menu_cfg.links:
            kinds = ", ".join(link.applies_to) or "every node"
            print(f"    {link.label}: {link.url}  ({kinds})")
    else:
        print("  links of your own: none")
    if cfg.report and cfg.report.menu_problems:
        print("  items left out of the menu:")
        for problem in cfg.report.menu_problems:
            print(f"    {problem}")


def _print_https(cfg) -> None:
    """Part of `--config`: how the map reaches people, the address keys
    are bound to, the certificate, and whether keys can work at all."""
    public, public_problems = https.parse_public_url(cfg.listen_public_url)
    trusted, proxy_problems = https.parse_trusted_proxies(
        cfg.listen_trusted_proxies
    )
    mode = https.transport_mode(cfg.listen_tls_cert, trusted, public)
    print("\nHTTPS and keys (listen.*):")
    print("  mode:            " + {
        "tls": "HTTPS served by MoonLan itself",
        "proxy": "HTTPS at a reverse proxy in front",
        "http": "plain HTTP — passwords and sessions cross the network in "
                "clear text",
    }[mode])
    if public is not None:
        print(f"  public address:  {public.origin}")
        print("  passkey RP ID:   " + (
            public.rp_id or "none — an IP address can carry no key"))
    else:
        print("  public address:  not set — signing in with a key is off")
    for problem in public_problems + proxy_problems:
        print(f"    ^ {problem} — ignored")
    if mode == "http" and public is not None and public.secure:
        print("    ^ https, but neither tls_cert nor trusted_proxies: every "
              "request arrives\n      as plain http, and passwords are "
              "refused on it")
    print("  trusted proxies: " + (
        ", ".join(trusted) if trusted
        else "none — X-Forwarded-For and X-Forwarded-Proto are ignored"))
    if cfg.listen_tls_cert or cfg.listen_tls_key:
        _print_certificate(cfg, public)
    print("  HSTS:            " + (
        f"max-age={cfg.listen_hsts_max_age}" if cfg.listen_hsts_max_age
        else "off"))
    if cfg.listen_http_redirect_port:
        print(f"  redirect port:   {cfg.listen_http_redirect_port} → "
              + (public.origin if public else "nowhere: no public_url"))
    version = passkeys.fido2_version()
    if version:
        try:
            crypto = importlib.metadata.version("cryptography")
        except importlib.metadata.PackageNotFoundError:
            crypto = "?"
        print(f"  fido2:           {version} (cryptography {crypto})")
    else:
        print("  fido2:           NOT INSTALLED — "
              f"{passkeys.FIDO2_MISSING}; see docs/OPERATIONS.md#installing")
    why = passkeys.unavailable(public)
    print("  keys:            " + ("on — bound to " + public.rp_id
                                   if why is None else f"off ({why})"))


def _print_certificate(cfg, public) -> None:
    cert, key = cfg.listen_tls_cert, cfg.listen_tls_key
    print(f"  certificate:     {cert}")
    try:
        https.check_tls_files(cert, key)
    except https.TlsProblem as problem:
        print(f"    ^ {problem} — MoonLan will not start")
        return
    info = https.read_certificate(cert)
    left = (info.not_after - time.time()) / 86400
    print(f"    subject:       {info.subject}")
    print("    names (SAN):   " + (", ".join(info.names) or "none"))
    until = time.strftime("%Y-%m-%d", time.localtime(info.not_after))
    if left < 0:
        print(f"    valid until:   {until} — ENDED {-left:.0f} day(s) ago")
    else:
        print(f"    valid until:   {until} — in {left:.0f} day(s)"
              + (" — replace it soon"
                 if left < security_audit.CERT_WARN_DAYS else ""))
    if public is not None:
        print("    names the host: " + (
            "yes" if https.covers(info.names, public.host)
            else f"NO — browsers will refuse it at {public.host}"))
    mode = https.key_mode_too_open(key)
    print(f"    key:           {key} — " + (
        f"mode {mode:o}: readable by others, chmod 600" if mode
        else "readable by its owner only"))


def _console_token(cfg) -> str:
    """The token the running service wrote next to its database for
    this tool (v0.7.4); "" when there is none or it cannot be read."""
    try:
        return Path(cfg.users_db_path() + ".console").read_text(
            encoding="ascii"
        ).strip()
    except OSError:
        return ""


def _print_sign_in(cfg) -> None:
    """Part of `--config`: is the map behind sign-in, and is anything
    about the accounts wrong. Read from the database, read-only."""
    path = cfg.users_db_path()
    print(f"\nsign-in (accounts in {path}):")
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        users = [dict(r) for r in conn.execute("SELECT * FROM users")]
        sessions = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
        try:
            keys = dict(conn.execute(
                "SELECT user_id, COUNT(*) FROM passkeys GROUP BY user_id"
            ).fetchall())
            # "without a password" that the key never confirmed (added
            # before v0.7.7) — see passkeys.unconfirmed
            unconfirmed = dict(conn.execute(
                "SELECT user_id, COUNT(*) FROM passkeys WHERE passwordless "
                "AND (discoverable IS NULL OR discoverable <> 1) "
                "GROUP BY user_id"
            ).fetchall())
        except sqlite3.Error:
            keys, unconfirmed = {}, {}  # no v0.7.6 here yet
        conn.close()
    except sqlite3.Error as exc:
        print(
            f"  no accounts table here ({exc}): the service has not run "
            "v0.7.4 or later on this database yet — sign-in is off"
        )
        return
    now = time.time()
    snapshot = security_audit.summarize_accounts(users, keys, unconfirmed, now)
    enabled = [u for u in users if not u["disabled"]]
    admins = [u for u in enabled if u["role"] == "admin"]
    if not snapshot.sign_in_on:
        print(
            "  state:       OFF — the map is open to everyone who can reach "
            "it.\n               Create the first administrator: "
            "python -m moonlan.users add <name> --role admin"
        )
    else:
        print(f"  state:       ON — {len(admins)} enabled administrator(s)")
    roles = Counter(u["role"] for u in enabled)
    disabled = len(users) - len(enabled)
    print(
        f"  accounts:    {roles['admin']} administrator(s), {roles['user']} "
        f"user(s), {roles['viewer']} viewer(s)"
        + (f"; {disabled} disabled" if disabled else "")
    )
    print("  keys:        " + (", ".join(
        f"{u['name']} {keys[u['id']]}" for u in users if keys.get(u["id"])
    ) or "none"))
    if unconfirmed:
        print(
            "    ^ not confirmed by the key: " + ", ".join(
                f"{u['name']} {unconfirmed[u['id']]}" for u in users
                if unconfirmed.get(u["id"])
            ) + "\n      marked \"without a password\" before v0.7.7, and "
            "the key never said it\n      keeps the sign-in: remove it and "
            "add it again (python -m moonlan.users\n      passkeys <name> "
            "shows which)"
        )
    bare = [u["name"] for u in admins
            if not u["totp_enabled"] and not keys.get(u["id"])]
    print(
        "  administrators without a second factor: "
        + (", ".join(bare) if bare else "none")
    )
    if bare:
        print(
            "    ^ there should be none. They can do nothing but bind one\n"
            "      (TOTP or a key) at their next sign-in; TOTP here, without\n"
            "      the secret crossing the network: "
            "python -m moonlan.users totp <name>"
        )
    locked = [u for u in users if u["locked_until"] > now]
    print("  locked now:  " + (", ".join(
        f"{u['name']} until "
        + time.strftime("%H:%M", time.localtime(u["locked_until"]))
        for u in locked) if locked else "none"))
    if locked:
        print("    ^ ten wrong passwords in a row; it ends by itself, or: "
              "python -m moonlan.users unlock <name>")
    print(f"  sessions:    {sessions} open; they end after "
          f"{cfg.auth.session_idle_hours:g} h without a request, "
          f"{cfg.auth.session_max_days:g} days at most")
    public, _ = https.parse_public_url(cfg.listen_public_url)
    trusted, _ = https.parse_trusted_proxies(cfg.listen_trusted_proxies)
    if https.transport_mode(cfg.listen_tls_cert, trusted, public) == "http":
        print(
            "  connection:  HTTP — passwords and session cookies cross the "
            "network\n               in clear text; docs/HTTPS.md tells how "
            "to serve HTTPS"
        )
    else:
        print("  connection:  HTTPS (above)")


def _ask_service(cfg, path: str) -> dict | None:
    """One GET against the running service, or None with a reason.

    Several reports need state that lives in the service process and
    nowhere else — which OIDs are on pause, how long each poll took.
    Guessing at it would be worse than saying it is not available.

    Once sign-in is on, the service answers this tool only with the
    token it wrote next to its database at startup: this tool writes
    nothing to the database and cannot sign itself in, and whoever can
    read that file can read the database anyway.

    When MoonLan serves TLS itself, the port speaks nothing else, so
    the request goes over https (v0.8.8) — and the token is sent only
    to the certificate in `listen.tls_cert`: see _open_https.
    """
    host = cfg.listen_host
    if host in ("0.0.0.0", "::", ""):
        host = "127.0.0.1"
    port = cfg.listen_port
    tls = bool(cfg.listen_tls_cert)
    shown = f"[{host}]" if ":" in host else host
    url = f"{'https' if tls else 'http'}://{shown}:{port}{path}"
    token = _console_token(cfg)
    headers = {"X-MoonLan-Console": token} if token else {}
    connection = None
    try:
        if tls:
            connection = _open_https(cfg, host, port)
            if connection is None:
                return None
        else:
            connection = http.client.HTTPConnection(host, port, timeout=5)
        connection.request("GET", path, headers=headers)
        response = connection.getresponse()
        body = response.read()
        if response.status in (401, 403):
            print(
                f"the service at {url} asks for sign-in and did not take "
                f"this tool's token ({cfg.users_db_path()}.console"
                + (": not readable here" if not token else "")
                + "). Run diag as the user MoonLan runs as, in its "
                "directory, after the service has started."
            )
            return None
        if response.status >= 400:
            print(
                f"could not ask the service at {url}: HTTP {response.status} "
                f"{response.reason}"
            )
            return None
        return json.loads(body.decode("utf-8"))
    except Exception as exc:
        print(f"could not ask the service at {url}: {exc}")
        return None
    finally:
        if connection is not None:
            connection.close()


def _configured_certificate(cfg) -> bytes | None:
    """The first certificate of `listen.tls_cert`, DER; None, said why."""
    path = cfg.listen_tls_cert
    try:
        text = Path(path).read_text(encoding="ascii", errors="replace")
    except OSError as exc:
        print(
            f"the certificate {path} (listen.tls_cert) cannot be read here "
            f"({exc.strerror or exc}). diag trusts the service only by that "
            "certificate: run it as the user MoonLan runs as, in its "
            "directory — the same user that can read the .console token."
        )
        return None
    begin, end = "-----BEGIN CERTIFICATE-----", "-----END CERTIFICATE-----"
    first = text.find(begin)
    last = text.find(end, first)
    if first < 0 or last < 0:
        print(f"{path} (listen.tls_cert) has no PEM certificate in it")
        return None
    return ssl.PEM_cert_to_DER_cert(text[first:last + len(end)] + "\n")


def _open_https(cfg, host: str, port: int):
    """A TLS connection to the service, made only to its own certificate.

    No CA could vouch for the address of a local service, and "do not
    check" would hand the console token to whatever answers on that
    port. So the handshake is not verified against any CA; instead the
    server's certificate is compared, before anything is sent, with
    the first certificate in `listen.tls_cert`. urllib cannot do that:
    it sends the request, token included, right after the handshake.
    """
    expected = _configured_certificate(cfg)
    if expected is None:
        return None
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    connection = http.client.HTTPSConnection(
        host, port, timeout=5, context=context
    )
    connection.connect()
    presented = connection.sock.getpeercert(binary_form=True)
    if presented != expected:
        connection.close()
        print(
            f"the certificate on {host}:{port} is not the one in "
            "listen.tls_cert — another process on that port, or MoonLan has "
            "not been restarted since the certificate was renewed"
        )
        return None
    return connection


def _print_poll_times(cfg) -> None:
    """Section of `--config`: what each poll actually costs.

    `host_budget_seconds` is guesswork until somebody measures the
    poll. This is the measurement, per switch, from the service that
    took it.
    """
    print("\nlast complete poll of each switch (from the running service):")
    data = _ask_service(cfg, "/api/polling")
    if data is None:
        print(
            "  the durations live in the service process. Start MoonLan, "
            "or point listen.host / listen.port at the instance you mean."
        )
        return
    rows = data.get("switches") or []
    if not rows:
        print("  no switches configured")
        return
    print(
        f"  {'switch':<18} {'budget':>8} {'took':>9} {'when':>18}  state"
    )
    for row in rows:
        when = (
            time.strftime("%Y-%m-%d %H:%M", time.localtime(row["polled_at"]))
            if row["polled_at"] else "never"
        )
        took = f"{row['poll_seconds']:.1f} s" if row["poll_seconds"] else "—"
        if row["over_budget_scans"]:
            state = f"{row['over_budget_scans']} scan(s) over budget"
        elif not row["reachable"]:
            state = "no answer"
        else:
            state = "ok"
        print(
            f"  {row['ip']:<18} {str(row['budget_seconds']) + ' s':>8} "
            f"{took:>9} {when:>18}  {state}"
        )
        for line in _poll_time_lines(row):
            print(f"      {line}")
    print(
        "  ^ set host_budget_seconds from the 'took' column, not by eye. "
        "A switch\n    listed as over budget has not been read in full "
        "since the time shown."
    )


def _walk_words(walk: dict) -> str:
    name = f" ({walk['name']})" if walk.get("name") else ""
    return f"{walk['oid']}{name}"


def _poll_time_lines(row: dict) -> list[str]:
    """Where the poll's time went (v0.8.8): the cut, the slowest walk."""
    lines = []
    cut = row.get("cut_at")
    if cut:
        if cut.get("in_walk"):
            resumes = (
                f", {cut['resumes']} resume(s)" if cut.get("resumes") else ""
            )
            lines.append(
                f"last cut: in the walk of {_walk_words(cut)} after "
                f"{cut['rows']} row(s) and {cut['seconds']:.1f} s{resumes}"
            )
        elif cut.get("oid"):
            lines.append(
                f"last cut: between walks; the last finished was "
                f"{_walk_words(cut)} ({cut['seconds']:.1f} s)"
            )
        else:
            lines.append("last cut: before its first walk")
    walks = row.get("slowest_walks") or []
    if walks:
        slowest = walks[0]
        lines.append(
            f"slowest walk: {_walk_words(slowest)} {slowest['seconds']:.1f} s, "
            f"{slowest['rows']} row(s)"
        )
    return lines


def run_layout_view(cfg) -> None:
    """Section 13: the saved map layout, and how far it has drifted.

    The layout lives in the database, but which nodes exist right now
    lives in the running service — so this asks it, the same way
    `--skipped` does.
    """
    _section("13. Saved map layout")
    data = _ask_service(cfg, "/api/layout")
    if data is None:
        print(
            "The saved layout is in the database, but which nodes are on "
            "the map right now is in the running service. Start MoonLan, "
            "or point listen.host / listen.port at the instance you mean."
        )
        return
    nodes = data.get("nodes") or {}
    missing = data.get("missing") or []
    pinned = [node for node, pos in nodes.items() if pos.get("pinned")]
    offsets = [node for node, pos in nodes.items() if pos.get("anchor")]
    loose = [
        node for node, pos in nodes.items()
        if not pos.get("pinned") and not pos.get("anchor")
    ]
    saved_at = data.get("saved_at") or 0
    print(
        f"saved positions: {len(nodes)}"
        + (
            f", last written {time.strftime('%Y-%m-%d %H:%M', time.localtime(saved_at))}"
            if saved_at else " (nothing saved yet)"
        )
    )
    print(f"pinned: {len(pinned)}")
    for node_id in sorted(pinned)[:20]:
        pos = nodes[node_id]
        print(f"  {node_id:<40} {pos['x']:>9.1f} {pos['y']:>9.1f}")
    if len(pinned) > 20:
        print(f"  … and {len(pinned) - 20} more")

    # The groups and switches around a pinned node, recorded when it
    # was placed: offsets, not positions, so they move with it
    by_anchor: dict[str, list[str]] = {}
    for node_id in offsets:
        by_anchor.setdefault(nodes[node_id]["anchor"], []).append(node_id)
    print(
        f"\nplaced relative to a pinned node: {len(offsets)} node(s) "
        f"around {len(by_anchor)} pinned node(s)"
    )
    for anchor in sorted(by_anchor)[:20]:
        around = sorted(by_anchor[anchor])
        print(
            f"  {anchor:<40} {len(around)}: "
            + ", ".join(around[:4]) + (" …" if len(around) > 4 else "")
        )

    # Only what a person placed is kept (v0.7.3). Every other node is
    # laid out again on every load, from the pinned ones outwards — that
    # is not a gap in the layout, it is how the layout works.
    print(
        f"\nlaid out again on every load, from the pinned nodes: "
        f"{len(missing)} node(s) on the map"
    )
    if loose:
        print(
            f"\nsaved positions nobody pinned: {len(loose)}\n"
            "  ^ written by a page still running a script older than\n"
            "    v0.7.3. The map ignores them, and the service removes them\n"
            "    at its next start; reload that page."
        )

    # The other direction: a saved position whose node is gone. Kept on
    # purpose — a device switched off for the night comes back to its
    # place — and cleaned up by age at the first scan after a restart.
    orphans = data.get("orphans") or []
    print(f"\nsaved positions with no node on the map: {len(orphans)}")
    for node_id in orphans[:20]:
        pos = nodes[node_id]
        when = time.strftime(
            "%Y-%m-%d %H:%M", time.localtime(pos.get("updated_at", 0))
        )
        print(f"  {node_id:<40} placed {when}")
    if len(orphans) > 20:
        print(f"  … and {len(orphans) - 20} more")
    if orphans:
        print(
            f"  ^ kept on purpose: a device switched off comes back to its\n"
            f"    place. Forgotten after layout_keep_days "
            f"({cfg.layout_keep_days:.0f}), at the first scan after a restart."
        )


def run_skipped_view(cfg) -> None:
    """Section 12: OIDs the service has stopped asking for.

    The pause is state of the running process — a CLI run builds its
    own collector and has seen nothing — so this asks the service over
    its own API rather than inventing an answer.
    """
    _section("12. OIDs currently not asked for")
    data = _ask_service(cfg, "/api/skipped-oids")
    if data is None:
        print(
            "This list lives in the running process. Start MoonLan, or "
            "point listen.host / listen.port at the instance you mean."
        )
        return
    print(
        f"rule: pause an OID after {data['strikes']} walk(s) with no rows "
        f"and a timeout, for {data['cooldown_scans']} scan(s)"
    )
    if not data.get("polled"):
        print("\nthe service has not polled anything yet")
        return
    paused = data.get("paused") or []
    if not paused:
        print("\nnothing is on pause: every OID is being asked for")
    else:
        print(f"\n{'switch':<18} {'OID':<34} {'strikes':>8} {'scans left':>11}")
        for entry in paused:
            print(
                f"{entry['host']:<18} {entry['oid']:<34} "
                f"{entry['strikes']:>8} {entry['cycles_left']:>11}"
            )
        print(
            "\nThese are not missing because the devices deny having them. "
            "They are missing because MoonLan stopped asking, and it will "
            "ask again when the count above runs out."
        )
    _print_walk_faults(data.get("walk_faults") or [])


def _print_walk_faults(faults: list[dict]) -> None:
    """Walks an agent breaks (v0.8.8) — apart from the pauses above.

    These are asked for every scan: the walk ends on the first answer
    that breaks the GETNEXT rules, so it costs one request. What is
    missing is the table itself, and the fault is the agent's.
    """
    print("\nWalks the agent breaks (asked for every scan, the table is left out)")
    if not faults:
        print("  none: every walk reads to its end or to a timeout")
        return
    for entry in faults:
        since = time.strftime("%Y-%m-%d %H:%M", time.localtime(entry["first_at"]))
        last = time.strftime("%Y-%m-%d %H:%M", time.localtime(entry["last_at"]))
        print(
            f"  {entry['host']:<18} {entry['oid']}  {entry['fault']}, "
            f"{entry['rows']} row(s) kept, since {since}, last {last}"
        )
        if entry.get("error"):
            print(f"      {entry['error']}")
    print(
        "  An agent bug (RFC 3416 §4.2.2: the answer to GETNEXT is always "
        "past the OID asked for, and never noSuchObject). Firmware, not "
        "MoonLan settings, fixes it."
    )


FDB_TABLES = ((OID_FDB_PORT, 6, "dot1dTpFdbPort"),
              (OID_Q_FDB_PORT, 7, "dot1qTpFdbPort"))


async def _fdb_rows(collector: SnmpCollector, host: str) -> list[dict]:
    """Every MAC-table row of a switch, raw OID and verdict included."""
    rows: list[dict] = []
    for oid, expected_len, table in FDB_TABLES:
        async for suffix, value in collector._walk(host, oid):
            mac, bridge_port, reason = parse_fdb_entry(
                suffix, value, expected_len
            )
            rows.append({
                "table": table,
                "oid": oid + "." + ".".join(str(part) for part in suffix),
                "suffix_len": len(suffix),
                "mac": mac,
                "bridge_port": bridge_port,
                "reason": reason,
            })
    return rows


async def _physical_ports(collector: SnmpCollector, host: str) -> set[int]:
    """ifIndexes of the physical ports (ifType), for the LAG inference."""
    physical: set[int] = set()
    async for suffix, value in collector._walk(host, OID_IF_TYPE):
        try:
            if int(value) in PHYSICAL_IF_TYPES and suffix[0] > 0:
                physical.add(suffix[0])
        except (TypeError, ValueError):
            continue
    return physical


def _reject_unknown_bridge_ports(
    rows: list[dict], port_to_ifindex: dict[int, int], physical: set[int]
) -> dict[int, list[int]]:
    """Marks the rows the service drops for their bridge-port (v0.8.6).

    The same rule as the collector: a bridge-port missing from
    dot1dBasePortIfIndex is a port only when it is an inferred
    aggregate. Returns the aggregates, synthetic bridge-port ->
    members.
    """
    synthetic = {
        row["bridge_port"] for row in rows
        if not row["reason"] and row["bridge_port"] != 0
        and row["bridge_port"] not in port_to_ifindex
    }
    groups = infer_lag_groups(physical, set(port_to_ifindex), synthetic)
    for row in rows:
        bridge_port = row["bridge_port"]
        if (row["reason"] or bridge_port == 0
                or bridge_port in port_to_ifindex or bridge_port in groups):
            continue
        row["reason"] = unknown_bridge_port_reason(bridge_port)
        row["unknown_bridge_port"] = True
    return groups


async def _port_maps(
    collector: SnmpCollector, host: str
) -> tuple[dict[int, int], dict[int, str], dict[int, int]]:
    """(bridge-port -> ifIndex, ifIndex -> name, ifIndex -> PVID)."""
    port_to_ifindex: dict[int, int] = {}
    async for suffix, value in collector._walk(host, OID_PORT_IFINDEX):
        port_to_ifindex[suffix[0]] = int(value)
    names, _speeds = await _port_labels(collector, host)
    pvid: dict[int, int] = {}
    async for suffix, value in collector._walk(host, OID_PVID):
        if_index = port_to_ifindex.get(suffix[0])
        if if_index is not None:
            pvid[if_index] = int(value)
    return port_to_ifindex, names, pvid


def _corruption_section(
    host: str, rows: list[dict], names: dict[int, str],
    port_to_ifindex: dict[int, int], cfg,
) -> None:
    """The distorted copies in this MAC table, grouped by port.

    The same rules as the service (v0.8.5): an address the database
    has not accepted, measured against the ones it has accepted on
    this switch — on any port, and for the grace window after they
    were last seen there.
    """
    print("\nsuspected corrupted MACs:")
    db_rows = {r["mac"]: r for r in _db_snapshot(cfg.db_path) or []}
    hosts: list[dict] = []
    for row in rows:
        if row["reason"]:
            continue
        if_index = port_to_ifindex.get(row["bridge_port"])
        port = names.get(if_index, str(row["bridge_port"]))
        hosts.append({"mac": row["mac"], "switch": host, "port": port})
    # what the database places on this switch, and nothing else: the
    # table also holds the rest of the network on its uplinks, and a
    # sample from there is not one the damaged frames came in with
    samples = samples_by_switch(
        [], db_rows, None, cfg.host_grace_hours * 3600, time.time()
    )
    suspects = find_suspects(
        hosts,
        candidates((h["mac"] for h in hosts), db_rows) if db_rows else set(),
        {host: samples.get(host, set())},
        cfg.thresholds.corruption_hamming_bits,
    )
    if not suspects:
        print("  none — every address here is either confirmed or far "
              "from any confirmed one")
        return
    for (_ip, port), found in sorted(suspects.items()):
        sample = sample_mac(found)
        print(f"  {port}: {len(found)} copies of {sample}")
        for s in found:
            record = db_rows.get(s["mac"], {})
            has_ip = record.get("ip") or "no IP"
            print(
                f"    {s['mac']}  {s['distance']} bit(s) from "
                f"{s['sample']}  {has_ip}"
            )
    print(
        f"  ^ addresses within {cfg.thresholds.corruption_hamming_bits} bits "
        f"of a real one on the same switch: the switch learned them from "
        f"damaged frames"
    )


async def run_fdb_dump(
    host: str, port_filter: str | None, community: str, timeout: int, cfg
) -> None:
    """Section 12: the raw MAC table with the verdict on every row.

    This is how a claim like "these 32 devices on port 1/3 are not
    real" gets settled: the raw OID and its suffix length are printed
    next to the address they would have produced.
    """
    _section(f"12. MAC table: {host}")
    collector = _make_collector(community, timeout)
    port_to_ifindex, names, _pvid = await _port_maps(collector, host)
    if not names:
        sys.exit(f"{host} does not respond to SNMP")
    rows = await _fdb_rows(collector, host)
    if not rows:
        print("the MAC table is empty")
        return
    groups = _reject_unknown_bridge_ports(
        rows, port_to_ifindex, await _physical_ports(collector, host)
    )
    sys_object_id = await collector._get(host, OID_SYS_OBJECT_ID)
    numbers = await _lag_numbers(
        collector, host, str(sys_object_id or ""),
        {bp: sorted(m) for bp, m in groups.items()},
    )

    accepted = rejected = local_admin = 0
    bad_suffix = unknown = 0
    shown = 0
    for row in rows:
        if_index = port_to_ifindex.get(row["bridge_port"])
        name = names.get(if_index, "")
        if row["bridge_port"] in groups:
            members = "+".join(
                names.get(m, str(m)) for m in sorted(groups[row["bridge_port"]])
            )
            name = f"LAG {members}"
        # what is shown: the switch's own number with the name (v0.8.15);
        # the filter still takes the name, as it did
        shown_name = lag_ids_mod.label(
            name, numbers.get(row["bridge_port"])
        ) if row["bridge_port"] in groups else name
        if row["reason"]:
            rejected += 1
            if row.get("unknown_bridge_port"):
                unknown += 1
            elif "suffix" in row["reason"]:
                bad_suffix += 1
        else:
            accepted += 1
            if is_random_mac(row["mac"]):
                local_admin += 1
        # A rejected row has no port to attribute it to, and those are
        # exactly what a "what is on this port?" question is about, so
        # the filter only applies to accepted rows.
        if port_filter and not row["reason"] and not (
            port_filter == name
            or (if_index is not None and port_filter == str(if_index))
            or port_filter == str(row["bridge_port"])
        ):
            continue
        shown += 1
        where = (
            f"bridge-port {row['bridge_port']}"
            + (f" -> ifIndex {if_index}" if if_index is not None else "")
            + (f" ({shown_name})" if shown_name else "")
        )
        verdict = f"REJECTED: {row['reason']}" if row["reason"] else "ok"
        if not row["reason"] and is_random_mac(row["mac"]):
            verdict += ", locally administered"
        print(
            f"  {row['table']:<14} len {row['suffix_len']}  "
            f"{row['mac'] or '—':<18} {where:<40} {verdict}"
        )
        print(f"      OID {row['oid']}")
    if port_filter and not shown:
        print(f"  no MAC-table row points at port {port_filter}")
    elif port_filter:
        print(f"\n(rejected rows are listed whatever port is asked for: "
              f"they carry no usable port)")

    print(
        f"\nsummary: {len(rows)} rows, accepted {accepted}, "
        f"rejected {rejected} (bad suffix: {bad_suffix}, "
        f"bad MAC: {rejected - bad_suffix - unknown}, "
        f"unknown bridge-port: {unknown})"
    )
    print(f"locally administered (randomized) MACs among accepted: {local_admin}")
    _corruption_section(host, rows, names, port_to_ifindex, cfg)


def _is_mac(text: str) -> bool:
    parts = text.lower().split(":")
    return len(parts) == 6 and all(
        len(p) == 2 and all(c in "0123456789abcdef" for c in p) for p in parts
    )


async def run_host_diag(
    target: str, community: str, timeout: int, cfg
) -> None:
    """Section 13: everything known about one device, and why it is
    considered offline."""
    _section(f"13. Device: {target}")
    target = target.strip().lower()
    mac = target if _is_mac(target) else ""
    ip = "" if mac else target

    rows = _db_snapshot(cfg.db_path) or []
    record = next(
        (r for r in rows if (mac and r["mac"] == mac) or (ip and r["ip"] == ip)),
        None,
    )
    print("database record:")
    if record is None:
        print("  none — MoonLan has never stored this device")
    else:
        mac = mac or record["mac"]
        ip = ip or record["ip"]
        for key in sorted(record):
            value = record[key]
            if key in ("first_seen", "last_seen", "last_ping_ok",
                       "last_arp", "ip_confirmed"):
                value = (
                    time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(value))
                    if value else "never"
                )
            print(f"  {key:<13} {value}")
    if not mac and not ip:
        sys.exit("give an IP address or a MAC address")
    if mac:
        print(f"\nmaker: {_maker_line(oui.Registry.load(cfg.oui_folder()), mac)}")

    collector = _make_collector(community, timeout)

    # a router's own MAC first (v0.8.11): it settles the case at once
    identities = [
        await collector.collect_router_identity(router)
        for router in cfg.routers
    ]
    vouched = set(router_own_macs(identities))
    line = router_interface_line(identities, mac)
    if line:
        print(f"\n{line}")

    # Which MACs identify a switch: a port carrying one is a trunk, and
    # a device seen only on trunks is behind equipment nobody polls
    switch_macs: set[str] = set()
    per_switch_name: dict[str, str] = {}
    per_switch_own: dict[str, set[str]] = {}
    mac_to_switches: dict[str, set[str]] = {}
    for switch in cfg.switches:
        name, macs = await _own_macs_light(collector, switch)
        per_switch_name[switch] = name or switch
        per_switch_own[switch] = set(macs)
        switch_macs |= macs
        for m in macs:
            mac_to_switches.setdefault(m, set()).add(switch)

    print("\nMAC tables of the switches:")
    seen_on: list[str] = []
    seen_switches: set[str] = set()
    reachable_switches: set[str] = set()
    peers_on_bport: dict[tuple[str, int], set[str]] = {}
    saw_mac_on: list[tuple[str, int]] = []
    trunk_only = True
    for switch in cfg.switches:
        if not mac:
            print(f"  {switch}: no MAC known, nothing to look for")
            continue
        port_to_ifindex, names, pvid = await _port_maps(collector, switch)
        if not names:
            print(f"  {switch}: does not respond to SNMP")
            continue
        reachable_switches.add(switch)
        rows_here = await _fdb_rows(collector, switch)
        trunks = {
            r["bridge_port"] for r in rows_here
            if not r["reason"] and r["mac"] in switch_macs
        }
        for r in rows_here:
            if r["reason"]:
                continue
            for peer in mac_to_switches.get(r["mac"], ()):
                if peer != switch:
                    peers_on_bport.setdefault(
                        (switch, r["bridge_port"]), set()
                    ).add(peer)
        found = [r for r in rows_here if r["mac"] == mac]
        if not found:
            print(f"  {switch}: not in the MAC table")
            continue
        lag_names: dict[int, str] = {}
        if any(
            r["bridge_port"] != 0 and r["bridge_port"] not in port_to_ifindex
            for r in found
        ):
            physical = await _physical_ports(collector, switch)
            groups = _reject_unknown_bridge_ports(
                rows_here, port_to_ifindex, physical
            )
            lag_names = {
                bp: "LAG " + "+".join(
                    names.get(m, str(m)) for m in sorted(members)
                )
                for bp, members in groups.items()
            }
        for row in found:
            if_index = port_to_ifindex.get(row["bridge_port"])
            if if_index is not None:
                name = names.get(if_index, str(if_index))
            else:
                name = lag_names.get(
                    row["bridge_port"], f"bridge-port {row['bridge_port']}"
                )
            state = f"REJECTED ({row['reason']})" if row["reason"] else "accepted"
            trunk = row["bridge_port"] in trunks
            if not row["reason"]:
                seen_switches.add(switch)
                saw_mac_on.append((switch, row["bridge_port"]))
                seen_on.append(
                    f"{switch} port {name}" + (" (a trunk)" if trunk else "")
                )
                trunk_only = trunk_only and trunk
            print(
                f"  {switch}: port {name}, VLAN "
                f"{pvid.get(if_index, '—')}, {state}"
                + (", trunk port — another switch is behind it" if trunk else "")
            )
            print(f"      OID {row['oid']}")

    line = copy_line(
        mac, {r["mac"]: r for r in rows}, sorted(seen_switches), vouched,
        cfg.host_grace_hours * 3600, time.time(),
        cfg.thresholds.corruption_hamming_bits,
    ) if mac else ""
    if line:
        print(f"\n{line}")

    print("\nARP tables of the routers:")
    arp_says_ip = ""
    arp_says_mac = ""
    for router in cfg.routers:
        table = await collector.collect_arp(router)
        if not table:
            print(f"  {router}: no answer or empty ARP table")
            continue
        by_ip = {value: key for key, value in table.items()}
        mine = table.get(mac, "")
        holder = by_ip.get(ip, "")
        print(
            f"  {router}: this MAC -> {mine or 'not listed'}; "
            f"this IP -> {holder or 'not listed'}"
        )
        arp_says_ip = arp_says_ip or mine
        arp_says_mac = arp_says_mac or holder
    if not cfg.routers:
        print("  no routers configured — MoonLan cannot confirm IP ownership")

    replied = None
    if ip:
        print(f"\nping {ip}:")
        replied = await pinger.ping(ip)
        print("  replies" if replied else "  no reply")

    auxiliary_owner = auxiliary_switch_match(
        mac=mac,
        record=record,
        switch_macs=switch_macs,
        vouched=vouched,
        arp_says_ip=arp_says_ip,
        per_switch_own=per_switch_own,
        per_switch_name=per_switch_name,
        reachable_switches=reachable_switches,
        seen_switches=seen_switches,
        saw_mac_on=saw_mac_on,
        peers_on_bport=peers_on_bport,
    ) if mac else None
    if auxiliary_owner:
        owner_ip, owner_name, offset, block_len = auxiliary_owner
        label = f"{owner_ip} ({owner_name})" if owner_name != owner_ip else owner_ip
        print(
            f"\nauxiliary MAC of switch {label} "
            f"(+{offset} above a contiguous own_macs block of {block_len})"
        )

    print("\nsummary:")
    print("  " + _host_summary(
        record, mac, ip, seen_on, arp_says_mac, replied,
        trunk_only and bool(seen_on),
        auxiliary_owner=auxiliary_owner,
    ))


def auxiliary_switch_match(
    mac: str,
    record: dict | None,
    switch_macs: set[str],
    vouched: set[str],
    arp_says_ip: str,
    per_switch_own: dict[str, set[str]],
    per_switch_name: dict[str, str],
    reachable_switches: set[str],
    seen_switches: set[str],
    saw_mac_on: list[tuple[str, int]],
    peers_on_bport: dict[tuple[str, int], set[str]],
) -> tuple[str, str, int, int] | None:
    """Return ``(owner_ip, owner_name, offset, block_len)`` if ``mac`` looks
    like an auxiliary/LAG MAC of a single reachable switch, else None."""
    if not mac or not saw_mac_on:
        return None
    if mac in switch_macs or mac in vouched:
        return None
    if arp_says_ip or (record and record.get("ip")):
        return None
    blocks_by_switch = {
        sw_ip: blocks
        for sw_ip, own in per_switch_own.items()
        if sw_ip in reachable_switches and (blocks := switch_mac_blocks(own))
    }
    valid = [
        (sw_ip, per_switch_name.get(sw_ip, sw_ip), offset, block_len)
        for sw_ip, offset, block_len in match_auxiliary_switch_mac(mac, blocks_by_switch)
        if sw_ip not in seen_switches
        and all(
            x_ip != sw_ip and sw_ip in peers_on_bport.get((x_ip, bp), ())
            for x_ip, bp in saw_mac_on
        )
    ]
    return valid[0] if len(valid) == 1 else None


def router_interface_line(identities: list[RouterIdentity], mac: str) -> str:
    """"an interface of router 10.1.0.1 (bond1)" when a router of
    `routers:` reports the MAC as its own; "" otherwise (v0.8.11)."""
    owner = router_own_macs(identities).get(mac) if mac else None
    if owner is None:
        return ""
    return f"an interface of router {owner.address} ({owner.name(mac)})"


def _bits(n: int) -> str:
    return f"{n} bit" if n == 1 else f"{n} bits"


def copy_line(
    mac: str, db_rows: dict[str, dict], switches: list[str],
    vouched: set[str], grace_seconds: float, now: float, max_bits: int,
) -> str:
    """What the damaged-copy rules make of the MAC, in one line (v0.8.11).

    "held back as a possible damaged copy of <sample> (N bits)": the
    service keeps it unconfirmed and off the map, by the same rules —
    an address the database has not accepted, without an IP and not a
    router's own, within max_bits of an accepted one on a switch whose
    table has it. A record already marked says so instead. "" — none
    of it.
    """
    record = db_rows.get(mac) or {}
    if record.get("corrupt_of") and mac not in vouched:
        sample = record["corrupt_of"]
        return (
            f"marked as a damaged copy of {sample} "
            f"({_bits(hamming_distance(mac, sample))}): off the map, and "
            f"deleted at the next daily cleanup"
        )
    if not db_rows or not switches or max_bits <= 0:
        return ""
    if mac not in candidates([mac], db_rows, vouched):
        return ""
    samples = samples_by_switch([], db_rows, vouched, grace_seconds, now)
    found = find_suspects(
        [{"mac": mac, "switch": switch, "port": ""} for switch in switches],
        {mac}, samples, max_bits,
    )
    if not found:
        return ""
    nearest = min(
        (s for suspects in found.values() for s in suspects),
        key=lambda s: (s["distance"], s["sample"]),
    )
    return (
        f"held back as a possible damaged copy of {nearest['sample']} "
        f"({_bits(nearest['distance'])})"
    )


def _host_summary(
    record, mac: str, ip: str, seen_on: list[str],
    arp_holder: str, replied: bool | None, trunk_only: bool = False,
    auxiliary_owner: tuple[str, str, int, int] | None = None,
) -> str:
    """One sentence on why the device looks the way it looks."""
    if auxiliary_owner is not None:
        owner_ip, owner_name, offset, block_len = auxiliary_owner
        label = f"{owner_ip} ({owner_name})" if owner_name != owner_ip else owner_ip
        where = ", ".join(seen_on)
        return (
            f"this looks like an auxiliary/LAG MAC of switch {label} "
            f"(+{offset} above its contiguous own_macs block of {block_len}), "
            f"seen only on trunks leading to it ({where}), absent from its "
            f"own FDB and without ARP/IP — MoonLan treats it as part of that "
            f"switch and hides it from the map"
        )
    if seen_on:
        where = ", ".join(seen_on)
        if not trunk_only:
            return f"the MAC is in the table of {where} — the device is present"
        placed = (
            f"MoonLan draws it on {record['switch_ip']} {record['port']}"
            if record and record["switch_ip"] else "MoonLan has not placed it yet"
        )
        return (
            f"the MAC is visible ONLY on trunk ports ({where}), so the device "
            f"hangs off a switch MoonLan does not poll; its location is "
            f"approximate — {placed}"
        )
    if record is None:
        return "nothing is known about this device"
    parts = ["no switch reports this MAC, so the device counts as offline"]
    if record["last_seen"]:
        hours = (time.time() - record["last_seen"]) / 3600
        parts.append(f"it was last seen on a port {hours:.1f} h ago")
    if ip and replied:
        if arp_holder and arp_holder != mac:
            parts.append(
                f"the address answers but ARP now maps it to {arp_holder} — "
                "another device took it over"
            )
        else:
            parts.append(
                "the address still answers: the device may have changed its "
                "MAC or moved behind equipment MoonLan does not poll"
            )
    elif ip:
        parts.append("the address does not answer either")
    return "; ".join(parts) + "."


WATCH_INTERVAL = 60  # seconds between --watch measurements


async def _port_labels(
    collector: SnmpCollector, host: str
) -> tuple[dict[int, str], dict[int, int]]:
    """ifIndex -> port name and link speed, without a full poll."""
    names: dict[int, str] = {}
    speeds: dict[int, int] = {}
    async for suffix, value in collector._walk(host, OID_IF_DESCR):
        names[suffix[0]] = str(value)
    async for suffix, value in collector._walk(host, OID_IF_NAME):
        name = str(value).strip()
        if name:
            names[suffix[0]] = name
    async for suffix, value in collector._walk(host, OID_IF_HIGH_SPEED):
        speeds[suffix[0]] = int(value)
    return names, speeds


def _select_ports(
    samples: dict[int, Sample],
    names: dict[int, str],
    iface: str | None,
    oper: dict[int, bool] | None = None,
) -> tuple[list[int], list[int]]:
    """(ports to print, the noisy ones among them).

    With --iface, exactly that port. Without it, every port that is up,
    busiest first — and separately the ones with a non-zero error or
    discard counter.

    Until v0.6.4 the noisy ports were ALL this returned, and an empty
    list ended the command. The one switch whose counters are
    suspiciously empty was therefore the one switch the command would
    say nothing about.
    """
    if iface:
        if iface.isdigit() and int(iface) in samples:
            return [int(iface)], []
        wanted = iface.lower()
        chosen = [
            i for i in samples if names.get(i, str(i)).lower() == wanted
        ]
        return chosen, []

    def total(if_index: int, attrs: tuple[str, ...]) -> int:
        s = samples[if_index]
        return sum(getattr(s, a) or 0 for a in attrs)

    noisy = [
        i for i in samples
        if total(i, ("in_errors", "out_errors", "in_discards", "out_discards"))
    ]
    noisy.sort(
        key=lambda i: total(
            i, ("in_errors", "out_errors", "in_discards", "out_discards")
        ),
        reverse=True,
    )
    oper = oper or {}
    shown = [i for i in samples if oper.get(i)] or list(samples)
    shown.sort(key=lambda i: total(i, ("in_octets", "out_octets")), reverse=True)
    return shown, noisy


def _num(value) -> str:
    """A counter, or "no answer" — which is not the same as zero."""
    return "n/a" if value is None else str(value)


def _rate(value: float | None, digits: int = 2) -> str:
    return "n/a" if value is None else f"{value:.{digits}f}"


def _print_columns(columns: dict[str, counters.ColumnStatus]) -> None:
    """Which counter columns the agent answered for, and with what.

    This is the line that separates "no errors" from "we never got an
    answer" — the distinction core-sw turned on.
    """
    print("counter columns:")
    for name in sorted(columns):
        status = columns[name]
        print(f"  {name:<14} {status.oid:<28} {status.verdict()}")


def _print_raw(
    if_index: int,
    s: Sample,
    names: dict[int, str],
    speeds: dict[int, int],
    oper: dict[int, bool],
) -> None:
    name = names.get(if_index, str(if_index))
    status = "up" if oper.get(if_index) else "down"
    print(
        f"  {name:<16} {status:<5} {speeds.get(if_index, 0):>6} Mbit/s  "
        f"errors in/out {_num(s.in_errors)}/{_num(s.out_errors)}  "
        f"discards in/out {_num(s.in_discards)}/{_num(s.out_discards)}"
    )
    print(
        f"  {'':<16} octets in/out {_num(s.in_octets)}/{_num(s.out_octets)}  "
        f"unicast packets in/out {_num(s.in_pkts)}/{_num(s.out_pkts)}"
    )


async def run_port_counters(
    host: str, iface: str | None, watch: int, community: str, timeout: int
) -> None:
    """Section 10: raw port counters and, with --watch, the deltas and
    rates the alarm engine computes from them.

    Every requested measurement is taken whatever the counters hold:
    the measurements are the point of the command, and a switch with
    nothing in its error columns is exactly the one worth measuring.
    """
    _section(f"10. Port counters: {host}")
    collector = _make_collector(community, timeout)
    names, speeds = await _port_labels(collector, host)
    if not names:
        sys.exit(f"{host} does not respond to SNMP")
    store = CounterStore()

    for measurement in range(max(1, watch)):
        if measurement:
            print(f"\n… waiting {WATCH_INTERVAL} s")
            await asyncio.sleep(WATCH_INTERVAL)
        samples, oper, columns = await counters.collect_samples(
            collector, host, set(names)
        )
        rates = store.update(host, samples, speeds)
        if not measurement:
            _print_columns(columns)
        ports, noisy = _select_ports(samples, names, iface, oper)
        if not ports:
            print(f"  {iface}: no such port" if iface else "  no ports answered")
            return
        print(f"\nraw counters ({time.strftime('%H:%M:%S')}):")
        for if_index in ports:
            _print_raw(if_index, samples[if_index], names, speeds, oper)
        if not iface:
            print(
                "ports with a non-zero error or discard counter: "
                + (", ".join(names.get(i, str(i)) for i in noisy) or "none")
            )
        if not rates:
            continue  # first measurement is the baseline
        print("rates since the previous measurement:")
        for if_index in ports:
            r = rates.get(if_index)
            if r is None:
                continue
            share = (
                f", {r.error_ratio * 100:.4f}% of frames"
                if r.error_ratio is not None else ""
            )
            print(
                f"  {names.get(if_index, str(if_index)):<16} "
                f"in {_rate(r.in_mbps)} Mbit/s, out {_rate(r.out_mbps)} "
                f"Mbit/s, errors {_rate(r.errors_per_min, 1)}/min "
                f"(in {_rate(r.in_errors_per_min, 1)}, "
                f"out {_rate(r.out_errors_per_min, 1)}"
                f"{share}), discards {_rate(r.discards_per_min, 0)}/min "
                f"(in {_rate(r.in_discards_per_min, 0)}, "
                f"out {_rate(r.out_discards_per_min, 0)})"
            )
        if any(not st.complete for st in columns.values()):
            print(
                "  ^ n/a means the agent returned nothing for that port, "
                "which is not the same as zero — see the column report "
                "above for which columns were short"
            )


async def run_stp_view(community: str, timeout: int, cfg) -> None:
    """Section 14: the raw dot1dStp* values next to the verdict.

    The point is that the verdict can be checked. A switch with STP
    disabled reports priority 0, cost 0 and itself as root; printing
    those numbers together with the reason they are being ignored is
    the difference between a diagnosis and a guess.
    """
    _section("14. Spanning tree (BRIDGE-MIB dot1dStp*)")
    if not cfg.switches:
        sys.exit("no switches in config.yaml")
    collector = _make_collector(community, timeout)
    collected = list(
        await asyncio.gather(*(collector.collect(ip) for ip in cfg.switches))
    )
    reachable = [sw for sw in collected if sw.reachable]
    for sw in collected:
        if not sw.reachable:
            print(f"{sw.ip}: does not respond to SNMP — excluded")
    if not reachable:
        sys.exit("no reachable switches")

    per_switch = {sw.ip: sw.stp for sw in reachable if sw.stp is not None}
    stp.judge_network(per_switch)
    verdict = stp.network_verdict(per_switch)
    if verdict["verdict"] == "not_operating":
        headline = (
            "STP is not running anywhere: not one switch passes the "
            "'the tree actually converged' test"
        )
    elif verdict["verdict"] == "single":
        root = next(iter(verdict["roots"]))
        headline = f"one spanning tree, root {root}"
    else:
        headline = f"the tree is fragmented: {len(verdict['roots'])} roots"
    print(f"verdict: {headline}\n")

    for sw in reachable:
        data = sw.stp
        name = f"{sw.sys_name} ({sw.ip})" if sw.sys_name else sw.ip
        print(f"--- {name} ---")
        if data is None or not data.supported:
            print("  dot1dStp* is not answered at all\n")
            continue
        enabled = sum(1 for p in data.ports.values() if p.enabled)
        active = sum(
            1 for p in data.ports.values() if p.state != stp.STATE_DISABLED
        )
        print(f"  dot1dStpProtocolSpecification  {data.protocol_spec} "
              f"({data.protocol_name})")
        # Read by a person, this number invites the wrong conclusion:
        # RouterOS answers 3 (ieee8021d) with RSTP running, and so do
        # others. MoonLan takes the version from dot1dStpVersion below
        # and never from this object.
        print("      (always 3 on some agents, RSTP or not — the version "
              "comes from dot1dStpVersion)")
        if data.version is not None:
            print(f"  dot1dStpVersion               {data.version} "
                  f"({data.version_name})")
        print(f"  dot1dStpPriority              {data.priority}")
        root_note = (
            "   (the agent puts the priority in the low byte; corrected)"
            if data.root_nonstandard else ""
        )
        print(f"  dot1dStpDesignatedRoot        "
              f"{data.designated_root or '—'}{root_note}")
        print(f"  dot1dStpRootCost              {data.root_cost}")
        print(f"  dot1dStpRootPort              {data.root_port}")
        print(f"  dot1dStpTopChanges            {data.top_changes}")
        print(f"  dot1dStpTimeSinceTopologyChange {data.time_since_change} "
              f"ticks ({data.time_since_change / 100:.0f} s)")
        print(f"  sysUpTime                     {data.sys_uptime} ticks "
              f"({data.sys_uptime / 100:.0f} s)")
        print(f"  ports with dot1dStpPortEnable = enabled: {enabled} "
              f"of {len(data.ports)}")
        print(f"  ports not in state disabled(1):          {active}")
        if data.operating:
            role = "ROOT BRIDGE" if data.is_root(sw.own_macs) else "in the tree"
            print(f"  verdict: operating — {role}")
            # which of the three tests decided it: a verdict whose
            # basis is invisible is a verdict nobody can check
            print(f"           basis: {data.reason}")
        else:
            print(f"  verdict: NOT operating — {data.reason}")
            print("           root, cost and root port above are ignored")
        if data.ports:
            print("  ports:")
            for bridge_port in sorted(data.ports):
                port = data.ports[bridge_port]
                edge = ""
                if port.oper_edge is not None:
                    edge = f"  edge {'yes' if port.oper_edge else 'no'}"
                print(
                    f"    bridge-port {bridge_port:>4} "
                    f"{port.name or '(unmapped)':<16} "
                    f"{port.state_name:<11} "
                    f"{'enabled' if port.enabled else 'disabled':<9} "
                    f"cost {port.path_cost:<7} "
                    f"designated bridge {port.designated_bridge or '—'}{edge}"
                )
        print()

    if verdict["verdict"] == "fragmented":
        print("roots and who follows them:")
        for root, ips in sorted(verdict["roots"].items()):
            print(f"  {root}: {', '.join(ips)}")


async def run_loop_view(community: str, timeout: int, cfg) -> None:
    """Section 16: loop detection as the vendors' MIBs report it.

    Printed raw on purpose. Only the "no loop" value of these agents
    has ever been observed, so the rule downstream is "normal is known,
    everything else is a loop" — and a rule like that is only as
    trustworthy as the values it is applied to. Every number here can
    be compared against the switch's own web interface.

    The last section is the useful one for a network with new
    hardware in it: the switches no profile covers, with the
    sysObjectID to key a new profile by.
    """
    _section("16. Loop detection (vendor private MIBs)")
    if not cfg.switches:
        sys.exit("no switches in config.yaml")
    extra, problems = loopdetect.parse_profiles(cfg.loop_detection.profiles)
    for problem in problems:
        print(f"config.yaml loop_detection.profiles: {problem}")
    profiles = loopdetect.merge_profiles(loopdetect.BUILTIN_PROFILES, extra)
    print("profiles: " + ", ".join(p.name for p in profiles))
    if not cfg.loop_detection.enabled:
        print("loop_detection.enabled is false — the service does not poll this")
    print()

    collector = _make_collector(community, timeout)
    collected = list(
        await asyncio.gather(*(collector.collect(ip) for ip in cfg.switches))
    )
    unprofiled: list[SwitchData] = []
    looping: list[tuple[SwitchData, object]] = []
    for sw in collected:
        name = f"{sw.sys_name} ({sw.ip})" if sw.sys_name else sw.ip
        print(f"--- {name} ---")
        if not sw.reachable:
            print("  does not respond to SNMP — excluded\n")
            continue
        print(f"  sysObjectID                 {sw.sys_object_id or '—'}")
        data = await loopdetect.collect_loop_detection(
            collector, sw.ip, sw.ports, profiles,
            sys_object_id=sw.sys_object_id,
        )
        if not data.supported:
            print("  no profile answers: this model does not report loop")
            print("  detection over SNMP, so nothing is claimed about it —")
            print("  neither that there is a loop nor that there is not\n")
            unprofiled.append(sw)
            continue
        print(f"  profile                     {data.profile} "
              f"(matched by {data.matched_by})")
        print(f"  branch root                 {data.root}")
        # three-valued, and it stays that way: a scalar that did not
        # come back is not a switch with its loop protection off
        global_state = (
            "enabled" if data.enabled is True
            else "DISABLED" if data.enabled is False
            else "UNKNOWN — the global scalar did not come back"
        )
        print(f"  global state                {global_state}")
        print(f"  mode                        {_num(data.mode)}")
        print(f"  detection interval          {_num(data.interval)} s")
        print(f"  recovery time               {_num(data.recover_time)} s")
        print(f"  table rows                  {data.rows}")
        if data.unmapped:
            print(f"  rows with no interface      "
                  f"{', '.join(str(i) for i in data.unmapped)} — not used")
        if data.index_mismatch:
            print("  WARNING: the vendor table and the interface table "
                  "disagree on the port count")
        if data.truncated:
            print(f"  WARNING: the status column stopped answering "
                  f"({data.error})")
        if data.ports:
            print("  ports:")
            for if_index in sorted(data.ports):
                state = data.ports[if_index]
                port = sw.ports.get(if_index)
                verdict = (
                    "LOOP" if state.looped
                    else "unknown" if state.looped is None else "ok"
                )
                if state.lbd_enabled is False:
                    verdict = "not watched"
                # the per-port flag is three-valued too: a port the
                # column had no row for is "?", not "off"
                lbd = (
                    "on " if state.lbd_enabled is True
                    else "off" if state.lbd_enabled is False else "?  "
                )
                print(
                    f"    {(port.name if port else str(if_index)):<12} "
                    f"index {state.port:>4}  "
                    f"LBD {lbd}  "
                    f"status {state.status_raw or '—':<8} {verdict}"
                )
        if data.looped_ports():
            looping.append((sw, data))
        print()

    if looping:
        print("VERDICT: a loop is reported right now")
        for sw, data in looping:
            for state in data.looped_ports():
                port = sw.ports.get(state.if_index)
                print(
                    f"  {sw.sys_name or sw.ip} "
                    f"{port.name if port else state.if_index}: raw status "
                    f"{state.status_raw}"
                )
    else:
        print("VERDICT: no switch with a profile reports a loop")
    if unprofiled:
        print(
            "\nSwitches with no loop-detection profile — each line is "
            "what a\nnew profile in config.yaml needs to be keyed by:"
        )
        for sw in unprofiled:
            print(
                f"  {sw.ip:<15} {sw.sys_name or '—':<28} "
                f"sysObjectID {sw.sys_object_id or 'not answered'}"
            )
        print(
            "\nWalk the branch under that enterprise number to find the\n"
            "objects, e.g.  python -m moonlan.diag --walk "
            f"{unprofiled[0].ip} 1.3.6.1.4.1.<enterprise>"
        )


WALK_DEFAULT_LIMIT = 500


async def run_walk(
    host: str, oid: str, limit: int, community: str, timeout: int
) -> None:
    """Section 15: a raw walk of any subtree.

    Private MIBs are where Loopback Detection lives (D-Link
    1.3.6.1.4.1.171, HPE 1.3.6.1.4.1.11), and there is no way to write
    a feature against one without first seeing what the agent actually
    returns. Strings are printed both as text and as hex, because half
    of what comes back from these branches is neither.
    """
    _section(f"15. Walk {oid} on {host}")
    collector = _make_collector(community, timeout)
    count = 0
    async for suffix, value in collector._walk(host, oid):
        count += 1
        if count > limit:
            print(f"  … stopped at {limit} rows (--limit raises the ceiling)")
            return
        full = oid + ("." + ".".join(str(part) for part in suffix) if suffix else "")
        kind = type(value).__name__
        text = str(value)
        print(f"  {full}  ({kind}) = {text}")
        # Hex only for something that really is a string of octets. A
        # number has no hex form worth printing, and asking for one used
        # to allocate a buffer as long as the number itself.
        if is_octets(value):
            raw = as_octets(value)
            if raw and (raw != text.encode("utf-8", "replace")
                        or not text.isprintable()):
                print(f"      hex: {raw.hex(' ')}")
    status = collector.last_walk_status(host, oid)
    if status.out_of_order:
        # the agent's order, not a loop (v0.8.8): read to its end
        print(
            f"  the agent returned this table out of order "
            f"({status.out_of_order} step(s) back); MoonLan reads it to its end"
        )
    if status.fault:
        # The agent did answer — it answered wrong. diagnose_silence
        # would call it a community or reachability problem, which is
        # the one thing it is not (v0.8.8).
        print(
            f"  stopped after {count} row(s): {status.error}. An agent bug "
            "(RFC 3416 §4.2.2); the service leaves this table out and "
            "goes on with the rest of the poll"
        )
        return
    if count == 0:
        # "The subtree is empty, or the agent does not implement it"
        # was the old answer, and on a switch whose community string
        # had been changed back to `public` both halves of it were
        # wrong — and pointed away from the cause. Ask before deciding.
        _verdict, why = await diagnose_silence(collector, host, oid)
        print(f"  nothing came back: {why}")
    else:
        print(f"\n{min(count, limit)} row(s)")


def _cli_target_ip(args) -> str | None:
    """Target host IP for single-device diag modes, or None for multi-host modes."""
    for flag in (
        "topology", "hosts", "stp", "loop", "host",
        "config", "oui", "skipped", "layout",
    ):
        if getattr(args, flag, None):
            return None
    for attr in ("ip", "port", "fdb"):
        val = getattr(args, attr, None)
        if val:
            return str(val)
    walk = getattr(args, "walk", None)
    if isinstance(walk, (list, tuple)) and walk and walk[0]:
        return str(walk[0])
    return None


def configure_snmp_options(cfg, args) -> tuple[str, int]:
    """Apply CLI SNMP flags to module-level _SNMP state; return (community, timeout)."""
    arg_community = getattr(args, "community", None)
    arg_timeout = getattr(args, "timeout", None)
    arg_version = getattr(args, "snmp_version", None)
    v3_flags = {
        "username": getattr(args, "v3_user", None),
        "auth_key_file": getattr(args, "v3_auth_key_file", None),
        "priv_key_file": getattr(args, "v3_priv_key_file", None),
        "auth_protocol": getattr(args, "v3_auth_protocol", None),
        "priv_protocol": getattr(args, "v3_priv_protocol", None),
    }
    has_v3_flag = any(v is not None for v in v3_flags.values())

    if arg_community and (arg_version == "3" or has_v3_flag):
        raise ValueError(
            "--community cannot be combined with --snmp-version 3 or --v3-* flags"
        )
    if arg_version == "2c" and has_v3_flag:
        raise ValueError(
            "--snmp-version 2c cannot be combined with --v3-* flags"
        )

    community = arg_community or cfg.snmp.community
    timeout = arg_timeout or cfg.snmp.timeout
    _SNMP["retries"] = cfg.snmp.retries
    _SNMP["retries_on_break"] = cfg.snmp.retries_on_break

    if arg_community or arg_version == "2c":
        _SNMP["default_snmp"] = HostSnmp(
            community=community,
            timeout=timeout,
            retries=cfg.snmp.retries,
            retries_on_break=cfg.snmp.retries_on_break,
            host_budget_seconds=cfg.snmp.host_budget_seconds,
            version="2c",
        )
        _SNMP["per_host"] = {}
        return community, timeout

    if arg_version == "3" or has_v3_flag:
        target_ip = _cli_target_ip(args)
        overrides: dict[str, object] = {"version": "3"}
        if arg_timeout is not None:
            overrides["timeout"] = arg_timeout
        for key, val in v3_flags.items():
            if val is not None:
                overrides[key] = val
        label = f"diag CLI ({target_ip})" if target_ip else "diag CLI"
        profile, errs = resolve_host_snmp(cfg.snmp, overrides, label=label)
        if errs or profile.error:
            raise ValueError(profile.error or "; ".join(errs))
        if (
            profile.v3 is not None
            and profile.v3.auth_protocol in SNMP_V3_LEGACY_AUTH_PROTOCOLS
        ):
            print(
                "WARNING: SNMPv3 auth_protocol SHA-1 is legacy/weak; "
                "prefer SHA-256, SHA-384, or SHA-512 when the device supports it.",
                file=sys.stderr,
            )
        if target_ip:
            default_snmp = cfg.host_snmp("")
            merged = {**cfg.router_snmp, **cfg.switch_snmp}
            if arg_timeout is not None:
                default_snmp = replace(default_snmp, timeout=timeout)
                merged = {
                    ip: replace(existing, timeout=timeout)
                    for ip, existing in merged.items()
                }
            merged[target_ip] = profile
            _SNMP["default_snmp"] = default_snmp
            _SNMP["per_host"] = merged
        else:
            _SNMP["default_snmp"] = profile
            _SNMP["per_host"] = {}
        return community, timeout

    default_snmp = cfg.host_snmp("")
    merged = {**cfg.router_snmp, **cfg.switch_snmp}
    if arg_timeout is not None:
        default_snmp = replace(default_snmp, timeout=timeout)
        merged = {
            ip: replace(profile, timeout=timeout)
            for ip, profile in merged.items()
        }
    _SNMP["default_snmp"] = default_snmp
    _SNMP["per_host"] = merged
    return community, timeout


def main() -> None:
    # what it prints and what it logs in UTF-8, whatever the locale (v0.8.9)
    use_utf8(sys.stdout, sys.stderr)
    parser = argparse.ArgumentParser(
        prog="python -m moonlan.diag",
        description="SNMP diagnostics for a switch (read-only, does not touch the DB)",
    )
    parser.add_argument("ip", nargs="?", help="switch IP address")
    parser.add_argument(
        "--community",
        help="SNMPv2c community for every address in this run (forces SNMPv2c "
             "overriding config.yaml)",
    )
    parser.add_argument(
        "--timeout", type=int,
        help="SNMP timeout in seconds for every address in this run (by "
             "default each switch uses the one config.yaml gives it)",
    )
    parser.add_argument(
        "--snmp-version", choices=("2c", "3"),
        help="override SNMP version (2c globally; 3 scopes --v3-* to the "
             "target IP in single-device modes)",
    )
    parser.add_argument(
        "--v3-user",
        help="SNMPv3 USM username (read-only authPriv diagnostics)",
    )
    parser.add_argument(
        "--v3-auth-key-file",
        help="path to file (mode 0600) containing the SNMPv3 auth key",
    )
    parser.add_argument(
        "--v3-priv-key-file",
        help="path to file (mode 0600) containing the SNMPv3 priv key",
    )
    parser.add_argument(
        "--v3-auth-protocol",
        help="SNMPv3 auth protocol (SHA-256 [default], SHA-384, SHA-512, or legacy SHA-1)",
    )
    parser.add_argument(
        "--v3-priv-protocol",
        help="SNMPv3 priv protocol (AES-128 or AES-256)",
    )
    parser.add_argument(
        "--topology", action="store_true",
        help="poll all switches from config.yaml and print the inferred topology",
    )
    parser.add_argument(
        "--hosts", action="store_true",
        help="compare FDB, ARP and the database: how complete the "
             "host inventory is and which subnets are missing from it",
    )
    parser.add_argument(
        "--host", metavar="IP_OR_MAC",
        help="everything known about one device: the database record, "
             "which switch tables and ARP tables hold it, a live ping "
             "and why it is considered offline",
    )
    parser.add_argument(
        "--oui", metavar="MAC",
        help="who made a device: the maker by the IEEE register, which "
             "register (MA-L, MA-M, MA-S, IAB) and how long a prefix "
             "matched — for \"why does this device show this maker\"",
    )
    parser.add_argument(
        "--fdb", metavar="SWITCH_IP",
        help="dump the raw MAC table of a switch: OID, suffix length, "
             "parsed address and whether the row was rejected",
    )
    parser.add_argument(
        "--stp", action="store_true",
        help="poll all switches from config.yaml and print the raw "
             "dot1dStp* values together with the verdict on whether "
             "the spanning tree is operating at all",
    )
    parser.add_argument(
        "--loop", action="store_true",
        help="poll all switches from config.yaml and print loop "
             "detection as their private MIBs report it, plus the "
             "sysObjectID of every switch no profile covers",
    )
    parser.add_argument(
        "--walk", nargs=2, metavar=("SWITCH_IP", "OID"),
        help="walk any OID subtree and print raw OIDs, types and values "
             "(strings as text and as hex) — for exploring private MIBs",
    )
    parser.add_argument(
        "--limit", type=int, default=WALK_DEFAULT_LIMIT, metavar="N",
        help=f"maximum rows for --walk (default {WALK_DEFAULT_LIMIT}), so a "
             f"stray subtree is not downloaded whole",
    )
    parser.add_argument(
        "--anonymize", action="store_true",
        help="rewrite addresses, MACs and names in the output through a "
             "table that is stable for this run (RFC 5737 / RFC 7042 "
             "documentation ranges) — use it on anything you attach to "
             "an issue",
    )
    parser.add_argument(
        "--layout", action="store_true",
        help="ask the running service about the saved map layout: how "
             "many nodes it holds, how many are pinned, and "
             "how far it has drifted from the map as it is now",
    )
    parser.add_argument(
        "--skipped", action="store_true",
        help="ask the running service which OIDs it has stopped "
             "polling on which hosts, and for how many more scans",
    )
    parser.add_argument(
        "--config", action="store_true",
        help="print the effective configuration: every setting, its "
             "value and whether it comes from config.yaml or a default",
    )
    parser.add_argument(
        "--port", metavar="SWITCH_IP",
        help="print raw error, discard, octet and packet counters of "
             "the switch's ports",
    )
    parser.add_argument(
        "--iface", help="one port for --port and --fdb (name or ifIndex)"
    )
    parser.add_argument(
        "--watch", type=int, default=1, metavar="N",
        help=f"repeat the --port measurement N times every "
             f"{WATCH_INTERVAL} s and print the rates the alarm engine sees",
    )
    args = parser.parse_args()
    modes = (
        args.topology or args.hosts or args.port or args.config
        or args.host or args.fdb or args.stp or args.walk or args.loop
        or args.skipped or args.layout or args.oui
    )
    if not modes and not args.ip:
        parser.error(
            "an ip is required unless --topology, --hosts, --host, --oui, "
            "--fdb, --stp, --loop, --walk, --port, --skipped, --layout or "
            "--config is given"
        )
    cfg = load_config()
    # Settings (v0.8.4) are in the database: every section below sees
    # the values the service runs with, not the ones config.yaml once had
    settings_rows = {} if cfg.demo else settings.read_rows(cfg.db_path)
    settings.overlay(cfg, settings_rows)
    try:
        community, timeout = configure_snmp_options(cfg, args)
    except ValueError as exc:
        parser.error(str(exc))
    if args.anonymize:
        global _ANON
        _ANON = Anonymizer()
        # Wrapping the stream, not each report: the next section
        # somebody adds is then clean without being told to be.
        sys.stdout = AnonymizingWriter(sys.stdout, _ANON)
    if args.config:
        run_config_audit(cfg, settings_rows)
    elif args.oui:
        run_oui_lookup(args.oui, cfg)
    elif args.skipped:
        run_skipped_view(cfg)
    elif args.layout:
        run_layout_view(cfg)
    elif args.walk:
        asyncio.run(
            run_walk(args.walk[0], args.walk[1], args.limit, community, timeout)
        )
    elif args.stp:
        asyncio.run(run_stp_view(community, timeout, cfg))
    elif args.loop:
        asyncio.run(run_loop_view(community, timeout, cfg))
    elif args.host:
        asyncio.run(run_host_diag(args.host, community, timeout, cfg))
    elif args.fdb:
        asyncio.run(run_fdb_dump(args.fdb, args.iface, community, timeout, cfg))
    elif args.port:
        asyncio.run(
            run_port_counters(
                args.port, args.iface, args.watch, community, timeout
            )
        )
    elif args.hosts:
        asyncio.run(run_host_inventory(community, timeout, cfg))
    elif args.topology:
        asyncio.run(run_topology_view(community, timeout, cfg))
    else:
        asyncio.run(run_diag(args.ip, community, timeout, cfg.switches))


if __name__ == "__main__":
    main()
