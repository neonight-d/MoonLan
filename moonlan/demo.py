"""Demo mode: a virtual network to explore MoonLan without switches.

A star of five switches that reproduces the real-world scenario the
tree algorithm was built for:

- the core sees every ray, each on its own port (one of them on a
  synthetic bridge-port — a D-Link-style LAG trunk missing from
  dot1dBasePortIfIndex);
- the rays do NOT see the core at all (permanent one-way visibility);
- rays see stray interface MACs of other rays through the core — the
  branch invariant must prevent false ray-to-ray links;
- a 2×1G LACP aggregate (IEEE8023-LAG-MIB) between the core and the
  first ray;
- an unmanaged switch with five hosts behind one port of the second ray;
- port PVIDs and VLAN names.

v0.5 scenarios (the demo doubles as the regression suite):
- smooth random traffic curves on every active port;
- one port with a growing error rate -> port_errors alarm after ~2
  counter cycles;
- one host that never answers ping and one that recovers after a few
  cycles -> host_down raise and clear;
- two latecomer hosts that appear from the second scan on -> new_mac
  alarms (the first scan is the initial inventory and stays silent).

v0.6 scenarios:
- the fourth ray is invisible in the core's MAC table and is placed by
  LLDP alone -> a link with source "lldp", which is the whole point of
  reading LLDP at all;
- a named MikroTik bridge behind the access port that used to carry an
  anonymous pseudo-switch -> unmanaged_bridge_detected, and the five
  devices behind it hang off the named node;
- spanning tree: the core is the root, one ray holds its uplink in
  blocking, and the fourth ray has STP switched off while still
  reporting priority 0 / cost 0 / itself as root — the trap the STP
  verdict exists to catch;
- one port that changes link state on every counters cycle ->
  port_flapping.

v0.6.7 scenarios:
- loop detection from the vendor's private MIB: the box behind
  access-sw-1 Gi0/14 gets both ends of a patch cord on the second
  counters cycle -> loop_detected (critical) and a red edge on the map;
- access-sw-3 answers the branch and reports loop detection switched
  off globally -> loop_detection_disabled (info, syslog);
- access-sw-4 is a model no profile covers: its card says the model
  does not report it, and no port of it claims to be loop-free.

v0.6.8 scenarios:
- access-sw-4 answers dot3adAggPortAttachedAggID with one impossible
  number on every port: its ports stay ordinary, no trunk is drawn,
  no lag_degraded is raised, and the log says what was dropped.

v0.6.13 scenarios:
- access-sw-3 answers dot1dStp* with a real port table and none of the
  scalars that hold the root, the way a RouterOS box does. It names no
  root, so it is not counted as a spanning tree of its own: the panel
  says one tree with the core at its head and lists that switch
  separately underneath, and no stp_fragmented is raised.
- access-sw-2 keeps missing its budget, so from the fifth scan on it is
  a switch that answers and never finishes: the card counts the scans
  and dates the reading, the list says the same on hover, and
  switch_stale is raised — never switch_down, which would send somebody
  to look for a device that is answering.

v0.6.12 scenarios:
- access-sw-2 stops finishing its poll inside the budget from the
  second scan on: the header says one switch ran out of time, its card
  dates the reading it last produced, its branch of the map stays
  where it was, and no switch_down is raised for it. A device that
  answers slowly is not a device that has gone quiet.

v0.6.11 scenarios:
- the core reports its spanning tree the way the real D-Links do —
  every dot1dStp* object a zero — and is recognised as the root only
  because its neighbours follow its address;
- access-sw-5 answers with the priority in the low byte of the Bridge
  ID: one root in two spellings, which has to come out as one tree;
- two ports of access-sw-2 report blocking with no cable in them, and
  no blocked link is drawn for either.

v0.6.10 scenarios:
- five devices of a segment behind the core's trunk to access-sw-3:
  one "Beyond the trunk · 5" node past the cable instead of five dots
  on it, with access-sw-3 itself drawn on the same port beside it and
  one member of the group not answering ping.

v0.6.9 scenarios:
- access-sw-5 has one live port and it is its own uplink. Its MAC
  table is full of the rest of the network, and nothing is drawn
  behind it: the device that really sits behind the core's trunk stays
  there, and the two nobody else has ever seen go to "Not on map"
  rather than being hung off the one cable they cannot be behind.

v0.8.6 scenarios:
- the D-Link-style trunks are named by their members, "LAG Gi0/3+Gi0/4"
  on the core and "LAG Gi0/23+Gi0/24" on access-sw-3, on the link, the
  group behind it and the ports panel, where the aggregate's row is
  its members' sums. The note given to the group behind the core's
  trunk still has its old key ("bridge-port 3"): the first scan
  renames it, the way an upgraded server renames a real one;
- access-sw-4 answers a MAC-table row on bridge-port 402792706 every
  scan, on a switch whose mapping has no gaps. It is no aggregate, so
  the row is dropped — one WARNING in the log for the life of the
  process, "unknown bridge-port: 1" in the FDB line. (Devices an older version left on such a port are not seeded:
  any record at start would end the demo's first scan being its
  initial inventory — tests/test_lag_ports.py has them instead);
- the core has Loop Detection switched off globally and spanning tree
  running, its root confirmed by the neighbours: no
  loop_detection_disabled. access-sw-3 has it off with no tree, and
  keeps the alarm;
- the journal starts with an event of every group: alarms, pings,
  devices, the map, accounts and settings.

v0.8.5 scenarios:
- the port with damaged frames is on access-sw-1, which is polled in
  full every scan (it used to be on access-sw-2, which runs out of its
  budget from the second scan on, so its copies never reached the
  database at all). The errors are inbound only: the device's
  transmitter, not the cable. From the 13th scan on the copies repeat
  — seen for the second time, and never confirmed.
- a dozen copies confirmed before v0.8.5 held them back sit in the
  database on that port, an "Offline · 12" the version before drew;
  the first scan takes them off the map under one journal entry.

v0.5.8 scenarios:
- a port whose device starts sending damaged frames on the second
  scan: the switch learns distorted copies of its address
  -> port_frame_corruption, and the copies never reach the map;
- a device visible only through the trunks, placed approximately.

v0.5.3 scenarios:
- hosts last seen hours ago: on the map, greyed out, no alarms — one
  alone on its port, two on another and six on a third (both gathered
  under "Offline · N" nodes), and two more sharing the pseudo-switch
  port with live hosts;
- two devices known only from ARP, in a subnet no switch port shows —
  the "not on map" inventory;
- one host whose IP no ARP table confirms, and one device with a
  randomized (locally administered) MAC;
- the mass-outage port carries five distinct IPs, so the alarm counts
  five devices rather than five host records.
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
import random
import time

from .counters import ColumnStatus, Sample
from .db import Database
from .lldp import (
    OID_LLDP_REM_SYS_NAME,
    LldpNeighbor,
    analyse_ports,
    merge_rows,
    useful_port_labels,
)
from .loopdetect import (
    BUILTIN_PROFILES,
    LoopDetectionData,
    LoopPortState,
    judge_port,
    map_ports,
)
from .routers import RouterIdentity, identity_from_tables
from .stp import OID_STP_PORT_STATE, StpData, StpPort
from .snmp_collector import (
    OID_IF_DESCR,
    OID_IF_NAME,
    OID_Q_FDB_PORT,
    READING_FORMAT,
    OverBudget,
    PortInfo,
    SwitchData,
    aggregate_port,
    oid_name,
    infer_lag_groups,
    lag_port_name,
    parse_fdb_entry,
    sane_lag_members,
    settle_synthetic_ports,
)

# The RNG is re-seeded inside demo_network so every scan rebuilds the
# same base network (stable MACs -> no phantom new_mac events)
log = logging.getLogger(__name__)

_rng = random.Random(7)

VLAN_NAMES = {1: "default", 8: "office", 11: "ipmi"}
LAG_IFINDEX = 1000  # ifIndex of the logical port Po1

# Latecomer MACs sort after the base 00:4d:4c hosts so the positional
# IP/name assignment in enrich_db is not reshuffled by their arrival
# The second one is a phone with a randomized (locally administered)
# MAC — the kind that leaves a new "device" behind on every visit
LATECOMERS = {"00:ee:00:00:00:01": 9, "b2:1a:7c:44:55:66": 10}  # mac -> ray1 port

# A port with damaged frames. Two real cameras live behind it; from
# the second scan on, the first one's transmitter garbles frames and
# the switch learns distorted copies of its address out of them —
# different ones every poll, which is exactly how it looks on real
# hardware. The second camera is 12 bits away from the first: far
# enough that the 8-bit rule leaves it alone, which is the point of
# having a threshold.
CORRUPT_SWITCH = "10.0.0.21"  # access-sw-1, polled in full every scan
CORRUPT_PORT = 11             # Gi0/11
CORRUPT_REAL = "20:7b:d5:46:92:8d"
CORRUPT_IP = "10.0.99.57"
CORRUPT_NEIGHBOR = "20:77:b5:20:94:87"
CORRUPT_NEIGHBOR_IP = "10.0.99.58"
CORRUPT_PER_SCAN = 3        # invented addresses per poll

# The MikroTik bridge behind access-sw-2 Gi0/5 — the port that already
# carries five devices. Before v0.6 that port could only show an
# anonymous "switch without SNMP"; LLDP gives it a name, a model and a
# management address, and raises unmanaged_bridge_detected.
BRIDGE_PORT = 5
BRIDGE_CHASSIS = "18:fd:74:a1:16:cf"
BRIDGE_NAME = "RouterOS-C"
BRIDGE_DESC = "RouterOS RB941-2nD 6.49.19"
BRIDGE_MGMT_IP = "10.1.5.6"

# The chain behind access-sw-1 Gi0/14: an unmanaged box on the cable
# with TWO MikroTik bridges behind it, plus four ordinary devices.
# This is access-sw-1 port 28 (RouterOS-A -> RouterOS-B -> 10.1.6.124) and the shape
# that crashed build_topology in v0.6.0: one port, one pseudo-switch
# and several bridges.
CHAIN_PORT = 14
CHAIN_HOSTS = 4
CHAIN_BRIDGES = (
    ("18:fd:74:a1:40:7f", "RouterOS-A", "RouterOS RB941-2nD 6.49.19",
     "10.1.6.4"),
    ("18:fd:74:a1:10:af", "RouterOS-B", "RouterOS hAP lite 6.49.10",
     "10.1.6.2"),
)

# Ten IP cameras behind an unmanaged switch on access-sw-3 Gi0/9.
# They speak LLDP but send no optional TLVs — a bare chassis MAC, no
# name, no capabilities. This is access-sw-2 1/6 and access-sw-4 1/2 on the real
# network, where v0.6.0 would have drawn ten bridge nodes and fired ten
# alarms. They must produce neither: the LLDP data belongs on each
# camera's own host card.
CAMERA_PORT = 9
CAMERAS = [f"3c:ef:8c:00:0a:{n:02x}" for n in range(1, 11)]  # a Dahua block
CAMERA_DESC = "IPC-B140 v2.800.0000000.16.R"

# The MikroTik router on core-sw Gi0/21. It fills lldpRemTable with
# one row per VLAN interface, each announcing its own management
# address — 38 rows for one device on one cable. The card must show one
# device and all of its addresses.
ROUTER_PORT = 21
ROUTER_CHASSIS = "4c:5e:0c:eb:da:ab"  # a MikroTik (Routerboard.com) block
ROUTER_IPS = ["10.0.0.1", "10.0.1.1"] + [f"10.1.{n}.1" for n in range(1, 9)]

# An edge router behind core-sw Gi0/22: it announces `router` and a
# name over LLDP, but no ARP table of ours gives it an address and
# reverse DNS has never heard of it. Before v0.6.2 that made it a pale
# dot labelled with its MAC, while LLDP had been calling it by name
# the whole time.
EDGE_ROUTER_PORT = 22
EDGE_ROUTER_CHASSIS = "4c:5e:0c:aa:bb:cc"
EDGE_ROUTER_IPS = ["10.9.0.1", "10.9.1.1"]

# The provider handover on core-sw Gi0/26. Their switch announces
# itself over LLDP and its MAC is in our table on the same port, so it
# must come out as ONE node; the addresses behind it are not ours to
# draw one by one, and it must raise no "someone plugged a switch in"
# alarm — it is the edge of the network.
UPLINK_PORT = 26
UPLINK_CHASSIS = "10:c1:72:e1:e7:e1"
UPLINK_NAME = "CE6851-48S6Q-HI"
UPLINK_MGMT_IP = "172.16.0.3"
# Addresses past the handover, from the documentation range of
# RFC 5737. The point of the "External network" node is that what is
# behind it is somebody else's, and until v0.6.3 the demo filled it
# with pc-NN.demo.lan on 10.0.99.x — demonstrating the opposite.
UPLINK_HOSTS = 4
UPLINK_HOST_MACS = [f"00:1b:21:e0:00:{n:02x}" for n in range(1, UPLINK_HOSTS + 1)]
UPLINK_HOST_IPS = [f"203.0.113.{10 + n}" for n in range(UPLINK_HOSTS)]
UPLINK_PORTS = {("10.0.0.10", f"Gi0/{UPLINK_PORT}")}

# What a `routers:` entry would resolve to through ARP: the address an
# operator actually reaches the box at, out of the many it announces
ROUTER_ADDRESSES = {ROUTER_CHASSIS: ROUTER_IPS[0]}

# The router of v0.8.11, in `routers:` and on a LACP pair of
# access-sw-1 (a D-Link: the trunk is a synthetic port, members
# Gi0/15+Gi0/16). In the first scan it is still on Gi0/20, under the MAC
# of ether2, and only its second member's cable is in the pair. From the
# second scan on it is on the pair: its bond took ether4's MAC, two bits
# from ether5's, and none of its own MACs ever gets an IP — a router's
# own addresses are not in its ARP table. Without what it says about
# itself the bond's MAC was a damaged copy of ether5's and left the map,
# ether5 was drawn instead, and LLDP — still naming the router by
# ether2's MAC — gave its name to nobody. With it: one node, the bond,
# with the router's name and address, and "Router interfaces" in the card.
LAG_ROUTER_IP = "10.1.20.1"
LAG_ROUTER_TRUNK = 15                 # bridge-port of the synthetic port
LAG_ROUTER_MEMBERS = (15, 16)
LAG_ROUTER_OLD_PORT = 20              # where it was in the first scan
LAG_ROUTER_BOND = "02:ee:20:00:00:05"   # bond1, ether4 and the VLANs
LAG_ROUTER_MEMBER = "02:ee:20:00:00:06"  # ether5, two bits away
LAG_ROUTER_OLD = "02:ee:20:00:00:2a"    # ether2, LLDP's chassis ID
LAG_ROUTER_SPARE = "02:ee:20:00:00:41"  # ether1, never plugged in
LAG_ROUTER_MACS = (
    LAG_ROUTER_BOND, LAG_ROUTER_MEMBER, LAG_ROUTER_OLD, LAG_ROUTER_SPARE,
)
LAG_ROUTER_NAME = "RouterOS-GW"
LAG_ROUTER_MGMT = "10.1.21.1"         # what its LLDP announces
# named by the operator in the first scan, when ether2 was the router
LAG_ROUTER_NOTE = (f"host:{LAG_ROUTER_OLD}", "Main gateway",
                   "Moved onto the LACP pair Gi0/15+Gi0/16.")

# What a `routers:` section would hold for this network. The port to
# this device must never be read as a way OUT of the network — it is
# the middle of it.
ROUTERS = [ROUTER_IPS[0], LAG_ROUTER_IP]

# access-sw-4 stands in for the HPE 1820: its agent fills
# lldpRemSysCapEnabled for nobody at all. A neighbour there that
# announces a name and a management address is taken for a bridge on
# that evidence alone — worth recording, not worth waking anyone, so
# its alarm is info rather than warning.
ASSUMED_PORT = 7
ASSUMED_CHASSIS = "18:fd:74:a1:16:c5"
ASSUMED_NAME = "RouterOS-D"
ASSUMED_MGMT_IP = "10.1.7.15"

# A port whose link goes up and down on every counters cycle ->
# port_flapping. Modelled on access-sw-5 port 21, which managed four cycles in
# thirty seconds.
FLAP_SWITCH = "10.0.0.22"
FLAP_PORT = 7

# v0.6.11 — ports a switch reports as blocking with nothing plugged
# into them. RouterOS does this on every spare socket; drawn from that
# value alone, every MikroTik on the map grows blocked links that do
# not exist.
BLOCKING_WITHOUT_LINK = (20, 21)

# v0.7.9 — a second cable between the core and access-sw-2, no LAG:
# spanning tree holds it in blocking on access-sw-2, and the map draws
# it beside the first. access-sw-2's end is an SFP port with a long
# name, which the port tags on the lines shorten to "1/0/1".
SECOND_CABLE_CORE_PORT = 10
SECOND_CABLE_PORT = 27
SECOND_CABLE_NAME = "TenGigabitEthernet1/0/1"

# A device behind an unmanaged switch on the core—access-sw-3 trunk: no
# switch has it on a host port, both ends of the trunk see it. Before
# v0.5.8 it fell off the map into "not on map" although it answers ping.
TRUNK_ONLY_MAC = "74:56:3c:c6:34:9f"
TRUNK_ONLY_IP = "10.0.99.51"

# The same situation, except that this one HAS been seen on a real port
# before and the inventory remembers it. It has aged out of its own
# switch's table while the core still carries it on the trunk — which
# is what happens to a quiet device — and it must stay on the port it
# lives on instead of migrating to the core's trunk and taking the
# offline group with it.
REMEMBERED_MAC = "74:56:3c:c6:34:a0"
REMEMBERED_IP = "10.0.99.52"
REMEMBERED_SWITCH = "10.0.0.23"   # access-sw-3
REMEMBERED_PORT = "Gi0/11"

# v0.6.10 — a segment behind the core's trunk to access-sw-3. Nothing
# says what is out there: an unmanaged box, a whole floor, a building.
# Every one of these is seen on both ends of that trunk and on no host
# port anywhere, so they are placed on the trunk and drawn as one node
# past it — with the real switch on the same port, beside it rather
# than above it. The layout of access-sw-1 1/28 on the production network.
BEYOND_TRUNK_MACS = [f"9c:95:6e:be:{n:02x}:40" for n in range(1, 6)]
BEYOND_TRUNK_IPS = [f"10.1.6.{200 + n}" for n in range(1, 6)]
# one of them is not answering: the group counts it, it does not get a
# node of its own beside the group
BEYOND_TRUNK_SILENT = 3

# v0.6.9 — a switch whose only live port is its own uplink. Everything
# it can see, it sees on the way out: its MAC table is the rest of the
# network, and none of it is behind it. On a real one this drew twenty
# devices belonging to other switches around a box with every other
# port dark.
UPLINK_ONLY_SWITCH = "10.0.0.25"
UPLINK_ONLY_NAME = "access-sw-5"
UPLINK_ONLY_PORT = 25          # its uplink, the only live port it has
UPLINK_ONLY_CORE_PORT = 8      # where the core sees it
# Devices no switch sees anywhere but on that uplink: nobody knows
# where they are, so they belong in "Not on map" rather than on it
UPLINK_ONLY_MACS = ["74:56:3c:c6:34:b1", "74:56:3c:c6:34:b2"]
UPLINK_ONLY_IPS = ["10.0.99.201", "10.0.99.202"]

# v0.6.7 — Loop Detection from the vendors' private MIBs. The demo
# network answers the D-Link 1210 branch on three switches, and the
# fourth is deliberately a model nobody has written a profile for: the
# panel must say "the model does not report it" instead of "no loops".
LOOP_SYS_OBJECT_ID = "1.3.6.1.4.1.171.10.75.15.2"
# a model with no profile — the HPE 1820 of this demo network
NO_PROFILE_SYS_OBJECT_ID = "1.3.6.1.4.1.11.2.3.7.11.180"
NO_PROFILE_SWITCH = "10.0.0.24"   # access-sw-4
# Loop Detection switched off globally on a switch that does report it
LBD_OFF_SWITCH = "10.0.0.23"      # access-sw-3
# …and off on the core too, where spanning tree runs (v0.8.6): no alarm
LBD_OFF_STP_SWITCH = "10.0.0.10"  # core-sw
# A real loop: the unmanaged box on access-sw-1 Gi0/14 got both ends of
# a patch cord. The loop appears on the second counters cycle and stays.
LOOP_SWITCH = "10.0.0.21"         # access-sw-1
LOOP_PORT = CHAIN_PORT            # Gi0/14
LOOP_STATUS_RAW = "2"             # not the known-normal 1 — so: a loop
# Ports the operator took out of Loop Detection (uplinks and the LAG)
LBD_EXCLUDED = {
    "10.0.0.10": {1, 2, 3, 4, 5, 21, 22, 25, 26},
    "10.0.0.21": {25, 26},
    "10.0.0.22": {24},
    "10.0.0.23": {23, 24},
}


def _corrupt_copies(scan: int) -> list[str]:
    """The distorted copies this poll's damaged frames produced."""
    octets = [int(part, 16) for part in CORRUPT_REAL.split(":")]
    copies = []
    for n in range(CORRUPT_PER_SCAN):
        bit = (scan * CORRUPT_PER_SCAN + n) % 32  # never the first octet
        flipped = list(octets)
        flipped[2 + bit // 8] ^= 1 << (bit % 8)
        copies.append(":".join(f"{o:02x}" for o in flipped))
    return copies


OLD_COPIES = 12  # confirmed by the version before v0.8.5


def _old_copies() -> list[str]:
    """Copies of the camera's address with two bits flipped — what an
    older version confirmed as devices, a poll or two each."""
    octets = [int(part, 16) for part in CORRUPT_REAL.split(":")]
    copies = []
    for n in range(OLD_COPIES):
        flipped = list(octets)
        for bit in (n, n + 7):
            flipped[3 + bit % 24 // 8] ^= 1 << (bit % 8)
        copies.append(":".join(f"{o:02x}" for o in flipped))
    return copies


def router_identities() -> list[RouterIdentity]:
    """What the routers of ROUTERS say about themselves (v0.8.11).

    The router on access-sw-1's LACP pair answers ifPhysAddress, ifName,
    ifType and ipAdEntIfIndex. The MikroTik on core-sw Gi0/21 answers
    none of them, the way an agent with those tables closed would: its
    MAC carries its address through ARP, as before v0.8.11.
    """
    return [identity_from_tables(
        LAG_ROUTER_IP,
        phys={1: LAG_ROUTER_SPARE, 2: LAG_ROUTER_OLD, 4: LAG_ROUTER_BOND,
              5: LAG_ROUTER_MEMBER, 10: LAG_ROUTER_BOND,
              20: LAG_ROUTER_BOND, 21: LAG_ROUTER_BOND},
        names={1: "ether1", 2: "ether2", 4: "ether4", 5: "ether5",
               10: "bond1", 20: "vlan-mgt", 21: "vlan-office"},
        types={1: 6, 2: 6, 4: 6, 5: 6, 10: 161, 20: 135, 21: 135},
        ip_index={LAG_ROUTER_IP: 20, LAG_ROUTER_MGMT: 21},
    ), RouterIdentity(address=ROUTER_IPS[0])]


def _rand_mac(prefix: str = "00:4d:4c") -> str:
    return prefix + ":" + ":".join(f"{_rng.randint(0, 255):02x}" for _ in range(3))


def _switch(ip: str, name: str, mac_octet: int) -> SwitchData:
    sw = SwitchData(
        ip=ip, reachable=True, sys_name=name,
        sys_descr="MoonLan demo switch, 26 ports",
        bridge_mac=f"02:4d:4c:00:00:{mac_octet:02x}",
    )
    # Like real switches: besides the bridge MAC there is an interface
    # MAC, and that is what neighbors see in their FDB tables
    sw.own_macs = {sw.bridge_mac, f"02:4d:4c:00:01:{mac_octet:02x}"}
    for i in range(1, 27):
        sw.ports[i] = PortInfo(if_index=i, name=f"Gi0/{i}", oper_up=False, speed_mbps=1000)
    sw.vlan_names = dict(VLAN_NAMES)
    sw.sys_object_id = (
        NO_PROFILE_SYS_OBJECT_ID if ip == NO_PROFILE_SWITCH
        else LOOP_SYS_OBJECT_ID
    )
    sw.polled_at = time.time()
    return sw


def _iface_mac(sw: SwitchData) -> str:
    return next(m for m in sw.own_macs if m != sw.bridge_mac)


def _synthetic_trunk(sw: SwitchData, bridge_port: int, members: tuple[int, ...]) -> int:
    """A D-Link-style trunk: the member bridge-ports are missing from
    dot1dBasePortIfIndex and the FDB lives on a synthetic bridge-port.
    The members are derived with the same inference the collector uses.
    """
    if_index = -bridge_port
    physical = {p.if_index for p in sw.ports.values() if p.is_physical}
    sw.lag_groups.update(
        infer_lag_groups(physical, physical - set(members), {bridge_port})
    )
    # named by its members, as the collector names it (v0.8.6)
    sw.ports[if_index] = PortInfo(
        if_index=if_index,
        name=lag_port_name(sw, sw.lag_groups.get(bridge_port, members)),
        is_physical=False,
    )
    for m in members:
        sw.ports[m].oper_up = True
    return if_index


_scan_count = 0


# Names and notes a person would have written (v0.8.0): two switches
# without SNMP named after the rooms they stand in, a device with a
# note, and a note whose node has gone — a cable moved to another port
# — waiting under "Notes without a node".
DEMO_NOTES = [
    ("pseudo:10.0.0.23:Gi0/9", "Room 214", "Cameras of the main hall."),
    ("pseudo:10.0.0.21:Gi0/14", "Room 118", ""),
    (f"host:{EDGE_ROUTER_CHASSIS}", "Edge router",
     "The provider's line ends here.\nAsk them before a reboot."),
    # a room whose computers are all off: its switch without SNMP is not
    # drawn, and the offline group of the port carries its name (v0.8.1)
    ("pseudo:10.0.0.24:Gi0/6", "Room 305", "The computers here are off at night."),
]
DEMO_GONE_NOTE = ("pseudo:10.0.0.24:Gi0/12", "Room 109",
                  "Moved to another port in the summer?")
# a name given before v0.8.1 to a group behind a trunk, which takes none
# now: kept, and listed under "Notes without a node" with why. Its key
# still has the trunk's name from before v0.8.6, "bridge-port 3": the
# first scan renames it to "LAG Gi0/3+Gi0/4", the way an upgraded
# server renames a real one, and it stays a note without a node.
DEMO_RETIRED_NOTE = ("trunk:10.0.0.10:bridge-port 3", "Test", "")


def seed_notes(db) -> None:
    """The demo's notes, written at start like a person's"""
    now = time.time()
    for node_id, label, note in DEMO_NOTES:
        db.set_note(node_id, label, note, "manual", "", now - 86400)
    node_id, label, note = DEMO_GONE_NOTE
    db.set_note(node_id, label, note, "manual", "", now - 7 * 86400)
    db.mark_note_missing(node_id, now - 2 * 3600)
    node_id, label, note = DEMO_RETIRED_NOTE
    db.set_note(node_id, label, note, "manual", "", now - 3 * 86400)
    node_id, label, note = NEVER_NOTE
    db.set_note(node_id, label, note, "manual", "", now - 2 * 86400)
    node_id, label, note = LAG_ROUTER_NOTE
    db.set_note(node_id, label, note, "manual", "", now - 3 * 3600)


def demo_network(advance: bool = True) -> list[SwitchData]:
    """A star: core + four rays, LACP, a LAG trunk, a pseudo-switch, VLANs.

    `advance=False` builds the network as it is without counting a scan
    — for the reading seeded into a fresh demo database (v0.8.7)."""
    global _scan_count
    if advance:
        _scan_count += 1
    _rng.seed(7)  # identical base network on every scan
    core = _switch("10.0.0.10", "core-sw", 1)
    ray1 = _switch("10.0.0.21", "access-sw-1", 2)
    # a maker the search can find by sysDescr even without the IEEE
    # register: "d-link" finds this switch (v0.8.0)
    ray1.sys_descr = "D-Link DES-1210-28/ME Metro Ethernet Switch"
    ray2 = _switch("10.0.0.22", "access-sw-2", 3)
    ray3 = _switch("10.0.0.23", "access-sw-3", 4)
    ray4 = _switch("10.0.0.24", "access-sw-4", 5)
    edge = _switch(UPLINK_ONLY_SWITCH, UPLINK_ONLY_NAME, 6)
    switches = [core, ray1, ray2, ray3, ray4, edge]

    # A 2×1G LACP aggregate (IEEE8023-LAG-MIB) between the core
    # (ports 1 and 25) and the first ray (ports 25 and 26)
    for sw, members in ((core, (1, 25)), (ray1, (25, 26))):
        sw.ports[LAG_IFINDEX] = PortInfo(
            if_index=LAG_IFINDEX, name="Po1", oper_up=True, speed_mbps=2000,
            is_physical=False,
        )
        sw.lag_members = {m: LAG_IFINDEX for m in members}
        for m in members:
            sw.ports[m].oper_up = True

    # The core sees every ray on its own port. The trunk to ray3 lives
    # on a synthetic bridge-port on BOTH sides — the way D-Link exposes
    # LAG trunks without IEEE8023-LAG-MIB: member ports 3+4 (core) and
    # 23+24 (ray3) are missing from dot1dBasePortIfIndex, so their
    # composition and 2×1G speed are inferred. The rays do not see the core.
    core_trunk_to_ray3 = _synthetic_trunk(core, 3, (3, 4))
    ray3_trunk = _synthetic_trunk(ray3, 24, (23, 24))
    core_port_to_ray = {
        ray1.ip: 1,               # LACP member -> normalized to Po1
        ray2.ip: 2,
        ray3.ip: core_trunk_to_ray3,
        ray4.ip: 5,
    }
    for ray in (ray2, ray4):
        core.ports[core_port_to_ray[ray.ip]].oper_up = True
        ray.ports[24].oper_up = True
    # …and ray2's second cable, an SFP port running at 1G
    ray2.ports[SECOND_CABLE_PORT] = PortInfo(
        if_index=SECOND_CABLE_PORT, name=SECOND_CABLE_NAME, oper_up=True,
        speed_mbps=1000,
    )
    core.ports[SECOND_CABLE_CORE_PORT].oper_up = True
    for ray in (ray1, ray2, ray3):
        core.fdb[ray.bridge_mac] = core_port_to_ray[ray.ip]
    # ray4's own MAC has aged out of the core's table and ray4 sees
    # nobody, so the MAC tables cannot place it at all. LLDP can, and
    # that link comes out with source "lldp" — the case the whole
    # feature exists for.

    # Stray MACs of other rays leak through the core onto the rays'
    # uplinks: they reveal each ray's uplink port, and the branch
    # invariant must keep them from becoming false ray-to-ray links.
    ray1.fdb[_iface_mac(ray3)] = 25          # LACP member -> Po1
    ray2.fdb[_iface_mac(ray4)] = 24
    ray3.fdb[_iface_mac(ray2)] = ray3_trunk  # synthetic uplink
    # ray4 sees nobody at all -> its link port stays "?"

    def connect_host(
        sw: SwitchData, port: int, vlan: int, mac: str = ""
    ) -> str:
        mac = mac or _rand_mac()
        sw.ports[port].oper_up = True
        sw.fdb[mac] = port
        sw.port_pvid[port] = vlan
        if sw is not core:  # the core sees ray hosts through its trunks
            core.fdb[mac] = core_port_to_ray[sw.ip]
        return mac

    # Hosts: the first ray is an office, the second is an office plus a
    # pseudo-switch, the third is mixed, the core hosts servers in VLAN 11
    for port in range(1, 9):
        connect_host(ray1, port, 1 if port <= 4 else 8)
    for port in range(1, 5):
        connect_host(ray2, port, 8)
    for _ in range(5):  # 5 hosts on one port — an unmanaged switch
        connect_host(ray2, 5, 8)
    for port in range(1, 7):
        connect_host(ray3, port, 1 if port % 2 else 8)
    for port in range(1, 4):
        connect_host(ray4, port, 1)
    for port in (12, 13, 14):
        connect_host(core, port, 11)

    # A real device on access-sw-1 Gi0/11 whose transmitter starts
    # garbling frames from the second scan on: the switch then learns
    # copies of its address out of the damaged frames. On a real port
    # the copies differ every time; fixed ones make the demo a
    # repeatable regression case.
    macs = [CORRUPT_REAL, CORRUPT_NEIGHBOR]
    if _scan_count >= 2:
        macs += _corrupt_copies(_scan_count)
    for mac in macs:
        connect_host(ray1, CORRUPT_PORT, 8, mac)

    # The router of v0.8.11: on Gi0/12 in the first scan, on the LACP
    # pair from the second on (see LAG_ROUTER_IP)
    lag_router_trunk = _synthetic_trunk(ray1, LAG_ROUTER_TRUNK, LAG_ROUTER_MEMBERS)
    connect_host(ray1, lag_router_trunk, 1, LAG_ROUTER_MEMBER)
    if _scan_count >= 2:
        connect_host(ray1, lag_router_trunk, 1, LAG_ROUTER_BOND)
    else:
        connect_host(ray1, LAG_ROUTER_OLD_PORT, 1, LAG_ROUTER_OLD)

    # Seen on the core's trunk to ray3 and on ray3's own uplink, on no
    # host port anywhere: it is placed on the trunk with the better
    # claim — the core's downlink — and marked approximate
    core.fdb[TRUNK_ONLY_MAC] = core_trunk_to_ray3
    ray3.fdb[TRUNK_ONLY_MAC] = ray3_trunk
    # …and one the inventory can place properly
    core.fdb[REMEMBERED_MAC] = core_trunk_to_ray3
    ray3.fdb[REMEMBERED_MAC] = ray3_trunk
    # A whole segment visible through that same trunk: on the map they
    # are one node past the cable, not a row of dots on it
    for mac in BEYOND_TRUNK_MACS:
        core.fdb[mac] = core_trunk_to_ray3
        ray3.fdb[mac] = ray3_trunk

    # Four devices behind the unmanaged box on access-sw-1 Gi0/14, with
    # two bridges of their own further down the chain
    for _ in range(CHAIN_HOSTS):
        connect_host(ray1, CHAIN_PORT, 8)
    # Ten cameras behind an unmanaged switch, each of them talking LLDP
    for mac in CAMERAS:
        connect_host(ray3, CAMERA_PORT, 8, mac)
    # The router forwards frames, so its chassis MAC is in the core's
    # table on the very port LLDP found it on. It is one device and
    # must be one node — v0.6.1 drew it twice, once named and once as
    # a bare MAC beside itself.
    connect_host(core, ROUTER_PORT, 1, ROUTER_CHASSIS)
    # …and an edge router that gets no address from us at all
    connect_host(core, EDGE_ROUTER_PORT, 1, EDGE_ROUTER_CHASSIS)
    # The provider handover: their switch plus a handful of addresses
    # that live past it
    connect_host(core, UPLINK_PORT, 1, UPLINK_CHASSIS)
    for mac in UPLINK_HOST_MACS:
        connect_host(core, UPLINK_PORT, 1, mac)

    # A switch with nothing behind it. Every port but its uplink is
    # down, and its MAC table holds addresses that live elsewhere in
    # the network — which is what an uplink's table always holds.
    for port in edge.ports.values():
        port.oper_up = port.if_index == UPLINK_ONLY_PORT
    core.ports[UPLINK_ONLY_CORE_PORT].oper_up = True
    core.fdb[edge.bridge_mac] = UPLINK_ONLY_CORE_PORT
    edge.fdb[_iface_mac(core)] = UPLINK_ONLY_PORT
    edge.fdb[core.bridge_mac] = UPLINK_ONLY_PORT
    # The switch that never finishes a poll (v0.8.7): its management MAC
    # is in the core's table, which is where its empty node stands
    core.ports[NEVER_CORE_PORT].oper_up = True
    core.fdb[NEVER_MAC] = NEVER_CORE_PORT
    # …including a device that really is behind the core's trunk to
    # ray3. The deeper switch must not win it just by being deeper:
    # it saw the device on the cable it came in on.
    edge.fdb[TRUNK_ONLY_MAC] = UPLINK_ONLY_PORT
    # …and two nobody sees anywhere else at all
    for mac in UPLINK_ONLY_MACS:
        edge.fdb[mac] = UPLINK_ONLY_PORT

    _add_lldp(core, ray1, ray2, ray3, ray4, core_port_to_ray)
    _add_stp(core, ray1, ray2, ray3, ray4, edge)

    # every scan: a MAC-table row on a bridge-port the switch does not
    # map, and no aggregate behind it (v0.8.6)
    unknown = _drop_unknown_bridge_port(ray4)
    if _scan_count == 1:
        _report_rejected_fdb(ray4, unknown)
    # every scan: the switch keeps answering the LAG column with the
    # same impossible number, and every scan it is dropped
    _report_rejected_lag(ray4)

    # Latecomers appear from the second scan on -> new_mac alarms
    if _scan_count >= 2:
        for mac, port in LATECOMERS.items():
            ray1.ports[port].oper_up = True
            ray1.fdb[mac] = port
            ray1.port_pvid[port] = 8
            core.fdb[mac] = core_port_to_ray[ray1.ip]

    return switches


# A switch in switches: that answers and never finishes its poll, not
# once (v0.8.7): an empty node with the name somebody gave it, standing
# on the core's port its management MAC is seen on
NEVER_SWITCH = "10.0.0.26"
NEVER_MAC = "00:1e:58:a0:00:26"   # a D-Link block
NEVER_CORE_PORT = 16
NEVER_NOTE = ("sw:" + NEVER_SWITCH, "Annex", "Polls take longer than its budget.")
# …one that stops answering for two scans and comes back: drawn from
# its reading, muted, while switch_down rises and clears
DOWN_SWITCH = UPLINK_ONLY_SWITCH  # access-sw-5
DOWN_SCANS = (3, 4)
# …and the one whose reading a fresh demo database already holds:
# restored until the first scan
RESTORED_SWITCH = "10.0.0.23"     # access-sw-3

# The demo's `switches:` — what the map is about, whatever answers
SWITCH_IPS = [
    "10.0.0.10", "10.0.0.21", "10.0.0.22", "10.0.0.23", "10.0.0.24",
    UPLINK_ONLY_SWITCH, NEVER_SWITCH,
]
# MAC -> management IP as a router's ARP table would give it, for the
# switches whose MAC the map needs to know without a poll
SWITCH_ARP: dict[str, str] = {NEVER_MAC: NEVER_SWITCH}
SLOW_SWITCH = "10.0.0.22"  # access-sw-2


def switch_down_now(ip: str) -> bool:
    """The demo switch that is not answering this scan"""
    return ip == DOWN_SWITCH and _scan_count in DOWN_SCANS


def demo_poll() -> list[tuple[str, object]]:
    """One scan of the demo network, the way the polling loop sees it:
    per switch a full poll, or OverBudget, or a SwitchData that did not
    answer. The scan makes of them what it makes of a real one.

    From the second scan on, one ray answers too slowly to finish
    inside its budget. Its node and its branch stay on the map with the
    reading they last produced; the header counts it as late and its
    card dates the data. Nothing about it is alarmed on, because nothing
    about it is known to be wrong — it answers, slowly.

    NEVER_SWITCH runs out of its budget every scan and has never been
    read in full; DOWN_SWITCH does not answer on DOWN_SCANS.
    """
    network = {sw.ip: sw for sw in demo_network()}
    results: list[tuple[str, object]] = []
    for ip in SWITCH_IPS:
        if ip == NEVER_SWITCH or (ip == SLOW_SWITCH and _scan_count >= 2):
            results.append((ip, OverBudget(answered=True)))
        elif switch_down_now(ip):
            results.append((ip, SwitchData(ip=ip)))
        else:
            results.append((ip, network[ip]))
    return results


def _walk(oid: str, rows: int, seconds: float, resumes: int | None = None) -> dict:
    entry = {"oid": oid, "name": oid_name(oid), "rows": rows,
             "seconds": round(seconds, 1)}
    if resumes is not None:
        entry["resumes"] = resumes
    return entry


# Where the time of a demo poll went (v0.8.8): made up, in the shape of
# /api/polling — the two that run out of budget are cut in a walk, the
# rest have their slowest walks. A switch that did not answer: nothing.
DEMO_CUTS = {
    NEVER_SWITCH: (OID_Q_FDB_PORT, 2140, 118.6, 1),
    SLOW_SWITCH: (OID_STP_PORT_STATE, 12, 104.3, 0),
}


def poll_times(ip: str, result) -> dict | None:
    """cut_at and slowest_walks for one switch of a demo scan"""
    if isinstance(result, OverBudget):
        oid, rows, seconds, resumes = DEMO_CUTS[ip]
        cut = {**_walk(oid, rows, seconds, resumes), "in_walk": True}
        walks = [_walk(oid, rows, seconds),
                 _walk(OID_IF_NAME, 28, 2.4), _walk(OID_IF_DESCR, 28, 1.9)]
        return {"cut_at": cut, "slowest_walks": walks}
    if not isinstance(result, SwitchData) or not result.reachable:
        return None
    fdb, ports = len(result.fdb), len(result.ports)
    walks = sorted([
        _walk(OID_Q_FDB_PORT, fdb, 0.8 + fdb * 0.011),
        _walk(OID_IF_NAME, ports, 0.3 + ports * 0.012),
        _walk(OID_LLDP_REM_SYS_NAME, len(result.lldp_neighbors),
              0.2 + len(result.lldp_neighbors) * 0.09),
    ], key=lambda w: w["seconds"], reverse=True)
    return {"cut_at": None, "slowest_walks": walks}


def seed_stale_alarm(db: Database) -> None:
    """switch_stale on NEVER_SWITCH as an older version left it before a
    restart: raised a week ago, with words of the moment — a count of
    scans and the date of a reading that is not on the map any more.
    The first scan brings the text up to date in place (v0.8.8)."""
    if any(a["type"] == "switch_stale" for a in db.alarms(True, 100)):
        return
    raised = time.time() - 7 * 86400
    message = (
        f"{NEVER_SWITCH} has answered but not finished a full poll in 5 "
        "scans running; the data on the map is from "
        + time.strftime("%Y-%m-%d %H:%M", time.localtime(raised - 3600))
        + ". It is reachable — this is a poll budget too small for it, "
        "not a switch that is down"
    )
    if db.raise_alarm("switch_stale", NEVER_SWITCH, "warning", message, raised):
        db.add_event(raised, "alarm_raised", NEVER_SWITCH,
                     f"warning switch_stale: {message}")


def seed_reading(db: Database) -> None:
    """A fresh demo database with one switch's reading in it, as if the
    service had been running before: RESTORED_SWITCH is on the map from
    it, "data from before the restart", until the first scan. Only a
    reading — no host record, so the first scan is still the initial
    inventory (v0.8.6 turned that off for any record in the database)."""
    if RESTORED_SWITCH in db.switch_readings():
        return
    sw = next(s for s in demo_network(advance=False) if s.ip == RESTORED_SWITCH)
    sw.polled_at = time.time() - 15 * 60
    db.save_switch_reading(
        sw.ip, sw.polled_at, READING_FORMAT, "demo", json.dumps(sw.to_dict())
    )


def _neighbor(
    if_index: int, chassis_id: str, port_id: str, *,
    sys_name: str = "", sys_desc: str = "", caps: set[str] | None = None,
    mgmt_ip: str = "", mgmt_ips: list[str] | None = None,
    cap_known: bool = True, matched_by: str = "loc_id",
) -> LldpNeighbor:
    addresses = mgmt_ips if mgmt_ips is not None else (
        [mgmt_ip] if mgmt_ip else []
    )
    return LldpNeighbor(
        local_ifindex=if_index, local_port_num=if_index,
        port_matched_by=matched_by,
        chassis_id=chassis_id, chassis_subtype=4,
        port_id=port_id, port_subtype=5,
        sys_name=sys_name, sys_desc=sys_desc,
        cap_enabled=caps or set(), cap_known=cap_known,
        mgmt_ip=addresses[0] if addresses else "",
        mgmt_ips=list(addresses),
    )


def _add_lldp(core, ray1, ray2, ray3, ray4, core_port_to_ray) -> None:
    """LLDP as the four rays would report it.

    Four situations at once, all taken from the real network:
    the core and ray2 name each other (a link the MAC tables also
    infer -> source "both"), over two cables, one of them blocked by
    spanning tree; the core and ray4 name each other where
    the MAC tables cannot help at all (-> source "lldp"); ray2 has an
    unmanaged MikroTik bridge behind an access port; ray1 forwards
    foreign LLDP frames, so two neighbours appear on one port and
    nothing may be inferred from it; and ray3 has a neighbour that
    sends no optional TLVs at all.
    """
    core.lldp_neighbors = [
        # Both members of the LACP bundle to ray1 see the neighbour.
        # That is one logical port, not a neighbour on two ports, and
        # v0.6.0 read it as forwarded LLDP — which cost the real
        # network its core-sw—access-sw-1 uplink source.
        *(
            _neighbor(
                member, ray1.bridge_mac, remote, sys_name=ray1.sys_name,
                sys_desc=ray1.sys_descr, caps={"bridge"},
            )
            for member, remote in ((1, "Gi0/25"), (25, "Gi0/26"))
        ),
        # One device sending one row per VLAN interface, each with its
        # own management address — the shape core-sw Gi0/21 really has.
        # merge_rows below turns them back into one device.
        *(
            _neighbor(
                ROUTER_PORT, ROUTER_CHASSIS, f"vlan{n}",
                sys_name="MikroTik-core" if n == 0 else "",
                sys_desc="RouterOS x86 6.46.2" if n == 0 else "",
                caps={"bridge", "router"}, mgmt_ips=[address],
            )
            for n, address in enumerate(ROUTER_IPS)
        ),
        # `router` and nothing else: not a bridge, so no node of its
        # own — but the host it already is gets its name from here
        _neighbor(
            EDGE_ROUTER_PORT, EDGE_ROUTER_CHASSIS, "ether1",
            sys_name="MikroTik-edge", sys_desc="RouterOS CCR1009 7.11",
            caps={"router"}, mgmt_ips=EDGE_ROUTER_IPS,
        ),
        # the provider's switch: a bridge, but the boundary of the
        # network rather than a stray one
        _neighbor(
            UPLINK_PORT, UPLINK_CHASSIS, "10GE1/0/22", sys_name=UPLINK_NAME,
            sys_desc="Huawei CE6851-48S6Q-HI V200R005C10",
            caps={"bridge", "router"}, mgmt_ip=UPLINK_MGMT_IP,
        ),
        _neighbor(
            core_port_to_ray[ray2.ip], ray2.bridge_mac, "Gi0/24",
            sys_name=ray2.sys_name, sys_desc=ray2.sys_descr,
            caps={"bridge"},
        ),
        # the second cable to ray2: one neighbour on two ports, which
        # the core alone would take for forwarded LLDP
        _neighbor(
            SECOND_CABLE_CORE_PORT, ray2.bridge_mac, SECOND_CABLE_NAME,
            sys_name=ray2.sys_name, sys_desc=ray2.sys_descr,
            caps={"bridge"},
        ),
        _neighbor(
            core_port_to_ray[ray4.ip], ray4.bridge_mac, "Gi0/24",
            sys_name=ray4.sys_name, sys_desc=ray4.sys_descr,
            caps={"bridge"},
        ),
    ]
    ray2.lldp_neighbors = [
        _neighbor(
            24, core.bridge_mac, "Gi0/2",
            sys_name=core.sys_name, sys_desc=core.sys_descr,
            caps={"bridge"},
        ),
        _neighbor(
            SECOND_CABLE_PORT, core.bridge_mac, f"Gi0/{SECOND_CABLE_CORE_PORT}",
            sys_name=core.sys_name, sys_desc=core.sys_descr,
            caps={"bridge"},
        ),
        _neighbor(
            BRIDGE_PORT, BRIDGE_CHASSIS, "ether1",
            sys_name=BRIDGE_NAME, sys_desc=BRIDGE_DESC,
            caps={"bridge", "router"}, mgmt_ip=BRIDGE_MGMT_IP,
        ),
    ]
    # This agent reports capabilities for nobody — the HPE 1820 does
    # exactly that — so the empty column says nothing about any one
    # neighbour, and a named, addressed device is taken for a bridge
    ray4.lldp_neighbors = [
        _neighbor(24, core.bridge_mac, "Gi0/5", sys_name=core.sys_name,
                  cap_known=False),
        _neighbor(
            ASSUMED_PORT, ASSUMED_CHASSIS, "bridge/ether1",
            sys_name=ASSUMED_NAME, sys_desc="RouterOS hAP lite 6.49.10",
            mgmt_ip=ASSUMED_MGMT_IP, cap_known=False,
        ),
    ]
    ray1.lldp_neighbors = [
        # The other end of the LACP bundle, again on both members
        *(
            _neighbor(
                member, core.bridge_mac, remote, sys_name=core.sys_name,
                sys_desc=core.sys_descr, caps={"bridge"},
            )
            for member, remote in ((25, "Gi0/1"), (26, "Gi0/25"))
        ),
        # Two bridges behind one access port, with four ordinary devices
        # on the same port: the pseudo-switch stays (the box on the
        # cable is real), and both bridges are drawn behind it
        *(
            _neighbor(
                CHAIN_PORT, chassis, "ether1", sys_name=name,
                sys_desc=desc, caps={"bridge", "router"}, mgmt_ip=ip,
            )
            for chassis, name, desc, ip in CHAIN_BRIDGES
        ),
        # `LLDP Forward Message`: ray3's frame comes out of an access
        # port, while ray3's MAC sits in ray1's forwarding table behind
        # the uplink. The table is what gives the forwarding away —
        # several neighbours on one port never did.
        _neighbor(12, _iface_mac(ray3), "Gi0/1", sys_name=ray3.sys_name,
                  caps={"bridge"}),
        # The router of v0.8.11: `router` and no bridge, under the MAC of
        # ether2 wherever it is — on Gi0/20 in the first scan, then on
        # Gi0/16, a member of the LACP pair whose FDB is on the pair
        _neighbor(
            LAG_ROUTER_OLD_PORT if _scan_count < 2 else LAG_ROUTER_MEMBERS[1],
            LAG_ROUTER_OLD, "vlan-mgt", sys_name=LAG_ROUTER_NAME,
            sys_desc="RouterOS x86 6.49.10", caps={"router"},
            mgmt_ips=[LAG_ROUTER_MGMT],
        ),
    ]
    # A neighbour with the optional TLVs switched off, the way a
    # DES-3526 ships: a bare MAC with no name and no capabilities. The
    # absence of the bridge flag proves nothing, so it is drawn as an
    # unidentified LLDP device and raises no alarm.
    ray3.lldp_neighbors = [
        _neighbor(8, "00:1e:58:f5:a3:63", "8", cap_known=False),
        # Ten cameras on one port, all of them bare MACs. Neither a
        # node nor an alarm: their LLDP data goes on their host cards.
        *(
            _neighbor(
                CAMERA_PORT, mac, mac, sys_desc=CAMERA_DESC, cap_known=False
            )
            for mac in CAMERAS
        ),
    ]
    # lldpLocPortDesc, the two ways it comes back on real hardware: an
    # operator's own port names on one switch, and one firmware
    # template with the port number substituted on another. Only the
    # first kind survives useful_port_labels.
    core.port_labels = {
        i: f"{core.sys_descr} Port {i}" for i in core.ports if i > 0
    }
    ray2.port_labels = {5: "Library", 13: "403 audit", 17: "209 audit"}
    for sw in (core, ray1, ray2, ray3, ray4):
        sw.port_labels, _dropped = useful_port_labels(
            sw.port_labels,
            {i: p.name for i, p in sw.ports.items()},
            {i: p.name for i, p in sw.ports.items()},
        )
        # a real collect_lldp does this before anyone sees the rows
        sw.lldp_neighbors = merge_rows(sw.lldp_neighbors)
        sw.lldp_forwarded, sw.lldp_crowded = analyse_ports(
            sw.lldp_neighbors,
            lambda if_index, sw=sw: aggregate_port(sw, if_index),
            sw.fdb,
        )


def _stp_ports(
    sw: SwitchData, states: dict[int, int], enabled: bool, root_id: str
) -> dict[int, StpPort]:
    ports: dict[int, StpPort] = {}
    for if_index, state in states.items():
        port = sw.ports.get(if_index)
        ports[if_index] = StpPort(
            bridge_port=if_index,
            if_index=if_index,
            name=port.name if port else str(if_index),
            state=state,
            enabled=enabled,
            path_cost=20000,
            designated_root=root_id,
            designated_bridge=root_id,
            # the real rule: blocking is only blocking with a cable in
            # it, and the demo goes through the same check
            link_up=port.oper_up if port else None,
        )
    return ports


def _add_stp(core, ray1, ray2, ray3, ray4, edge) -> None:
    """A spanning tree that is running — except on one switch.

    The core is the root at priority 4096. ray2 has two cables to the
    core and holds the second in blocking, which the map draws as a
    dashed red line beside the first (until v0.7.9 it blocked its root
    port itself, which no tree does). ray4 has STP
    switched off and still reports priority 0, cost 0 and itself as the
    root: the exact trap the verdict in stp.py exists to catch, and the
    reason a demo needs it.
    """
    # local imports: demo data, real verdicts
    from .stp import format_bridge_id, judge, judge_network

    root_id = f"4096/{core.bridge_mac}"
    uptime = 4_000_000  # ~11 hours in TimeTicks
    core.ports[ROUTER_PORT].oper_up = True
    core.ports[EDGE_ROUTER_PORT].oper_up = True
    core.ports[UPLINK_PORT].oper_up = True
    ray4.ports[ASSUMED_PORT].oper_up = True
    # The root as the D-Links on the real network report one: every
    # dot1dStp* object a zero, while the CLI names the root, the cost
    # and the root port. Nothing in its own answers says it is the
    # root — the neighbours say it, and judge_network listens to them.
    core.stp = judge(StpData(
        supported=True, protocol_spec=3, priority=0,
        time_since_change=0, top_changes=0,
        designated_root="0/00:00:00:00:00:00", root_cost=0, root_port=0,
        version=2, sys_uptime=uptime, own_macs=set(core.own_macs),
        ports=_stp_ports(core, {1: 1, 2: 1, 5: 1, 25: 1}, True, ""),
    ))
    for ray, root_port, blocking in (
        (ray1, 25, None), (ray2, 24, SECOND_CABLE_PORT),
    ):
        states = {root_port: 5}
        if blocking is not None:
            states[blocking] = 2  # blocking(2): the link carries nothing
        if ray is ray2:
            # …and two ports reported blocking with nothing plugged in,
            # the way a RouterOS box reports its spare sockets. They
            # must not become blocked links on the map.
            for empty in BLOCKING_WITHOUT_LINK:
                ray.ports[empty].oper_up = False
                states[empty] = 2
        ray.stp = judge(StpData(
            supported=True, protocol_spec=3, priority=32768,
            time_since_change=118_000 + _scan_count * 100,
            top_changes=7 + _scan_count // 4,
            designated_root=root_id, root_cost=20000, root_port=root_port,
            version=2, sys_uptime=uptime, own_macs=set(ray.own_macs),
            ports=_stp_ports(ray, states, True, root_id),
        ))
    # A bridge shaped like a RouterOS one: dot1dStpPortTable is real —
    # forwarding, blocking, path costs — and none of the scalars that
    # hold the root are implemented. So it names no root while its
    # uptime is weeks and its TimeSinceTopologyChange is zero, which
    # the historical heuristic used to read as "converged long ago".
    # Three of these became a second spanning tree called "unknown".
    ray3.stp = judge(StpData(
        supported=True, protocol_spec=3, priority=32768,
        designated_root="", root_cost=0, root_port=0,
        version=2, sys_uptime=413_991_900, time_since_change=0,
        top_changes=0, own_macs=set(ray3.own_macs),
        ports=_stp_ports(ray3, {23: 5, 24: 2}, True, ""),
    ))
    # STP disabled: every field still answers, and every field lies
    ray4.stp = judge(StpData(
        supported=True, protocol_spec=3, priority=0,
        time_since_change=uptime, top_changes=0,
        designated_root=f"0/{ray4.bridge_mac}", root_cost=0, root_port=0,
        version=2, sys_uptime=uptime, own_macs=set(ray4.own_macs),
        ports=_stp_ports(ray4, {i: 1 for i in range(1, 5)}, False, ""),
    ))
    # The same root, from an agent that puts the priority in the low
    # byte. Read as it arrives that is 16, not 4096 — one root in two
    # spellings, which used to come out as two trees and a false
    # stp_fragmented. Built through the real parser, not hand-written.
    shifted = bytes([0x00, 0x10]) + bytes(
        int(part, 16) for part in core.bridge_mac.split(":")
    )
    edge.stp = judge(StpData(
        supported=True, protocol_spec=3, priority=16384,
        time_since_change=118_000, top_changes=7,
        designated_root=format_bridge_id(shifted), root_nonstandard=True,
        root_cost=40000,
        root_port=UPLINK_ONLY_PORT, version=2, sys_uptime=uptime,
        own_macs=set(edge.own_macs),
        ports=_stp_ports(edge, {UPLINK_ONLY_PORT: 5}, True, root_id),
    ))
    # the cross-switch test, exactly as the service runs it
    judge_network({
        sw.ip: sw.stp for sw in (core, ray1, ray2, ray3, ray4, edge)
    })
    for sw in (core, ray1, ray2, ray3, ray4, edge):
        sw.sys_uptime = uptime


# Rows shaped like the ones that invented 32 phantom devices on a real
# switch: an over-long suffix (the walk left the table) and a multicast
# address. The demo network is built in memory, so they are fed to the
# real validator to show what it now rejects.
BOGUS_FDB_ROWS = [
    ((0x00, 0x0e, 0x04, 0xb7, 0x79, 0xab, 0x20, 0x7b), 3, 7),
    ((0x04, 0xb7, 0x79, 0xab, 0x20, 0x7b, 0x31), 3, 6),
    ((0x01, 0x00, 0x5e, 0x00, 0x00, 0xfb), 3, 6),
]


# What an Edge-Core ES3528M answers dot3adAggPortAttachedAggID with on
# every one of its ports: one number that is not an ifIndex of
# anything. Read at face value it made all 28 ports members of a
# single aggregate, drew a trunk nobody has and kept a lag_degraded
# alarm alive for 66 hours. The demo network is built in memory, so
# the rows are fed to the real validator to show what it now drops.
BOGUS_LAG_AGG_ID = -402792706


def _report_rejected_lag(sw: SwitchData) -> None:
    """Runs a phantom aggregate through the collector's LAG validator."""
    claimed = {
        p.if_index: BOGUS_LAG_AGG_ID
        for p in sw.ports.values() if p.is_physical and p.if_index > 0
    }
    kept = sane_lag_members(sw, claimed, sw.ip)
    if kept:  # pragma: no cover — the validator is supposed to drop them
        log.error(
            "%s: the demo's phantom aggregate was accepted: %s", sw.ip, kept
        )


# What a real access switch once answered a MAC-table row with: a
# bridge-port that is in no mapping, on a switch whose mapping has no
# gaps (v0.8.6)
PHANTOM_BRIDGE_PORT = 402792706
PHANTOM_FDB_MAC = "00:1b:2c:3d:4e:5f"


def _drop_unknown_bridge_port(sw: SwitchData) -> int:
    """The row as the collector meets it — a synthetic port made for
    it while the MAC table is read — through the collector's own rule:
    no aggregate, no port. Returns how many rows went."""
    if_index = -PHANTOM_BRIDGE_PORT
    sw.ports[if_index] = PortInfo(
        if_index=if_index, name=f"bridge-port {PHANTOM_BRIDGE_PORT}",
        is_physical=False,
    )
    sw.fdb[PHANTOM_FDB_MAC] = if_index
    physical = {
        p.if_index for p in sw.ports.values() if p.is_physical and p.if_index > 0
    }
    # the mapping has every physical port: nothing for an aggregate
    sw.lag_groups.update(
        infer_lag_groups(physical, physical, {PHANTOM_BRIDGE_PORT})
    )
    dropped = settle_synthetic_ports(
        sw, {PHANTOM_BRIDGE_PORT: [PHANTOM_FDB_MAC]}, sw.ip
    )
    return sum(len(macs) for macs in dropped.values())


def _report_rejected_fdb(sw: SwitchData, unknown: int = 0) -> None:
    """Runs the demo's bogus rows through the collector's validator."""
    bad_suffix = bad_mac = 0
    for suffix, value, expected_len in BOGUS_FDB_ROWS:
        _mac, _port, reason = parse_fdb_entry(suffix, value, expected_len)
        if not reason:
            continue
        if "suffix" in reason:
            bad_suffix += 1
        else:
            bad_mac += 1
    log.info(
        "%s FDB: %d entries rejected (bad suffix: %d, bad MAC: %d, "
        "unknown bridge-port: %d)",
        sw.ip, bad_suffix + bad_mac + unknown, bad_suffix, bad_mac, unknown,
    )


_journal_seeded = False
_recover_mac: str | None = None  # host that comes back -> host_down clear
_flap_mac: str | None = None     # host bouncing every few cycles -> FLAPPING


def enrich_db(db: Database, hosts: list[dict]) -> None:
    """v0.3 data for the demo: IPs, names, ping state, journal events.

    Shows every UI state: green (replying), grey (not replying),
    blue (no IP — cannot ping), hosts with and without names. Ping
    state is only seeded once per host — after that ping_results()
    owns it, so the down/recover scenario is not reset by rescans.
    """
    global _journal_seeded, _recover_mac, _flap_mac
    now = time.time()

    rows = db.hosts_by_mac()
    # An address ARP knows is confirmed on the spot, so the demo must
    # not hand one to a MAC whose whole point is to stay unconfirmed —
    # a damaged copy above all, seen twice or not
    hosts = [
        h for h in hosts
        if not h.get("unconfirmed") and not h.get("suspect_corrupt")
    ]
    # The device whose frames arrive damaged is an ordinary one: it has
    # an IP, answers ping and stays on the map — only the copies of its
    # address do not. Its address is set aside from the positional
    # assignment below so it never drifts.
    # EDGE_ROUTER_CHASSIS is here on purpose and gets no IP below: its
    # whole point is a device the inventory cannot name
    fixed = (
        CORRUPT_REAL, CORRUPT_NEIGHBOR, TRUNK_ONLY_MAC, REMEMBERED_MAC,
        ROUTER_CHASSIS,
        EDGE_ROUTER_CHASSIS, UPLINK_CHASSIS, *UPLINK_HOST_MACS, *CAMERAS,
        *UPLINK_ONLY_MACS, *BEYOND_TRUNK_MACS,
        # no ARP table has a router's own addresses: that is v0.8.11
        *LAG_ROUTER_MACS,
    )
    hosts = [h for h in hosts if h["mac"] not in fixed]
    for mac, ip, name in (
        (CORRUPT_REAL, CORRUPT_IP, "cam-4floor.demo.lan"),
        (CORRUPT_NEIGHBOR, CORRUPT_NEIGHBOR_IP, "cam-4floor-2.demo.lan"),
        (TRUNK_ONLY_MAC, TRUNK_ONLY_IP, "nvr-3floor.demo.lan"),
        (REMEMBERED_MAC, REMEMBERED_IP, "nvr-2floor.demo.lan"),
        (ROUTER_CHASSIS, ROUTER_IPS[0], "gw.demo.lan"),
        (UPLINK_CHASSIS, UPLINK_MGMT_IP, ""),
        # no *.demo.lan names: these are not ours to name
        *zip(UPLINK_HOST_MACS, UPLINK_HOST_IPS, [""] * UPLINK_HOSTS),
        *(
            (mac, f"10.0.98.{n}", f"cam-hall-{n:02d}.demo.lan")
            for n, mac in enumerate(CAMERAS, start=1)
        ),
        # Seen only on one switch's uplink: real devices, somewhere.
        # ARP knows them, which is the only reason the inventory can
        # say anything about them at all.
        *(
            (mac, ip, f"nvr-{n}floor.demo.lan")
            for n, (mac, ip) in enumerate(
                zip(UPLINK_ONLY_MACS, UPLINK_ONLY_IPS), start=4
            )
        ),
        # the segment past the trunk: ordinary devices whose place
        # nobody can name more precisely than "through that cable"
        *(
            (mac, ip, "")
            for mac, ip in zip(BEYOND_TRUNK_MACS, BEYOND_TRUNK_IPS)
        ),
    ):
        db.set_ips({mac: ip})
        db.set_name(mac, name)
        if not rows.get(mac, {}).get("last_ping_ok"):
            db.set_ping_state(mac, up=True, last_ok=now)
    # One device of the segment past the trunk does not answer. It gets
    # counted inside the group rather than a grey dot of its own beside
    # it: "we do not know where this is" already covers it.
    silent = BEYOND_TRUNK_MACS[BEYOND_TRUNK_SILENT]
    if not rows.get(silent, {}).get("last_ping_ok"):
        db.set_ping_state(silent, up=False, last_ok=now - 20 * 60)
    for i, host in enumerate(hosts):
        mac = host["mac"]
        if i % 5 == 4:
            continue  # some hosts never got an IP
        db.set_ips({mac: f"10.0.99.{10 + i}"})
        if i == 3:
            # one host whose address no ARP table confirms: its card
            # says so, and if its MAC ever leaves the switch tables the
            # address is released instead of faking the host alive
            db.set_ip_confirmed(mac, 0)
        if i % 3 != 2:  # some hosts have no name — only an IP
            db.set_name(mac, f"pc-{i + 1:02d}.demo.lan")
        row = rows.get(mac, {})
        if row.get("ping_up") or row.get("last_ping_ok"):
            continue  # already seeded
        if not _journal_seeded and i in (1, 6):
            # a couple powered off: replied 15 minutes ago; marked
            # monitored so the demo still shows host_down raise/clear
            db.set_ping_state(mac, up=False, last_ok=now - 15 * 60)
            db.set_monitored(mac, True)
            if i == 6:
                _recover_mac = mac
        else:
            db.set_ping_state(mac, up=True, last_ok=now)
            if not _journal_seeded and i in (0, 3):
                db.set_monitored(mac, True)  # stars in the UI
            if not _journal_seeded and i == 8:
                # bounces every few ping cycles -> flap damping demo
                db.set_monitored(mac, True)
                _flap_mac = mac

    if not _journal_seeded and len(hosts) > 6:
        _journal_seeded = True
        _seed_offmap_hosts(db, now)
        _seed_old_copies(db, now)
        db.add_event(now - 40 * 60, "host_down", hosts[6]["mac"], "10.0.99.16")
        db.add_event(now - 15 * 60, "host_down", hosts[1]["mac"], "pc-02.demo.lan")
        db.add_event(now - 5 * 60, "host_up", hosts[3]["mac"], "pc-04.demo.lan")
        _seed_journal_groups(db, now)


def _seed_journal_groups(db: Database, now: float) -> None:
    """An event of every group the journal's filters choose from
    (v0.8.6) — the alarms, the pings, new devices and copies come by
    themselves: the map, the accounts and the settings are written as
    a person would have left them. An account made and removed again,
    so that sign-in is still off; a threshold set back to its default."""
    db.add_event(now - 2 * 86400, "user_added", "trainee",
                 json.dumps({"role": "viewer"}), "@console")
    db.add_event(now - 86400, "user_deleted", "trainee",
                 json.dumps({"role": "viewer"}), "@console")
    db.add_event(now - 26 * 3600, "settings_changed", "", json.dumps({
        "changes": [{"key": "offline_group_threshold", "from": 3, "to": 2,
                     "reset": True}],
    }))
    db.add_event(now - 25 * 3600, "note_changed", DEMO_NOTES[0][0],
                 json.dumps({"label": DEMO_NOTES[0][1]}))
    db.add_event(now - 24 * 3600, "layout_pinned", "",
                 json.dumps({"ids": ["sw:10.0.0.10"], "n": 1}))
    # addresses ARP stopped confirming, taken off their records: the
    # "Addresses" group (v0.8.7)
    for n, (mac, _name, _switch, _port, days) in enumerate(GONE_HOSTS[:3]):
        db.add_event(now - (days - 0.75) * 86400, "ip_released", mac,
                     f"10.0.99.{120 + n} not confirmed by ARP for 6 h")


# Devices whose MAC is no longer in any FDB: still drawn at the port
# where they were seen last, greyed out, until the grace window ends.
# (mac, ip, name, switch, port, hours since it was last seen)
ACCESS_4 = "10.0.0.24"  # access-sw-4
ACCESS_2 = "10.0.0.22"  # access-sw-2, the one with the pseudo-switch
STALE_HOSTS = [
    # Alone on its port: still drawn as a single grey dot
    ("00:ee:00:00:0a:01", "10.0.99.71", "nb-sales.demo.lan", ACCESS_4, "Gi0/5", 3.0),
    # Two on one port: a small offline group
    ("00:ee:00:00:0a:02", "10.0.99.72", "printer-2f.demo.lan", ACCESS_4, "Gi0/6", 9.5),
    ("00:ee:00:00:0a:03", "10.0.99.73", "scanner-2f.demo.lan", ACCESS_4, "Gi0/6", 9.0),
    # Six on one port: a big offline group
    ("00:ee:00:00:0a:11", "10.0.99.81", "desk-a.demo.lan", ACCESS_4, "Gi0/7", 5.0),
    ("00:ee:00:00:0a:12", "10.0.99.82", "desk-b.demo.lan", ACCESS_4, "Gi0/7", 5.5),
    ("00:ee:00:00:0a:13", "10.0.99.83", "desk-c.demo.lan", ACCESS_4, "Gi0/7", 6.0),
    ("00:ee:00:00:0a:14", "10.0.99.84", "desk-d.demo.lan", ACCESS_4, "Gi0/7", 6.5),
    ("00:ee:00:00:0a:15", "10.0.99.85", "desk-e.demo.lan", ACCESS_4, "Gi0/7", 7.0),
    ("00:ee:00:00:0a:16", "10.0.99.86", "desk-f.demo.lan", ACCESS_4, "Gi0/7", 7.5),
    # The mixed case: offline devices on the port that also carries five
    # live ones, so they hang off the pseudo-switch there. The two access
    # points come from a real maker's block (MERCUSYS, 08:8A:F1), so that
    # searching "mercusys" finds them both (v0.7.8)
    ("00:ee:00:00:0a:21", "10.0.99.91", "tv-lobby.demo.lan", ACCESS_2, "Gi0/5", 4.0),
    ("08:8a:f1:00:0a:22", "10.0.99.92", "ap-lobby.demo.lan", ACCESS_2, "Gi0/5", 8.0),
    ("08:8a:f1:00:0a:23", "10.0.99.93", "ap-hall.demo.lan", ACCESS_2, "Gi0/5", 6.0),
]

# Devices nobody has seen for longer than host_grace_hours (v0.8.7): an
# archive the list keeps folded, newest first. (mac, name, switch, port,
# days since anything saw it) — under host_retention_days, or the start
# would delete them.
GONE_HOSTS = [
    ("00:ee:00:00:0c:01", "nb-guest.demo.lan", ACCESS_4, "Gi0/9", 2.5),
    ("00:ee:00:00:0c:02", "", ACCESS_4, "Gi0/10", 4.0),
    ("08:8a:f1:00:0c:03", "ap-old-wing.demo.lan", ACCESS_2, "Gi0/8", 6.0),
    ("00:ee:00:00:0c:04", "", "10.0.0.21", "Gi0/12", 9.0),
    ("b2:1a:7c:00:0c:05", "", "10.0.0.21", "Gi0/13", 13.0),
]

# Seen in ARP hours ago, their address gone since (v0.8.8):
# (mac, name, switch, port, days since a switch saw it, hours since ARP)
ARP_GONE_HOSTS = [
    ("00:ee:00:00:0d:01", "", ACCESS_4, "Gi0/11", 8.0, 3.0),
    ("00:ee:00:00:0d:02", "lab-pc-7.demo.lan", ACCESS_2, "Gi0/9", 5.0, 7.0),
    ("00:ee:00:00:0d:03", "", "10.0.0.21", "Gi0/14", 11.0, 26.0),
]

# Answered ping hours ago, holding no address since (v0.8.9): the same
# shape as ARP_GONE_HOSTS
PING_GONE_HOSTS = [
    ("00:ee:00:00:0e:01", "printer-old.demo.lan", ACCESS_4, "Gi0/12", 6.0, 2.0),
]

# Devices ARP knows but no switch port ever showed — a subnet behind a
# router, exactly what hides real segments from an L2 map
UNLOCATED_HOSTS = [
    ("00:ee:00:00:0b:01", "10.4.23.14", "audit-220.demo.lan"),
    ("00:ee:00:00:0b:02", "10.4.23.51", "cam-hall.demo.lan"),
]


def _seed_old_copies(db: Database, now: float) -> None:
    """Records an older version confirmed: copies of the camera's
    address, no IP, a poll or two each, last seen over the last few
    hours. It drew them as an offline group of their own on the port."""
    for n, mac in enumerate(_old_copies()):
        seen = now - (n + 1) * 1800
        db.seed_host(
            mac, CORRUPT_SWITCH, f"Gi0/{CORRUPT_PORT}", 8,
            first_seen=seen - 600, last_seen=seen, seen_count=2,
        )


def _seed_offmap_hosts(db: Database, now: float) -> None:
    """Hosts last seen hours ago (grace window) and ARP-only devices."""
    # The inventory has seen this one on a real access port. From the
    # next scan on it must be drawn there and not on the core's trunk,
    # however long it stays quiet.
    db.upsert_hosts([{
        "mac": REMEMBERED_MAC, "switch": REMEMBERED_SWITCH,
        "port": REMEMBERED_PORT, "vlan": 8,
    }])
    db.upsert_hosts([
        {"mac": mac, "switch": switch, "port": port, "vlan": 8}
        for mac, _ip, _name, switch, port, _hours in STALE_HOSTS
    ])
    for mac, ip, name, _switch, _port, hours in STALE_HOSTS:
        db.set_ips({mac: ip})
        db.set_name(mac, name)
        db.set_last_seen(mac, now - hours * 3600)
        db.set_ping_state(mac, up=False, last_ok=now - hours * 3600)
    for mac, ip, name in UNLOCATED_HOSTS:
        db.set_ips({mac: ip}, create_missing=True)
        db.set_name(mac, name)
        db.set_ping_state(mac, up=True, last_ok=now)
    # nobody has seen these for days: "Not seen for a while" (v0.8.7)
    for mac, name, switch, port, days in GONE_HOSTS:
        seen = now - days * 86400
        db.seed_host(mac, switch, port, 8, first_seen=now - 40 * 86400,
                     last_seen=seen, seen_count=30)
        if name:
            db.set_name(mac, name)
    # in ARP hours ago, and holding no address since: it went to another
    # MAC or was not confirmed. Not presence (v0.8.8) — these are in
    # "Not seen for a while" too, saying why their date is fresh
    for n, (mac, name, switch, port, days, hours) in enumerate(ARP_GONE_HOSTS):
        db.seed_host(mac, switch, port, 8, first_seen=now - 40 * 86400,
                     last_seen=now - days * 86400, seen_count=30)
        if name:
            db.set_name(mac, name)
        db.set_last_arp(mac, now - hours * 3600)
        if n < 2:
            db.add_event(now - hours * 3600 + 600, "ip_released", mac,
                         f"10.0.99.{140 + n} not confirmed by ARP for 6 h")
    # answered ping hours ago — at an address that is somebody else's
    # now: not presence either (v0.8.9)
    for mac, name, switch, port, days, hours in PING_GONE_HOSTS:
        db.seed_host(mac, switch, port, 8, first_seen=now - 40 * 86400,
                     last_seen=now - days * 86400, seen_count=30)
        if name:
            db.set_name(mac, name)
        db.set_ping_state(mac, up=False, last_ok=now - hours * 3600)


_ping_cycle = 0
RECOVER_AFTER = 8    # ping cycles until the recovering host answers again
MASS_DOWN_AT = 12    # all hosts behind the pseudo-switch port go silent
MASS_PARTLY_AT = 16  # one of them answers again: the alarm's text says
                     # who is still silent, in place (v0.8.9)
MASS_RECOVER_AT = 20 # most of them answer again -> port_hosts_down clears
MASS_PORT = ("10.0.0.22", "Gi0/5")  # the port with the unmanaged switch


def demo_router_ports() -> dict[str, dict[int, PortInfo]]:
    """Virtual router interfaces for demo traffic history and sparklines."""
    return {
        LAG_ROUTER_IP: {
            1: PortInfo(if_index=1, name="ether1", oper_up=False, speed_mbps=1000, is_physical=True),
            4: PortInfo(if_index=4, name="ether4", oper_up=True, speed_mbps=1000, is_physical=True),
            5: PortInfo(if_index=5, name="ether5", oper_up=True, speed_mbps=1000, is_physical=True),
            10: PortInfo(if_index=10, name="bond1", oper_up=True, speed_mbps=2000, is_physical=False),
        },
        ROUTER_IPS[0]: {
            1: PortInfo(if_index=1, name="ether1", oper_up=True, speed_mbps=1000, is_physical=True),
            2: PortInfo(if_index=2, name="ether2", oper_up=True, speed_mbps=1000, is_physical=True),
        },
    }


def seed_traffic_history(db: Database, now: float | None = None) -> None:
    """Populate deterministic 30d/7d/24h traffic history for demo mode.

    Includes an intentional 15-minute gap on core-sw Po1 / Gi0/2 (~2h ago)
    and single-direction `tx=None` samples on NO_OUT_OCTETS_SWITCH so charts
    demonstrate honest gaps and independent directions out of the box.
    """
    if db.traffic_extent()["raw"] > 0:
        return
    ts_now = int(time.time() if now is None else now)
    ts_now = (ts_now // 60) * 60
    rng = random.Random(901)

    switches = demo_network(advance=False)
    routers = demo_router_ports()
    series_meta: list[tuple[str, str, int, float, float, bool]] = []
    # (device_ip, port_name, speed_mbps, base_rx_mbps, base_tx_mbps, tx_silent)
    for sw in switches:
        tx_silent = sw.ip == DemoCounters.NO_OUT_OCTETS_SWITCH
        # Real and synthetic LAG aggregates
        if LAG_IFINDEX in sw.ports:
            series_meta.append((sw.ip, sw.ports[LAG_IFINDEX].name, 2000, 420.0, 260.0, tx_silent))
        for bp in sw.lag_groups:
            agg_p = sw.ports.get(-bp)
            if agg_p is not None:
                series_meta.append((sw.ip, agg_p.name, 2000, 280.0, 170.0, tx_silent))
        # Representative active physical ports (uplinks + first few active)
        picked = 0
        for p in sorted(sw.ports.values(), key=lambda item: item.if_index):
            if not p.is_physical or not p.oper_up:
                continue
            if picked < 4 or p.if_index in (2, 3, 21, 22, 24, 25, 26):
                scale = 180.0 if p.if_index in (2, 21, 22, 24, 25, 26) else 35.0
                series_meta.append((
                    sw.ip,
                    p.name or str(p.if_index),
                    p.speed_mbps or 1000,
                    scale * rng.uniform(0.5, 1.3),
                    scale * rng.uniform(0.3, 0.9),
                    tx_silent,
                ))
                picked += 1
    for r_ip, r_ports in routers.items():
        for p in r_ports.values():
            if not p.oper_up:
                continue
            scale = 520.0 if not p.is_physical else 240.0
            series_meta.append((
                r_ip, p.name, p.speed_mbps or 1000,
                scale * rng.uniform(0.6, 1.2),
                scale * rng.uniform(0.4, 0.9),
                False,
            ))

    # Deduplicate (device_ip, port)
    seen_pairs: set[tuple[str, str]] = set()
    targets = []
    for item in series_meta:
        pair = (item[0], item[1])
        if pair not in seen_pairs:
            seen_pairs.add(pair)
            targets.append(item)

    gap_targets = {
        ("10.0.0.10", "Po1"),
        ("10.0.0.10", "Gi0/2"),
        ("10.0.0.21", "Po1"),
    }
    gap_start = ts_now - 2 * 3600
    gap_end = gap_start + 15 * 60

    def _wave(ts_val: int, base_rx: float, base_tx: float, jitter: float) -> tuple[int, int]:
        hour = ((ts_val // 3600) % 24)
        diurnal = 0.35 + 0.65 * max(0.0, math.sin((hour - 6) / 14.0 * math.pi))
        rx_m = max(0.2, base_rx * diurnal * (1.0 + jitter))
        tx_m = max(0.2, base_tx * diurnal * (1.0 - jitter * 0.6))
        return int(rx_m * 1_000_000), int(tx_m * 1_000_000)

    raw_rows = []
    m5_rows = []
    h1_rows = []

    raw_since_fine = ts_now - 2 * 3600
    raw_since = ts_now - 24 * 3600
    m5_since = ((ts_now - 7 * 86400) // 300) * 300
    h1_since = ((ts_now - 30 * 86400) // 3600) * 3600

    for dev_ip, p_name, speed_mbps, base_rx, base_tx, tx_silent in targets:
        cap = int(speed_mbps * 1_000_000 * 0.95)
        in_gap_set = (dev_ip, p_name) in gap_targets

        # Raw 24h: 300s step for 2..24h ago, 60s step for last 2h
        ts = (raw_since // 300) * 300
        while ts < raw_since_fine:
            if not (in_gap_set and gap_start <= ts < gap_end):
                rx, tx = _wave(ts, base_rx, base_tx, rng.gauss(0.0, 0.14))
                rx = min(rx, cap)
                tx_v = None if tx_silent else min(tx, cap)
                raw_rows.append((dev_ip, p_name, ts, rx, tx_v))
            ts += 300
        ts = (raw_since_fine // 60) * 60
        while ts <= ts_now:
            if not (in_gap_set and gap_start <= ts < gap_end):
                rx, tx = _wave(ts, base_rx, base_tx, rng.gauss(0.0, 0.12))
                rx = min(rx, cap)
                tx_v = None if tx_silent else min(tx, cap)
                raw_rows.append((dev_ip, p_name, ts, rx, tx_v))
            ts += 60

        # 5-minute rollups for 7d
        ts = m5_since
        while ts <= ts_now:
            if not (in_gap_set and gap_start <= ts < gap_end):
                rx, tx = _wave(ts, base_rx, base_tx, rng.gauss(0.0, 0.15))
                rx = min(rx, cap)
                rx_peak = min(int(rx * rng.uniform(1.12, 1.48)), cap)
                cnt = 5
                if tx_silent:
                    tx_sum = tx_cnt = 0
                    tx_peak = None
                else:
                    tx = min(tx, cap)
                    tx_sum = tx * cnt
                    tx_cnt = cnt
                    tx_peak = min(int(tx * rng.uniform(1.1, 1.45)), cap)
                m5_rows.append((
                    300, dev_ip, p_name, ts,
                    rx * cnt, cnt, rx_peak,
                    tx_sum, tx_cnt, tx_peak,
                ))
            ts += 300

        # 1-hour rollups for 30d
        ts = h1_since
        while ts <= ts_now:
            rx, tx = _wave(ts, base_rx, base_tx, rng.gauss(0.0, 0.18))
            rx = min(rx, cap)
            rx_peak = min(int(rx * rng.uniform(1.22, 1.65)), cap)
            cnt = 60
            if tx_silent:
                tx_sum = tx_cnt = 0
                tx_peak = None
            else:
                tx = min(tx, cap)
                tx_sum = tx * cnt
                tx_cnt = cnt
                tx_peak = min(int(tx * rng.uniform(1.2, 1.6)), cap)
            h1_rows.append((
                3600, dev_ip, p_name, ts,
                rx * cnt, cnt, rx_peak,
                tx_sum, tx_cnt, tx_peak,
            ))
            ts += 3600

    db.seed_traffic_raw_batch(raw_rows)
    db.seed_traffic_rollup_batch(m5_rows)
    db.seed_traffic_rollup_batch(h1_rows)


def ping_results(db: Database) -> dict[str, bool]:
    """One demo ping cycle: mac -> replied.

    Two hosts are down (host_down raises after 3 cycles); one of them
    recovers at cycle RECOVER_AFTER, demonstrating the CLEARED path.
    At MASS_DOWN_AT every host behind the pseudo-switch port stops
    answering at once -> a single port_hosts_down alarm; at
    MASS_PARTLY_AT one of them answers again, not half yet -> the
    alarm stands and its text says who is still silent; at
    MASS_RECOVER_AT most of them come back -> the alarm clears.
    """
    global _ping_cycle
    _ping_cycle += 1
    now = time.time()
    if _recover_mac and _ping_cycle >= RECOVER_AFTER:
        db.set_ping_state(_recover_mac, up=True, last_ok=now)
    if _flap_mac:
        # 3 cycles silent, 1 cycle up: host_down raises and clears over
        # and over -> flap damping mutes it after the 3rd raise
        flap_up = _ping_cycle % 4 == 0
        row = db.hosts_by_mac().get(_flap_mac, {})
        db.set_ping_state(
            _flap_mac, up=flap_up,
            last_ok=now if flap_up else row.get("last_ping_ok", 0),
        )

    rows = db.hosts_by_mac()
    mass_macs = sorted(
        mac for mac, row in rows.items()
        if (row["switch_ip"], row["port"]) == MASS_PORT and row["ip"]
    )
    if _ping_cycle == MASS_DOWN_AT:
        for mac in mass_macs:
            db.set_ping_state(mac, up=False, last_ok=now)
    elif _ping_cycle == MASS_PARTLY_AT and mass_macs:
        db.set_ping_state(mass_macs[0], up=True, last_ok=now)
    elif _ping_cycle == MASS_RECOVER_AT:
        for mac in mass_macs[: max(1, len(mass_macs) * 2 // 3)]:
            db.set_ping_state(mac, up=True, last_ok=now)

    db.touch_ping_ok(now)
    return {
        mac: bool(row["ping_up"])
        for mac, row in db.hosts_by_mac().items()
        if row["ip"]
    }


class DemoCounters:
    """Synthetic raw counter samples for the demo network.

    Every active physical port carries a smooth random traffic curve
    (a bounded random walk); one port accumulates damaged frames
    (-> port_errors) and another one accumulates discards without a
    single error (-> port_discards, info, syslog only), so the split
    between the two alarms is visible side by side.

    One switch answers for the inbound octets and not for the outbound
    ones, the way a DGS-1210 Rev.F1 does. Its "Out, Mbit/s" column must
    read "\u2014" and raise nothing — before v0.6.4 it read 0.0 on a
    trunk carrying traffic in both directions.

    Another stops answering partway through the inbound octets and is
    picked back up from where it stopped, which is what happens on a
    switch with many interfaces: every value is there, and the column
    report says the walk had to be resumed to get them. A third
    reaches the end of its retry budget still short of four ports and
    fills them in one GET at a time. Packet counters
    are derived from the traffic, which gives the error-ratio rule
    something real to work with. Real Sample objects are produced so
    the whole delta pipeline in CounterStore is exercised, not
    bypassed.
    """

    # The agent that does not implement ifHCOutOctets and answers
    # nothing on the 32-bit fallback either: an unknown column, not a
    # zero one
    NO_OUT_OCTETS_SWITCH = "10.0.0.23"  # access-sw-3
    # its walk of ifHCInOctets gives out mid-table and is resumed
    RESUMED_WALK_SWITCH = "10.0.0.21"   # access-sw-1
    # and this one is still four ports short afterwards
    GAP_FILLED_SWITCH = "10.0.0.22"     # access-sw-2
    ERROR_SWITCH = "10.0.0.22"  # access-sw-2
    ERROR_PORT = 3              # Gi0/3: damaged frames
    DISCARD_PORT = 4            # Gi0/4: filtering, no errors at all
    # access-sw-1 Gi0/11 is the garbling transmitter: the same fault
    # the invented MAC addresses come from, so the corruption alarm
    # goes critical. Inbound only — the device sends the damage, the
    # switch's own frames arrive intact.
    CORRUPT_ERROR = (CORRUPT_SWITCH, CORRUPT_PORT)
    AVG_FRAME_BYTES = 800       # to turn octets into packet counters
    # One member of the core—ray1 LACP (the same physical cable seen
    # from both ends) flaps on a timer -> lag_degraded raise and clear,
    # edge label drops to "LACP 1×1 Gbit/s (1/2)"
    LAG_FLAP = {"10.0.0.10": 25, "10.0.0.21": 26}
    FLAP_PERIOD = 6  # counter cycles down, then the same up
    # A port whose link changes state on EVERY cycle: within a few
    # minutes it passes thresholds.flaps_per_window -> port_flapping
    LINK_FLAP = (FLAP_SWITCH, FLAP_PORT)

    def __init__(self):
        self._rng = random.Random(11)
        self._rates: dict[tuple[str, int], list[float]] = {}   # [in, out] Mbit/s
        self._totals: dict[tuple[str, int], list[int]] = {}    # running counters
        self._last_ts: float | None = None
        self._last_router_ts: float | None = None
        self._cycle = 0

    def sample(self, switches: list[SwitchData]) -> dict[str, dict[int, Sample]]:
        now = time.time()
        dt = now - self._last_ts if self._last_ts else 60.0
        self._last_ts = now
        self._cycle += 1
        member_down = (self._cycle // self.FLAP_PERIOD) % 2 == 1
        out: dict[str, dict[int, Sample]] = {}
        for sw in switches:
            flap_port = self.LAG_FLAP.get(sw.ip)
            if flap_port in sw.ports:
                sw.ports[flap_port].oper_up = not member_down
            link_flap = (
                self.LINK_FLAP[1] if sw.ip == self.LINK_FLAP[0] else None
            )
            if link_flap in sw.ports:
                sw.ports[link_flap].oper_up = self._cycle % 2 == 0
                # ifLastChange moves with every transition, which is
                # what lets the tracker count a bounce it never saw
                sw.ports[link_flap].last_change = self._cycle * 6000
            samples: dict[int, Sample] = {}
            for p in sw.ports.values():
                # the flapping port keeps reporting while it is down:
                # a real agent does the same, and ifLastChange is the
                # whole point of polling it
                if not p.is_physical or (
                    not p.oper_up and p.if_index != link_flap
                ):
                    continue
                key = (sw.ip, p.if_index)
                rate = self._rates.setdefault(
                    key, [self._rng.uniform(1, 60), self._rng.uniform(1, 30)]
                )
                for i in (0, 1):
                    step = self._rng.gauss(0, rate[i] * 0.15 + 0.5)
                    rate[i] = min(max(rate[i] + step, 0.2), 900.0)
                # kept as floats and truncated only when a sample is
                # emitted, so the rates come out right at any interval
                tot = self._totals.setdefault(key, [0.0] * 8)
                d_in = rate[0] * 1e6 / 8 * dt   # octets
                d_out = rate[1] * 1e6 / 8 * dt
                tot[0] += d_in
                tot[1] += d_out
                tot[6] += d_in / self.AVG_FRAME_BYTES   # in packets
                tot[7] += d_out / self.AVG_FRAME_BYTES  # out packets
                if (sw.ip, p.if_index) == self.CORRUPT_ERROR and self._cycle >= 2:
                    tot[2] += 34 * dt / 60
                if sw.ip == self.ERROR_SWITCH and self._cycle >= 2:
                    if p.if_index == self.ERROR_PORT:
                        # 120 damaged frames a minute, split in/out:
                        # over the 5/min threshold and ~0.05% of this
                        # port's frames, so both error rules agree
                        tot[2] += 90 * dt / 60
                        tot[3] += 30 * dt / 60
                    elif p.if_index == self.DISCARD_PORT:
                        # a port that filters a lot and breaks nothing
                        tot[4] += 600 * dt / 60
                silent_out = sw.ip == self.NO_OUT_OCTETS_SWITCH
                samples[p.if_index] = Sample(
                    ts=now,
                    in_octets=int(tot[0]),
                    out_octets=None if silent_out else int(tot[1]),
                    in_errors=int(tot[2]), out_errors=int(tot[3]),
                    in_discards=int(tot[4]), out_discards=int(tot[5]),
                    in_pkts=int(tot[6]),
                    out_pkts=None if silent_out else int(tot[7]),
                    last_change=p.last_change,
                )
            out[sw.ip] = samples
        return out

    def sample_routers(
        self, router_ports: dict[str, dict[int, PortInfo]]
    ) -> dict[str, dict[int, Sample]]:
        """Synthetic octet counter samples for virtual demo routers."""
        now = time.time()
        dt = (
            max(now - self._last_router_ts, 1.0)
            if self._last_router_ts is not None
            else 60.0
        )
        self._last_router_ts = now
        out: dict[str, dict[int, Sample]] = {}
        for r_ip, ports in router_ports.items():
            samples: dict[int, Sample] = {}
            for p in ports.values():
                if not p.oper_up:
                    continue
                key = (r_ip, p.if_index)
                base = 350.0 if not p.is_physical else 180.0
                rate = self._rates.setdefault(
                    key, [base * self._rng.uniform(0.6, 1.2), base * self._rng.uniform(0.4, 0.9)]
                )
                for i in (0, 1):
                    step = self._rng.gauss(0, rate[i] * 0.1 + 1.0)
                    cap = (p.speed_mbps or 1000) * 0.9
                    rate[i] = min(max(rate[i] + step, 1.0), cap)
                tot = self._totals.setdefault(key, [0.0, 0.0])
                tot[0] += rate[0] * 1e6 / 8 * dt
                tot[1] += rate[1] * 1e6 / 8 * dt
                samples[p.if_index] = Sample(
                    ts=now,
                    in_octets=int(tot[0]),
                    out_octets=int(tot[1]),
                )
            out[r_ip] = samples
        return out

    def loop_detection(self, sw: SwitchData) -> LoopDetectionData:
        """What the vendor's loop-detection branch would return here.

        Three cases, because all three exist on the real network:
        a switch that reports loop detection and is fine, a switch that
        reports it switched off globally, and a model that answers
        nothing at all and must therefore claim nothing.

        The rows go through the real parser (`judge_port`, `map_ports`),
        so the demo exercises the rule "the normal value is known,
        everything else is a loop" rather than a copy of it.
        """
        profile = BUILTIN_PROFILES[0]  # dlink-1210
        data = LoopDetectionData(sys_object_id=sw.sys_object_id)
        if sw.ip == NO_PROFILE_SWITCH:
            return data  # supported stays False: an honest "no data"
        data.supported = True
        data.profile = profile.name
        data.matched_by = "sysObjectID"
        data.root = profile.roots[LOOP_SYS_OBJECT_ID]
        data.enabled = sw.ip not in (LBD_OFF_SWITCH, LBD_OFF_STP_SWITCH)
        data.mode = 1        # port-based
        data.interval = 5
        data.recover_time = 300
        excluded = LBD_EXCLUDED.get(sw.ip, set())
        looped = (
            sw.ip == LOOP_SWITCH and self._cycle >= 2
        )
        rows: dict[int, LoopPortState] = {}
        for p in sorted(sw.ports.values(), key=lambda p: p.if_index):
            if not p.is_physical or p.if_index <= 0:
                continue
            status = (
                LOOP_STATUS_RAW
                if looped and p.if_index == LOOP_PORT else "1"
            )
            rows[p.if_index] = judge_port(
                LoopPortState(
                    port=p.if_index,
                    lbd_enabled=p.if_index not in excluded,
                    status_raw=status,
                ),
                profile.normal,
            )
        data.rows = len(rows)
        physical = {
            p.if_index for p in sw.ports.values()
            if p.is_physical and p.if_index > 0
        }
        data.ports, data.unmapped, data.index_mismatch = map_ports(
            rows, physical
        )
        return data

    def columns(self, ip: str) -> dict[str, ColumnStatus]:
        """What a real poll of this switch would report per column."""
        report = {
            name: ColumnStatus(oid=oid, rows=26)
            for name, oid in (
                ("in_octets", "1.3.6.1.2.1.31.1.1.1.6"),
                ("out_octets", "1.3.6.1.2.1.31.1.1.1.10"),
                ("in_errors", "1.3.6.1.2.1.2.2.1.14"),
                ("out_errors", "1.3.6.1.2.1.2.2.1.20"),
                ("in_discards", "1.3.6.1.2.1.2.2.1.13"),
                ("out_discards", "1.3.6.1.2.1.2.2.1.19"),
            )
        }
        if ip == self.NO_OUT_OCTETS_SWITCH:
            report["out_octets"] = ColumnStatus(
                oid="1.3.6.1.2.1.2.2.1.16", rows=0
            )
        if ip == self.RESUMED_WALK_SWITCH:
            # broke at row 18 and was picked back up: nothing is
            # missing, but the report says what it took
            report["in_octets"] = ColumnStatus(
                oid="1.3.6.1.2.1.31.1.1.1.6", rows=26, resumes=1
            )
        if ip == self.GAP_FILLED_SWITCH:
            report["in_octets"] = ColumnStatus(
                oid="1.3.6.1.2.1.31.1.1.1.6", rows=22, resumes=2,
                truncated=True, last_oid="1.3.6.1.2.1.31.1.1.1.6.22",
                error="No SNMP response received before timeout",
                gaps_filled=4, filled_by="1.3.6.1.2.1.2.2.1.10",
            )
        return report


# ---------- the node menu's ping and traceroute ----------

async def fake_probe(argv: list[str], answers: bool) -> tuple[int, str, bool]:
    """What ping or traceroute would print, for an address that does
    not exist.

    The demo's addresses are invented, and 10.0.0.x is exactly what a
    real network next to the demo may be using: running the real tools
    would probe somebody's actual devices. A device answers here when
    the demo's own monitoring says it does, so the panel's two sources
    — this probe and the continuous ping — agree the way they would on
    a real network.
    """
    ip = argv[-1]
    rng = random.Random(ip)
    if argv[0] == "ping":
        await asyncio.sleep(1.5 + rng.random())
        head = f"PING {ip} ({ip}) 56(84) bytes of data.\n"
        if not answers:
            return 1, head + (
                f"\n--- {ip} ping statistics ---\n"
                "4 packets transmitted, 0 received, 100% packet loss, "
                "time 3066ms\n"
            ), False
        times = [round(0.3 + rng.random() * 1.5, 3) for _ in range(4)]
        lines = "".join(
            f"64 bytes from {ip}: icmp_seq={n + 1} ttl=64 time={t} ms\n"
            for n, t in enumerate(times)
        )
        return 0, head + lines + (
            f"\n--- {ip} ping statistics ---\n"
            "4 packets transmitted, 4 received, 0% packet loss, time 3004ms\n"
            f"rtt min/avg/max/mdev = {min(times)}/"
            f"{round(sum(times) / 4, 3)}/{max(times)}/0.210 ms\n"
        ), False
    await asyncio.sleep(3 + rng.random() * 2)
    hops = [f"traceroute to {ip} ({ip}), 20 hops max, 60 byte packets"]
    hops.append(f" 1  10.0.0.10  {round(0.4 + rng.random(), 3)} ms")
    hops.append(
        f" 2  {ip}  {round(0.8 + rng.random(), 3)} ms" if answers
        else " 2  *\n 3  *\n 4  *"
    )
    return 0, "\n".join(hops) + "\n", False
