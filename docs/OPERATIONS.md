# MoonLan Operations & Troubleshooting

## Installing

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

`fido2` (signing in with a key, since v0.7.6) brings `cryptography`,
which pip installs as a ready-made wheel on x86-64 and ARM64 Linux with
glibc or musl. Where no wheel fits — an old pip, an unusual CPU or
libc — pip tries to build it and needs Rust and the OpenSSL headers.
Either upgrade pip first (`.venv/bin/pip install --upgrade pip`), or
take the distribution's package and let the virtual environment see it:

```bash
sudo apt install python3-cryptography     # Debian, Ubuntu
python3 -m venv --system-site-packages .venv
.venv/bin/pip install -r requirements.txt
```

Without `fido2` MoonLan runs as before: signing in with a key is off,
the log says why at startup, and so does the sign-in form. Passwords
and TOTP do not need it.

Without `cryptography` (or with `cryptography` below `44.0.0` missing
features), MoonLan keeps polling SNMPv2c devices as before; if any
SNMPv3 hosts are configured, startup logs a single clear error and those
SNMPv3 hosts remain fail-closed (no PDUs sent). When using SNMPv3, keep
key files mode `0600` (readable only by the service user, or uid `1000`
under `/config` in Docker) and use `*_file` or `*_env` references rather
than putting passphrases in `config.yaml`.

`dnspython` (v0.8.20, at least 2.9.2 — the versions before it have
known vulnerabilities) is optional too: the daily recheck of names from
DNS asks with it for every PTR record of an address. Without it MoonLan
runs, the recheck compares the one name `gethostbyaddr` gives, as in
v0.8.19, and the log says so once at startup: `dnspython not installed:
the daily DNS recheck compares one name only`. About shows its version,
or none. The Docker image has it.

## Running

```bash
python run.py
```

Open `http://server_address:8080` in a browser.

## Running as a service (systemd)

Or in a container, with docker compose: [DOCKER.md](DOCKER.md).

An example unit lives in [docs/deploy/moonlan.service](deploy/moonlan.service).
Adjust `User=`, `WorkingDirectory=` and the venv path, then:

```bash
sudo cp docs/deploy/moonlan.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now moonlan
journalctl -u moonlan -f        # follow the service log
```

The unit sets `Restart=on-failure` and `LimitNOFILE=65535` (a safety
net; the service itself reuses one SNMP engine per process, so file
descriptors do not accumulate).

Resource usage is logged at INFO every 10 minutes — check for leaks
with:

```bash
journalctl -u moonlan | grep "open fds"
```

(your user must be in the `systemd-journal` group to read the journal
of a system service). The same numbers are exposed as `open_fds` and
`rss_kb` in `/api/status`.

### The log in UTF-8 (v0.8.9)

The log has "—" and "§" in it. Python writes its streams in the
locale's encoding, so under a locale that is not UTF-8 — `LANG=en_US`
is ISO-8859-1 — they would come out as `\u2014` and `\xa7` in the
journal (the second a raw byte journalctl cannot show). Python's own
remedies, PEP 538 and the UTF-8 mode of PEP 540, act only on the C and
POSIX locales, and a unit file without `Environment=` takes whatever
locale the system manager has (`systemctl show-environment`). Since
v0.8.9 the service and `diag` switch their streams to UTF-8 themselves
before the first line, so nothing needs to be set.

If you see `\uXXXX` in the log, look at the journal itself first —
`journalctl -u moonlan -n 20 | od -c | less`, or a screenshot of the
terminal: copying text out of a terminal can spoil it in just this way
on its own, Cyrillic along with it. Under `LANG=en_US.UTF-8` the
journal has the characters as they are.

The example unit also carries

```ini
Environment=PYTHONUTF8=1
```

which does the same from outside, for anything else Python prints —
add it to an existing unit, `systemctl daemon-reload` and restart.

## Demo mode (no real switches)

```bash
MOONLAN_DEMO=1 python run.py
```

The service generates a virtual network — a star of five switches with
LACP, VLANs, an unmanaged switch and a couple dozen hosts. The demo
also exercises the monitoring: live traffic curves on ports, one port
with growing errors (a port_errors alarm within a couple of minutes),
a host_down that raises and clears, new devices on a rescan. It also
covers everything v0.6 added: a switch the MAC tables cannot place at
all and LLDP can (a link with source `lldp`), a named MikroTik bridge
behind an access port with its `unmanaged_bridge_detected` alarm, a
port carrying forwarded LLDP frames, a neighbour with its optional
TLVs switched off, a spanning tree with a root and a blocking port
next to a switch whose STP is off but still reports itself as root,
and a port that flaps on every cycle. Loop detection is in it too: on
the second counters cycle the box behind access-sw-1 Gi0/14 gets both
ends of a patch cord — a `loop_detected` alarm, a red edge and a red
switch outline — while one switch reports loop detection switched off
globally and another is a model no profile covers. Instead of sending
anything, notifications are logged as `NOTIFY (demo): …`.

### A second instance beside a running service

```bash
MOONLAN_CONFIG=/tmp/dev.yaml MOONLAN_DEMO=1 python run.py
```

`MOONLAN_CONFIG` points at another `config.yaml`, so a run started for
a quick look takes its own `db_path` and its own port instead of the
production ones. Without it, everything started in the project
directory loads the production config — and a demo started that way
writes demo hosts into the real inventory. The startup log prints the
absolute path of both the config file and the database, so it is
always clear which instance is talking to what. The database runs in
WAL mode, so a `diag` run or a test alongside the service does not
hand it `database is locked`.

## The maker of a device (IEEE register)

MoonLan names who made a device from the first bytes of its MAC address,
by the register IEEE publishes. The register is not in the repository —
it is several megabytes and changes every week. Fetch it:

```bash
.venv/bin/python -m moonlan.oui update
```

It downloads four CSV files (MA-L, MA-M, MA-S, IAB) into `oui/` next to
the database (`oui.path` to put them elsewhere), checks that each one
is a complete register, and only then replaces the old files: a
download cut short leaves the register as it was. MoonLan reads it at
startup, so restart the service afterwards. Without it the map works
as before and devices show "registry not loaded".

IEEE turns away some clients it takes for robots (HTTP 403 or 418), and
a machine may have no way out to the internet at all. Then download the
four files in a browser and copy them into the folder the command
printed, under these names:

| File | Register | URL |
|---|---|---|
| `oui.csv` | MA-L | https://standards-oui.ieee.org/oui/oui.csv |
| `mam.csv` | MA-M | https://standards-oui.ieee.org/oui28/mam.csv |
| `oui36.csv` | MA-S | https://standards-oui.ieee.org/oui36/oui36.csv |
| `iab.csv` | IAB | https://standards-oui.ieee.org/iab/iab.csv |

`python -m moonlan.diag --config` says what MoonLan reads: the folder,
rows per register and the date of the files. A register older than
180 days is a line in the log at startup.

Monthly, with systemd — the update as the service's user, then a
restart of the map:

```ini
# /etc/systemd/system/moonlan-oui.service
[Unit]
Description=Update the IEEE register for MoonLan

[Service]
Type=oneshot
User=<user>                # the same as in moonlan.service
WorkingDirectory=/opt/moonlan
ExecStart=/opt/moonlan/.venv/bin/python -m moonlan.oui update
ExecStartPost=+/usr/bin/systemctl try-restart moonlan.service
```

```ini
# /etc/systemd/system/moonlan-oui.timer
[Unit]
Description=Update the IEEE register for MoonLan monthly

[Timer]
OnCalendar=monthly
RandomizedDelaySec=1d
Persistent=true

[Install]
WantedBy=timers.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now moonlan-oui.timer
```

A failed update leaves the old register and the service untouched:
`ExecStartPost` runs only after a successful `ExecStart`.

## Device names from DNS (v0.8.19, v0.8.20)

A device's name on the map, when nobody has written one in its card,
comes from **reverse DNS — the resolver of the server MoonLan runs on**,
asked for the device's IP address (a PTR record, as `host 10.1.6.5` or
`nslookup 10.1.6.5` on that server would ask). A device without a name
is asked about once an hour.

A name found is **asked about again once a day** (v0.8.19): the oldest
checks first, thirty names a pass every ten minutes, the first pass
five minutes after the start; the times are kept in memory, so a
restart checks every name again, thirty at a time. What the answer
does:

| Answer | What happens |
|---|---|
| the same name | nothing, the time of the check is noted |
| another name | it is written; "DNS name changed" in the journal, old → new |
| surely no record (`HOST_NOT_FOUND`, `NO_DATA`) | the name is taken off; "DNS name removed" in the journal with the old name; the hourly search looks for a new one |
| nothing either way (a timeout, `TRY_AGAIN`, any other error) | the name stays, asked again in an hour |

**Several PTR records** (v0.8.20). An address may have more than one
PTR record, and DNS gives them in any order while `gethostbyaddr` gives
one: until v0.8.20 the recheck changed such a name back and forth every
night. Now, when `gethostbyaddr` does not give the same name, the
recheck asks for every PTR record (dnspython, the same resolver
settings and timeout); a name that is one of them stays, with no event.
Otherwise the new name is `gethostbyaddr`'s answer, or the first of the
records by name when that gave none.

**A removed name stays off for seven days** (v0.8.20). A provider's
DNS may give its placeholder only now and then: the recheck took it off
and the hourly search took it back. A name the recheck took off is now
not taken back by that device for seven days, by the hourly search or
the recheck; any other name is taken at once. The hold is read from
the journal's "DNS name removed" events, so a restart keeps it — and a
journal kept for less than seven days (`journal_keep_days`) holds a
name for only as long as its event is kept. One log line a pass when a
name was held back: `Reverse DNS: held back N names removed in the last
7 days`; no journal event.

The log has one line a pass when something changed: `Reverse DNS
recheck: N checked, X changed, Y removed`. A name written in a card or
imported from a file is a note's and is never touched. The demo does
not run the recheck: no DNS knows its `*.demo.lan` names.

**A provider's DNS.** When the server's resolver forwards everything it
cannot answer itself to the provider's DNS, a reverse query for a
private address (10.x, 172.16–31.x, 192.168.x) may go there too, and
some providers answer it with a placeholder name of their own, such as
`unused.example.test`. MoonLan cannot tell such a name from a real one:
if the provider keeps answering, the name stays. The cure is on the
network's own DNS — usually the router: have it **answer reverse
queries for its own private ranges locally** — from its DHCP leases or
static entries, or with "no such name" — and never forward them
upstream. Most routers and DNS servers have this as one setting (for
example "do not forward private reverse lookups", or a local zone for
`in-addr.arpa` of each range). Within a day of that, the recheck takes
the placeholder names off.

## Names and notes from a file

A node's name and note (v0.8.0) are written in its card. For many at
once — an inventory kept in a spreadsheet, or moving notes to another
installation — there is a CSV, imported by MAC address.

```
mac;label;note
10:FF:E0:18:A1:5E;Accounting;Desk 105
088AF15E3910;;Wi-Fi in the library
```

- **The first line** names the columns: `mac;label;note`, or in
  Russian `mac;подпись;заметка`, in any case. `note` may be left out.
- **The separator** is `;` — what Excel saves in a Russian Windows —
  or `,` or a tab, whichever the first line uses.
- **The encoding** is UTF-8, with a BOM or without; a file that is not
  UTF-8 is read as cp1251, which is how Excel saves CSV in a Russian
  Windows.
- **Quotes** as Excel writes them (RFC 4180); a note in quotes may run
  over several lines.
- **A MAC** in any common writing: `aa:bb:cc:dd:ee:ff`,
  `AA-BB-CC-DD-EE-FF`, `aabb.ccdd.eeff`, `AABBCCDDEEFF`.
- A name is at most 40 characters on one line, a note at most 2000; a
  longer one makes the line an error, not a cut.

A MAC goes on a device first, then on the switch whose bridge MAC it
is, then on the LLDP bridge whose chassis id it is. A MAC nobody has is
kept for the device that has it, under "Device not found yet" in
"Notes without a node", and is on its node as soon as it appears.

- **An empty cell changes nothing**; deleting is done in the card.
- **A note written by hand is never overwritten** by an import; the
  line is reported as skipped. A note from an earlier import is
  overwritten — and becomes a hand-written one once somebody edits it.
- **A MAC twice** in the file: the last line counts, with a remark.

**On the map** (administrators): Actions (⋯) → "Import notes (CSV)…".
The file is checked and nothing written until the preview — how many
would be written, how many of them are on the map and how many not
found yet, how many skipped, every error with its line — has been
answered with "Import". "Export notes (CSV)" (anyone) downloads the
notes of nodes that have a MAC in the same format, UTF-8 with a BOM and
`;`; notes of switches without SNMP, external networks and groups have
no MAC to be written by, and the export says how many stayed out. The
journal gets one entry per import.

**On the server**, through the running service — the same checks and
the same report:

```bash
python -m moonlan.notes import notes.csv --dry-run
python -m moonlan.notes import notes.csv
python -m moonlan.notes export notes.csv
```

Run it as the user MoonLan runs as, in its directory: with sign-in on,
it is let in by the token the service writes next to its database at
startup, the one `diag` uses, and the journal names it "the server
console". `docs/notes_example.csv` is a file to try it on the demo.

## Startup

Check the startup log first. It reports the configuration path, database path, enabled features, and configuration problems.

Lines said while the app is imported come before uvicorn's `Started
server process` (v0.8.16): `run.py` — and so systemd and Docker — sets
the log up first. Among them are the database's migrations, `DB
migration: added …`, one line each, at the first start of a version
that adds a column; before v0.8.16 they were lost. An up-to-date
database, and a new one, say nothing there. `uvicorn
moonlan.server:app` started by hand sets the log up only at the start,
and the migration lines are lost there still.

Set the configuration explicitly when needed:

~~~bash
export MOONLAN_CONFIG=/absolute/path/to/config.yaml
~~~

### What a restart does (v0.8.7)

The map does not start empty. The last full reading of every switch is
in the database (`switch_readings`), and at the start each switch of
`switches:` gets its reading back: the map is drawn from them at once,
every switch marked "data from before the restart", dated by the newest
reading. One log line says how many came back. A reading in an older
format, or older than `host_retention_days`, is ignored with a line of
its own; the readings of switches no longer in `switches:` are deleted,
in one line. Nothing drawn from them is recorded: no device's
`last_seen` or `seen_count` moves and no `new_mac` is written. The first
full poll of each switch replaces its reading; a switch that has none
anywhere is an empty node until then.

The journal is cleaned at the start too, and then once a day with the
hosts — see "Journal size" below.

## Settings: from config.yaml to the page (v0.8.4)

What the map shows and how alarms rise — grouping thresholds, how long
devices stay, the polling intervals, the alarm thresholds, the alarm →
channel table, the shared recipients — is changed in the page now:
the Actions menu → Settings, by an administrator, without a restart.
The values are kept in the database. The list, with ranges:
[CONFIGURATION.md](CONFIGURATION.md#in-settings-since-v084).

After the upgrade, the first start moves every such value your
`config.yaml` has into the database — the journal says "Settings from
config.yaml" with each value — and from then on that part of the file
is not read. The log says which keys to remove, at every start until
they are gone:

~~~text
WARNING moonlan: In Settings now, so config.yaml's values are not used — remove them from config.yaml: offline_group_threshold, scan_interval_minutes, alarm_notify
~~~

`python -m moonlan.diag --config` lists the same keys, and every
setting with its value, where it comes from and who changed it last.
Remove them and restart: the values stay as they were. A value out of
range in the file is not moved — the log names it, and the default
applies until it is set in the page. (Since v0.8.21, `thresholds.lag_alarm_cycles`
defaults to `1` cycle so `lag_degraded` notifies immediately without
waiting for `thresholds.port_alarm_cycles`, which stays `3` for all other
port alarms.)

## Personal notifications

Every account — viewer, user or administrator — can add its own email
and Telegram for alarms in Settings → My notifications. Until it is
confirmed, an address gets nothing but its confirmation.

- **Email** is confirmed with a six-digit code sent through the SMTP
  server of `config.yaml` (fifteen minutes, five tries; one code a
  minute, five an hour). The email channel has to be set up:
  `notifications.email.enabled`, `smtp_host`, `mail_from`.
- **Telegram** is connected with a link to MoonLan's bot (or its QR
  code): the person presses Start, and the private chat it came from
  is the address. A group cannot be connected this way.
- **Which alarms**: what the shared table sends to that channel —
  following it when it changes — or one's own choice.
- Repeats and flapping are damped once, for everybody. An account that
  is disabled gets nothing; deleting it deletes its subscriptions;
  Users → ⋯ → "Turn notifications off" removes somebody's without
  deleting the account.

### A bot for MoonLan alone

To connect a chat, MoonLan reads the bot's updates (`getUpdates`)
while a link waits. Telegram gives a bot's updates to one reader: if
another program polls the same bot, or the bot has a webhook, Telegram
answers 409 Conflict, the log says so with Telegram's own words, and
the page tells the person that a link cannot work — use email. Give
MoonLan a bot of its own: @BotFather → /newbot, then its token in
`notifications.telegram.bot_token`. Sending to chats is not affected
either way; only connecting by a link is.

## Health checks

Simple liveness, without sign-in:

~~~bash
curl -fsS http://127.0.0.1:8080/api/health
~~~

Detailed state — needs a viewer once sign-in is on; see
[HEALTHCHECK.md](HEALTHCHECK.md) for reading it from the server itself:

~~~bash
curl -s http://127.0.0.1:8080/api/status
~~~

## Users and access

Accounts are managed on the server, with the service running. Run the
command where MoonLan runs, with the same `config.yaml` (or
`MOONLAN_CONFIG`): it prints which database it works on. Full story:
[SIGN-IN.md](SIGN-IN.md).

The first administrator — sign-in switches on at the next request of
every open map, no restart:

~~~bash
python -m moonlan.users add <name> --role admin
~~~

Its second factor, bound here so the secret never crosses the network:

~~~bash
python -m moonlan.users totp <name>
~~~

Getting somebody back in:

~~~bash
python -m moonlan.users list                  # roles, state, TOTP, keys, locks, sessions
python -m moonlan.users unlock <name>         # after ten wrong passwords
python -m moonlan.users passwd <name> --temporary
python -m moonlan.users reset-totp <name>     # a lost phone and no recovery codes
python -m moonlan.users passkeys <name>       # the keys, numbered
python -m moonlan.users remove-passkey <name> <number>
python -m moonlan.users reset-passkeys <name> # every key lost
~~~

Passwords are asked for, never taken from the command line. The last
enabled administrator cannot be deleted, disabled or demoted, and an
administrator's last second factor cannot be removed one by one.
`diag --config` shows administrators without a second factor, accounts
locked right now, and — in its HTTPS section — the certificate, the
proxies and whether keys can work ([HTTPS.md](HTTPS.md)). Run `diag` as the user MoonLan runs as: it asks the service
with a token only that user can read.

## Empty map

1. Check /api/health.
2. Check /api/status (signed in, or with the console token).
3. Run python -m moonlan.diag --config.
4. Verify configured switch addresses.
5. Verify SNMP reachability and community strings.
6. Use diag --walk or a switch-specific diagnostic.

Do not immediately increase every timeout. First distinguish authentication, reachability, unsupported OID, and genuinely slow-agent problems.

## Slow switch

Use the per-device poll budget. A late switch should be marked over-budget, keep its last complete reading, allow other switches to update, and not have that saved reading counted as a new observation.

Inspect timing with /api/status and python -m moonlan.diag --config.

A switch that has never finished a poll — after a restart with no saved
reading, or since it was added — is an empty dashed node with its
address and its name. Its card says since when ("Since the service
started (DD.MM HH:MM) a full poll has not finished once: N scans did not
fit in N s") and `/api/polling` says `state: "never"` and whether it
answered at all (`answered`). That is a budget to raise:
`host_budget_seconds` in its own entry under `switches:`, set from the
"took" column of `diag --config` once one poll has finished.

Before raising it, look at where the time went (v0.8.8): the WARNING of
a poll that ran out of budget names the walk it was cut in, with its
rows and seconds, and `diag --config` repeats it under the switch with
its slowest walk. A big MAC table that takes long is a budget to raise;
a walk that takes the whole budget with no rows is worth a
`diag --walk <switch> <oid>`. An agent that answers GETNEXT with the
same OID — a RouterOS 6.x LLDP table did — is no longer such a case:
that walk ends at once with one WARNING, and `diag --skipped` lists it
(see DIAGNOSTICS.md, "A walk the agent breaks").

A switch that stops answering stays on the map from its last reading,
"not answering since HH:MM", with its branch muted; `switch_down` rises
after two silent scans and clears with the first answer.

## Incorrect topology

Run:

~~~bash
python -m moonlan.diag --topology
~~~

Check LLDP vs FDB evidence, dropped links, unresolved rings, trunk direction, approximate placement, and stale/over-budget sources.

## Port dashes

A dash can mean a counter was not measured or is too old to display. It is not automatically zero.

~~~bash
python -m moonlan.diag --port <switch> <port>
python -m moonlan.diag --port <switch> <port> --watch
~~~

## How long a ping alarm lasted

The duration of `host_down` and `port_hosts_down` ("cleared after …") is exact to one ping cycle — `ping_interval_seconds` plus the time a round takes — since both the raise and the clear happen when a round ends and `host_down` is raised at the third miss in a row, so a short outage may read "cleared after 1 min 14 s".

## Loop alarms

~~~bash
python -m moonlan.diag --loop
~~~

Check the model profile and raw status value before changing the network.

## Suspicious MAC addresses

~~~bash
python -m moonlan.diag --fdb <switch>
python -m moonlan.diag --host <ip-or-mac>
~~~

Invalid, multicast, broadcast, or malformed FDB rows should not become normal devices.

## Sharing diagnostics

Before sharing diagnostics outside the trusted network, anonymize them and review the output:

~~~bash
python -m moonlan.diag --anonymize ...
~~~

## Database

The SQLite database contains operational network information. Back it up before migrations or destructive maintenance.

Do not delete the database as a first troubleshooting step: it removes inventory history, alarms, journal entries, saved layout and the last readings of the switches.

### switch_readings (v0.8.7)

One row per switch of `switches:`: `ip`, `polled_at` (when the reading
was taken), `format` (the shape of the data; another one is ignored at
the start), `version` (of MoonLan that wrote it) and `data`, the reading
as JSON — ports, MAC table, aggregates, PVIDs and VLANs, LLDP, port
labels, spanning tree, how long the poll took. A row is replaced after
every full poll of its switch. A core switch's reading is tens of
kilobytes; the table never holds more rows than `switches:` has.

To start a switch from nothing — after replacing it with another model,
say — delete its row with the service stopped:

~~~bash
sqlite3 moonlan.db "DELETE FROM switch_readings WHERE ip = '10.1.0.2'"
~~~

### Journal size (v0.8.7)

About two thousand events a day on a network of a few hundred devices,
nine in ten of them pings. The journal keeps them for
`journal_keep_days` (365) and pings for `journal_ping_keep_days` (30),
both in Settings; 0 keeps everything (for pings: as the rest). The
cleanup runs at the start and once a day, deletes 10 000 rows per
transaction so the scan never waits behind it, and writes one INFO line:

~~~
Journal cleanup: 41230 ping event(s) older than 30 days and 0 other(s) older than 365 days removed; 85112 left, the oldest from 2026-10-24 03:12
~~~

The file does not shrink — SQLite reuses the freed pages, and the
service does not run `VACUUM`. `diag --config` prints both terms, the
size of the journal in rows and its oldest event.
