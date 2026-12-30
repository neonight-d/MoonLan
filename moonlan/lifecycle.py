"""The life of the service: its start, its loops, its end (v0.8.14).

lifespan — what the start does before the first request, in its order,
and what the end undoes — and the loops it starts: the scan, ping,
the counters, the leak watch, the certificate and the daily cleanup,
each sleeping its interval, cut short when Settings change it — and
since v0.8.19 a seventh, the recheck of names from reverse DNS, which
the demo does not start. Moved
out of server.py word for word, the fourth stage of taking it apart
(docs/ARCHITECTURE.md); the state is read as rt.X when they run.
Nothing here imports moonlan.server or a module of routes.
"""

from __future__ import annotations

import asyncio
import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI

from . import demo, updates
from .housekeeping import (
    CERT_CHECK_SECONDS,
    CLEANUP_SECONDS,
    RESOURCE_LOG_SECONDS,
    check_certificate_end,
    check_for_updates,
    drop_unpinned_positions,
    hide_confirmed_copies,
    purge_copies,
    purge_invalid_macs,
    purge_journal,
    purge_old_hosts,
    purge_traffic,
    resource_usage,
)
from .mapping.hosts import DNSPYTHON, DNSPYTHON_MISSING, load_held_names, recheck_names
from .mapping.upkeep import purge_layout
from .poller import restore_readings, run_counters, run_ping, run_scan
from .runtime import rt
from .startup import (
    log_certificate,
    log_config,
    configure_logging,
    start_redirect_listener,
)

log = logging.getLogger("moonlan")


async def sleep_interval(key: str, seconds) -> None:
    """Sleeps until the next run is due: `seconds()` after the sleep
    began. A changed interval wakes it, and the due time is counted
    again from the same start — a shorter one may be due at once.
    `seconds()` None — only on request: until the interval changes."""
    began = time.monotonic()
    changed = rt.interval_changed[key]
    while True:
        changed.clear()
        interval = seconds()
        if interval is None:
            await changed.wait()
            continue
        left = began + interval - time.monotonic()
        if left <= 0:
            return
        try:
            await asyncio.wait_for(changed.wait(), left)
        except asyncio.TimeoutError:
            return


def _scan_seconds() -> float | None:
    # 0 — only on request (the Actions menu, /api/scan), as documented;
    # before v0.8.4 it meant once an hour
    interval = rt.config.scan_interval_minutes
    return interval * 60 if interval > 0 else None


async def periodic_scan() -> None:
    while True:
        try:
            await run_scan()
        except Exception as exc:
            # The map from the previous scan stays on screen; what
            # changes is that the header now says the last attempt
            # failed, and with what
            rt.state.scan_failed(exc)
            log.exception("Network scan failed")
        await sleep_interval("scan_interval_minutes", _scan_seconds)


async def periodic_ping() -> None:
    while True:
        try:
            await run_ping()
        except Exception:
            log.exception("Ping monitoring failed")
        await sleep_interval(
            "ping_interval_seconds", lambda: max(rt.config.ping_interval_seconds, 1)
        )


async def periodic_counters() -> None:
    while True:
        try:
            await run_counters()
        except Exception:
            log.exception("Counter polling failed")
        await sleep_interval(
            "counters_interval_seconds",
            lambda: max(rt.config.counters_interval_seconds, 5),
        )


async def periodic_cleanup() -> None:
    while True:
        await asyncio.sleep(CLEANUP_SECONDS)
        try:
            await purge_old_hosts()
            await purge_journal()
            await purge_copies()
            await purge_traffic()
            await rt.alarm_engine.clear_missing_hosts(
                set(await asyncio.to_thread(rt.db.hosts_by_mac))
            )
            if rt.layout_purged:
                # the map exists: a scan has run since the start
                await purge_layout()
        except Exception:
            log.exception("Cleanup failed")


async def periodic_resource_log() -> None:
    while True:
        await asyncio.sleep(RESOURCE_LOG_SECONDS)
        try:
            fds, rss = resource_usage()
            # INFO on purpose: the leak watch must be visible in
            # journalctl at the default log level
            log.info("open fds: %d, rss: %d kB", fds, rss)
        except OSError:
            pass  # not a Linux /proc — skip silently


async def periodic_certificate_check() -> None:
    await asyncio.sleep(updates.INITIAL_DELAY_SECONDS)
    try:
        await check_for_updates()
    except Exception:
        log.debug("Update check failed", exc_info=True)
    await asyncio.sleep(max(0, CERT_CHECK_SECONDS - updates.INITIAL_DELAY_SECONDS))
    while True:
        try:
            await check_certificate_end()
        except Exception:
            log.exception("Certificate check failed")
        try:
            await check_for_updates()
        except Exception:
            log.debug("Update check failed", exc_info=True)
        await asyncio.sleep(CERT_CHECK_SECONDS)


# The names from reverse DNS asked about again (v0.8.19): a pass every
# ten minutes, the first five minutes after the start; each pass takes
# at most thirty of the names due (mapping/hosts.py). Not in the demo,
# whose *.demo.lan names no DNS knows.
NAME_RECHECK_FIRST_SECONDS = 5 * 60
NAME_RECHECK_SECONDS = 10 * 60


async def periodic_name_recheck() -> None:
    await asyncio.sleep(NAME_RECHECK_FIRST_SECONDS)
    while True:
        try:
            await recheck_names()
        except Exception:
            log.exception("Reverse DNS recheck failed")
        await asyncio.sleep(NAME_RECHECK_SECONDS)


def log_dns_tools() -> None:
    """One line at the start when dnspython is missing (v0.8.20)"""
    if not DNSPYTHON:
        log.info(DNSPYTHON_MISSING)


def loops() -> list:
    """The loops the start begins, in their order: the six, and the
    recheck of names but in the demo"""
    every = [
        periodic_scan,
        periodic_ping,
        periodic_counters,
        periodic_resource_log,
        periodic_certificate_check,
        periodic_cleanup,
    ]
    if not rt.config.demo:
        every.append(periodic_name_recheck)
    return every


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    log_config()
    if rt.config.demo:
        log.info("MoonLan started in DEMO mode (virtual network)")
        await asyncio.to_thread(demo.seed_notes, rt.db)
        await asyncio.to_thread(demo.seed_reading, rt.db)
        await asyncio.to_thread(demo.seed_stale_alarm, rt.db)
        rt.router_ports.update(demo.demo_router_ports())
        await asyncio.to_thread(demo.seed_traffic_history, rt.db)
    elif not rt.config.switches:
        log.warning(
            "No switches are configured in config.yaml. Add addresses to "
            "the switches section or start with MOONLAN_DEMO=1."
        )
    await asyncio.to_thread(rt.sign_in.log_state)
    await asyncio.to_thread(
        rt.sign_in.write_console_token, rt.config.users_db_path() + ".console"
    )
    await purge_invalid_macs()
    await purge_old_hosts()
    await purge_journal()
    await purge_copies()
    await purge_traffic()
    await hide_confirmed_copies()
    await drop_unpinned_positions()
    # names the recheck took off lately stay off after a restart (v0.8.20)
    await load_held_names()
    log_dns_tools()
    await rt.alarm_engine.load()
    await rt.alarm_engine.clear_missing_hosts(
        set(await asyncio.to_thread(rt.db.hosts_by_mac))
    )
    # the map from the readings saved before the restart, at once
    try:
        await restore_readings()
    except Exception:
        log.exception("Restoring the saved switch readings failed")
    log_certificate()
    await check_certificate_end()
    # a Telegram link made just before a restart still works
    if await asyncio.to_thread(rt.accounts.waiting_links, time.time()):
        rt.personal.ensure_polling()
    redirect = await start_redirect_listener()
    tasks = [asyncio.create_task(loop()) for loop in loops()]
    yield
    for task in tasks:
        task.cancel()
    if redirect is not None:
        redirect.close()
    rt.sign_in.remove_console_token()
