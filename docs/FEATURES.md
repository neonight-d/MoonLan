# What MoonLan does

Everything MoonLan does, as of v0.8.9 — the list the README used to carry. The README keeps the summary; each item here links to the page that explains it.

![Alarms panel](img/alarms.png)

*Alarm panel: port errors, discards and host outages with one-click access to the switch port table.*

- SNMPv2c and optional SNMPv3 (`authPriv` HMAC-SHA-256 / SHA-384 / SHA-512, or opt-in legacy SHA-1 + AES-128 / AES-256)
  polling of switches and routers: device name, ports, speeds, statuses.
  Each switch has a time budget for its whole poll
  (`snmp.host_budget_seconds`) and may carry SNMP settings of its
  own, so one slow agent delays itself rather than the whole map —
  and is marked as late rather than reported as unreachable, which
  it is not. An OID that answers nothing but timeouts is left alone
  for a while and then tried again, out loud in the log both times.
  A poll that runs out of budget says where (v0.8.8): the walk it was
  cut in, with its rows and seconds, in the log, in `diag --config`
  and in `/api/polling`, beside the slowest walks of every poll. A walk
  the agent itself sends round in circles — an OID it has already
  returned, or a long run of "no such object" — ends at once with one
  WARNING; the rest of the poll goes on. A table it only hands out of
  order is read to its end.
- Every switch of `switches:` stays on the map whatever it answers
  (v0.8.7), in one of five states, which its card says in one line:
  polled in this scan; over budget — the last full reading, dated;
  not answering — the last full reading, the node marked "not
  answering since HH:MM" and its branch muted, while `switch_down`
  goes by the answer; data from before the restart — the reading
  saved in the database, so the map is there the moment the service
  starts; and never read in full — an empty dashed node with its
  address and its name, standing on the port its management MAC is
  seen on, its card saying how many scans did not fit the budget and
  that `host_budget_seconds` is where that is changed. Its name stays
  on the map, not under "Notes without a node".
- MAC address tables (BRIDGE-MIB and Q-BRIDGE-MIB) from every switch,
  including entries on trunk bridge-ports missing from
  `dot1dBasePortIfIndex` (e.g. D-Link LACP trunks). Such a trunk is
  named by its members, `LAG 1/1+1/2`, everywhere a port name
  appears, and its row in the ports panel is the sum of its members;
  a bridge-port missing from the mapping that is not an aggregate is
  no port at all, and its rows are dropped and counted (v0.8.6).
- Accurate topology inference: a switch-to-switch link is drawn only when
  it is direct (FDB set-intersection criterion) — no false links between
  the rays of a star. A switch is recognized in neighbors' FDB by its full
  MAC set (bridge MAC, interface MACs, management-IP MAC), with a fallback
  exclusion rule for one-way visibility. Link cards show ports of both ends.
  Inside a branch the order is taken from LLDP first, where the two
  devices name each other, and from the MAC tables where they do not —
  a device reachable *through* a port is not the same statement as a
  device *on the cable*, and a garland of switches behind one port used
  to be drawn as a bunch hanging off it. A link the rule of "behind,
  not beside" forbids is withdrawn, with both ends, both ports and the
  reason in the journal. Where nothing can establish the order, the
  lines are dashed and say so: a guess must not look like a measured
  cable.
- Rings among polled switches are resolved or explained. A ring with a
  port the spanning tree holds in discarding is real and is drawn as
  it is. A ring with no blocked port is an error of inference, and its
  weakest link goes — a forwarding-table guess before a statement by
  one device before a statement by both. A ring nothing can account for
  keeps all its links, marked: erasing an arbitrary cable would be
  worse than admitting it cannot be explained.
- Two cables between the same two switches, with no LAG and the
  spanning tree holding one of them in blocking, are two lines: the
  link of the tree is the cable that carries traffic, and the other is
  drawn beside it — a curve, red and dashed while it is blocked — with
  its own ports and its own STP state. From one switch alone, one
  neighbour on two ports looks exactly like forwarded LLDP; it counts
  as a second cable only when both ends report each cable port for
  port, nobody else talks on those ports, and one of the cables is
  blocked. Every other line is a curve hung on a support node of the
  physics, and the supports keep branches and groups of devices apart.
  With the layout frozen, a dragged node takes its lines along, each
  keeping its bend.
- Link stability: FDB entries are merged over the last 3 polls, so links
  do not flicker when MAC table entries age out.
- LACP (IEEE8023-LAG-MIB): an aggregate is drawn as a single thick line
  labeled "LACP N×speed" with the member ports listed in the link card.
- VLAN (Q-BRIDGE-MIB): each host's port PVID and VLAN names are shown
  in the host card and the device list.
- Unmanaged switch detection: when many hosts are visible behind one port,
  they are grouped under a "Switch without SNMP" node
  (`unmanaged_threshold` in Settings).
- Host IP addresses from routers' ARP tables (`routers` section),
  host names via reverse DNS. An IP belongs to exactly one MAC, so a
  device replaced or re-addressed by DHCP does not linger as a second
  host record. A name from DNS is asked about again a day after its
  last check (v0.8.19), thirty names a pass, the oldest first: another
  name replaces it ("DNS name changed" in the journal, old → new), a
  record surely gone takes it off ("DNS name removed") and the hourly
  search for a name takes the device back, and an answer that says
  nothing either way — a timeout, a server that failed — keeps it and
  asks again in an hour. A note's name is not touched. Not in the demo.
  A name taken off is not taken back by that device for seven days
  (v0.8.20) — a provider's DNS that answers now and then with a
  placeholder no longer brings it back the next hour — and the hold is
  read from the journal, so a restart keeps it; any other name is
  taken at once. An address with several PTR records no longer has
  its name changed back and forth every night: before a change or a
  removal every record is asked for (dnspython), and a name that is one
  of them stays.
  Where the names come from, and a provider's DNS answering for
  private addresses, is in [OPERATIONS.md](OPERATIONS.md).
- Honest placement: a device visible only through trunks is drawn on
  the trunk it was seen through, marked approximate, and the card says
  which trunk and why. Where a trunk carries more than a handful of
  them they are collected under one "Beyond the trunk · N" node past
  the cable instead of a row of dots on it — the node claims only what
  is known, that these addresses come through this port, and never
  that a switch is there. A device seen only on *uplinks* is not drawn
  at all — a MAC on an uplink says the device is on the far side of
  that cable, not behind the switch that reported it, so it goes to
  "Not on map" instead of being hung off the one port it cannot be
  behind.
- Stable inventory: a host whose MAC left the switch tables stays on
  the map at its last known port for `host_grace_hours` (default 24),
  greyed out and marked "last seen …", instead of blinking with every
  MAC-table timeout. Devices ARP knows but no switch port shows — a
  subnet behind a router, for instance — are listed under "Not on map",
  searchable and pingable. Records nobody has seen — no switch table,
  no ARP, no ping — for longer than `host_grace_hours` are under it in
  "Not seen for a while · N" (v0.8.7): folded until opened (the browser
  remembers) or until the search finds something there, newest first,
  each with "seen DD.MM · switch port"; the card says since when and
  on which day `host_retention_days` deletes the record. ARP counts as
  being there only while the record holds an address (v0.8.8): one
  whose address went to another device or was not confirmed is in
  "Not seen for a while", its row saying "in ARP at DD.MM HH:MM · no
  longer holds an address". The second line of a row never repeats
  the first: a device without a name or an address shows its MAC
  once.
  `python -m moonlan.diag --hosts` reports how
  complete the inventory is and which subnets are missing from it.
  A device behind a switch that ran out of its poll budget keeps its
  place on the map, drawn from the last reading that did arrive and
  labelled with when that was — but nothing about it is recorded as a
  sighting: "last seen" stops moving, and a new address is never
  confirmed by repeats of one reading of it.
- The interface says when it has stopped hearing from the service: the
  last picture stays on screen and the header says how old it is,
  instead of a map that quietly never changes again.
- Sign-in with three roles — viewer, user, administrator — and TOTP as
  a required second factor for administrators; recovery codes; a lock
  after ten wrong passwords that ends by itself. Until the first
  administrator is created on the server, the map works as before,
  open to everyone, and says so in the header. The first administrator
  and getting back in are done with `python -m moonlan.users` on the
  server, with the service running. What a role may not do is left
  out of the menus (v0.8.15) — the node menu, Actions, More on a phone
  and the header's Arrange; a menu with nothing left says "No actions
  for the role …". "Hide menu items my role cannot use" in the account
  card, under "On this device" (in Settings too since v0.8.18), turns
  that off for one browser, and
  the items come back greyed with the role they need, as before. An
  item that cannot run for another reason stays, greyed with the
  reason. The buttons of the cards and panels follow the same setting
  (v0.8.16): Clear in an alarm's card, Name and note, Unpin and
  Monitor in a node's card, Delete under Notes without a node and Scan
  now in Settings are left out for a role that may not use them, and
  greyed with the role they need when the setting is off; one stopped
  for another reason (a trunk group's note) stays greyed with it.
  Plain HTTP is said to be plain HTTP: see
  [Users and sign-in](SIGN-IN.md).
- Signing in with a key — a hardware key or a phone's passkey — alone
  or after the password; an administrator's second factor is TOTP or a
  key. A key whose signature counter goes back raises a critical alarm.
  Where a key cannot work, the button says why and links to the address
  where it can.
- HTTPS: a certificate of MoonLan's own (checked before the start, its
  end watched by an alarm, an optional port that redirects `http://`),
  or a reverse proxy in front whose `X-Forwarded-*` headers are believed
  from its address alone. Over HTTPS the session cookie is `Secure`, and
  with an https public address a password is not taken over plain HTTP.
  See [HTTPS](HTTPS.md).
- What the network says is shown as text. A switch's sysName and
  sysDescr, an interface name, an LLDP neighbour's or a DNS name, a
  maker: none of it can become markup in a card — the page builds its
  cards with escaping by default, and markup goes in only where the
  code says so. Behind that, a Content-Security-Policy on every answer
  runs scripts from MoonLan only (an `onerror=` slipped in would not
  run), with `X-Content-Type-Options: nosniff` and
  `Referrer-Policy: same-origin`; vis-network is served by MoonLan
  itself, so the map also opens where there is no internet.
- Who made a device, by its MAC address and the IEEE register — MA-L,
  MA-M, MA-S and IAB, the longest prefix first, so a device from a block
  IEEE carved up is not named "IEEE Registration Authority". In the
  card, in the search ("mercusys" finds every MERCUSYS device), and in
  the new-device alarm that goes to Telegram and the mail. A random or
  hand-set address says so instead of "unknown". The register is
  fetched with `python -m moonlan.oui update`, or copied by hand to a
  machine without the internet.
- What a person pinned is kept, the rest is laid out again. Pinned
  positions live on the server, not in one browser: a map of a network
  is a shared object, and two people looking at it have to see the
  same picture. Nothing else is stored as a position — where the
  physics engine happened to leave an unpinned node goes stale as soon
  as somebody moves what it hangs off. On every load the map is laid
  out from the pinned nodes outwards: what hangs off a pinned node
  starts next to it, then the next level, each at a spot derived from
  its id, so two pages start from one picture (and with the layout
  frozen show exactly one). The groups and switches round a pinned
  node — not the hosts, which fold round their switch whatever they
  start from — are remembered as offsets from it when it is pinned, and
  start there, on the side a person left them, even after the node has
  been moved. A page that has been open for a week follows what other
  pages pin, unpin or reset at its next refresh.
- Pinning a node is a separate act from looking at one. Outside
  **Arrange** mode a dragged node goes back to the layout engine; in
  it, a drag pins a node at the new spot, and the right button unpins
  it. `P` does the same from the keyboard. A pinned node
  can be dragged in either mode and keeps its pin at the new spot —
  pinning says "the physics engine does not get to move this", not
  "nobody does" — and the header counts how much of the map is
  somebody's decision rather than the engine's. Pinning and unpinning
  are entries in the journal, one per action. "Remember the places
  around it" in the menu of a pinned node records how the groups round
  it stand now, without moving the node.
- Double-click a switch (or any group node) to select the devices on
  it, Ctrl+click to add and remove, drag the selection to move it all
  at once.
- A right-click menu on every node, acting on the whole selection —
  on a phone, a long press (v0.8.9).
  Ping and Traceroute run from the MoonLan machine, against the address
  MoonLan itself knows for that node, and the result opens in a panel
  beside what the continuous monitoring says; a selection or a group
  is pinged at once, into a table that fills as the answers come in.
  The web interface, SSH, remote desktop (a `.rdp` file), copy IP and
  MAC, and links of your own from `config.yaml`. An item that cannot
  run is greyed out with the reason — "IP unknown", "no traceroute on
  the server" — rather than missing. See
  [The node menu](CONFIGURATION.md#the-node-menu).
- A node that vanished from the network keeps its place — a device
  switched off for the night was not taken away — and a position is
  forgotten only when it is both older than `layout_keep_days` and has
  no node on the map. "Reset layout" asks once and then lays the map
  out afresh, without a reload. `python -m moonlan.diag --layout`
  reports all of it.
- A readable map at any size: offline devices sharing a port hang off
  one "Offline · N" node instead of surrounding every switch with a
  cloud of grey dots (`offline_group_threshold`); the devices stay
  visible behind the group node, and its card lists them with when
  each was last seen. The caption of the selected node gets a rounded
  backdrop so it stays readable over edges and neighbours, and the
  force layout can be stopped with the "Freeze layout" button when the
  map is where you want it.
- Port numbers on the lines: a green tag at the end of a line with the
  number of the port it leaves from, at the node the port belongs to.
  Three modes, from the button next to Freeze and Arrange, kept in the
  browser: **off**; **for the selection** (the default) — a selected
  switch gets the tags of its own ends only, never the far end of its
  lines, which is somebody else's port; a selected device, group or
  bridge gets the tag at the switch end of its line, the port it is
  plugged into; a selected line gets both ends; selecting from the list
  or the search works the same as a click on the map; and
  **everywhere** — every line, until the map is zoomed out below half
  size, where tags would be a green rash. A long port name is shortened
  to the number it ends with ("GigabitEthernet1/0/3" → "1/0/3"), a LACP
  aggregate shows the members of its side ("3,4", or "25+3" for more
  than two), a LAG trunk without members "LAG", an unknown port "?".
  A tag on a red line — a loop, a blocked port — is red, and the tags
  keep their size whatever the zoom. A tag never lies on its own node:
  it starts just past it and walks along its line until it is clear of
  the tags placed before it, so a fan of lines becomes a staircase; on
  a link between switches it stays on its half of the line, where the
  speed is. Where there is no room, "everywhere" leaves it out and the
  selection gets it anyway. **Numbers only**, a tick in the same menu:
  on a switch whose physical ports all share one beginning before their
  number ("Slot0/", "ether", "GigabitEthernet1/0/"), the tags show the
  number alone; a stack or a switch with two kinds of ports keeps the
  names, where a bare number would name two ports.
- Short cards: an explanation on a card is one line that says what is
  unusual or unknown — "The loop-detection state of this model is
  unknown", "This node is pinned" — and why, and what to do about it,
  is the line's tooltip and, behind ⓘ, a paragraph that opens in the
  card (a phone has no hover).
- Names and notes on nodes: a switch, a device, an LLDP bridge, a
  switch without SNMP or an external network can be given a **name** — one line of up to 40 characters, the first
  line of its caption on the map, in bold above what MoonLan calls it
  ("Room 214", and "switch without SNMP" small under it) — and a
  **note**, free text in its card, with who changed it and when.
  "Name and note…" in the card and in the node menu opens an editor in
  the card; for a switch without SNMP it offers the names of its
  devices, LLDP first, to pick from. An offline group carries the name
  of the switch without SNMP on its port while that switch is not on
  the map — the room whose computers are off at night — and a name
  written through it is the switch's; a group on a port nobody named
  has none. A group behind a trunk has none either: it is a guess at a
  place, and a name there would name a guess (one written in v0.8.0 is
  under "Notes without a node", marked). A note stays when its
  node goes — a cable moved to another port — and after three scans in
  a row without it is listed under "Notes without a node", with the
  node in words and since when, to be deleted or moved to a node of
  the map; a node that comes back takes its note back. MoonLan never
  deletes a note by itself. Names and notes can be imported from a CSV
  by MAC — Excel's `;` and cp1251 included — with a preview first, a
  note written by hand never overwritten, and exported in the same
  format ([OPERATIONS.md](OPERATIONS.md#names-and-notes-from-a-file)).
  The topology itself is never edited by hand: it is built only from
  what the switches report over SNMP and LLDP.
- The map exported: "Export the map…" in Actions, for every role,
  takes what is on the screen — the same nodes, lines and layout — as
  "Infrastructure" (switches, switches without SNMP, bridges, external
  networks, groups, with the number of devices under a switch) or
  "Everything", with the port numbers as the map words them or
  without. On paper nodes and lines are drawn by what they mean, not by
  their colour on the dark map — measured by LLDP or by the MAC tables,
  a guess, a ring nothing explains, STP blocking, a loop, LACP, a trunk
  — and a legend of only what the drawing has says which is which.
  **PDF** through the browser's own printing ("Save as PDF": vector,
  fonts embedded, Cyrillic included): A4, A3 or A2, landscape or
  portrait, a title, the times of the last scan and of the export, who
  and which version, and on the following pages "Names and notes" —
  every named node with what it is and where, the sheet for the
  cabinet door. **Draw.io**: an uncompressed `.drawio` for diagrams.net
  and draw.io desktop, each node with its MoonLan id, IP, MAC and note
  as data ("Edit Data", search), the port numbers as labels of their
  line that go with it when a node is moved. **SVG**: the same drawing
  with its legend. The choices are kept in the browser; nothing is
  written to the journal.
- Continuous ping monitoring of all hosts and switches: green/grey status
  indicator, time of the last reply. Pings follow IP ownership: a host
  whose MAC left every switch table and whose address ARP no longer
  confirms releases that address (`ip_confirm_hours`) instead of
  borrowing the liveness of whatever device holds it now.
- Only real addresses reach the map: MAC-table rows whose OID suffix
  does not match the table, along with multicast, broadcast and
  all-zero addresses, are rejected and counted per switch instead of
  becoming phantom devices. Randomized (locally administered) MACs are
  marked as such — that is what leaves a trail of one-off devices.
  `python -m moonlan.diag --fdb <switch>` shows the verdict on every
  row, `--host <ip|mac>` explains one device in a sentence.
- A new MAC waits before it becomes a device: it has to appear in
  `new_host_confirm_scans` polls (default 2), or be vouched for by ARP
  with an IP, which is what happens to every real newcomer. Addresses
  a failing cable invents live for a poll or two and now never reach
  the map, the device counter or the journal.
- Frame corruption is named: an address the database has not accepted
  and that has no IP, a few bits away from one it had accepted on the
  same switch (any port of it, this poll or within the grace window),
  is a damaged copy of it, not a device — however many polls it is
  seen in (v0.8.5; before, a copy seen twice was confirmed). Such
  addresses are held off the map and out of the per-port counts,
  listed on the port with a ⚠ mark, and once enough of them pile up
  the port raises `port_frame_corruption` — critical when the port's
  error counters agree. An IP still confirms an address, however alike.
  See [Frame corruption](DIAGNOSTICS.md#frame-corruption-how-to-read-the-alarm).
- The ⚠ mark and the alarm say which fault is likelier: copies of one
  address — that device's network adapter (with its maker, when the
  IEEE register knows it); of several — the cable, the patch cord, the
  port or an unmanaged switch behind it. The alarm in the page adds the
  port's inbound errors over one scan interval. See
  [MAC copies and errors on a port](NETWORK.md#mac-copies-and-errors-on-a-port).
- Copies an older version confirmed are found by their record: never an
  IP, an ARP entry, a ping reply or a name, at most ten sightings, not
  watched, no label or note, near an address with an IP on the same
  switch — and at least `corruption_macs_threshold` of them around that
  one address, which two real machines of one batch never make. They
  leave the map, the offline groups and the list beside the map at the
  first start or scan, with one journal entry for the batch ("Damaged
  MAC copies removed · …: 104 addresses on … 1/5"), and the daily
  cleanup deletes them. With `filter_suspect_macs` off nothing of this
  happens: that is the choice to draw the damage.
- Devices behind switches MoonLan does not poll stay on the map: a MAC
  visible only on trunk ports is drawn on the trunk with the best claim
  to it, marked "approximate" with a dashed edge, instead of
  disappearing into "Not on map" (`place_trunk_only_hosts`).
- LLDP (LLDP-MIB): every switch's neighbours — chassis id, port, name,
  model, management address and capabilities. Where two polled switches
  announce each other, the link and both its ports come from LLDP and
  the link card says so; every link carries a source (`lldp`, `fdb` or
  `both`), because "the two devices told us" and "we worked it out from
  the MAC tables" are not the same claim. See [LLDP](NETWORK.md#lldp).
- Switches nobody polls, by name: an LLDP neighbour with the `bridge`
  capability behind one of your ports becomes a named node with its
  model and every management address it announced, clickable. Where it
  is the only device behind that port it replaces the anonymous
  "switch without SNMP" and inherits its devices; where several answer
  on one port an unmanaged box is on the cable, so that node stays and
  the bridges are drawn behind it. A neighbour that announces no
  capabilities is not treated as a bridge at all. A new
  `unmanaged_bridge_detected` alarm fires when one turns up behind a
  port that is not a trunk; `known_bridges` suppresses it for the ones
  that belong there, and `uplink_ports` marks the ports that leave the
  network — a provider handover — so what is behind them is collected
  under one "External network" node and raises nothing. A device
  MoonLan polls itself — anything in `switches:` or `routers:`, by any
  of its addresses or MACs — never raises it either: a switch that
  answers every scan is not "a switch nobody polls". A port that
  looks like a way out — a public address behind it, or a neighbour
  managed from a subnet nothing else shows — says so in its card and
  in `diag --topology`, so the setting is discoverable rather than
  something to be found in the example config.
- One device, one node: a bridge whose MAC is also in the MAC table of
  its own port (they usually are) is drawn once, with its IP, its name
  and its ping state, instead of once as a named bridge and once as a
  bare MAC beside itself.
- A router with several MACs, one node (v0.8.11). A router of
  `routers:` has many: a bond and its members, a VLAN interface on
  each, the port it was plugged into last month. MoonLan reads them
  from the router itself (`ifPhysAddress`, `ifName`, `ipAddrTable`, see
  [routers](CONFIGURATION.md#routers)) and draws the router once: as
  the MAC of the interface its `routers:` address is on, where the
  switches see it, or else as another of its MACs the switches see.
  Its other MACs on that port, on another port or only in the
  database are drawn as that node, not as hosts of their own — no grey
  dot left on the port it was moved from — and their records stay.
  The node carries the address from `routers:` under its name, the
  LLDP data of the router on its port even when LLDP names it by
  another of its MACs, and in its card "Router interfaces": each MAC
  by the name of the interface it belongs to (`bond1 · 02:ee:… (on the
  map)`, `ether5 · …`, `ether2 · …`), with the MACs no switch table
  ever had in one line under them. A router's own MAC is never taken
  for a damaged copy and never raises `new_mac`. A name, a note or a
  pin left on one of its MACs moves to the node once, when the node
  has none of its own, and the journal says MoonLan moved it. LLDP
  behind an aggregate is matched on the aggregate: a neighbour heard
  on one member of a LAG is on the same port as the devices behind
  the LAG.
- Honest spanning-tree status: a switch with STP disabled still answers
  every `dot1dStp*` object — priority 0, cost 0, itself as the root —
  and MoonLan refuses to draw a root out of that. The "STP" panel gives
  the network verdict first (not running / fragmented into N roots /
  one tree with root X), then the raw per-switch numbers; blocking
  ports are dashed red edges labelled BLOCKING and the root bridge is
  outlined. Alarms `stp_root_changed`, `stp_topology_change` and
  `stp_fragmented` fire only for switches whose tree actually operates.
  See [STP status](NETWORK.md#stp-status).
- Loop detection from the vendors' private MIBs: profiles keyed by
  the `sysObjectID` each model actually answers with (built in for the
  D-Link DGS-1210-26 Rev.F1, DES-1210-28/ME and DES-3526; more can be
  added in `loop_detection.profiles`), polled on the counters cycle
  rather than on the ten-minute scan. A branch counts as identified
  only when it answers with data — in SNMPv2c a missing object comes
  back inside a *successful* reply, so "the agent answered" identifies
  nothing. `loop_detected` is critical and carries the
  raw status value the agent returned; `loop_detection_disabled` notes
  a switch that stopped watching. A model that reports nothing is shown
  as reporting nothing — never as "no loops". See [Loop
  Detection](NETWORK.md#loop-detection).
- Port flapping: `ifLastChange` is read alongside `ifOperStatus`, so a
  link that bounces several times between two counter polls is counted
  rather than missed. `port_flapping` fires at
  `thresholds.flaps_per_window` transitions inside
  `thresholds.flap_window_minutes`, and the ports panel marks the port
  with the count and the time of the last transition.
- Port traffic and error monitoring: a light counters poll (ifHC* octets
  with a per-direction 32-bit fallback, errors, discards) turns deltas
  into Mbit/s and errors/min per port. A counter the switch did not
  answer for reads "—", never 0.0, and raises no alarm either way. A
  walk that stops partway through a table is resumed from where it
  stopped, and the ports it still missed are fetched one at a time. A
  switch whose poll fails costs only its own data: the others are
  collected and shown regardless. A measured rate is never thrown away
  for being old: it is shown dimmed with its age, and only past
  `stale_rate_hide_minutes` does the cell empty — "—" means the port
  has never been measured, which is a different fact and a different
  investigation. The "Ports" panel of a switch shows live rates;
  map edges show the current trunk load ("2×1 Gbit/s · ↓34 ↑12 Mbit/s",
  summed over LAG members). Counter resets after a switch reboot are
  detected and do not produce rate spikes.
- Stateful alarms: host_down (3 missed pings, only for hosts marked
  "Monitor" — the journal still records everything), switch_down
  (2 failed SNMP polls, critical), switch_stale (a switch that answers
  but has not finished a full poll for several scans — its data has
  stopped being refreshed, which is neither up nor down), port_errors,
  port_discards and
  port_util (threshold plus hysteresis), port_hosts_down (critical:
  several devices of one port went silent at once — one alarm instead
  of a burst), lag_degraded (a LAG member went down), new_mac. The
  "Alarms" panel lists active and recently cleared alarms; the header
  badge shows the active count. Three buttons at the top of the panel
  (v0.8.18) — All, Warning and up, Critical — set how serious an alarm
  must be to be shown, on both lists, the bell and the phone's tab,
  kept in the browser; what they hide is counted under each list,
  "Hidden by the filter: N · Show all", and a list they empty says so.
  The map's frames and the notifications do not change. Every
  raise/clear is also written to the journal. "Show on map" in an alarm's card (v0.8.15) brings the
  map to what it is about and selects it, with a short pulse: a device
  (or the node it is drawn as), a switch, everything drawn on a port
  and the switch, an aggregate's link and both its ends, a bridge. A
  device off the map opens its card; an alarm that is no place on the
  map (stp_fragmented, the certificate, a key) has no button. On a
  computer the alarms panel stays open and the map is fitted beside
  it; a phone shows the map's tab first.
- An alarm's text is true for as long as the alarm stands (v0.8.9;
  switch_stale since v0.8.8). Where a number would grow or a count of
  days shrink, the text says a moment instead: host_down "has not
  answered ping since <its last answer>", switch_down "has not
  answered SNMP since <the first missed poll>", port_util, port_errors
  and port_discards the value "at <time> (threshold T)",
  stp_topology_change "at <time>: N changes in one scan",
  tls_cert_expiring "expires on <date>" — written once and never
  rewritten. Where the facts themselves change while it stands, the
  text follows them in place: port_hosts_down ("… went silent at once
  at <time>; still silent: K of N: …"), lag_degraded (1 of 2 members,
  then 0 of 2), port_flapping, unmanaged_bridge_detected (the bridge
  moved), stp_root_changed ("now follows R2 (was P)"), stp_fragmented,
  loop_detection_disabled, loop_detected. Bringing a text up to date
  sends nothing and writes nothing in the journal, which keeps the
  raise as it was; it is not a raise for flap damping either. The
  words switch_stale clears with say what happened: a full poll, a
  switch that stopped answering (switch_down takes it over), or one no
  longer in `switches:`.
- Errors and discards are told apart: damaged frames (a cable, duplex
  or transceiver fault) raise port_errors — a warning, and only when
  they are also a meaningful share of the port's frames — while
  discards, which are usually normal filtering, raise the quiet
  port_discards (info, syslog only). The "Ports" panel colours both
  columns against their thresholds and explains them in tooltips;
  `python -m moonlan.diag --port <switch> --watch N` shows the raw
  counters and the very rates the alarm engine works with.
- Honest LAG capacity and device/router LAG visibility (v0.8.21): on
  inter-switch links the edge label counts only active members — a
  degraded 2×1 Gbit/s aggregate shows "LACP 1×1 Gbit/s (1/2 members)" —
  and the link card lists each member with its state. For hosts, routers,
  bridges, external handovers and groups attached to an aggregate port,
  the line tag shows its member port numbers (e.g. `15,16`) with any
  down member struck through; when degraded (`up < total`), the line turns
  amber dashed with a `"1 of 2"` caption, `lag_degraded` rises after
  `thresholds.lag_alarm_cycles` (default `1` counter cycle, configurable
  in Settings separately from `port_alarm_cycles`), and "Show on map"
  highlights the router/device LAG edge and both endpoints. When a link
  member recovers between full scans, the counters cycle refreshes its
  `ifHighSpeed` (with 32-bit `ifSpeed` fallback and dead-OID awareness)
  together with `oper_status` so active capacity returns to full speed
  immediately; `/api/topology` derives live `lag` status from a single
  shared helper for both inter-switch links and attached device/group
  nodes, keeping full member lists on both sides of a degraded aggregate.
- An aggregate's members folded under it in the ports panel (v0.8.15):
  the aggregate's row says how many members are up ("2 of 2 members
  up"), warns of one that is down, shows a member's loop, and unfolds
  to the members right under it, indented, in its own order. What was
  unfolded stays unfolded while the rates redraw; a member found from
  the search unfolds its aggregate once.
- The switch's own number of a LAG group (v0.8.15), where its private
  MIB says it — D-Link DGS-1210 F1 for now: "LAG 1 · Gi0/1+Gi0/2" in
  the ports panel, the link card, the alarm card and `diag`, and since
  v0.8.16 in the "Port" line of the card of a device, a switch without
  SNMP, a group or a bridge on that aggregate. Elsewhere an aggregate is
  named by its members, as before. How the number is
  read and how to add another model: [NETWORK.md](NETWORK.md#lag-group-numbers).
- Notifications: email (SMTP), Telegram (Bot API) and Syslog (UDP) with
  per-alarm-type routing (`alarm_notify`) and an anti-spam cooldown.
  `python -m moonlan.notify --test` checks every enabled channel. One
  message per address: nobody sees who else gets it, and one refused
  address does not stop the rest.
- Notifications people can read (v0.8.15), in English or Russian
  (`notifications.language` in Settings; a personal subscription can
  choose its own). Telegram and a mail say it in three lines: the head
  word and the title of the alarm type, what it is about by the names
  people know it by — a note's name, else the switch's sysName or the
  device's DNS name, the port with the name of what is drawn on it or
  its description, the aggregate with its number — and the text, with
  how long the alarm lasted when it clears ("cleared after 1 min 12
  s"). A mail's subject is the first line with the short names; syslog
  keeps one line, with the alarm type's code for filters. Telegram
  stays within its 4096 characters by cutting names. The alarms table,
  the journal and the log keep the English words with addresses, as
  before.
- Since v0.8.16 the text does not name again what the second line says,
  times are said as people say them — "at 08:55" today, "on 1 Dec at
  08:55" this year, with the year another year — a loop's clear says
  how long it lasted once, and a new device is written by its address
  when the inventory has one.
- Since v0.8.17 a notification never writes the seconds of a moment
  ("at 13:11" for a loop and a flapping port too), and a duration of a
  day or more is days and hours: "cleared after 75 d 14 h" in place of
  "1814 h 1 min". The alarms panel writes "75d 14h" too.
- Telegram with a mark and a bold title (v0.8.16): the first line is
  🔴 critical, 🟠 warning, 🔵 info, ✅ a clear or 🔁 flapping, and the
  head in bold. A channel's check looks the same. Should Telegram
  refuse the markup, the message goes again as plain text. A mail and
  syslog stay plain text. Since v0.8.17 the IPv4 and MAC addresses after
  the title are code: monospaced, not a link Telegram would open as
  `http://10.1.6.5`, copied with a tap. An OID, a version, a time or a
  port is left alone; so is the plain-text retry.
- Settings in the page (v0.8.4): the Actions menu → Settings. The map
  and the inventory (grouping thresholds, how long devices stay,
  retention), the polling intervals, every alarm threshold, damping,
  the alarm → channel table and the shared recipients — each with its
  ⓘ, its unit, its default, when a change applies and who changed it
  last, saved a section at a time, checked by the server, applied
  without a restart (a sleeping scan is woken by a new interval) and
  written in the journal ("Offline group threshold: 2 → 3"). Every role
  sees them; an administrator changes them; the others see them
  read-only with the reason. Since v0.8.17 "Hide menu items my role
  cannot use" hides them from the others too: a viewer or a user sees
  "My notifications" and a line saying the rest is hidden, and the
  setting off brings them back read-only. Kept in the database: the values a
  `config.yaml` from before v0.8.4 has are moved there at the first
  start, and the log and `diag --config` list the keys to remove. See
  [CONFIGURATION.md](CONFIGURATION.md#in-settings-since-v084).
- One's own notifications (v0.8.4): every account adds its own email —
  confirmed with a six-digit code — and its own Telegram — connected
  with a link to the bot, or its QR code from a phone, and Start; the
  page says "connected" by itself. Nothing but the confirmation goes to
  an address until it is confirmed. Which alarms: as the shared table,
  following it, or one's own choice. An administrator sees ✉ / ✈ in
  Users and can turn somebody's off. See
  [OPERATIONS.md](OPERATIONS.md#personal-notifications).
- Alarm hygiene: flap damping (an oscillating subject is muted after
  3 raises in 2 hours with a single FLAPPING notice and a FLAP mark in
  the panel), manual clear buttons, and a stale-alarm janitor that
  auto-clears alarms whose subject disappeared from the network data.
- A failed poll says so: if the topology build raises, the previous map
  stays on screen and the header turns red with "Last scan failed" and
  the error text, instead of the empty "no data yet" that a service
  which has only just started shows.
- Event journal: new MAC addresses, hosts going down and coming back,
  alarm raises/clears, the map, accounts and settings. Data is stored in
  SQLite and survives restarts. A row of filters under its title — All,
  Alarms, Devices, Ping, Addresses, Map, Users, Settings, one at a time,
  kept in the browser — and "Show more" at the bottom, page after page,
  back past any number of events (v0.8.6). Addresses released when ARP
  stopped confirming them have a filter of their own (v0.8.7). On a
  computer all eight are buttons in that order and the row wraps
  (v0.8.20): a button that does not fit goes on to the next line whole,
  with any font — no sideways scroll, and no "More ▾" menu, which
  v0.8.18 had and which itself went to a second line with a wider font.
  On a phone (720 px and narrower, v0.8.19) the row
  has all eight again, scrolled sideways by a finger with no bar seen,
  a soft fade at an edge with more filters beyond it and the chosen one
  brought into sight; turning the phone or resizing the window across
  720 px draws the row again, the choice kept. The
  journal is kept for `journal_keep_days` (365) and pings, nine events
  in ten, for `journal_ping_keep_days` (30): the daily cleanup deletes
  the rest in batches.
- Two-panel web UI: device list with search on the left, interactive
  auto-refreshing network map on the right. The search finds a switch
  by its name, address, bridge MAC, maker, model and sysDescr, a device
  by its name, address, MAC and maker, and both by their name and note;
  with a query, each list counts what is left of how many ("Switches 2
  of 9"). Named nodes that have no list of their own — switches without
  SNMP, bridges, external networks, offline groups — are in a "Named" list
  above the switches. English and Russian
  interface languages, all of it: what the server reports — the reason
  a switch is said to run a spanning tree or not, a withdrawn link in
  the journal — comes as a code and its numbers and is worded by the
  page; what a switch, a ping or the system said stays as it was said.
  A change of language redraws every open panel and dialog. The page
  itself never scrolls on a phone — a long card, a menu or the list
  scrolls inside itself. Signed in on a computer, RU / EN is in the
  account card, under "On this device", not in the header (v0.8.15);
  without sign-in it stays in the header, and a phone keeps it in More.
- On this device (v0.8.18): the settings of one browser, in the account
  card and as a section of Settings after "My notifications" — every
  role, sign-in on or off. The language (on a computer), the format of
  dates and times, the fonts and, while sign-in is on, "Hide menu items
  my role cannot use"; a change in one place shows in the other at once.
  - The format of dates and times: as the page's language has it (the
    default), 24-hour "03.12.2026 11:50:49", ISO 8601 "2026-12-03
    11:50:49", 12-hour "12/3/2026 11:50:49 AM", or relative, "5 min ago"
    for a moment of the journal, an alarm, a card and the header — with
    the exact time in its tooltip, said again every 30 seconds in place,
    and as the language has it from a week back. Every date and time of
    the page follows it at once; a duration, the notifications and the
    exported sheet (absolute) do not.
  - The fonts, served by MoonLan with no internet: Inter + DejaVu Sans
    Mono (the default), Inter + JetBrains Mono, Noto Sans + Noto Sans
    Mono, GNOME's Adwaita Sans + Adwaita Mono (GNOME 48+) and Cantarell
    + DejaVu Sans Mono (GNOME before 48, v0.8.19), the system's, or
    "Custom…" — a text font and a monospaced one of one's own, from
    two more lists under the set, each name written in its own font —
    with a sample line under them. The map's labels take them too: an
    IP address on the map is no longer written with serifs in Chrome and
    Firefox. Where each font comes from is `web/vendor/fonts/SOURCES.md`;
    About lists them.
  - The drop-down lists (v0.8.19), here and everywhere on the page —
    both roles of Users, the export window's paper and orientation —
    are the page's own, dark like its menus, the chosen item ticked:
    the mouse, a finger (an item is 44 px high on a phone) and the
    keyboard (Enter, Space or Alt+↓ open one; the arrows, Home, End and
    letters typed move; Enter picks, Esc closes, Tab picks and goes on).
    A list opens upwards where there is no room below. The time
    format's button has the name, each item an example, and "Now: …"
    under it the time in the chosen format.
- Scrollbars (v0.8.18): in Chrome, Edge, Opera and Safari thin and
  without arrows on every panel, list and menu; Firefox keeps its own
  thin floating ones. The browser's own controls — drop-down lists,
  check boxes, Firefox's scrollbars — are drawn dark (`color-scheme:
  dark`). The chosen fonts are on the page from its first paint: a set
  or a custom pair other than the default is never drawn in Inter
  first.
- A phone (720 px and narrower, v0.8.6): the header is one row, the
  name and a status button — the time of the scan, with a mark and how
  many switches ran out of time when some did; a tap shows the whole
  sentence and what is behind it, which a computer has in the tooltip.
  The sections are a bar at the bottom, under the thumb: **Map**;
  **Search**, the lists and the search on the whole screen, where a row
  goes back to the map with the node chosen and its card open;
  **Alarms**, with the bell's count on it; **Journal**, with its
  filters; and **More** — the account and RU / EN, the STP tree,
  Arrange as a switch, the items of Actions with their groups (one
  list feeds both: an item added to Actions is in More too), Sign out,
  each row with its icon (v0.8.7). Two fingers zoom the map and only
  the map (v0.8.8): a pinch or a double tap anywhere else leaves the
  page as it is, so the header, the tabs and the card stay on the
  screen. In place of the page zoom, **Text size** in More — 100, 115
  or 130 % of the page's text, kept in the browser; the map has its
  own zoom, and the system's font size still applies. A computer and
  a tablet wider than 720 px zoom as before. A finger held still on a
  node for half a second opens its menu at the finger (v0.8.9), on
  Android and on an iPhone alike, and it stays when the finger comes
  up — the card does not open over it. A finger that moves on after
  the menu opened is a drag: the menu closes and, in Arrange, the node
  goes where it is dragged; a long press on a pinned node in Arrange
  releases it, as the right button does. A short tap opens the card,
  as before. Two fingers on the map zoom it and move it at once, as in
  a maps app (v0.8.10): the place under the fingers stays under them
  while they spread, close in or slide, and two fingers on a node move
  the map, not the node — in Arrange too; a node is dragged with one
  finger. A second finger ends a long press: a slow pinch over a node
  opens no menu, and when the fingers come up there is no click, so no
  card opens or closes either.
  What a role may not do is grey with the reason, as everywhere. The
  map's tools stand at the bottom right: freeze, port numbers (their
  menu opens above the button) and "fit the map to the screen".
  Arranging, once on, is a bar on the map with "Turn off" in it. A
  node's or a link's card is a sheet over the lower half of the map,
  the map above it still seen and touched; every other panel fills the
  room between the header and the bar, and × goes back to where it was
  opened from — More, the alarms, the card, the map. Android's Back
  does the same, one step at a time, and so does Esc; Map closes
  everything; a reload opens the map. Wider than 720 px nothing of it
  shows: the computer's header, panels and Actions are as they were.
- The lists from the keyboard: the map is a canvas, and the lists on
  the left are the keyboard's way onto it. Each row is a button; Tab
  from the search goes to the first row found, ↑ and ↓ to the next
  visible row, Home and End to the first and the last, and Enter opens
  the node as a click does — the map goes to it and its card opens —
  with the focus left on the row for the next one. Tab goes on to the
  next list. Every close button and the search have names a screen
  reader can say.
- Security & setup overview (v0.8.22), in Actions / mobile More for
  administrators (and open when sign-in is off, zero-leak): reuses the
  same Layer-0 checks (`moonlan/security_audit.py`) as startup logs and
  `diag --config` to show `ok` / `warning` / `critical` status with
  remediation hints across access, HTTPS & passkeys, SNMP (mixed
  SNMPv3 + v2c reports `ok`, legacy `SHA-1` warns), and setup. Fetches
  `GET /api/security` strictly on demand (no background polling) and
  never leaks communities, keys, usernames, logins, paths, or raw
  errors.
- Port, LAG, and router traffic history (v0.9.0): raw cycle samples
  plus 5-minute and 1-hour `avg`/`max` rollups in SQLite
  (`traffic_raw`, `traffic_rollup`) with configurable retention
  (`traffic_history:`), `sysUpTime` reboot/wrap and outlier guards,
  honest gaps for missing polls and degraded LAGs, and read-only
  `GET /api/traffic/history` and `GET /api/traffic/sparklines` APIs
  (`VIEWER` RBAC). Rendered with pure SVG charts (fixed-size HTML axes,
  `1h`/`24h`/`7d`/`30d`, `avg` + dashed `max`, in-plot tooltip) in
  switch/link/router cards (`#details`) and inline in `#ports`, plus
  sidebar uplink sparklines with active LAG speed scales.
- Sidebar hierarchy tree view (v0.9.0): persistent `List | Tree`
  switcher rooted at the STP root (fallback by degree / `ports_up` /
  IP, multi-component safe, no ring loops), showing `parent ↔ node`
  port pairs, LAG degradation, STP backup badges without subtree
  duplication, deduplicated LACP/multi-MAC routers, and search with
  ancestor expansion on desktop and phones.
- Update check & anonymous installation counter (v0.9.0): daily
  stdlib-only HTTPS POST (`moonlan/updates.py`) sending only a lazy
  random UUID4 `install_id`, version, and deployment type
  (`docker`/`source`) — no IP, config, or network data. Opt out via
  `updates.enabled: false`, `MOONLAN_UPDATE_CHECK=0`, or
  `DO_NOT_TRACK=1` (always disabled in `--demo`). Shown in About (honest
  "Not checked yet" before the first successful check, never exposes
  `install_id`), `#security`, and `diag --config`.
- About, the last item of Actions, for everybody: the version and the
  build — the commit the service was started from, read out of `.git`
  without running git — the MIT licence and its text, links to the
  repository, Issues, SECURITY.md, this version's changelog and the
  docs, the components with the versions installed and their licences,
  and the IEEE register; for an administrator also the server (Python,
  the system, uptime, sign-in, HTTPS). "Copy the details for a bug
  report" puts it all on the clipboard as plain text.
- An image for Docker, amd64 and arm64, on Docker Hub
  (`neonight/moonlan`) and GitHub's registry
  (`ghcr.io/neonight-d/moonlan`): the demo in one command, docker
  compose with `/config` and `/data`, the console through
  `docker exec`, a health check, and a non-root user; Settings and
  subscriptions are in `/data`. See [DOCKER.md](DOCKER.md).
- Demo mode with a virtual network — explore the UI without real switches.
- SNMP diagnostic tool: `python -m moonlan.diag <ip>`.

Version history: [CHANGELOG.md](../CHANGELOG.md)
([русская версия](../CHANGELOG_RU.md)).
