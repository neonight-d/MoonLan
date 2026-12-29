"""Pure helpers for port traffic history, rollups, validation, and sparklines.

Layer 0 module: no imports from runtime, server, poller, or routes.
All names used by other modules are public.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass

TIER_RAW = 0
TIER_5M = 300
TIER_1H = 3600

VALID_RANGES: dict[str, int] = {
    "1h": 3600,
    "24h": 86400,
    "7d": 7 * 86400,
    "30d": 30 * 86400,
}
SPARKLINE_RANGES: dict[str, int] = {
    "1h": 3600,
    "24h": 86400,
}

# Strict sanity ceiling for persisted traffic history points.
# Slightly tighter than counters.LINK_SPEED_MARGIN (1.2) so bursty
# counter anomalies are excluded from long-term charts.
TRAFFIC_SPEED_MARGIN = 1.1
MAX_SANE_BPS = 100_000_000_000  # 100 Gbit/s when link speed is unknown
# Absolute hard ceiling (1 Tbit/s) even when ifHighSpeed reports higher values,
# preventing 64-bit SQLite INTEGER overflow in rollup sums.
ABSOLUTE_MAX_BPS = 1_000_000_000_000
# Maximum expected points per /api/traffic/history response before promoting
# to a coarser rollup tier (2100 preserves 5m resolution for 7d = 2016 points).
MAX_HISTORY_POINTS = 2100

MAX_QUERY_LEN = 128
MIN_BUCKETS = 2
MAX_BUCKETS = 120
DEFAULT_BUCKETS = 30


@dataclass(frozen=True)
class TrafficSample:
    """One persisted traffic sample in bits per second."""

    device_ip: str
    port: str
    ts: int
    rx_bps: int | None
    tx_bps: int | None


def validate_rate_bps(
    mbps: float | None, speed_mbps: int = 0
) -> int | None:
    """Convert Mbit/s to validated integer bits/s, or None if invalid/outlier.

    Drops None, NaN, infinities, negative values, and spikes above
    1.1x the known link speed (or MAX_SANE_BPS when speed is unknown).
    """
    if mbps is None:
        return None
    if not isinstance(mbps, (int, float)) or isinstance(mbps, bool):
        return None
    if not math.isfinite(mbps) or mbps < 0:
        return None
    bps = round(mbps * 1_000_000)
    if bps < 0:
        return None
    cap_bps = (
        min(
            round(speed_mbps * 1_000_000 * TRAFFIC_SPEED_MARGIN),
            ABSOLUTE_MAX_BPS,
        )
        if speed_mbps > 0
        else MAX_SANE_BPS
    )
    if bps > cap_bps:
        return None
    return int(bps)


def bucket_ts(ts: int, tier: int) -> int:
    """Floor unix timestamp `ts` to the start of its `tier`-second bucket."""
    return (int(ts) // tier) * tier


def resolve_range(
    range_key: str, cfg, step_seconds: int = 60
) -> tuple[str, int, int, int]:
    """Choose the finest retention tier covering `range_key`.

    Returns ``(resolution, tier, step_seconds, gap_threshold_seconds)``
    where ``resolution`` is ``"raw"``, ``"5m"``, or ``"1h"``.
    Raises ``ValueError`` if ``range_key`` is not in ``VALID_RANGES``.
    """
    if range_key not in VALID_RANGES:
        raise ValueError(f"Unsupported traffic range: {range_key!r}")
    window_s = VALID_RANGES[range_key]
    step = max(int(step_seconds), 5)
    raw_limit = float(cfg.raw_hours) * 3600
    agg_5m_limit = float(cfg.agg_5m_days) * 86400
    if window_s <= raw_limit and (window_s // step) <= MAX_HISTORY_POINTS:
        gap = max(round(step * 2.5), step + 90)
        return "raw", TIER_RAW, step, gap
    if window_s <= agg_5m_limit and (window_s // TIER_5M) <= MAX_HISTORY_POINTS:
        return "5m", TIER_5M, TIER_5M, int(TIER_5M * 1.5)
    return "1h", TIER_1H, TIER_1H, int(TIER_1H * 1.5)


def summarize_points(
    points: list[dict], aggregated: bool = False
) -> dict[str, int | None]:
    """Compute avg/max/last summary for rx and tx across `points`."""
    rx_key = "rx_avg" if aggregated else "rx_bps"
    tx_key = "tx_avg" if aggregated else "tx_bps"
    rx_max_key = "rx_max" if aggregated else "rx_bps"
    tx_max_key = "tx_max" if aggregated else "tx_bps"

    rx_vals = [p[rx_key] for p in points if p.get(rx_key) is not None]
    tx_vals = [p[tx_key] for p in points if p.get(tx_key) is not None]
    rx_max_vals = [
        p[rx_max_key] for p in points if p.get(rx_max_key) is not None
    ]
    tx_max_vals = [
        p[tx_max_key] for p in points if p.get(tx_max_key) is not None
    ]

    return {
        "rx_avg": (sum(rx_vals) // len(rx_vals)) if rx_vals else None,
        "rx_max": max(rx_max_vals) if rx_max_vals else None,
        "rx_last": rx_vals[-1] if rx_vals else None,
        "tx_avg": (sum(tx_vals) // len(tx_vals)) if tx_vals else None,
        "tx_max": max(tx_max_vals) if tx_max_vals else None,
        "tx_last": tx_vals[-1] if tx_vals else None,
    }


def downsample_sparkline(
    points: list[dict],
    from_ts: int,
    to_ts: int,
    buckets: int = DEFAULT_BUCKETS,
    aggregated: bool = False,
) -> list[dict[str, int | None]]:
    """Bucket points into `buckets` fixed time slots with honest None gaps."""
    count = max(MIN_BUCKETS, min(MAX_BUCKETS, int(buckets)))
    span = max(int(to_ts) - int(from_ts), count)
    slot_width = span / count
    rx_key = "rx_avg" if aggregated else "rx_bps"
    tx_key = "tx_avg" if aggregated else "tx_bps"

    rx_sums = [0] * count
    rx_cnts = [0] * count
    tx_sums = [0] * count
    tx_cnts = [0] * count

    for p in points:
        ts = p.get("ts")
        if ts is None or ts < from_ts or ts > to_ts:
            continue
        idx = int((ts - from_ts) / slot_width)
        if idx >= count:
            idx = count - 1
        elif idx < 0:
            continue
        rx = p.get(rx_key)
        if rx is not None:
            rx_sums[idx] += rx
            rx_cnts[idx] += 1
        tx = p.get(tx_key)
        if tx is not None:
            tx_sums[idx] += tx
            tx_cnts[idx] += 1

    out: list[dict[str, int | None]] = []
    for i in range(count):
        slot_ts = int(from_ts + i * slot_width)
        out.append({
            "ts": slot_ts,
            "rx": (rx_sums[i] // rx_cnts[i]) if rx_cnts[i] > 0 else None,
            "tx": (tx_sums[i] // tx_cnts[i]) if tx_cnts[i] > 0 else None,
        })
    return out


def _pick_root_switch(
    switch_ips: list[str], topo: dict, adj: dict[str, set[str]]
) -> str | None:
    if not switch_ips:
        return None
    roots = sorted(
        sw["ip"]
        for sw in topo.get("switches", [])
        if sw.get("stp_root") and sw.get("ip") in adj
    )
    if roots:
        return roots[0]
    return max(sorted(switch_ips), key=lambda ip: (len(adj.get(ip, ())), ip))


def _link_total_load(
    rates: dict | None, port_idx_by_name: dict[str, int], port: str
) -> float:
    if not rates:
        return 0.0
    idx = port_idx_by_name.get(port)
    if idx is None or idx not in rates:
        return 0.0
    r = rates[idx]
    return float((r.in_mbps or 0.0) + (r.out_mbps or 0.0))


def pick_uplink_port(
    switch_ip: str,
    topo: dict,
    switch_data: dict | None = None,
    rates: dict | None = None,
    uplink_ports: set[tuple[str, str]] | None = None,
) -> tuple[str, int | None] | None:
    """Select the primary uplink `(port_name, speed_bps)` for `switch_ip`.

    Non-root switches pick the active link port toward their BFS parent
    from the STP root (fallback: max-degree switch). The root switch
    (or an isolated switch) falls back deterministically to:
      1. a configured `uplink_ports` entry on this switch;
      2. the highest-speed active inter-switch link port (tie-broken by
         current load, then port name);
      3. the highest-speed oper-up port in `switch_data[switch_ip]`.
    """
    links = topo.get("links", [])
    switches = topo.get("switches", [])
    sw_ips = [sw["ip"] for sw in switches if sw.get("ip")]
    active_links = [lk for lk in links if not lk.get("stp_blocking")]

    adj: dict[str, set[str]] = {ip: set() for ip in sw_ips}
    for lk in active_links:
        a_ip, b_ip = lk.get("a"), lk.get("b")
        if a_ip and b_ip:
            adj.setdefault(a_ip, set()).add(b_ip)
            adj.setdefault(b_ip, set()).add(a_ip)

    sw_obj = (switch_data or {}).get(switch_ip)
    port_idx_by_name: dict[str, int] = {}
    if sw_obj is not None:
        for p in sw_obj.ports.values():
            if p.name:
                port_idx_by_name.setdefault(p.name, p.if_index)

    def _speed_bps(port_name_str: str, link_speed_mbps: int = 0) -> int | None:
        if link_speed_mbps and link_speed_mbps > 0:
            return int(link_speed_mbps) * 1_000_000
        if sw_obj is not None:
            idx = port_idx_by_name.get(port_name_str)
            if idx is not None and idx in sw_obj.ports:
                sp = sw_obj.ports[idx].speed_mbps
                if sp and sp > 0:
                    return int(sp) * 1_000_000
            if idx is not None and idx < 0:
                members = sw_obj.lag_groups.get(-idx, [])
                sp = sum(
                    sw_obj.ports[m].speed_mbps
                    for m in members
                    if m in sw_obj.ports and sw_obj.ports[m].oper_up
                )
                if sp > 0:
                    return int(sp) * 1_000_000
        return None

    # 1. Non-root switch: find parent via BFS from root
    root = _pick_root_switch(sw_ips, topo, adj)
    if root and root != switch_ip and switch_ip in adj:
        parent: dict[str, str | None] = {root: None}
        queue: deque[str] = deque([root])
        while queue:
            cur = queue.popleft()
            if cur == switch_ip:
                break
            for nxt in sorted(adj.get(cur, ())):
                if nxt not in parent:
                    parent[nxt] = cur
                    queue.append(nxt)
        par_ip = parent.get(switch_ip)
        if par_ip:
            candidates = []
            for lk in active_links:
                if lk.get("a") == switch_ip and lk.get("b") == par_ip:
                    candidates.append(
                        (lk.get("a_port") or "", int(lk.get("speed_mbps") or 0))
                    )
                elif lk.get("b") == switch_ip and lk.get("a") == par_ip:
                    candidates.append(
                        (lk.get("b_port") or "", int(lk.get("speed_mbps") or 0))
                    )
            candidates = [(p, sp) for p, sp in candidates if p and p != "?"]
            if candidates:
                port_s, sp_mbps = max(
                    candidates,
                    key=lambda item: (
                        item[1],
                        _link_total_load(rates, port_idx_by_name, item[0]),
                        item[0],
                    ),
                )
                return port_s, _speed_bps(port_s, sp_mbps)

    # 2. Root or isolated switch: configured uplink_ports first
    if uplink_ports:
        ext_ports = sorted(
            port for ip, port in uplink_ports if ip == switch_ip and port
        )
        if ext_ports:
            p_name = ext_ports[0]
            return p_name, _speed_bps(p_name)

    # 3. Highest-speed active inter-switch link port
    link_cands = []
    for lk in active_links:
        if lk.get("a") == switch_ip and lk.get("a_port") and lk["a_port"] != "?":
            link_cands.append((lk["a_port"], int(lk.get("speed_mbps") or 0)))
        elif lk.get("b") == switch_ip and lk.get("b_port") and lk["b_port"] != "?":
            link_cands.append((lk["b_port"], int(lk.get("speed_mbps") or 0)))
    if link_cands:
        port_s, sp_mbps = max(
            link_cands,
            key=lambda item: (
                item[1],
                _link_total_load(rates, port_idx_by_name, item[0]),
                item[0],
            ),
        )
        return port_s, _speed_bps(port_s, sp_mbps)

    # 4. Fallback: highest-speed oper_up port on the switch
    if sw_obj is not None:
        up_ports = [
            p for p in sw_obj.ports.values() if p.oper_up and p.name
        ]
        if up_ports:
            best = max(
                up_ports,
                key=lambda p: (
                    p.speed_mbps or 0,
                    _link_total_load(rates, port_idx_by_name, p.name),
                    -abs(p.if_index),
                ),
            )
            sp = _speed_bps(best.name, best.speed_mbps or 0)
            return best.name, sp

    return None
