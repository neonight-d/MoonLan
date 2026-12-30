# MoonLan API

The web interface is a client of this API like any other. Everything is
JSON over HTTP on `listen.host:listen.port` (by default `0.0.0.0:8080`),
or over HTTPS with `listen.tls_cert` — see [HTTPS.md](HTTPS.md).

## Signing in and rights

Until an enabled administrator exists, sign-in is off and every route
except account management is open, as it was before v0.7.4. The first
administrator is created on the server with
`python -m moonlan.users add <name> --role admin` (see
[SIGN-IN.md](SIGN-IN.md)); from the next request on, every route needs
the role written for it in `moonlan/access.py`.

- **401** `{"error": "sign_in_required"}` — no session, or one that
  has ended.
- **403** `{"error": "forbidden", "need": "user", "role": "viewer"}` —
  signed in, but the route needs another role.
- **403** `{"error": "step_required", "step": "password" | "totp"}` —
  signed in with something to do first: a new password after a
  temporary one, or (an administrator) binding a second factor.
- **403** `{"error": "bad_origin"}` — a changing request (anything but
  `GET`/`HEAD`) must carry an `Origin` equal to the map's own address,
  or to `listen.public_url`. Browsers send one; a script must send it
  too.
- **403** `{"error": "https_required", "url": "https://…/"}` — a
  password sent over plain HTTP while `listen.public_url` is https.
- **403** `{"error": "sign_in_off"}` — account management and one's own
  settings while sign-in is not set up.

The session is a cookie, `moonlan_session`: `HttpOnly`,
`SameSite=Strict`, `Path=/`; over HTTPS it is
`__Host-moonlan_session`, also `Secure`. It ends after
`auth.session_idle_hours` without a request and after
`auth.session_max_days` in any case.

`python -m moonlan.diag`, run on the server, reads the token the
service writes next to its database at every start
(`<db_path>.console`, mode 0600) and sends it as the
`X-MoonLan-Console` header: a viewer that may only `GET`.

### Routes and roles

Roles, from least to most: `public` — no sign-in; `signed_in` — any
role, one's own session and settings; `viewer`; `user`; `admin`;
`accounts` — an administrator, and never while sign-in is off. A route
missing from the table in the code is for administrators only.

This table is checked against `moonlan/access.py` by
`tests/test_docs.py`: a route added to one and not the other fails the
tests.

<!-- routes:begin -->
| Method | Route | Role |
|---|---|---|
| GET | `/` | public |
| GET | `/index.html` | public |
| GET | `/{file}` (the web interface's files) | public |
| GET | `/api/health` | public |
| GET | `/api/auth/me` | public |
| POST | `/api/auth/login` | public |
| POST | `/api/auth/totp` | public |
| POST | `/api/auth/passkey/begin` | public |
| POST | `/api/auth/passkey/finish` | public |
| POST | `/api/auth/logout` | signed_in |
| POST | `/api/auth/password` | signed_in |
| POST | `/api/auth/totp/setup` | signed_in |
| POST | `/api/auth/totp/confirm` | signed_in |
| POST | `/api/auth/passkeys/begin` | signed_in |
| POST | `/api/auth/passkeys/finish` | signed_in |
| DELETE | `/api/auth/passkeys/{key_id}` | signed_in |
| GET | `/api/me/notifications` | signed_in |
| POST | `/api/me/notifications/email` | signed_in |
| POST | `/api/me/notifications/email/confirm` | signed_in |
| POST | `/api/me/notifications/telegram` | signed_in |
| GET | `/api/me/notifications/telegram` | signed_in |
| PATCH | `/api/me/notifications/{channel}` | signed_in |
| POST | `/api/me/notifications/{channel}/test` | signed_in |
| DELETE | `/api/me/notifications/{channel}` | signed_in |
| GET | `/api/topology` | viewer |
| GET | `/api/switch/{ip}/ports` | viewer |
| GET | `/api/stp` | viewer |
| GET | `/api/alarms` | viewer |
| GET | `/api/journal` | viewer |
| GET | `/api/node-menu` | viewer |
| GET | `/api/actions` | viewer |
| GET | `/api/layout` | viewer |
| GET | `/api/notes` | viewer |
| GET | `/api/notes/export` | viewer |
| GET | `/api/search` | viewer |
| GET | `/api/skipped-oids` | viewer |
| GET | `/api/polling` | viewer |
| GET | `/api/status` | viewer |
| GET | `/api/about` | viewer |
| GET | `/api/about/license` | viewer |
| GET | `/api/settings` | viewer |
| GET | `/api/traffic/history` | viewer |
| GET | `/api/traffic/sparklines` | viewer |
| POST | `/api/actions` | user |
| GET | `/api/actions/{job_id}` | user |
| POST | `/api/alarms/{alarm_id}/clear` | user |
| PATCH | `/api/host/{mac}` | user |
| PATCH | `/api/layout` | user |
| PATCH | `/api/layout/{node_id:path}` | user |
| DELETE | `/api/layout/{node_id:path}` | user |
| PUT | `/api/notes/{node_id:path}` | user |
| DELETE | `/api/notes/{node_id:path}` | user |
| POST | `/api/notes/{node_id:path}/move` | user |
| POST | `/api/scan` | user |
| PUT | `/api/layout` | admin |
| DELETE | `/api/layout` | admin |
| POST | `/api/notes/import` | admin |
| PUT | `/api/settings` | admin |
| DELETE | `/api/settings/{key}` | admin |
| POST | `/api/settings/test/{channel}` | admin |
| GET | `/api/security` | admin |
| GET | `/api/users` | accounts |
| POST | `/api/users` | accounts |
| PATCH | `/api/users/{name}` | accounts |
| POST | `/api/users/{name}/password` | accounts |
| POST | `/api/users/{name}/reset-totp` | accounts |
| DELETE | `/api/users/{name}/passkeys/{key_id}` | accounts |
| POST | `/api/users/{name}/reset-passkeys` | accounts |
| POST | `/api/users/{name}/unlock` | accounts |
| POST | `/api/users/{name}/logout` | accounts |
| DELETE | `/api/users/{name}` | accounts |
| DELETE | `/api/users/{name}/notifications` | accounts |
| GET | `/openapi.json` | admin |
| GET | `/docs` | admin |
| GET | `/docs/oauth2-redirect` | admin |
| GET | `/redoc` | admin |
<!-- routes:end -->

## Health

### GET /api/health

Without sign-in, for a service manager, a reverse proxy or an outside
monitor. It says the web process is up and which version it is — and
nothing about the network:

~~~json
{"status": "ok", "version": "0.7.5"}
~~~

Scan progress, the last error and the switches that ran out of time are
in `/api/status`, which needs a viewer. See [HEALTHCHECK.md](HEALTHCHECK.md).

## About

### GET /api/about

What the page's "About" shows: the version, the build — the short hash
of the commit the service was started from, read out of `.git` at
startup without running `git`; `null` when it runs from no clone — the
copyright line of `LICENSE`, the components with the versions
**installed** (`null` for one that is not: `fido2`, `cryptography`, and
`dnspython` are optional) and their licences, and the IEEE register of
makers.

~~~json
{
  "version": "0.8.1",
  "build": "317bd0c",
  "copyright": "2026 neonight-d",
  "components": [
    {"name": "FastAPI", "version": "0.141.1", "license": "MIT", "where": "server"},
    {"name": "fido2", "version": null, "license": "BSD-2-Clause, Apache-2.0, MPL-2.0", "where": "server"},
    {"name": "cryptography", "version": "44.0.0", "license": "Apache-2.0 OR BSD-3-Clause", "where": "server"},
    {"name": "vis-network", "version": "9.1.9", "license": "Apache-2.0 OR MIT", "where": "browser"}
  ],
  "ieee": {"loaded": true, "date": 1792050000.0, "command": "python -m moonlan.oui update"},
  "server": {
    "python": "3.13.5", "os": "Linux, Debian GNU/Linux 13 (trixie)",
    "started_at": 1792750000.0, "uptime": 7260,
    "sign_in": true, "https": "own"
  }
}
~~~

`ieee.date` is when the oldest of the register's files was written.
`updates` reports the update-check status (`enabled`, `disabled_reason`,
`update_available`, `latest`, `release_url`, `checked_at`) — never the
anonymous `install_id`. `release_url` is built locally only for a valid
`X.Y.Z` release tag newer than the running version.
`server` is in the answer to an administrator only — and to everybody
while sign-in is off: the system and its distribution are something to
look exploits up for, not something a reader of the map needs. `https`
is `own` (MoonLan serves it), `proxy` (a trusted proxy in front) or
`off`.

### GET /api/about/license

The `LICENSE` file as `text/plain`: MIT asks for the text to go with
every copy. `404 {"error": "no_license"}` when the service runs without
it.

## Security overview

### GET /api/security

Administrator only (open while sign-in is off, so the missing
administrator warning stays visible). Returns aggregate zero-leak
security and setup checks — no SNMP communities, passphrases, keys,
SNMPv3 usernames, login names, filesystem paths, or raw helper errors:

~~~json
{
  "demo": false,
  "summary": {"critical": 0, "warning": 1, "ok": 12},
  "categories": ["access", "transport", "snmp", "setup"],
  "checks": [
    {
      "id": "snmp_mode",
      "category": "snmp",
      "status": "ok",
      "code": "snmp_mixed",
      "params": {"v3": 1, "v2c": 4},
      "remediation": null,
      "action": null
    }
  ]
}
~~~

## Settings (v0.8.4)

What the map shows and how alarms rise, changed from the page; kept in
the database. The keys are the `config.yaml` paths they had until
v0.8.3 — [CONFIGURATION.md](CONFIGURATION.md#in-settings-since-v084)
lists them with their ranges.

### GET /api/settings

Every setting, for every role: its description, value, default, where
the value comes from (`database` or `default`) and who changed it last
(`config.yaml` for a value moved from the file at a start). `applies`
says when a change takes effect: `now`, `next_scan`, `next_cycle` (the
next ping or counters cycle) or `next_cleanup`. `label` and `hint` are
the page's i18n keys.

~~~json
{
  "settings": [
    {"key": "offline_group_threshold", "kind": "int", "section": "map",
     "applies": "next_scan", "unit": "devices", "min": 0, "max": 1000,
     "default": 2, "value": 3, "source": "database",
     "updated_at": 1792750000.0, "updated_by": "anna",
     "label": "set_offline_group_threshold",
     "hint": "setHint_offline_group_threshold"},
    {"key": "notifications.email.mail_to", "kind": "list", "item": "email",
     "section": "recipients", "applies": "now", "value": null, "count": 2,
     "hidden": true, "...": "..."}
  ],
  "sections": ["map", "polling", "thresholds", "channels", "recipients"],
  "alarm_types": ["host_down", "switch_down", "..."],
  "channels": {
    "email": {"ready": true},
    "telegram": {"ready": false, "why": "no_token"},
    "syslog": {"ready": false, "why": "off"}
  },
  "can_edit": false,
  "sign_in": true
}
~~~

A `choice` (v0.8.15) is one of a few values, listed in `options`:
`notifications.language` is `{"kind": "choice", "options": ["en", "ru"],
"default": "en", …}`, drawn by the page as a row of buttons.

`alarm_notify` is a table, alarm type → channels. The shared
recipients' addresses are in the answer to an administrator (and to
everybody while sign-in is off); to anybody else `value` is `null`,
with `count` and `hidden: true`. A channel is `ready` when
`config.yaml` enables it and gives it what it needs; `why` is `off`,
`no_server` (no `smtp_host`) or `no_token` — nothing else about it is
sent: the SMTP password and the bot token never leave `config.yaml`.

### PUT /api/settings

A partial `{key: value}`: everything is checked first, then everything
is written and applied — or nothing is. `alarm_notify` may name only
the types it changes. One journal entry `settings_changed` per save,
with each change as `{key, from, to}` (a recipients' list by its
length only, `count: true`), and one line in the service's log.

~~~json
{"offline_group_threshold": 3, "alarm_notify": {"port_util": ["syslog"]}}
~~~

`200` — `changed` and the whole answer of `GET /api/settings`. `400` —
an error per key, as a code with its parameters, worded by the page:

~~~json
{"errors": {
  "scan_interval_minutes": {"code": "range", "min": 0, "max": 1440},
  "no_such_key": {"code": "unknown"},
  "monitored_by_default": {"code": "type", "kind": "bool"},
  "notifications.email.mail_to": {"code": "email", "value": "anna@"},
  "alarm_notify": {"code": "channel", "value": "sms", "where": "alarm_notify.new_mac"}
}}
~~~

Other codes: `chat_id`, `too_many` (`max`), `alarm_type`, `choice`
(`options` — a value not among a choice's, v0.8.15).

### DELETE /api/settings/{key}

Back to the default; the answer as for `PUT`. `404
{"error": "unknown_setting"}`.

### POST /api/settings/test/{channel}

A test message to the shared recipients of `email`, `telegram` or
`syslog`: `{"sent": 2, "failed": 0}` (`"demo": true` in demo mode, where
nothing leaves the machine), in the shared channels' language
(`notifications.language`, v0.8.15). `409 {"error": "channel_off", "why": …}`,
`409 {"error": "no_recipients"}`, `404 {"error": "unknown_channel"}`.

## Signing in

### GET /api/auth/me

`{"sign_in": false, "create_admin": "…"}` while sign-in is off; the
signed-in account — `name`, `role`, `step` (`null`, `"password"` or
`"totp"`), `totp`, `recovery_left`, `keys` (each: `id`, `number`,
`label`, `passwordless`, `unconfirmed` — marked "without a password"
before v0.7.7 and never confirmed by the key — `created_at`,
`last_used`) — or **401**. Both
carry `passkeys`: `{"why": null | "no_public_url" | "public_url_ip" |
"public_url_http" | "no_fido2", "origin": "https://…" | null}` — whether
the server can take a key, and the address keys are bound to; and
`https_url` when the page came over plain HTTP although the public
address is https.

### POST /api/auth/login

JSON, not a form: `{"name": "…", "password": "…"}`.

- `{"status": "signed_in"}` and the session cookie;
- `{"status": "code_required", "ticket": "…", "methods": […]}` when
  the account has TOTP or a key — the ticket lives five minutes and
  opens nothing but the next step; `methods` says what that step can
  be: `"totp"`, `"passkey"` (while the server can check keys),
  `"recovery"`;
- **401** `invalid_credentials` — the same for a wrong name and a wrong
  password;
- **403** `disabled` — said only when the password was right;
- **423** `locked` with `retry_after` — ten failures in a row lock the
  account for fifteen minutes;
- **429** `too_many_attempts` with `retry_after` and a `Retry-After`
  header — after five failures in a row from one address;
- **409** `sign_in_off`.

### POST /api/auth/totp

`{"ticket": "…", "code": "…"}` — a six-digit TOTP code or one of the
recovery codes (which work for an account whose second factor is a key
too). Errors: `invalid_code`, `code_used` (a code works once),
`ticket_expired`, `locked`, `too_many_attempts`.

### POST /api/auth/passkey/begin and /api/auth/passkey/finish

Signing in with a key. `begin` takes `{"ticket": "…"}` for the second
step after the password — the options then list that account's keys,
user verification `discouraged` — or `{}` to sign in with a key alone:
`allowCredentials` empty (the key offers what it keeps for this host)
and user verification `required`. It answers `{"request": "…",
"options": {…}}` (`PublicKeyCredentialRequestOptions` in JSON form).
`finish` takes `{"request": "…", "credential": {…}}` and answers like
`/api/auth/login`: `{"status": "signed_in"}` and the session cookie.

Checked: the challenge (once, five minutes), the origin (exactly
`listen.public_url`), the RP ID hash, the signature, whose key it is
(its user handle, or the ticket's account), user verification when
alone, and the signature counter — a counter that goes back while both
it and the stored one are above 0 is refused and raises
`passkey_clone_suspected` (critical); a key that always says 0 is
taken. Failures count like wrong passwords: per address, and per
account once the key's owner is known. Errors (**401** unless noted):
`challenge_expired`, `key_refused`, `key_unknown`,
`no_user_verification`, `key_second_only` (the key was added to work
after the password only), `ticket_expired`, `locked` (**423**),
`too_many_attempts` (**429**), `disabled` (**403**), `passkeys_off`
(**409**).

### POST /api/auth/logout

Ends this session and deletes the cookie.

### POST /api/auth/password

`{"current": "…", "new": "…"}`. The current password is asked for; the
account's other sessions are closed, this one stays. Errors:
`wrong_password`, `too_short`, `too_long`, `same_as_name`,
`same_as_current`.

### POST /api/auth/totp/setup and /api/auth/totp/confirm

`setup` answers `{"secret": "…", "uri": "otpauth://…"}` and binds
nothing. `confirm` takes `{"code": "…", "password": "…"}`, binds the
secret once the code is right, and answers `{"recovery": [8 codes]}` —
the only time they are shown.

### POST /api/auth/passkeys/begin and /api/auth/passkeys/finish

Adding a key to one's own account. `begin` takes `{"password": "…",
"passwordless": true | false}` and answers `{"request": "…", "options":
{…}}` — `options` is `PublicKeyCredentialCreationOptions` in JSON form
(bytes in base64url) for `navigator.credentials.create()`. With
`passwordless` true, `residentKey` and `userVerification` are
`required` — the key must keep the sign-in on itself and ask for its
PIN or a finger, or refuse; otherwise both are `preferred`. `finish`
takes `{"request": "…", "credential": {…}, "label": "…"}` —
`credential` as `PublicKeyCredential.toJSON()` makes it — and answers
`{"status": "added", "number": n, "passwordless": …, "recovery": null |
[8 codes]}`. Asked for without a password, a key that answers without
user verification, or with `credProps.rk` false, is refused with
`cannot_passwordless`; one whose browser sends no `credProps` is taken
as keeping the sign-in, which is what `required` means. Asked for as a
second factor, a missing `credProps` is stored as unknown. The first
key of an account without recovery codes brings them, shown this once.

`DELETE /api/auth/passkeys/{key_id}` removes one of one's own keys and
closes the account's other sessions; an administrator's last second
factor is refused with **409** `last_factor`.

A request is good once, for five minutes, for the account that asked.
Errors: `wrong_password`, `too_many_keys` (ten at most),
`passkeys_off` (**409**, with `why`), `challenge_expired`,
`key_refused` (the origin, the RP ID, the signature or the algorithm
was wrong), `cannot_passwordless`, `key_exists`, `https_required`.

## Accounts (administrators)

### GET /api/users

Every account: `name`, `role`, `disabled`, `totp`, `recovery_left`,
`must_change`, `locked_until`, `last_login`, `created_at`, `sessions`,
`passkeys` (as in `/api/auth/me`'s `keys`), `notifications` — the
channels of its confirmed personal notifications (v0.8.4), e.g.
`["email"]`. No hashes, no secrets, no key material, no addresses.

### POST /api/users

`{"name": "…", "role": "viewer" | "user" | "admin"}` → `{"name",
"role", "password"}`: a generated temporary password, shown once; the
person sets their own at the first sign-in.

### PATCH /api/users/{name}

`{"role": "…"}` and/or `{"disabled": true | false}`.

### POST /api/users/{name}/password, /reset-totp, /unlock, /logout

A new temporary password (answered once), remove the second factor and
the recovery codes, lift a lock, sign the account out everywhere.

### DELETE /api/users/{name}/passkeys/{key_id}, POST /api/users/{name}/reset-passkeys

Remove one key of an account (not an administrator's last second
factor: **409** `last_factor`), or all of them — `{"removed": n,
"sessions_closed": n}`; an administrator without TOTP then binds a new
second factor at the next sign-in. Both close the account's sessions.

### DELETE /api/users/{name}

Deletes the account, its personal notifications with it.

### DELETE /api/users/{name}/notifications

Removes somebody's personal notifications — every channel, and a code
or a link waiting to be confirmed: a person who left, whose account is
not deleted yet. `{"status": "removed", "removed": n}`; the journal says
`user_notifications_removed`. Only the person can set them up again.

The last enabled administrator cannot be demoted, disabled or deleted:
**409** `last_admin`. Other refusals: **404** `unknown`,
`unknown_key`, **409** `exists`, `last_factor`, **400** `bad_name`,
`bad_role`. A new password, a new role,
disabling, deleting and resetting TOTP close the account's sessions.

## One's own notifications (v0.8.4)

A person's own email and Telegram for alarms. Always the account of the
session — never one named in the request; any role; refused while
sign-in is off (**403** `sign_in_off`) and to `diag`'s console token,
which is nobody's. An address gets nothing but its confirmation until
it is confirmed. `{channel}` is `email` or `telegram`.

### GET /api/me/notifications

~~~json
{
  "channels": {"email": {"ready": true}, "telegram": {"ready": false, "why": "no_token"}},
  "alarm_types": ["host_down", "switch_down", "..."],
  "table": {"email": ["host_down", "..."], "telegram": ["host_down", "..."]},
  "subscriptions": {
    "email": {"address": "anna@example.org", "confirmed_at": 1792750000.0,
              "enabled": true, "alarm_types": null,
              "effective": ["host_down", "switch_down", "..."], "lang": "ru"},
    "telegram": null
  },
  "shared_lang": "en",
  "pending": {
    "email": null,
    "telegram": {"state": "waiting", "expires_at": 1792750600.0, "conflict": null}
  }
}
~~~

`table` is what the shared table sends to each channel now: what
`alarm_types: null` means. `effective` is the subscription's set either
way. `lang` (v0.8.15) is the language of the subscription's
notifications — the page's when it was confirmed — or `null`: as the
shared channels, `shared_lang`. A Telegram subscription has no `address` here: a chat id says
nothing to a person. `pending.email` — a code sent and not confirmed:
`address`, `expires_at`, `left` (tries), `expired`. `pending.telegram`
is the link's state (below).

### POST /api/me/notifications/email

`{"address": "anna@example.org", "lang": "ru"}`: a six-digit code to
that address, in that language, through the server's SMTP; it is valid
for fifteen minutes and kept as a hash only. One code a minute and
five an hour per account: **429** `too_soon` or `too_many_codes` with
`retry_at`. **409** `channel_off` (`why`), **400** `bad_address`,
**502** `send_failed`. A confirmed address keeps working until a new
one is confirmed.

### POST /api/me/notifications/email/confirm

`{"code": "123456"}` → the state, as from `GET`. **400** `wrong_code`
(`left`); the fifth wrong code burns it: **409** `code_burned`; **410**
`code_expired`; **409** `no_code`.

### POST /api/me/notifications/telegram

`{"lang": "ru"}` → `{"link": "https://t.me/<bot>?start=<key>",
"expires_at": …, "bot": "…"}`: a key of 24 characters, one-time, good
for ten minutes, one per account at a time; the bot's name comes from
`getMe`. While a link waits the server reads the bot's updates
(`getUpdates`, long polling, an offset of its own): `/start <key>` from
a **private** chat connects that chat, and the bot answers there in
the page's language. A key from a group is refused, and the bot says
why. With no link waiting nothing is read. **409** `channel_off`,
`demo`; **502** `telegram_unavailable`.

### GET /api/me/notifications/telegram

The link's state, for the page to ask while it waits (every three
seconds at most, only while the panel is open): `{"state": "waiting" |
"group" | "expired" | "conflict" | "connected" | "none", "expires_at":
…}`. `conflict` — `getUpdates` answered **409 Conflict**: another
program reads the bot's updates, or it has a webhook, and a chat
cannot be connected by a link; `conflict` carries Telegram's words,
which the log has too.

### PATCH /api/me/notifications/{channel}

`{"enabled": false}` and/or `{"alarm_types": ["host_down", …]}` —
or `{"alarm_types": null}`: as the shared table, following it when an
administrator changes it. An explicit list does not follow. And/or
`{"lang": "ru"}` (v0.8.15): `"en"`, `"ru"`, or `null` — as the shared
channels. → the state. **404** `no_subscription`, **400**
`bad_alarm_types`, `bad_lang`.

### POST /api/me/notifications/{channel}/test

`{"lang": "ru"}`: a test message to one's own confirmed address. Once
a minute: **429** `too_soon` with `retry_at`.

### DELETE /api/me/notifications/{channel}

Removes the subscription and whatever waits to be confirmed on it.

Delivery: an alarm goes, on each channel set up on the server, to the
shared recipients (Settings) when the table sends it there, and to the
confirmed, enabled subscriptions of enabled accounts whose set has its
type — one message per address, an address in both getting one.
Each in its language (v0.8.15): a subscription's own, else the shared
channels'; one event is written once per language, two at most.
Repeats and flapping are damped once, for everybody. A failure to one
address does not stop the rest, and is logged with the channel and the
account id, never the address.

## Operational status

### GET /api/status

Version, demo mode, device counts, scan progress, the last error,
layout timestamps and process resource hints (`open_fds`, `rss_kb`).

`unlocated_count` is every record off the map, as before;
`unlocated_recent` and `unlocated_gone` (v0.8.7) are the two lists of
the page: seen inside `host_grace_hours`, and not.

### GET /api/polling

When each switch was last polled in full, how long it took, and its
budget — what `diag --config` prints.

```json
{"counters_interval_seconds": 60,
 "switches": [{"ip": "10.1.0.26", "name": "10.1.0.26", "budget_seconds": 120,
               "polled_at": 0.0, "poll_seconds": 0.0, "over_budget_scans": 41,
               "state": "never", "answered": true, "reachable": true}]}
```

`state` (v0.8.7) is where the map's data on the switch comes from —
`fresh`, `over_budget`, `unreachable`, `restored` or `never`, see
docs/ARCHITECTURE.md. `answered` is whether it answered in this scan:
`true`, `false`, or `null` when that is not known (restored and not
polled yet, or a budget that ran out before the first answer).
`reachable` is kept for scripts that read it and is now `answered`
being `true`: before, it was the default of an empty reading, `false`
for a switch that answered and only ran out of time.

Where the time of a poll went (v0.8.8), by the monotonic clock in
tenths of a second:

```json
"cut_at": {"oid": "1.3.6.1.2.1.17.7.1.2.2.1.2", "name": "Q_FDB_PORT",
           "rows": 2140, "seconds": 118.6, "resumes": 1, "in_walk": true},
"slowest_walks": [{"oid": "1.3.6.1.2.1.17.7.1.2.2.1.2", "name": "Q_FDB_PORT",
                   "rows": 2140, "seconds": 118.6},
                  {"oid": "1.3.6.1.2.1.31.1.1.1.1", "name": "IF_NAME",
                   "rows": 28, "seconds": 2.4}]
```

`cut_at` is where the last poll that ran out of budget stopped, `null`
once a full poll finishes: with `in_walk` true, the walk the budget
cancelled — its rows so far, its seconds and how many times it was
resumed; with `in_walk` false the cancellation fell between walks, and
the fields are the last walk that finished (`oid` empty when none had).
`slowest_walks` is up to three of the longest walks of the last poll,
full or cut, longest first. `name` is the constant MoonLan knows the
OID by, without its `OID_` prefix, or empty. A poll the switch did not
answer changes neither.

### GET /api/skipped-oids

The OIDs paused after answering nothing but timeouts — what
`diag --skipped` prints — and, since v0.8.8, the walks an agent breaks:

```json
{"strikes": 3, "cooldown_scans": 30, "polled": true, "paused": [],
 "walk_faults": [{"host": "10.1.0.30", "oid": "1.0.8802.1.1.2.1.4.2.1.3",
                  "fault": "repeated_oid", "rows": 0, "last_oid": "",
                  "error": "the agent answered GETNEXT with 1.0.8802.1.1.2.1.4.2.1.3 (NoSuchObject), the OID asked for",
                  "first_at": 1795400000.0, "last_at": 1795430000.0}]}
```

`fault` is `repeated_oid` (an answer that repeats the OID asked for or
one the walk has already had) or `no_such_run` (100 no-such answers in
a row). A table handed out of order — back to an OID not seen yet — is
read to its end and is not listed; `rows` are the rows kept
from before it, `last_oid` the last OID that came in order. A walk
leaves the list when it reads to its end again. These are asked for
every scan — see docs/DIAGNOSTICS.md, "A walk the agent breaks".

## Topology

### GET /api/topology

Switches, links, hosts, unlocated devices, pseudo-switches,
LLDP-discovered bridges, VLAN names, and current monitoring fields.

Every switch of `switches:` is in `switches` (v0.8.7), with `state`,
`answered` and `down_since` (when it stopped answering, 0 while it
answers) as in `/api/polling`. One in `unreachable` or `restored` is
drawn from its last reading, `polled_at` saying when that was, and so
are its links and the devices behind it (`from_saved`, `reading_at`).
One in `never` has no ports and no links: `ports_total` 0, `attached`
— `{"switch", "port", "mac"}` where the MAC of its management address
is seen, or `null` — `started_at` (the service's start) and
`budget_seconds`.

A node that hangs off a switch's port — in `hosts`, `unlocated`,
`pseudo_switches`, `offline_groups`, `trunk_groups`, `bridges` and
`external_networks` — carries `lag_id` (v0.8.16) when its `port` is an
aggregate the switch gives its own number of; the key is not there
otherwise. In `hosts`, `pseudo_switches`, `offline_groups`,
`trunk_groups`, `bridges` and `external_networks`, nodes connected via an
aggregate port also carry a `lag` object (v0.8.21):
`{"members": [{"name": "Gi0/15", "up": true}, ...], "up": 1, "total": 2, "degraded": true}`,
so the map draws member port tags and degradation warnings on device and
router links too; nodes on plain ports omit the `lag` key.

Every record in `unlocated` carries `recent` (v0.8.7) — whether
anybody (a switch table, ARP while it holds an address, a ping) saw it inside `host_grace_hours`
— and `off_map`, why it is not on the map: `uplink_only` (seen only on
uplinks, this scan), `no_port` (ARP only, a port reset, a switch not
drawn from a reading) or `expired` (it had a place; the grace window
ran out). `seen_at` is that last sighting, and `forget_at` when
`host_retention_days` deletes the record, `null` while it is 0.
`seen_by` (v0.8.8) says where `seen_at` comes from: `fdb`, `arp` or
`ping`, empty for never. ARP makes a record `recent` only while it
holds an address: `last_arp` stays when the address goes to another MAC
or is released unconfirmed, and that ARP is what showed the device was
gone.

A link joins two switches (`a`, `b`) at `a_port` and `b_port`. Two
cables between the same two switches without a LAG are two links: the
one carrying traffic, and beside it the other with `parallel: true` and
its own ports and STP state (`stp_blocking`). A LAG link's `lag` has
`a_id` and `b_id` (v0.8.15) where the switch at that end gives its own
number of the group ([LAG group numbers](NETWORK.md#lag-group-numbers)).

A switch's `port_prefix` is what all its physical ports have before
their number ("GigabitEthernet1/0/" for "GigabitEthernet1/0/3"), or
`null` when they have no common beginning or a name ends in no number.

Hosts, switches, and bridges whose chassis id is a MAC carry who made
them, from the IEEE register: `vendor` — the name exactly as the
register has it, or `null` — and `vendor_status`, which says why it is
`null`: `found`, `unregistered` (a global address the register does not
list), `local` (locally administered: a random or hand-set address,
which has no maker), `group`, or `no_registry` (the register is not
loaded — `python -m moonlan.oui update`).

### GET /api/switch/{ip}/ports

Port status, speed, traffic rates, errors, discards, LAG membership,
LLDP information, link changes, and loop-detection state.

A port whose MAC table holds damaged copies of an address carries them
in `suspect_macs` (`[{mac, sample, distance}]`: the copy, the address
it is a copy of, the bits between them) and, since v0.8.5,
`suspect_samples` — `[{mac, vendor, n}]`, the addresses the copies are
of, the most copies first, with the maker when the IEEE register knows
it. One address means its network adapter; several, the port (see
[MAC copies and errors on a port](NETWORK.md#mac-copies-and-errors-on-a-port)).

An aggregate inferred from the `dot1dBasePortIfIndex` gaps (v0.8.6) is
a row of its own, with a negative `if_index`, the name `LAG <members>`,
`aggregate: true` and `members` — the names of its physical ports. Its
counters are never polled, so its row is made of the members': up when
one of them is, `speed_mbps` the sum of those that are up, `in_mbps`,
`out_mbps`, `errors_per_min` and `discards_per_min` summed (null when
any member has no reading), and the age of the oldest member's reading.
The members' `lag` is the aggregate's name. Where the switch gives
its own number of the group (v0.8.15), the aggregate and its members
carry it as `lag_id`. Every other port has
`aggregate: false` and `members: []`; an IEEE8023-LAG-MIB aggregate
(positive `if_index`, counters of its own) is one of them. See
[Aggregates without LAG-MIB](NETWORK.md#aggregates-without-lag-mib).

## Monitoring

### GET /api/stp

Per-switch STP information and the network-level verdict.

Why a switch is said to run a tree or not comes three ways: `reason`,
an English sentence for the log and `diag --stp`; and, for the page to
word in its own language, `reason_code` — which branch of the verdict
decided — and `reason_params`, the numbers in it:

| `reason_code` | `reason_params` |
|---|---|
| `not_supported` | — |
| `foreign_root` | `root`, `cost` |
| `reports_nothing` | — |
| `no_port_enabled` | — |
| `all_disabled` | — |
| `no_root` | `root`, `cost` |
| `never_converged` | `changes`, `since`, `uptime` (seconds) |
| `converged` | `changes`, `since`, `uptime` (seconds) |
| `root_confirmed` | `count`, `neighbours` (addresses) |

A code the page does not know is shown as `reason`.

### GET /api/alarms

Query parameters: `active=1` for active alarms, `active=0` for
cleared ones, and `limit=1..500`.

An active `port_frame_corruption` carries `corruption` (v0.8.5) while
the service knows the copies behind it — not right after a restart,
until a scan finds them again: `samples`, as `suspect_samples` above;
`errors_in`, the port's inbound errors over `minutes` (one scan
interval), or null when the counters do not know them.

An alarm on an aggregate (`lag[…]` in its subject) carries `lag_id`
(v0.8.15) when the switch gives its own number of the group.

`switch_stale` is a switch's alarm (v0.8.16), like `switch_down`:
`switch_ip` is its subject and `display` the switch's name; before, they
were empty and the address.

### POST /api/alarms/{id}/clear

Manually clears an active alarm; the journal records who did.

### GET /api/journal

Journal events, newest first, a page at a time (v0.8.6):

| Parameter | Meaning |
|---|---|
| `limit` | events per page, 1–1000 (100 by default) |
| `group` | `alarms`, `ping`, `addresses`, `devices`, `map`, `users`, `settings` or `other`; may repeat (`group=alarms&group=devices`), none means every event |
| `before` | an event id: the page is the events below it |

```json
{"events": [{"id": 5120, "ts": 1795290000.0, "event": "alarm_raised",
             "group": "alarms", "mac": "10.0.0.10", "details": "…",
             "user": "", "name": null, "ip": null}],
 "next_before": 5120}
```

`next_before` is the id to pass as `before` for the next page — the id
of this page's last event — and `null` when there is nothing below it.
An unknown group is refused with 400, `{"error": "unknown_group",
"groups": [...], "known": [...]}`.

Every event carries its `group`. The groups are kept in one place on
the server (`JOURNAL_GROUPS` in `moonlan/journal.py`): `alarms` —
`alarm_raised`, `alarm_cleared`; `ping` — `host_down`, `host_up`;
`addresses` — `ip_released` (v0.8.7; it was in `devices`); `devices` —
`new_mac`, `hosts_purged`, `copies_removed`, `monitor_on`,
`monitor_off`; `map` — `layout_pinned`,
`layout_released`, `layout_saved`, `layout_cleared`, `note_changed`,
`note_moved`, `notes_imported`, `link_dropped`; `users` — sign-ins,
accounts, keys and one's own notifications; `settings` —
`settings_changed`, `settings_moved`; `other` — an event in none of
them.

Each event carries `user`: who did it, `"@console"` for
`python -m moonlan.users`, empty for what MoonLan did itself. An event
about a device the IEEE register knows carries its `vendor`, looked up
when asked.

`details` is data where the page words the event itself: since v0.8.2 a
`link_dropped` carries `{"a", "a_port", "b", "b_port", "source",
"reason"}` and, by the reason, `behind` (LLDP puts `b` behind that
switch) or `cycle` (the ring it was the weakest edge of). An entry
written before v0.8.2 is the English line it was then.

`copies_removed` (v0.8.5) is one batch of damaged copies taken off the
map: `mac` is the address they are copies of, `details` is `{"switch",
"ports", "n", "macs"}` — the addresses themselves are in the data, not
a line each.

## Inventory

### GET /api/search?q=...

Searches known devices by name, IP, MAC and maker: `mercusys` finds
every MERCUSYS device. A substring, in any letter case.

### PATCH /api/host/{mac}

Changes whether a host is monitored for host-down alarms:

~~~json
{"monitored": true}
~~~

### POST /api/scan

Starts a poll of every switch now.

## Layout

### GET /api/layout

Pinned positions, the offsets recorded round them (`anchor`), the last
reset (`cleared_at`), the nodes laid out from the pins, and positions
with no node on the map.

### PUT /api/layout

Stores positions. `only_new` lets older clients avoid overwriting
positions pinned from another browser.

### PATCH /api/layout

Pins or unpins nodes in one action (one journal entry);
`neighbours` records the offsets round a pinned node.

### DELETE /api/layout

Resets the shared layout for everybody.

## Names and notes

A node's **name** (`label`: one line, at most 40 characters, on the
map) and **note** (`note`: free text with line breaks, at most 2000
characters, in its card), kept by the node id the layout uses:
`sw:<ip>`, `host:<mac>` (a device off the map, `unloc:<mac>`, has the
same note), `bridge:<chassis id>`, `pseudo:<switch>:<port>`,
`external:<switch>:<port>`, `trunk:<switch>:<port>`. An offline group
(`offline:`) has none: the server refuses it with `offline_group`.

In `/api/topology` every node with a name or a note has
`note: {label, note, source, updated_at, updated_by}`; `source` is
`manual` or `import`. A node without one has no `note` field.

An offline group stands in for the switch without SNMP of its port
(v0.8.1): when every device of a room is off, the switch is not drawn
and the group is, so the group carries that switch's note, with
`note_key: "pseudo:<switch>:<port>"` — where it is kept, and where a
PUT through the group writes it. Not when the switch is drawn too:
then the name is on it.

### GET /api/notes

Every note, with `state`: `present`, `missing` — its node has not
been on the map for `missing_scans` scans in a row (dated by
`missing_since`) — or `not_found`, an import whose device has not been
seen yet. MoonLan never deletes a note by itself.

### PUT /api/notes/{node_id}

`{"label": "...", "note": "..."}`. Both are trimmed; both empty deletes
the note. Refused: a name with a line break or another control
character (`label_control`), over 40 characters (`label_long`), a
note over 2000 (`note_long`), an offline group, and a node the map
does not have (`no_node`, 404) — unless the note is already there.
Journalled as `note_changed`.

### DELETE /api/notes/{node_id}

Deletes the note; `note_changed` in the journal.

### POST /api/notes/import

The body is a CSV — `mac;label;note`, see [OPERATIONS.md](OPERATIONS.md#names-and-notes-from-a-file).
With `?dry_run=1` nothing is written and the answer says what would
be: `written` (`on_map`, `not_found`), `skipped_manual` (a note written
by hand is never overwritten), `errors` and `warnings`, each with its
line. Journalled once as `notes_imported`. Administrators, and the
server's console (`python -m moonlan.notes import`).

### GET /api/notes/export

The notes of nodes that have a MAC, as the CSV the import takes
(UTF-8 with a BOM, `;`). `?preview=1` answers `{exported, left_out}`:
notes of switches without SNMP, external networks and groups have no
MAC to be written by.

### POST /api/notes/{node_id}/move

`{"to": "<node id>", "replace": false}` puts the note on another node
on the map — the one a cable was moved to. A target with a note of its
own answers 409 `target_has_note` unless `replace` is true. Journalled
as `note_moved`, with both ids.

## Node actions

### GET /api/node-menu?id=...

What one node's menu offers: its address, MAC and name as MoonLan knows
them, links filled in, and which tools the server has.

### POST /api/actions

Starts a ping or traceroute job, by MoonLan node ids:

~~~json
{
  "action": "ping",
  "nodes": ["host:aa:bb:cc:00:00:01"]
}
~~~

The server rejects unknown ids, addresses sent in place of ids,
excessive target counts, unavailable tools and unsupported actions.

### GET /api/actions/{id}

The state and results of a job — for whoever started it and for
administrators; to anybody else it does not exist (**404**).

## Traffic history (v0.9.0)

### GET /api/traffic/history

Query parameters: `device` (IP, 1–128 chars), `port` (port name such as
`Gi0/15` or `LAG Gi0/15+Gi0/16`, 1–128 chars), `range` (`1h` | `24h` |
`7d` | `30d`, default `24h`). Selects the finest configured retention
tier covering the requested window (`raw`, `5m`, or `1h`). Returns
`enabled: false` with empty `points` when `traffic_history.enabled` is
false.

### GET /api/traffic/sparklines

Query parameters: `range` (`1h` | `24h`, default `1h`), `buckets`
(clamped to `2..120`, default `30`). Returns compact bucketed uplink
sparklines keyed by map node id (`sw:<ip>`, router node id) with
honest `null` gaps and `speed_bps` scale.

## Compatibility

Prefer additive response fields when extending an endpoint. Avoid
changing the meaning or type of an existing field without a documented
migration path. A new route needs a line in `moonlan/access.py` and in
the table above; the tests fail until both are there.
