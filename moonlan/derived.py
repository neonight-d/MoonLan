"""What both the API and the scan derive from the state (v0.8.13).

The helpers that the routes taken out of server.py need and that the
poller needs as well: the uplink ports, the window of MAC copies and
the inbound errors of a subject, whether a host is monitored, the LAG
groups of a switch, sums and rounding for the counters, how long rates
stay shown, the loop report of a switch, the switches the map is
about. Moved out of server.py word for word (docs/ARCHITECTURE.md): the
state is read as rt.X when they run. Nothing here imports
moonlan.server.
"""

from __future__ import annotations

import time

from . import demo
from .config import parse_uplink_ports
from .runtime import rt
from .snmp_collector import SwitchData
from .topology import port_name


def uplink_ports() -> set[tuple[str, str]]:
    """Ports that leave the network.

    The demo answers with its own and nothing else: a real config.yaml
    naming a port of the real network would otherwise put an empty
    "External network" node on the demo map.
    """
    if rt.config.demo:
        return set(demo.UPLINK_PORTS)
    return parse_uplink_ports(rt.config.uplink_ports)


def copies_window() -> float:
    """What "inbound errors in N min" counts over: one scan interval —
    the copies a scan finds were learned since the one before it."""
    return (rt.config.scan_interval_minutes or 10) * 60


def subject_inbound_errors(subject: str) -> int | None:
    """Inbound errors of the port "switch ip:port" over copies_window();
    None while the counters do not know."""
    ip, _sep, port = subject.partition(":")
    sw = rt.switch_data.get(ip)
    if sw is None:
        return None
    if_index = next(
        (i for i in sw.ports if port_name(sw, i) == port), None
    )
    if if_index is None:
        return None
    return rt.counter_store.inbound_errors(
        ip, if_index, time.time() - copies_window()
    )


def effective_monitored(row: dict) -> bool:
    """monitored_by_default=true restores the old alert-on-everything
    behavior regardless of the per-host flag."""
    return rt.config.monitored_by_default or bool(row.get("monitored", 0))


def lag_groups(sw: SwitchData) -> dict[int, list[int]]:
    """Aggregate ifIndex -> member ifIndexes: both IEEE8023-LAG-MIB
    aggregates and D-Link trunks inferred from bridge-port gaps
    (keyed by the negative synthetic ifIndex)."""
    groups: dict[int, list[int]] = {}
    for member, aggregate in sw.lag_members.items():
        groups.setdefault(aggregate, []).append(member)
    for bridge_port, members in sw.lag_groups.items():
        groups.setdefault(-bridge_port, []).extend(members)
    return groups


def sum_known(values) -> float | None:
    """Sum of an aggregate's members, or None if any of them is unknown.

    A LAG total built from three members out of four is not a total,
    and the utilization rule would read it as headroom.
    """
    total = 0.0
    for value in values:
        if value is None:
            return None
        total += value
    return total


def rates_hide_age() -> float:
    """Past this age a measured rate stops being shown at all.

    It used to be three counters intervals, and anything older was
    dropped from the answer — which drew the same "—" as a column the
    agent never answered. Half an hour is the point at which a rate
    really is a memory rather than a measurement; everything younger is
    shown with its age next to it.
    """
    return max(rt.config.stale_rate_hide_minutes, 0.0) * 60


def round_or_none(value: float | None) -> float | None:
    """None survives rounding: it means "the agent did not answer"."""
    return None if value is None else round(value, 1)


def loop_report(sw: SwitchData | None) -> dict:
    """Loop detection of one switch as the UI sees it.

    A switch whose model says nothing over SNMP is reported as saying
    nothing. "No loops" is a claim, and this service does not make
    claims it cannot back — the same rule the STP verdict follows.
    """
    loop = sw.loop_detection if sw is not None else None
    if loop is None or not loop.supported:
        return {
            "supported": False,
            # "nobody has asked yet" is not "the model does not
            # answer": before the first counters cycle there is no
            # evidence either way, and saying otherwise is the same
            # mistake in miniature
            "status": "unsupported" if loop is not None else "not_polled",
            "sys_object_id": (
                loop.sys_object_id if loop is not None
                else (sw.sys_object_id if sw is not None else "")
            ),
            "polled": loop is not None,
        }
    return {
        "supported": True,
        "polled": True,
        "status": loop.status,
        "profile": loop.profile,
        "matched_by": loop.matched_by,
        "sys_object_id": loop.sys_object_id,
        "root": loop.root,
        "enabled": loop.enabled,
        "mode": loop.mode,
        "interval": loop.interval,
        "recover_time": loop.recover_time,
        "watched": sum(
            1 for p in loop.ports.values() if p.lbd_enabled is True
        ),
        "ports_total": len(loop.ports),
        "looped_ports": [
            port_name(sw, p.if_index) for p in loop.looped_ports()
            if p.if_index is not None
        ],
        "index_mismatch": loop.index_mismatch,
        "truncated": loop.truncated,
    }


def configured_switches() -> list[str]:
    """The switches the map is about: `switches:` in config.yaml, or the
    demo's own network. Each of them is on the map whatever it answers
    (v0.8.7) — from this scan, from a reading, or as an empty node."""
    return list(demo.SWITCH_IPS) if rt.config.demo else list(rt.config.switches)


def lag_number(ip: str, port: str) -> int | None:
    """The switch's own number of the aggregate named `port` on the
    switch at `ip` ("LAG Gi0/1+Gi0/2"), where its private MIB says it
    (v0.8.15); None otherwise"""
    sw = rt.switch_data.get(ip)
    if sw is None or not sw.lag_ids:
        return None
    for if_index, info in sw.ports.items():
        if if_index < 0 and info.name == port:
            return sw.lag_ids.get(-if_index)
    return None


def _copy_lag_entry(entry: dict) -> dict:
    return {
        "members": [dict(m) for m in entry["members"]],
        "up": entry["up"],
        "total": entry["total"],
        "degraded": entry["degraded"],
        "speed_mbps": entry["speed_mbps"],
    }


def switch_lag_states(sw: SwitchData) -> dict[str, dict]:
    """Aggregate port name -> live member states, counts and active speed."""
    by_name: dict[str, dict] = {}
    for aggregate, members in lag_groups(sw).items():
        known = [m for m in sorted(members) if m in sw.ports]
        if not known:
            continue
        items = [
            {"name": port_name(sw, m), "up": bool(sw.ports[m].oper_up)}
            for m in known
        ]
        up_count = sum(1 for item in items if item["up"])
        speed = sum(
            sw.ports[m].speed_mbps for m in known if sw.ports[m].oper_up
        )
        by_name[port_name(sw, aggregate)] = {
            "members": items,
            "up": up_count,
            "total": len(known),
            "degraded": up_count < len(known),
            "speed_mbps": speed,
        }
    return by_name


def lag_state(
    ip: str,
    port: str,
    member_names: list[str] | None = None,
    *,
    cache: dict[str, dict[str, dict]] | None = None,
) -> dict | None:
    """Live LAG state for `(ip, port)` or explicit `member_names`.

    Returns a fresh dict with `members`, `up`, `total`, `degraded` and
    `speed_mbps`, or None when the switch is unknown or the port is not
    an aggregate.
    """
    sw = rt.switch_data.get(ip)
    if sw is None:
        return None
    if port:
        if cache is not None:
            by_port = cache.get(ip)
            if by_port is None:
                by_port = cache[ip] = switch_lag_states(sw)
        else:
            by_port = switch_lag_states(sw)
        entry = by_port.get(port)
        if entry is not None:
            return _copy_lag_entry(entry)

    if not member_names and not port.startswith("LAG "):
        return None
    by_name = {p.name: p for p in sw.ports.values() if p.name}
    names: list[str] = []
    if member_names:
        names = list(member_names)
    elif port.startswith("LAG "):
        candidates = [part.strip() for part in port[4:].split("+") if part.strip()]
        if candidates and all(name in by_name for name in candidates):
            names = candidates
    if not names:
        return None

    items = [
        {"name": name, "up": bool(by_name.get(name) and by_name[name].oper_up)}
        for name in names
    ]
    up_count = sum(1 for item in items if item["up"])
    speed = sum(
        by_name[item["name"]].speed_mbps
        for item in items
        if item["up"] and item["name"] in by_name
    )
    return {
        "members": items,
        "up": up_count,
        "total": len(items),
        "degraded": up_count < len(items),
        "speed_mbps": speed,
    }
