"""How a notification names what an alarm is about (v0.8.15).

alarm_texts writes a notification from references — a device, a
switch, a port, an aggregate, a bridge — and asks a names function
what to call each. This module is that function: it reads the notes
people wrote on the map and what the switches say about themselves,
at the moment a notification is put together.

| what     | the name                                                      |
|----------|---------------------------------------------------------------|
| switch   | the label of the note on sw:<ip>, else its sysName            |
| port     | the label of the note on what is drawn on it (a switch        |
|          | without SNMP: pseudo:<ip>:<port>), else the port's own        |
|          | description on the switch                                     |
| LAG      | the switch's own number of the group, where it gives one      |
| device   | the label of the note on host:<mac>, else its DNS name        |
| address  | of a device known by its MAC alone: its IP in the inventory   |
|          | (v0.8.16), so a new device is written with it when known      |
| bridge   | its name in LLDP, else the label of a note on it              |

Layer 1: reads rt. notify.py gets `namer` as a callable from server.py
and imports nothing from here.
"""

from __future__ import annotations

from typing import Callable

from . import derived
from .alarm_texts import Address, Bridge, Device, Lag, Port, Switch
from .runtime import rt


def namer() -> Callable[[object], str | None]:
    """A names function over one reading of the notes and the map —
    one per notification, so a message is named consistently"""
    notes = rt.db.notes() if rt.db is not None else {}
    topology = rt.state.as_dict() if rt.state is not None else {}
    hosts = {h["mac"]: h for h in topology.get("hosts") or ()}
    for h in topology.get("unlocated") or ():
        hosts.setdefault(h["mac"], h)
    bridges = {b.get("chassis_id"): b for b in topology.get("bridges") or ()}
    switches = {s.get("ip"): s for s in topology.get("switches") or ()}

    addresses: dict[str, str] = {}

    def address(mac: str) -> str | None:
        if mac not in addresses:
            row = (rt.db.hosts_by_macs([mac]).get(mac) if rt.db is not None else None) or {}
            addresses[mac] = row.get("ip") or (hosts.get(mac) or {}).get("ip") or ""
        return addresses[mac] or None

    def label(node_id: str) -> str:
        return (notes.get(node_id) or {}).get("label") or ""

    def name(ref) -> str | None:
        if isinstance(ref, Switch):
            data = rt.switch_data.get(ref.ip)
            return (label(f"sw:{ref.ip}")
                    or (data.sys_name if data is not None else "")
                    or (switches.get(ref.ip) or {}).get("name")
                    or None)
        if isinstance(ref, Device):
            host = hosts.get(ref.mac) or {}
            return label(f"host:{ref.mac}") or host.get("name") or None
        if isinstance(ref, Port):
            noted = label(f"pseudo:{ref.ip}:{ref.port}")
            if noted:
                return noted
            data = rt.switch_data.get(ref.ip)
            if data is None:
                return None
            for if_index, port in data.ports.items():
                if port.name == ref.port:
                    return data.port_labels.get(if_index) or None
            return None
        if isinstance(ref, Lag):
            number = derived.lag_number(ref.ip, f"LAG {ref.members}")
            return str(number) if number is not None else None
        if isinstance(ref, Address):
            return address(ref.mac)
        if isinstance(ref, Bridge):
            return ((bridges.get(ref.chassis) or {}).get("name")
                    or label(f"bridge:{ref.chassis}") or None)
        return None

    return name
