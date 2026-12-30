[Русская версия → README_RU.md](README_RU.md)

[![Tests](https://github.com/neonight-d/MoonLan/actions/workflows/tests.yml/badge.svg)](https://github.com/neonight-d/MoonLan/actions/workflows/tests.yml)
[![License](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg)](https://www.python.org/)

# 🌙 MoonLan

**MoonLan** is a self-hosted Linux network-mapping and monitoring service that discovers physical LAN topology from switch data collected over SNMP and presents it in a live web interface. An open-source alternative to LanTopoLog.

> **Design principle:** show what the network actually told us, and clearly label what is inferred, stale, approximate, or unknown.

![MoonLan network map](docs/img/map.png)

---

## ✨ What it does

| Area | Capabilities |
|---|---|
| 🔭 Discovery | SNMP v2c, FDB/MAC tables, LLDP, LACP, VLAN/PVID, ARP/DNS, the maker of each device by the IEEE register |
| 🗺️ Topology | Direct-link inference, trunk awareness, STP-aware rings, unmanaged bridges |
| 📈 Monitoring | Ping, traffic rates, errors, discards, flapping, loop detection |
| 🚨 Alarms | Stateful alarms with Email, Telegram, Syslog notifications — to shared recipients and to each person's own confirmed email and Telegram |
| 🧭 Operations | Settings in the page (thresholds, intervals, alarm routing) without a restart, shared layout, pinned nodes, names and notes on nodes (CSV import by MAC), port numbers on the lines, the map exported to PDF, Draw.io and SVG, search, journal, port/STP/alarms panels |
| 🔐 Access | Sign-in with three roles, TOTP or a key (passkey) for administrators, HTTPS of its own or behind a proxy, accounts from the server's shell |
| 🧪 Diagnostics | FDB, hosts, ports, STP, loop detection, topology, arbitrary MIB walks |
| 🛡️ Safety | Per-host poll budgets, stale-data labels, command argument validation |
| 🌐 UI | English/Russian interface, demo mode, responsive dark network map |

The whole list, item by item: **[docs/FEATURES.md](docs/FEATURES.md)**.

---

## 🚀 Quick start

Linux, Python 3.11+, switches with SNMP v2c (a read-only community).

### Install

~~~bash
git clone https://github.com/neonight-d/MoonLan.git
cd MoonLan

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
~~~

`fido2` (signing in with a key) brings `cryptography`, a ready-made
wheel on common Linux machines. If pip starts building it and fails —
no Rust — upgrade pip, or use the distribution's `python3-cryptography`:
[docs/OPERATIONS.md](docs/OPERATIONS.md#installing). Without it
MoonLan runs, with keys off.

### Docker

~~~bash
docker run --rm -p 8080:8080 -e MOONLAN_DEMO=1 neonight/moonlan
~~~

The demo in one command; with your switches, docker compose and the two
volumes: **[docs/DOCKER.md](docs/DOCKER.md)**.

### Configure

~~~bash
cp config.example.yaml config.yaml
# set the switch addresses and the SNMP community
~~~

Every key, with its default: **[docs/CONFIGURATION.md](docs/CONFIGURATION.md)**.
What the map shows and how alarms rise is set in the page since
v0.8.4 — the Actions menu → Settings; a `config.yaml` that still has
those keys is moved into the database at the first start.

### Run

~~~bash
python run.py
~~~

Open `http://<server>:8080/`.

For a safe first run, a virtual network:

~~~bash
MOONLAN_DEMO=1 python run.py
~~~

Running as a systemd service, the demo, a second instance beside a
running one: **[docs/OPERATIONS.md](docs/OPERATIONS.md)**.

---

## 🔐 Users and sign-in

Until the first administrator exists, the map is open to everyone who
can reach it — as before v0.7.4 — and the header says so. The first
administrator is created on the server, not in the browser:

~~~bash
python -m moonlan.users add <name> --role admin
~~~

Sign-in switches on at once, without a restart. Three roles: a
**viewer** looks; a **user** may also ping, rescan, pin and clear
alarms; an **administrator** may also reset the layout and manage
accounts, and must have a second factor: TOTP or a key.

A hardware key or a phone's passkey signs in without a password, or
after it. It needs HTTPS and a host name — `listen.public_url`: MoonLan
serves TLS with a certificate of its own, or stands behind nginx or
Caddy. Over plain HTTP the password and the session cross the network
in clear text, and the page says so.

Roles, TOTP, keys, getting back in: **[docs/SIGN-IN.md](docs/SIGN-IN.md)**.
Certificates, the proxy, HSTS: **[docs/HTTPS.md](docs/HTTPS.md)**.

---

## 🧪 Tests

MoonLan uses Python's standard **unittest** runner:

~~~bash
python -m unittest discover -s tests -v
~~~

CI runs the suite on Python 3.11 and 3.12 for pushes to **main** and pull requests.

When fixing topology, polling, persistence, or vendor-specific behavior, add a regression test for the failure mode. The suite intentionally protects subtle rules such as stale readings, FDB validation, topology inference, layout persistence, command safety, rights, and partial SNMP failures.

---

## 🏗️ Architecture

~~~text
SNMP switches / routers
          │
          ▼
   SnmpCollector + probes
          │
          ▼
 ┌─────────────────────────┐
 │ topology inference      │
 │ LLDP / FDB / LACP       │
 │ STP / VLAN / ARP        │
 └────────────┬────────────┘
              │
              ▼
        TopologyState
          │       │
          ▼       ▼
       SQLite   FastAPI ◄── sign-in, rights table
          │       │
          └───┬───┘
              ▼
        Web interface
~~~

The collector, topology engine, persistence layer, API, and UI are intentionally separated. A slow or partially responding switch should not make the rest of the network disappear.

See **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)** for the data flow, the rights table and optimization boundaries.

---

## 🔌 REST API

| Method | Endpoint | Purpose | Role |
|---|---|---|---|
| GET | **/api/health** | Liveness: status and version, nothing else | none |
| POST | **/api/auth/login**, **/api/auth/totp** | Sign in: password, then the code | none |
| POST | **/api/auth/passkey/begin**, **/finish** | Sign in with a key | none |
| GET | **/api/status** | Scan, service, and resource state | viewer |
| GET | **/api/topology** | Current topology and live device state | viewer |
| GET | **/api/switch/{ip}/ports** | Port status, rates, errors, LLDP, LAG, loop state | viewer |
| GET | **/api/stp** | STP state and network verdict | viewer |
| GET | **/api/alarms** | Active or historical alarms | viewer |
| POST | **/api/alarms/{id}/clear** | Clear an active alarm | user |
| GET | **/api/journal** | Event history, with who did what | viewer |
| GET | **/api/search?q=...** | Device search | viewer |
| GET/PATCH/DELETE | **/api/layout** | Shared layout management | viewer / user / admin |
| GET | **/api/node-menu?id=...** | Resolve context-menu actions | viewer |
| POST | **/api/actions** | Start ping or traceroute jobs | user |
| POST | **/api/scan** | Poll the network now | user |
| … | **/api/users** | Accounts | admin |

The role applies once sign-in is on. Every route, its role and its
answers: **[docs/API.md](docs/API.md)**.

---

## 🧭 Project structure

~~~text
MoonLan/
├── run.py
├── config.example.yaml
├── requirements.txt
├── moonlan/
│   ├── snmp_collector.py   # SNMP polling and device data
│   ├── topology.py         # topology inference and map state
│   ├── counters.py         # traffic/error counters and rates
│   ├── corruption.py       # damaged copies of a real MAC on one switch
│   ├── lldp.py             # LLDP processing
│   ├── stp.py              # STP/RSTP processing
│   ├── loopdetect.py       # vendor loop-detection profiles
│   ├── alarms.py           # stateful alarm engine
│   ├── notify.py           # notifications
│   ├── db.py               # SQLite persistence
│   ├── pinger.py           # continuous ping monitoring
│   ├── probes.py           # safe on-demand ping/traceroute
│   ├── menu.py             # context-menu URL validation
│   ├── auth.py             # scrypt passwords, TOTP, recovery codes
│   ├── access.py           # the rights table: every route and its role
│   ├── signin.py           # sessions, the guard on every request, accounts API
│   ├── passkeys.py         # signing in with a key (WebAuthn, python-fido2)
│   ├── https.py            # the public address, TLS, the proxy in front
│   ├── users.py            # python -m moonlan.users
│   ├── anonymize.py        # rewriting a diag report so it can be shared
│   ├── diag.py             # diagnostics CLI
│   ├── demo.py             # the demo network
│   ├── runtime.py          # the state of the process, one object: rt
│   ├── startup.py          # what the start says, the redirect port
│   ├── housekeeping.py     # cleanups, the certificate's end, the leak watch
│   ├── derived.py          # what the API and the poller derive from rt
│   ├── journal.py          # the journal's groups
│   ├── poller.py           # the scan, ping, counters; _build_map
│   ├── mapping/            # the map, piece by piece
│   │   ├── build.py        # the steps of one pass from a scan to the map
│   │   ├── hosts.py        # hosts on the map and in the database
│   │   ├── switches.py     # switches with no reading, port names, STP
│   │   ├── bridges.py      # LLDP and the bridges
│   │   ├── router_nodes.py # a router drawn as one node
│   │   └── upkeep.py       # notes and saved positions in step with the map
│   ├── routes/             # the API, one module per subject
│   ├── lifecycle.py        # lifespan and the periodic loops
│   └── server.py           # the process put together: rt and the FastAPI app
├── tests/
├── web/                    # HTML/CSS/JS, English and Russian
└── docs/
~~~

---

## 📚 Documentation

- **What MoonLan does** — [docs/FEATURES.md](docs/FEATURES.md)
- **Configuration** — [docs/CONFIGURATION.md](docs/CONFIGURATION.md)
- **Users and sign-in** — [docs/SIGN-IN.md](docs/SIGN-IN.md)
- **HTTPS, the public address, a proxy** — [docs/HTTPS.md](docs/HTTPS.md)
- **Operations & troubleshooting** — [docs/OPERATIONS.md](docs/OPERATIONS.md)
- **Docker** — [docs/DOCKER.md](docs/DOCKER.md)
- **Diagnostics** — [docs/DIAGNOSTICS.md](docs/DIAGNOSTICS.md)
- **LLDP, STP and loop detection** — [docs/NETWORK.md](docs/NETWORK.md)
- **Health checks** — [docs/HEALTHCHECK.md](docs/HEALTHCHECK.md)
- **Architecture** — [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- **API reference** — [docs/API.md](docs/API.md)
- **Roadmap** (in Russian) — [docs/ROADMAP.md](docs/ROADMAP.md)
- **Contributing** — [CONTRIBUTING.md](CONTRIBUTING.md)
- **Security policy** — [SECURITY.md](SECURITY.md)
- **Changelog** — [CHANGELOG.md](CHANGELOG.md) ([in Russian](CHANGELOG_RU.md))

---

## 🛡️ Security

MoonLan is intended for trusted/self-hosted network environments.

- Treat SNMP v2c communities as secrets.
- Do not expose the service directly to an untrusted network.
- Create an administrator to put the map behind a sign-in; until then it is open to everyone who can reach it.
- Serve HTTPS — a certificate of MoonLan's own or a proxy in front: over plain HTTP, passwords and session cookies cross the network in clear text.
- On-demand actions accept MoonLan node IDs, not arbitrary addresses, and run without a shell.
- Configurable context-menu URLs are scheme-validated and values are URL-encoded.
- Read **[SECURITY.md](SECURITY.md)** before exposing MoonLan beyond a lab or trusted LAN.

---

## 🤝 Contributing

Small, focused changes are preferred over broad rewrites.

1. Reproduce the issue.
2. Add a regression test.
3. Preserve existing public APIs/class names unless a breaking change is intentional.
4. Run the full test suite.
5. Update documentation when behavior changes; describe the user-visible effect in the pull request.
6. Leave the version and the changelog alone — they are written when a release is cut.

See **[CONTRIBUTING.md](CONTRIBUTING.md)**.

---

## 🗺️ Roadmap

| Version | |
|---|---|
| v0.8.0 ✓ | Names and notes on the map, import by MAC, switches found by maker |
| v0.8.1 ✓ | The map on paper and in Draw.io, an offline room keeps its name, About |
| v0.8.2 ✓ | Russian without English in it, a page that stays put on a phone, the lists from the keyboard |
| v0.8.3 ✓ | Names from the network as text, ports on an upright phone, an image on Docker Hub |
| v0.8.4 ✓ | Settings in the page, alarms to one's own mail and Telegram |
| v0.8.5 ✓ | Damaged copies of a MAC stay off the map; the alarm says adapter or port |
| v0.8.6 ✓ | A phone with the sections at the bottom, aggregates named by their members, a journal filter |
| v0.8.7 ✓ | Switches stay on the map without a fresh poll, "Not on map" in two, a journal term, icons in More |
| v0.8.8 ✓ | A walk that cannot loop, where a poll's budget went, diag over HTTPS, the mobile version zooms only the map |
| v0.8.9 ✓ | A long press keeps its menu in the mobile version, alarm texts that stay true, UTF-8 logs |
| v0.8.10 ✓ | Two fingers move the map in the mobile version, a correction about UTF-8 logs |
| v0.8.11 ✓ | A router on LACP: one node with its own MACs, LLDP behind an aggregate, no false damaged copy |
| v0.8.12 ✓ | Inside: server.py taken apart, stage 1 — startup and housekeeping, no visible changes |
| v0.8.13 ✓ | Inside: server.py taken apart, stages 2 and 3 — the runtime and the routes, no visible changes |
| v0.8.14 ✓ | Inside: server.py taken apart, stages 4 and 5 — the poller, the service's life and the map in steps, no visible changes |
| v0.8.15 ✓ | LAG members folded and numbered, menus by role, alarms on the map, notifications in Russian |
| v0.8.16 ✓ | Telegram with a bold title and a mark, clearer notifications, card buttons by role, v0.8.15 fixes |
| v0.8.17 ✓ | Inside: public names across modules; days and no seconds in notifications, addresses as code in Telegram, settings by role |
| v0.8.18 ✓ | Journal filters with More, an alarm level filter, the format of times and the fonts per browser, thin scrollbars |
| v0.8.19 ✓ | The journal's row in the mobile version, the page's own drop-down lists, GNOME's fonts and a pair of one's own, names from DNS checked again daily |
| v0.8.20 ✓ | Journal filters wrap on a computer, centred drop-down items in the mobile version, steadier names from DNS (a week's hold, several PTR records) |
| v0.8.21 ✓ | SNMPv3 `authPriv` (SHA-256 + AES-128/256), LAG member labels and degradation on device/router links, separate `lag_alarm_cycles` threshold |
| v0.8.22 ✓ | Security & setup overview (`#security`), SNMPv3 `SHA-384`/`SHA-512`/opt-in `SHA-1`, auxiliary/LAG switch MAC filter on trunks, stale-host LAG fix |
| v0.9.0 ✓ | Traffic history (SQLite + API + pure SVG charts & uplink sparklines), sidebar `List \| Tree` STP hierarchy view, privacy-preserving update check |
| v0.10 | AI advisor: diagnosis and answers from the telemetry, read-only |
| v0.11 | Windows computer inventory (WMI/WinRM) |

Every version so far: [CHANGELOG.md](CHANGELOG.md).

---

## 📜 License

MIT — see **[LICENSE](LICENSE)**.

### Why MoonLan?

Network maps are useful only when they distinguish **observation from inference**. MoonLan deliberately keeps that distinction visible: a measured cable, an FDB-derived relationship, an approximate trunk placement, and a stale reading should never look like the same thing.

### Update checks & privacy

Once a day (first run 5 minutes after startup), MoonLan sends an anonymous HTTPS POST with only a random UUID4 installation ID, the MoonLan version, and deployment type (`docker` or `source`) to check for newer releases — no configuration, hostnames, MACs, or network data are ever sent. Disable it via `updates.enabled: false` in `config.yaml`, `MOONLAN_UPDATE_CHECK=0`, or `DO_NOT_TRACK=1` (always disabled in `--demo`).

## Acknowledgments

AI-Assisted Development: Built with 
[Claude Code](https://github.com/anthropics/claude-code) by [Anthropic](https://www.anthropic.com/),
[Gemini](https://gemini.google.com) and Google Antigravity by [Google](https://about.google)
