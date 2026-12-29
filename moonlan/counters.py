"""Port traffic and error counters.

A separate light polling loop (much cheaper than the full topology
scan) walks octet, error and discard counters of every switch and
turns the deltas between cycles into per-port rates: Mbit/s in/out,
errors and discards per minute.

The first cycle only records a baseline. Negative deltas (switch
reboot, counter reset) are dropped; 32-bit octet counters get
wraparound correction — at 1 Gbit/s a Counter32 wraps in about 34
seconds, so the correction is a routine event, not an edge case.
"""

from __future__ import annotations

import logging
import time
from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass, field

from .snmp_collector import (
    OID_IF_DESCR,
    OID_IF_HIGH_SPEED,
    OID_IF_LAST_CHANGE,
    OID_IF_NAME,
    OID_IF_OPER_STATUS,
    OID_IF_SPEED,
    OID_IF_TYPE,
    PHYSICAL_IF_TYPES,
    PortInfo,
    SnmpCollector,
)

log = logging.getLogger(__name__)

OID_SYS_UPTIME = "1.3.6.1.2.1.1.3.0"           # sysUpTimeInstance
OID_HC_IN_OCTETS = "1.3.6.1.2.1.31.1.1.1.6"    # ifHCInOctets (64-bit)
OID_HC_OUT_OCTETS = "1.3.6.1.2.1.31.1.1.1.10"  # ifHCOutOctets (64-bit)
OID_IN_OCTETS = "1.3.6.1.2.1.2.2.1.10"         # ifInOctets (32-bit fallback)
OID_OUT_OCTETS = "1.3.6.1.2.1.2.2.1.16"        # ifOutOctets (32-bit fallback)
OID_IN_ERRORS = "1.3.6.1.2.1.2.2.1.14"         # ifInErrors
OID_OUT_ERRORS = "1.3.6.1.2.1.2.2.1.20"        # ifOutErrors
OID_IN_DISCARDS = "1.3.6.1.2.1.2.2.1.13"       # ifInDiscards
OID_OUT_DISCARDS = "1.3.6.1.2.1.2.2.1.19"      # ifOutDiscards
OID_HC_IN_PKTS = "1.3.6.1.2.1.31.1.1.1.7"      # ifHCInUcastPkts (64-bit)
OID_HC_OUT_PKTS = "1.3.6.1.2.1.31.1.1.1.11"    # ifHCOutUcastPkts (64-bit)
OID_IN_PKTS = "1.3.6.1.2.1.2.2.1.11"           # ifInUcastPkts (32-bit)
OID_OUT_PKTS = "1.3.6.1.2.1.2.2.1.17"          # ifOutUcastPkts (32-bit)

HISTORY_POINTS = 60  # ring buffer length per port
WRAP32 = 2 ** 32
UPTIME_WRAP32 = 2 ** 32
UPTIME_WRAP_MARGIN = 360_000  # 1 hour in TimeTicks (centiseconds)
# Sanity caps: a rate above 1.2x the known link speed is an artifact
# (usually a Counter32 wraparound misread as traffic); with no known
# speed the absolute ceiling applies. Same idea for error counters.
LINK_SPEED_MARGIN = 1.2
MAX_SANE_MBPS = 100_000        # 100 Gbit/s, when the link speed is unknown
MAX_SANE_ERRORS_PER_MIN = 1e6


@dataclass
class Sample:
    """Raw counter values of one port at one moment.

    Every counter is `int | None`, and None means the agent did not
    answer for that column — which is not the same thing as zero. The
    DGS-1210 implements ifHCInOctets and not ifHCOutOctets, and until
    v0.6.4 that came out of the panel as a confident "0.0 Mbit/s out"
    on a trunk carrying traffic in both directions.
    """

    ts: float
    in_octets: int | None = None
    out_octets: int | None = None
    in_errors: int | None = None
    out_errors: int | None = None
    in_discards: int | None = None
    out_discards: int | None = None
    in_pkts: int | None = None
    out_pkts: int | None = None
    # 64-bit counters cannot wrap; the 32-bit fallbacks can, and the
    # two directions fall back independently
    hc_in: bool = True
    hc_out: bool = True
    # ifLastChange, TimeTicks since the agent's epoch. Two polls that
    # show the same oper status but a moved ifLastChange mean the link
    # bounced in between — which is exactly what a flapping port does.
    last_change: int = 0
    # sysUpTimeInstance (TimeTicks) read once per poll to detect reboots.
    sys_uptime: int | None = None


@dataclass
class ColumnStatus:
    """Whether a counter column answered, how far, and with what.

    "no answer", "answered as far as row 24" and "all zeros" look
    identical in a rate table and mean three different things, so the
    distinction is carried out of the poll rather than reconstructed
    later.
    """

    oid: str
    rows: int = 0
    error: str = ""
    truncated: bool = False   # rows arrived and then it stopped
    last_oid: str = ""        # the last OID that did arrive
    filled_by: str = ""       # a 32-bit column read to fill the gaps
    gaps_filled: int = 0      # ports rescued by per-port GETs
    resumes: int = 0          # times the walk was picked back up
    covered: set[int] = field(default_factory=set)  # ifIndexes answered for

    @property
    def answered(self) -> bool:
        return self.rows > 0

    @property
    def complete(self) -> bool:
        return self.rows > 0 and not self.truncated

    def verdict(self) -> str:
        """One line for a human: what came back, and what did not."""
        if not self.rows:
            if self.error:
                return f"NO ANSWER — {self.error}"
            return "no rows — the agent does not implement this column"
        parts = [f"{self.rows} row(s)"]
        if self.resumes:
            parts.append(
                f"resumed {self.resumes} time(s) after a break"
            )
        if self.truncated:
            where = f" at {self.last_oid}" if self.last_oid else ""
            parts.append(f"then stopped answering{where} ({self.error})")
        if self.gaps_filled:
            parts.append(
                f"{self.gaps_filled} port(s) filled in from "
                f"{self.filled_by}"
            )
        return ", ".join(parts)


@dataclass
class PortRates:
    """Rates computed from the delta between two samples.

    Errors and discards are kept apart on purpose: errors mean damaged
    frames (a physical problem), discards are usually normal filtering
    — VLAN rules, storm control, a full buffer during a burst.

    A None rate means the agent never answered for that column. It is
    shown as "—" and raises no alarm, in either direction.
    """

    ts: float
    in_mbps: float | None
    out_mbps: float | None
    in_errors_per_min: float | None
    out_errors_per_min: float | None
    in_discards_per_min: float | None
    out_discards_per_min: float | None
    # errors as a share of all frames on the port (0.01 = 1%); None
    # when the switch exposes no packet counters
    error_ratio: float | None = None
    # the interval the rates were measured over: a rate times this is
    # a count, which "inbound errors in 10 min" needs (v0.8.5)
    seconds: float | None = None

    @staticmethod
    def _total(a: float | None, b: float | None) -> float | None:
        """Both halves or nothing: half a total is not a total."""
        if a is None or b is None:
            return None
        return a + b

    @property
    def errors_per_min(self) -> float | None:
        return self._total(self.in_errors_per_min, self.out_errors_per_min)

    @property
    def discards_per_min(self) -> float | None:
        return self._total(self.in_discards_per_min, self.out_discards_per_min)


MAX_GAP_GETS = 64  # per column; a storm of GETs is worse than a gap


async def collect_samples(
    collector: SnmpCollector, host: str, expected: set[int] | None = None
) -> tuple[dict[int, Sample], dict[int, bool], dict[str, ColumnStatus]]:
    """One counters poll: (ifIndex -> Sample, ifIndex -> oper up, columns).

    Each column is walked on its own and its answer recorded, because
    on real hardware they disagree — and they disagree in three
    different ways, each with its own remedy:

    - the column returns nothing at all: fall back to the 32-bit
      counter for that direction alone;
    - the column returns some rows and then the agent stops answering:
      the walk resumes itself (see SnmpCollector._walk), and whatever
      ports are still missing afterwards are fetched one GET at a time
      from the 32-bit column. On access-sw-1 the ports lost this way were the
      gigabit uplinks at the end of ifTable, three polls running;
    - the column answers for every port and every value is zero while
      the octets are in the terabytes: the firmware implements the
      column and does not fill it. That one applies to packet counters
      only — for errors and discards a column of zeros is a legitimate
      answer, and on core-sw it is the true one.

    `expected` is the ifIndexes the interface table knows about; without
    it the per-port gap filling has nothing to compare against.
    """
    ts = time.time()
    samples: dict[int, Sample] = {}
    oper: dict[int, bool] = {}
    columns: dict[str, ColumnStatus] = {}

    def sample(if_index: int) -> Sample:
        return samples.setdefault(if_index, Sample(ts=ts))

    async def walk_into(column: str, oid: str, attr: str) -> ColumnStatus:
        """Fills one counter column and records how far it got."""
        covered: set[int] = set()
        async for suffix, value in collector._walk(host, oid):
            setattr(sample(suffix[0]), attr, int(value))
            covered.add(suffix[0])
        walk = collector.last_walk_status(host, oid)
        status = ColumnStatus(
            oid=oid, rows=len(covered), error=walk.error,
            truncated=walk.truncated, last_oid=walk.last_oid,
            resumes=walk.resumes,
        )
        status.covered = covered
        columns[column] = status
        return status

    async def fill_gaps(
        status: ColumnStatus, oid32: str, attr: str, hc_flag: str | None
    ) -> None:
        """Reads the ports a truncated walk never reached, one by one.

        A resumed walk usually finishes; when it does not, the ports it
        missed are known by name, and asking for them individually is
        cheaper and more certain than walking the table again.
        """
        # A synthetic aggregate carries a negative ifIndex (the FDB of a
        # D-Link trunk lives on a bridge-port that has no interface), and
        # there is no such thing to GET. Asking for one built the OID
        # "…2.2.1.10.-25", which pyasn1 refuses while assembling the
        # request — taking the whole cycle down for every switch. The
        # caller filters these out; this is the second lock on the door.
        missing = sorted(
            i for i in (expected or set()) - status.covered if i > 0
        )
        if not missing:
            return
        for if_index in missing[:MAX_GAP_GETS]:
            value = await collector._get(host, f"{oid32}.{if_index}")
            if value is None:
                continue
            try:
                setattr(sample(if_index), attr, int(value))
            except (TypeError, ValueError):
                continue
            if hc_flag:  # packet counters have no wraparound flag
                setattr(samples[if_index], hc_flag, False)
            status.gaps_filled += 1
        if status.gaps_filled:
            status.filled_by = oid32
            log.info(
                "%s: %s stopped after %d row(s); %d port(s) read from the "
                "32-bit %s instead",
                host, status.oid, status.rows, status.gaps_filled, oid32,
            )

    # Octets, each direction falling back on its own
    for column, hc_oid, oid32, attr, hc_flag in (
        ("in_octets", OID_HC_IN_OCTETS, OID_IN_OCTETS, "in_octets", "hc_in"),
        ("out_octets", OID_HC_OUT_OCTETS, OID_OUT_OCTETS, "out_octets", "hc_out"),
    ):
        status = await walk_into(column, hc_oid, attr)
        if not status.rows:
            status = await walk_into(column, oid32, attr)
            if status.rows:
                for s in samples.values():
                    setattr(s, hc_flag, False)
        elif status.truncated:
            await fill_gaps(status, oid32, attr, hc_flag)

    for column, oid in (
        ("in_errors", OID_IN_ERRORS),
        ("out_errors", OID_OUT_ERRORS),
        ("in_discards", OID_IN_DISCARDS),
        ("out_discards", OID_OUT_DISCARDS),
    ):
        await walk_into(column, oid, column)

    # Unicast packet counters turn the error count into a share of the
    # traffic — a port doing millions of frames a minute and a quiet
    # one need very different error counts to be worth an alarm
    for column, hc_oid, oid32 in (
        ("in_pkts", OID_HC_IN_PKTS, OID_IN_PKTS),
        ("out_pkts", OID_HC_OUT_PKTS, OID_OUT_PKTS),
    ):
        status = await walk_into(column, hc_oid, column)
        if not status.rows or _column_unfilled(samples, column):
            if status.rows:
                log.info(
                    "%s: %s answered for %d port(s) and every value is zero "
                    "while the octet counters are not — the firmware "
                    "implements the column without filling it; reading the "
                    "32-bit %s instead", host, hc_oid, status.rows, oid32,
                )
            await walk_into(column, oid32, column)
        elif status.truncated:
            await fill_gaps(status, oid32, column, None)

    async for suffix, value in collector._walk(host, OID_IF_OPER_STATUS):
        oper[suffix[0]] = int(value) == 1
    oper_status = collector.last_walk_status(host, OID_IF_OPER_STATUS)
    if expected and oper_status.truncated:
        missing_oper = sorted(
            i for i in expected - set(oper) if i > 0
        )
        for if_index in missing_oper[:MAX_GAP_GETS]:
            value = await collector._get(host, f"{OID_IF_OPER_STATUS}.{if_index}")
            if value is None:
                continue
            try:
                oper[if_index] = int(value) == 1
            except (TypeError, ValueError):
                continue
    async for suffix, value in collector._walk(host, OID_IF_LAST_CHANGE):
        sample(suffix[0]).last_change = int(value)

    uptime = await _read_sys_uptime(collector, host)
    if uptime is not None:
        for s in samples.values():
            s.sys_uptime = uptime

    silent = [c for c, st in columns.items() if not st.answered]
    partial = [c for c, st in columns.items() if st.truncated]
    if silent:
        log.info(
            "%s: no answer on %d counter column(s): %s — they are reported "
            "as unknown, not as zero",
            host, len(silent),
            ", ".join(f"{c} ({columns[c].oid})" for c in sorted(silent)),
        )
    if partial:
        log.warning(
            "%s: %d counter column(s) answered only in part: %s",
            host, len(partial),
            "; ".join(f"{c}: {columns[c].verdict()}" for c in sorted(partial)),
        )
    return samples, oper, columns


def _parse_positive_int(raw) -> int:
    if raw is None:
        return 0
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return 0
    return max(0, value)


async def _read_sys_uptime(collector: SnmpCollector, host: str) -> int | None:
    """Single GET of sysUpTimeInstance; returns None when unavailable."""
    is_paused = getattr(collector, "is_oid_paused", None)
    if callable(is_paused) and is_paused(host, OID_SYS_UPTIME):
        return None
    raw = await collector._get(host, OID_SYS_UPTIME)
    if raw is None:
        return None
    try:
        val = int(raw)
    except (TypeError, ValueError):
        return None
    return val if val >= 0 else None


IF_TYPE_LAG = 161  # ieee8023adLag


async def collect_router_ports(
    collector: SnmpCollector, host: str
) -> dict[int, PortInfo]:
    """Read physical and LAG interface metadata from a router."""
    types: dict[int, int] = {}
    async for suffix, value in collector._walk(host, OID_IF_TYPE):
        try:
            if_type = int(value)
        except (TypeError, ValueError):
            continue
        if suffix[0] > 0 and if_type in (PHYSICAL_IF_TYPES | {IF_TYPE_LAG}):
            types[suffix[0]] = if_type
    if not types:
        return {}
    names: dict[int, str] = {}
    async for suffix, value in collector._walk(host, OID_IF_NAME):
        if suffix[0] in types:
            name = str(value).strip()
            if name:
                names[suffix[0]] = name
    if any(idx not in names for idx in types):
        async for suffix, value in collector._walk(host, OID_IF_DESCR):
            if suffix[0] in types and suffix[0] not in names:
                name = str(value).strip()
                if name:
                    names[suffix[0]] = name
    oper: dict[int, bool] = {}
    async for suffix, value in collector._walk(host, OID_IF_OPER_STATUS):
        if suffix[0] in types:
            try:
                oper[suffix[0]] = int(value) == 1
            except (TypeError, ValueError):
                continue
    speeds: dict[int, int] = {}
    async for suffix, value in collector._walk(host, OID_IF_HIGH_SPEED):
        if suffix[0] in types:
            sp = _parse_positive_int(value)
            if sp > 0:
                speeds[suffix[0]] = sp
    missing_speed = [idx for idx in types if idx not in speeds]
    if missing_speed:
        async for suffix, value in collector._walk(host, OID_IF_SPEED):
            if suffix[0] in types and suffix[0] not in speeds:
                bps = _parse_positive_int(value)
                if bps >= 1_000_000:
                    speeds[suffix[0]] = bps // 1_000_000
    return {
        idx: PortInfo(
            if_index=idx,
            name=names.get(idx, str(idx)),
            oper_up=oper.get(idx, False),
            speed_mbps=speeds.get(idx, 0),
            is_physical=if_type in PHYSICAL_IF_TYPES,
        )
        for idx, if_type in types.items()
    }


async def collect_router_counters(
    collector: SnmpCollector, host: str, expected: set[int] | None = None
) -> tuple[dict[int, Sample], dict[int, bool]]:
    """Lightweight octet/oper/uptime counter poll for a router."""
    ts = time.time()
    samples: dict[int, Sample] = {}
    oper: dict[int, bool] = {}

    def sample(if_index: int) -> Sample:
        return samples.setdefault(if_index, Sample(ts=ts))

    async def walk_octets(hc_oid: str, oid32: str, attr: str, hc_flag: str) -> None:
        covered: set[int] = set()
        async for suffix, value in collector._walk(host, hc_oid):
            if suffix[0] <= 0:
                continue
            try:
                setattr(sample(suffix[0]), attr, int(value))
                covered.add(suffix[0])
            except (TypeError, ValueError):
                continue
        walk = collector.last_walk_status(host, hc_oid)
        if not covered:
            async for suffix, value in collector._walk(host, oid32):
                if suffix[0] <= 0:
                    continue
                try:
                    setattr(sample(suffix[0]), attr, int(value))
                    setattr(samples[suffix[0]], hc_flag, False)
                    covered.add(suffix[0])
                except (TypeError, ValueError):
                    continue
        elif expected and walk.truncated:
            missing = sorted(i for i in expected - covered if i > 0)
            for if_index in missing[:MAX_GAP_GETS]:
                value = await collector._get(host, f"{oid32}.{if_index}")
                if value is None:
                    continue
                try:
                    setattr(sample(if_index), attr, int(value))
                    setattr(samples[if_index], hc_flag, False)
                except (TypeError, ValueError):
                    continue

    await walk_octets(OID_HC_IN_OCTETS, OID_IN_OCTETS, "in_octets", "hc_in")
    await walk_octets(OID_HC_OUT_OCTETS, OID_OUT_OCTETS, "out_octets", "hc_out")

    async for suffix, value in collector._walk(host, OID_IF_OPER_STATUS):
        if suffix[0] <= 0:
            continue
        try:
            oper[suffix[0]] = int(value) == 1
        except (TypeError, ValueError):
            continue

    uptime = await _read_sys_uptime(collector, host)
    if uptime is not None:
        for s in samples.values():
            s.sys_uptime = uptime
    return samples, oper


async def collect_port_speeds(
    collector: SnmpCollector, host: str, if_indexes: Iterable[int]
) -> dict[int, int]:
    """Targeted speed refresh (Mbit/s) for specific positive ifIndexes.

    Prefers 64-bit `ifHighSpeed` (Mbit/s) and falls back to 32-bit
    `ifSpeed` (bits/s -> Mbit/s) when missing or zero, respecting
    dead-OID pause state on the collector.
    """
    unique: list[int] = []
    seen: set[int] = set()
    for raw_index in if_indexes:
        if raw_index <= 0 or raw_index in seen:
            continue
        seen.add(raw_index)
        unique.append(raw_index)
        if len(unique) >= MAX_GAP_GETS:
            break
    if not unique:
        return {}

    is_paused = getattr(collector, "is_oid_paused", None)
    hc_paused = bool(is_paused(host, OID_IF_HIGH_SPEED)) if callable(is_paused) else False
    s32_paused = bool(is_paused(host, OID_IF_SPEED)) if callable(is_paused) else False
    if hc_paused and s32_paused:
        return {}

    speeds: dict[int, int] = {}
    for if_index in unique:
        speed_mbps = 0
        if not hc_paused:
            speed_mbps = _parse_positive_int(
                await collector._get(host, f"{OID_IF_HIGH_SPEED}.{if_index}")
            )
        if not speed_mbps and not s32_paused:
            bps = _parse_positive_int(
                await collector._get(host, f"{OID_IF_SPEED}.{if_index}")
            )
            if bps >= 1_000_000:
                speed_mbps = bps // 1_000_000
        if speed_mbps > 0:
            speeds[if_index] = speed_mbps
    return speeds


def _column_unfilled(samples: dict[int, Sample], column: str) -> bool:
    """A packet column answered for every port, and every answer is zero.

    On core-sw ifHCInUcastPkts returns 26 rows of zero next to octet
    counters in the terabytes. The column exists and is never written
    to, which is not the same as a quiet switch — and it cost the error
    ratio, which needs a frame count to be a ratio of anything.

    Only ever asked about packets. For errors and discards a column of
    zeros is the answer an operator wants to be able to trust.
    """
    seen_octets = False
    for s in samples.values():
        if getattr(s, column):
            return False
        if s.in_octets or s.out_octets:
            seen_octets = True
    return seen_octets


def _octet_delta(prev: int | None, cur: int | None, hc: bool) -> int | None:
    """Octet delta between samples; None = unusable (unknown or a reset).

    The +2^32 wraparound correction applies to 32-bit counters only;
    whether the corrected value is plausible is checked by the caller
    against the link speed — an implausible one resets the baseline.
    """
    if prev is None or cur is None:
        return None  # the agent did not answer for this column
    d = cur - prev
    if d < 0 and not hc:
        d += WRAP32  # Counter32 wraparound
    return d if d >= 0 else None


def _counter_delta(prev: int | None, cur: int | None) -> float | None:
    """Delta of an error/discard counter; None when it cannot be read.

    A negative delta means the counters were reset (a reboot), which is
    not a rate — it is the absence of one until the next cycle.
    """
    if prev is None or cur is None:
        return None
    delta = cur - prev
    return None if delta < 0 else float(delta)


def _error_ratio(prev: Sample, cur: Sample) -> float | None:
    """Errors as a share of the frames the port carried, or None.

    None when either the packet counters or the error counters are
    missing: a share of an unknown total is not a share.
    """
    d_pkts = _counter_delta(prev.in_pkts, cur.in_pkts)
    d_out_pkts = _counter_delta(prev.out_pkts, cur.out_pkts)
    d_in_err = _counter_delta(prev.in_errors, cur.in_errors)
    d_out_err = _counter_delta(prev.out_errors, cur.out_errors)
    if None in (d_pkts, d_out_pkts, d_in_err, d_out_err):
        return None
    packets = d_pkts + d_out_pkts
    errors = d_in_err + d_out_err
    frames = packets + errors
    return errors / frames if packets > 0 and frames > 0 else None


class CounterStore:
    """Per-port rate history computed from counter deltas.

    Keeps the last raw sample per port as the baseline and a ring
    buffer of HISTORY_POINTS rate points. Not thread-safe on purpose:
    everything runs in the asyncio event loop.
    """

    def __init__(self, history: int = HISTORY_POINTS):
        self._history = history
        self._last: dict[tuple[str, int], Sample] = {}
        self._last_uptime: dict[str, int] = {}
        self._rates: dict[tuple[str, int], deque[PortRates]] = {}

    def update(
        self,
        ip: str,
        samples: dict[int, Sample],
        speeds: dict[int, int] | None = None,
        *,
        sys_uptime: int | None = None,
        max_dt: float | None = None,
    ) -> dict[int, PortRates]:
        """Applies a fresh poll; returns the rates computed this cycle.

        speeds (ifIndex -> link Mbit/s) drives the sanity check: a rate
        above 1.2x the link speed is an artifact, not traffic — the
        point is dropped and the fresh sample becomes the new baseline.

        Columns are independent: a switch that answers ifHCInOctets and
        not ifHCOutOctets gets an inbound rate and None outbound, not a
        zero that reads as "no traffic".

        If `sys_uptime` drops below the previous value (and is not a
        32-bit TimeTicks wraparound), ALL baselines for `ip` are cleared
        so ports absent from this poll cannot produce post-reboot spikes.
        If `max_dt` is given and `dt > max_dt`, the sample becomes a new
        baseline without emitting a stretched rate across the gap.
        """
        speeds = speeds or {}
        uptime = sys_uptime
        if uptime is None:
            for s in samples.values():
                if s.sys_uptime is not None:
                    uptime = s.sys_uptime
                    break
        if uptime is not None:
            prev_uptime = self._last_uptime.get(ip)
            self._last_uptime[ip] = uptime
            if prev_uptime is not None and uptime < prev_uptime:
                wrapped = (
                    prev_uptime > UPTIME_WRAP32 - UPTIME_WRAP_MARGIN
                    and uptime < UPTIME_WRAP_MARGIN
                )
                if not wrapped:
                    log.info(
                        "%s: sysUpTime reset (%d -> %d) — clearing all counter baselines",
                        ip, prev_uptime, uptime,
                    )
                    for key in [k for k in self._last if k[0] == ip]:
                        del self._last[key]
                    for if_index, cur in samples.items():
                        self._last[(ip, if_index)] = cur
                    return {}
        fresh: dict[int, PortRates] = {}
        for if_index, cur in samples.items():
            key = (ip, if_index)
            prev = self._last.get(key)
            self._last[key] = cur
            if prev is None:
                continue  # first cycle: baseline only
            dt = cur.ts - prev.ts
            if dt <= 0:
                continue
            if max_dt is not None and dt > max_dt:
                continue  # gap too wide: keep baseline fresh, emit nothing
            d_in = _octet_delta(prev.in_octets, cur.in_octets, cur.hc_in)
            d_out = _octet_delta(prev.out_octets, cur.out_octets, cur.hc_out)
            in_mbps = None if d_in is None else d_in * 8 / dt / 1e6
            out_mbps = None if d_out is None else d_out * 8 / dt / 1e6
            link_speed = speeds.get(if_index, 0)
            cap = link_speed * LINK_SPEED_MARGIN if link_speed > 0 else MAX_SANE_MBPS
            known = [r for r in (in_mbps, out_mbps) if r is not None]
            if known and max(known) > cap:
                # wraparound misfire or a reboot disguised as one
                log.debug(
                    "%s ifIndex %d: implausible rate %s/%s Mbit/s "
                    "(cap %.0f), raw octets in %s->%s out %s->%s — "
                    "baseline reset",
                    ip, if_index, in_mbps, out_mbps, cap,
                    prev.in_octets, cur.in_octets,
                    prev.out_octets, cur.out_octets,
                )
                continue

            per_min: list[float | None] = []
            for attr in (
                "in_errors", "out_errors", "in_discards", "out_discards"
            ):
                delta = _counter_delta(
                    getattr(prev, attr), getattr(cur, attr)
                )
                per_min.append(None if delta is None else delta * 60 / dt)
            sane = [r for r in per_min if r is not None]
            if sane and max(sane) > MAX_SANE_ERRORS_PER_MIN:
                log.debug(
                    "%s ifIndex %d: implausible error rate %s per minute "
                    "— baseline reset", ip, if_index, per_min,
                )
                continue

            rates = PortRates(
                ts=cur.ts,
                in_mbps=in_mbps,
                out_mbps=out_mbps,
                in_errors_per_min=per_min[0],
                out_errors_per_min=per_min[1],
                in_discards_per_min=per_min[2],
                out_discards_per_min=per_min[3],
                error_ratio=_error_ratio(prev, cur),
                seconds=dt,
            )
            fresh[if_index] = rates
            self._rates.setdefault(key, deque(maxlen=self._history)).append(rates)
        return fresh

    def current(self, ip: str, max_age: float | None = None) -> dict[int, PortRates]:
        """Latest rates of every port of a switch, however old they are.

        Age is reported, not acted on. Dropping a measurement because
        it had gone quiet made the ports panel show "—" — the same "—"
        it shows for a column the agent never answered — so a switch
        whose counters cycle had been skipped looked exactly like a
        switch that does not implement the counters. One of those is
        worth investigating and the other is not.

        `max_age` is kept for callers that genuinely want a cutoff, but
        nothing in the service passes one any more: the decision about
        what is too old to show belongs to whatever is doing the
        showing, and it needs the age to make it.
        """
        now = time.time()
        out: dict[int, PortRates] = {}
        for (sw_ip, if_index), history in self._rates.items():
            if sw_ip != ip or not history:
                continue
            latest = history[-1]
            if max_age is not None and now - latest.ts > max_age:
                continue
            out[if_index] = latest
        return out

    def history(self, ip: str, if_index: int) -> list[PortRates]:
        return list(self._rates.get((ip, if_index), ()))

    def inbound_errors(self, ip: str, if_index: int, since: float) -> int | None:
        """Inbound errors counted by the cycles that ended after `since`;
        None when none of them has an answer for the column — unknown,
        not zero."""
        total: float | None = None
        for rates in self._rates.get((ip, if_index), ()):
            if rates.ts <= since or rates.in_errors_per_min is None:
                continue
            if not rates.seconds:
                continue
            total = (total or 0.0) + rates.in_errors_per_min * rates.seconds / 60
        return None if total is None else round(total)


def rate_for_display(
    rates: dict, if_index: int, now: float, hide_age: float
) -> tuple[object | None, float | None]:
    """(the rate to show, how old the measurement is).

    Three outcomes, and the panel has to tell them apart:

    - a measurement inside the cutoff: shown, with its age;
    - a measurement past it: withheld, but the age still goes out, so
      the empty cell can say when this port was last measured;
    - no measurement at all: nothing and no age. That is the only case
      a bare "—" is allowed to mean, and before v0.6.13 the first two
      were rendered as it too.
    """
    r = rates.get(if_index)
    if r is None:
        return None, None
    age = max(now - r.ts, 0.0)
    if hide_age > 0 and age > hide_age:
        return None, age
    return r, age


FLAP_HISTORY = 64  # transitions remembered per port


@dataclass
class PortFlaps:
    """How often one port changed link state inside the window."""

    count: int
    last: float  # unix time of the most recent transition


class FlapTracker:
    """Link-state transitions per port, counted over a sliding window.

    A counters cycle is a minute apart, and a flapping port can go up
    and down four times in thirty seconds — polling oper status alone
    would see none of it. ifLastChange closes the gap: when it moves
    between two polls that report the SAME status, the link went down
    and came back (or up and went down) while nobody was looking, so
    the pair counts as two transitions rather than none.

    ifLastChange going BACKWARDS means the agent restarted its clock;
    the port's history is dropped rather than reinterpreted.
    """

    def __init__(self, window_seconds: float = 600.0):
        self.window_seconds = window_seconds
        self._oper: dict[tuple[str, int], bool] = {}
        self._last_change: dict[tuple[str, int], int] = {}
        self._events: dict[tuple[str, int], deque[float]] = {}

    def update(
        self,
        ip: str,
        oper: dict[int, bool],
        last_change: dict[int, int],
        now: float | None = None,
    ) -> dict[int, PortFlaps]:
        now = time.time() if now is None else now
        for if_index, up in oper.items():
            key = (ip, if_index)
            changed = last_change.get(if_index, 0)
            previous_up = self._oper.get(key)
            previous_change = self._last_change.get(key)
            self._oper[key] = up
            self._last_change[key] = changed
            if previous_up is None:
                continue  # first cycle: a baseline, not a transition
            if previous_change is not None and changed < previous_change:
                # the agent's uptime restarted: nothing here is comparable
                self._events.pop(key, None)
                continue
            moved = (
                previous_change is not None and changed > previous_change
            )
            if moved and previous_up == up:
                transitions = 2  # down and back up between two polls
            elif moved or previous_up != up:
                transitions = 1
            else:
                transitions = 0
            if not transitions:
                continue
            history = self._events.setdefault(key, deque(maxlen=FLAP_HISTORY))
            for _ in range(transitions):
                history.append(now)
        result: dict[int, PortFlaps] = {}
        for (sw_ip, if_index), history in self._events.items():
            if sw_ip != ip:
                continue
            while history and now - history[0] > self.window_seconds:
                history.popleft()
            result[if_index] = PortFlaps(
                count=len(history), last=history[-1] if history else 0.0
            )
        return result
