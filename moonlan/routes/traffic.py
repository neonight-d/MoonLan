"""Read-only HTTP API for port and LAG traffic history and sparklines (v0.9.0).

Layer 4 module: imports only layers <= 2 and routes.common. Never imports
moonlan.server, moonlan.poller, or moonlan.lifecycle.
"""

from __future__ import annotations

import asyncio
import time

from fastapi import APIRouter, Query

from .. import traffic
from ..derived import lag_groups, uplink_ports
from ..runtime import rt
from ..topology import port_name
from .common import refuse

router = APIRouter()


def _resolve_port_speed_bps(device_ip: str, target_port: str) -> int | None:
    """Resolve current known port or active LAG speed in bits/s."""
    sw = rt.switch_data.get(device_ip)
    if sw is not None:
        for p in sw.ports.values():
            if (p.name or str(p.if_index)) == target_port:
                if p.if_index < 0:
                    members = sw.lag_groups.get(-p.if_index, [])
                    sp = sum(
                        sw.ports[m].speed_mbps
                        for m in members
                        if m in sw.ports and sw.ports[m].oper_up
                    )
                    return int(sp) * 1_000_000 if sp > 0 else None
                if p.speed_mbps and p.speed_mbps > 0:
                    return int(p.speed_mbps) * 1_000_000
                return None
        for agg, members in lag_groups(sw).items():
            if port_name(sw, agg) == target_port:
                sp = sum(
                    sw.ports[m].speed_mbps
                    for m in members
                    if m in sw.ports and sw.ports[m].oper_up
                )
                if not sp and agg > 0 and agg in sw.ports:
                    sp = sw.ports[agg].speed_mbps or 0
                return int(sp) * 1_000_000 if sp > 0 else None
    r_ports = rt.router_ports.get(device_ip)
    if r_ports:
        for p in r_ports.values():
            if (p.name or str(p.if_index)) == target_port:
                return int(p.speed_mbps) * 1_000_000 if p.speed_mbps > 0 else None
    return None


def _pick_router_port(
    router_ip: str, fallback_sw: str = "", fallback_port: str = ""
) -> tuple[str, str, int | None] | None:
    """Choose `(device_ip, port_name, speed_bps)` for a router node sparkline."""
    r_ports = rt.router_ports.get(router_ip)
    if r_ports:
        up_ports = [p for p in r_ports.values() if p.oper_up and p.name]
        if up_ports:
            # Prefer bond/LAG interface (non-physical), then highest speed
            best = max(
                up_ports,
                key=lambda p: (not p.is_physical, p.speed_mbps or 0, -p.if_index),
            )
            sp = int(best.speed_mbps) * 1_000_000 if best.speed_mbps > 0 else None
            return router_ip, best.name, sp
    if fallback_sw and fallback_port:
        return fallback_sw, fallback_port, _resolve_port_speed_bps(
            fallback_sw, fallback_port
        )
    return None


@router.get("/api/traffic/history")
async def api_traffic_history(
    device: str = Query(""),
    port: str = Query(""),
    range: str = Query("24h"),
):
    device = device.strip()
    port = port.strip()
    range_key = range.strip()
    if (
        not device
        or not port
        or len(device) > traffic.MAX_QUERY_LEN
        or len(port) > traffic.MAX_QUERY_LEN
    ):
        return refuse("invalid_params", 400)
    if range_key not in traffic.VALID_RANGES:
        return refuse("invalid_range", 400)

    now = int(time.time())
    window_s = traffic.VALID_RANGES[range_key]
    from_ts = now - window_s
    step_cfg = max(int(rt.config.counters_interval_seconds), 5)
    cfg = rt.config.traffic_history
    if not cfg.enabled:
        return {
            "enabled": False,
            "device": device,
            "port": port,
            "range": range_key,
            "resolution": "raw",
            "step_seconds": step_cfg,
            "gap_threshold_seconds": 0,
            "speed_bps": None,
            "from_ts": from_ts,
            "to_ts": now,
            "points": [],
            "summary": traffic.summarize_points([], aggregated=False),
        }

    resolution, tier, step_s, gap_s = traffic.resolve_range(
        range_key, cfg, step_cfg
    )
    if tier == traffic.TIER_RAW:
        points = await asyncio.to_thread(
            rt.db.query_traffic_raw, device, port, from_ts, now
        )
    else:
        points = await asyncio.to_thread(
            rt.db.query_traffic_rollup, tier, device, port, from_ts, now
        )
    speed_bps = _resolve_port_speed_bps(device, port)
    summary = traffic.summarize_points(points, aggregated=(tier != traffic.TIER_RAW))
    return {
        "enabled": True,
        "device": device,
        "port": port,
        "range": range_key,
        "resolution": resolution,
        "step_seconds": step_s,
        "gap_threshold_seconds": gap_s,
        "speed_bps": speed_bps,
        "from_ts": from_ts,
        "to_ts": now,
        "points": points,
        "summary": summary,
    }


@router.get("/api/traffic/sparklines")
async def api_traffic_sparklines(
    range: str = Query("1h"),
    buckets: int = Query(traffic.DEFAULT_BUCKETS),
):
    range_key = range.strip()
    if range_key not in traffic.SPARKLINE_RANGES:
        return refuse("invalid_range", 400)
    clamped = max(traffic.MIN_BUCKETS, min(traffic.MAX_BUCKETS, int(buckets)))

    now = int(time.time())
    window_s = traffic.SPARKLINE_RANGES[range_key]
    from_ts = now - window_s
    step_cfg = max(int(rt.config.counters_interval_seconds), 5)
    cfg = rt.config.traffic_history
    if not cfg.enabled:
        return {
            "enabled": False,
            "range": range_key,
            "from_ts": from_ts,
            "to_ts": now,
            "step_seconds": step_cfg,
            "items": {},
        }

    resolution, tier, step_s, _gap_s = traffic.resolve_range(
        range_key, cfg, step_cfg
    )
    aggregated = tier != traffic.TIER_RAW
    topo = rt.state.as_dict()
    ext_ports = uplink_ports()

    targets: list[tuple[str, str, str, int | None]] = []
    for sw in topo.get("switches", []):
        ip = sw.get("ip") or ""
        if not ip:
            continue
        picked = traffic.pick_uplink_port(
            ip,
            topo,
            rt.switch_data,
            rt.counter_store.current(ip),
            uplink_ports=ext_ports,
        )
        if picked is not None:
            targets.append((f"sw:{ip}", ip, picked[0], picked[1]))

    for section, prefix in (("hosts", "host:"), ("bridges", "")):
        for node in topo.get(section, []):
            router_ip = node.get("router_ip") or ""
            if not router_ip:
                continue
            mac = node.get("mac") or ""
            node_id = node.get("id") or (prefix + mac if mac else "")
            if not node_id:
                continue
            chosen = _pick_router_port(
                router_ip, node.get("switch") or "", node.get("port") or ""
            )
            if chosen is not None:
                targets.append((node_id, chosen[0], chosen[1], chosen[2]))

    def _load_all() -> dict[str, dict]:
        out: dict[str, dict] = {}
        cache: dict[tuple[str, str], list[dict]] = {}
        for node_id, dev_ip, port_s, speed_bps in targets:
            key = (dev_ip, port_s)
            pts = cache.get(key)
            if pts is None:
                if aggregated:
                    pts = rt.db.query_traffic_rollup(
                        tier, dev_ip, port_s, from_ts, now
                    )
                else:
                    pts = rt.db.query_traffic_raw(dev_ip, port_s, from_ts, now)
                cache[key] = pts
            bucketed = traffic.downsample_sparkline(
                pts, from_ts, now, clamped, aggregated=aggregated
            )
            rx_vals = [b["rx"] for b in bucketed if b["rx"] is not None]
            tx_vals = [b["tx"] for b in bucketed if b["tx"] is not None]
            out[node_id] = {
                "device": dev_ip,
                "port": port_s,
                "speed_bps": speed_bps,
                "resolution": resolution,
                "rx_last": rx_vals[-1] if rx_vals else None,
                "tx_last": tx_vals[-1] if tx_vals else None,
                "rx_peak": max(rx_vals) if rx_vals else None,
                "tx_peak": max(tx_vals) if tx_vals else None,
                "points": bucketed,
            }
        return out

    items = await asyncio.to_thread(_load_all)
    return {
        "enabled": True,
        "range": range_key,
        "from_ts": from_ts,
        "to_ts": now,
        "step_seconds": step_s,
        "items": items,
    }
