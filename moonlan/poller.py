"""The poller: everything that asks the network (v0.8.14).

The SNMP collector and the lock per switch, the scan within its budget
and the readings restored after a restart, the routers' ARP and
identity, ping, the counters and what they say about loops and flaps —
one function per cycle — and _build_map, which turns a scan into the
map with the helpers of mapping/. Moved out of server.py word for word,
the fourth stage of taking it apart (docs/ARCHITECTURE.md). The state
is read as rt.X when they run; what they keep between runs — the
collector, the locks, what was last said — are fields of rt that
server.py fills with the rest. Nothing here imports moonlan.server.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time

from . import counters, demo, loopdetect, pinger, traffic
from .derived import (
    effective_monitored,
    lag_groups,
    sum_known,
    configured_switches,
)
from .housekeeping import TRAFFIC_PURGE_SECONDS, purge_traffic
from .mapping import build
from .routers import RouterIdentity
from .runtime import rt
from .snmp_collector import (
    READING_FORMAT,
    STATE_FRESH,
    STATE_NEVER,
    STATE_OVER_BUDGET,
    STATE_RESTORED,
    STATE_UNREACHABLE,
    OverBudget,
    SnmpCollector,
    SwitchData,
)
from .topology import port_name

log = logging.getLogger("moonlan")


def loop_profiles() -> list:
    if rt._loop_profiles is None:
        extra, problems = loopdetect.parse_profiles(
            rt.config.loop_detection.profiles
        )
        for problem in problems:
            log.warning("config.yaml loop_detection.profiles: %s", problem)
        rt._loop_profiles = loopdetect.merge_profiles(
            loopdetect.BUILTIN_PROFILES, extra
        )
        log.info(
            "Loop detection profiles: %s",
            ", ".join(p.name for p in rt._loop_profiles),
        )
    return rt._loop_profiles


def host_lock(ip: str) -> asyncio.Lock:
    lock = rt._host_locks.get(ip)
    if lock is None:
        lock = rt._host_locks[ip] = asyncio.Lock()
    return lock


def get_collector() -> SnmpCollector:
    if rt._collector is None:
        rt._collector = SnmpCollector(
            community=rt.config.snmp.community,
            timeout=rt.config.snmp.timeout,
            retries=rt.config.snmp.retries,
            retries_on_break=rt.config.snmp.retries_on_break,
            per_host={**rt.config.router_snmp, **rt.config.switch_snmp},
            dead_oid_strikes=rt.config.snmp.dead_oid_strikes,
            dead_oid_cooldown_scans=rt.config.snmp.dead_oid_cooldown_scans,
            default_snmp=rt.config.host_snmp(""),
        )
    return rt._collector


async def _collect_locked(collector: SnmpCollector, ip: str) -> SwitchData:
    """A full poll, holding this switch's lock for its duration."""
    async with host_lock(ip):
        return await collector.collect(ip)


async def _collect_within_budget(
    collector: SnmpCollector, ip: str, budget: float
) -> SwitchData | OverBudget:
    """A full poll, or OverBudget when it ran past its budget.

    `snmp.timeout` bounds one request. A poll is a dozen walks of a
    dozen requests each, so an agent that answers everything slowly
    stays inside every single timeout and still takes eight minutes —
    and `gather` waits for the last one. Nothing here makes that agent
    faster; it only stops it from deciding when the rest of the
    network gets its map.
    """
    started = time.monotonic()
    started_at = time.time()
    try:
        data = await asyncio.wait_for(
            _collect_locked(collector, ip), budget
        )
        # How long a complete poll really takes, so budgets can be set
        # from measurements instead of guesses
        data.poll_seconds = time.monotonic() - started
        if data.reachable and hasattr(collector, "slowest_walks"):
            rt.poll_report[ip] = {
                "cut_at": None, "slowest_walks": collector.slowest_walks(ip),
            }
        return data
    except asyncio.TimeoutError:
        # Where the time went (v0.8.8): read before anything else can
        # take this host, while the cancelled walk is still "running"
        cut = collector.poll_cut(ip) if hasattr(collector, "poll_cut") else None
        walks = (
            collector.slowest_walks(ip)
            if hasattr(collector, "slowest_walks") else []
        )
        log.warning(
            "%s did not finish its poll within the %.0f s budget (gave up "
            "after %.0f s) — it is left out of this scan, which is not the "
            "same as not answering: see snmp.host_budget_seconds%s",
            ip, budget, time.monotonic() - started, _cut_words(cut),
        )
        if cut is not None:
            rt.poll_report[ip] = {"cut_at": cut, "slowest_walks": walks}
        answered_at = getattr(collector, "answered_at", {}).get(ip, 0.0)
        return OverBudget(
            True if answered_at >= started_at else None, cut=cut, walks=walks,
        )
    finally:
        rt.state.host_polled()


def _cut_words(cut: dict | None) -> str:
    """"… cut in the walk of X" — the tail of the over-budget WARNING."""
    if not cut:
        return ""
    name = f" ({cut['name']})" if cut.get("name") else ""
    if cut.get("in_walk"):
        return (
            f"; cut in the walk of {cut['oid']}{name} after {cut['rows']} "
            f"row(s) and {cut['seconds']:.1f} s"
        )
    if cut.get("oid"):
        return (
            f"; cut between walks; the last finished was {cut['oid']}{name} "
            f"({cut['seconds']:.1f} s)"
        )
    return "; cut before its first walk"


def _counters_wait_budget() -> float:
    """How long a counters cycle waits for a switch the scan is holding.

    Long enough to outlast a normal scan of one host, short enough that
    cycles never pile up: half an interval, capped at twenty seconds.
    """
    return min(max(rt.config.counters_interval_seconds, 2) / 2, 20)


def _ports_needing_speed(sw: SwitchData, oper: dict[int, bool]) -> list[int]:
    """Positive ifIndexes that just came up or are up with unknown/zero speed."""
    aggregates = {agg for agg in sw.lag_members.values() if agg > 0}
    lag_member_set = {m for members in lag_groups(sw).values() for m in members}
    needed: set[int] = set()
    for if_index, up in oper.items():
        if not up or if_index <= 0:
            continue
        port = sw.ports.get(if_index)
        if port is None or (not port.is_physical and if_index not in aggregates):
            continue
        if not port.oper_up or port.speed_mbps <= 0:
            needed.add(if_index)
            agg = sw.lag_members.get(if_index)
            if agg and agg > 0 and agg in sw.ports:
                needed.add(agg)
    return sorted(needed, key=lambda idx: (idx not in lag_member_set and idx not in aggregates, idx))


async def _counters_locked(collector: SnmpCollector, ip: str):
    """A counters poll, waiting briefly if the scan holds this switch.

    Giving up the moment the lock was taken had a consequence nobody
    intended: a scan holds a host for as long as its budget allows, so
    any budget of two intervals or more guaranteed that this host
    missed cycles — and before v0.6.13 a missed cycle meant its whole
    panel went to dashes. A short wait catches the common case where
    the scan is nearly done with it.

    Queueing indefinitely is still not an option: cycles would pile up
    behind a slow host. Past the wait it is skipped, as before, and
    says so.
    """
    lock = host_lock(ip)
    wait = _counters_wait_budget()
    try:
        await asyncio.wait_for(lock.acquire(), wait)
    except asyncio.TimeoutError:
        log.info(
            "%s is still busy with the topology scan after %.0f s — "
            "skipping this counters cycle rather than queueing behind it. "
            "Its rates stay on the panel with their age; a poll budget at "
            "or above twice counters_interval_seconds makes this happen "
            "after every scan.", ip, wait,
        )
        return {}, {}, {}, None
    try:
        sw = rt.switch_data.get(ip)
        # The interface table from the last scan: without it a truncated
        # column has no way of knowing which ports it failed to reach.
        # Real interfaces only — a negative ifIndex is one of our own
        # synthetic aggregates, which SNMP has never heard of.
        expected = (
            {p.if_index for p in sw.ports.values() if p.if_index > 0}
            if sw else None
        )
        samples, oper, columns = await counters.collect_samples(
            collector, ip, expected
        )
        sw = rt.switch_data.get(ip)
        if sw is not None and oper:
            need_speed = _ports_needing_speed(sw, oper)
            refreshed = (
                await counters.collect_port_speeds(collector, ip, need_speed)
                if need_speed else {}
            )
            sw = rt.switch_data.get(ip)
            if sw is not None:
                for if_index, up in oper.items():
                    port = sw.ports.get(if_index)
                    if port is not None:
                        port.oper_up = up
                for if_index, speed in refreshed.items():
                    port = sw.ports.get(if_index)
                    if port is not None and speed > 0:
                        port.speed_mbps = speed
        # Loop detection rides this cycle rather than the ten-minute
        # scan: a loop is an incident, and one walk of a small vendor
        # branch is what it costs to hear about it within a minute.
        loop = None
        if rt.config.loop_detection.enabled and sw is not None:
            loop = await loopdetect.collect_loop_detection(
                collector, ip, sw.ports, loop_profiles(),
                sys_object_id=sw.sys_object_id,
            )
        return samples, oper, columns, loop
    finally:
        lock.release()


def _settle(ip: str, result, now: float) -> SwitchData:
    """This scan's outcome for one switch, as what the map is drawn from.

    A full poll is fresh. Anything else keeps the last full reading
    there is — this process's, or the one restored from the database —
    marked with why: over budget, or not answering. With no reading
    anywhere it is `never`: a node with nothing on it, still a node.
    The reading object is the same one every time, so a switch that
    goes from late to silent keeps its data and its loop detection.
    """
    previous = rt.switch_data.get(ip)
    # a full reading of some age: fresh, over budget, silent or restored
    reading = previous if previous is not None and previous.reachable else None
    if isinstance(result, SwitchData) and result.reachable:
        rt.readings_from_database.discard(ip)
        result.state = STATE_FRESH
        result.answered = True
        result.over_budget = False
        result.over_budget_scans = 0
        result.down_since = 0.0
        return result
    if isinstance(result, OverBudget) or result is None:
        # Not an answer, and not a silence either: the last reading that
        # did arrive is kept and dated, so the branch behind this switch
        # stays on the map instead of vanishing every cycle. A switch
        # that has never been read in full still counts its streak: it
        # is further from fine than one whose data is merely old.
        answered = result.answered if isinstance(result, OverBudget) else None
        streak = previous.over_budget_scans + 1 if previous else 1
        target = reading or SwitchData(ip=ip, state=STATE_NEVER)
        if reading is None:
            target.state = STATE_NEVER
        else:
            target.state = STATE_OVER_BUDGET
        target.over_budget = True
        target.over_budget_scans = streak
        target.answered = answered
        target.down_since = 0.0
        return target
    # It did not answer — or the poll raised, which is not an answer
    # either. The reading stays on the map, marked; switch_down goes by
    # `answered`, not by what is drawn.
    since = previous.down_since if previous and previous.down_since else now
    target = reading or SwitchData(ip=ip)
    target.state = STATE_UNREACHABLE if reading is not None else STATE_NEVER
    target.answered = False
    target.over_budget = False
    target.over_budget_scans = 0
    target.down_since = since
    return target


async def run_scan() -> None:
    """One cycle of polling all switches and rebuilding the topology."""
    if rt.state.scanning:
        return
    ips = configured_switches()
    rt.state.scan_started(len(ips))
    over_budget: list[str] = []
    try:
        arp: dict[str, str] = {}
        now = time.time()
        if rt.config.demo:
            results = demo.demo_poll()
            for ip, result in results:
                rt.state.host_polled()
                times = demo.poll_times(ip, result)
                if times is not None:
                    rt.poll_report[ip] = times
        else:
            collector = get_collector()
            collector.begin_scan_cycle()
            polled = await asyncio.gather(
                *(
                    _collect_within_budget(
                        collector, ip, rt.config.host_budget(ip)
                    )
                    for ip in ips
                ),
                return_exceptions=True,
            )
            results = []
            for ip, result in zip(ips, polled):
                if isinstance(result, BaseException):
                    # unreachable is already handled inside collect();
                    # this is a poll that raised, and the rest of the
                    # network should still get a map
                    log.error(
                        "Poll of %s raised — it is left out of this scan",
                        ip, exc_info=result,
                    )
                    result = SwitchData(ip=ip)
                results.append((ip, result))
        collected = [_settle(ip, result, now) for ip, result in results]
        identities: list[RouterIdentity] = []
        if rt.config.demo:
            ip_to_mac = {ip: mac for mac, ip in demo.SWITCH_ARP.items()}
            identities = demo.router_identities()
        else:
            if rt.config.routers:
                arp, identities = await asyncio.gather(
                    collect_arp(collector), collect_identities(collector)
                )
            ip_to_mac = {ip: mac for mac, ip in arp.items()}
        # The MAC of the switch's management IP is also its MAC:
        # neighbors see the switch under it in their FDB tables
        for sw in collected:
            mac = ip_to_mac.get(sw.ip)
            if mac:
                sw.own_macs.add(mac)
        over_budget = [sw.ip for sw in collected if sw.over_budget]
        await _build_map(collected, arp, observe=True, identities=identities)
    finally:
        rt.state.scan_ended(over_budget)


async def restore_readings() -> None:
    """At the start: the saved readings, and the map drawn from them.

    Each switch of `switches:` gets its last full reading back from the
    database as `restored`, unless the reading is in another format or
    older than host_retention_days. Readings of switches no longer in
    `switches:` are deleted. The map is drawn from what came back at
    once — the first scan of a slow network takes minutes, and a map
    that is empty until then says the network is gone — and none of it
    is recorded as a sighting: the first full poll of each switch
    replaces its reading.
    """
    ips = configured_switches()
    rows = await asyncio.to_thread(rt.db.switch_readings)
    gone = sorted(ip for ip in rows if ip not in set(ips))
    if gone:
        await asyncio.to_thread(rt.db.delete_switch_readings, gone)
        log.info(
            "Saved readings of %d switch(es) no longer in switches: "
            "deleted: %s", len(gone), ", ".join(gone),
        )
    days = rt.config.host_retention_days
    cutoff = time.time() - days * 86400 if days > 0 else 0.0
    restored = []
    for ip in ips:
        row = rows.get(ip)
        if row is None:
            continue
        if row["format"] != READING_FORMAT:
            log.info(
                "saved reading of %s is in an older format — ignored "
                "(format %s, this version reads %d); the first full poll "
                "writes a new one", ip, row["format"], READING_FORMAT,
            )
            continue
        if cutoff and (row["polled_at"] or 0) < cutoff:
            log.info(
                "saved reading of %s is from %s, older than "
                "host_retention_days (%g) — ignored", ip,
                time.strftime(
                    "%Y-%m-%d %H:%M", time.localtime(row["polled_at"] or 0)
                ), days,
            )
            continue
        try:
            sw = SwitchData.from_dict(json.loads(row["data"]))
        except (ValueError, KeyError, TypeError) as exc:
            log.warning(
                "saved reading of %s could not be read (%s) — ignored",
                ip, exc,
            )
            continue
        sw.state = STATE_RESTORED
        sw.answered = None
        rt.switch_data[ip] = sw
        rt.readings_from_database.add(ip)
        restored.append(sw)
    if not restored:
        return
    log.info(
        "Restored the saved readings of %d of %d switch(es) — on the map "
        "as \"data from before the restart\" until each one's first full "
        "poll", len(restored), len(ips),
    )
    collected = [
        rt.switch_data.get(ip) or SwitchData(ip=ip, state=STATE_NEVER)
        for ip in ips
    ]
    await _build_map(collected, {}, observe=False)


async def _build_map(
    collected: list[SwitchData], arp: dict[str, str], observe: bool,
    identities: list[RouterIdentity] | None = None,
) -> None:
    """The map from what `collected` holds, and — when `observe` — the
    inventory, the journal and the alarms from what this scan saw.

    `observe=False` is the start, drawing the saved readings: the map
    is built the same way, so it is the same map, and nothing is
    written down — no sighting, no event, no alarm raised or cleared.

    `identities` are what the routers of `routers:` said about
    themselves in this scan (v0.8.11, see routers.py); none at the
    start, where there is no ARP either.
    """
    p = build.MapPass(
        collected=collected, arp=arp, observe=observe, identities=identities,
    )
    build.keep_readings(p)
    build.judge_spanning_tree(p)
    await build.retire_port_names(p)
    await build.vouch_for_routers(p)
    await build.weigh_addresses(p)
    build.infer_topology(p)
    await build.journal_dropped_links(p)
    build.add_stub_switches(p)
    build.find_copies(p)
    await build.record_sightings(p)
    await build.settle_unconfirmed(p)
    build.place_router_nodes(p)
    build.assemble_hosts(p)
    await build.write_down(p)
    await build.date_bridges(p)
    await build.caption_routers(p)
    build.find_uplink_suspects(p)
    build.publish(p)
    if not p.observe:
        log.info(
            "Map drawn from the saved readings: %d switches, %d links, %d "
            "hosts — nothing of it recorded until the first scan",
            len(p.switches), len(p.links), len(p.hosts),
        )
        return
    if rt.config.demo:
        await run_ping()  # set the switches' ping state right away
    await build.report_switches(p)
    await build.report_network(p)
    await build.finish_scan(p)


async def collect_arp(collector: SnmpCollector) -> dict[str, str]:
    """The merged ARP table of all routers: MAC -> IP."""
    tables = await asyncio.gather(
        *(collector.collect_arp(ip) for ip in rt.config.routers)
    )
    merged: dict[str, str] = {}
    for table in tables:  # on conflict the last entry wins
        merged.update(table)
    return merged


async def collect_identities(collector: SnmpCollector) -> list[RouterIdentity]:
    """What each router of `routers:` says about itself (v0.8.11).

    A router that does not answer the tables has an empty identity, and
    its MACs are known through ARP alone, as before. That is said once
    at INFO, and so is the identity when it first arrives or changes —
    not on every scan.
    """
    identities = await asyncio.gather(
        *(collector.collect_router_identity(ip) for ip in rt.config.routers),
        return_exceptions=True,
    )
    result: list[RouterIdentity] = []
    for ip, identity in zip(rt.config.routers, identities):
        if isinstance(identity, BaseException):
            log.warning(
                "Router %s: reading its interfaces raised — its MACs are "
                "known through ARP alone in this scan", ip,
                exc_info=identity,
            )
            identity = RouterIdentity(address=ip)
        _report_identity(identity)
        result.append(identity)
    return result


def _report_identity(identity: RouterIdentity) -> None:
    """One INFO line when a router's identity appears, changes or goes."""
    macs = frozenset(identity.macs)
    if rt._identity_reported.get(identity.address) == macs:
        return
    rt._identity_reported[identity.address] = macs
    if not identity:
        log.info(
            "Router %s did not answer ifPhysAddress: its own MACs are known "
            "only through ARP, as before v0.8.11 (a router's own addresses "
            "are not in its ARP table, so those MACs have no IP and may be "
            "taken for damaged copies). Said once, until it answers.",
            identity.address,
        )
        return
    log.info(
        "Router %s: %d MAC(s) of its own — %s; %s",
        identity.address, len(macs), identity.describe(),
        f"{identity.address} is on {identity.name(identity.primary)}"
        if identity.primary else
        f"which interface {identity.address} is on is not known "
        "(no ipAdEntIfIndex)",
    )


async def run_ping() -> None:
    """One ping cycle: every host with an IP and every switch."""
    now = time.time()
    if rt.config.demo:
        # No real pings: the demo scenario drives the ping state
        # (one host stays silent, another recovers after a while)
        results_by_mac = await asyncio.to_thread(demo.ping_results, rt.db)
        for sw in rt.state.as_dict()["switches"]:
            # the switch the demo takes down does not ping either
            up = not demo.switch_down_now(sw["ip"])
            prev = rt.switch_ping.get(sw["ip"], {})
            rt.switch_ping[sw["ip"]] = {
                "ping_up": up,
                "last_ping_ok": now if up else prev.get("last_ping_ok", 0),
            }
    else:
        targets = await asyncio.to_thread(rt.db.hosts_with_ip)
        # One ping per unique address, the result applied to every host
        # holding it: IPs are unique in the DB since v0.5.3, but a
        # single probe per address is the right shape regardless
        unique_ips = list(dict.fromkeys(ip for _, ip in targets))
        ips = unique_ips + list(rt.config.switches)
        if not ips:
            return
        results = await pinger.ping_many(ips)
        results_by_mac = {mac: results.get(ip, False) for mac, ip in targets}
        await asyncio.to_thread(rt.db.update_ping, results_by_mac, now)
        for ip in rt.config.switches:
            prev = rt.switch_ping.get(ip, {})
            up = results.get(ip, False)
            rt.switch_ping[ip] = {
                "ping_up": up,
                "last_ping_ok": now if up else prev.get("last_ping_ok", 0),
            }
    if results_by_mac:
        # Only ping targets can affect this cycle's host alarms. Avoid
        # rebuilding metadata for the entire inventory every minute.
        meta = await asyncio.to_thread(rt.db.hosts_by_macs, results_by_mac)
        for mac, row in meta.items():
            row["monitored"] = effective_monitored(row)
            # A located host missing from the latest FDB is not
            # confirmed present, so it raises no alarms. Hosts that
            # were never located (ARP-only) keep alerting normally.
            row["stale"] = bool(row["switch_ip"]) and mac not in rt.fdb_macs
        await rt.alarm_engine.on_ping(results_by_mac, meta)


def _lag_label(sw: SwitchData, members: list[int]) -> str:
    """Stable alarm label of a LAG, e.g. "lag[Gi0/1+Gi0/2]".

    Built from the member port names: a member going down changes only
    its oper status, never the composition, while the synthetic
    bridge-port number D-Link exposes DOES change on member flaps —
    keying alarms by it left them hanging active forever (v0.5.1 bug).
    """
    names = [port_name(sw, m) for m in sorted(members)]
    return "lag[" + "+".join(names) + "]"


def _port_metrics(
    sw: SwitchData, rates: dict[int, counters.PortRates]
) -> list[dict]:
    """Alarm inputs for one counters cycle.

    Physical ports are evaluated individually; LAG members get
    speed_mbps=0 so the utilization rule fires on the aggregate entry
    (sum of members against the total speed) instead, per the spec.
    """
    groups = lag_groups(sw)
    in_lag = {m for members in groups.values() for m in members}
    metrics: list[dict] = []
    for if_index, r in rates.items():
        port = sw.ports.get(if_index)
        if port is None or not port.is_physical:
            continue
        metrics.append({
            "port": port.name or str(if_index),
            "speed_mbps": 0 if if_index in in_lag else port.speed_mbps,
            "in_mbps": r.in_mbps,
            "out_mbps": r.out_mbps,
            "in_errors_per_min": r.in_errors_per_min,
            "out_errors_per_min": r.out_errors_per_min,
            "in_discards_per_min": r.in_discards_per_min,
            "out_discards_per_min": r.out_discards_per_min,
            "error_ratio": r.error_ratio,
        })
    for aggregate, members in groups.items():
        member_rates = [rates[m] for m in members if m in rates]
        member_ports = [sw.ports[m] for m in members if m in sw.ports]
        # utilization is judged against the ACTIVE capacity: a degraded
        # LAG saturates earlier
        metrics.append({
            "port": _lag_label(sw, members),
            "speed_mbps": sum(p.speed_mbps for p in member_ports if p.oper_up),
            "in_mbps": sum_known(r.in_mbps for r in member_rates),
            "out_mbps": sum_known(r.out_mbps for r in member_rates),
            # member errors are already alarmed individually
            "in_errors_per_min": 0.0,
            "out_errors_per_min": 0.0,
            "in_discards_per_min": 0.0,
            "out_discards_per_min": 0.0,
            "error_ratio": None,
            "lag_total": len(member_ports),
            "lag_up": sum(1 for p in member_ports if p.oper_up),
        })
    return metrics


ROUTER_PORTS_TTL = 3600.0


async def _router_counters_locked(collector: SnmpCollector, ip: str):
    """Lightweight counters poll for a router-only device, serialized with scan."""
    lock = host_lock(ip)
    wait = _counters_wait_budget()
    try:
        await asyncio.wait_for(lock.acquire(), wait)
    except asyncio.TimeoutError:
        log.info(
            "Router %s is still busy with the topology scan after %.0f s — "
            "skipping this counters cycle.", ip, wait,
        )
        return {}, {}
    try:
        now = time.time()
        ports = rt.router_ports.get(ip)
        last_at = rt.router_ports_at.get(ip, 0.0)
        if not ports or now - last_at >= ROUTER_PORTS_TTL:
            ports = await counters.collect_router_ports(collector, ip)
            if ports:
                rt.router_ports[ip] = ports
                rt.router_ports_at[ip] = now
        if not ports:
            return {}, {}
        expected = {idx for idx in ports if idx > 0}
        samples, oper = await counters.collect_router_counters(
            collector, ip, expected
        )
        need_speed = [
            idx for idx, up in oper.items()
            if up and idx in ports and (not ports[idx].oper_up or ports[idx].speed_mbps <= 0)
        ]
        if need_speed:
            refreshed = await counters.collect_port_speeds(
                collector, ip, need_speed
            )
            for idx, speed in refreshed.items():
                if idx in ports and speed > 0:
                    ports[idx].speed_mbps = speed
        for idx, up in oper.items():
            if idx in ports:
                ports[idx].oper_up = up
        return samples, oper
    finally:
        lock.release()


def _record_switch_traffic(
    sw: SwitchData,
    rates: dict[int, counters.PortRates],
    ts: int,
) -> list[tuple[str, str, int, int | None, int | None]]:
    """Collect validated traffic samples for active physical ports and LAGs.

    Physical ports and LAG aggregates run in disjoint passes so no real
    LAG (`aggregate > 0`) is ever emitted twice under `port_name(sw, aggregate)`.
    For degraded LAGs (some members down, some up), rates are summed over
    active (`oper_up`) members only; if any active member lacks a rate, the
    LAG point is skipped rather than recording a synthetic zero.
    """
    rows: list[tuple[str, str, int, int | None, int | None]] = []
    groups = lag_groups(sw)
    agg_indexes = set(groups)

    # Pass 1: physical ports not themselves an aggregate key
    for if_index, r in rates.items():
        if if_index in agg_indexes:
            continue
        port = sw.ports.get(if_index)
        if port is None or not port.is_physical or not port.oper_up:
            continue
        rx = traffic.validate_rate_bps(r.in_mbps, port.speed_mbps)
        tx = traffic.validate_rate_bps(r.out_mbps, port.speed_mbps)
        if rx is not None or tx is not None:
            rows.append((sw.ip, port.name or str(if_index), ts, rx, tx))

    # Pass 2: LAG aggregates (emitted at most once per aggregate)
    emitted_agg_names: set[str] = set()
    for aggregate, members in groups.items():
        active_members = [
            m for m in members if m in sw.ports and sw.ports[m].oper_up
        ]
        if not active_members:
            continue
        agg_name = port_name(sw, aggregate)
        if not agg_name or agg_name == "?" or agg_name in emitted_agg_names:
            continue
        active_speed = (
            sum(sw.ports[m].speed_mbps for m in active_members)
            if all(sw.ports[m].speed_mbps > 0 for m in active_members)
            else 0
        )
        if aggregate > 0 and aggregate in rates:
            direct = rates[aggregate]
            if direct.in_mbps is not None or direct.out_mbps is not None:
                cap_speed = active_speed or (
                    sw.ports[aggregate].speed_mbps
                    if aggregate in sw.ports else 0
                )
                rx = traffic.validate_rate_bps(direct.in_mbps, cap_speed)
                tx = traffic.validate_rate_bps(direct.out_mbps, cap_speed)
                if rx is not None or tx is not None:
                    rows.append((sw.ip, agg_name, ts, rx, tx))
                    emitted_agg_names.add(agg_name)
                continue
        # Fallback for synthetic LAGs (< 0) or real LAGs without direct counters:
        # require every live (oper_up) member to have a valid rate entry.
        if any(m not in rates for m in active_members):
            continue
        in_vals = [rates[m].in_mbps for m in active_members]
        out_vals = [rates[m].out_mbps for m in active_members]
        rx_mbps = sum(in_vals) if all(v is not None for v in in_vals) else None
        tx_mbps = sum(out_vals) if all(v is not None for v in out_vals) else None
        rx = traffic.validate_rate_bps(rx_mbps, active_speed)
        tx = traffic.validate_rate_bps(tx_mbps, active_speed)
        if rx is not None or tx is not None:
            rows.append((sw.ip, agg_name, ts, rx, tx))
            emitted_agg_names.add(agg_name)
    return rows


def _record_router_traffic(
    ip: str,
    ports: dict,
    rates: dict[int, counters.PortRates],
    ts: int,
) -> list[tuple[str, str, int, int | None, int | None]]:
    """Collect validated traffic samples for active router physical/LAG ports."""
    rows: list[tuple[str, str, int, int | None, int | None]] = []
    for if_index, r in rates.items():
        port = ports.get(if_index)
        if port is None or not port.oper_up:
            continue
        rx = traffic.validate_rate_bps(r.in_mbps, port.speed_mbps)
        tx = traffic.validate_rate_bps(r.out_mbps, port.speed_mbps)
        if rx is not None or tx is not None:
            rows.append((ip, port.name or str(if_index), ts, rx, tx))
    return rows


async def run_counters() -> None:
    """One light counters poll of every switch and router (no topology rebuild)."""
    if not rt.switch_data and not rt.config.routers:
        return  # port lists are unknown until the first scan
    oper_by_ip: dict[str, dict[int, bool]] = {}
    loop_by_ip: dict[str, object] = {}
    router_samples_by_ip: dict[str, dict[int, counters.Sample]] = {}
    switch_ip_set = set(rt.config.switches) | set(rt.switch_data)
    router_only = [
        ip for ip in rt.config.routers if ip not in switch_ip_set
    ]
    if rt.config.demo:
        # the demo flips port states directly in switch_data
        samples_by_ip = rt.demo_counters.sample(list(rt.switch_data.values()))
        rt.counter_columns.clear()
        rt.counter_columns.update(
            {ip: rt.demo_counters.columns(ip) for ip in samples_by_ip}
        )
        loop_by_ip = {
            ip: rt.demo_counters.loop_detection(rt.switch_data[ip])
            for ip in samples_by_ip if ip in rt.switch_data
        }
        if not rt.router_ports:
            rt.router_ports.update(demo.demo_router_ports())
        router_samples_by_ip = rt.demo_counters.sample_routers(rt.router_ports)
    else:
        collector = get_collector()
        ips = list(rt.config.switches)
        # One switch failing must not cost the others their counters:
        # a single malformed OID on access-sw-1 emptied every column on all
        # five for as long as the service ran.
        collected = await asyncio.gather(
            *(_counters_locked(collector, ip) for ip in ips),
            return_exceptions=True,
        )
        polls: dict[str, tuple] = {}
        for ip, result in zip(ips, collected):
            if isinstance(result, BaseException):
                log.error(
                    "Counter poll of %s failed — the other switches are "
                    "unaffected", ip, exc_info=result,
                )
                continue
            polls[ip] = result
        samples_by_ip = {ip: p[0] for ip, p in polls.items()}
        oper_by_ip = {ip: p[1] for ip, p in polls.items()}
        rt.counter_columns.clear()
        rt.counter_columns.update({ip: p[2] for ip, p in polls.items()})
        loop_by_ip = {
            ip: p[3] for ip, p in polls.items() if p[3] is not None
        }
        if router_only and rt.config.traffic_history.enabled:
            r_collected = await asyncio.gather(
                *(_router_counters_locked(collector, ip) for ip in router_only),
                return_exceptions=True,
            )
            for ip, result in zip(router_only, r_collected):
                if isinstance(result, BaseException):
                    log.error(
                        "Counter poll of router %s failed — other devices "
                        "are unaffected", ip, exc_info=result,
                    )
                    continue
                if result[0]:
                    router_samples_by_ip[ip] = result[0]
    ts_now = int(time.time())
    max_dt = max(rt.config.counters_interval_seconds * 3, 600)
    record_enabled = rt.config.traffic_history.enabled
    traffic_batch: list[tuple[str, str, int, int | None, int | None]] = []

    for ip in dict.fromkeys((*samples_by_ip, *oper_by_ip)):
        sw = rt.switch_data.get(ip)
        oper = oper_by_ip.get(ip) or {}
        if sw is not None and oper:
            for if_index, up in oper.items():
                port = sw.ports.get(if_index)
                if port is not None:
                    port.oper_up = up
        samples = samples_by_ip.get(ip)
        if not samples:
            continue
        if not oper and sw is not None:
            # demo mode drives the port states directly in switch_data
            oper = {p.if_index: p.oper_up for p in sw.ports.values()}
        speeds = (
            {p.if_index: p.speed_mbps for p in sw.ports.values()}
            if sw is not None else None
        )
        rates = rt.counter_store.update(ip, samples, speeds, max_dt=max_dt)
        if sw is not None:
            if record_enabled:
                traffic_batch.extend(_record_switch_traffic(sw, rates, ts_now))
            await rt.alarm_engine.on_counters(ip, _port_metrics(sw, rates))
            await _check_flaps(sw, oper, samples)
    for ip, r_samples in router_samples_by_ip.items():
        r_ports = rt.router_ports.get(ip) or {}
        speeds = {idx: p.speed_mbps for idx, p in r_ports.items()}
        rates = rt.counter_store.update(ip, r_samples, speeds, max_dt=max_dt)
        if record_enabled and r_ports:
            traffic_batch.extend(_record_router_traffic(ip, r_ports, rates, ts_now))
    if record_enabled and traffic_batch:
        await asyncio.to_thread(rt.db.record_traffic_batch, traffic_batch)
    now_mono = time.monotonic()
    if rt._last_traffic_purge == 0.0:
        rt._last_traffic_purge = now_mono
    elif now_mono - rt._last_traffic_purge >= TRAFFIC_PURGE_SECONDS:
        rt._last_traffic_purge = now_mono
        await purge_traffic()
    for ip, loop in loop_by_ip.items():
        sw = rt.switch_data.get(ip)
        if sw is None or loop is None:
            continue
        sw.loop_detection = loop
        _log_loop_state(sw, loop)
        await rt.alarm_engine.on_loop_detection(
            ip, sw.sys_name or ip, loop,
            {i: p.name or str(i) for i, p in sw.ports.items()},
            _stp_operating(sw),
        )
    await rt.alarm_engine.janitor(_observed_subjects())


def _stp_operating(sw: SwitchData) -> bool | None:
    """Whether spanning tree runs on this switch, as the last scan judged
    it — judge_network() included, which is what confirms a root by its
    neighbours. None when its STP is not visible over SNMP at all."""
    stp = sw.stp
    if stp is None or not getattr(stp, "supported", False):
        return None
    return bool(stp.operating)


def _log_loop_state(sw: SwitchData, loop) -> None:
    """One line per switch, and only when the answer changes."""
    line = loopdetect.describe(loop)
    if rt._loop_logged.get(sw.ip) == line:
        return
    rt._loop_logged[sw.ip] = line
    level = logging.WARNING if loop.looped_ports() else logging.INFO
    log.log(level, "%s loop detection: %s", sw.sys_name or sw.ip, line)
    if loop.index_mismatch:
        log.warning(
            "%s: the loop-detection table has %d row(s) and the interface "
            "table %d physical port(s)%s — the rows that do not match a "
            "port are not used",
            sw.ip, loop.rows,
            sum(1 for p in sw.ports.values() if p.is_physical and p.if_index > 0),
            f"; unmatched: {loop.unmapped}" if loop.unmapped else "",
        )


async def _check_flaps(
    sw: SwitchData, oper: dict[int, bool], samples: dict[int, counters.Sample]
) -> None:
    """Link-state transitions of one switch, for the alarm and the panel."""
    # only ports this poll actually returned: a port missing from the
    # walk has no ifLastChange, and a zero there would read as the
    # agent restarting its clock
    flaps = rt.flap_tracker.update(
        sw.ip,
        {i: up for i, up in oper.items() if i in samples},
        {i: s.last_change for i, s in samples.items()},
    )
    entries = []
    for if_index, info in flaps.items():
        port = sw.ports.get(if_index)
        if port is None or not port.is_physical:
            continue
        name = port.name or str(if_index)
        rt.flap_by_port[(sw.ip, name)] = info
        entries.append(
            {"port": name, "flaps": info.count, "last": info.last}
        )
    if entries:
        await rt.alarm_engine.on_flaps(sw.ip, entries)


def _observed_subjects() -> set[tuple[str, str]]:
    """(type, subject) pairs that exist in the current switch data —
    the janitor auto-clears active alarms that fell out of this set."""
    observed: set[tuple[str, str]] = set()
    for ip, sw in rt.switch_data.items():
        labels = [
            p.name or str(p.if_index)
            for p in sw.ports.values() if p.is_physical
        ]
        labels += [_lag_label(sw, members) for members in lag_groups(sw).values()]
        for label in labels:
            subject = f"{ip}:{label}"
            for alarm_type in (
                "port_errors", "port_discards", "port_util", "port_hosts_down",
                "port_frame_corruption", "port_flapping",
            ):
                observed.add((alarm_type, subject))
            if label.startswith("lag["):
                observed.add(("lag_degraded", subject))
    return observed
