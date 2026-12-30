"""Update check and anonymous installation counter (Layer 0, stdlib-only).

Sends at most once a day (first run 5 minutes after startup) an HTTPS POST
to the fixed endpoint with ONLY a random UUID4 `install_id`, `__version__`,
and deployment type (`"docker"` or `"source"`). Never sends IP addresses,
configuration, hostnames, MACs, or network data. Strictly fail-silent for
air-gapped deployments: every error is logged at DEBUG only.
"""

from __future__ import annotations

import json
import logging
import os
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger("moonlan.updates")

UPDATE_PING_URL = "https://moonlan.neonight.pro/v1/ping"
RELEASE_URL_PREFIX = "https://github.com/neonight-d/MoonLan/releases/tag/v"
MAX_RESPONSE_BYTES = 4096
TIMEOUT_SECONDS = 5.0
INITIAL_DELAY_SECONDS = 300
CHECK_INTERVAL_SECONDS = 86400
SEMVER_RE = re.compile(r"^[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}$")

_TRUTHY = frozenset({"1", "true", "yes"})
_FALSY = frozenset({"0", "false", "no"})
_CONTAINER_MARKERS = ("docker", "containerd", "kubepods", "podman")


def parse_semver(value: object) -> tuple[int, int, int] | None:
    """Parse strict `X.Y.Z` into `(major, minor, patch)`, or None."""
    if not isinstance(value, str) or not SEMVER_RE.fullmatch(value):
        return None
    major, minor, patch = value.split(".")
    return int(major), int(minor), int(patch)


def is_newer(latest: str | None, current: str | None) -> bool:
    """Return True when both versions are strict SemVer and latest > current."""
    lat = parse_semver(latest)
    cur = parse_semver(current)
    if lat is None or cur is None:
        return False
    return lat > cur


def release_url(latest: str | None) -> str | None:
    """Build the GitHub release URL locally for a validated SemVer tag."""
    if parse_semver(latest) is None:
        return None
    return f"{RELEASE_URL_PREFIX}{latest}"


def detect_deployment() -> str:
    """Return `"docker"` inside a container, otherwise `"source"`."""
    try:
        if Path("/.dockerenv").exists() or Path("/run/.containerenv").exists():
            return "docker"
    except OSError:
        pass
    try:
        cgroup = Path("/proc/1/cgroup").read_text(encoding="utf-8", errors="ignore")
        lowered = cgroup.lower()
        if any(marker in lowered for marker in _CONTAINER_MARKERS):
            return "docker"
    except OSError:
        pass
    return "source"


def effective_status(
    cfg_enabled: bool,
    *,
    demo: bool = False,
    environ: Mapping[str, str] | None = None,
) -> tuple[bool, str | None]:
    """Return `(enabled, disabled_reason)` honoring demo, config, and env."""
    env = os.environ if environ is None else environ
    if demo:
        return False, "demo"
    if not cfg_enabled:
        return False, "config"
    if (env.get("DO_NOT_TRACK") or "").strip().lower() in _TRUTHY:
        return False, "do_not_track"
    if (env.get("MOONLAN_UPDATE_CHECK") or "").strip().lower() in _FALSY:
        return False, "env"
    return True, None


@dataclass(frozen=True)
class UpdateState:
    """Immutable snapshot of the latest successful update check."""

    latest: str | None = None
    checked_at: float | None = None

    def public_dict(
        self,
        current_version: str,
        cfg_enabled: bool,
        *,
        demo: bool = False,
        environ: Mapping[str, str] | None = None,
    ) -> dict:
        """Return zero-leak public status for `/api/about` and `#security`."""
        enabled, disabled_reason = effective_status(
            cfg_enabled, demo=demo, environ=environ
        )
        avail = bool(enabled and is_newer(self.latest, current_version))
        return {
            "enabled": enabled,
            "disabled_reason": disabled_reason,
            "update_available": avail,
            "latest": self.latest if enabled else None,
            "release_url": release_url(self.latest) if avail else None,
            "checked_at": self.checked_at if enabled else None,
        }


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Reject all HTTP redirects to prevent redirect-based SSRF."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(
            req.full_url, code, "Redirect blocked", headers, fp
        )


def _build_https_opener() -> urllib.request.OpenerDirector:
    """Construct an HTTPS-only opener with no File/FTP/HTTP/Proxy handlers."""
    opener = urllib.request.OpenerDirector()
    opener.add_handler(
        urllib.request.HTTPSHandler(context=ssl.create_default_context())
    )
    opener.add_handler(urllib.request.HTTPErrorProcessor())
    opener.add_handler(urllib.request.HTTPDefaultErrorHandler())
    opener.add_handler(_NoRedirectHandler())
    return opener


def ping_updates(
    install_id: str,
    version: str,
    deployment: str,
    *,
    url: str = UPDATE_PING_URL,
    timeout: float = TIMEOUT_SECONDS,
    opener=None,
) -> str | None:
    """POST anonymous ping and return validated `X.Y.Z` latest version or None."""
    try:
        parsed = urllib.parse.urlsplit(url)
        if parsed.scheme != "https" or not parsed.hostname:
            log.debug("Update check skipped: non-HTTPS or empty host URL")
            return None
        payload = json.dumps(
            {
                "id": install_id,
                "version": version,
                "deployment": deployment,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": f"MoonLan/{version}",
            },
            method="POST",
        )
        client = opener if opener is not None else _build_https_opener()
        with client.open(req, timeout=timeout) as resp:
            status = getattr(resp, "status", 200)
            if status != 200:
                log.debug("Update check skipped: HTTP status %s", status)
                return None
            raw = resp.read(MAX_RESPONSE_BYTES + 1)
        if len(raw) > MAX_RESPONSE_BYTES:
            log.debug(
                "Update check skipped: response exceeds %d bytes",
                MAX_RESPONSE_BYTES,
            )
            return None
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            log.debug("Update check skipped: response JSON is not an object")
            return None
        latest = data.get("latest")
        if parse_semver(latest) is None:
            log.debug("Update check skipped: invalid latest version %r", latest)
            return None
        return latest
    except Exception as exc:  # noqa: BLE001 — fail-silent for air-gapped networks
        log.debug("Update check skipped: %s", exc)
        return None
