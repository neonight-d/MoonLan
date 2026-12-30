# Changelog

All notable changes to MoonLan, newest first. Dates are release dates;
every version was verified on the production network it was written
for before the next one started.

Русская версия — [CHANGELOG_RU.md](CHANGELOG_RU.md).

## v0.9.0 — 2026-12-31

Port, LAG, and router traffic history (SQLite + HTTP API), pure SVG
traffic charts and uplink sparklines, sidebar STP hierarchy tree view
("List | Tree"), privacy-preserving update check with anonymous install
counter, compact `#stp` panel, and post-v0.8.22 fixes.

**Port, LAG, and router traffic history (SQLite + API).** Added
Layer-0 `moonlan/traffic.py` and additive idempotent SQLite tables
`traffic_raw` and `traffic_rollup` (with `idx_traffic_raw_ts` and
`idx_traffic_rollup_tier_ts`), incremental NULL-safe `CASE` rollups
(`5m` and `1h`), batched hourly/daily retention (`purge_traffic`), and
an optional `traffic_history:` section in `config.yaml` (`enabled`,
`raw_hours`, `agg_5m_days`, `agg_1h_days`). Rate collection reads
`sysUpTime` to reset baselines after reboots (handling 32-bit wraps),
drops stretched gaps and outliers (`> 1.1×` port speed and a `1 Tbps`
absolute cap), polls routers safely under host locks, and preserves
honest gaps when polls are missing or degraded LAG members lack
readings (degraded LAGs with live `up` members report the sum of live
members). Added read-only `GET /api/traffic/history` (`1h` / `24h` /
`7d` / `30d`, capped at `2100` points with automatic tier promotion)
and `GET /api/traffic/sparklines` with `VIEWER` RBAC in
`moonlan/access.py`, plus a deterministic `--demo` history seed.

**Pure SVG traffic charts & uplink sparklines.** Built with zero
third-party JS libraries. Fixed-size HTML Y and X axis labels sit in a
CSS Grid (`.traffic-plot-grid`) around `<svg preserveAspectRatio="none">`
with `vector-effect: non-scaling-stroke`; X-axis ticks use compact
system-aware formats (`1h`: time only, `24h`: day/month + time without
year with middle tick hidden on narrow containers, `7d`/`30d`:
day/month). Charts plot separate RX/TX series with `avg` and dashed
`max` on aggregated windows, honest gaps, and an in-plot interactive
tooltip with crosshair and circular HTML dots that never overlaps the
header or range buttons. Widened desktop `#details` to `400px`, added
inline expandable port charts in `#ports`, and added sidebar uplink
sparklines with accurate active LAG speed resolution (`2G` on switch
LAGs).

**Sidebar hierarchy view ("List | Tree").** Added a persistent
`localStorage` view switcher (`List | Tree`) and `buildInfraTree()`
rooted at the STP root (with fallback to highest active degree,
`ports_up`, and IP, supporting multiple connected components without
looping on STP rings). Tree rows display `parent ↔ node` port pairs,
LAG and degradation markers, and STP backup/redundant link badges
without duplicating subtrees. Merged records (`merged_into`) and
unmerged multi-MAC router records sharing `(switch, parentPort,
router_ip)` are deduplicated (keeping the named/interface-rich entry),
search auto-expands ancestor branches, and the layout adapts cleanly to
desktop (`1280px`) and mobile (`375px`).

**Update check & anonymous installation counter.** Added stdlib-only
Layer-0 `moonlan/updates.py` sending a daily HTTPS `POST` (first check
5 minutes after startup, embedded in `periodic_certificate_check()`)
to the fixed endpoint `https://moonlan.neonight.pro/v1/ping` using a
bare `OpenerDirector` (`HTTPSHandler`, `HTTPErrorProcessor`,
`HTTPDefaultErrorHandler`, and `_NoRedirectHandler` blocking 3xx
redirects, with no `File`/`FTP`/`HTTP`/`Proxy` handlers), `5 s`
timeout, `4096`-byte response cap, strict ASCII SemVer validation
(`^[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}$`), locally built GitHub
Releases URLs, and fail-silent `DEBUG`-only error logging. A lazy
SQLite `meta` KV table stores only a random UUID4 `install_id` (no IP,
config, hostnames, MACs, or network data) when checks are enabled.
Checks are disabled by `updates.enabled: false`,
`MOONLAN_UPDATE_CHECK=0`, `DO_NOT_TRACK=1`, and always in `--demo`.
Status is surfaced in `GET /api/about` (never exposing `install_id`,
showing "Not checked yet" when `checked_at` is `null`), `#security`
(`setup`, `update_check`), and `diag --config`.

**Improvements & post-v0.8.22 fixes.** Compacted `#stp` (`820px`
desktop width, `rem` typography matching `#ports`/`#security`,
single-line ellipsized switch names) so the full STP table fits on
desktop with zero horizontal scroll while keeping mobile text scaling
(`100%` / `115%` / `130%`). Extended `infer_auxiliary_switch_macs()`
with aged IP-less `remembered_locations` on confirmed trunks, narrowed
the `from_reading` skip in `blocks_by_switch` to `STATE_UNREACHABLE`,
and displayed synthetic `LAG <members>` names instead of `port None`
in `diag --host`.

## v0.8.22 — 2026-12-29

Security & setup overview (`#security`), SNMPv3 `SHA-384` / `SHA-512` /
opt-in legacy `SHA-1`, auxiliary/LAG switch MAC filtering on confirmed
trunks, stale-host and stub-switch LAG propagation, About credits, and
sanitized diagnostics example.

**Security & setup overview (`#security`).** A shared Layer-0
`moonlan/security_audit.py` module now powers `startup.py`,
`diag --config`, and the admin-only `GET /api/security` endpoint
(`moonlan/access.py`, open when sign-in is off with zero-leak output,
demo-safe via `rt.accounts`). The API and UI never expose SNMP
communities, keys, SNMPv3 usernames, MoonLan logins, filesystem paths,
or raw errors; mixed SNMPv3 + SNMPv2c mode reports `ok` (`snmp_mixed`)
without false criticals. A dedicated RU/EN slide-over panel
(`#security`) opens from Actions / mobile More (shield icon) and fetches
strictly on demand with no background polling, renders CLI hints as
inline `<code>`, and groups passkey checks under `transport` ("HTTPS &
passkeys").

**SNMPv3 `auth_protocol` expansion.** Added `SHA-384`
(`usmHMAC256SHA384AuthProtocol`), `SHA-512`
(`usmHMAC384SHA512AuthProtocol`), and opt-in legacy `SHA-1`
(`usmHMACSHAAuthProtocol`) with uniform hyphenated and hyphenless
normalization (`SHA-1`/`SHA1`, `SHA-256`/`SHA256`, `SHA-384`/`SHA384`,
`SHA-512`/`SHA512`, `AES-128`/`AES128`, `AES-256`/`AES256`) across
`config.py` and `diag.py`. Default remains `SHA-256`; fail-closed rules
are unchanged (`MD5`, `DES`, `noAuthNoPriv`, `authNoPriv`, and plaintext
keys remain rejected). Explicit legacy `SHA-1` emits a `WARNING` in
startup logs, `diag --config`, and `diag` CLI `stderr`.

**Auxiliary/LAG switch MAC filtering on confirmed trunks.** Layer-0
`switch_mac_blocks()`, `match_auxiliary_switch_mac()`, and
`infer_auxiliary_switch_macs()` in `moonlan/topology.py` identify a
phantom service/LAG MAC immediately above a switch's contiguous unicast
`own_macs` block (`>= 4` MACs, same 24-bit OUI, offset `1..8`, unique
single owner) when it is absent from all switches'/routers' `own_macs`,
has no ARP/IP entry, is absent from `S`'s own FDB, and appears only on
confirmed inter-switch trunks leading to `S`. Pre-existing IP-less
SQLite `hosts` rows are also hidden from the map and groups
(`assemble_host_lists`), and `diag --host <mac>` explains the match as
an auxiliary/LAG MAC of switch `S` instead of an unpolled switch.

**Stale-host and stub-switch LAG propagation.**
`moonlan/routes/topology.py` and `web/app.js` propagate live LAG member
states from inter-switch links to `stale` hosts, narrowed `lag_members`,
and `stubedge` attachments so degraded aggregates stay synchronously
amber with struck-through down members and recover cleanly.

**About panel & diagnostics example.** Added Gemini and Google
Antigravity by Google credits in the RU/EN About panel, matching
`README.md` / `README_RU.md`; sanitized a local user path in
`docs/diag_example/config.txt` to `/opt/moonlan/config.yaml`.

## v0.8.21 — 2026-12-14

SNMPv3 (`authPriv` SHA-256 + AES-128 / AES-256), LAG member labels and
degradation warnings on device and router links, separate
`thresholds.lag_alarm_cycles` setting.

**SNMPv3 `authPriv`.** Switches, routers (`routers:`), and global
`snmp:` defaults now support SNMPv3 (`version: "3"`, `username`,
`SHA-256`, `AES-128` or `AES-256`). Passphrases are loaded fail-closed
by the Layer-0 `moonlan/secrets.py` module from `*_file` (symlinks
followed via `os.stat`, POSIX `0600` required, `<= 4` KiB, `>= 8` UTF-8
bytes) or `*_env`; plaintext `auth_key`/`priv_key` in YAML or weak
protocols (`MD5`, `SHA-1`, `DES`) are rejected fail-closed without
falling back to SNMPv2c and without deleting saved SQLite switch
readings. Conflicting profiles sharing one username are isolated on
separate cached `SnmpEngine` + `UdpTransportTarget` instances in
`pysnmp 7.1`. Optional `cryptography>=44.0.0` (listed in About and
installed in the Docker image): when absent, SNMPv2c continues working
as before and SNMPv3 hosts stay fail-closed. `diag` adds `--snmp-version`
and `--v3-*` file/user/protocol flags (no raw-key CLI flags), preserves
v3 profiles on `--timeout`, and recursively masks secrets in `--config`.

**Device and router LAG visibility.** `/api/topology` now attaches a
`lag` summary (`members`, `up`, `total`, `degraded`) at request time
to hosts, routers, bridges, pseudo-switches, offline/trunk groups, and
external handovers connected via an aggregate port (omitted on plain
ports). Map port tags show member numbers (e.g. `15,16`) instead of
`LAG`, strike through any down member, paint degraded edges amber
dashed with `"1 of 2"` / `"1 из 2"`, and highlight the router/device
LAG line and both ends when clicking "Show on map" in a `lag_degraded`
alarm card.

**Separate `lag_alarm_cycles` threshold.** `thresholds.lag_alarm_cycles`
(Settings, range `1..100`, default `1`) governs raising and clearing
`lag_degraded` independently of `thresholds.port_alarm_cycles` (still `3`
for error, discard, and utilization alarms).

## v0.8.20 — 2026-12-06

The journal's filters wrap on a computer, a phone's drop-down items are
centred, names from DNS are steadier, one vis stand-in for the tests.

**The journal on a computer.** With a wider font (Noto) "More ▾" itself
went to a second line. A computer now shows all eight filters as
buttons in their order, and the row wraps: a button that does not fit
goes on to the next line whole, with any font. The "More ▾" menu is
gone; a filter kept from it comes back as its pressed button. A phone
keeps its one scrolled row.

**A phone's drop-down lists.** Every role of Users had an empty place
under its text: the phone's rule that centres an item stood before the
general one and lost to it. It stands after it now; the items with an
example under them look as before. A new test reads the style sheet and
fails when any rule of a phone is undone by a later one like that.

**A removed name stays off for a week.** A provider's DNS gave its
placeholder for one device only now and then: the daily recheck took it
off, and the hourly search took it back. A name the recheck took off is
not taken back by that device for seven days — kept by the journal, so
a restart does not forget it; any other name is taken at once.

**Several PTR records.** Two servers have two and three PTR records,
which DNS gives in any order: the recheck wrote "DNS name changed" a →
b one night and b → a the next. Before a change it now asks for every
record (dnspython), and a name that is one of them stays. dnspython is
optional, like fido2, at least 2.9.2; without it the recheck works as in
v0.8.19. About lists it, the Docker image has it.

**The focus after a role change.** Changing a user's role from the
keyboard no longer leaves the focus on nothing: it comes back to that
user's list once the panel is drawn again.

**Inside.** The page's tests stand in for the map through one pair of
helpers that answer any call they were not given — a hand-made stand-in
fell over twice in v0.8.19, by timing.

## v0.8.19 — 2026-12-03

The journal's row on a phone, the page's own drop-down lists, GNOME's
fonts and a pair of one's own, names from DNS checked again daily.

**The journal on a phone.** "More ▾" left an empty place at the right
of a phone's row, and a finger is used to scrolling sideways: up to
720 px the row has all eight filters again, scrolled by the finger with
no bar seen, a soft fade at an edge with more filters beyond it, the
chosen one brought into sight. A computer keeps four buttons and "More
▾"; turning the phone or resizing the window across 720 px draws the
row again with the choice kept.

**The page's own drop-down lists.** Every list — the time format and
the fonts of "On this device", both roles of Users, the export window's
paper and orientation — is drawn by the page now, dark like its menus,
the chosen item ticked; not by the browser, in its own font. It works
with the mouse, a finger and the keyboard (WAI-ARIA's select-only
combobox: Enter, Space or Alt+↓ open it, the arrows, Home, End and
letters typed move, Enter picks, Esc closes, Tab picks and goes on),
opens upwards where there is no room below, and a phone's items are a
finger high. The time format's button shows the name only, each item
an example of its own, and "Now: …" under it — no example cut short on
a phone any more.

**GNOME's fonts.** Cantarell, Adwaita Sans and Adwaita Mono, from
GNOME's own releases, OFL 1.1, served by MoonLan like the others. Two
new sets — Adwaita Sans + Adwaita Mono (GNOME 48+) and Cantarell +
DejaVu Sans Mono (GNOME before 48) — and "Custom…": a text font and a
monospaced one of one's own, each name in the list written in its own
font. The pair is there from the first paint after a reload, and the
map's labels take it.

**Names from DNS checked again.** A name once taken from reverse DNS
was kept for good — on the network this was written for, a phone kept
a provider's placeholder name for months after its record had gone.
MoonLan now asks again about every name a day after it last did,
thirty at a time: another name is written ("DNS name changed" in the
journal, with both), a record surely gone takes the name off ("DNS name
removed") and the hourly search looks for a new one, and an answer that
says nothing either way keeps the name for another hour. Not in the
demo. docs/OPERATIONS.md says where the names come from and how to keep
a provider's DNS out of it.

## v0.8.18 — 2026-12-03

Journal filters with More, an alarm level filter, the format of times
and the fonts per browser, thin scrollbars.

**The journal's filters.** Four are buttons — All, Alarms, Devices,
Ping — and Addresses, Map, Users and Settings are in the menu of "More
▾"; a filter picked from it names the button. The row no longer
scrolls sideways where nobody found the scroll.

**How serious an alarm must be.** Three buttons at the top of the
alarms panel — All, Warning and up, Critical — for both lists, the
bell and the phone's tab, kept in the browser. Informational port
discards no longer bury the rest; what the filter hides is counted
under each list with "Show all".

**On this device, in Settings too.** The settings of one browser are a
section of Settings after "My notifications", for every role and with
sign-in off, as well as in the account card. New there:

- the format of dates and times — as the page language, 24-hour, ISO
  8601, 12-hour, or relative ("5 min ago", the exact time in the
  tooltip, kept true every 30 seconds); every date and time of the
  page follows it at once;
- the fonts — Inter + DejaVu Sans Mono (the default), Inter + JetBrains
  Mono, Noto Sans + Noto Sans Mono, or the system's. MoonLan serves
  them itself, no internet; About lists them.

**No serifs on the map.** The map's IP addresses were given a font only
Safari knows, so Chrome and Firefox wrote them in Times New Roman or
DejaVu Serif. Every label of the map now takes the chosen fonts.

**Scrollbars.** Thin and without arrows on every panel, list and menu
in Chrome, Edge, Opera and Safari; Firefox keeps its own thin floating
ones. The browser's own controls — drop-down lists, check boxes — are
dark, and a chosen set of fonts is there from the first paint, with no
flash of Inter.

**Small things.** "My notifications" names the reason a channel does
not send once, not twice; `switch_stale` after the start reads "на
карте — пустой узел" in Russian, with a dash.

## v0.8.17 — 2026-12-02

Public names across modules, days and no seconds in notifications,
addresses as code in Telegram, settings by role.

**Addresses as code in Telegram.** After the title, every IPv4 and MAC
address of a Telegram notification is code: monospaced, copied with a
tap, and no longer a link Telegram opens as `http://10.1.6.5`. An OID, a
version, a time and a port are left alone, and the mask after an
address stays outside. The plain-text retry, a mail and syslog have no
markup.

**Days in a duration, no seconds in a moment.** An alarm that stood for
75 days clears "after 75 d 14 h", not "after 1814 h 1 min"; the alarms
panel writes "75d 14h". Every moment of a notification is "at 13:11" —
a loop, a flapping port, bad frames and an unmanaged bridge wrote the
seconds. The alarms table, the journal and the log keep their words
and their seconds.

**Settings by role.** With "Hide menu items my role cannot use" on, a
viewer or a user sees only "My notifications" in Settings and a line
saying the sections only an administrator changes are hidden; turned
off, they are there read-only, as before. An administrator, and
everybody while sign-in is off, sees them all.

**`switch_stale` in Russian** says plainly what the map shows: the data
of the last full poll after the service started, or saved before the
restart.

**Inside.** The 50 functions with a leading underscore that other
modules call have public names; a test keeps any module from using
another one's private name. No visible change.

## v0.8.16 — 2026-12-01

Telegram with a bold title and a mark, clearer notifications, card
buttons by role, v0.8.15 fixes.

**Telegram with a mark and a bold title.** The first line of a
Telegram notification is the mark of its kind — 🔴 critical, 🟠
warning, 🔵 info, ✅ a clear, 🔁 flapping — and the head in bold, in the
Bot API's HTML. A channel's check is marked the same way; the bot's own
messages, a code and a link, are as they were. Should Telegram refuse
the markup, the same message goes again as plain text. A mail and
syslog stay plain text.

**Clearer notification texts.** The text no longer names again what the
second line says (a device, a switch, its port, a bridge); a loop's
clear says how long it lasted once; times read "at 08:55" today, "on 1
Dec at 08:55" this year and with the year another year; a new device is
written by its address when the inventory has one. The alarms table,
the journal and the log keep their words.

**Card buttons by role.** "Hide menu items my role cannot use" now also
hides the buttons of the cards and panels a role may not use: Clear in
an alarm's card, Name and note, Unpin and Monitor in a node's card,
Delete under Notes without a node, Scan now in Settings. Turned off,
they are greyed with the role they need, as before; one stopped for
another reason stays greyed with that reason.

**The LAG number in a node's card.** A device, a switch without SNMP, a
group or a bridge on an aggregate the switch numbers shows its port as
"LAG 2 · Gi0/15+Gi0/16"; `/api/topology` gives such a node `lag_id`.

**Fixes to v0.8.15.**
- A long aggregate name no longer runs over the state dot and the speed
  in the ports panel: on a computer the marks wrap inside the name's
  cell; on a phone the members and the warning come first and only the
  marks after them are cut short.
- `switch_stale` is a switch's alarm in `/api/alarms`: `switch_ip` is
  its switch and `display` the switch's name.
- The database's migration lines reach the log: `run.py` sets the log up
  before the app is imported. A new database says nothing of the kind.

## v0.8.15 — 2026-11-30

LAG members folded and numbered, menus by role, alarms on the map,
notifications in Russian.

**An aggregate in the ports panel** is one row with its members folded
under it: "2 of 2 members up", a warning when one is down, a member's
loop on the folded row. Unfolded, the members stand right under it,
indented, and stay unfolded while the rates redraw. A member found
from the search unfolds its aggregate once.

**The switch's own number of a LAG group**, where its private MIB has
it — D-Link DGS-1210 F1 for now: "LAG 1 · Gi0/1+Gi0/2" in the ports
panel, the link card, the alarm card and `diag`. The number is given
only when the group's ports are exactly the aggregate's; the port's
name does not change. In the API: `lag_id` on the ports and the alarms
of an aggregate, `a_id` / `b_id` in a link's `lag`. docs/NETWORK.md says
how to add another model.

**Menus without what the role cannot use.** The node menu, Actions,
More on a phone and the header's Arrange leave out what the role may
not do. "Hide menu items my role cannot use" in the account card,
under "On this device", brings them back greyed, as before, for one
browser. An item that cannot run for another reason stays, greyed with
the reason.

**The language in the account card.** Signed in on a computer, RU / EN
is under "On this device" in the account card, not in the header.
Without sign-in, and on a phone, it stays where it was.

**"Show on map"** in an alarm's card brings the map to what the alarm
is about and selects it with a short pulse: a device, a switch,
everything drawn on a port, an aggregate's link and both ends, a
bridge. The alarms panel stays open on a computer; a phone shows the
map first.

**Notifications in Russian, with names.** Telegram and a mail now say
it in three lines: the head word and the title of the alarm type, what
it is about — by a note's name, a switch's sysName, a device's DNS
name, a port with the name of what is drawn on it — and the text; a
clear says how long the alarm lasted. Syslog keeps one line, with the
alarm type's code. `notifications.language` (Settings → Channels, a
setting of a new kind, a choice) is the language of the shared
recipients and syslog; a personal subscription keeps the language of
the page it was confirmed from and can change it in My notifications.
The alarms table, the journal and the log keep their English words.
The database gains `subscriptions.lang`, added at the first start.

Internal: the alarm texts are catalogue keys with their parameters
(`moonlan/alarm_texts.py`); `moonlan/alarm_names.py` names what an
alarm is about. Comments name example switches neutrally.

## v0.8.14 — 2026-11-27

Internal: server.py, stages 4 and 5 — no visible changes. This version
finishes taking server.py apart: what is left of it puts the process
together, about 300 lines of 3078. The page, the API, the log lines and
what the service does are those of v0.8.13.

Where things are now:

- **moonlan/poller.py** — everything that asks the network: the
  collector and the lock per switch, the scan within its budget, the
  restore of the saved readings, the routers' ARP and identity, ping,
  the counters, and `_build_map`, which calls the steps of the map;
- **moonlan/mapping/** — the map, piece by piece: `hosts`, `switches`,
  `bridges`, `router_nodes`, `upkeep`, and `build` — the 499 lines of
  `_build_map` as 21 steps that hand each other a `MapPass`;
- **moonlan/lifecycle.py** — `lifespan` and the six periodic loops;
- **moonlan/routes/polling.py** — `POST /api/scan` and `GET
  /api/polling`; `/api/topology` joined routes/topology.py;
- **moonlan/journal.py** — the journal's groups; `STARTED_AT` is in
  about.py, `configured_switches` in derived.py;
- **moonlan/startup.py**, **moonlan/housekeeping.py** — read `rt`
  themselves, as server.py's functions did in v0.8.11; the wrappers in
  server.py are gone.

The modules stand in layers — server; lifecycle and routes; the poller;
the map; derived, startup and housekeeping; the rest — and a module
imports only from its own layer or below; nothing imports
moonlan.server. tests/test_module_boundaries.py holds the layers. What
`_build_map` does to the database, the alarms and the state, and in
which order, was recorded in four scenarios before the cut and is held
by tests/test_build_map_effects.py; tests/test_map_steps.py holds what
each step reads and writes.

For your own scripts: server.py no longer keeps the names that moved.
`server.run_scan` says where the name lives now — "server.run_scan
moved to moonlan.poller: use moonlan.poller.run_scan" — and so does an
assignment like `server.get_collector = stub`, which used to be
quietly ignored. `server.rt` and `server.app` are where they were.

## v0.8.13 — 2026-11-27

Internal: server.py, stages 2 and 3 — no visible changes. Stage 1
turned out cheap, so this version takes two: the state of the process
in one object, and the routes out of server.py. The page, the API, the
log lines and what the service does are those of v0.8.12.

**moonlan/runtime.py** — the 41 mutable globals of server.py (the
config, the database, the topology state, the alarm engine, the
readings of the switches…) are the fields of one `Runtime`, `rt`, made
once and never replaced. server.py fills it at its import, in the
order it assigned the globals, and the code reads `rt.X` when it runs.
The tests moved onto it by a script: `server.X` → `server.rt.X`,
`patch.object(server, "X")` → `patch.object(server.rt, "X")`. A name
of the state asked of moonlan.server now fails loudly — "server.db
moved to the runtime: use server.rt.db" — so a test left behind cannot
pass checking nothing.

**moonlan/routes/** — 43 of the 46 routes, word for word, by subject:
`system`, `settings`, `notes`, `layout`, `actions`, `alarms`,
`topology`, and `common` for what several of them use.
**moonlan/derived.py** — what both the routes and the scan derive from
the state. Each module has its own APIRouter; server.py puts their
routes into the app one by one (`routes.include`), not with
`app.include_router`, which would make each router one opaque entry
the rights guard cannot see by path. The same methods, paths and
handlers as before — `tests/test_route_table.py` holds them — and the
static page still last. `/api/topology`, `/api/polling` and
`/api/scan` depend on polling and stay in server.py until stage 4.

Beyond `X` → `rt.X` and `@app` → `@router`, one line changed:
`WEB_DIR` counts one folder more up from routes/system.py. The OpenAPI
document (administrators only) names one schema after its new module,
`moonlan__routes__settings__CodeBody`, as signin.py has a `CodeBody`
too. `tests/test_journal.py` reads moonlan/ with its subfolders now,
to keep finding the events written in routes/.
`tests/test_module_boundaries.py` holds the new modules to the border,
`tests/test_runtime.py` the strict module; docs/ARCHITECTURE.md has
the map of the modules and the rule of `rt`.

## v0.8.12 — 2026-11-26

Internal: server.py, stage 1 — no visible changes. server.py has grown
to nearly 5000 lines: 46 routes, more than 50 names at module level.
It is taken apart one stage per version, so that what comes next —
SNMPv3, later WMI/WinRM — does not land in the same file. Each stage is
accepted on one criterion: everything works as before. The page, the
API, the log lines and what the service does are those of v0.8.11.

**moonlan/startup.py** — what the start says, and the port that only
redirects: `configure_logging`, `_config_missing`, `_log_config`,
`_setting_problem`, `_log_settings`, `_log_public_url`,
`_log_transport`, `_log_certificate`, `start_redirect_listener`, and
`CERT_WARN_DAYS`.

**moonlan/housekeeping.py** — the cleanups, the end of the certificate
and the leak watch: `purge_invalid_macs`, `purge_old_hosts`,
`purge_journal`, `hide_confirmed_copies`, `purge_copies`,
`drop_unpinned_positions`, `check_certificate_end`, `resource_usage`,
and `CERT_ALARM_DAYS`, `CERT_CHECK_SECONDS`, `RESOURCE_LOG_SECONDS`,
`CLEANUP_SECONDS`.

The code moved word for word, comments included. What a function reads
from the process it is now given, as parameters named after the
server.py globals they stand for; `_log_certificate` returns the
certificate it read instead of setting the global. server.py keeps a
wrapper of the same name and signature for every function and
re-exports the constants, so no test changed. The loops that run the
cleanups and `purge_layout` stay in server.py for now.

A new module never imports moonlan.server: `tests/test_module_boundaries.py`
checks that, its logger ("moonlan", so the log lines are byte for byte
the same) and every moved name still in server.py. docs/ARCHITECTURE.md
has the map of the modules, the next four stages and the rules of the
border.

## v0.8.11 — 2026-11-26

A router on LACP: its own MACs, LLDP behind an aggregate, no false
damaged copy. The refactoring waits a version: the production network
found a bug. A router of `routers:`, the one all traffic goes through,
moved from a single port of a switch onto a LACP pair of the same
switch, and left the map. Its bond's MAC, the source of all its
traffic, was on neither the map nor "Not on map"; the MAC of the
bond's second member was drawn in its place, and the operator named it
after the router; no node had the router's name, and the MAC of the
port it had left stayed grey there.

**A router of `routers:` says which MACs are its own.** On every scan,
with the ARP table, MoonLan reads from each router `ifPhysAddress`,
`ifName` (`ifDescr` where it is empty), `ifType` and `ipAdEntIfIndex`
— through the same guarded walks as everything else. A router's own
addresses are never in its own ARP table, so until now its own MACs
had no IP, and the bond's MAC, two bits from the member's confirmed a
few days before, was held back as a damaged copy. Now every MAC a
router reports as its own:
- carries the router's address from `routers:` (ARP is the fallback);
- vouches for itself as an IP does: never a copy candidate, never held
  back, confirmed at once without `new_mac`; a copy mark or a hold
  already in the database is undone on the first scan, with one INFO
  line;
- is drawn as one node per router: the MAC of the interface the
  `routers:` address is on, where the switches see it, or else another
  of its MACs they see. Its other MACs — on the same port, on another
  one, or only in the database — are drawn as that node, and their
  records stay. An LLDP bridge that is the router is its node instead.

The node's card has a new section, "Router interfaces": each MAC by
the name of the interface it belongs to, `bond1 · 02:ee:… (on the
map)`, `ether5 · …`, `ether2 · …`, and the MACs no switch table ever
had in one line under them. A name, a note or a pin left on one of the
router's MACs moves to the node once, when the node has none of its
own; the journal records it as a note moved and a node pinned, by
MoonLan. A router that answers none of these tables works as before,
through ARP; the log says so once.

**LLDP behind an aggregate is on the aggregate.** LLDP arrives on a
physical member, while the devices behind an aggregate are on the
aggregate, so for a neighbour behind a LAG nothing matched by switch
and port worked: a bridge did not take over the pseudo-switch of its
port, its own MAC stayed a second node, a non-bridge's name reached no
host. The neighbour is now on the aggregate, both kinds — IEEE
8023-LAG-MIB and the synthetic D-Link trunk — with the member kept for
whoever needs it. The ports panel still shows it on the member's row.
And an LLDP neighbour is the router when its chassis ID is one of the
router's MACs or its addresses are the router's: the router on LACP
announced itself under the MAC of the port it had left.

**diag.** `diag --host <MAC>` says first, in one line, what settles a
case of this kind: `an interface of router 10.1.0.1 (bond1)`, or `held
back as a possible damaged copy of <sample> (N bits)`. `diag
--topology` gives an aggregate the state the ports panel gives it — up
while one member is — instead of printing `[LAG … DOWN]` with both
members working.

The demo has the router: on access-sw-1 Gi0/20 in the first scan, on
the pair Gi0/15+Gi0/16 from the second, with the bond two bits from
its member and LLDP under a third MAC.

## v0.8.10 — 2026-11-24

Two fingers move the map, a correction about UTF-8 logs. From the
acceptance of v0.8.9 on the production network; a short version, since
the ones after it rearrange the code and are accepted by "everything as
before".

**Two fingers move the map.** On both phones two fingers zoomed the map
but could not move it: vis-network 9.1.9 zooms on a pinch around the
point between the fingers where it is now, and drops a pan while a
pinch is on. Each step of a pinch now moves the view by as much as the
centre between the fingers moved, through vis's own `moveTo`; vis zooms
after that, about the same place, so the point under the fingers stays
under them while they spread, close in or slide. Two fingers on a node
move the map, not the node, in Arrange too. A second finger ends a long
press — in an even pinch the centre hardly moves, and the menu of the
node under the first finger could open half a second in — and the
fingers coming up are no click. One finger, the mouse, the wheel and a
touchpad's pinch are as they were.

**Correction.** The v0.8.9 entry on UTF-8 logs says "—" and "§" came
out as `\u2014` and `\xa7` in the systemd journal. They did not: the
journal there runs under `LANG=en_US.UTF-8` and has "—" as it is; the
`\u2014` came from copying a terminal's output, which spoiled the
Cyrillic in the same paste. The fix stays — under a real 8-bit locale
(`LANG=en_US`) the stream is spoiled just so, and that is reproduced —
only the explanation was wrong. `moonlan/textio.py` and
[OPERATIONS](docs/OPERATIONS.md) now say it as a condition, and tell
you to look at the journal itself (`journalctl … | od -c` or a
screenshot) before you believe a `\uXXXX`.

## v0.8.9 — 2026-11-24

A long press that keeps its menu, alarm texts that stay true, ping and
"Not on map", UTF-8 logs. From the acceptance of v0.8.8 on the
production network.

**A long press on a phone.** On Android a long press sends
contextmenu, and the node menu opened — then the finger came up, the
release went on to vis as a click, and the click closed the menu and
opened the card; it had been so since v0.8.4. Safari on an iPhone sends
no contextmenu for a long press, so the menu never opened there. Now a
finger held still for half a second opens the menu at the finger on
both, contextmenu opens it if it comes first, one per press. A press
that opened the menu ends without a click; a finger that moves on is a
drag that closes the menu; in Arrange a long press on a pinned node
releases it, as the right button does. A short tap opens the card. The
press is told apart by a flag started over at the first input of every
press, not by swallowing the next click. A mouse is as it was.

**Alarm texts that stay true.** `_raise` leaves an active alarm alone,
so a text put together at the raise kept its words after the facts had
moved. Now each type is one of two kinds. Written to stay true and
never rewritten: `host_down` "has not answered ping since <its last
answer>", `switch_down` "has not answered SNMP since <the first missed
poll>", `port_util`, `port_errors` and `port_discards` the value "at
<time> (threshold T)", `stp_topology_change` "at <time>: N changes in
one scan", `tls_cert_expiring` "expires on <date>". Brought up to date
in place when the facts change — no notification, no journal entry, not
a raise for flap damping: `port_hosts_down` ("still silent: K of N"),
`lag_degraded`, `port_flapping`, `unmanaged_bridge_detected`,
`stp_root_changed` ("now follows R2 (was P)"), `stp_fragmented`,
`loop_detection_disabled`, `loop_detected`. A text an older version
left is replaced on the next evaluation. **`switch_stale` clears with
words that say what happened:** a full poll, "it stopped answering —
switch_down follows it from the second missed poll", or "no longer in
switches:".

**"Not on map": a ping counts while the record holds an address.** A
ping goes to the address, and once the address is another device's, so
is the answer — the mistake v0.8.8 fixed for ARP. Such a row in "Not
seen for a while" reads "answered ping at DD.MM HH:MM · no longer holds
an address".

**The log in UTF-8.** In the systemd journal "—" and "§" came out as
`\u2014` and `\xa7`: under a non-UTF-8 locale (`LANG=en_US` is
ISO-8859-1) Python cannot write the first and writes the second as a
byte journalctl will not show, and PEP 538 / PEP 540 act only on the C
and POSIX locales. The service and `diag` switch their streams to UTF-8
before the first line; the example unit gets `Environment=PYTHONUTF8=1`.

**The demo**: the devices behind access-sw-2 Gi0/5 go silent at once,
one of them answers again four ping cycles later and the alarm's text
says who is still silent, and a record that answered ping hours ago
holds no address any more.

## v0.8.8 — 2026-11-24

A walk that cannot loop, where a poll's budget went, diag over HTTPS,
no page zoom on a phone, ARP and "Not on map", alarm text that stays
true. Fixes from the acceptance of v0.8.7 on the production network,
and a bug from a phone.

**A walk the agent sends round in circles ends.** An agent of RouterOS
6.x answers GETNEXT on `lldpRemManAddrIfSubtype` with that very OID and
`noSuchObject`, every time — both forbidden by RFC 3416 §4.2.2. pysnmp
does not check what comes back, and `_walk` skipped no-such rows
without counting them, so the same request went out hundreds of times a
second until the poll budget took the whole poll down: that switch's
full poll never finished once, and the polls sharing the event loop
slowed down meanwhile. A walk now ends on an answer that repeats — the
OID asked for, or one the walk has already had (`repeated_oid`) — and
on 100 no-such answers in a row (`no_such_run`); one such row in a
table is still skipped. An answer that only goes back, to an OID not
seen yet, is the agent's order and not a loop: an access switch hands
its Q-BRIDGE table out VLAN by VLAN, not in numeric order, and ending
the walk at the step back lost the rows after it on every scan. Such a
table is read to its end, with one INFO. The rows
that came stay, the walk is not resumed and it is not a dead-OID
strike — it costs one request now. One WARNING per switch and OID in
the life of the process, one INFO when it walks normally again;
`/api/skipped-oids` lists them as `walk_faults`, `diag --skipped`
prints them apart from the pauses, and `diag --walk` stops on the fault
and says why instead of hanging — and does not call it a silence.

**Where a poll's budget went.** "Did not finish its poll within the
120 s budget" said nothing about where. Every walk of a full poll is
timed now. The WARNING ends with "cut in the walk of <oid> (<name>)
after N row(s) and S s" — or between walks, or before the first;
`/api/polling` has `cut_at` (`null` once a full poll finishes) and the
three `slowest_walks` of the last poll; `diag --config` prints both
under each switch. The name is the constant MoonLan knows the OID by
(`LLDP_REM_MAN_ADDR_IF_SUBTYPE`). No limit per walk: the budget stays
the only clock.

**diag over HTTPS.** With `listen.tls_cert` the service's port speaks
only TLS, and `diag --config`, `--layout` and `--skipped` failed. They
go over https now, trusting exactly the configured certificate: no CA,
no "do not verify" — the certificate the service presents is compared
with the first one in `listen.tls_cert` after the handshake and before
anything is sent, so on a mismatch neither the request nor the console
token goes out.

**A phone: two fingers zoom the map.** A pinch anywhere zoomed the
whole page, and with the tab bar fixed at the bottom the header, the
tabs and the card went off the screen. On a phone (720 px and
narrower) the viewport says `maximum-scale=1`, `touch-action` keeps
panning only and the map takes its gestures itself; Safari's gesture
events are cancelled outside the map for old iOS. A computer and a
tablet zoom as before. In place of the page zoom, **Text size** in
More: 100, 115 or 130 % of the root font, kept in the browser; fields
stay at 16 px or more.

**"Not on map": ARP while the address is held.** 140 of 142 records
"Not on map" had no IP: `last_arp` stays when the address goes to
another MAC or is released unconfirmed, and kept them "recent" after
the very ARP that showed they were gone. ARP now counts only for a
record that holds an address. `seen_by` — `fdb`, `arp` or `ping` —
says where `seen_at` comes from, and such a row in "Not seen for a
while" reads "in ARP at DD.MM HH:MM · no longer holds an address".

**The text of `switch_stale` stays true.** It was built once, at the
raise: "the data on the map is from 2026-11-17" outlived a restart that
took that reading off the map, and "in N scans running" stood still. It
now says only what holds while it stands — answered or not known, what
the map shows (this run's last full poll, the reading saved before the
restart, or an empty node) and since when — and is brought up to date
in place on every scan, after a restart on the first, with no second
notification and no journal entry. Active `switch_stale` alarms are
taken back at the start, so the first full poll after a restart clears
them.

**The line under a row** in the lists of hosts, "Not on map" and "Not
seen for a while" no longer repeats the row: a device with neither a
name nor an IP shows its MAC once, one with an IP alone its IP once.

**The demo** has `cut_at` on its two late switches and `slowest_walks`
on the rest, a `switch_stale` on the switch never read in full left
with the old words and brought up to date by the first scan, and
records seen in ARP hours ago that hold no address.

## v0.8.7 — 2026-11-23

A switch stays on the map without a fresh poll, "Not on map" in two, a
journal without the noise, icons in More. From the acceptance of v0.8.6
on the production network.

**A switch stays on the map.** A switch that never finished its poll
inside the budget lived on the map only as long as the process held its
reading. After a restart it was gone: no node, its name under "Notes
without a node", and `/api/polling` said `reachable: false` — the
default of an empty reading, not a fact. A switch that stopped
answering vanished the same way. Every switch of `switches:` is now on
the map in one of five states, `state` in `/api/topology` and
`/api/polling`: fresh; over budget, from its last reading, as before;
not answering, from its last reading, the node marked "not answering
since HH:MM" and its branch muted; restored, the reading saved in the
database, "data from before the restart"; and never read in full, an
empty dashed node with its address and its name, standing on the port
its management MAC is seen on. The card says which in one line, the
rest behind the ⓘ; for one never read in full, how many scans did not
fit how long a budget, and that `host_budget_seconds` in its entry
under `switches:` is where that changes. A link to a muted switch says
"from the reading of …".

The last full reading of each switch is in a new table,
`switch_readings`, replaced after every full poll: explicit
`to_dict()` / `from_dict()` with a `format`, no pickle, nothing about
the current scan and no loop detection. At the start each switch gets
its reading back unless the format differs or it is older than
`host_retention_days`; readings of switches no longer configured are
deleted. The map is drawn from them at once, dated by the newest one,
through the code of a scan with every write turned off. What a reading
shows is never a sighting: no `last_seen`, no `seen_count`, no
confirmation, no `new_mac`, no FDB smoothing, no LLDP or bridge "last
seen". `switch_down` goes by `answered`, this scan's answer — true,
false, or null when unknown — never by what is drawn; a budget that ran
out after the first answer is `answered: true`, and `switch_stale` says
"whether it is reachable is not known" only when it is not.

**"Not on map" in two.** The list had become an archive: 480 records,
478 of them unseen for longer than `host_grace_hours`, and the two
devices that are there now without a place were lost in it. Each record
off the map carries `recent` — seen by a switch table, ARP or a ping
inside `host_grace_hours` — and `off_map`: `uplink_only`, `no_port` or
`expired`. "Not on map" is the recent ones; "Not seen for a while · N"
under it is the rest, folded until opened (the browser remembers),
newest first with "seen DD.MM · switch port"; the search goes through
both and opens it when it finds something there. The card of such a
record says since when nobody has seen it and on which day
`host_retention_days` deletes it. `/api/status` adds
`unlocated_recent` and `unlocated_gone`; `unlocated_count` is all of
them, as before.

**The journal.** 2810 of 4315 "Devices" events were `ip_released`; they
have a group of their own, "Addresses", after "Ping". The journal was
never cleaned — about two thousand events a day, nine in ten of them
pings. Two new settings beside `host_retention_days`:
`journal_keep_days` (365, 0 — for good) and `journal_ping_keep_days`
(30, 0 — as the rest). The cleanup runs at the start and once a day,
10 000 rows per transaction, one INFO line, nothing in the journal
about itself and no `VACUUM`. `diag --config` prints both terms, the
journal's size and its oldest event.

**Icons in More.** Each row of More on a phone has its icon on the
left, as the v0.8.6 mockup had them: an inline SVG from one table
beside `moreItems()`; a row without one fails a test. The Actions menu
on a computer has none, as before.

**The demo** has a switch that never finishes its poll (an empty node
named "Annex" on the core's Gi0/16), one that stops answering on scans
3 and 4 and comes back (`switch_down` rises and clears), a fresh
database with one switch's reading in it (restored until the first
scan, which is still the initial inventory), records "Not seen for a
while" and `ip_released` events.

## v0.8.6 — 2026-11-22

A phone with the sections at the bottom, aggregates named by their
members, a journal that can be filtered and read back. From the
acceptance of v0.8.5 on the production network.

**A phone.** On a Pixel 10 the header took four rows — the name, the
status with RU/EN, seven buttons, the account — plus the "List and
search" bar: 184 px, a fifth of the screen, all of it out of the
thumb's reach. At 720 px and narrower the header is now one row, the
name and a status button: the time of the scan, and a mark with how
many switches ran out of time when some did; a tap opens the whole
sentence and what is behind it, which a computer has in the tooltip.
The notice under it is one line, a tap shows all of it. The sections
are a bar at the bottom: **Map**, **Search** (the lists and the search
on the whole screen; a row goes back to the map with the node chosen
and its card open), **Alarms** (the bell's count on it), **Journal**
and **More** — the account and RU / EN, the STP tree, Arrange as a
switch, the items of Actions with their groups (the same data as the
menu: an item added there is here too), Sign out; what a role may not
use is grey with the reason. The map's tools stand at the bottom
right: freeze, port numbers and a new "fit to the screen". Arranging,
when on, is a bar on the map with "Turn off" in it. A card is a sheet
over the lower half of the map; every other panel fills the room
between the header and the bar, and × goes back to where it was opened
from — More, the alarms, the card, the map. Each view is one history
entry, so Android's Back steps back one at a time, as Esc does; a
reload opens the map. The "List and search" bar and its stored state
are gone. Wider than 720 px nothing changes.

**Aggregates by their members.** An LACP link between two core
switches was right, and its ends were called "bridge-port 1" and
"bridge-port 25" — numbers D-Link changes when the members flap. An aggregate inferred
from the `dot1dBasePortIfIndex` gaps is now "LAG 1/1+1/2",
"LAG 1/25+1/26", on both ends of the link, the group behind the trunk,
the devices, the STP table and the export. In the ports panel its row
was "no link, 0, —" beside its live members; it is now made of them —
up when one is, the speed of those that are up, traffic, errors and
discards summed, `aggregate` and `members` in the API.

**A synthetic port only for an aggregate.** An access switch once
answered a MAC-table row with bridge-port 402792706, on a mapping with
no gaps. The collector made it a port before asking whether it was an
aggregate, and "-402792706" stayed in the database as the port of
three devices — "Offline · 3". A bridge-port missing from the mapping
is now a port only when it is an aggregate; otherwise its rows are
dropped, counted in the FDB line ("unknown bridge-port: 1"), reported
once per process with the number and the addresses, and listed as
rejected by `diag --fdb`. A port is never named by a negative number;
an index the poll has no port for places no device and draws a link
end as "?". After each full poll the database follows: "bridge-port N"
of an aggregate takes its new name, any other "bridge-port N" and every
"-N" is reset (the device goes off the map until it is seen again), and
the layout and notes keys are renamed where the aggregate is known.

**Loop Detection and spanning tree.** `loop_detection_disabled` on a
core switch said "this network runs no spanning tree" for two months
after RSTP had been switched on and its root confirmed by the neighbours: the words
were in the text and nowhere in the check. It now looks at the switch's
STP verdict: off with a tree running raises nothing and clears the
active alarm in the next counters cycle; off without one, or with STP
not visible, says so about this switch.

**The journal.** Of the last 1000 events 952 were pings, the API gave
at most 1000 (12.9 hours there) and the page 100. Every event now has a
group — alarms, ping, devices, map, users, settings, other — kept in
one place on the server and sent with it. `/api/journal` takes `group`
(repeatable) and `before`, and says where the next page starts; a new
`(event, id)` index makes any page about a millisecond on 500 000 rows.
The page has a row of filters and "Show more".

**The demo** names its D-Link trunks "LAG …" and renames the note left
under the old name; access-sw-4 answers a row on bridge-port 402792706
every scan, dropped with one warning; the core has Loop Detection off
with its tree running and no alarm; the journal starts with an event
of every group.

## v0.8.5 — 2026-10-29

Damaged copies of a MAC stay off the map. From a port that showed
"Offline · 111": a hundred and eleven addresses, almost all of them
copies of one, with "Hide damaged copies of MAC addresses" on.

**Why the filter let them through.** A copy was looked for only among
the addresses that would still be unconfirmed after the poll. With
`new_host_confirm_scans: 2` a copy seen for the second time was not
among them — it was about to be confirmed — so it was measured as a
real address instead, and confirmed. Every copy that stayed in a MAC
table for two polls became a device, and copies of copies became the
real addresses the next copies were measured against.

**Now.** What may be a copy and what is real are two sets: an address
the database has not accepted (no IP, not confirmed, or new) however
many polls it is seen in, against the ones it had accepted before this
poll, or with an IP. A real address counts on any port of the same
switch, and for `host_grace_hours` after it was last seen there: a
computer switched off, or moved from port 3 to port 5, leaves its
copies behind. On another switch it does not count. An IP still
confirms an address, however alike. The copies no longer make their
port "a switch without SNMP" either.

**The copies already confirmed** — about a hundred on the server that
reported it — are found by their record: never an IP, an ARP entry, a
ping reply or a name, at most ten sightings, not watched, no label or
note, near an address with an IP on the same switch, and at least
`corruption_macs_threshold` (5) of them around that one address — two
machines of one batch never make a crowd like that. The first start or
scan takes them off the map, out of the offline groups and the list
beside it, with one journal entry: "Damaged MAC copies removed ·
20:7b:d5:46:92:8d: 104 addresses on … 1/5", the addresses in its data.
The next daily cleanup deletes them. A new column, `hosts.corrupt_of`,
is added at the start.

**Adapter or port.** The ⚠ mark in the ports panel and the
`port_frame_corruption` alarm said "check the cable, the patch cord and
the port". Here the cable tested fine and another port did not help:
the Ethernet of a USB-C hub garbled what it sent. Copies of one address
now say that device's network adapter is the likelier fault (with its
maker, when the IEEE register knows it); copies of several, the cable,
the patch cord, the port or an unmanaged switch behind it. The alarm in
the page adds the port's inbound errors over one scan interval —
"inbound errors in 10 min: 340". Worded in the page, in both languages.

**The demo** has its damaged port on access-sw-1 now, polled in full
every scan: on access-sw-2, which runs out of its budget from the
second scan on, the copies never reached the database and were drawn on
the map. Its errors are inbound only, the copies repeat from the 13th
scan on, and a dozen copies an older version confirmed are taken off
the map by the first scan.

## v0.8.4 — 2026-10-28

Settings in the page, alarms to one's own mail and Telegram. From the
operator's notes held over from v0.8.3.

**Settings.** What the map shows and how alarms rise is no longer a
config.yaml key: the Actions menu → Settings. The map and the
inventory (the grouping thresholds, how long a device stays, how long
it is kept), the polling intervals, every alarm threshold, the damping
of repeats and flapping, the alarm → channel table and the shared
recipients — each with what it does behind its ⓘ, its unit, its
default, when a change applies and who changed it last. A section is
saved in one request, checked by the server first (a value out of range
stays under its field with what was typed), and applied without a
restart: a scan asleep for ten minutes is woken by a new interval, and
after a change a scan applies the page offers to scan now. The journal
says "Offline group threshold: 2 → 3"; the log says the same in one
line. Every role sees the settings; an administrator changes them, the
others see them read-only and why. Secrets stay in config.yaml, with
everything else about infrastructure: a channel shows only as set up on
the server or not.

**Upgrading.** The first start moves every such value your config.yaml
has into the database ("Settings from config.yaml" in the journal) and
reads that part of the file no more; the log and `diag --config` name
the keys to remove. A value out of range is not moved, and said.
`scan_interval_minutes: 0` now means only on request, as the
documentation always said — it meant once an hour. The retention and
layout cleanups also run once a day, not only at a start.

**One's own notifications.** Every account adds its own email —
confirmed with a six-digit code, in the language of its page — and its
own Telegram — connected with a link to the bot, or the QR code of it
from a phone, and Start; the page says "connected" by itself. An
address gets nothing but its confirmation until it is confirmed. Which
alarms: as the shared table, following it, or one's own choice. An
address that is both shared and personal gets one message; a disabled
account gets nothing; an administrator sees ✉ / ✈ in Users and can turn
somebody's notifications off. A bot that another program polls cannot
connect chats by a link, and the page says so: MoonLan wants a bot of
its own (docs/OPERATIONS.md).

**Delivery.** One message per address now: nobody sees who else gets an
alarm, a refused address does not stop the others, and a Telegram chat
that failed no longer ends the round for the chats after it. A failure
is logged with its channel and account, never the address.

**QR codes without a library.** The TOTP secret had lost its QR code in
v0.8.3: it came from a library on cdnjs, which the page's
Content-Security-Policy no longer runs. The page draws QR codes itself
now, for TOTP and for the Telegram link.

**A panel over an empty map.** "The map is empty" lay over every panel
and took the clicks meant for the lower half of one — on the very map a
new installation opens Settings on. The panels are above it now.

## v0.8.3 — 2026-10-27

Names from the network as text, ports on an upright phone, an image on
Docker Hub. From an audit of the page's code, checked line by line, and
from the operator's notes.

**Names from the network as text.** The cards were template strings put
into the page as HTML, with an escape here and there. Where one was
left out — a switch's sysName and sysDescr, an LLDP neighbour's name, a
DNS name, an interface name, the devices of a group, a link's title —
the name went in as markup: a laptop with lldpd announcing itself as
`<img src=x onerror=…>` ran a script in the session of whoever opened
its card, an administrator's included. The cards are built with
escaping by default now; markup goes in only where the code says so.
Behind that, every answer carries a Content-Security-Policy that runs
scripts from MoonLan only, `nosniff` and `Referrer-Policy:
same-origin`, and vis-network is served by MoonLan itself — the map
opens on a management network without the internet too. What vis-network
does not publish and the map uses — six things — is looked for once the
map is made; if a later vis lacks one, that feature is off and the map
still works.

**Ports on an upright phone.** The port's column took the width of a
375 px screen and the numbers were gone under it. On a phone it is at
most 40% now, the name wraps, the marks — the LLDP neighbour, "external
uplink" — go to a line of their own under it, and the headers are short
("In", «Вх.») with the full name in the tooltip.

**Small things the audit found.** A late answer opened a panel that had
been closed meanwhile, and opening two switches' ports quickly left two
30-second timers running: an answer now opens nothing that was closed
or replaced. A double click on "Save" sent two requests and wrote the
journal twice: every button that writes runs once at a time. A name
with `$&` in it no longer garbles the sentence it is in. Fields are 16 px
on a phone, so iOS does not zoom into them; every button of the page
has a type; the empty header of the ports table is named for a screen
reader. A debounce of the search was not added: it takes 1–3 ms a
keystroke on a thousand devices.

**Docker.** An image for amd64 and arm64 on Docker Hub
(`neonight/moonlan`) and GitHub's registry (`ghcr.io/neonight-d/moonlan`),
published on a release tag: the demo in one command, docker compose with
`/config` and `/data`, the console through `docker exec`, a health
check, a non-root user, the build in About. Every push builds the image
and runs it as an operator would. See docs/DOCKER.md.

## v0.8.2 — 2026-10-26

Russian without English in it, a page that stays put on a phone, the
lists from the keyboard. No new features: corrections, from a
colleague, from a phone, and from an automated test of the interface.

**Russian with no English in it.** In the Russian interface the STP
panel's tooltip on "not operating" was the server's English sentence
("answers dot1dStp* with nothing at all…"). The verdict now comes as
one of nine codes and its numbers — the root, the cost, the changes,
the times, the neighbours — and the page words it in its language; the
English sentence stays for the log and diag --stp, and an older or
newer server's code the page does not know is shown as that sentence.
The same rule went through the rest of the page: a link the inference
withdraws is journalled as data and worded by the page (until now the
journal said only "Link withdrawn", without which link or why; older
entries keep the line they were written with), the hint of a port that
looks like a way out no longer says "and 3 more" in English, nor a
loop-detection profile "matched by probe". What an SNMP agent, a ping
or the operating system said is theirs, and stays as it is. The close
buttons, the search field and the language switch have names in the
page's language. A change of language redraws every open panel — About,
notes without a node, one's own account and the export window used to
keep their contents in the other language — and the export window
keeps what was picked in it.

**A page that stays put on a phone.** The page was 100vh high, and on a
phone that is taller than what is seen while the address bar shows: a
finger on the header, a menu or a card moved the whole page and left
an empty strip under the map. It is the height actually seen now
(100dvh), and the page itself never scrolls — nor pulls to refresh in
the middle of arranging the map. A long card, a panel, the menu and the
list scroll inside themselves, and a menu is never taller than the room
under its button. Two fingers still zoom. The header's buttons stay as
they look and take a finger's 44 by 44 px around them, as far as the
room between them allows.

**The lists from the keyboard.** The map is a canvas, and a row of the
list on the left took no focus: with the keyboard there was no way onto
a switch at all. A row is a button now; Tab from the search goes to the
first row found, the arrows, Home and End through the rows, Enter opens
the node and its card with the focus left on the row.

**The export.** The lines of an export no longer carry the load of the
minute it was made — on paper it is untrue an hour later; the speed,
LACP, the trunk and STP blocking stay. PDF with "Everything" says that
on paper the devices' captions come out unreadably small. "The map is
still being laid out" followed vis's own flag, which on a big map never
came over a map that stood still to the eye; it follows what is seen
now — nodes moving on the screen in the last seconds.

## v0.8.1 — 2026-10-23

The map on paper and in Draw.io, an offline room keeps its name, About.

**An offline room keeps its name.** A classroom's switch without SNMP
is on the map only while something behind it answers. In the evening,
with the computers off, the same port held an offline group instead —
and "Room 305" went with the switch, and after three scans into "Notes
without a node". An offline group now carries the name of the switch
without SNMP on its port while that switch is not drawn: the same name,
"Offline · 2" small under it, in the "Named" list too, and the note is
not without a node while the group is there. A name written through
the group is the switch's; a group on a port nobody named takes none,
as before. A name deleted from the map no longer stays on it until the
next scan.

**Names only where there is a place.** A group behind a trunk is a
guess at where its devices are, and a name on it named a guess: it
takes none now, greyed with the reason, by hand, by a move or by an
import. One written in v0.8.0 is under "Notes without a node" at once,
marked, to be moved to a real node or deleted. A named LLDP bridge
showed its name's raw `<b>` until it was selected: the bridge set a
font of its own, without the markup. Every kind of node takes its font
from one place now, and a selection changes its brightness, never its
size.

**The map on paper and in Draw.io.** "Export the map…" in Actions, for
every role, exports what is on the screen — the same nodes, lines and
layout; the layout lives in the browser, so the picture is made there.
"Infrastructure", with the devices as a number under their switch
("23 devices"), or "Everything"; the port numbers as the map words
them, "numbers only" included, or none. The dark map's colours mean
nothing on paper, so nodes and lines are drawn by what they mean —
measured by LLDP or by the MAC tables, a guess, a ring nothing
explains, STP blocking, a loop, LACP, a trunk — in a light palette, and
a legend of only what the drawing has says which is which. PDF comes
out of the browser's own printing, "Save as PDF": vector, with its
fonts, Cyrillic included, and no new dependency. A4, A3 or A2,
landscape or portrait; the title, the time of the last scan and of the
export, who exported it and the version; and on the following pages
"Names and notes": every named node with what it is and where, sorted
by name — the sheet for the cabinet door. Draw.io: an uncompressed
.drawio for diagrams.net and draw.io desktop; a node carries its
MoonLan id, IP, MAC and note as data ("Edit Data", search), the port
numbers are labels of their line and go with it when a node is moved,
and a name with markup in it stays text through both levels of
escaping. SVG: the same drawing with its legend. An export writes
nothing to the journal: it changes nothing.

**About.** The last item of Actions, for everybody, sign-in off
included: the version and the build — the commit the service started
from, read out of .git without running git: whoever pulls main between
tags cannot tell otherwise which code runs. The copyright and the MIT
licence, its full text on request; the repository, Issues,
SECURITY.md, this version's changelog and the docs; the components
with the versions installed and their licences; the IEEE register. An
administrator also sees the server — Python, the system, uptime,
sign-in, HTTPS — and nobody else does. "Copy the details for a bug
report" puts it all on the clipboard as plain text. `GET /api/about`,
`GET /api/about/license`.

## v0.8.0 — 2026-10-22

Names and notes on the map, import by MAC, switches found by maker.

**Switches found by their maker.** "d-link" found D-Link devices and
not one of the D-Link switches being polled: a switch was searched by
its name and the line under it. It is searched now by its name,
address, bridge MAC, maker, model and the whole sysDescr — which
names the maker and the model where the MAC register does not. With a
query, each list counts what is left of how many: "Switches 2 of 9".

**Names and notes.** A switch without SNMP stands in a classroom, and
on the map every one of them was called "Switch without SNMP". A node
— a switch, a device, an LLDP bridge, a switch without SNMP, an
external network, a group behind a trunk — can now have a name, one
line of up to 40 characters, and a note, free text in its card. The
name is the first line of the caption, in bold, and what MoonLan calls
the node stays under it: "Room 214", with "switch without SNMP" small
below. A person's word and MoonLan's inference, both in sight. vis
reads such a caption as markup, so a name cannot become markup:
nothing in it can form a tag. "Name and note…" in the card and the node
menu opens an editor in the card — Enter saves, Escape cancels, a
refusal stays under the fields with what was typed — and for a switch
without SNMP offers the names of its devices to pick from, LLDP names
first: the switch is often one of them, but which one MoonLan cannot
tell. Greyed with the reason for a viewer and for an offline group,
which is whatever is missing from the tables right now and has no
name. Names and notes are searched with the rest, and named nodes that
no list has are in a new list, "Named". Every change is in the
journal, with who made it.

**Notes without a node.** A note is kept by the node's id, and for a
switch without SNMP that has a port in it: a cable moved to another
port leaves the note without its node. A note is never deleted by
MoonLan — what it says is known nowhere else. After three scans in a
row without its node it is listed under "Notes without a node" in
Actions, with the node in words and since when; it can be deleted, or
moved to a node of the map from that node's editor. A node that comes
back takes its note back by itself.

**Import and export by MAC.** A CSV of mac;label;note — what Excel
saves in a Russian Windows, `;` and cp1251, as well as `,`, tabs and
UTF-8 — imported by administrators with a preview first: how many
would be written, how many of them are on the map, how many skipped,
every error by its line. A MAC goes on a device, a switch by its
bridge MAC or an LLDP bridge; one nobody has waits for its device. An
empty cell changes nothing and a note written by hand is never
overwritten. Export gives the notes that have a MAC in the same
format. `python -m moonlan.notes import|export` does the same on the
server, through the running service.

Hand-drawn links and nodes are not made, for good: the topology is
built only from what the switches report over SNMP and LLDP.

## v0.7.10 — 2026-10-21

The layout of v0.7.8, tags that keep apart, numbers only. Goes out
instead of v0.7.9, with everything in it.

**The layout of v0.7.8.** v0.7.9's straight lines took vis's support
nodes out of the physics — one per line, each pushing everything else
away — and on the production network the branches drew in to the
centre and the groups of devices shrank into balls. Lines are curves
on their supports again. The bend v0.7.9 set out to fix is fixed where
it came from: with the layout frozen, the supports of a dragged node's
lines move with it, to the same place relative to the line, so a line
turns and stretches and keeps its curve. On the demo, the mean
switch–device line and the radius of a group of devices are within
2 % of v0.7.8; v0.7.9's were 27–29 % shorter.

**Tags that keep apart.** A port tag no longer lies on its own switch —
beside a wide switch it did — and tags no longer stand on one another.
Each starts just past its node and walks along its own line until it
is clear of the tags placed before it, so a fan of lines becomes a
staircase. A tag on a link between switches stays on its half of the
free part of the line; on any other line it may go up to the far
node. Where there is no room, "everywhere" leaves the tag out — the
number is in the link's card and the ports panel — and the selection
gets it anyway. Tags are placed again only when something moved, and
"everywhere" places only those on and around the screen: on the demo
multiplied to 600 devices, a frame of a drag with every line tagged
takes about 4 ms.

**Numbers only.** A tick under the three modes of the port numbers'
menu: on a switch whose physical ports all have one beginning before
their number, a tag shows the number alone — "Slot0/25" is "25", an
aggregate "23,24". A stack ("1/5" and "2/5") or a MikroTik with ether
and sfp ports keeps the names, because there a bare number would name
two ports. The server sends the beginning as `port_prefix` in
`/api/topology`.

**CI that does not hang.** The run of v0.7.9 hung for 19 minutes on a
test client the newest Starlette broke, and the log said nothing.
The tests' job now stops after 15 minutes, and a test that hangs ten
minutes in fails the run with the stack of every thread in the log —
checked once on purpose.

## v0.7.9 — 2026-10-21

Not released: went into v0.7.10 with fixes.

Port numbers on the lines, two cables between two switches, short cards.

**Lines that follow their nodes.** The edges had no `smooth` option,
so vis-network hung each of them on an invisible support node of the
physics. With the layout frozen the supports stayed where they were,
and a node dragged away pulled its lines into arcs through its old
spot. v0.7.9 made the lines straight; that took the supports out of
the physics, and the map shrank. In v0.7.10 the lines are curved
again, and a dragged node takes its supports along.

**Two cables between two switches.** With no LAG and spanning tree
holding one of them in blocking, the map drew one link: whichever
cable LLDP listed last, the blocked one as likely as not, and the
other cable was on no map. The link of the tree is now the cable that
carries traffic, and the second is a link of its own beside it —
curved, so the two do not lie on each other — with its own ports and
its own STP state (`parallel: true` in `/api/topology`). From one end
alone, one neighbour on two ports is what forwarded LLDP looks like,
and that stays the default reading; it is a second cable only when both
ends report each cable port for port, nobody else talks on those
ports, and one of the cables is blocked. The demo has such a pair,
core-sw — access-sw-2, the second cable on an SFP port named
TenGigabitEthernet1/0/1.

**Pin and Unpin.** The menu said "Place here" and "Release", the header
"placed by hand", and the Russian interface had three verbs for two
actions. A node is pinned and unpinned now: in the menu, the header,
the hints, the journal, the docs and the service's own log.

**Short cards.** Some cards had more explanation than data. Each
explanation is one line now that names the fact — "This node is
pinned", "The loop-detection state of this model is unknown" — and the
full text, why and what to do about it, is the line's tooltip and,
behind ⓘ, a paragraph that opens in the card: a phone has no hover.

**The list folds away on a phone.** At 720 px and narrower the list and
the search took up to 40 % of the screen above the map. A "List and
search ▴/▾" bar between the header and the map folds them away; the
map takes the room at once, looking at the same spot, and the choice is
kept in the browser.

**Port numbers on the lines.** A green tag at the end of a line with
the port it leaves from, at the node the port belongs to, the speed
staying in the middle. Off, for the selection (the default) or
everywhere, from a button next to Freeze and Arrange. A selected switch
gets the tags of its own ends only; a selected device, group or bridge
the one at the switch end of its line; a selected line both ends. A
long port name is shortened to the number it ends with, an aggregate
shows its members ("3,4", "25+3"); a tag on a red line is red;
"everywhere" stops below half zoom. Drawn on the canvas over the map,
11 px on the screen at any zoom.

## v0.7.8 — 2026-10-01

Who made the device, and one menu per account.

**The maker of a device.** MoonLan knew a device's address, name, port
and VLAN, but not what it is. The first bytes of a MAC address name
the organisation IEEE gave the block to, and the register is public.
`python -m moonlan.oui update` fetches its four files — MA-L, MA-M,
MA-S and IAB, because blocks come in 24, 28 and 36 bits — into `oui/`
next to the database (`oui.path` for elsewhere). Every file must parse
and have the rows a complete register has before any old one is
replaced, so a download cut short leaves the register as it was. IEEE
turns away Python's own User-Agent, so the command says what it is;
when IEEE refuses anyway, or there is no internet, it prints the four
URLs and the folder to put them in by hand. The register is read at
startup, is not in the repository, and is not needed: without it
nothing else changes, and the log says how to get it.

The longest prefix wins — 36 bits, then 28, then 24 — so a device from
a block IEEE carved up is named by its maker, not "IEEE Registration
Authority". A locally administered address — a phone's random one, a
virtual machine's, one set by hand — is not looked up and says so; it
has no maker, and "unknown" would suggest a gap in the register. Names
are given exactly as the register has them, for the search on the
internet that comes next.

Where it is seen: a "Manufacturer" row in the device card, and in the
cards of bridges and switches by their chassis MAC; the search ("mercusys"
finds every MERCUSYS device); the new-device alarm — "new device by
GIGA-BYTE TECHNOLOGY CO.,LTD. on access-sw-1 (10.0.0.21) Gi0/9" in
Telegram and the mail; the journal; the tooltips of LLDP neighbours
and of a port's device lists. `/api/topology` gives `vendor` and
`vendor_status`, which keeps apart a maker not in the register, a
random address and a register not loaded. `diag --oui <mac>` says why a
device shows the maker it does; `--config` shows the register's files
and age; `--hosts` counts the makers. OPERATIONS.md has the command,
the manual way and a monthly systemd timer.

**One menu per account.** Users had six buttons for every account in
two rows — eighteen for three people, with "Delete" beside "Sign out
everywhere". Each row now keeps the role, the state and the keys, and
one ⋯ holds the rest, built from data like the header's Actions: what
cannot be done is greyed out with the reason — no TOTP, no keys, no
sessions — and one's own account or the last administrator is not
offered to be disabled or deleted.

## v0.7.7 — 2026-09-29

"Without a password" means without a password.

On the production machine v0.7.6 signed in with the password and then
the key, but not with the key alone: Windows answered that the security
key did not look familiar. The key had been added with the box ticked,
and still kept no sign-in for the site — "Sign in with a key" gives the
key nothing to look up, so it found nothing.

**The tick decides what is asked of the key.** Ticked, the key is
registered with residentKey and userVerification "required": it keeps
the sign-in on itself and asks for its PIN or a finger, or it refuses;
a key without a PIN gets one offered while being added. v0.7.6 asked
"preferred" whatever the tick said, which on Windows let the system
make a credential the key does not keep. Unticked, "preferred" as
before: a second factor after the password.

**Silence is not a yes.** Asked with "required", a key that registered
keeps the sign-in, and is stored so even when the browser sends no
credProps — which Windows often leaves out. Asked with "preferred", a
missing credProps now stays unknown. v0.7.6 checked only for an
explicit "no", so a browser that said nothing gave the key the
"without a password" mark nothing had confirmed. A key that cannot be
a passkey is refused with a message that says to untick the box,
rather than kept quietly as a second factor.

**Keys added before.** Where "without a password" was never confirmed
by the key, the account page and Users say so — "remove the key and add
it again" — and so do `python -m moonlan.users passkeys` and
`diag --config`. Nothing in the database is changed by itself: such a
key may also be a true passkey from a browser that did not say.

**Browser errors by their cause.** On a page with a certificate error
Chrome turns keys off at once, and MoonLan said the key did not answer;
it now says the browser does not trust the site's certificate and
points to HTTPS.md. "Sign in with a key" names the likeliest cause
after a cancel: a key added as a second factor keeps no sign-in for
the site.

## v0.7.6 — 2026-09-28

HTTPS, and signing in with a key.

v0.7.4 put the map behind a sign-in and said plainly what plain HTTP
leaves open. This closes it, and adds a second factor that cannot be
typed into a fake page.

**The public address.** `listen.public_url` —
`https://moonlan.example.local:8443` — is where people open the map.
Changing requests are checked against it, or against the page's own
address: a map opened by IP keeps working with a password and TOTP,
and a page of another site passes neither. Keys are bound to its host
name; with an IP address, or with none, keys are off and the log says
why. Without it everything works as in v0.7.5.

**HTTPS of its own.** `listen.tls_cert` and `listen.tls_key` are
checked before uvicorn starts, and a missing file, an unreadable one or
a key that is not the certificate's is one line instead of a traceback;
a key readable by others is a warning. The log names the certificate,
its names and its end — a WARNING under thirty days or when it does not
name the public host — and `tls_cert_expiring` (warning; syslog,
Telegram) goes out two weeks before the end, looked at daily and
cleared once the file is replaced and MoonLan restarted.
`listen.http_redirect_port` answers `http://` with a redirect to the
public address.

**Behind a proxy.** `listen.trusted_proxies`: X-Forwarded-For and
X-Forwarded-Proto are believed from those addresses alone, and from
nobody when the list is empty — uvicorn's own default believed
127.0.0.1, so any process on the machine could claim any address. `*`
is refused. docs/HTTPS.md: mkcert, trusting the root on Windows
(certutil, group policy), Linux, Chrome and Firefox; nginx and Caddy;
why MoonLan behind a proxy listens on 127.0.0.1.

**Over HTTPS.** The session cookie is `__Host-moonlan_session`, with
`Secure`; one set over plain HTTP is not carried over, so everybody
signs in once more. With an https public address a password sent over
plain HTTP — signing in, a new password, binding TOTP — is refused, and
the form links to the protected address before anything is typed.
HSTS only with `listen.hsts_max_age` (0 by default), and HTTPS.md says
why it cannot be taken back. The log names the mode at startup — own
TLS, a proxy, or plain HTTP — and warns about clear text only in the
last case; the header stops saying the connection is not protected.

**Signing in with a key.** The first dependency beyond the stack:
`fido2` (≥2.2, <3), which brings `cryptography`. Without it MoonLan
runs with keys off and says why, in the log and on the form; README
and OPERATIONS say what to do when `cryptography` will not build. "Add
a key" in the account card asks for the password, then the key: ES256,
EdDSA and RS256, nothing post-quantum yet, no attestation. A key signs
in without a password, or only after it; one that asked for no PIN or
keeps nothing itself is kept as a second factor, and the page says why.
Ten keys at most; the first one of an account without recovery codes
brings them. "Sign in with a key" needs no name and no password — the
key must verify its user, and the server checks that it did — and "Use
the key" is the second step after the password. Checked: the origin,
the RP ID hash, a one-time challenge under five minutes, the signature,
whose key it is, and the signature counter: one that goes back is
refused, journaled and raises `passkey_clone_suspected` (critical); a
key that always says 0 is taken. Failures count in the delay and the
lock like wrong passwords, and the journal says how each sign-in was
made.

**An administrator's second factor** is TOTP or a key. The last one is
not removed — not from the account card, not from Users, not from the
console; `python -m moonlan.users reset-passkeys` is the way back in,
and the next sign-in binds a new factor before anything else. The
console gains `passkeys`, `remove-passkey` and `reset-passkeys`; Users
lists each account's keys, removes one and resets all. Recovery codes
work for accounts whose second factor is a key.

**Where a key cannot work** "Sign in with a key" and "Add a key" are
greyed out with the first reason that applies: not HTTPS; not the
public address, with a link to it; no public address, or an IP; no
fido2 on the server; no WebAuthn in the browser. What the browser
throws is said in words.

**diag --config** has an HTTPS section: the mode, the public address
and the host keys are bound to, the proxies, the certificate (subject,
names, end, whether it names the host, the key's permissions), HSTS,
fido2 and cryptography with their versions, and whether keys are on;
the accounts part lists keys and any administrator with neither TOTP
nor a key.

## v0.7.5 — 2026-09-25

One row of controls, and documentation from the community.

v0.7.4 made sign-in, roles and a second factor, and the header did not
survive it: thirteen things in one row, eleven of them buttons with
words on them, each added by a version of its own.

**The header.** Freeze layout, Arrange, Alarms and Journal are icons —
inline SVG in the page's own colours, no icon font and no CDN — each
with a tooltip and an aria-label in the current language; the bell
keeps its count, and a lit button says freezing or arranging is on
where a word used to. STP stays three letters. Rescan network, Users
and Reset layout go into one Actions menu (⋯) built from data like the
node menu, with Reset below its own line and its confirmation; what a
role may not do is in it greyed out with the role it needs, and it
works from the keyboard. Sign out moves to the account card the name
opens; the sign-in form has its own language switch. "Placed by hand"
moves from the status line into the Arrange tooltip. On a 1920 screen
the header is one row with some 800 pixels to spare, on a 1366 laptop
one row with over 200 — and where it does not fit, the status gives way
to the time of the scan alone, measured, before anything wraps.

**PR #2.** ItsWanheda's documentation and database work is taken over
with its authorship: CONTRIBUTING.md, SECURITY.md and the guides in
docs/ by cherry-pick, the new README structure by hand with him as
co-author, and the narrower inventory queries of the ping cycle, which
a test shows to raise exactly the alarms the whole-table query did. Not
taken: his version numbers and changelog entries, his /api/health —
which told anybody without a session about the network — the Pylint
workflow, which was not valid YAML, and the map overlay, which repeated
counters already on screen.

**The documentation, brought up to v0.7.4.** docs/API.md describes
signing in and lists every route with its role, in a table a test
checks against the code both ways; docs/CONFIGURATION.md lists every
key the loader reads, and a test fails on an undocumented one;
HEALTHCHECK, SECURITY, OPERATIONS and ARCHITECTURE know about sign-in.
The two READMEs have one structure — the Russian one translated, the
details in English documents under docs/ (features, configuration,
sign-in, operations, diagnostics, LLDP/STP/loops), each old section
with an address of its own, and a test that every relative link
resolves.

Thanks to ItsWanheda for the documentation and the database hot-path
work ([#2](https://github.com/neonight-d/MoonLan/pull/2)).

HTTPS and passkeys move to v0.7.6.

## v0.7.4 — 2026-09-24

Sign in, three roles, and a second factor.

Since v0.7.2 the node menu runs ping and traceroute on the MoonLan
machine, and anybody who opened the map could clear an alarm, pin a
node, reset the shared layout and start a scan. The map is open to the
whole local network, pupils included.

**Accounts, and the first administrator on the server.** A `users`
table and a `user` column in the journal, both added to an existing
database. Passwords are scrypt (n=2¹⁴, r=8, p=1) with the parameters
stored in the hash, at least ten characters and not the name, no
composition rules. The first administrator is made with
`python -m moonlan.users add <name> --role admin` — not with a setup
page, which would make an administrator of whoever opened the map first
after the install. The same command lists accounts, sets passwords
(asked twice, never taken from the command line), roles, disables,
enables, deletes, resets and binds TOTP and unlocks, with the service
running. The last enabled administrator cannot be deleted, disabled or
demoted — on the console and in the browser alike, checked in the same
transaction as the change. A new password, role, disabling, deleting
and resetting TOTP close every session of the account.

**Open until then.** With no enabled administrator the service answers
exactly as v0.7.3, and the header says the map is open to everyone,
with the command that ends it. The first administrator switches
sign-in on at the next request of every open page, without a restart.

**One table of rights.** `moonlan/access.py` maps every route to the
least role it needs; a route not in it is for administrators only, and
a test lists every route of the app and fails on any the table does not
name — which on its first run caught that this FastAPI keeps an
included router as one opaque route. A middleware checks every request
before the handler runs: 401 without a session, 403 with the role that
is needed. Changing requests must carry the map's own `Origin`. A
ping's result is seen by whoever started it and by administrators.
`/api/health` answers without sign-in, with the status and the version
only.

**Signing in.** JSON, not a form (no python-multipart). With TOTP on,
the password step returns a five-minute ticket, not half a session. The
session is a random token in an `HttpOnly`, `SameSite=Strict` cookie;
the database keeps its SHA-256. It ends after 12 hours without a
request and after 30 days in any case — the map refreshing itself
counts as activity, which keeps a wall monitor signed in for weeks. An
account with a temporary password can do nothing but set its own; an
administrator without a second factor can do nothing but bind one.

**Protection.** One answer, and one scrypt's worth of time, for a wrong
name and a wrong password. After five failures in a row from an
address each next attempt waits twice as long, up to a minute; ten in
a row lock the account for fifteen minutes, which `unlock` lifts
early. A name nobody has locks the same way. Failures are log lines
with the address; sign-in, sign-out and locks are journal entries.

**TOTP.** RFC 6238 defaults — HMAC-SHA1, six digits, thirty seconds,
one step either side — so the secret can live on an OATH hardware key.
A code's step is spent in the same UPDATE that checks it: a code never
works twice. Bound on the server (`moonlan.users totp` prints the
secret and the otpauth:// line, the way to bind it without the secret
crossing the network) or in the browser, where it binds only once a
code from it comes back with the password. Eight recovery codes, shown
once, stored as hashes, each good once instead of a code.

**The interface.** The sign-in form over the map; after it the request
that met a 401 goes on, so a session that ends while the page is open
costs a password, not the place on the map. What a role may not do is
greyed out with the role it needs, in the header, the node menu, the
cards and the alarms — the discipline of v0.7.2's menu. The header
names who is signed in; the name opens one's own page (password, TOTP,
recovery codes left); Users gives an administrator the console's
commands in the browser, with generated temporary passwords.

**Honest about HTTP.** Over plain HTTP the password and the session
cross the network in clear text. The header of a signed-in user says
so, calmly and for as long as it is true, and so does the log at
startup and at the moment sign-in switches on. HTTPS and passkeys are
v0.7.5.

`diag --config` shows the state of sign-in: on or off, accounts per
role, administrators without TOTP, locked accounts, HTTP. diag, which
writes nothing to the database, asks the running service with a token
the service writes at every start beside its database (mode 0600) and
reads as a viewer.

## v0.7.3 — 2026-09-24

What a person placed is kept, the rest is laid out again.

After v0.7.2 pins worked: they moved with the mouse, were the same in
every tab and survived a reload. The operator placed eleven key nodes,
opened a second tab, and the eleven were there. Nothing else was. Every
chain of unpinned switches had wandered off, the clouds of hosts stood
somewhere else, links crossed half the map, and new devices appeared
far from their switch.

The cause was a decision of v0.7.1: the position of an unpinned node
was written down once, where the physics engine happened to leave it,
and v0.7.2 made sure nothing ever overwrote it. That position went
stale the moment somebody moved what the node hangs off. After a
reload a cloud of hosts started where its switch used to be and was
dragged across the map; new nodes were placed next to anchors that
themselves stood in their old places. An absolute position of an
unpinned node was worse than none.

**Only pins are stored.** The automatic save is gone. At every start
the service removes the positions nobody pinned and says in one log
line how many went — the first start after the upgrade clears what
earlier versions wrote. Releasing a node now forgets its position,
which reverses v0.7.2 on purpose. Everything that is not pinned is
laid out on every load from the pinned nodes outwards, a level at a
time, at offsets derived from the node ids; a switch nobody pinned
above switches somebody did starts among them. The nodes go into the
layout engine in id order, and since the engine is not random, two
pages start from the same picture and head for the same one. On the
demo the start positions of all 87 nodes were identical in two tabs,
and with the layout frozen the whole map was; with the physics running
a tab in the background simply computes fewer steps.

**The groups round a pinned node are kept as offsets.** Laid out from
scratch, a group goes next to its switch but on whichever side its id
falls. So the nodes hanging directly off a pinned one — groups, a
switch without SNMP, an unpinned switch, a bridge, not hosts — are
recorded relative to it when a person pins it: as they stood when the
drag began, or at `P` and the menu. "Remember the places around it"
does the same for a node already pinned. An offset moves with its node,
is only a starting point, and holds only while the node still hangs
off the same pinned one; releasing, resetting, a device moving to
another switch and age remove it. `layout.anchor` is an additive
column.

On the demo, with the layout frozen, the groups came back exactly at
their offsets in the same page and in a second one. With the physics
running the engine decides where they settle, as it may: on that map,
the same places with an offset or without.

`diag --layout` counts pins and offsets separately.

## v0.7.2 — 2026-09-22

A pinned node moves, an open page sees, and the menu does something.

v0.7.1 went out with two known faults in the very feature it announced
as done, and a third that nobody had noticed. They come first.

**A pinned node could not be dragged.** Pinning is vis's `fixed`, and
`fixed` refuses the mouse as firmly as the physics engine: at the
start of a drag vis records each node's `fixed` and moves only those
it recorded as loose. The drag was reported, the same coordinates were
saved again, and the box stayed put — in arrange mode and out of it.
v0.7.1 said otherwise because it was checked by calling the page's
functions, which tests the handler and not the drag; that sentence is
now marked as wrong in its own entry below. vis emits `dragStart`
before it takes the record, so the pinned nodes of the selection are
loosened there — checked, not assumed — and held again at `dragEnd`.
Everything about the drag in this version was checked with the mouse.

Doing it with the mouse found two more. A press held for a quarter of
a second before moving — which is how most people press — was read by
vis as "add this node to the selection", Ctrl or not, and on a node
already selected as "take it out": dragging a switch unhurriedly
carried off whatever had been selected before, a pinned router
included, and a group fell apart just before it was dragged. A long
press is now just a press. And after any drag the next click on the
map was swallowed, by a guard waiting for "the click that ends a
drag" that vis never sends.

**The automatic save could unpin somebody else's node.** A page opened
before a node appeared took it for new — its copy of the layout was as
old as the page — and saved it with `pinned: false` over a pin set
elsewhere in the meantime. `PUT /api/layout` now takes
`"only_new": true`, and the database decides in one transaction:
`INSERT … ON CONFLICT DO NOTHING`. The answer says what the other
nodes already have, and a pinned one is applied.

**An open page did not see what other pages did.** The layout was read
once, when the page opened; the wall monitor that stays open for weeks
never learnt about a pin set on another screen. It is now read with
every refresh and applied by rule: pinned by anybody — moved there and
held; released — let go where it stands; a new position of an unpinned
node — not applied, since that is only where another page's physics
left it. A reset done elsewhere is recognised by the reset itself
(`/api/layout` now says when the last one was), not by rows going
missing, and the page starts again from what the server holds without
pushing its old picture back.

**Releasing a node erased its position**, leaving a node that no page
would save again. Release is now `pinned: false` with the coordinates
the node has. Placing and releasing are journal entries, one per
action however many nodes it touched — which is why a pin wiped out by
another page used to be visible to nobody.

Found on the way:

- The web UI files went out without a Cache-Control header, so after
  an upgrade a browser could go on running the previous app.js for
  days. They are now `no-cache`, and index.html names app.js, i18n.js
  and style.css by a hash of their content, which also covers the one
  upgrade where a copy cached before the header existed is still
  around.
- A new node's offset from its anchor came from a hash that kept the
  last character of the id almost as it was, so sw:10.0.0.21 …
  sw:10.0.0.24 started on one spot. FNV-1a with a proper finaliser now.
- The Arrange button's tooltip said a drag outside the mode "only moves
  the view", and began "Arrange mode is on" even when it was off.

**The node menu does something.** There is no sign-in yet, so anything
the menu can make the server do, anybody who opens the page can. The
line: the server runs only its own actions — ping and traceroute — and
only at addresses it found itself; the page sends a node id, never an
address, and an unknown id or an address in its place is refused. What
config.yaml adds is links, opened on the viewer's machine; commands on
the server wait for sign-in.

- Ping and Traceroute run on the MoonLan machine, from an argument list
  with no shell, under a timeout, at most `max_running` (4) at once.
  The request returns a job at once and the page follows it; the
  result panel shows loss, round trips and the raw output next to what
  the continuous monitoring knows. Each run is a line in the service
  log.
- A selection or a group is pinged at once into a table that fills as
  answers arrive, at most `max_targets` (64) nodes — more is refused
  with the ceiling in the reason, never trimmed.
- Web interface (`web_scheme`, per switch too), SSH, remote desktop as
  a downloaded `.rdp` file, copy IP and MAC with a fallback for plain
  http pages.
- `context_menu.links`: your own items, with `{ip}`, `{mac}`, `{name}`,
  `{switch}`, `{port}` filled in and URL-encoded. Schemes are
  whitelisted; `javascript:` and `data:` never, even if listed. An
  unusable item is left out with the reason in the startup log and
  `diag --config`.
- An item that cannot run is greyed out with the reason, never missing.

## v0.7.1 — 2026-09-22

Dragging a node is not a decision.

v0.7 pinned a node on every drag, and I argued for it in the spec:
"moving a box on the screen is a statement". It is a convincing
sentence about the wrong activity. People drag nodes to look — pull the
cloud of hosts aside, lift a switch out of the tangle, see what is
behind it — and turning each of those into a commitment meant the map
set like concrete without anyone ever choosing it. No tag was put on
v0.7, which was right: a version that gets in the way of using the map
is not a release, however carefully its server half was built.

Placing a node is a different act from looking at one, and it now has a
mode of its own. In **Arrange** mode a drag places a node and the right
button releases it; outside, a drag is just a drag. The mode shows on
the canvas as well as the button — a mode you can forget you are in is
a mode that edits the map by accident — and it is deliberately not
remembered between sessions. `P` does the same from the keyboard. A
pinned node stays draggable in either mode: pinning says "the physics
engine does not get to move this", not "nobody does". *(Correction,
v0.7.2: this was not true. Pinning was vis's `fixed`, which refuses the
mouse as firmly as the physics engine, so a pinned node could not be
dragged in either mode — the drag was reported and the same
coordinates were saved again. It was checked by calling the page's
functions rather than with the mouse. Fixed in v0.7.2.)* The confirmation
dialog in front of releasing a node is gone; pinning cost one gesture
and undoing it cost a dialog.

A full reset did nothing visible until the page was reloaded. vis keeps
x and y on the node it has already built, and nothing in the update
path can take them away again — `setOptions` assigns a coordinate only
when one is given. The nodes went on standing where they were, the
physics restarted from the same points, and the reset looked inert. The
node set is now rebuilt for that one case, while the thirty-second
refresh keeps updating in place so the camera survives.

A node with no saved position had nowhere in particular to be, so it
appeared wherever vis felt like putting it — the other half of the same
complaint. It now starts next to the thing it is plugged into, taken
from the edges that were just drawn, with an offset derived from its id
so the same device lands in the same place for everyone.

And there is no "save layout" button any more. A button that has to be
pressed for the picture to survive is a button somebody will forget,
and then the map they spent ten minutes arranging is gone. A node with
no saved position gets one as soon as the layout settles; a node that
already has one is never touched by it, or every open browser would
rewrite the shared picture on every refresh. The header counter changes
with it: counting nodes the saved picture did not contain made sense
while saving was a decision, and now it counts pinned nodes instead —
how much of this map is somebody's choice rather than the engine's.

Double-clicking a switch or a group node selects the devices on it,
Ctrl+click adds and removes, and dragging the selection moves it all at
once. The right button opens a menu built from data rather than markup,
acting on the whole selection: place, release, open the card, open the
ports. The next version fills that menu with diagnostic actions and the
operator's own commands, and it should not have to be rewritten to do
it.

## v0.7 — 2026-09-22

A layout that does not rearrange itself.

The map has never remembered where anything is. "Freeze layout" turns
the physics engine off and nothing more; inside one session the nodes
stay put only because vis.Network is updated rather than rebuilt. Press
F5 and the map lays itself out again, and the administrator in the next
room has it arranged differently. The export to PDF and Draw.io that
stands next in the roadmap was waiting on this: a diagram in a cabinet
is useful because it matches what somebody remembers, and a PDF with a
different picture every time does not do that job.

Positions now live in the database, not in one browser. A map of a
network is a shared object: two people looking at one network have to
see one picture, or "the switch at the bottom left" stops meaning
anything. The language and the freeze toggle are personal and stay
where they are; coordinates are not. The keys were already there and
already stable — the node ids the topology builds out of what a device
IS.

Dragging a node is a statement: the person doing it knows where that
switch stands better than a force-directed layout does. So a dragged
node is pinned where it was dropped and saved, with nothing to press.
It is marked, because the map has to answer "did MoonLan arrange this
or did I" without anyone guessing, and it can be released from its card
or with a right-click. "Save layout" records where everything is, not
only what was pinned, and does not un-place what was put by hand.

A node the saved picture does not contain is drawn with a dashed
outline and counted in the header — the same discipline as "N switches
ran out of time": a difference between what was recorded and what is
there now has to be visible, not discovered when the map is printed.

A node that vanished from the network keeps its place. A device
switched off for the night was not taken away, so nothing is forgotten
for being absent; only age forgets a position, and only for a node the
map no longer has. That housekeeping runs at the first scan after a
restart rather than at startup proper — before that scan there is no
map to compare against, and a restart would throw the whole layout
away. Saving and clearing the layout go into the journal: somebody
changed the picture everybody else is looking at.

`diag --layout` reports what is stored, what was placed by hand, what
has no saved position and what has no node.

Deliberately not in this version: manual links and manual nodes. A link
drawn by hand is indistinguishable on the map from one that was
inferred, and there is nothing to check it against — it will not go
stale, will not disappear when a cable moves, and will go on asserting
something that stopped being true years ago. That is the opposite of
the line this project has held since v0.6.4. If it is ever wanted, a
hand-drawn object has to look different, be dated and be checkable, and
that is its own piece of work.

## v0.6.15 — 2026-09-21

A reading nobody took is not an observation. Two defects, neither of
them about topology, both found while writing up earlier work.

A switch that runs out of its poll budget keeps the last table that did
arrive, so the branch behind it stays on the map. That is v0.6.12 and
it stands. What did not stand is that nothing downstream could tell the
copy from a fresh reading: `upsert_hosts` set `last_seen = now` and
`seen_count += 1` for every device behind it, so a device unplugged an
hour ago reported "last seen: just now"; a MAC present in that one
reading accumulated confirmations from repeats of itself and was
announced in the journal as a new device, with no second observation
ever happening; and `FdbStability` re-stamped every entry as fresh, so
a three-poll smoothing never expired and quietly became permanent
memory.

The same sin as v0.6.4's "no answer is not zero" and v0.6.13's "a dash
is not expired", from the other side: not an absence dressed as a
value, but a copy dressed as an observation. Such hosts are now marked
and dated. They stay on the map at their port — cables do not move
every ten minutes — but they are kept out of the inventory write and
out of the set that projects confirmations, and the smoothing countdown
runs without being refreshed while the saved table goes on drawing the
links behind it. The host card says which switch, when the reading was
taken, and that "last seen" above is the last time the device really
was found. `diag --hosts` honours the poll budget too, and says whose
MAC table is missing from its comparisons.

And the map could stop being refreshed without saying so. Three
periodic requests — the map, the ports panel, the scan progress — none
of them caught anything, so when the service went away the promise
rejected unhandled every thirty seconds and the picture simply stopped
changing, which looks exactly like a quiet network. All three now
survive it: the last good picture stays on screen, the header says in
amber that the data is no longer arriving and how old it is, recovery
clears it silently, and the console gets one line for the loss and one
for the return instead of one every thirty seconds.

## v0.6.14 — 2026-09-21

LLDP builds the tree, it does not decorate it. And one branch of the
live network turned out to need something else entirely.

Behind port 1/28 of sw1 hang three boxes: two RouterOS bridges and an
access switch. LanTopoLog draws them as a garland. MoonLan drew all three
straight onto sw1 and laid the one LLDP edge it had on top, closing a
ring that does not exist.

The order of the two passes was wrong. A MAC table says a device is
*reachable through* a port; LLDP says a device is *on the cable*. The
second is the stronger statement, and it was arriving after the weaker
one had drawn the picture — `merge_lldp_links` could refine ports and
add a missing pair, but never remove the link that pair contradicted.
`lldp_link_candidates` now runs before `infer_tree`, which takes the
pairs: a member another member reports on a port of its own that is not
its uplink is *behind* that member, leaves the contest for "nearest",
and is hung off its host afterwards.

The same rule, stated once and applied to the finished link set,
withdraws a MAC-table link that LLDP forbids — but only where the link
it prefers is present, and only where the switch in question is the far
end. Each removal is a WARNING and a journal entry: the tree is not
rearranged silently.

A ring among polled switches is now either real or an invention. Real
means the spanning tree is holding one of its ports in discarding, and
that ring is drawn as it is. A ring with no blocked port loses its
weakest link; where several are equally weak, the one "behind, not
beside" forbids; where nothing tells them apart, nothing is removed and
every link is marked, because erasing an arbitrary cable is worse than
admitting the ring cannot be explained.

Then the live network said the diagnosis was half right. LLDP in that
branch is unusable: those RouterOS bridges forward LLDP frames, so
every port of theirs carries extra talkers and yields no link — and
mutual agreement does not rescue it, since forwarding is symmetric and
sw1 and the access switch two hops apart name each other as confidently as
two devices sharing a cable. What was actually missing was direction.
`uplink_of` finds the way out of a branch by looking for switches
outside it, and this branch sees nothing outside itself, so all three
came back with an unknown uplink — which disarmed the very test that
orders a branch. Inside a branch there is a second answer, already used
to draw the far end of every link: the port a member sees its parent
on. With it, the MAC tables order this branch on their own, and the map
now draws what LanTopoLog draws.

The fallback star is still there for branches nothing can order, and it
is now dashed and dimmed, with both the edge tooltip and the link card
saying what is unknown about it. The switch card lists every line drawn
from that switch — neighbour, port, source, speed, whether STP is
blocking it.

`diag --topology` finally honours the per-host budget v0.6.12 gave the
service, runs the same passes in the same order, prints each link's
speed and both port states, and lists what the inference withdrew and
which rings are left standing.

## v0.6.13 — 2026-09-18

A dash means never measured, not quietly expired. Four absences that
looked alike, and one that pointed the wrong way.

The ports panel lost whole columns of counters and got them back a
minute later. Nothing was wrong with the switches: `current()` dropped
every rate older than three counters intervals, the port fell out of
the answer, and the panel drew "—" — the same "—" it draws for a column
the agent does not implement. Opposite diagnoses. A measurement is now
reported however old it is, with its age: shown dimmed past three
intervals, withheld past `stale_rate_hide_minutes` (30), where a rate
really has become a memory — and even then the empty cell says when the
port was last measured. Only a port never measured at all gets a bare
dash.

Half of why those cycles were being missed: the counters cycle gave up
the instant it found a host's lock taken by the scan, and a scan holds
a host for as long as its poll budget allows. Any budget of two
intervals or more therefore guaranteed a missed cycle after every scan
— the operator had set 180 against an interval of 60 and made himself
four permanently ageing switches. It now waits up to
min(counters_interval / 2, 20) seconds, and a budget at or above twice
the interval is reported at startup and in `diag --config`, per device.

`10.1.7.10` was not polled in full once in six hours: thirty scans,
thirty budget failures, while the map showed it alive from its last
complete reading. That is a third state beside "answering" and "down".
After `stale_switch_scans` (5) consecutive scans the card counts them
and dates the reading, and a `switch_stale` alarm is raised — warning,
syslog, cleared by one full poll. Never `switch_down`: sending somebody
to look for a dead device that is answering wastes the trip. Each poll
now records how long it took, and `diag --config` prints it — a budget
set by eye is a budget set wrong.

The STP panel called sw0 the root while the map drew it as an ordinary
switch. Both read the same fields off the same objects, at different
moments: `judge_network`, which is the only test that can recognise a
root reporting zeros about itself, ran after `build_topology` had
already decided the node was not operating. It now runs first.

`community: public` went back into the config by accident, every switch
went dark, and `diag --walk` said "the subtree is empty, or the agent
does not implement it". Both halves were wrong — SNMPv2c does not
answer a wrong community at all, and that silence is shaped exactly
like an unimplemented object. MoonLan now asks `sysDescr` and pings
before deciding, and names the community first when the host answers
ICMP and nothing else. All switches silent at once is reported as one
fact rather than N.

And the panel showed two spanning trees, the second one rooted at the
string "unknown" and holding three RouterOS bridges, with
`stp_fragmented` raising and clearing over it. A walk of
1.3.6.1.2.1.17.2 on an RB941 returns the protocol, the priority and the
whole port table — and none of the scalars in between, so the bridge
names no root while its uptime is six weeks and its
TimeSinceTopologyChange is zero, which the historical heuristic read as
"converged long ago". A bridge in a tree knows its root; where there is
none, the heuristic no longer gets to guess. And the absence of a root
is no longer allowed to become a grouping key: switches with no root
are listed under the table rather than counted as an island.

## v0.6.12 — 2026-09-17

One slow agent delays itself, not the whole map. Four MikroTik boxes
joined `switches:` and the map stopped updating. They were not silent:
they answered, taking 272 and 468 seconds each, and the scan waited for
the last one — then the next scan returned immediately because that one
was still running.

`return_exceptions=True` (v0.6.6) had covered a switch that raises, not
one that is slow. Every request stayed inside `snmp.timeout`; nothing
bounded their sum. `snmp.host_budget_seconds` (default 120) now does.
A switch that runs past it is left out of that scan and the rest of the
network gets its map on time.

It is **not** reported as unreachable, because it is not: it answers,
only too slowly. No `switch_down` is raised for it and none is cleared
— we stopped asking, which is a fact about MoonLan and not about the
switch. Its last complete reading stays on the map, its card dates it,
and the header says how many switches ran out of time.

A `switches:` entry may now be a mapping with `ip:` and any of
`community`, `timeout`, `retries`, `retries_on_break`,
`host_budget_seconds`, applying to that switch alone; everything else
is inherited from `snmp:`. The plain list of addresses every existing
config.yaml uses keeps working untouched. A slow box usually wants a
*shorter* timeout and one retry, not a longer one — the requests that
cost the time are the ones it will never answer. `diag --config` prints
the settings each switch is actually polled with, marking the ones it
was given of its own.

`1.0.8802.1.1.2.1.4.2.1.3` — the LLDP management-address table — came
back from both RouterOS boxes as zero rows after the full retry budget,
every cycle. The other thirteen walks on the same device got through:
the agent does not implement the table and cannot say so, where an
agent that can answers `noSuchObject` in one round trip. After
`snmp.dead_oid_strikes` walks in a row that returned no rows **and**
ended in a timeout, that OID is left alone on that host for
`snmp.dead_oid_cooldown_scans` scans and then tried again. Only that
one outcome counts: a partial answer is what `retries_on_break` is for.
Both edges are logged and the skipped walk reports "no answer" rather
than an empty table — data missing because MoonLan stopped asking must
never be mistaken for data the device denies having. `diag --skipped`
asks the running service what is on pause and for how much longer.

Both RouterOS boxes also reported "4 of 4 neighbours sit on a local
port that could not be matched to an interface". `lldpRemLocalPortNum`
is 0 on every row there, so the remote table says nothing about the
local port — but that was not what broke it. `lldpRemChassisId`
announces subtype macAddress and then carries seventeen bytes of ASCII
instead of six octets, and a string is in nobody's forwarding table, so
the FDB fallback — which knows all four of these addresses — never got
the chance to place them. A MAC spelled out is still a MAC; all four
now land on their ports. `lldpRemLocalPortNum` is additionally tried as
a bridge-port number, between the forwarding table and the bare
ifIndex.

The header counts switches off while a scan runs ("Scanning: 6 of 8"),
`/api/status` carries the same fields, and a scan that gave up waiting
for somebody says so in amber with the names in the tooltip. Ten
minutes of a map that did not move, with nothing in the interface
saying so, is what sent the operator to journalctl.

## v0.6.11 — 2026-09-17

One root is one root, and a panel header stays put. RSTP went live on
the network this project was written for, and the STP panel answered
by showing three of its own defects.

A Bridge ID is a 4-bit priority and a 12-bit system id extension, not
one number — and some agents put the priority in the low byte, so one
root read as `4096/34:0a:...` from an HPE and `16/34:0a:...` from an
Edge-Core, and the network was reported as having two trees. Bridge
IDs are now parsed per 802.1t, the shifted encoding is detected,
corrected and logged rather than silently repaired, and roots are
compared by MAC.

Four D-Links running RSTP were called "not operating" because the
only test was historical — topology changes, or a change newer than
the uptime — and a tree switched on an hour ago has neither. Two tests
now come first: a bridge that accepted somebody else's root at a cost
above zero is participating, full stop; and a switch whose neighbours
follow its own address is the root, which is the one thing a switch
cannot establish about itself. `diag --stp` and the panel say which
test decided. A switch that answers BRIDGE-MIB with nothing at all —
zero Bridge ID, no topology changes, no port out of disabled — is now
reported as exactly that, instead of as a tree that failed to
converge.

Also: a port reported blocking with no cable in it is not a blocked
link (RouterOS reports blocking on every spare socket); the panel
skeleton from v0.6.2 is now a shared class, so the STP, alarms,
journal and details panels keep their header and close button in view
while their contents scroll; and `stp_fragmented` says what it may
well be — segments whose trunk ports sit in different VLANs form
separate trees by design, and the panel lists the VLANs beside each
root.

## v0.6.10 — 2026-09-14

Devices seen through a trunk are grouped beyond it, not on it. A
device visible only through a trunk is placed on that trunk and marked
approximate — the port is right, the place behind it is unknown — and
twenty of them drawn one dot at a time make the port look like twenty
computers plugged into the switch, mixed in with its real neighbours.
They now get a container: one "Beyond the trunk · N" node past the
cable, which expands into the list of what is out there. It is
deliberately not a "switch without SNMP": that node claims a switch is
there, and here nobody knows what is. Pseudo-switches are still never
created on a trunk — many MACs on a trunk is what a trunk is for. The
group hangs off whatever stands on that cable when something does, and
never off a switch MoonLan polls: if the devices were behind it they
would be on its downlink ports. Threshold: `trunk_group_threshold`,
default 3.

## v0.6.9 — 2026-09-14

A device seen on an uplink is not behind it. The switch that reports a
MAC address on the cable it came in on is telling you where the device
is **not**, and the placement rule had been reading it the other way:
the deepest switch in the tree won every claim it could make, so an
access switch whose only live port was its own uplink collected twenty
devices belonging to the rest of the network. Direction now decides
first and depth second, the root's trunks count as pointing down
(nothing is above the root), and a device whose every sighting was on
an uplink is not placed at all — it goes to "Not on map", because
hanging it off somebody's uplink would be a statement about the one
place it cannot be. Host placement finally has tests: the rule had
been reordered three times without one, each fix breaking the case the
previous fix had made work.

## v0.6.8 — 2026-09-14

Identify the model before believing what it reports. In SNMPv2c an
agent answers a request for an object it does not implement with a
*successful* reply carrying `noSuchObject`, so a probe that accepts
"the agent replied" succeeds on every device alive — three switches
were read off a branch belonging to another vendor and then reported
as having their loop protection switched off. A branch now counts as
identified only when it answers with data, the loop-detection profiles
are keyed by the sysObjectID each model actually answers with (a
D-Link product's private branch is not under its own identifier), and
"unknown" is no longer printed as "switched off". An aggregate ifIndex
that is not in the interface table is dropped instead of drawing a
trunk nobody has, a switch MoonLan polls no longer raises
"unmanaged bridge" about itself, and an empty `sysName` stops
captioning a node with its address twice.

Also: the diagnostic dumps left the repository. `diag --anonymize`
rewrites any report through documentation ranges (RFC 5737, RFC 7042)
with a substitution table that stays consistent for the run, and
`docs/diag_example/` holds one anonymised sample of each report.

## v0.6.7 — 2026-09-11

Loop Detection, read from the vendors' private MIBs — there is no
standard one. Profiles describe a model family: which sysObjectID it
answers with, where its branch starts, the suffixes of the scalars and
the per-port columns, and which raw status means "no loop". Built in
for the D-Link DGS-1210-26 Rev.F1, DES-1210-28/ME and DES-3526; more
can be added in `config.yaml` without touching code. Polled on the
counters cycle rather than the ten-minute scan, because a loop is an
incident. Only the "no loop" value has ever been observed on this
hardware, so the rule is inverted: anything else raises
`loop_detected` (critical) with the raw value in the text, and the
first real loop documents itself. A model that reports nothing is
shown as reporting nothing — never as "no loops".

## v0.6.6 — 2026-09-11

One impossible OID stopped the counters for the whole network. A
synthetic aggregate carries a negative ifIndex, pyasn1 refuses to
build a request for it, and the exception left through
`asyncio.gather` — every column on all five switches was empty for as
long as the service ran. Fixed in four layers, and offline groups now
hang off the bridge on their port instead of beside it.

## v0.6.5 — 2026-09-10

A walk that stops answering halfway is picked back up from the last
OID that arrived, up to `snmp.retries_on_break` times: on a switch
with 36 interfaces the gigabit uplinks at the end of the table went
missing in three polls running. A partial answer is reported as a
partial answer rather than "NO ANSWER", ports a resumed walk still
missed are fetched one GET at a time from the 32-bit counter, and a
packet column of zeros beside terabytes of octets is read as unfilled.
SNMP defaults raised to `timeout: 5`, `retries: 2` — a mean timeout
does not look like a timeout further down the line, it looks like a
switch that does not implement the OID.

## v0.6.4 — 2026-09-10

Honest counters. `bytes()` on a pysnmp integer allocates a zero buffer
as long as the number, which is how `diag --walk` asked for 1.49 GB on
an octet counter and was killed. A counter column the agent never
answered reads "—", not 0.0, and raises no alarm in either direction;
each direction falls back to its 32-bit counter on its own. A quiet
device stays at the port it lives on instead of moving to the core's
trunk, the external network hangs off the provider's bridge, and our
own router's port stops looking like a way out of the network.

## v0.6.3 — 2026-09-10

Readable links and addresses in the cards, the address an operator
actually uses under a router's name, `uplink_ports` announcing itself
from the port that looks like one, and a second instance that can be
run safely beside the live service (`MOONLAN_CONFIG`, SQLite in WAL
mode).

## v0.6.2 — 2026-09-10

One device, one node: a bridge whose MAC is also in the MAC table of
its own port is drawn once, with its name and address, instead of
twice. Routers are named and drawn as diamonds, port labels are shown
only where they are labels rather than a firmware template, the ports
panel keeps its header and port column in view, and `uplink_ports`
collects what lies past a provider handover under one node.

## v0.6.1 — 2026-09-09

Fixes from the production network, starting with the crash that left
it with no map at all when several bridges shared one port. A
neighbour is treated as a bridge only when it says it is one, a busy
access port is no longer called "LLDP forwarding", LLDP neighbours are
placed by evidence rather than by whichever key matched first, 38 rows
of one MikroTik collapse into one device, and a failed scan says so in
the header instead of showing an empty map.

## v0.6.0 — 2026-09-09

LLDP: neighbours, capabilities and management addresses, links
confirmed by LLDP with a source marker on every one (`fdb` / `lldp` /
`both`), and the bridges nobody polls named on the map with an
`unmanaged_bridge_detected` alarm when one appears behind an access
port.

Honest STP status, which is what this whole branch grew out of. A
switch with spanning tree disabled still answers every `dot1dStp*`
object — priority 0, cost 0, itself as the root — and reading those at
face value turns five disabled switches into five root bridges. Root,
cost and root port are now used only for a switch that demonstrably
runs a tree; everything else reads "not operating", with the reason
kept for `diag --stp`.

Also `port_flapping`, which catches a link that bounces between two
counter polls by reading `ifLastChange` alongside `ifOperStatus`, and
`diag --walk` for exploring private MIBs.

## v0.5.8 — 2026-09-07

MAC confirmation before a new address becomes a device, frame
corruption detection (a failing cable makes a switch learn addresses a
few bits from the real one), and placement of devices visible only
through trunks.

Earlier versions are summarised in the roadmap table of the README and
in [docs/ROADMAP.md](docs/ROADMAP.md).
