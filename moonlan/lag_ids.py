"""The number a switch gives its LAG groups (v0.8.15).

On a D-Link switch MoonLan does not learn an aggregate from
IEEE8023-LAG-MIB: it infers it from the bridge-ports missing from
dot1dBasePortIfIndex (snmp_collector.infer_lag_groups) and names it by
its members, "LAG Gi0/1+Gi0/2". The number the group has in the
switch's own configuration is not in the bridge. Some models keep it in
their private MIB: a table of groups, indexed by the group number, with
the member ports as a bit mask (as Q-BRIDGE-MIB's PortList: the high
bit of the first byte is port 1).

A profile says which models have that table and where. The scan walks
the one column of a switch whose sysObjectID matches a profile, and
nothing at all on any other. A group's number is given to an inferred
aggregate only when the two sets of members are exactly the same: the
number is a label, and never argues with what is drawn. The port name
stays what it was — it is the key of the devices, notes, positions and
alarms on that port — and the number is only shown beside it.

A new model is a new row of BUILTIN_PROFILES and a test on its walk;
docs/NETWORK.md says how to find the column.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class LagIdProfile:
    name: str
    # the sysObjectID of the models it fits begins with this
    sys_object_id: str
    # group number (the index) -> member ports, a PortList bit mask
    members_oid: str


BUILTIN_PROFILES: tuple[LagIdProfile, ...] = (
    # DGS-1210-26/F1, firmware 6.10.007: IEEE8023-LAG-MIB is empty and
    # no ifTable row is an aggregate. The table of the eight groups is
    # in the private branch; its third column is left alone, as no
    # documentation says what it is.
    LagIdProfile(
        name="D-Link DGS-1210 F1",
        sys_object_id="1.3.6.1.4.1.171.10.153.",
        members_oid="1.3.6.1.4.1.171.11.153.1000.8.1.3.1.2",
    ),
)


def profile_for(sys_object_id: str,
                profiles=BUILTIN_PROFILES) -> LagIdProfile | None:
    """The profile of a model, or None: then nothing is asked"""
    if not sys_object_id:
        return None
    for profile in profiles:
        if sys_object_id.startswith(profile.sys_object_id):
            return profile
    return None


def ports_of(mask: bytes) -> set[int]:
    """The ports of a PortList mask: the high bit of the first byte is
    port 1, and so on. An empty mask is no port at all."""
    ports = set()
    for byte_index, byte in enumerate(mask):
        for bit in range(8):
            if byte & (0x80 >> bit):
                ports.add(byte_index * 8 + bit + 1)
    return ports


def match(
    groups: dict[int, set[int]], lag_groups: dict[int, list[int]],
) -> tuple[dict[int, int], dict[int, set[int]]]:
    """(synthetic bridge-port -> group number, the groups that matched
    no aggregate). Port k of the mask is ifIndex k on these models, the
    same fact infer_lag_groups stands on; a group is given to an
    aggregate only when their members are the same set. A group with
    no members is not configured and is left out of both."""
    by_members = {
        frozenset(members): bridge_port
        for bridge_port, members in lag_groups.items()
    }
    numbered: dict[int, int] = {}
    unmatched: dict[int, set[int]] = {}
    for number, ports in sorted(groups.items()):
        if not ports:
            continue
        bridge_port = by_members.get(frozenset(ports))
        if bridge_port is None or bridge_port in numbered:
            unmatched[number] = ports
        else:
            numbered[bridge_port] = number
    return numbered, unmatched


async def read_groups(collector, host: str,
                      profile: LagIdProfile) -> dict[int, set[int]]:
    """group number -> member ports, out of one walk of the column; a
    group with an empty mask is not configured and is left out. No
    answer, or an error, is no group: the walk's own rules (the budget,
    dead OIDs) apply as to any other."""
    from .snmpval import as_octets
    groups: dict[int, set[int]] = {}
    async for suffix, value in collector._walk(host, profile.members_oid):
        if not suffix:
            continue
        ports = ports_of(as_octets(value))
        if ports:
            groups[int(suffix[-1])] = ports
    return groups


def label(name: str, number: int | None) -> str:
    """"LAG Gi0/1+Gi0/2" with its number: "LAG 1 · Gi0/1+Gi0/2"; the
    name as it is without one"""
    if number is None:
        return name
    rest = name[len("LAG "):] if name.startswith("LAG ") else name
    return f"LAG {number} · {rest}"
