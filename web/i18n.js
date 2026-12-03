/* MoonLan UI strings (en / ru).
   This is the only file in web/ that is allowed to contain Russian text.
   Placeholders like {name} and {n} are substituted by fmt() in app.js. */

const I18N = {
  en: {
    title: "MoonLan — network map",
    tagline: "local network map",
    journalBtn: "Journal",
    // a phone (v0.8.6): the sections at the bottom, the map's tools,
    // the status card, More
    tabbarLabel: "Sections",
    tabMap: "Map",
    tabSearch: "Search",
    tabAlarms: "Alarms",
    tabJournal: "Journal",
    tabMore: "More",
    fitMap: "Fit the map to the screen",
    arrangeBannerOff: "Turn off",
    statusLate: "{name} — its data is from {when}",
    moreStp: "STP tree",
    textSize: "Text size",
    textSizeValue: "{n}%",
    freezeBtn: "Freeze layout",
    portLabelsBtn: "Port numbers on the lines: {mode}",
    portLabelsMenu: "Port numbers on the lines",
    portLabels_off: "Off",
    portLabels_selected: "For the selection",
    portLabels_all: "Everywhere",
    portLabelsNumbers: "Numbers only",
    layoutPinnedMark: "pinned: {n}",
    layoutPinnedHint:
      "Pinned nodes stay where they are for everyone, and only they are "
      + "kept. Everything else is laid out again on every load, starting "
      + "next to the pinned ones; the groups and switches round a pinned "
      + "node start where they stood when it was pinned. To pin or unpin "
      + "a node, use Arrange or press P with it selected.",
    menuPin: "Pin",
    menuUnpin: "Unpin",
    menuRememberNeighbours: "Remember the places around it",
    reasonNoNeighbours: "no groups or switches around it",
    neighboursRemembered: "Places around it remembered: {n}",
    menuOpenCard: "Open card",
    menuOpenPorts: "Ports",
    menuSelected: "{n} nodes selected",
    menuPing: "Ping",
    menuTraceroute: "Traceroute",
    menuPingGroup: "Ping the devices here ({n})",
    menuPingSelection: "Ping the selection ({n})",
    menu_web: "Web interface",
    menu_ssh: "SSH",
    menu_rdp: "Remote desktop (.rdp)",
    menuCopyIp: "Copy IP",
    menuCopyMac: "Copy MAC",
    reasonNo_ip: "IP unknown",
    reasonNo_mac: "MAC unknown",
    reasonNo_name: "no name known",
    reasonNo_switch: "switch unknown",
    reasonNo_port: "port unknown",
    reasonNoService: "no connection to the service",
    reasonNoPing: "no ping on the server",
    reasonNoTraceroute: "no traceroute on the server",
    reasonNoDevices: "no devices here",
    reasonTooMany: "{n} nodes: at most {limit} per action (context_menu.max_targets)",
    copied: "Copied: {text}",
    copyFailed: "Could not copy {text}",
    actionsNodes: "{n} nodes",
    actionStarting: "Starting…",
    actionRunning: "Running on the MoonLan server…",
    actionDone: "Done",
    actionSimulated: "Demo mode: nothing is sent to the network, the result is simulated.",
    actionTarget: "Target",
    actionThisRun: "This run: 4 packets from the MoonLan server",
    actionMonitor: "Continuous monitoring",
    actionTool: "Tool",
    pingSummary: "Answered: {n} of {total}",
    pingLoss: "loss {loss}% ({received} of {sent} answered)",
    pingRtt: "RTT min / avg / max",
    ms: "ms",
    colNode: "Node",
    colLoss: "Loss",
    colRtt: "Avg RTT",
    colVerdict: "Result",
    monitorNone: "not monitored",
    monitorUp: "answering; last reply {time}",
    monitorDown: "not answering; last reply {time}",
    monitorNever: "not answering; it never has",
    verdictOk: "answers",
    verdictPartial: "losses",
    verdictNoReply: "no reply",
    verdictNoIp: "IP unknown",
    verdictTimeout: "timed out",
    verdictFailed: "failed",
    refuseTooMany: "{n} nodes selected, but one action may name at most {limit} (context_menu.max_targets). Select fewer.",
    refuseBusy: "The server is already running {limit} checks, which is the ceiling (context_menu.max_running). Try again in a few seconds.",
    refuseNoTool: "There is no {tool} on the MoonLan server.",
    refuseAddress: "The server takes node ids, not addresses: {list}",
    refuseUnknown: "The server does not know these nodes — the map may be older than its last scan; reload the page: {list}",
    refuseJobGone: "The server no longer keeps this result.",
    refuseTraceOne: "Traceroute runs to one node at a time.",
    refuseOther: "The server refused: {error}",
    arrangeBtn: "Arrange",
    arrangeOnBtn: "Arranging",
    arrangeHint:
      "In arrange mode dragging a node pins it at the new spot, and the "
      + "right button unpins it. Outside it a dragged node goes back to "
      + "the physics \u2014 except a pinned one: it stays pinned at the "
      + "new spot.",
    resetLayoutBtn: "Reset layout",
    pinnedMark: "\ud83d\udccc",
    pinnedHint:
      "A user pinned this node by hand. The physics does not move it, "
      + "and its position is kept on the map's server.",
    pinnedHintShort: "This node is pinned",
    hintMore: "More",
    menuImportNotes: "Import notes (CSV)…",
    menuExportNotes: "Export notes (CSV)",
    importTitle: "Importing notes",
    importGo: "Import",
    importWill: "Would be written: {n} (on the map {on_map}, not found yet {not_found})",
    importDone: "Written: {n} (on the map {on_map}, not found yet {not_found})",
    importSkipped: "Skipped, a note written by hand is there: {n}",
    importErrors: "Errors: {n}",
    importWarnings: "Remarks: {n}",
    importLine: "line {line}:",
    csvErr_bad_mac: "not a MAC address",
    csvErr_label_long: "the name is over 40 characters",
    csvErr_label_control: "the name is not one line of plain text",
    csvErr_note_long: "the note is over 2000 characters",
    csvErr_note_control: "the note is not plain text",
    csvErr_empty: "neither a name nor a note",
    csvErr_bad_header: "the first line must be mac;label;note",
    csvErr_no_header: "the file is empty",
    csvErr_bad_csv: "the quotes are not closed",
    csvWarn_duplicate: "{mac} once more — line {first} is not used",
    noteErr_too_big: "The file is over 2 MB.",
    exportTitle: "Exporting notes",
    exportWill: "Notes in the file: {n}",
    exportLeftOut: "Not in it: {n} notes of nodes without a MAC (switches without SNMP, external networks, groups). They stay in the database.",
    exportGo: "Download",
    menuOrphans: "Notes without a node ({n})",
    reasonNoOrphans: "there are none",
    orphansTitle: "Notes without a node",
    orphansMissing: "Node not on the map",
    orphansNotFound: "Device not found yet",
    orphansNone: "Every note is on its node.",
    orphanSince: "not on the map since {time}",
    orphanImported: "imported {date}; the device has not been seen",
    noteMoveHere: "Move here… ▾",
    noteReplaceConfirm: "This node has a note of its own. Replace it?",
    noteErr_target_has_note: "This node has a note of its own.",
    noteErr_no_note: "That note is gone.",
    nodeWords_sw: "switch {name}",
    nodeWords_host: "device {name}",
    nodeWords_bridge: "bridge {name}",
    nodeWords_pseudo: "switch without SNMP behind {switch} {port}",
    nodeWords_external: "external network behind {switch} {port}",
    nodeWords_trunk: "devices behind the trunk {switch} {port}",
    nodeWords_offline: "offline group behind {switch} {port}",
    // the exported map (v0.8.1): its legend and its printed sheet
    legendTitle: "Legend",
    legend_switch: "switch (SNMP)",
    legend_pseudo: "switch without SNMP",
    legend_bridge: "LLDP bridge",
    legend_external: "external network",
    legend_trunk: "devices behind a trunk",
    legend_offline: "offline group",
    legend_host: "device",
    legend_router: "router",
    legendFlag_root: "STP root",
    legendFlag_loop: "loop on the switch",
    legendFlag_stale: "device not seen for a while",
    legendLine_lldp: "link confirmed by LLDP",
    legendLine_fdb: "link from the MAC tables",
    legendLine_lacp: "LACP aggregate",
    legendLine_trunk: "trunk (LAG)",
    legendLine_guess: "order of the switches unknown: a guess",
    legendLine_ring: "a ring nothing explains",
    legendLine_blocking: "STP blocking: a standby path",
    legendLine_loop: "loop",
    legendLine_approximate: "device's place approximate",
    sheetScan: "Scan:",
    sheetExported: "Exported:",
    sheetBy: "by",
    sheetNotesTitle: "Names and notes",
    sheetColName: "Name",
    sheetColWhat: "What and where",
    sheetColNote: "Note",
    sheetTitleDefault: "MoonLan — network map",
    menuExportMap: "Export the map…",
    exportMapTitle: "Exporting the map",
    exportFormat: "Format",
    exportContents: "Contents",
    exportContents_infrastructure: "Infrastructure: devices as a number under their switch",
    exportContents_all: "Everything, as on the map",
    exportAllPaperHint: "For the screen: on paper the captions of the devices come out unreadably small.",
    exportPorts: "Port numbers",
    exportNotes: "Names and notes, on the following pages",
    exportTitleField: "Title",
    exportPaper: "Paper",
    exportOrientation: "Orientation",
    exportOrientation_landscape: "Landscape",
    exportOrientation_portrait: "Portrait",
    exportPdfHint: "In the print dialog choose “Save as PDF”.",
    exportSettling: "The map is still being laid out: the export will be what is on the screen now.",
    exportPrint: "Print…",
    exportDownload: "Download",
    // About (v0.8.1)
    menuAbout: "About",
    aboutTitle: "About MoonLan",
    aboutVersion: "version {version}",
    aboutBuild: "build {hash}",
    aboutDescription: "A self-hosted Linux service that discovers the physical topology of a LAN from switch data collected over SNMP and shows it live in a browser.",
    aboutPrinciple: "Show what the network reported, and clearly label what is inferred, stale, approximate or unknown.",
    aboutMit: "MIT licence: anyone may use, copy, change and distribute MoonLan, commercially too, as long as the copyright notice and the licence text go with it. It comes with no warranty.",
    aboutShowLicense: "Show the licence text",
    aboutHideLicense: "Hide the licence text",
    aboutNoLicense: "The service has no LICENSE file next to it.",
    aboutRepo: "Repository on GitHub",
    aboutIssues: "Report a bug",
    aboutSecurity: "Report a vulnerability",
    aboutChangelog: "What is new in {version}",
    aboutDocs: "Documentation",
    aboutThanks: "AI-Assisted Development: Built with {claude} by {anthropic}",
    aboutComponents: "Components",
    aboutInBrowser: "(in the browser)",
    aboutNotInstalled: "not installed",
    aboutFido2Missing: "not installed: signing in with a key is off",
    aboutData: "Data",
    aboutIeee: "IEEE register",
    aboutIeeeLoaded: "loaded, from {date}",
    aboutIeeeMissing: "not loaded",
    aboutServer: "Server",
    aboutOs: "System",
    aboutUptime: "Running",
    aboutUptimeSince: "{uptime}, since {time}",
    aboutSignIn: "Sign-in",
    aboutSignInOn: "on",
    aboutSignInOff: "off: the map is open to everybody",
    aboutHttps_own: "MoonLan's own",
    aboutHttps_proxy: "through a proxy",
    aboutHttps_off: "off",
    aboutCopy: "Copy the details for a bug report",
    aboutCopied: "the details for a bug report",
    noteBtn: "Name and note…",
    noteLabel: "Name",
    noteText: "Note",
    noteChangedBy: "Changed: {user}, {time}",
    noteChanged: "Changed: {time}",
    noteImported: "Import, {date}",
    noteCount: "{n} / {max}",
    notePickName: "Take a name from the group ▾",
    reasonNoGroupNames: "no device of the group has a name",
    noteSave: "Save",
    noteCancel: "Cancel",
    noteDelete: "Delete",
    noteDeleteConfirm: "Delete the name and the note of this node?",
    noteErr_label_control: "A name is one line of plain text.",
    noteErr_label_long: "A name is at most 40 characters.",
    noteErr_note_control: "A note is plain text.",
    noteErr_note_long: "A note is at most 2000 characters.",
    noteErr_offline_group: "An offline group has no name of its own.",
    noteErr_no_node: "This node is no longer on the map.",
    noteErr_not_a_node: "This is not a node a note can be on.",
    noteErrOther: "Not saved: {code}",
    noteErrNetwork: "Not saved: no answer from the server.",
    reasonOfflineGroup: "an offline group is whatever is missing from the tables right now",
    reasonTrunkGroup: "a group behind a trunk has no place: a name would describe a guess",
    noteErr_trunk_group: "A group behind a trunk takes no name: it has no place.",
    orphanRetired: "groups behind a trunk are not named any more",
    unpinBtn: "Unpin this node",
    unpinConfirm: "Unpin \u201c{node}\u201d and give it back to the layout engine?",
    resetLayoutConfirm:
      "Forget every saved position, for everyone? The map will lay "
      + "itself out from scratch, and pinned nodes will lose their "
      + "places. This cannot be undone.",
    unfreezeBtn: "Unfreeze",
    rescanBtn: "Rescan network",
    searchPlaceholder: "Search: name, IP, MAC or manufacturer…",
    switchesHeader: "Switches",
    searchCount: "{n} of {total}",
    devicesHeader: "Devices",
    journalTitle: "Event journal",
    // the journal's filters and its next page (v0.8.6)
    journalFilters: "Show in the journal",
    journalGroup_all: "All",
    journalGroup_alarms: "Alarms",
    journalGroup_devices: "Devices",
    journalGroup_ping: "Ping",
    journalGroup_addresses: "Addresses",
    journalGroup_map: "Map",
    journalGroup_users: "Users",
    journalGroup_settings: "Settings",
    journalMoreFilters: "More",
    journalMore: "Show more",
    journalNoneInGroup: "No such events",
    noEvents: "No events yet",
    emptyLine1: "The map is empty.",
    emptyNoConfig: "There is no configuration file: put config.yaml in {dir} — {example} is the template to copy.",
    emptyLine2:
      "Add switches to <code>config.yaml</code> and choose " +
      "“Rescan network” in the Actions menu (⋯), or start the service with " +
      "<code>MOONLAN_DEMO=1</code> to see a demo network.",
    scanning: "Scanning the network…",
    scanningShort: "scan {done}/{total}",
    scanningShortStart: "scanning…",
    scanFailedShort: "failed {time}",
    serviceOfflineShort: "offline",
    arrangePinned: "Pinned: {n}.",
    scanPrefix: "Last scan: ",
    scanFailed: "Last scan failed: ",
    noData: "No data yet",
    close: "Close",
    searchLabel: "Search the map",
    langSwitch: "Interface language",
    ev_new_mac: "New device",
    ev_host_down: "Host down",
    ev_host_up: "Host back online",
    ev_alarm_raised: "Alarm raised",
    ev_alarm_cleared: "Alarm cleared",
    name: "Name",
    ipAddr: "IP address",
    macAddr: "MAC address",
    bridgeMac: "Bridge MAC",
    switchLabel: "Switch",
    portLabel: "Port",
    vlan: "VLAN",
    lastReply: "Last reply",
    firstSeen: "First seen",
    portsUpTotal: "Ports (up/total)",
    descr: "Description",
    speed: "Speed",
    pseudoTitle: "Switch without SNMP",
    pseudoKind: "switch without SNMP",
    pseudoHint:
      "An unmanaged switch or access point is visible behind this port " +
      "({n} devices).",
    devicesBehindPort: "Devices behind port",
    devicesCount: "{n} ({live} seen right now)",
    portOnSide: "Port on {name} side",
    linkSource: "Source",
    srcLldp: "LLDP",
    srcFdb: "MAC tables",
    srcBoth: "LLDP and MAC tables",
    srcHintLldp:
      "Both devices announce each other over LLDP: the link and the "
      + "ports on both ends are their own statement, not an inference.",
    srcHintFdb:
      "Inferred from the MAC address tables. The devices do not "
      + "announce each other over LLDP (it may be off, or the frames "
      + "may not reach), so the ports are the best available guess.",
    chassisId: "Chassis ID",
    mgmtIp: "Management address",
    remotePort: "Port on the neighbour",
    capabilities: "Capabilities",
    capsUnknown: "not announced",
    bridgeHint:
      "LLDP reports a bridge behind this port — a switch MoonLan does "
      + "not poll. It was not configured here; the devices behind it "
      + "hang off this node.",
    bridgeHintShort: "An unpolled switch known from LLDP",
    lldpUnknownHint:
      "An LLDP device that announces no capabilities (the optional TLVs "
      + "are disabled on it). The absence of the bridge flag proves "
      + "nothing about what it is, so it gets no node of its own and "
      + "raises no alarm — it is listed on its port instead.",
    al_unmanaged_bridge_detected: "Unmanaged bridge",
    bridgeSharesPortHint:
      "Several LLDP devices answer behind this port, so an unmanaged "
      + "switch sits on the cable and they hang off it. The devices on "
      + "the port stay with that switch: nothing says which bridge each "
      + "of them is behind.",
    bridgeSharesPortHintShort: "Several LLDP devices on the port: an unmanaged switch is behind it",
    lldpLabel: "LLDP",
    lldpUnidentified: "unidentified LLDP device",
    lldpCrowded: "several LLDP devices",
    lldpCrowdedHint:
      "Several LLDP devices answer behind this port, so an unmanaged "
      + "switch sits on the cable. They are all real and all shown — "
      + "but which of them is on the cable itself cannot be told, so no "
      + "link is drawn from this port.",
    lldpCrowdedHintShort: "Several LLDP devices on the port, so no link is drawn from it",
    portLabelName: "Port name configured on the switch (LLDP)",
    andMore: "and {n} more",
    sameDevice: "Same device as",
    kind_router: "router",
    kind_access_point: "access point",
    kind_phone: "phone",
    kind_bridge: "bridge",
    kind_repeater: "repeater",
    kind_station: "end station",
    kind_other: "device",
    kind_unknown: "unidentified LLDP device",
    nameFromLldpHint:
      "The caption comes from LLDP: the device named itself, but no ARP "
      + "table gave it an address and reverse DNS has no record of it. "
      + "Routers are deliberately kept out of the host inventory.",
    nameFromLldpHintShort: "Name from LLDP: the IP address and DNS name are unknown",
    externalNetwork: "External network",
    // an inferred aggregate's row in the ports panel (v0.8.6)
    portAggregate: "aggregate",
    // its members folded under it (v0.8.15): how many are up, of all
    portMembersUp_one: "{up} of {n} member up",
    portMembersUp_other: "{up} of {n} members up",
    portMembersDown: "{down} of {total} down",
    portMemberOf: "member of {lag}",
    portFoldShow: "Show the members",
    portFoldHide: "Hide the members",
    // menus by role (v0.8.15), a setting of this browser
    onThisDevice: "On this device",
    langLabel: "Language",
    alarmShowOnMap: "Show on map",
    alarmNotOnMap: "The device is not on the map now",
    hideUnavailable: "Hide menu items my role cannot use",
    hideUnavailableHint:
      "Items that need another role are not shown. Turn this off to see "
      + "them greyed out, with the reason.",
    menuNoneForRole: "No actions for the role “{role}”",
    portAggregateHint:
      "An aggregate the switch does not name: its members' bridge-ports "
      + "are missing from dot1dBasePortIfIndex, and the MAC table of the "
      + "trunk lives on this port. Up while a member is up; the speed is "
      + "that of the members that are up, the traffic, errors and "
      + "discards are their sums.",
    externalPort: "external uplink",
    externalHint:
      "This port leaves the network — a provider handover or an uplink "
      + "to someone else's equipment (config.uplink_ports). What is "
      + "behind it is collected under one node instead of being drawn "
      + "device by device, and switches there raise no alarms: they are "
      + "the boundary, not something anyone forgot to configure.",
    externalHintShort: "Network boundary: a provider handover or someone else's equipment",
    bridgeAssumedHint:
      "Probably a bridge — an inference, not the device's own claim. "
      + "This switch reports LLDP capabilities for no neighbour at all, "
      + "so the empty field says nothing; the device was taken for a "
      + "bridge because it announced a system name and a management "
      + "address. Its alarm is raised at info for the same reason.",
    bridgeAssumedHintShort: "A bridge by inference: the device does not say so itself",
    routerAddr: "Router address (routers:)",
    routerIfaces: "Router interfaces",
    routerIfaceOnMap: "on the map",
    routerIfacesUnmet_one: "{n} more, never in a switch MAC table",
    routerIfacesUnmet_other: "{n} more, never in a switch MAC table",
    uplinkHintChip: "way out?",
    uplinkWhy_public_address: "A device behind this port answers at {ip}.",
    uplinkWhy_foreign_subnet:
      "{name} is managed at {ip}, in a subnet MoonLan sees nowhere else, "
      + "and nothing of ours answers behind this port.",
    uplinkHint:
      "This looks like a way out of the network. Add "
      + "\"{switch}:{port}\" to uplink_ports in config.yaml and the "
      + "devices behind it will be collected under one \"External "
      + "network\" node, with no bridge alarms raised there.",
    colNoAnswer:
      "The switch did not answer for this counter ({oids}), so the "
      + "column shows \u2014 rather than 0. Unknown is not zero: no alarm "
      + "is raised or cleared on it either.",
    remembered: "from the inventory",
    fromSaved: "from a saved reading",
    readingFrom: "Reading taken",
    hostFromSavedHint:
      "{switch} did not finish its poll inside the budget, so this "
      + "device is drawn where the last reading that did arrive put it, "
      + "taken at {time}. Nobody has looked for it since: \u201clast "
      + "seen\u201d above is the last time it really was found, and it "
      + "is not moving while this lasts. Cables do not change every ten "
      + "minutes, which is why the place is still shown \u2014 but a "
      + "copy of a reading is not an observation.",
    hostFromSavedHintShort: "Location from the reading of {time}: {switch} did not fit its poll budget",
    rememberedHint:
      "The MAC is visible only on trunk ports right now, but the "
      + "inventory knows the port this device sits on, so it is drawn "
      + "there rather than guessed onto a trunk.",
    rememberedHintShort: "Port from the inventory: seen only on a trunk right now",
    offlineGroupGuessHint:
      "These devices are missing from the current switch tables and the "
      + "port shown is a trunk — nothing was ever seen there as a "
      + "device, so this location is inherited guesswork rather than a "
      + "record of where they were last seen.",
    offlineGroupGuessHintShort: "Missing from the switch tables; the port is an inherited guess",
    behindBridge: "Behind",
    colPartial:
      "The switch answered for this counter ({oids}) and then stopped "
      + "partway through the table; {filled} port(s) were read one at a "
      + "time from the 32-bit counter instead. Any port still showing "
      + "\u2014 is unknown, not zero.",
    lldpNeighbour: "LLDP neighbour",
    lldpForwarded: "LLDP forwarded",
    lldpForwardedHint:
      "This LLDP did not come from the cable: the same neighbour is on "
      + "another port, or its MAC sits in the switch's forwarding table "
      + "behind a different one. LLDP frame forwarding is most likely "
      + "enabled. The data is unreliable and is not used to draw links.",
    lldpForwardedHintShort: "These LLDP frames did not come from the cable and are not used for links",
    stpBtn: "STP",
    stpTitle: "Spanning tree",
    stpHint:
      "A switch with STP disabled still answers every dot1dStp* object: "
      + "priority 0, cost 0 and itself as the root. Root, cost and root "
      + "port are therefore shown only where the tree demonstrably "
      + "operates — at least one port enabled and not disabled, and a "
      + "topology change that actually happened.",
    stpState: "State",
    stpStateOff: "not operating",
    stpStateMember: "in the tree",
    stpStateRoot: "root bridge",
    stpPriority: "Priority",
    stpRoot: "Root",
    stpCost: "Cost to root",
    stpRootPort: "Root port",
    stpChanges: "Topology changes",
    stpLastChange: "Since the last one",
    stpRootMark: "STP root",
    stpBlocking: "BLOCKING",
    linkOrderUnknown:
      "The order of the switches behind this port could not be worked "
      + "out: their MAC tables do not show each other, and neither side "
      + "reports the other over LLDP. They are all drawn on the nearest "
      + "known switch, which is where they are reachable through \u2014 "
      + "not necessarily what they are plugged into. A dashed line means "
      + "a guess at the order, not a measured cable.",
    linkOrderUnknownShort: "The order of the switches behind the port is unknown; the dashed line is a guess",
    linkCycleUnresolved:
      "This link is part of a ring among polled switches in which no "
      + "port is held in discarding by the spanning tree. One of its "
      + "links is wrong, and nothing in the data says which \u2014 so "
      + "none was removed, and all of them are marked rather than shown "
      + "as facts.",
    linkCycleUnresolvedShort: "A ring with no blocked port: one of its links is wrong",
    linkStpBlocking:
      "The spanning tree is holding a port of this link in discarding, "
      + "so it carries no traffic. A ring with a blocked port is what a "
      + "working network with a physical ring looks like.",
    switchLinks: "Links ({n})",
    stpRootless:
      "Answer dot1dStp* and name no root: {switches}. Their port tables "
      + "are real, but they do not implement the objects that hold the "
      + "root \u2014 RouterOS is one such agent. A bridge in a tree "
      + "knows its root, so these are not counted as a spanning tree of "
      + "their own, and they do not make the network fragmented.",
    stpBlockingHint:
      "Spanning tree holds this port in the blocking state: the link "
      + "exists but carries no user traffic. It is the standby path of "
      + "a redundant pair.",
    stpBlockingHintShort: "STP holds the port in blocking: a standby path",
    stpVerdictNone: "STP is not running anywhere in this network",
    stpVerdictSingle: "One spanning tree, root {root}",
    stpVerdictFragmented: "The tree is fragmented: {n} separate roots",
    stpFragmentedVlanHint:
      "Several roots on a physically connected network is not "
      + "necessarily a fault. BPDUs are untagged and are handled in "
      + "the VLAN of the port they arrive on, so segments whose trunk "
      + "ports sit in different VLANs form separate trees by design "
      + "and never meet. Check the VLAN membership of the trunk ports "
      + "before treating this as damage.",
    stpBridgeIdFixed:
      "This switch reports the Bridge ID with the priority in the low "
      + "byte, where the standard puts it in the high one — its own "
      + "reading of the number is 256 times smaller. MoonLan shows the "
      + "corrected value, which is why it differs from the switch's "
      + "own web interface.",
    al_stp_root_changed: "STP root changed",
    al_stp_topology_change: "STP topology changes",
    al_stp_fragmented: "STP fragmented",
    al_port_flapping: "Port flapping",
    al_loop_detected: "Loop detected",
    al_loop_detection_disabled: "Loop detection off",
    colLoop: "Loop",
    loopOk: "none",
    loopYes: "LOOP",
    loopNoData: "no data",
    loopOff: "\u2014",
    loopRawHint:
      "Loop Detection reports {raw} for this port. Only the value that "
      + "means \u201cno loop\u201d is known for this model, so anything "
      + "else is read as a loop \u2014 the raw value is in the alarm so "
      + "the first real one documents itself.",
    loopOffHint:
      "Loop Detection is switched off for this port on the switch "
      + "itself, so nothing here is being watched.",
    loopNoDataHint:
      "No status arrived for this port. That is unknown, not "
      + "\u201cno loop\u201d.",
    loopMark: "LOOP",
    loopDetection: "Loop Detection",
    loopCardOn: "on, interval {interval} s, recovery {recover} s",
    loopCardOff: "switched off on the switch",
    loopCardUnknown: "state unknown \u2014 the switch did not report it",
    loopCardLoop: "LOOP on {ports}",
    loopCardUnsupported: "the model does not report it over SNMP",
    loopCardNotPolled: "no data yet \u2014 the counters cycle has not run since the last scan",
    loopCardPartial: "answered only in part \u2014 some ports are unknown",
    loopUnsupportedHint:
      "This switch model keeps no loop-detection state in any MIB "
      + "MoonLan can read, so nothing is claimed about it in either "
      + "direction. Its sysObjectID is {oid} \u2014 see \u201cLoop "
      + "Detection\u201d in the README for how to walk the private "
      + "branch and add a profile to config.yaml.",
    loopUnsupportedHintShort: "The loop-detection state of this model is unknown",
    loopProfileHint: "profile {profile}, matched by {how}",
    loopHow_sysObjectID: "its sysObjectID",
    loopHow_probe: "a probe of its MIB",
    // why a switch is said to run a tree or not (v0.8.2): the branch of
    // the server's verdict, worded here
    stpReason_not_supported: "The switch does not answer dot1dStp* at all.",
    stpReason_foreign_root: "Accepted an external root ({root}) at cost {cost}: only a bridge that processes BPDUs does that.",
    stpReason_reports_nothing: "Answers dot1dStp* with nothing at all: a zero Bridge ID, no topology changes and no port out of the disabled state. The tree may well be running; this model does not put it in BRIDGE-MIB. Check in the switch's own interface.",
    stpReason_no_port_enabled: "No port has dot1dStpPortEnable = enabled.",
    stpReason_all_disabled: "Every port is in the disabled state.",
    stpReason_no_root: "Answers dot1dStp* and names no root at all (designated root {root}, cost {cost}). A bridge in a tree knows its root, itself or another; this agent implements the port table and not the values around it.",
    stpReason_never_converged: "The tree never converged: {changes} topology changes, {since} since the last one against an uptime of {uptime}.",
    stpReason_converged: "The tree converged: {changes} topology changes, the last one {since} ago against an uptime of {uptime}.",
    stpReason_root_confirmed: "The root: {count} neighbours ({neighbours}) follow this switch's own address, so its zeros are the root's, not those of a disabled tree.",
    stpReasonEmpty: "empty",
    dataFrom: "Data from",
    staleSwitchScans: "{n} scans running without a full poll",
    staleSwitchHint:
      "This switch has answered but not finished a full poll for {n} "
      + "scans running, so everything on this card is from {time}. It is "
      + "reachable \u2014 no \u201cswitch down\u201d alarm is raised for "
      + "it \u2014 but its numbers have stopped moving. Its poll budget "
      + "is too small for it: give it more time, or a shorter SNMP "
      + "timeout of its own so the requests it never answers are given "
      + "up on sooner. See switches: and snmp.host_budget_seconds in "
      + "config.yaml.",
    staleSwitchHintShort: "Did not fit its budget {n} scans running, data from {time}",
    al_switch_stale: "Switch data not refreshing",
    ageUnderMinute: "less than a minute ago",
    ageMinutes: "{n} min ago",
    ageHours: "{h} h ago",
    ageHoursMinutes: "{h} h {n} min ago",
    rateMeasured:
      "Measured {when}. The counters cycle has not reached this switch "
      + "since \u2014 it is being scanned, or it answers slowly. The "
      + "number is real, only not current.",
    rateTooOld:
      "Last measured {when}. That is too long ago to show as a rate, so "
      + "the cell is empty \u2014 but this port has been measured, "
      + "which a port that never has never says. See "
      + "stale_rate_hide_minutes in config.yaml.",
    scanningProgress: "Scanning: {done} of {total}",
    scanOverBudgetMark: "\u00b7 {n} switch(es) ran out of time",
    scanOverBudgetHint:
      "These switches did not finish answering inside their poll "
      + "budget, so their part of the map is from an earlier scan: "
      + "{switches}. They are not unreachable \u2014 they answer, only "
      + "too slowly \u2014 and no alarm is raised for them. Their cards "
      + "say when their data was taken.",
    serviceOffline: "No connection to the service · data from {time}",
    serviceOfflineHint:
      "The page is not getting answers from MoonLan \u2014 it may be "
      + "restarting, or this machine has lost the route to it. The map "
      + "is the last picture that arrived, and it is not being "
      + "refreshed. This says nothing about the switches: they are not "
      + "being polled from here right now, that is all. Polling "
      + "continues, and the notice clears by itself.",
    overBudgetHint:
      "This switch did not finish answering inside its poll budget, so "
      + "everything on this card is the last reading that did arrive, "
      + "taken at {time}. That is not the same as the switch being "
      + "unreachable \u2014 it answers, only too slowly \u2014 and no "
      + "\u201cswitch down\u201d alarm is raised for it. Give it more "
      + "time or a shorter SNMP timeout of its own: see "
      + "snmp.host_budget_seconds in config.yaml.",
    overBudgetHintShort: "Did not fit its poll budget, data from {time}",
    overBudgetUnknownHint:
      "This switch did not finish its poll inside the budget, and the "
      + "budget ran out before its first answer came back: whether it is "
      + "reachable is not known. Everything on this card is the last "
      + "reading that did arrive, taken at {time}. No \u201cswitch "
      + "down\u201d alarm is raised or cleared on it either way. Give it "
      + "more time: host_budget_seconds in its entry under switches: in "
      + "config.yaml.",
    swDownMark: "not answering since {time}",
    swRestoredMark: "data from before the restart",
    swNeverMark: "no reading",
    swUnreachableHint:
      "The switch has not answered SNMP since {since}. Everything on "
      + "this card, its links and the devices behind it are its last full "
      + "reading, taken at {time} \u2014 kept on the map, muted, rather "
      + "than dropped with its whole branch. Nothing behind it is "
      + "recorded as seen while this lasts. The \u201cswitch "
      + "down\u201d alarm goes by the answer, not by the map.",
    swUnreachableHintShort: "Not answering since {since}, data from {time}",
    swRestoredHint:
      "MoonLan was restarted and has not polled this switch in full "
      + "since. The card, its links and the devices behind it are the "
      + "reading saved in the database, taken at {time}. The first full "
      + "poll replaces it; until then nothing of it is recorded as seen, "
      + "and no alarm rises or clears on it.",
    swRestoredHintShort: "Data from before the restart, from {time}",
    swNeverHint:
      "Since the service started ({started}) not one full poll of this "
      + "switch has finished: {scans} in {budget} s. {answer} There is no "
      + "reading of it in memory or in the database, so it is an empty "
      + "node \u2014 its address and its note, no ports and no links: "
      + "nothing to draw them from. Give it more time: "
      + "host_budget_seconds in its entry under switches: in "
      + "config.yaml; the \u201ctook\u201d column of diag --config "
      + "shows how long full polls really take.",
    swNeverHintShort: "Since the service started ({started}) a full poll has not finished once: {scans} in {budget} s",
    swNeverScans_one: "{n} scan did not fit",
    swNeverScans_other: "{n} scans did not fit",
    swAnsweredYes: "It answers \u2014 its first requests came back \u2014 it only does not finish.",
    swAnsweredUnknown: "Whether it answers at all is not known: the budget ran out before its first answer.",
    swNeverDownHint:
      "The switch has not answered SNMP since {since}, and there is no "
      + "full reading of it in memory or in the database, so it is drawn "
      + "empty: its address and its note, nothing else. The "
      + "\u201cswitch down\u201d alarm goes by the answer.",
    swNeverDownHintShort: "Not answering since {since}; no full reading anywhere",
    swNeverPendingHint:
      "No reading of this switch was saved before the restart "
      + "({started}), and the first scan has not reached it yet. It is an "
      + "empty node until then.",
    swNeverPendingHintShort: "Not polled yet since the start ({started})",
    swPollBudget: "Poll budget",
    swSeenOn: "Seen on",
    byReadingFrom: "from the reading of {time}",
    portFlapping: "flapping",
    portFlappingHint:
      "The port has changed link state {n} time(s) inside the window; "
      + "the last transition was {when}. A cable, a connector, a dying "
      + "transceiver — or someone unplugging it.",
    lagAggregate: "Aggregate (LACP)",
    portsOf: "Ports of {name}",
    lacp: "LACP",
    lagTrunk: "LAG trunk",
    gbps: "Gbit/s",
    mbps: "Mbit/s",
    portsBtn: "Ports",
    portsTitle: "Ports — {name}",
    colPort: "Port",
    colState: "State",
    colSpeed: "Speed",
    colIn: "In, Mbit/s",
    colOut: "Out, Mbit/s",
    colErr: "Err/min",
    colDisc: "Disc/min",
    colInShort: "In",
    colOutShort: "Out",
    colErrShort: "Err",
    colDiscShort: "Disc",
    errTooltip:
      "Damaged frames: bad cable or patch cord, duplex mismatch, a dying "
      + "transceiver. Rare on healthy hardware — worth looking into.",
    discTooltip:
      "Frames dropped on purpose or for lack of buffer: VLAN filtering, "
      + "storm control, traffic bursts. Usually normal.",
    openPortsLink: "Open switch ports",
    alarmsBtn: "Alarms",
    alarmsTitle: "Alarms",
    alarmsActive: "Active",
    alarmsCleared: "Recently cleared",
    noAlarms: "None",
    alarmLevelLabel: "Which alarms to show",
    alarmLevel_all: "All",
    alarmLevel_warning: "Warning and up",
    alarmLevel_critical: "Critical",
    alarmsHiddenByLevel: "Hidden by the filter: {n}",
    alarmsShowAll: "Show all",
    alarmsNoneAtLevel: "No alarms of the chosen level",
    al_host_down: "Host down",
    al_switch_down: "Switch down",
    al_port_errors: "Port errors",
    al_port_discards: "Port discards",
    al_port_util: "High port load",
    al_new_mac: "New device",
    clearedAt: "cleared ",
    durS: "s",
    durM: "m",
    durH: "h",
    durD: "d",
    monitorBtn: "Monitor",
    al_port_hosts_down: "Mass host outage",
    al_lag_degraded: "LAG degraded",
    al_port_frame_corruption: "Frame corruption",
    suspectMacs: "Suspected frame corruption: {count}",
    suspectMacsHint:
      "The MAC table of this port holds addresses a few bits away from "
      + "a real one: the switch learned them from damaged frames.",
    // which fault is likelier (v0.8.5): {maker} is " (maker)" or nothing
    suspectOneHint:
      "Copies of one address, {mac}{maker}: most likely its network "
      + "adapter is faulty. Check this device through another adapter.",
    suspectManyHint:
      "Copies of several addresses on one port: likelier the cable, the "
      + "patch cord, the port or an unmanaged switch behind it.",
    corruptionOne: "Copies of one address, {mac}{maker} — most likely its network adapter",
    corruptionMany: "Copies of several addresses — likelier the cable, the patch cord, the port or an unmanaged switch behind it",
    corruptionErrorsIn: "inbound errors in {minutes} min: {n}",
    lagMembersShort: "({active}/{total} members)",
    clearBtn: "Clear",
    clearConfirm: "Clear this alarm?",
    flapChip: "FLAP",
    flapTooltip: "Notifications muted: {n} raises in {h} h",
    lastRaiseLabel: "last raise",
    lastSeenLabel: "Last seen",
    lastArpLabel: "Last ARP entry",
    ipConfirmedLabel: "IP confirmed (ARP)",
    ipNotConfirmed: "not confirmed",
    randomMac: "random MAC",
    vendorLabel: "Manufacturer",
    vendor_unregistered: "not in the IEEE register",
    vendor_local: "random or hand-set address",
    vendor_group: "group address",
    vendor_no_registry: "register not loaded",
    vendorNoRegistryHint: "The IEEE register of MAC blocks is not on the server. An administrator loads it there: {command}",
    randomMacHint:
      "A locally administered address. Phones and laptops randomize it "
      + "per network, so such devices keep reappearing under new MACs.",
    staleButAliveHint:
      "The MAC is missing from the switch tables, but the address is "
      + "answering: the device may have changed its MAC or it sits "
      + "behind equipment MoonLan does not poll.",
    staleButAliveHintShort: "The MAC is gone from the tables, but the address answers",
    approximate: "approximate",
    approximateHint:
      "Approximate location: the MAC address is visible only on trunk "
      + "ports, so the device sits behind a switch MoonLan does not poll. "
      + "It is drawn on the trunk it was seen through.",
    approximateHintShort: "Approximate location: seen only on a trunk",
    approximateWhy:
      "Seen on the downlink trunk {switch} {port} — the side of that "
      + "cable that leads away from the root, which is why the device "
      + "is drawn behind it.",
    uplinkOnlyHint:
      "Seen only on uplink ports, so the exact place is unknown. A MAC "
      + "address on an uplink says the device is on the far side of "
      + "that cable — not behind the switch that reported it — so "
      + "nothing here can be drawn.",
    uplinkOnlyHintShort: "Seen only on uplinks, location unknown",
    uplinkOnlySeenOn: "Seen on",
    ev_ip_released: "IP address released",
    staleHint:
      "The MAC address is missing from the current switch tables — " +
      "the device is shown at the port where it was seen last.",
    unlocatedHeader: "Not on map",
    goneHeader: "Not seen for a while",
    goneSeen: "seen {date}",
    goneNoAddress: "{how} · no longer holds an address",
    goneByArp: "in ARP at {time}",
    goneByPing: "answered ping at {time}",
    goneHint:
      "Nothing has seen this device \u2014 no switch table, no ARP, no "
      + "ping \u2014 since {seen}, longer than host_grace_hours. It is an "
      + "inventory record, not a node of the map, and it is deleted on "
      + "{forget}, host_retention_days after it was last seen. A device "
      + "that turns up again is on the map with its history.",
    goneHintShort: "Not seen since {seen}. The record is deleted on {forget} (host_retention_days)",
    goneKeptHint:
      "Nothing has seen this device \u2014 no switch table, no ARP, no "
      + "ping \u2014 since {seen}, longer than host_grace_hours. It is an "
      + "inventory record, not a node of the map; host_retention_days is "
      + "0, so it is kept for good.",
    goneKeptHintShort: "Not seen since {seen}. The record is kept for good (host_retention_days = 0)",
    namedHeader: "Named",
    kindLine_pseudo: "switch without SNMP",
    kindLine_bridge: "bridge",
    kindLine_external: "external network",
    kindLine_trunk: "behind the trunk",
    kindLine_offline: "offline group",
    exportDevices_one: "{n} device",
    exportDevices_other: "{n} devices",
    unlocatedHint:
      "The device is known from ARP but was not found on any port of " +
      "the polled switches — it is most likely behind a router or an " +
      "unpolled switch.",
    unlocatedHintShort: "Known from ARP, not found on the polled switches' ports",
    offMapHint:
      "The MAC address has not shown up in any switch table for a " +
      "while; the device stays in the inventory until the retention " +
      "window ends.",
    ev_hosts_purged: "Old hosts removed",
    // damaged copies of a MAC confirmed before v0.8.5, one entry a batch
    ev_copies_removed: "Damaged MAC copies removed",
    evCopies: "{sample}: {count} on {switch} {ports}",
    evAddresses_one: "{n} address",
    evAddresses_other: "{n} addresses",
    ev_link_dropped: "Link withdrawn",
    // a withdrawn link in the journal (v0.8.2): which and why
    evLinkEnds: "{a} {a_port} — {b} {b_port} ({source})",
    evLinkSource_fdb: "MAC tables",
    evLinkSource_lldp: "LLDP",
    evLinkSource_both: "LLDP and MAC tables",
    evLinkWhy_behind: "LLDP puts {b} behind {behind}, so it cannot also hang off {a}",
    evLinkWhy_cycle: "the weakest edge of a ring with no port in discarding ({cycle})",
    ev_layout_saved: "Layout saved",
    ev_layout_cleared: "Layout reset",
    ev_layout_pinned: "Pinned",
    ev_layout_released: "Unpinned",
    ev_note_changed: "Note",
    ev_note_moved: "Note moved",
    ev_notes_imported: "Notes imported",
    evNotesImported: "{written} written, {skipped} skipped, {errors} errors",
    evNoteLabel: "name: {label}",
    evNoteLabelGone: "name removed",
    evNoteText: "note changed",
    evNoteDeleted: "deleted",
    evNoteMoved: "{from} → {to}",
    evNodes: "{n}: {names}",
    evNodesMore: "{n}: {names} and {more} more",
    al_tls_cert_expiring: "Certificate ending",
    ev_monitor_on: "Monitoring on",
    ev_monitor_off: "Monitoring off",
    evBy: "by {user}",
    evConsole: "the server console",
    evMoonlan: "MoonLan",
    noticeOpen: "Sign-in is not set up — the map is open to everyone.",
    noticeOpenHint: "To create an administrator, run on the server:",
    noticeHttp: "The connection is not protected: the password and the session cross the network in clear text.",
    noticeHttpsAt: "The protected address: {link}",
    role_viewer: "Viewer",
    role_user: "User",
    role_admin: "Administrator",
    reasonNeedRole: "needs the role “{role}”",
    reasonSignInOff: "sign-in is not set up yet",
    dragNotSaved: "Not saved: moving a pinned node needs the role “{role}”",
    usersBtn: "Users",
    moreBtn: "Actions",
    reasonScanning: "a scan is already running",
    logoutBtn: "Sign out",
    userChipHint: "Your account: password, second factor",
    signInTitle: "Sign in to MoonLan",
    signInAgain: "The session has ended. Sign in again — the map carries on where it was.",
    fieldName: "Name",
    fieldPassword: "Password",
    signInBtn: "Sign in",
    codeTitle: "Second factor",
    codeHint: "The 6-digit code from the app or the key — or one of the recovery codes.",
    codeHintKey: "Touch your key — or, if it is lost, type one of the recovery codes.",
    codeHintKeyOff: "The second factor of this account is a key, and signing in with a key is off on this server. Type one of the recovery codes, or ask an administrator: python -m moonlan.users reset-passkeys <name>.",
    signInKeyBtn: "Sign in with a key",
    useKeyBtn: "Use the key",
    fieldCode: "Code",
    confirmBtn: "Confirm",
    backBtn: "Back",
    httpSignIn: "The connection is not encrypted (HTTP): the password crosses the network in clear text.",
    httpsSignIn: "This map is served over HTTPS, and a password sent over plain HTTP is not accepted. Sign in at {link}",
    err_https_required: "A password is not accepted over plain HTTP here. Sign in at the protected address.",
    err_invalid_credentials: "Wrong name or password.",
    err_locked: "The account is locked after too many failed attempts. Try again in {minutes} min, or ask an administrator to unlock it.",
    err_too_many_attempts: "Too many attempts from this computer. Wait {seconds} s.",
    err_disabled: "This account is disabled.",
    err_invalid_code: "Wrong code.",
    err_code_used: "This code has been used already — wait for the next one.",
    err_ticket_expired: "The time for the code ran out. Sign in again.",
    err_sign_in_off: "Sign-in is not set up.",
    err_sign_in_required: "Sign in first.",
    err_wrong_password: "Wrong password.",
    err_too_short: "At least 10 characters.",
    err_too_long: "Too long.",
    err_same_as_name: "The password cannot be the name.",
    err_same_as_current: "The new password is the same as the current one.",
    err_mismatch: "The two new passwords differ.",
    err_no_pending_secret: "Show the secret first.",
    err_last_admin: "This is the last enabled administrator: without one, sign-in switches off and the map is open to everyone. Make someone else an administrator first.",
    err_exists: "This name is taken.",
    err_bad_name: "A name is letters, digits, “.”, “_” and “-”, up to 32 characters, no spaces.",
    err_bad_role: "No such role.",
    err_unknown: "No such account.",
    err_other: "The server refused: {error}",
    newPasswordTitle: "Set your own password",
    newPasswordHint: "This password was temporary. Set your own to go on.",
    fieldCurrentPassword: "Current password",
    fieldNewPassword: "New password",
    fieldRepeatPassword: "The new one again",
    passwordRules: "At least 10 characters and not the name. Length is what counts, not symbols: a phrase of a few words makes a good password.",
    saveBtn: "Save",
    passwordChanged: "Password changed. Other sessions of this account closed: {n}.",
    totpTitle: "Second factor (TOTP)",
    totpRequired: "An administrator needs a second factor before anything else.",
    totpHttp: "Over plain HTTP the secret crosses the network in clear text. It is safer to bind it on the server — {command} — or over HTTPS.",
    totpBoundOnServer: "Bound it on the server already? Sign out and sign in again with a code.",
    showSecretBtn: "Show the secret",
    totpScanHint: "Scan the QR code with an authenticator app, or type the secret in by hand; for a hardware key, use the otpauth line.",
    totpSecretLabel: "Secret",
    totpUriLabel: "otpauth line",
    qrUnavailable: "The QR code could not be drawn. Type the secret in by hand.",
    totpQrLabel: "QR code of the secret",
    totpConfirmHint: "Then the code it shows now, and your password.",
    bindBtn: "Bind",
    recoveryTitle: "Recovery codes",
    recoveryHint: "Each works once, in place of a code from the app — for a lost phone or key. Write them down or print them now: they are not shown again.",
    recoveryDoneBtn: "Codes saved",
    copyBtn: "Copy",
    accountTitle: "Account",
    accountRole: "Role",
    accountTotp: "Second factor",
    totpOn: "on",
    totpOff: "off",
    recoveryLeft: "recovery codes left: {n}",
    changePasswordBtn: "Change password",
    bindTotpBtn: "Turn on TOTP",
    rebindTotpBtn: "Bind TOTP again",
    rebindHint: "A new secret and new recovery codes; the old ones stop working once a code from the new secret is confirmed.",
    accountKeys: "Keys",
    keysNone: "none",
    keyPasswordlessShort: "without a password",
    keySecondShort: "after the password",
    keyUnconfirmed: "sign-in without a password not confirmed by the key — remove the key and add it again",
    keyAddedOn: "added {date}",
    keyUsedOn: "last used {date}",
    keyNeverUsed: "not used yet",
    addKeyBtn: "Add a key",
    keyAddTitle: "Add a key",
    keyAddHint: "A security key, or the passkey of a phone or a computer. Your password first, then touch the key when the browser asks.",
    fieldKeyLabel: "Name, to tell it from the others",
    keyLabelPlaceholder: "e.g. blue key",
    keyPasswordless: "Sign in with this key without a password",
    keyPasswordlessHint: "The key then has to keep the sign-in on itself and ask for its PIN or a finger; without a PIN set, Windows or the browser offers to set one. Unticked, it is a second factor after the password.",
    keyAdded: "Key “{label}” added.",
    totpOrKey: "Or a key instead of TOTP:",
    passkeyWhy_insecure: "The page is not opened over HTTPS: browsers offer keys only to a protected page.",
    passkeyWhy_elsewhere: "Keys work at {link} — the address they are bound to.",
    passkeyWhy_no_public_url: "The server has no public address (listen.public_url): keys are off.",
    passkeyWhy_public_url_ip: "The server's public address is an IP address; a key is bound to a host name, never to an IP.",
    passkeyWhy_public_url_http: "The server's public address is plain http; keys need HTTPS.",
    passkeyWhy_no_fido2: "The server lacks the fido2 package: keys are off (docs/OPERATIONS.md).",
    passkeyWhy_no_webauthn: "This browser cannot use keys (no WebAuthn).",
    keyErr_NotAllowedError: "The key did not answer: cancelled, timed out, or no key was touched.",
    keyErr_InvalidStateError: "This key is added to your account already.",
    keyErr_SecurityError: "The browser refused: the page's address does not match the one keys are bound to, or its certificate is not trusted.",
    keyErr_NotSupportedError: "This key supports none of the algorithms MoonLan accepts.",
    keyErr_AbortError: "Cancelled.",
    keyErr_ConstraintError: "This key cannot do what was asked (a PIN, or keeping the sign-in on itself).",
    keyErr_other: "The key or the browser failed: {error}",
    keyErr_certificate: "The browser does not trust this site's certificate, and turns keys off on such a page. Install the root certificate on this computer — see docs/HTTPS.md.",
    keyErr_signIn: "No key answered: cancelled or timed out — or the key keeps no sign-in for this site because it was added as a second factor. Then sign in with the password, and the key after it.",
    err_passkeys_off: "Signing in with a key is off on this server.",
    err_challenge_expired: "The request ran out (five minutes) or was used already. Try again.",
    err_key_refused: "The server did not accept the key's answer.",
    err_too_many_keys: "Ten keys at most. Remove one first.",
    err_key_exists: "This key is added already.",
    err_cannot_passwordless: "This key cannot sign in without a password: it keeps no sign-ins, has no room left, or has no PIN. Untick “Sign in with this key without a password” and it becomes a second factor after the password.",
    keyErr_addPasswordless: "The key did not keep the sign-in: cancelled or timed out — or it cannot sign in without a password (keeps no sign-ins, no room left, no PIN). Untick “Sign in with this key without a password” and it becomes a second factor after the password.",
    err_no_user_verification: "The key asked for no PIN or finger. Signing in without a password needs that — or sign in with the password and use the key after it.",
    err_key_unknown: "This key is not added to any account here.",
    err_key_second_only: "This key was added to work after the password only. Sign in with the password first.",
    err_no_keys: "This account has no keys.",
    al_passkey_clone_suspected: "Key may be copied",
    opt_en: "English",
    opt_ru: "Русский",
    set_notifications_language: "Notification language",
    setHint_notifications_language: "The language of the messages to the shared recipients and syslog, and of a personal subscription that keeps to the shared one.",
    setErrChoice: "Not one of the choices",
    myLang: "Notification language",
    myLangShared: "As the shared ones",
    myErr_bad_lang: "Notifications are not written in that language",
    ev_user_passkey_added: "Key added",
    ev_user_passkey_removed: "Key removed",
    ev_user_passkeys_reset: "Keys removed",
    ev_passkey_clone_suspected: "Key may be copied",
    "evMethod_password": "password",
    "evMethod_password+totp": "password and TOTP",
    "evMethod_password+passkey": "password and a key",
    "evMethod_passkey": "a key",
    usersTitle: "Users",
    addBtn: "Add",
    userCreated: "{name}: temporary password {password} — hand it over once; the person sets their own at the first sign-in.",
    userNewPassword: "{name}: new temporary password {password}",
    stateActive: "active",
    stateDisabled: "disabled",
    stateLocked: "locked until {time}",
    stateMustChange: "new password at sign-in",
    userTotpOn: "TOTP on",
    userTotpOff: "no TOTP",
    userTotpAdminMissing: "no second factor — binds one at the next sign-in",
    userKeys: "keys: {n}",
    userLastLogin: "last sign-in {time}",
    userNever: "never signed in",
    userSessions: "sessions: {n}",
    userYou: "you",
    actNewPassword: "New password",
    actResetTotp: "Reset TOTP",
    actResetKeys: "Reset keys",
    actRemoveKey: "Remove",
    userMenuHint: "Account actions",
    userMenuFor: "Actions for {name}",
    reasonYourAccount: "this is your account",
    reasonLastAdmin: "the last administrator",
    reasonNoTotp: "TOTP is not on",
    reasonNoKeys: "no keys",
    reasonNoSessions: "no sessions",
    reasonNotLocked: "not locked",
    actUnlock: "Unlock",
    actSignOut: "Sign out everywhere",
    actDisable: "Disable",
    actEnable: "Enable",
    actDelete: "Delete",
    confirmDelete: "Delete {name} for good?",
    confirmDisable: "Disable {name}? Their sessions are closed.",
    confirmResetTotp: "Remove the second factor and recovery codes of {name}?",
    confirmResetKeys: "Remove every key of {name}? Their sessions are closed; an administrator without TOTP binds a new second factor at the next sign-in.",
    confirmRemoveKey: "Remove the key “{label}” of {name}? Their sessions are closed.",
    confirmRemoveOwnKey: "Remove the key “{label}”? Your other sessions are closed.",
    keyRemoved: "Key removed. Other sessions closed: {n}.",
    err_last_factor: "This is the administrator's last second factor. Bind TOTP or add another key first — or, if every key is lost, reset the keys.",
    err_unknown_key: "No such key.",
    confirmNewPassword: "Give {name} a new temporary password? Their sessions are closed.",
    usersDone: "Done.",
    ev_login: "Signed in",
    ev_logout: "Signed out",
    ev_account_locked: "Account locked",
    ev_user_added: "Account created",
    ev_user_role: "Role changed",
    ev_user_password: "Password changed",
    ev_user_disabled: "Account disabled",
    ev_user_enabled: "Account enabled",
    ev_user_totp_reset: "Second factor removed",
    ev_user_totp_enabled: "Second factor bound",
    ev_user_unlocked: "Account unlocked",
    ev_user_sessions_closed: "Signed out everywhere",
    ev_user_deleted: "Account deleted",
    evTemporary: "temporary password",
    evRecoveryUsed: "with a recovery code, {n} left",
    evLockedFor: "for {n} min",
    offlineGroup: "Offline",
    offlineGroupTitle: "Offline devices · {n}",
    offlineGroupHint:
      "These devices are missing from the current switch tables; they "
      + "are shown on the port where they were seen last.",
    trunkGroup: "Beyond the trunk",
    trunkGroupTitle: "Beyond the trunk · {n}",
    trunkGroupHint:
      "Visible through the trunk {switch} {port}. The exact place is "
      + "unknown: the devices are somewhere past that cable.",
    trunkGroupSilent: "Of those, not answering",
    // My notifications (v0.8.4)
    setSection_mine: "My notifications",
    myNoSignIn: "Personal notifications belong to accounts, and sign-in is not set up.",
    myUnavailable: "Your notifications could not be read.",
    mySavedNotWorking: "What you set up is kept, but nothing is sent.",
    myConfirmedOn: "confirmed {date}",
    myConnectedOn: "Connected {date}.",
    myReceive: "Receive",
    myChange: "Change",
    myRemove: "Remove",
    myDisconnect: "Disconnect",
    confirmMyEmailRemove: "Remove your email from the notifications?",
    confirmMyTelegramRemove: "Disconnect Telegram from your notifications?",
    myAddress: "Your email",
    myNewAddress: "A new address — the one you have keeps working until the new one is confirmed",
    mySendCode: "Send a code",
    myCodeSent: "A code was sent to {address}; it is valid until {time}.",
    myConfirm: "Confirm",
    mySendAgain: "Send a new code",
    myEmailConfirmed: "The address is confirmed.",
    myConnectTelegram: "Connect Telegram",
    myNewLink: "Get a new link",
    myTryAgain: "Try again",
    myLinkHint: "Open the link — or scan the code with your phone — and press Start in the chat with the bot.",
    myQrLabel: "QR code of the link to the bot",
    myLinkUntil: "The link works once, until {time}. This page says when it is connected.",
    myLinkElsewhere: "A link is waiting, made in another window or before a reload.",
    myLinkGroup: "The link was opened in a group. Open it in a private chat with the bot: one person's alarms do not go to a group.",
    myLinkExpired: "The link is out of date — get a new one.",
    myBotBusy: "MoonLan's bot is used by another program (a webhook or polling) — a chat cannot be connected by a link. MoonLan needs a bot of its own (an administrator's job); until then, use email.",
    myTelegramConnected: "Telegram is connected.",
    myTestSent: "Test sent.",
    myWhichAlarms: "Which alarms",
    myAsTable: "as in the shared table",
    myOwnChoice: "your own choice",
    myBackToTable: "back to the shared table",
    myErr_too_soon: "Not so often — try again at {time}.",
    myErr_too_many_codes: "Five codes an hour at most — try again at {time}.",
    myErr_wrong_code: "Not the code. Tries left: {n}.",
    myErr_code_expired: "The code is out of date — send a new one.",
    myErr_code_burned: "Five wrong codes: this one no longer works — send a new one.",
    myErr_no_code: "No code is waiting — send one.",
    myErr_bad_address: "Not an email address.",
    myErr_send_failed: "It could not be sent — the service's log says why.",
    myErr_telegram_unavailable: "Telegram does not answer the server.",
    myErr_demo: "Nothing leaves the machine in demo mode.",
    myErr_no_subscription: "Not connected.",
    myErr_bad_request: "The server did not understand the request.",
    myErr_bad_alarm_types: "The page named an alarm type the server does not know — reload it.",
    userNotifies: "Personal notifications: {channel}",
    actRemoveNotifications: "Turn notifications off",
    reasonNoNotifications: "no personal notifications",
    confirmRemoveNotifications: "Turn off {name}'s personal notifications? The subscriptions are removed; only {name} can set them up again.",
    ev_subscription_added: "Notifications connected",
    ev_subscription_removed: "Notifications removed",
    ev_user_notifications_removed: "Notifications turned off",
    // Settings (v0.8.4)
    menuSettings: "Settings",
    settingsTitle: "Settings",
    setSection_map: "Map and inventory",
    setSection_polling: "Polling",
    setSection_thresholds: "Alarm thresholds",
    setSection_channels: "Alarms and channels",
    setSection_recipients: "Shared recipients",
    setAdminOnly: "Only an administrator can change these.",
    setAdminHidden: "Sections only an administrator can change are hidden (“{setting}”).",
    setUnsaved: "not saved",
    setSave: "Save",
    setSaved: "Saved.",
    setReset: "Reset",
    setDefault: "default: {value}",
    setChangedBy: "changed by {user}, {time}",
    setChangedAt: "changed {time}",
    setMovedAt: "moved from config.yaml, {time}",
    setScanNow: "Scan the network now?",
    setScanNowBtn: "Scan now",
    confirmDiscardSettings: "Some settings are not saved. Close without saving them?",
    applies_now: "applies at once",
    applies_next_scan: "applies from the next scan",
    applies_next_cycle: "applies from the next ping or counters cycle",
    applies_next_cleanup: "applies at the next cleanup (daily)",
    unit_devices: "devices",
    unit_hours: "h",
    unit_days: "days",
    unit_minutes: "min",
    unit_seconds: "s",
    unit_scans: "scans",
    unit_cycles: "cycles",
    unit_percent: "%",
    unit_per_minute: "per min",
    unit_bits: "bits",
    unit_addresses: "addresses",
    unit_changes: "changes",
    unit_transitions: "transitions",
    unit_raises: "raises",
    valOn: "on",
    valOff: "off",
    ch_email: "Email",
    ch_telegram: "Telegram",
    ch_syslog: "syslog",
    setAlarmType: "Alarm",
    channelNotSet: "not set up in config.yaml",
    channelWhy_off: "Not switched on in config.yaml (enabled: false).",
    channelWhy_no_server: "config.yaml names no mail server (smtp_host).",
    channelWhy_no_token: "config.yaml has no bot token (bot_token).",
    setRecipientsHidden: "{n} — an administrator sees who.",
    setNobody: "Nobody yet.",
    setAdd: "Add",
    setRemove: "Remove",
    setRemoveAddress: "Remove {address}",
    setEmailPlaceholder: "name@example.org",
    setChatPlaceholder: "123456789 or @channel",
    setTest: "Send a test",
    setNoRecipients: "There is nobody to send it to.",
    setSaveFirst: "Save the list first: the test goes to the saved one.",
    setTestSent: "Test sent: {sent}.",
    setTestFailed: "Test sent: {sent}; not delivered: {failed} — see the service's log.",
    setErrRange: "From {min} to {max}.",
    setErrType_int: "A whole number is needed.",
    setErrType_float: "A number is needed.",
    setErrType_bool: "On or off.",
    setErrType_list: "A list of addresses is needed.",
    setErrType_table: "The table is not valid.",
    setErrEmail: "“{value}” is not an email address.",
    setErrChatId: "“{value}” is not a chat: a number, or @channel.",
    setErrTooMany: "No more than {max}.",
    setErrChannel: "No channel “{value}”.",
    setErrAlarmType: "No alarm type “{value}”.",
    setErrUnknown: "This page does not know the setting.",
    ev_settings_changed: "Settings",
    ev_settings_moved: "Settings from config.yaml",
    evSettingReset: "(back to the default)",
    evAddressCount: "addresses {from} → {to}",
    evAddressTotal: "addresses: {n}",
    set_unmanaged_threshold: "Switch without SNMP: more devices on a port than",
    setHint_unmanaged_threshold: "More devices than this behind one port are drawn under a “switch without SNMP” node. 0 — never.",
    set_offline_group_threshold: "Offline group threshold",
    setHint_offline_group_threshold: "From this many offline devices on one port, they hang off one “Offline · N” node. 0 — no grouping; the devices stay on the map either way.",
    set_trunk_group_threshold: "Beyond-the-trunk group threshold",
    setHint_trunk_group_threshold: "From this many devices seen only through one trunk, they are drawn as one “Beyond the trunk · N” node. 0 — no grouping.",
    set_host_grace_hours: "A device stays on the map",
    setHint_host_grace_hours: "How long a device stays on the map after its MAC left the switch tables. Quiet devices must not blink.",
    set_host_retention_days: "A device is kept in the database",
    setHint_host_retention_days: "Not seen for this long, a device is deleted from the database. 0 — never.",
    set_journal_keep_days: "The journal is kept",
    setHint_journal_keep_days: "Older events are deleted at the daily cleanup. 0 — kept for good.",
    set_journal_ping_keep_days: "Ping events are kept",
    setHint_journal_ping_keep_days: "Device up and down: nine events in ten, and the least worth after a month. 0 — as the rest of the journal.",
    set_layout_keep_days: "A saved position is kept",
    setHint_layout_keep_days: "A position is forgotten only when it is older than this and its node is no longer on the map.",
    set_ip_confirm_hours: "An address ARP stopped confirming is released after",
    setHint_ip_confirm_hours: "A device gone from the switch tables gives its IP up when no ARP table has confirmed it for this long: another device may hold it now. 0 — never.",
    set_new_host_confirm_scans: "Polls to confirm a new device",
    setHint_new_host_confirm_scans: "A new MAC becomes a device after this many polls; one ARP knows by IP is taken at once. Damaged frames invent addresses that live for one poll.",
    set_stale_rate_hide_minutes: "An old port rate is hidden after",
    setHint_stale_rate_hide_minutes: "A measured rate is shown dimmed, with its age, up to this; then the cell is empty.",
    set_stale_switch_scans: "Scans before “data not refreshing”",
    setHint_stale_switch_scans: "Scans in a row a switch may miss its poll budget before its card says so and switch_stale is raised.",
    set_monitored_by_default: "Watch every device",
    setHint_monitored_by_default: "On — host_down is raised for every device, not only for the ones marked “Monitor”.",
    set_filter_suspect_macs: "Hide damaged copies of MAC addresses",
    setHint_filter_suspect_macs: "Addresses that look like damaged copies of a real one stay off the map. Off — they are drawn, to see the damage.",
    set_place_trunk_only_hosts: "Place devices seen only on trunks",
    setHint_place_trunk_only_hosts: "A MAC no switch sees on a host port is drawn on the trunk with the best claim, marked approximate. Off — it is left off the map.",
    set_scan_interval_minutes: "Scan the network every",
    setHint_scan_interval_minutes: "SNMP polling of the switches: the map, the devices, the links. 0 — only on request (the Actions menu).",
    set_ping_interval_seconds: "Ping every",
    setHint_ping_interval_seconds: "Ping of the devices and the switches: who answers.",
    set_counters_interval_seconds: "Read port counters every",
    setHint_counters_interval_seconds: "Traffic, errors and discards of every port.",
    set_thresholds_errors_per_minute: "Port errors",
    setHint_thresholds_errors_per_minute: "port_errors: damaged frames a minute, in and out, together with the share below.",
    set_thresholds_error_ratio_percent: "…and of all frames at least",
    setHint_thresholds_error_ratio_percent: "port_errors also needs the errors to be at least this share of all frames: a busy port has a few.",
    set_thresholds_discards_per_minute: "Port discards",
    setHint_thresholds_discards_per_minute: "port_discards (info, syslog): usually normal filtering — VLAN rules, storm control, bursts.",
    set_thresholds_port_utilization_percent: "Port load",
    setHint_thresholds_port_utilization_percent: "port_util: share of the link speed (of the total, for a LAG).",
    set_thresholds_port_alarm_cycles: "Cycles to raise or clear",
    setHint_thresholds_port_alarm_cycles: "Counter cycles in a row over or under a threshold before a port alarm rises or clears.",
    set_thresholds_mass_down_hosts: "Mass outage: devices of one port",
    setHint_thresholds_mass_down_hosts: "port_hosts_down: this many devices of one port gone silent in one ping cycle. 0 — off.",
    set_thresholds_corruption_hamming_bits: "Damaged copy: bits apart",
    setHint_thresholds_corruption_hamming_bits: "How far a MAC may be from a real one on the same switch and still be read as its damaged copy.",
    set_thresholds_corruption_macs_threshold: "Damaged copies for an alarm",
    setHint_thresholds_corruption_macs_threshold: "Copies on one port within the damping window that raise port_frame_corruption.",
    set_thresholds_stp_changes_per_cycle: "STP topology changes per scan",
    setHint_thresholds_stp_changes_per_cycle: "stp_topology_change: more changes than this between two scans on a switch whose tree operates.",
    set_thresholds_flaps_per_window: "Port flapping: link transitions",
    setHint_thresholds_flaps_per_window: "port_flapping: this many link state transitions within the window below. 0 — off.",
    set_thresholds_flap_window_minutes: "…within",
    setHint_thresholds_flap_window_minutes: "The window the transitions of a port are counted in.",
    set_notifications_cooldown_seconds: "The same alarm again no sooner than",
    setHint_notifications_cooldown_seconds: "The same alarm about the same thing is not sent again within this time. For everybody, shared and personal.",
    set_notifications_flap_count: "Damping: raises",
    setHint_notifications_flap_count: "This many raises of one subject within the window below mute its notifications. The alarms are kept all the same. 0 — no damping.",
    set_notifications_flap_window_seconds: "…within",
    setHint_notifications_flap_window_seconds: "The window the raises are counted in.",
    set_notifications_flap_quiet_seconds: "…muted until quiet for",
    setHint_notifications_flap_quiet_seconds: "A muted subject is heard again after this long without a raise.",
    set_alarm_notify: "Alarms to channels",
    setHint_alarm_notify: "Which alarm types go to which channel, for the shared recipients. A channel config.yaml does not set up sends nothing. Personal notifications follow this table until their owner chooses otherwise.",
    set_notifications_email_mail_to: "Email",
    setHint_notifications_email_mail_to: "Every alarm type the table sends to email goes to these addresses.",
    set_notifications_telegram_chat_ids: "Telegram chats",
    setHint_notifications_telegram_chat_ids: "Every alarm type the table sends to Telegram goes to these chats: a chat id (negative for a group) or @channel.",
  },
  ru: {
    title: "MoonLan — карта сети",
    tagline: "карта локальной сети",
    journalBtn: "Журнал",
    tabbarLabel: "Разделы",
    tabMap: "Карта",
    tabSearch: "Поиск",
    tabAlarms: "Тревоги",
    tabJournal: "Журнал",
    tabMore: "Ещё",
    fitMap: "Вписать карту в экран",
    arrangeBannerOff: "Выключить",
    statusLate: "{name} — его данные от {when}",
    moreStp: "Дерево STP",
    textSize: "Размер текста",
    textSizeValue: "{n}\u00a0%",
    freezeBtn: "Заморозить раскладку",
    portLabelsBtn: "Номера портов на линиях: {mode}",
    portLabelsMenu: "Номера портов на линиях",
    portLabels_off: "Выключено",
    portLabels_selected: "Для выделенного",
    portLabels_all: "Везде",
    portLabelsNumbers: "Только номера",
    layoutPinnedMark: "закреплено: {n}",
    layoutPinnedHint:
      "Закреплённые узлы стоят на своих местах для всех, и сохраняются "
      + "только они. Остальное раскладывается заново при каждой загрузке, "
      + "начиная рядом с закреплёнными; группы и коммутаторы вокруг "
      + "закреплённого узла начинают оттуда, где стояли, когда его "
      + "закрепили. Закрепить или открепить узел — «Расстановка» или "
      + "клавиша P на выделенном.",
    menuPin: "Закрепить",
    menuUnpin: "Открепить",
    menuRememberNeighbours: "Запомнить расположение соседей",
    reasonNoNeighbours: "рядом нет групп и коммутаторов",
    neighboursRemembered: "Расположение соседей запомнено: {n}",
    menuOpenCard: "Открыть карточку",
    menuOpenPorts: "Порты",
    menuSelected: "Выбрано узлов: {n}",
    menuPing: "Ping",
    menuTraceroute: "Traceroute",
    menuPingGroup: "Ping устройств группы ({n})",
    menuPingSelection: "Ping выделенных ({n})",
    menu_web: "Веб-интерфейс",
    menu_ssh: "SSH",
    menu_rdp: "Удалённый рабочий стол (.rdp)",
    menuCopyIp: "Копировать IP",
    menuCopyMac: "Копировать MAC",
    reasonNo_ip: "IP неизвестен",
    reasonNo_mac: "MAC неизвестен",
    reasonNo_name: "имя неизвестно",
    reasonNo_switch: "коммутатор неизвестен",
    reasonNo_port: "порт неизвестен",
    reasonNoService: "нет связи с сервисом",
    reasonNoPing: "на сервере нет ping",
    reasonNoTraceroute: "на сервере нет traceroute",
    reasonNoDevices: "здесь нет устройств",
    reasonTooMany: "узлов: {n}, а за одно действие не больше {limit} (context_menu.max_targets)",
    copied: "Скопировано: {text}",
    copyFailed: "Не удалось скопировать {text}",
    actionsNodes: "узлов: {n}",
    actionStarting: "Запуск…",
    actionRunning: "Выполняется на сервере MoonLan…",
    actionDone: "Готово",
    actionSimulated: "Демо-режим: в сеть ничего не отправляется, результат имитирован.",
    actionTarget: "Цель",
    actionThisRun: "Этот запуск: 4 пакета с сервера MoonLan",
    actionMonitor: "Непрерывный мониторинг",
    actionTool: "Утилита",
    pingSummary: "Ответили: {n} из {total}",
    pingLoss: "потери {loss}% (ответов {received} из {sent})",
    pingRtt: "RTT мин / сред / макс",
    ms: "мс",
    colNode: "Узел",
    colLoss: "Потери",
    colRtt: "Сред. RTT",
    colVerdict: "Итог",
    monitorNone: "не опрашивается",
    monitorUp: "отвечает; последний ответ {time}",
    monitorDown: "не отвечает; последний ответ {time}",
    monitorNever: "не отвечает; ответа не было ни разу",
    verdictOk: "отвечает",
    verdictPartial: "с потерями",
    verdictNoReply: "нет ответа",
    verdictNoIp: "IP неизвестен",
    verdictTimeout: "превышено время",
    verdictFailed: "ошибка",
    refuseTooMany: "Выбрано узлов: {n}, а за одно действие можно не больше {limit} (context_menu.max_targets). Уменьшите выделение.",
    refuseBusy: "На сервере уже идёт {limit} проверок — это потолок (context_menu.max_running). Повторите через несколько секунд.",
    refuseNoTool: "На сервере MoonLan нет {tool}.",
    refuseAddress: "Сервер принимает идентификаторы узлов, а не адреса: {list}",
    refuseUnknown: "Сервер не знает таких узлов — возможно, карта старше его последнего опроса; обновите страницу: {list}",
    refuseJobGone: "Этот результат на сервере больше не хранится.",
    refuseTraceOne: "Traceroute запускается до одного узла за раз.",
    refuseOther: "Сервер отказал: {error}",
    arrangeBtn: "Расстановка",
    arrangeOnBtn: "Расставляю",
    arrangeHint:
      "В режиме расстановки перетаскивание закрепляет узел на новом "
      + "месте, правая кнопка открепляет. Вне режима перетащенный узел "
      + "возвращается под физику \u2014 кроме закреплённого: он остаётся "
      + "закреплённым на новом месте.",
    resetLayoutBtn: "Сбросить раскладку",
    pinnedMark: "\ud83d\udccc",
    pinnedHint:
      "Этот узел закреплён вручную пользователем. Он не подвергается "
      + "физике, а его расположение сохраняется на сервере карты.",
    pinnedHintShort: "Этот узел закреплён",
    hintMore: "Подробнее",
    menuImportNotes: "Импорт заметок (CSV)…",
    menuExportNotes: "Экспорт заметок (CSV)",
    importTitle: "Импорт заметок",
    importGo: "Импортировать",
    importWill: "Будет записано: {n} (на карте {on_map}, ещё не найдено {not_found})",
    importDone: "Записано: {n} (на карте {on_map}, ещё не найдено {not_found})",
    importSkipped: "Пропущено: есть ручная заметка — {n}",
    importErrors: "Ошибки: {n}",
    importWarnings: "Замечания: {n}",
    importLine: "строка {line}:",
    csvErr_bad_mac: "это не MAC-адрес",
    csvErr_label_long: "подпись длиннее 40 знаков",
    csvErr_label_control: "подпись — не одна строка обычного текста",
    csvErr_note_long: "заметка длиннее 2000 знаков",
    csvErr_note_control: "заметка — не обычный текст",
    csvErr_empty: "ни подписи, ни заметки",
    csvErr_bad_header: "первая строка должна быть mac;подпись;заметка",
    csvErr_no_header: "файл пуст",
    csvErr_bad_csv: "не закрыты кавычки",
    csvWarn_duplicate: "{mac} ещё раз — строка {first} не используется",
    noteErr_too_big: "Файл больше 2 МБ.",
    exportTitle: "Экспорт заметок",
    exportWill: "В файл войдёт заметок: {n}",
    exportLeftOut: "Не вошло: {n} заметок узлов без MAC (коммутаторы без SNMP, внешняя сеть, группы). В базе они остаются.",
    exportGo: "Скачать",
    menuOrphans: "Заметки без узла ({n})",
    reasonNoOrphans: "нет таких",
    orphansTitle: "Заметки без узла",
    orphansMissing: "Узла нет на карте",
    orphansNotFound: "Устройство ещё не найдено",
    orphansNone: "Все заметки на своих узлах.",
    orphanSince: "нет на карте с {time}",
    orphanImported: "импорт {date}; устройство пока не встречалось",
    noteMoveHere: "Перенести сюда… ▾",
    noteReplaceConfirm: "У этого узла своя заметка. Заменить её?",
    noteErr_target_has_note: "У этого узла своя заметка.",
    noteErr_no_note: "Этой заметки уже нет.",
    nodeWords_sw: "коммутатор {name}",
    nodeWords_host: "устройство {name}",
    nodeWords_bridge: "мост {name}",
    nodeWords_pseudo: "коммутатор без SNMP за {switch} {port}",
    nodeWords_external: "внешняя сеть за {switch} {port}",
    nodeWords_trunk: "устройства за магистралью {switch} {port}",
    nodeWords_offline: "офлайн-группа за {switch} {port}",
    legendTitle: "Легенда",
    legend_switch: "коммутатор (SNMP)",
    legend_pseudo: "коммутатор без SNMP",
    legend_bridge: "мост LLDP",
    legend_external: "внешняя сеть",
    legend_trunk: "устройства за магистралью",
    legend_offline: "офлайн-группа",
    legend_host: "устройство",
    legend_router: "маршрутизатор",
    legendFlag_root: "корень STP",
    legendFlag_loop: "петля на коммутаторе",
    legendFlag_stale: "устройство давно не видно",
    legendLine_lldp: "связь подтверждена LLDP",
    legendLine_fdb: "связь по таблицам MAC",
    legendLine_lacp: "агрегат LACP",
    legendLine_trunk: "транк (LAG)",
    legendLine_guess: "порядок коммутаторов неизвестен — догадка",
    legendLine_ring: "кольцо без объяснения",
    legendLine_blocking: "STP blocking — резервный путь",
    legendLine_loop: "петля",
    legendLine_approximate: "место устройства приблизительное",
    sheetScan: "Скан:",
    sheetExported: "Экспорт:",
    sheetBy: "экспортировал",
    sheetNotesTitle: "Подписи и заметки",
    sheetColName: "Подпись",
    sheetColWhat: "Что это и где",
    sheetColNote: "Заметка",
    sheetTitleDefault: "MoonLan — карта сети",
    menuExportMap: "Экспорт схемы…",
    exportMapTitle: "Экспорт схемы",
    exportFormat: "Формат",
    exportContents: "Состав",
    exportContents_infrastructure: "Инфраструктура: устройства — числом под коммутатором",
    exportContents_all: "Всё, как на карте",
    exportAllPaperHint: "Для экрана: на листе подписи устройств будут нечитаемо мелкими.",
    exportPorts: "Номера портов",
    exportNotes: "Подписи и заметки — на следующих листах",
    exportTitleField: "Заголовок",
    exportPaper: "Лист",
    exportOrientation: "Ориентация",
    exportOrientation_landscape: "Альбомная",
    exportOrientation_portrait: "Книжная",
    exportPdfHint: "В диалоге печати выберите «Сохранить как PDF».",
    exportSettling: "Карта ещё раскладывается — схема будет такой, как на экране сейчас.",
    exportPrint: "Печать…",
    exportDownload: "Скачать",
    menuAbout: "О программе",
    aboutTitle: "О программе",
    aboutVersion: "версия {version}",
    aboutBuild: "сборка {hash}",
    aboutDescription: "Веб-сервис для Linux, который сам строит физическую топологию локальной сети по данным коммутаторов, собранным по SNMP, и показывает её в браузере вживую.",
    aboutPrinciple: "Показывать то, что сообщила сеть, и ясно помечать, что выведено, устарело, приблизительно или неизвестно.",
    aboutMit: "Лицензия MIT: MoonLan можно свободно использовать, копировать, изменять и распространять, в том числе за деньги, если с копией идут уведомление об авторских правах и текст лицензии. Без каких-либо гарантий.",
    aboutShowLicense: "Показать текст лицензии",
    aboutHideLicense: "Скрыть текст лицензии",
    aboutNoLicense: "Рядом с сервисом нет файла LICENSE.",
    aboutRepo: "Репозиторий на GitHub",
    aboutIssues: "Сообщить об ошибке",
    aboutSecurity: "Сообщить об уязвимости",
    aboutChangelog: "Что нового в {version}",
    aboutDocs: "Документация",
    aboutThanks: "Разработка с участием ИИ: создано с помощью {claude} от {anthropic}",
    aboutComponents: "Компоненты",
    aboutInBrowser: "(в браузере)",
    aboutNotInstalled: "не установлен",
    aboutFido2Missing: "не установлен — вход по ключу выключен",
    aboutData: "Данные",
    aboutIeee: "Реестр IEEE",
    aboutIeeeLoaded: "загружен, от {date}",
    aboutIeeeMissing: "не загружен",
    aboutServer: "Сервер",
    aboutOs: "Система",
    aboutUptime: "Работает",
    aboutUptimeSince: "{uptime}, с {time}",
    aboutSignIn: "Вход",
    aboutSignInOn: "включён",
    aboutSignInOff: "выключен — карта открыта всем",
    aboutHttps_own: "свой",
    aboutHttps_proxy: "через прокси",
    aboutHttps_off: "выключен",
    aboutCopy: "Скопировать сведения для отчёта",
    aboutCopied: "сведения для отчёта",
    noteBtn: "Подпись и заметка…",
    noteLabel: "Подпись",
    noteText: "Заметка",
    noteChangedBy: "Изменено: {user}, {time}",
    noteChanged: "Изменено: {time}",
    noteImported: "Импорт, {date}",
    noteCount: "{n} / {max}",
    notePickName: "Взять имя из группы ▾",
    reasonNoGroupNames: "ни у одного устройства группы нет имени",
    noteSave: "Сохранить",
    noteCancel: "Отмена",
    noteDelete: "Удалить",
    noteDeleteConfirm: "Удалить подпись и заметку этого узла?",
    noteErr_label_control: "Подпись — одна строка обычного текста.",
    noteErr_label_long: "Подпись — не длиннее 40 знаков.",
    noteErr_note_control: "Заметка — обычный текст.",
    noteErr_note_long: "Заметка — не длиннее 2000 знаков.",
    noteErr_offline_group: "У офлайн-группы нет своего имени.",
    noteErr_no_node: "Этого узла больше нет на карте.",
    noteErr_not_a_node: "У такого узла не бывает заметки.",
    noteErrOther: "Не сохранено: {code}",
    noteErrNetwork: "Не сохранено: сервер не ответил.",
    reasonOfflineGroup: "офлайн-группа — это то, чего сейчас нет в таблицах",
    reasonTrunkGroup: "у группы за магистралью нет места — подпись описывала бы догадку",
    noteErr_trunk_group: "Группу за магистралью не подписывают: у неё нет места.",
    orphanRetired: "группы за магистралью больше не подписываются",
    unpinBtn: "Открепить узел",
    unpinConfirm: "Открепить «{node}» и вернуть его под раскладку?",
    resetLayoutConfirm:
      "Забыть все сохранённые позиции — для всех? Карта разложится "
      + "заново, а закреплённые узлы потеряют свои места. "
      + "Отменить это будет нельзя.",
    unfreezeBtn: "Разморозить",
    rescanBtn: "Опросить сеть",
    searchPlaceholder: "Поиск: имя, IP, MAC или производитель…",
    switchesHeader: "Коммутаторы",
    searchCount: "{n} из {total}",
    devicesHeader: "Устройства",
    journalTitle: "Журнал событий",
    journalFilters: "Что показывать в журнале",
    journalGroup_all: "Все",
    journalGroup_alarms: "Тревоги",
    journalGroup_devices: "Устройства",
    journalGroup_ping: "Пинг",
    journalGroup_addresses: "Адреса",
    journalGroup_map: "Карта",
    journalGroup_users: "Пользователи",
    journalGroup_settings: "Настройки",
    journalMoreFilters: "Ещё",
    journalMore: "Показать ещё",
    journalNoneInGroup: "Таких событий нет",
    noEvents: "Событий пока нет",
    emptyLine1: "Схема пока пуста.",
    emptyNoConfig: "Файла настроек нет: положите config.yaml в {dir} — образец для копирования: {example}.",
    emptyLine2:
      "Укажите коммутаторы в <code>config.yaml</code> и выберите " +
      "«Опросить сеть» в меню «Действия» (⋯), либо запустите сервис с " +
      "<code>MOONLAN_DEMO=1</code>, чтобы увидеть демо-сеть.",
    scanning: "Идёт опрос сети…",
    scanningShort: "опрос {done}/{total}",
    scanningShortStart: "опрос…",
    scanFailedShort: "сбой {time}",
    serviceOfflineShort: "нет связи",
    arrangePinned: "Закреплено: {n}.",
    scanPrefix: "Опрос: ",
    scanFailed: "Последний опрос не удался: ",
    noData: "Данных пока нет",
    close: "Закрыть",
    searchLabel: "Поиск по карте",
    langSwitch: "Язык интерфейса",
    ev_new_mac: "Новое устройство",
    ev_host_down: "Хост недоступен",
    ev_host_up: "Хост снова в сети",
    ev_alarm_raised: "Тревога поднята",
    ev_alarm_cleared: "Тревога снята",
    name: "Имя",
    ipAddr: "IP-адрес",
    macAddr: "MAC-адрес",
    bridgeMac: "MAC моста",
    switchLabel: "Коммутатор",
    portLabel: "Порт",
    vlan: "VLAN",
    lastReply: "Отвечал",
    firstSeen: "Впервые замечен",
    portsUpTotal: "Порты (активно/всего)",
    descr: "Описание",
    speed: "Скорость",
    pseudoTitle: "Коммутатор без SNMP",
    pseudoKind: "коммутатор без SNMP",
    pseudoHint:
      "За этим портом виден неуправляемый коммутатор или точка доступа " +
      "({n} устройств).",
    devicesBehindPort: "Устройств за портом",
    devicesCount: "{n} (сейчас активно {live})",
    portOnSide: "Порт со стороны {name}",
    linkSource: "Источник",
    srcLldp: "LLDP",
    srcFdb: "таблицы MAC",
    srcBoth: "LLDP и таблицы MAC",
    srcHintLldp:
      "Устройства объявляют друг друга по LLDP: связь и порты с обеих "
      + "сторон — их собственные слова, а не вывод алгоритма.",
    srcHintFdb:
      "Связь выведена из таблиц MAC-адресов. По LLDP устройства друг "
      + "друга не объявляют (LLDP выключен или кадры не доходят), "
      + "поэтому порты — наилучшее предположение.",
    chassisId: "Chassis ID",
    mgmtIp: "Управляющий адрес",
    remotePort: "Порт со стороны соседа",
    capabilities: "Возможности",
    capsUnknown: "не объявлены",
    bridgeHint:
      "LLDP сообщает, что за этим портом стоит мост — коммутатор, "
      + "который MoonLan не опрашивает. В конфигурации его нет; "
      + "устройства за ним показаны через этот узел.",
    bridgeHintShort: "Неопрашиваемый коммутатор, известный по LLDP",
    lldpUnknownHint:
      "Устройство LLDP, которое не объявляет своих возможностей "
      + "(необязательные TLV на нём выключены). Отсутствие признака "
      + "bridge ничего не говорит о том, что это за устройство, поэтому "
      + "своего узла оно не получает и тревог не поднимает — его видно "
      + "в карточке порта.",
    al_unmanaged_bridge_detected: "Неучтённый мост",
    bridgeSharesPortHint:
      "За этим портом отвечают несколько LLDP-устройств — значит, на "
      + "кабеле стоит неуправляемый коммутатор, а они подключены за ним. "
      + "Устройства порта остаются за этим коммутатором: за каким именно "
      + "мостом каждое из них — данных нет.",
    bridgeSharesPortHintShort: "На порту несколько LLDP-устройств — за ним неуправляемый коммутатор",
    lldpLabel: "LLDP",
    lldpUnidentified: "неопознанное устройство LLDP",
    lldpCrowded: "несколько устройств LLDP",
    lldpCrowdedHint:
      "За портом отвечают несколько LLDP-устройств — значит, на кабеле "
      + "стоит неуправляемый коммутатор. Все они настоящие и все "
      + "показаны, но какое именно на кабеле — определить нельзя, "
      + "поэтому связь по этому порту не строится.",
    lldpCrowdedHintShort: "На порту несколько LLDP-устройств, связь по нему не строится",
    portLabelName: "Подпись порта, заданная на коммутаторе (LLDP)",
    andMore: "и ещё {n}",
    sameDevice: "Тот же аппарат, что",
    kind_router: "маршрутизатор",
    kind_access_point: "точка доступа",
    kind_phone: "телефон",
    kind_bridge: "мост",
    kind_repeater: "повторитель",
    kind_station: "оконечное устройство",
    kind_other: "устройство",
    kind_unknown: "неопознанное устройство LLDP",
    nameFromLldpHint:
      "Подпись взята из LLDP: устройство назвало себя само, но адреса "
      + "ему не дала ни одна ARP-таблица, и обратный DNS о нём не знает. "
      + "Маршрутизаторы сознательно не входят в инвентарь хостов.",
    nameFromLldpHintShort: "Имя из LLDP: IP-адрес и DNS-имя неизвестны",
    externalNetwork: "Внешняя сеть",
    portAggregate: "агрегат",
    portMembersUp_one: "участник {up} из {n}",
    portMembersUp_few: "участников {up} из {n}",
    portMembersUp_many: "участников {up} из {n}",
    portMembersUp_other: "участников {up} из {n}",
    portMembersDown: "{down} из {total} не в работе",
    portMemberOf: "участник {lag}",
    portFoldShow: "Показать участников",
    portFoldHide: "Скрыть участников",
    onThisDevice: "На этом устройстве",
    langLabel: "Язык",
    alarmShowOnMap: "На карте",
    alarmNotOnMap: "Устройства сейчас нет на карте",
    hideUnavailable: "Скрыть недоступные элементы меню",
    hideUnavailableHint:
      "Пункты, для которых нужна другая роль, не показываются. "
      + "Выключите, чтобы видеть их серыми, с причиной.",
    menuNoneForRole: "Нет действий для роли «{role}»",
    portAggregateHint:
      "Агрегат, которого коммутатор не называет: bridge-порты его "
      + "участников пропали из dot1dBasePortIfIndex, а таблица MAC транка "
      + "живёт на этом порту. Поднят, пока поднят хотя бы один участник; "
      + "скорость — сумма поднятых участников, трафик, ошибки и дискарды — "
      + "суммы по участникам.",
    externalPort: "внешний аплинк",
    externalHint:
      "Этот порт ведёт наружу — стык с провайдером или аплинк к чужому "
      + "оборудованию (config.uplink_ports). То, что за ним, собрано в "
      + "один узел вместо россыпи устройств, и коммутаторы там не "
      + "поднимают тревог: это граница сети, а не то, что кто-то забыл "
      + "настроить.",
    externalHintShort: "Граница сети: стык с провайдером или чужим оборудованием",
    bridgeAssumedHint:
      "Предположительно мост — это вывод, а не заявление самого "
      + "устройства. Коммутатор не сообщает LLDP-возможности ни одного "
      + "соседа, поэтому пустое поле ни о чём не говорит; мостом "
      + "устройство сочтено потому, что объявило системное имя и "
      + "управляющий адрес. По той же причине тревога по нему — info.",
    bridgeAssumedHintShort: "Мост — предположение: устройство само этого не сообщает",
    routerAddr: "Адрес маршрутизатора (routers:)",
    routerIfaces: "Интерфейсы маршрутизатора",
    routerIfaceOnMap: "на карте",
    routerIfacesUnmet_one: "ещё {n}: не встречался в таблицах MAC коммутаторов",
    routerIfacesUnmet_few: "ещё {n}: не встречались в таблицах MAC коммутаторов",
    routerIfacesUnmet_many: "ещё {n}: не встречались в таблицах MAC коммутаторов",
    routerIfacesUnmet_other: "ещё {n}: не встречались в таблицах MAC коммутаторов",
    uplinkHintChip: "выход наружу?",
    uplinkWhy_public_address: "Устройство за этим портом отвечает по {ip}.",
    uplinkWhy_foreign_subnet:
      "{name} управляется по {ip} — в подсети, которой MoonLan больше "
      + "нигде не видит, и ничего нашего за этим портом не отвечает.",
    uplinkHint:
      "Похоже на выход из сети. Добавьте «{switch}:{port}» в "
      + "uplink_ports в config.yaml — и устройства за этим портом "
      + "соберутся в узел «Внешняя сеть», а тревоги о мостах там "
      + "подниматься не будут.",
    colNoAnswer:
      "Коммутатор не ответил по этому счётчику ({oids}), поэтому в "
      + "колонке \u2014, а не 0. Неизвестно — это не ноль: тревоги по "
      + "такому значению не поднимаются и не снимаются.",
    remembered: "по инвентарю",
    fromSaved: "по сохранённым данным",
    readingFrom: "Показание снято",
    hostFromSavedHint:
      "{switch} не уложился в бюджет опроса, поэтому устройство "
      + "нарисовано там, куда его поместило последнее полученное "
      + "показание, снятое {time}. С тех пор его никто не искал: "
      + "«последний раз виден» выше — это когда его действительно "
      + "нашли, и пока так продолжается, это время не двигается. "
      + "Кабели не переключаются каждые десять минут, поэтому место "
      + "по-прежнему показано, — но копия показания не наблюдение.",
    hostFromSavedHintShort: "Место по показанию от {time}: {switch} не уложился в бюджет опроса",
    rememberedHint:
      "Сейчас MAC виден только на магистральных портах, но в инвентаре "
      + "известен порт, на котором это устройство стоит, — поэтому оно "
      + "показано там, а не угадано на магистрали.",
    rememberedHintShort: "Порт взят из инвентаря: сейчас виден только на магистрали",
    offlineGroupGuessHint:
      "Устройства не найдены в текущих таблицах коммутаторов, а "
      + "показанный порт — магистральный: устройствами их там никогда не "
      + "видели, так что это унаследованная догадка, а не запись о том, "
      + "где их видели в последний раз.",
    offlineGroupGuessHintShort: "Нет в таблицах коммутаторов; порт — унаследованная догадка",
    behindBridge: "За устройством",
    colPartial:
      "Коммутатор отвечал по этому счётчику ({oids}) и замолчал на "
      + "середине таблицы; {filled} порт(ов) дочитано поштучно из "
      + "32-битного счётчика. Там, где всё ещё стоит \u2014, значение "
      + "неизвестно, а не равно нулю.",
    lldpNeighbour: "Сосед по LLDP",
    lldpForwarded: "пересылка LLDP",
    lldpForwardedHint:
      "Эти LLDP-кадры пришли не с кабеля: тот же сосед виден на другом "
      + "порту либо его MAC стоит в таблице коммутатора за другим "
      + "портом. Вероятно, включена пересылка LLDP-кадров. Данные "
      + "ненадёжны и для построения связей не используются.",
    lldpForwardedHintShort: "LLDP-кадры пришли не с кабеля и для связей не используются",
    stpBtn: "STP",
    stpTitle: "Остовное дерево (STP)",
    stpHint:
      "Коммутатор с выключенным STP всё равно отвечает на все объекты "
      + "dot1dStp*: приоритет 0, стоимость 0 и он сам в роли корня. "
      + "Поэтому корень, стоимость и корневой порт показываются только "
      + "там, где дерево доказуемо работает: есть включённые и не "
      + "выключенные порты и реально произошедшее изменение топологии.",
    stpState: "Состояние",
    stpStateOff: "не работает",
    stpStateMember: "участвует",
    stpStateRoot: "корень",
    stpPriority: "Приоритет",
    stpRoot: "Корень",
    stpCost: "Стоимость до корня",
    stpRootPort: "Корневой порт",
    stpChanges: "Изменений топологии",
    stpLastChange: "С последнего",
    stpRootMark: "корень STP",
    stpBlocking: "BLOCKING",
    linkOrderUnknown:
      "Порядок коммутаторов за этим портом установить не удалось: их "
      + "таблицы MAC не видят друг друга, и ни один не сообщает о другом "
      + "по LLDP. Все они нарисованы на ближайшем известном коммутаторе "
      + "— через него они достижимы, но не обязательно в него включены. "
      + "Пунктир означает догадку о порядке, а не измеренный кабель.",
    linkOrderUnknownShort: "Порядок коммутаторов за портом неизвестен, пунктир — догадка",
    linkCycleUnresolved:
      "Эта связь входит в кольцо между опрашиваемыми коммутаторами, в "
      + "котором ни один порт не заблокирован остовным деревом. Одна из "
      + "его связей неверна, а какая именно — из данных не следует, "
      + "поэтому не снято ничего, а помечены все: кольцо, которое не "
      + "удалось объяснить, не должно выглядеть как факт.",
    linkCycleUnresolvedShort: "Кольцо без заблокированного порта: одна из связей неверна",
    linkStpBlocking:
      "Остовное дерево держит порт этой связи в блокировке, и трафика по "
      + "ней нет. Кольцо с заблокированным портом — это то, как выглядит "
      + "исправная сеть с физическим кольцом.",
    switchLinks: "Связи ({n})",
    stpRootless:
      "Отвечают на dot1dStp*, но корня не называют: {switches}. Таблицы "
      + "портов у них настоящие, а объекты, где лежит корень, они не "
      + "реализуют — так делает, например, RouterOS. Мост, участвующий "
      + "в дереве, свой корень знает, поэтому отдельным деревом они не "
      + "считаются и фрагментации не создают.",
    stpBlockingHint:
      "Остовное дерево держит этот порт в состоянии blocking: связь "
      + "есть, но пользовательский трафик через неё не идёт. Это "
      + "резервный путь избыточной пары.",
    stpBlockingHintShort: "STP держит порт в blocking — резервный путь",
    stpVerdictNone: "STP в этой сети не работает",
    stpVerdictSingle: "Единое дерево, корень {root}",
    stpVerdictFragmented: "Дерево фрагментировано: {n} корней",
    stpFragmentedVlanHint:
      "Несколько корней при физически связной сети — не обязательно "
      + "поломка. BPDU нетегированы и обрабатываются в VLAN того "
      + "порта, куда пришли, поэтому сегменты, чьи магистральные порты "
      + "лежат в разных VLAN, законно образуют разные деревья и "
      + "никогда не встречаются. Прежде чем считать это поломкой, "
      + "проверьте принадлежность магистральных портов к VLAN.",
    stpBridgeIdFixed:
      "Этот коммутатор отдаёт Bridge ID с приоритетом в младшем байте, "
      + "тогда как по стандарту он в старшем: его собственное значение "
      + "в 256 раз меньше. MoonLan показывает исправленное — поэтому "
      + "оно отличается от того, что пишет веб-интерфейс коммутатора.",
    al_stp_root_changed: "Смена корня STP",
    al_stp_topology_change: "Изменения топологии STP",
    al_stp_fragmented: "Фрагментация STP",
    al_port_flapping: "Флаппинг порта",
    al_loop_detected: "Петля на порту",
    al_loop_detection_disabled: "Loop Detection выключен",
    colLoop: "Петля",
    loopOk: "норма",
    loopYes: "ПЕТЛЯ",
    loopNoData: "нет данных",
    loopOff: "\u2014",
    loopRawHint:
      "Loop Detection сообщает по этому порту значение {raw}. Для этой "
      + "модели достоверно известно только значение «петли нет», "
      + "поэтому всё остальное считается петлёй \u2014 сырое значение "
      + "попадает в тревогу, и первая же настоящая петля покажет, чем "
      + "она отличается.",
    loopOffHint:
      "Loop Detection на этом порту выключен на самом коммутаторе: "
      + "здесь ничего не отслеживается.",
    loopNoDataHint:
      "Состояние по этому порту не пришло. Это «неизвестно», а не "
      + "«петли нет».",
    loopMark: "ПЕТЛЯ",
    loopDetection: "Loop Detection",
    loopCardOn: "включён, интервал {interval} с, восстановление {recover} с",
    loopCardOff: "выключен на коммутаторе",
    loopCardUnknown: "состояние неизвестно \u2014 коммутатор его не сообщил",
    loopCardLoop: "ПЕТЛЯ на {ports}",
    loopCardUnsupported: "модель не сообщает по SNMP",
    loopCardNotPolled: "данных пока нет \u2014 цикл счётчиков после скана ещё не отработал",
    loopCardPartial: "ответ неполный \u2014 часть портов неизвестна",
    loopUnsupportedHint:
      "Эта модель не отдаёт состояние Loop Detection ни в одной MIB, "
      + "которую MoonLan умеет читать, поэтому о ней не утверждается ни "
      + "«петля есть», ни «петли нет». Её sysObjectID \u2014 {oid}; как "
      + "обойти приватную ветку и добавить профиль в config.yaml, "
      + "написано в README, раздел «Loop Detection».",
    loopUnsupportedHintShort: "Состояние Loop Detection этой модели неизвестно",
    loopProfileHint: "профиль {profile}, опознан по {how}",
    loopHow_sysObjectID: "его sysObjectID",
    loopHow_probe: "пробному опросу MIB",
    stpReason_not_supported: "Коммутатор совсем не отвечает на dot1dStp*.",
    stpReason_foreign_root: "Принял чужой корень ({root}) со стоимостью {cost} — так поступает только мост, который обрабатывает BPDU.",
    stpReason_reports_nothing: "На dot1dStp* отвечает пустым: нулевой Bridge ID, ни одного изменения топологии и ни одного порта вне состояния disabled. Дерево может работать — эта модель не показывает его в BRIDGE-MIB. Проверьте в интерфейсе самого коммутатора.",
    stpReason_no_port_enabled: "Ни у одного порта dot1dStpPortEnable не равен enabled.",
    stpReason_all_disabled: "Все порты в состоянии disabled.",
    stpReason_no_root: "На dot1dStp* отвечает, но не называет корня (назначенный корень {root}, стоимость {cost}). Мост в дереве знает свой корень — себя или другого; этот агент отдаёт таблицу портов, но не значения вокруг неё.",
    stpReason_never_converged: "Дерево ни разу не сошлось: изменений топологии {changes}, с последнего прошло {since} при времени работы {uptime}.",
    stpReason_converged: "Дерево сошлось: изменений топологии {changes}, последнее — {since} назад при времени работы {uptime}.",
    stpReason_root_confirmed: "Корень: соседи ({count}: {neighbours}) следуют за адресом этого коммутатора, значит его нули — нули корня, а не выключенного дерева.",
    stpReasonEmpty: "не задан",
    dataFrom: "Данные от",
    staleSwitchScans: "{n} сканов подряд без полного опроса",
    staleSwitchHint:
      "Коммутатор отвечает, но не завершил полный опрос уже {n} сканов "
      + "подряд, поэтому всё на этой карточке — от {time}. Он доступен, "
      + "и тревога «коммутатор недоступен» по нему не поднимается, — но "
      + "его показания перестали меняться. Бюджет опроса для него мал: "
      + "дайте ему больше времени или свой, более короткий таймаут SNMP, "
      + "чтобы запросы, на которые он не ответит, бросали раньше. См. "
      + "switches: и snmp.host_budget_seconds в config.yaml.",
    staleSwitchHintShort: "Не уложился в бюджет {n} сканов подряд, данные от {time}",
    al_switch_stale: "Данные коммутатора не обновляются",
    ageUnderMinute: "меньше минуты назад",
    ageMinutes: "{n} мин назад",
    ageHours: "{h} ч назад",
    ageHoursMinutes: "{h} ч {n} мин назад",
    rateMeasured:
      "Измерено {when}. С тех пор цикл счётчиков до этого коммутатора не "
      + "добрался — его опрашивает скан, либо он отвечает медленно. "
      + "Значение настоящее, просто не сиюминутное.",
    rateTooOld:
      "Последний раз измерено {when}. Это слишком давно, чтобы "
      + "показывать как скорость, поэтому ячейка пуста, — но порт "
      + "измеряли, чего никогда не скажет порт, который не измеряли ни "
      + "разу. См. stale_rate_hide_minutes в config.yaml.",
    scanningProgress: "Идёт опрос: {done} из {total}",
    scanOverBudgetMark: "\u00b7 не уложились: {n}",
    scanOverBudgetHint:
      "Эти коммутаторы не успели ответить целиком за отведённый бюджет "
      + "опроса, поэтому их часть карты \u2014 с прошлого скана: "
      + "{switches}. Недоступными они не считаются: они отвечают, просто "
      + "медленно, и тревог по ним не поднимается. Время, на которое "
      + "сняты их данные, написано в карточке каждого.",
    serviceOffline: "Нет связи с сервисом · данные от {time}",
    serviceOfflineHint:
      "Страница не получает ответов от MoonLan — возможно, он "
      + "перезапускается или до него пропал маршрут с этой машины. На "
      + "карте последняя пришедшая картина, и она не обновляется. О "
      + "коммутаторах это не говорит ничего: просто их сейчас отсюда не "
      + "опрашивают. Опрос продолжается, и пометка снимется сама.",
    overBudgetHint:
      "Коммутатор не уложился в бюджет опроса, поэтому всё на этой "
      + "карточке \u2014 последнее полученное измерение, снятое {time}. "
      + "Это не то же самое, что «нет ответа»: он отвечает, просто "
      + "слишком медленно, и тревога «коммутатор недоступен» по нему не "
      + "поднимается. Дайте ему больше времени или свой, более короткий "
      + "таймаут SNMP \u2014 см. snmp.host_budget_seconds в config.yaml.",
    overBudgetHintShort: "Не уложился в бюджет опроса, данные от {time}",
    overBudgetUnknownHint:
      "Коммутатор не уложился в бюджет опроса, и бюджет кончился раньше, "
      + "чем пришёл его первый ответ: доступен ли он, неизвестно. Всё на "
      + "этой карточке \u2014 последнее полученное показание, снятое "
      + "{time}. Тревога «коммутатор недоступен» по нему не поднимается и "
      + "не снимается. Дайте ему больше времени: host_budget_seconds в его "
      + "записи switches: в config.yaml.",
    swDownMark: "не отвечает с {time}",
    swRestoredMark: "данные до перезапуска",
    swNeverMark: "нет показания",
    swUnreachableHint:
      "Коммутатор не отвечает по SNMP с {since}. Всё на карточке, его "
      + "связи и устройства за ним \u2014 последнее полное показание, "
      + "снятое {time}: оно остаётся на карте, приглушённое, а не "
      + "пропадает вместе со всей веткой. Пока так, ничто за ним не "
      + "считается увиденным. Тревога «коммутатор недоступен» идёт по "
      + "ответу, а не по карте.",
    swUnreachableHintShort: "Не отвечает с {since}, данные от {time}",
    swRestoredHint:
      "MoonLan перезапускался и с тех пор ещё не опросил этот коммутатор "
      + "полностью. Карточка, его связи и устройства за ним \u2014 "
      + "показание, сохранённое в базе, снятое {time}. Первый полный "
      + "опрос заменит его; до тех пор ничто из него не считается "
      + "увиденным, и тревоги по нему не поднимаются и не снимаются.",
    swRestoredHintShort: "Данные до перезапуска, от {time}",
    swNeverHint:
      "С запуска сервиса ({started}) ни один полный опрос этого "
      + "коммутатора не завершился: {scans} в {budget} с. {answer} "
      + "Показания нет ни в памяти, ни в базе, поэтому узел пустой "
      + "\u2014 адрес и заметка, без портов и связей: их не из чего "
      + "взять. Дайте ему больше времени: host_budget_seconds в его "
      + "записи switches: в config.yaml; столбец «took» в diag --config "
      + "показывает, сколько на самом деле длится полный опрос.",
    swNeverHintShort: "С запуска сервиса ({started}) полный опрос не завершился ни разу: {scans} в {budget} с",
    swNeverScans_one: "{n} скан не уложился",
    swNeverScans_few: "{n} скана не уложились",
    swNeverScans_many: "{n} сканов не уложились",
    swNeverScans_other: "{n} скана не уложились",
    swAnsweredYes: "Он отвечает \u2014 первые запросы прошли, \u2014 просто не успевает закончить.",
    swAnsweredUnknown: "Отвечает ли он вообще, неизвестно: бюджет кончился раньше первого ответа.",
    swNeverDownHint:
      "Коммутатор не отвечает по SNMP с {since}, а полного показания нет "
      + "ни в памяти, ни в базе, поэтому он нарисован пустым: адрес и "
      + "заметка, больше ничего. Тревога «коммутатор недоступен» идёт по "
      + "ответу.",
    swNeverDownHintShort: "Не отвечает с {since}; полного показания нет нигде",
    swNeverPendingHint:
      "Показание этого коммутатора до перезапуска ({started}) не "
      + "сохранилось, а первый скан до него ещё не дошёл. До тех пор узел "
      + "пустой.",
    swNeverPendingHintShort: "Ещё не опрошен с запуска ({started})",
    swPollBudget: "Бюджет опроса",
    swSeenOn: "Виден на",
    byReadingFrom: "по показанию от {time}",
    portFlapping: "флаппинг",
    portFlappingHint:
      "Порт менял состояние линка {n} раз(а) за окно; последний переход "
      + "— {when}. Кабель, разъём, умирающий трансивер — или кто-то "
      + "выдёргивает шнур.",
    lagAggregate: "Агрегат (LACP)",
    portsOf: "Порты {name}",
    lacp: "LACP",
    lagTrunk: "LAG-транк",
    gbps: "Гбит/с",
    mbps: "Мбит/с",
    portsBtn: "Порты",
    portsTitle: "Порты — {name}",
    colPort: "Порт",
    colState: "Состояние",
    colSpeed: "Скорость",
    colIn: "Вх., Мбит/с",
    colOut: "Исх., Мбит/с",
    colErr: "Ошиб/мин",
    colDisc: "Отбр/мин",
    colInShort: "Вх.",
    colOutShort: "Исх.",
    colErrShort: "Ош.",
    colDiscShort: "Отб.",
    errTooltip:
      "Испорченные кадры: плохой кабель или патч-корд, рассогласование "
      + "дуплекса, умирающий трансивер. На исправном оборудовании редки — "
      + "стоит разобраться.",
    discTooltip:
      "Кадры, отброшенные намеренно или из-за нехватки буфера: фильтрация "
      + "VLAN, storm control, всплески трафика. Обычно норма.",
    openPortsLink: "Открыть порты коммутатора",
    alarmsBtn: "Тревоги",
    alarmsTitle: "Тревоги",
    alarmsActive: "Активные",
    alarmsCleared: "Недавно снятые",
    noAlarms: "Нет",
    alarmLevelLabel: "Какие тревоги показывать",
    alarmLevel_all: "Все",
    alarmLevel_warning: "Внимание и выше",
    alarmLevel_critical: "Критичные",
    alarmsHiddenByLevel: "Скрыто фильтром: {n}",
    alarmsShowAll: "Показать все",
    alarmsNoneAtLevel: "Нет тревог выбранного уровня",
    al_host_down: "Хост недоступен",
    al_switch_down: "Коммутатор недоступен",
    al_port_errors: "Ошибки на порту",
    al_port_discards: "Отбрасывания на порту",
    al_port_util: "Высокая загрузка порта",
    al_new_mac: "Новое устройство",
    clearedAt: "снята ",
    durS: "с",
    durM: "м",
    durH: "ч",
    durD: "д",
    monitorBtn: "Наблюдать",
    al_port_hosts_down: "Массовое отключение хостов",
    al_lag_degraded: "Деградация LAG",
    al_port_frame_corruption: "Повреждение кадров",
    suspectMacs: "Подозрение на повреждение кадров: {count}",
    suspectMacsHint:
      "В таблице MAC этого порта есть адреса, отличающиеся от реального "
      + "на несколько бит: коммутатор выучил их из повреждённых кадров.",
    suspectOneHint:
      "Копии одного адреса {mac}{maker} — вероятнее всего, неисправен его "
      + "сетевой адаптер. Проверьте подключение этого устройства через "
      + "другой адаптер.",
    suspectManyHint:
      "Копии нескольких адресов на одном порту — вероятнее кабель, "
      + "патч-корд, порт или неуправляемый коммутатор за ним.",
    corruptionOne: "Копии одного адреса {mac}{maker} — вероятнее всего, неисправен его сетевой адаптер",
    corruptionMany: "Копии нескольких адресов — вероятнее кабель, патч-корд, порт или неуправляемый коммутатор за ним",
    corruptionErrorsIn: "входящих ошибок за {minutes} мин: {n}",
    lagMembersShort: "({active}/{total})",
    clearBtn: "Снять",
    clearConfirm: "Снять эту тревогу?",
    flapChip: "FLAP",
    flapTooltip: "Уведомления приглушены: {n} подъёмов за {h} ч",
    lastRaiseLabel: "последний подъём",
    lastSeenLabel: "Последний раз виден",
    lastArpLabel: "Последняя ARP-запись",
    ipConfirmedLabel: "IP подтверждён (ARP)",
    ipNotConfirmed: "не подтверждён",
    randomMac: "случайный MAC",
    vendorLabel: "Производитель",
    vendor_unregistered: "нет в реестре IEEE",
    vendor_local: "случайный или заданный вручную адрес",
    vendor_group: "групповой адрес",
    vendor_no_registry: "реестр не загружен",
    vendorNoRegistryHint: "Реестра IEEE блоков MAC-адресов на сервере нет. Администратор загружает его там: {command}",
    randomMacHint:
      "Локально администрируемый адрес. Телефоны и ноутбуки меняют его "
      + "для каждой сети, поэтому такие устройства появляются снова и "
      + "снова под новыми MAC.",
    staleButAliveHint:
      "MAC отсутствует в таблицах коммутаторов, но адрес активен: "
      + "устройство могло сменить MAC или подключено за необслуживаемым "
      + "устройством.",
    staleButAliveHintShort: "MAC пропал из таблиц, но адрес отвечает",
    approximate: "приблизительно",
    approximateHint:
      "Расположение приблизительное: MAC виден только на магистральных "
      + "портах — устройство подключено за неопрашиваемым коммутатором. "
      + "Показано на магистрали, через которую его видно.",
    approximateHintShort: "Место приблизительное: виден только на магистрали",
    approximateWhy:
      "Виден на нисходящей магистрали {switch} {port} — на той стороне "
      + "кабеля, что ведёт от корня, поэтому устройство и нарисовано "
      + "за ней.",
    uplinkOnlyHint:
      "Виден только на приходящих портах, точное место неизвестно. MAC "
      + "на аплинке говорит, что устройство по ту сторону кабеля, а не "
      + "за коммутатором, который его увидел, — рисовать тут нечего.",
    uplinkOnlyHintShort: "Виден только на аплинках, место неизвестно",
    uplinkOnlySeenOn: "Виден на",
    ev_ip_released: "IP-адрес освобождён",
    staleHint:
      "MAC-адреса нет в текущих таблицах коммутаторов — устройство " +
      "показано на порту, где оно было замечено в последний раз.",
    unlocatedHeader: "Вне карты",
    goneHeader: "Давно не видны",
    goneSeen: "был {date}",
    goneNoAddress: "{how} · адреса за ним больше нет",
    goneByArp: "в ARP был {time}",
    goneByPing: "отвечал на пинг {time}",
    goneHint:
      "Это устройство никто не видел \u2014 ни таблицы коммутаторов, ни "
      + "ARP, ни пинг \u2014 с {seen}, дольше host_grace_hours. Это "
      + "запись инвентаря, а не узел карты, и она удалится {forget}, "
      + "через host_retention_days после того, как её видели в последний "
      + "раз. Если устройство появится снова, оно будет на карте со своей "
      + "историей.",
    goneHintShort: "Не видели с {seen}. Запись удалится {forget} (host_retention_days)",
    goneKeptHint:
      "Это устройство никто не видел \u2014 ни таблицы коммутаторов, ни "
      + "ARP, ни пинг \u2014 с {seen}, дольше host_grace_hours. Это "
      + "запись инвентаря, а не узел карты; host_retention_days равен 0, "
      + "поэтому она хранится бессрочно.",
    goneKeptHintShort: "Не видели с {seen}. Запись хранится бессрочно (host_retention_days = 0)",
    namedHeader: "Подписанные",
    kindLine_pseudo: "коммутатор без SNMP",
    kindLine_bridge: "мост",
    kindLine_external: "внешняя сеть",
    kindLine_trunk: "за магистралью",
    kindLine_offline: "офлайн-группа",
    exportDevices_one: "{n} устройство",
    exportDevices_few: "{n} устройства",
    exportDevices_many: "{n} устройств",
    exportDevices_other: "{n} устройства",
    unlocatedHint:
      "Устройство известно по ARP, но не найдено на портах опрашиваемых " +
      "коммутаторов — вероятно, находится за маршрутизатором или " +
      "неопрашиваемым коммутатором.",
    unlocatedHintShort: "Известен по ARP, на портах опрашиваемых коммутаторов не найден",
    offMapHint:
      "MAC-адрес давно не появлялся в таблицах коммутаторов; устройство " +
      "остаётся в инвентаре до истечения срока хранения.",
    ev_hosts_purged: "Удалены старые хосты",
    ev_copies_removed: "Убраны искажённые копии",
    evCopies: "{sample}: {count} на {switch} {ports}",
    evAddresses_one: "{n} адрес",
    evAddresses_few: "{n} адреса",
    evAddresses_many: "{n} адресов",
    evAddresses_other: "{n} адреса",
    ev_link_dropped: "Связь снята",
    evLinkEnds: "{a} {a_port} — {b} {b_port} ({source})",
    evLinkSource_fdb: "таблицы MAC",
    evLinkSource_lldp: "LLDP",
    evLinkSource_both: "LLDP и таблицы MAC",
    evLinkWhy_behind: "по LLDP {b} стоит за {behind}, поэтому не может висеть и на {a}",
    evLinkWhy_cycle: "самое слабое звено кольца, где ни один порт не в discarding ({cycle})",
    ev_layout_saved: "Раскладка сохранена",
    ev_layout_cleared: "Раскладка сброшена",
    ev_layout_pinned: "Закреплено",
    ev_layout_released: "Откреплено",
    ev_note_changed: "Заметка",
    ev_note_moved: "Заметка перенесена",
    ev_notes_imported: "Импорт заметок",
    evNotesImported: "записано {written}, пропущено {skipped}, ошибок {errors}",
    evNoteLabel: "подпись: {label}",
    evNoteLabelGone: "подпись убрана",
    evNoteText: "заметка изменена",
    evNoteDeleted: "удалена",
    evNoteMoved: "{from} → {to}",
    evNodes: "{n}: {names}",
    evNodesMore: "{n}: {names} и ещё {more}",
    al_tls_cert_expiring: "Сертификат кончается",
    ev_monitor_on: "Наблюдение включено",
    ev_monitor_off: "Наблюдение выключено",
    evBy: "кто: {user}",
    evConsole: "консоль сервера",
    evMoonlan: "MoonLan",
    noticeOpen: "Вход не настроен — карта открыта всем.",
    noticeOpenHint: "Создать администратора — на сервере:",
    noticeHttp: "Соединение не защищено: пароль и сессия передаются открытым текстом.",
    noticeHttpsAt: "Защищённый адрес: {link}",
    role_viewer: "Наблюдатель",
    role_user: "Пользователь",
    role_admin: "Администратор",
    reasonNeedRole: "нужна роль «{role}»",
    reasonSignInOff: "вход ещё не настроен",
    dragNotSaved: "Не сохранено: двигать закреплённые узлы может роль «{role}»",
    usersBtn: "Пользователи",
    moreBtn: "Действия",
    reasonScanning: "опрос уже идёт",
    logoutBtn: "Выйти",
    userChipHint: "Ваша учётная запись: пароль, второй фактор",
    signInTitle: "Вход в MoonLan",
    signInAgain: "Сеанс закончился. Войдите снова — карта продолжит с того же места.",
    fieldName: "Имя",
    fieldPassword: "Пароль",
    signInBtn: "Войти",
    codeTitle: "Второй фактор",
    codeHint: "Шестизначный код из приложения или с ключа — или один из кодов восстановления.",
    codeHintKey: "Коснитесь ключа — а если он потерян, введите один из кодов восстановления.",
    codeHintKeyOff: "Второй фактор этой учётной записи — ключ, а вход по ключу на этом сервере выключен. Введите один из кодов восстановления или обратитесь к администратору: python -m moonlan.users reset-passkeys <имя>.",
    signInKeyBtn: "Войти с ключом",
    useKeyBtn: "Использовать ключ",
    fieldCode: "Код",
    confirmBtn: "Подтвердить",
    backBtn: "Назад",
    httpSignIn: "Соединение не зашифровано (HTTP): пароль передаётся по сети открытым текстом.",
    httpsSignIn: "Карта работает по HTTPS, и пароль по обычному HTTP не принимается. Войдите по адресу {link}",
    err_https_required: "Пароль по обычному HTTP здесь не принимается. Войдите по защищённому адресу.",
    err_invalid_credentials: "Неверное имя или пароль.",
    err_locked: "Учётная запись заблокирована после неудачных попыток. Повторите через {minutes} мин или попросите администратора снять блокировку.",
    err_too_many_attempts: "Слишком много попыток с этого компьютера. Подождите {seconds} с.",
    err_disabled: "Учётная запись отключена.",
    err_invalid_code: "Неверный код.",
    err_code_used: "Этот код уже использован — дождитесь следующего.",
    err_ticket_expired: "Время на ввод кода вышло. Войдите снова.",
    err_sign_in_off: "Вход не настроен.",
    err_sign_in_required: "Сначала войдите.",
    err_wrong_password: "Неверный пароль.",
    err_too_short: "Не короче 10 символов.",
    err_too_long: "Слишком длинный.",
    err_same_as_name: "Пароль не может совпадать с именем.",
    err_same_as_current: "Новый пароль совпадает с текущим.",
    err_mismatch: "Новые пароли не совпадают.",
    err_no_pending_secret: "Сначала покажите секрет.",
    err_last_admin: "Это последний действующий администратор: без него вход выключится и карта станет открытой для всех. Сначала назначьте администратором кого-то ещё.",
    err_exists: "Это имя уже занято.",
    err_bad_name: "Имя — буквы, цифры, «.», «_» и «-», до 32 символов, без пробелов.",
    err_bad_role: "Нет такой роли.",
    err_unknown: "Нет такой учётной записи.",
    err_other: "Сервер отказал: {error}",
    newPasswordTitle: "Задайте свой пароль",
    newPasswordHint: "Этот пароль был временным. Задайте свой, чтобы продолжить.",
    fieldCurrentPassword: "Текущий пароль",
    fieldNewPassword: "Новый пароль",
    fieldRepeatPassword: "Новый ещё раз",
    passwordRules: "Не короче 10 символов и не совпадает с именем. Важна длина, а не символы: фраза из нескольких слов — хороший пароль.",
    saveBtn: "Сохранить",
    passwordChanged: "Пароль изменён. Других сеансов этой учётной записи закрыто: {n}.",
    totpTitle: "Второй фактор (TOTP)",
    totpRequired: "Администратору нужен второй фактор — до всего остального.",
    totpHttp: "По HTTP секрет передаётся по сети открытым текстом. Надёжнее привязать его на сервере — {command} — или по HTTPS.",
    totpBoundOnServer: "Уже привязали на сервере? Выйдите и войдите снова с кодом.",
    showSecretBtn: "Показать секрет",
    totpScanHint: "Отсканируйте QR-код приложением-аутентификатором или введите секрет вручную; для аппаратного ключа — строка otpauth.",
    totpSecretLabel: "Секрет",
    totpUriLabel: "Строка otpauth",
    qrUnavailable: "QR-код не нарисовался. Введите секрет вручную.",
    totpQrLabel: "QR-код секрета",
    totpConfirmHint: "Затем — код, который оно показывает сейчас, и свой пароль.",
    bindBtn: "Привязать",
    recoveryTitle: "Коды восстановления",
    recoveryHint: "Каждый работает один раз вместо кода из приложения — на случай потерянного телефона или ключа. Запишите или распечатайте их сейчас: больше они не покажутся.",
    recoveryDoneBtn: "Коды сохранены",
    copyBtn: "Копировать",
    accountTitle: "Учётная запись",
    accountRole: "Роль",
    accountTotp: "Второй фактор",
    totpOn: "включён",
    totpOff: "выключен",
    recoveryLeft: "кодов восстановления осталось: {n}",
    changePasswordBtn: "Сменить пароль",
    bindTotpBtn: "Включить TOTP",
    rebindTotpBtn: "Перепривязать TOTP",
    rebindHint: "Новый секрет и новые коды восстановления; старые перестают работать, когда подтверждён код нового секрета.",
    accountKeys: "Ключи",
    keysNone: "нет",
    keyPasswordlessShort: "без пароля",
    keySecondShort: "после пароля",
    keyUnconfirmed: "вход без пароля не подтверждён ключом — удалите ключ и добавьте заново",
    keyAddedOn: "добавлен {date}",
    keyUsedOn: "последний вход {date}",
    keyNeverUsed: "ещё не использовался",
    addKeyBtn: "Добавить ключ",
    keyAddTitle: "Добавить ключ",
    keyAddHint: "Аппаратный ключ или passkey телефона либо компьютера. Сначала пароль, потом коснитесь ключа, когда браузер попросит.",
    fieldKeyLabel: "Название, чтобы отличать от других",
    keyLabelPlaceholder: "например, синий ключ",
    keyPasswordless: "Входить этим ключом без пароля",
    keyPasswordlessHint: "Тогда ключ должен сохранить вход у себя и спрашивать PIN или палец; если PIN не задан, Windows или браузер предложат его создать. Без галочки он — второй фактор после пароля.",
    keyAdded: "Ключ «{label}» добавлен.",
    totpOrKey: "Или ключ вместо TOTP:",
    passkeyWhy_insecure: "Страница открыта не по HTTPS: браузеры дают ключи только защищённой странице.",
    passkeyWhy_elsewhere: "Ключи работают по адресу {link} — к нему они привязаны.",
    passkeyWhy_no_public_url: "У сервера не задан публичный адрес (listen.public_url): ключи выключены.",
    passkeyWhy_public_url_ip: "Публичный адрес сервера — IP; ключ привязывается к имени хоста, не к IP.",
    passkeyWhy_public_url_http: "Публичный адрес сервера — обычный http; ключам нужен HTTPS.",
    passkeyWhy_no_fido2: "На сервере нет пакета fido2: ключи выключены (docs/OPERATIONS.md).",
    passkeyWhy_no_webauthn: "Этот браузер не умеет работать с ключами (нет WebAuthn).",
    keyErr_NotAllowedError: "Ключ не ответил: отменено, вышло время или ключа не коснулись.",
    keyErr_InvalidStateError: "Этот ключ уже добавлен к вашей учётной записи.",
    keyErr_SecurityError: "Браузер отказал: адрес страницы не тот, к которому привязаны ключи, или её сертификат не доверенный.",
    keyErr_NotSupportedError: "Ключ не поддерживает ни одного алгоритма, который принимает MoonLan.",
    keyErr_AbortError: "Отменено.",
    keyErr_ConstraintError: "Ключ не может сделать то, что просят (PIN или хранить вход в себе).",
    keyErr_other: "Ошибка ключа или браузера: {error}",
    keyErr_certificate: "Браузер не доверяет сертификату сайта и отключает ключи на такой странице. Установите корневой сертификат на этот компьютер — см. docs/HTTPS.md.",
    keyErr_signIn: "Ключ не ответил: отменено, вышло время — или на ключе нет записи для этого сайта, потому что он добавлен вторым фактором. Тогда войдите паролем, а затем ключом.",
    err_passkeys_off: "Вход по ключу на этом сервере выключен.",
    err_challenge_expired: "Запрос устарел (пять минут) или уже использован. Попробуйте снова.",
    err_key_refused: "Сервер не принял ответ ключа.",
    err_too_many_keys: "Не больше десяти ключей. Сначала удалите один.",
    err_key_exists: "Этот ключ уже добавлен.",
    err_cannot_passwordless: "Этот ключ не может входить без пароля: не хранит записи, кончилась память или не задан PIN. Снимите галочку «Входить этим ключом без пароля» — и он будет вторым фактором после пароля.",
    keyErr_addPasswordless: "Ключ не сохранил вход: отменено, вышло время — или он не может входить без пароля (не хранит записи, нет места, не задан PIN). Снимите галочку «Входить этим ключом без пароля» — и он будет вторым фактором после пароля.",
    err_no_user_verification: "Ключ не спросил PIN или палец. Для входа без пароля это нужно — или войдите с паролем и используйте ключ после него.",
    err_key_unknown: "Этот ключ не добавлен ни к одной учётной записи здесь.",
    err_key_second_only: "Этот ключ добавлен только для входа после пароля. Сначала введите пароль.",
    err_no_keys: "У этой учётной записи нет ключей.",
    al_passkey_clone_suspected: "Ключ, возможно, скопирован",
    opt_en: "English",
    opt_ru: "Русский",
    set_notifications_language: "Язык уведомлений",
    setHint_notifications_language: "Язык сообщений общим получателям и в syslog, а также личных подписок, оставленных как у общих.",
    setErrChoice: "Нет среди вариантов",
    myLang: "Язык уведомлений",
    myLangShared: "как в общих",
    myErr_bad_lang: "На этом языке уведомления не пишутся",
    ev_user_passkey_added: "Ключ добавлен",
    ev_user_passkey_removed: "Ключ удалён",
    ev_user_passkeys_reset: "Ключи сброшены",
    ev_passkey_clone_suspected: "Ключ, возможно, скопирован",
    "evMethod_password": "пароль",
    "evMethod_password+totp": "пароль и TOTP",
    "evMethod_password+passkey": "пароль и ключ",
    "evMethod_passkey": "ключ",
    usersTitle: "Пользователи",
    addBtn: "Добавить",
    userCreated: "{name}: временный пароль {password} — передайте его один раз; при первом входе человек задаст свой.",
    userNewPassword: "{name}: новый временный пароль {password}",
    stateActive: "активна",
    stateDisabled: "отключена",
    stateLocked: "заблокирована до {time}",
    stateMustChange: "новый пароль при входе",
    userTotpOn: "TOTP вкл.",
    userTotpOff: "без TOTP",
    userTotpAdminMissing: "без второго фактора — привяжет при следующем входе",
    userKeys: "ключей: {n}",
    userLastLogin: "последний вход {time}",
    userNever: "входов не было",
    userSessions: "сеансов: {n}",
    userYou: "вы",
    actNewPassword: "Новый пароль",
    actResetTotp: "Сбросить TOTP",
    actResetKeys: "Сбросить ключи",
    actRemoveKey: "Удалить",
    userMenuHint: "Действия с пользователем",
    userMenuFor: "Действия с {name}",
    reasonYourAccount: "это ваша учётная запись",
    reasonLastAdmin: "последний администратор",
    reasonNoTotp: "TOTP не включён",
    reasonNoKeys: "ключей нет",
    reasonNoSessions: "сеансов нет",
    reasonNotLocked: "не заблокирована",
    actUnlock: "Снять блокировку",
    actSignOut: "Завершить сеансы",
    actDisable: "Отключить",
    actEnable: "Включить",
    actDelete: "Удалить",
    confirmDelete: "Удалить {name} насовсем?",
    confirmDisable: "Отключить {name}? Сеансы будут закрыты.",
    confirmResetTotp: "Убрать у {name} второй фактор и коды восстановления?",
    confirmResetKeys: "Удалить все ключи {name}? Сеансы будут закрыты; администратор без TOTP привяжет новый второй фактор при следующем входе.",
    confirmRemoveKey: "Удалить ключ «{label}» у {name}? Сеансы будут закрыты.",
    confirmRemoveOwnKey: "Удалить ключ «{label}»? Остальные ваши сеансы будут закрыты.",
    keyRemoved: "Ключ удалён. Закрыто других сеансов: {n}.",
    err_last_factor: "Это последний второй фактор администратора. Сначала привяжите TOTP или добавьте ещё ключ — а если потеряны все ключи, сбросьте их.",
    err_unknown_key: "Такого ключа нет.",
    confirmNewPassword: "Выдать {name} новый временный пароль? Сеансы будут закрыты.",
    usersDone: "Готово.",
    ev_login: "Вход",
    ev_logout: "Выход",
    ev_account_locked: "Учётная запись заблокирована",
    ev_user_added: "Учётная запись создана",
    ev_user_role: "Роль изменена",
    ev_user_password: "Пароль изменён",
    ev_user_disabled: "Учётная запись отключена",
    ev_user_enabled: "Учётная запись включена",
    ev_user_totp_reset: "Второй фактор сброшен",
    ev_user_totp_enabled: "Второй фактор привязан",
    ev_user_unlocked: "Блокировка снята",
    ev_user_sessions_closed: "Сеансы завершены",
    ev_user_deleted: "Учётная запись удалена",
    evTemporary: "временный пароль",
    evRecoveryUsed: "по коду восстановления, осталось {n}",
    evLockedFor: "на {n} мин",
    offlineGroup: "Офлайн",
    offlineGroupTitle: "Офлайн-устройства · {n}",
    offlineGroupHint:
      "Устройства не найдены в текущих таблицах коммутаторов; показаны "
      + "на порту, где были замечены в последний раз.",
    trunkGroup: "За магистралью",
    trunkGroupTitle: "За магистралью · {n}",
    trunkGroupHint:
      "Видно через магистраль {switch} {port}. Точное место "
      + "неизвестно: устройства где-то за этим кабелем.",
    trunkGroupSilent: "Из них не отвечают",
    // My notifications (v0.8.4)
    setSection_mine: "Мои уведомления",
    myNoSignIn: "Личные уведомления — у учётных записей; вход не настроен.",
    myUnavailable: "Не удалось прочитать ваши уведомления.",
    mySavedNotWorking: "Подписка сохранена, но не работает.",
    myConfirmedOn: "подтверждён {date}",
    myConnectedOn: "Подключён {date}.",
    myReceive: "Получать",
    myChange: "Изменить",
    myRemove: "Удалить",
    myDisconnect: "Отключить",
    confirmMyEmailRemove: "Удалить ваш адрес из уведомлений?",
    confirmMyTelegramRemove: "Отключить Telegram от ваших уведомлений?",
    myAddress: "Ваш адрес email",
    myNewAddress: "Новый адрес — нынешний работает, пока новый не подтверждён",
    mySendCode: "Отправить код",
    myCodeSent: "Код отправлен на {address}, действует до {time}.",
    myConfirm: "Подтвердить",
    mySendAgain: "Отправить новый код",
    myEmailConfirmed: "Адрес подтверждён.",
    myConnectTelegram: "Подключить Telegram",
    myNewLink: "Получить новую ссылку",
    myTryAgain: "Попробовать снова",
    myLinkHint: "Откройте ссылку — или отсканируйте код телефоном — и нажмите «Start» в чате с ботом.",
    myQrLabel: "QR-код ссылки на бота",
    myLinkUntil: "Ссылка действует один раз, до {time}. Страница сама скажет, когда подключится.",
    myLinkElsewhere: "Ссылка уже выдана — в другом окне или до перезагрузки страницы.",
    myLinkGroup: "Ссылку открыли в группе. Откройте её в личном чате с ботом: тревоги одного человека не уходят в общий чат.",
    myLinkExpired: "Ссылка устарела, получите новую.",
    myBotBusy: "Бот MoonLan используется другой программой (webhook или опрос) — подключение по ссылке невозможно; нужен отдельный бот для MoonLan (это делает администратор), пока используйте email.",
    myTelegramConnected: "Telegram подключён.",
    myTestSent: "Тест отправлен.",
    myWhichAlarms: "Какие тревоги",
    myAsTable: "как в общей таблице",
    myOwnChoice: "свой выбор",
    myBackToTable: "вернуть как в общей таблице",
    myErr_too_soon: "Не так часто — снова можно в {time}.",
    myErr_too_many_codes: "Не больше пяти кодов в час — снова можно в {time}.",
    myErr_wrong_code: "Код не тот. Осталось попыток: {n}.",
    myErr_code_expired: "Код устарел — отправьте новый.",
    myErr_code_burned: "Пять неверных попыток: код сгорел — отправьте новый.",
    myErr_no_code: "Кода нет — отправьте новый.",
    myErr_bad_address: "Это не адрес email.",
    myErr_send_failed: "Отправить не удалось — причина в логе службы.",
    myErr_telegram_unavailable: "Telegram не отвечает серверу.",
    myErr_demo: "В демо-режиме ничего не уходит наружу.",
    myErr_no_subscription: "Не подключено.",
    myErr_bad_request: "Сервер не понял запрос.",
    myErr_bad_alarm_types: "Страница назвала вид тревоги, которого сервер не знает, — перезагрузите её.",
    userNotifies: "Личные уведомления: {channel}",
    actRemoveNotifications: "Отключить уведомления",
    reasonNoNotifications: "личных уведомлений нет",
    confirmRemoveNotifications: "Отключить личные уведомления {name}? Подписки удалятся; заново подключить их сможет только сам человек.",
    ev_subscription_added: "Уведомления подключены",
    ev_subscription_removed: "Уведомления удалены",
    ev_user_notifications_removed: "Уведомления отключены",
    // Settings (v0.8.4)
    menuSettings: "Настройки",
    settingsTitle: "Настройки",
    setSection_map: "Карта и инвентарь",
    setSection_polling: "Опрос",
    setSection_thresholds: "Пороги тревог",
    setSection_channels: "Тревоги и каналы",
    setSection_recipients: "Общие получатели",
    setAdminOnly: "Изменять может администратор.",
    setAdminHidden: "Разделы, которые меняет только администратор, скрыты (настройка «{setting}»).",
    setUnsaved: "не сохранено",
    setSave: "Сохранить",
    setSaved: "Сохранено.",
    setReset: "Сбросить",
    setDefault: "по умолчанию: {value}",
    setChangedBy: "изменил(а) {user}, {time}",
    setChangedAt: "изменено {time}",
    setMovedAt: "перенесено из config.yaml, {time}",
    setScanNow: "Опросить сеть сейчас?",
    setScanNowBtn: "Опросить",
    confirmDiscardSettings: "Часть настроек не сохранена. Закрыть без сохранения?",
    applies_now: "применится сразу",
    applies_next_scan: "применится со следующего опроса",
    applies_next_cycle: "применится со следующего цикла пинга или счётчиков",
    applies_next_cleanup: "применится при следующей чистке (раз в сутки)",
    unit_devices: "устр.",
    unit_hours: "ч",
    unit_days: "дн.",
    unit_minutes: "мин",
    unit_seconds: "с",
    unit_scans: "опросов",
    unit_cycles: "циклов",
    unit_percent: "%",
    unit_per_minute: "в мин",
    unit_bits: "бит",
    unit_addresses: "адресов",
    unit_changes: "изменений",
    unit_transitions: "переходов",
    unit_raises: "подъёмов",
    valOn: "вкл.",
    valOff: "выкл.",
    ch_email: "Email",
    ch_telegram: "Telegram",
    ch_syslog: "syslog",
    setAlarmType: "Тревога",
    channelNotSet: "не настроен в config.yaml",
    channelWhy_off: "Не включён в config.yaml (enabled: false).",
    channelWhy_no_server: "В config.yaml не указан почтовый сервер (smtp_host).",
    channelWhy_no_token: "В config.yaml нет токена бота (bot_token).",
    setRecipientsHidden: "{n} — кого именно, видит администратор.",
    setNobody: "Пока никого.",
    setAdd: "Добавить",
    setRemove: "Убрать",
    setRemoveAddress: "Убрать {address}",
    setEmailPlaceholder: "name@example.org",
    setChatPlaceholder: "123456789 или @канал",
    setTest: "Отправить тест",
    setNoRecipients: "Отправлять некому.",
    setSaveFirst: "Сначала сохраните список: тест уходит по сохранённому.",
    setTestSent: "Тест отправлен: {sent}.",
    setTestFailed: "Тест отправлен: {sent}; не дошло: {failed} — подробности в логе службы.",
    setErrRange: "От {min} до {max}.",
    setErrType_int: "Нужно целое число.",
    setErrType_float: "Нужно число.",
    setErrType_bool: "Включено или выключено.",
    setErrType_list: "Нужен список адресов.",
    setErrType_table: "Таблица заполнена неверно.",
    setErrEmail: "«{value}» — не адрес email.",
    setErrChatId: "«{value}» — не чат: нужно число или @канал.",
    setErrTooMany: "Не больше {max}.",
    setErrChannel: "Нет канала «{value}».",
    setErrAlarmType: "Нет вида тревоги «{value}».",
    setErrUnknown: "Эта страница не знает такого параметра.",
    ev_settings_changed: "Настройки",
    ev_settings_moved: "Настройки из config.yaml",
    evSettingReset: "(по умолчанию)",
    evAddressCount: "адресов {from} → {to}",
    evAddressTotal: "адресов: {n}",
    set_unmanaged_threshold: "Коммутатор без SNMP: устройств на порту больше",
    setHint_unmanaged_threshold: "Если за одним портом больше стольких устройств, они рисуются под узлом «коммутатор без SNMP». 0 — никогда.",
    set_offline_group_threshold: "Порог офлайн-группы",
    setHint_offline_group_threshold: "Начиная со стольких офлайн-устройств на одном порту, они собираются под узлом «Офлайн · N». 0 — не группировать; на карте устройства остаются в любом случае.",
    set_trunk_group_threshold: "Порог группы за магистралью",
    setHint_trunk_group_threshold: "Начиная со стольких устройств, видимых только через одну магистраль, они рисуются одним узлом «За магистралью · N». 0 — не группировать.",
    set_host_grace_hours: "Устройство держится на карте",
    setHint_host_grace_hours: "Сколько устройство остаётся на карте после того, как его MAC пропал из таблиц коммутаторов. Тихие устройства не должны мигать.",
    set_host_retention_days: "Устройство хранится в базе",
    setHint_host_retention_days: "Не замеченное столько времени устройство удаляется из базы. 0 — никогда.",
    set_journal_keep_days: "Журнал хранится",
    setHint_journal_keep_days: "События старше удаляются при ежедневной чистке. 0 — бессрочно.",
    set_journal_ping_keep_days: "События пинга хранятся",
    setHint_journal_ping_keep_days: "Устройство ответило и пропало: девять событий из десяти, и через месяц они ценны меньше всех. 0 — как остальной журнал.",
    set_layout_keep_days: "Сохранённая позиция хранится",
    setHint_layout_keep_days: "Позиция забывается, только если она старше этого срока и её узла больше нет на карте.",
    set_ip_confirm_hours: "Адрес без подтверждения ARP освобождается через",
    setHint_ip_confirm_hours: "Устройство, пропавшее из таблиц коммутаторов, отдаёт IP, если ни одна таблица ARP столько времени его не подтверждала: адресом может владеть уже другое устройство. 0 — никогда.",
    set_new_host_confirm_scans: "Опросов до подтверждения нового устройства",
    setHint_new_host_confirm_scans: "Новый MAC становится устройством после стольких опросов; известный ARP по IP принимается сразу. Повреждённые кадры порождают адреса-однодневки.",
    set_stale_rate_hide_minutes: "Устаревшая скорость порта скрывается через",
    setHint_stale_rate_hide_minutes: "Измеренная скорость показывается приглушённо, с возрастом, до этого срока; потом ячейка пустеет.",
    set_stale_switch_scans: "Сканов до «данные не обновляются»",
    setHint_stale_switch_scans: "Сколько сканов подряд коммутатор может не уложиться в бюджет опроса, прежде чем об этом скажет карточка и поднимется switch_stale.",
    set_monitored_by_default: "Наблюдать за всеми устройствами",
    setHint_monitored_by_default: "Включено — host_down поднимается по каждому устройству, а не только по отмеченным «Наблюдать».",
    set_filter_suspect_macs: "Скрывать искажённые копии MAC-адресов",
    setHint_filter_suspect_macs: "Адреса, похожие на искажённые копии настоящего, не попадают на карту. Выключено — рисуются, чтобы увидеть повреждение.",
    set_place_trunk_only_hosts: "Размещать устройства, видимые только на магистралях",
    setHint_place_trunk_only_hosts: "MAC, который ни один коммутатор не видит на пользовательском порту, рисуется на магистрали с лучшим основанием, с пометкой «приблизительно». Выключено — не показывается.",
    set_scan_interval_minutes: "Опрашивать сеть каждые",
    setHint_scan_interval_minutes: "Опрос коммутаторов по SNMP: карта, устройства, связи. 0 — только по запросу (меню «Действия»).",
    set_ping_interval_seconds: "Пинговать каждые",
    setHint_ping_interval_seconds: "Пинг устройств и коммутаторов: кто отвечает.",
    set_counters_interval_seconds: "Читать счётчики портов каждые",
    setHint_counters_interval_seconds: "Трафик, ошибки и отбрасывания каждого порта.",
    set_thresholds_errors_per_minute: "Ошибки на порту",
    setHint_thresholds_errors_per_minute: "port_errors: повреждённых кадров в минуту, на приём и передачу, вместе с долей ниже.",
    set_thresholds_error_ratio_percent: "…и от всех кадров не меньше",
    setHint_thresholds_error_ratio_percent: "Для port_errors ошибки должны составлять ещё и не меньше этой доли всех кадров: у нагруженного порта их бывает несколько.",
    set_thresholds_discards_per_minute: "Отбрасывания на порту",
    setHint_thresholds_discards_per_minute: "port_discards (info, syslog): обычно штатная фильтрация — правила VLAN, storm control, всплески.",
    set_thresholds_port_utilization_percent: "Загрузка порта",
    setHint_thresholds_port_utilization_percent: "port_util: доля скорости линка (для LAG — суммарной).",
    set_thresholds_port_alarm_cycles: "Циклов до поднятия и снятия",
    setHint_thresholds_port_alarm_cycles: "Сколько циклов счётчиков подряд значение выше или ниже порога, прежде чем тревога порта поднимется или снимется.",
    set_thresholds_mass_down_hosts: "Массовое отключение: устройств одного порта",
    setHint_thresholds_mass_down_hosts: "port_hosts_down: столько устройств одного порта замолчали за один цикл пинга. 0 — выключено.",
    set_thresholds_corruption_hamming_bits: "Искажённая копия: отличие в битах",
    setHint_thresholds_corruption_hamming_bits: "На сколько бит MAC может отличаться от настоящего на том же коммутаторе, чтобы считаться его искажённой копией.",
    set_thresholds_corruption_macs_threshold: "Искажённых копий для тревоги",
    setHint_thresholds_corruption_macs_threshold: "Сколько копий на одном порту за окно подавления поднимают port_frame_corruption.",
    set_thresholds_stp_changes_per_cycle: "Изменений топологии STP за опрос",
    setHint_thresholds_stp_changes_per_cycle: "stp_topology_change: больше стольких изменений между двумя опросами у коммутатора с работающим деревом.",
    set_thresholds_flaps_per_window: "Флаппинг порта: переходов линка",
    setHint_thresholds_flaps_per_window: "port_flapping: столько переходов состояния линка за окно ниже. 0 — выключено.",
    set_thresholds_flap_window_minutes: "…за",
    setHint_thresholds_flap_window_minutes: "Окно, за которое считаются переходы порта.",
    set_notifications_cooldown_seconds: "Та же тревога снова не раньше чем через",
    setHint_notifications_cooldown_seconds: "Та же тревога о том же объекте не отправляется повторно в течение этого времени. Для всех получателей — общих и личных.",
    set_notifications_flap_count: "Подавление: подъёмов",
    setHint_notifications_flap_count: "Столько подъёмов одного объекта за окно ниже глушат его уведомления. Тревоги при этом сохраняются. 0 — без подавления.",
    set_notifications_flap_window_seconds: "…за",
    setHint_notifications_flap_window_seconds: "Окно, за которое считаются подъёмы.",
    set_notifications_flap_quiet_seconds: "…и глушат до тишины в течение",
    setHint_notifications_flap_quiet_seconds: "Заглушённый объект снова слышно после стольких секунд без подъёмов.",
    set_alarm_notify: "Тревоги по каналам",
    setHint_alarm_notify: "Какие виды тревог в какой канал уходят общим получателям. Канал, не настроенный в config.yaml, ничего не отправляет. Личные уведомления следуют этой таблице, пока владелец не выберет своё.",
    set_notifications_email_mail_to: "Email",
    setHint_notifications_email_mail_to: "Все виды тревог, которые таблица отправляет в email, приходят на эти адреса.",
    set_notifications_telegram_chat_ids: "Чаты Telegram",
    setHint_notifications_telegram_chat_ids: "Все виды тревог, которые таблица отправляет в Telegram, приходят в эти чаты: chat_id (у группы — отрицательный) или @канал.",
  },
};
