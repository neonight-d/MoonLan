"""Who may do what: every route of the service, and the least it needs.

One table, here, and nowhere else. The dangerous mistake with rights
is not a wrong entry — it is a route nobody thought about, a check
forgotten on one handler among forty. So rights are not decorators
scattered through server.py: a request is matched against the app's
routes, looked up in RULES, and a route missing from RULES is for
administrators only. tests/test_access.py lists every route the app
has and fails on any that is not written down here.

The table does not apply while sign-in is off (no enabled
administrator yet): then the service works as it did before v0.7.4,
open to everyone — except for managing accounts, which is never open.
"""

from __future__ import annotations

from dataclasses import dataclass

# No sign-in: the page itself, signing in, the health check
PUBLIC = "public"
# Any role, signed in: signing out, one's own password and TOTP
SIGNED_IN = "signed_in"
VIEWER = "viewer"
USER = "user"
ADMIN = "admin"
# Administrator — and never while sign-in is off: a page that could
# create accounts before the first administrator exists would make an
# administrator of whoever found it first
ACCOUNTS = "accounts"

RANK = {"viewer": 1, "user": 2, "admin": 3}

# The web UI's own files: the static mount at "/"
STATIC = "STATIC /"

RULES: dict[str, str] = {
    # the page, and what it needs before anyone has signed in
    "GET /": PUBLIC,
    "GET /index.html": PUBLIC,
    STATIC: PUBLIC,
    # for monitoring from outside: status and version, nothing about
    # the network
    "GET /api/health": PUBLIC,
    # who am I — or "sign-in is off", which the page has to be able to
    # learn before anybody has signed in
    "GET /api/auth/me": PUBLIC,
    "POST /api/auth/login": PUBLIC,
    "POST /api/auth/totp": PUBLIC,
    "POST /api/auth/passkey/begin": PUBLIC,
    "POST /api/auth/passkey/finish": PUBLIC,

    # one's own session, password and second factor, whatever the role
    "POST /api/auth/logout": SIGNED_IN,
    "POST /api/auth/password": SIGNED_IN,
    "POST /api/auth/totp/setup": SIGNED_IN,
    "POST /api/auth/totp/confirm": SIGNED_IN,
    "POST /api/auth/passkeys/begin": SIGNED_IN,
    "POST /api/auth/passkeys/finish": SIGNED_IN,
    "DELETE /api/auth/passkeys/{key_id}": SIGNED_IN,
    # one's own notifications (v0.8.4): the account of the session and
    # no other, any role — and never the console, which is nobody's
    "GET /api/me/notifications": SIGNED_IN,
    "POST /api/me/notifications/email": SIGNED_IN,
    "POST /api/me/notifications/email/confirm": SIGNED_IN,
    "POST /api/me/notifications/telegram": SIGNED_IN,
    "GET /api/me/notifications/telegram": SIGNED_IN,
    "PATCH /api/me/notifications/{channel}": SIGNED_IN,
    "POST /api/me/notifications/{channel}/test": SIGNED_IN,
    "DELETE /api/me/notifications/{channel}": SIGNED_IN,

    # looking: the map, cards, ports, STP, the journal, alarms
    "GET /api/topology": VIEWER,
    "GET /api/switch/{ip}/ports": VIEWER,
    "GET /api/stp": VIEWER,
    "GET /api/alarms": VIEWER,
    "GET /api/journal": VIEWER,
    "GET /api/node-menu": VIEWER,
    "GET /api/actions": VIEWER,
    "GET /api/layout": VIEWER,
    "GET /api/notes": VIEWER,
    "GET /api/notes/export": VIEWER,
    "GET /api/search": VIEWER,
    "GET /api/skipped-oids": VIEWER,
    "GET /api/polling": VIEWER,
    "GET /api/status": VIEWER,
    # About (v0.8.1): what runs; the server block inside for admins only
    "GET /api/about": VIEWER,
    "GET /api/about/license": VIEWER,
    # Settings (v0.8.4): every role reads them — read-only, with the
    # reason, not hidden; the shared recipients' addresses for admins only
    "GET /api/settings": VIEWER,
    # Traffic history (v0.9.0): read-only time-series and uplink sparklines
    "GET /api/traffic/history": VIEWER,
    "GET /api/traffic/sparklines": VIEWER,

    # doing: the server runs something, or the shared picture changes.
    # Even a ping is the server acting on somebody's request, so a
    # viewer has none of it.
    "POST /api/actions": USER,
    # the result is also checked against who started it (server.py)
    "GET /api/actions/{job_id}": USER,
    "POST /api/alarms/{alarm_id}/clear": USER,
    "PATCH /api/host/{mac}": USER,
    "PATCH /api/layout": USER,
    "PATCH /api/layout/{node_id:path}": USER,
    "DELETE /api/layout/{node_id:path}": USER,
    # a node's name and note: a person's word, on the shared map
    "PUT /api/notes/{node_id:path}": USER,
    "DELETE /api/notes/{node_id:path}": USER,
    "POST /api/notes/{node_id:path}/move": USER,
    "POST /api/scan": USER,

    # the whole shared picture at once, for everybody at once
    "PUT /api/layout": ADMIN,
    "DELETE /api/layout": ADMIN,
    # names and notes from a file, for the whole map at once
    "POST /api/notes/import": ADMIN,
    # What everybody's map shows and whom alarms wake
    "PUT /api/settings": ADMIN,
    "DELETE /api/settings/{key}": ADMIN,
    "POST /api/settings/test/{channel}": ADMIN,
    # Security & setup overview (v0.8.22): zero-leak aggregate checks
    "GET /api/security": ADMIN,

    # accounts: administrators, and only once sign-in is on
    "GET /api/users": ACCOUNTS,
    "POST /api/users": ACCOUNTS,
    "PATCH /api/users/{name}": ACCOUNTS,
    "POST /api/users/{name}/password": ACCOUNTS,
    "POST /api/users/{name}/reset-totp": ACCOUNTS,
    "DELETE /api/users/{name}/passkeys/{key_id}": ACCOUNTS,
    "POST /api/users/{name}/reset-passkeys": ACCOUNTS,
    "POST /api/users/{name}/unlock": ACCOUNTS,
    "POST /api/users/{name}/logout": ACCOUNTS,
    "DELETE /api/users/{name}": ACCOUNTS,
    "DELETE /api/users/{name}/notifications": ACCOUNTS,

    # FastAPI's own description of the API: a map of every door, so
    # not for everybody
    "GET /openapi.json": ADMIN,
    "GET /docs": ADMIN,
    "GET /docs/oauth2-redirect": ADMIN,
    "GET /redoc": ADMIN,
}


def rule_for(key: str) -> str:
    """The rule for "METHOD /path/template"; not written down means
    administrators only."""
    return RULES.get(key, ADMIN)


@dataclass(frozen=True)
class Principal:
    """Who is asking."""

    name: str
    role: str
    user_id: int | None = None
    session: str = ""          # the session's token hash
    # "password" or "totp": signed in, but with one thing to do before
    # anything else — see STEP_ROUTES
    step: str | None = None
    # diag, signed in from the server's shell: reads, nothing more
    console: bool = False


@dataclass(frozen=True)
class Refusal:
    status: int
    body: dict


# What a session with a step still to do may call. Nothing else, or a
# password marked "change at next sign-in" and an administrator with
# no second factor would be only a suggestion.
STEP_ROUTES: dict[str, set[str]] = {
    "password": {"POST /api/auth/password", "POST /api/auth/logout"},
    # an administrator without a second factor: TOTP or a key
    "totp": {"POST /api/auth/totp/setup", "POST /api/auth/totp/confirm",
             "POST /api/auth/passkeys/begin", "POST /api/auth/passkeys/finish",
             "POST /api/auth/logout"},
}


# What the server's console may write besides reading (v0.8.0): importing
# notes, `python -m moonlan.notes import`. Its token is a file only the
# service's own user can read — whoever can read it can write the
# database directly anyway; through the API the import gets the same
# checks, the same report and a journal entry as "@console".
CONSOLE_WRITES = {"POST /api/notes/import"}


def decide(key: str, principal: Principal | None,
           sign_in_on: bool) -> Refusal | None:
    """None when the request may go ahead; otherwise why not."""
    rule = rule_for(key)
    if rule == PUBLIC:
        return None
    if not sign_in_on:
        if rule in (SIGNED_IN, ACCOUNTS):
            return Refusal(403, {"error": "sign_in_off"})
        return None
    if principal is None:
        return Refusal(401, {"error": "sign_in_required"})
    if principal.console:
        if rule == VIEWER and key.startswith("GET "):
            return None
        if key in CONSOLE_WRITES:
            return None
        return Refusal(403, {"error": "forbidden", "need": rule})
    if principal.step:
        if key in STEP_ROUTES.get(principal.step, ()):
            return None
        return Refusal(403, {"error": "step_required", "step": principal.step})
    if rule == SIGNED_IN:
        return None
    need = ADMIN if rule == ACCOUNTS else rule
    if RANK.get(principal.role, 0) >= RANK[need]:
        return None
    return Refusal(
        403, {"error": "forbidden", "need": need, "role": principal.role}
    )
