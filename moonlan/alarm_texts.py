"""The words of the alarms, as keys and parameters (v0.8.15).

The alarm engine used to build its texts as finished English strings,
and the one string went everywhere: alarms.message, the journal, the
log and every notification. A notification could therefore never be
in another language or name a device by what the notes call it.

Now a text is a `Text(key, **params)`: a key of the catalogue below and
the values it is built from. The devices and switches among them are
references (`Device`, `Switch`, a list of devices as `Devices`), not
finished names, so one Text is written two ways:

- `plain()` — English with bare addresses, byte for byte the words the
  engine wrote before. It goes to alarms.message, the journal and the
  log, and nothing there changes. A Text is a str whose value is its
  plain() form, so everything that stores, compares or logs the text
  goes on seeing the same string;
- `render(lang, names)` — for a notification, in its language, with
  `names(ref)` naming the references (None — as in plain()).

Template fields are str.format fields with conversions of this module's
own: !w a moment ("2026-11-30 14:05"), !S a moment with seconds, !T the
time of day or "?" for none, !D a date, !W a configured window ("2h",
"10m"), !H how long something held ("1 m 12 s"). A format spec of
"#one|few|many" writes the number with the word in its plural form
("#one|other" in English). In a notification !w, !S and !T all write
the moment by when(), without the seconds (v0.8.17). A Text among the
parameters is written in the same language as the one holding it.

`compose()` puts a notification together (v0.8.15): the head line with
the title of the type, the line of what it is about — a switch, its
port, an aggregate, a device, a bridge, by the names a notification
uses — and the text, with how long the alarm lasted when it clears.

A notification's text (v0.8.16) is written with `notice=True`: a key
with words of its own in NOTICE_EN / NOTICE_RU takes them — they do not
name again what the second line already says — and a moment is said
the way people say it, "at 08:55" today, "on 1 Dec at 08:55" this year
(when()). A device known by its MAC alone is written by the address the
inventory has for it (`Address`).

Layer 0: nothing here reads the running service.
"""

from __future__ import annotations

import string
import time
from dataclasses import dataclass
from typing import Callable

# How a notification names a reference; None — as plain() does
Names = Callable[[object], "str | None"]


@dataclass(frozen=True)
class Device:
    """A device: its MAC and address, and `plain` — the label the
    engine wrote for it (its DNS name, else its address, else the MAC)"""

    mac: str
    ip: str = ""
    plain: str = ""

    def __str__(self) -> str:
        return self.plain or self.ip or self.mac


@dataclass(frozen=True)
class Switch:
    """A switch by its address; `plain` — how the engine wrote it"""

    ip: str
    plain: str = ""

    def __str__(self) -> str:
        return self.plain or self.ip


@dataclass(frozen=True)
class Devices:
    """A list of devices: the first LIST_SHOWN of them, then "…" """

    items: tuple[Device, ...]

    def __len__(self) -> int:
        return len(self.items)

    def __str__(self) -> str:
        return written_list([str(d) for d in self.items])


@dataclass(frozen=True)
class Port:
    """A switch's port; names() of it is the label of what is drawn
    on it (a note) or the port's own description, None for neither"""

    ip: str
    port: str


@dataclass(frozen=True)
class Lag:
    """An aggregate by its members ("Gi0/1+Gi0/2"); names() of it is
    the switch's own number of the group, None where it gave none"""

    ip: str
    members: str


@dataclass(frozen=True)
class Bridge:
    """A neighbour by its chassis id; names() of it — its LLDP name or
    a note's label"""

    chassis: str

    def __str__(self) -> str:
        return self.chassis


@dataclass(frozen=True)
class Address:
    """The address of a device known here by its MAC alone (v0.8.16):
    names() of it is the IP the inventory has for that MAC, None for
    none. A notification writes the device by it, the MAC only when no
    address is known at all."""

    mac: str


LIST_SHOWN = 5


def written_list(names: list[str]) -> str:
    return ", ".join(names[:LIST_SHOWN]) + (" …" if len(names) > LIST_SHOWN else "")


# ---------- the catalogue ----------

EN: dict[str, str] = {
    # host_down
    "host_down.raise": "{device} has not answered ping since {since!w}",
    "host_down.clear": "{device} answers ping again",
    "host_down.removed": "host removed from the inventory",
    # port_hosts_down
    "port_hosts_down.raise": (
        "{devices} devices went silent at once at {at!w}; still silent: "
        "{count} of {devices}: {silent}"
    ),
    "port_hosts_down.clear": "{answering} of {devices} devices answer again",
    # switch_down
    "switch_down.raise": "{switch} has not answered SNMP since {since!w}",
    "switch_down.clear": "SNMP polling restored",
    # switch_stale
    "switch_stale.raise": "{head}. {tail}",
    "switch_stale.since_poll": (
        "{switch} {did} finished a full poll since {at!w}; the map shows {shown}"
    ),
    "switch_stale.since_start": (
        "{switch} {did} finished a full poll since the service started at "
        "{at!w}; the map shows an empty node"
    ),
    "switch_stale.did_not": "has not",
    "switch_stale.did_answer": "has answered but not",
    "switch_stale.shown_saved": "the reading of that poll saved before the restart",
    "switch_stale.shown_run": "that poll, made by this run of the service",
    "switch_stale.tail_unknown": (
        "The budget ran out before its first answer came back, so whether "
        "it is reachable is not known — give it more time to tell"
    ),
    "switch_stale.tail_reachable": (
        "It is reachable — this is a poll budget too small for it, not a "
        "switch that is down"
    ),
    "switch_stale.unlisted": "no longer in switches:",
    "switch_stale.silent": (
        "it stopped answering — switch_down follows it from the second "
        "missed poll"
    ),
    "switch_stale.polled": "a full poll finished again",
    # port counters
    "port_discards.raise": (
        "{discards:.0f} discards per minute (in: {in_rate:.0f}, out: "
        "{out_rate:.0f}) at {at!w} (threshold {limit:g} per minute)"
    ),
    "port_util.raise": (
        "utilization {util:.0f}% of {speed} Mbit/s at {at!w} (threshold {limit:g}%)"
    ),
    "port_errors.raise": (
        "{errors:.1f} errors per minute (in: {in_rate:.1f}, out: "
        "{out_rate:.1f}{share}) at {at!w} (threshold {limit})"
    ),
    "port_errors.share": ", {percent:.3f}% of frames",
    "port_errors.limit": "{per_minute:g} per minute",
    "port_errors.limit_share": "{per_minute:g} per minute and {percent:g}% of frames",
    "threshold.clear": "back below the threshold",
    # lag_degraded
    "lag_degraded.raise": "{up} of {total} LAG members are up",
    "lag_degraded.clear": "all {total} LAG members are up",
    # port_frame_corruption
    "port_frame_corruption.raise": "{finding}{errors}{confirmed}",
    "port_frame_corruption.one": (
        "{count} distorted copies of {sample}{maker} in the MAC table "
        "({copies}) — all of one address: its network adapter is the "
        "likelier fault; try the device through another adapter"
    ),
    "port_frame_corruption.maker": " ({maker})",
    "port_frame_corruption.many": (
        "{count} distorted copies of {addresses} addresses in the MAC table "
        "({copies}) — likelier the cable, the patch cord, the port or an "
        "unmanaged switch behind it"
    ),
    "port_frame_corruption.errors": "; inbound errors in {minutes:g} min: {errors}",
    "port_frame_corruption.confirmed": "; confirmed by the port's error counters",
    "port_frame_corruption.clear": "no distorted MAC in {window!W}",
    # port_flapping
    "port_flapping.raise": (
        "the link changed state {flaps} times in {window:g} min, last at {last!T}"
    ),
    "port_flapping.clear": "no link transition in {window:g} min",
    # unmanaged_bridge_detected
    "unmanaged_bridge_detected.raise": (
        "{name} ({chassis}{address}) announces itself as a bridge behind "
        "{switch} port {port} — a switch nobody polls"
    ),
    "unmanaged_bridge_detected.assumed": (
        "{name} ({chassis}{address}) behind {switch} port {port} is probably "
        "a bridge — the switch reports no capabilities for any neighbour, "
        "so this is an inference, not its own claim"
    ),
    "unmanaged_bridge_detected.address": ", {ip}",
    "unmanaged_bridge_detected.clear": "gone from LLDP for {window!W}",
    "unmanaged_bridge_detected.uplink": "{switch} {port} is listed in uplink_ports",
    "unmanaged_bridge_detected.known": "listed in known_bridges",
    "unmanaged_bridge_detected.router": "it is a router MoonLan polls",
    "unmanaged_bridge_detected.switch": "it is a switch MoonLan polls",
    "unmanaged_bridge_detected.polled": "it is {switch}, a switch MoonLan polls",
    # spanning tree
    "stp_root_changed.raise": "{switch} now follows root {root} (was {was})",
    "stp_root_changed.clear": "root {root} is stable again",
    "stp_topology_change.raise": (
        "{switch} at {at!w}: {delta} topology changes in one scan (limit {limit})"
    ),
    "stp_topology_change.clear": "{delta} topology changes since the previous scan",
    "stp.no_tree": "the switch is no longer in a tree",
    "stp_fragmented.raise": (
        "{count} separate spanning trees — {detail}. Not necessarily a "
        "fault: BPDUs are untagged and handled in the VLAN of the port they "
        "arrive on, so segments whose trunk ports sit in different VLANs "
        "form separate trees by design. Check the VLAN membership of the "
        "trunks before treating it as one"
    ),
    "stp_fragmented.single": "one tree",
    "stp_fragmented.none": "no switch is running a spanning tree",
    # loop detection
    "loop_detection_disabled.raise": (
        "{switch}: Loop Detection is switched off globally and {stp} — "
        "nothing is watching for loops on it"
    ),
    "loop_detection_disabled.stp_hidden": (
        "spanning tree on this switch is not visible over SNMP"
    ),
    "loop_detection_disabled.stp_off": "spanning tree is not running on this switch",
    "loop_detection_disabled.stp_on": "spanning tree is running on this switch",
    "loop_detection_disabled.clear": "Loop Detection is switched on again",
    "loop_detected.raise": (
        "{switch}, port {port}: Loop Detection reports a loop (raw status "
        "{raw}) since {since!S}. The port is blocked by the switch{recovery}"
    ),
    "loop_detected.recovery": (
        ", the switch releases it {seconds} s after the loop is gone"
    ),
    "loop_detected.clear": "the loop is gone{held}; the port reports {raw} again",
    "loop_detected.held": " after {seconds!H}",
    # new_mac
    "new_mac.by": "new device by {maker}",
    "new_mac.unregistered": "new device, its maker not in the IEEE register,",
    "new_mac.local": "new device with a random or hand-set address",
    "new_mac.unknown": "new device",
    "new_mac.on_switch": "{who} on {switch}",
    "new_mac.on_port": "{who} on {switch} {port}",
    "new_mac.none": "",
    # about MoonLan itself
    "tls_cert_expiring.raise": (
        "the certificate MoonLan serves expires on {ends!D}. Replace {path} "
        "and restart MoonLan: the certificate is read at startup, so a new "
        "file alone changes nothing"
    ),
    "tls_cert_expiring.clear": "a certificate valid until {ends!D} is being served",
    "passkey_clone_suspected.raise": (
        "key {label!r} of {account} answered with signature counter "
        "{counter} after {stored} (from {address}): a copy of the key may "
        "exist. Signing in with it was refused; if the key is not with its "
        "owner, remove it — python -m moonlan.users remove-passkey "
        "{account} {number}"
    ),
    # any alarm
    "manual.clear": "cleared manually",
    "janitor.gone": "subject no longer present",
    "legacy.subject": "legacy subject key",
    "legacy.errors": "raised on errors+discards combined",
    "flapping.raise": "{count} raises in {window!W}, notifications muted",
    "flapping.ended": "flapping ended",
    # a channel's test from Settings
    "test.subject": "Settings",
    "test.shared": "a test message to the shared recipients, sent by {who}",
    "test.page": "the page",
}

RU: dict[str, str] = {
    # host_down
    "host_down.raise": "{device} не отвечает на пинг с {since!w}",
    "host_down.clear": "{device} снова отвечает на пинг",
    "host_down.removed": "хост удалён из учёта",
    # port_hosts_down
    "port_hosts_down.raise": (
        "{devices:#устройство замолчало|устройства замолчали|устройств замолчали} "
        "разом в {at!w}; молчат {count} из {devices}: {silent}"
    ),
    "port_hosts_down.clear": "{answering} из {devices} снова отвечают",
    # switch_down
    "switch_down.raise": "{switch} не отвечает по SNMP с {since!w}",
    "switch_down.clear": "опрос по SNMP восстановлен",
    # switch_stale
    "switch_stale.raise": "{head}. {tail}",
    "switch_stale.since_poll": (
        "{switch} {did} полный опрос с {at!w}; на карте — {shown}"
    ),
    "switch_stale.since_start": (
        "{switch} {did} полный опрос с запуска службы в {at!w}; на карте — "
        "пустой узел"
    ),
    "switch_stale.did_not": "не завершил",
    "switch_stale.did_answer": "отвечает, но не завершил",
    "switch_stale.shown_saved": "данные последнего полного опроса, сохранённые до перезапуска",
    "switch_stale.shown_run": "данные последнего полного опроса после запуска службы",
    "switch_stale.tail_unknown": (
        "Время опроса кончилось раньше первого ответа, поэтому неизвестно, "
        "доступен ли он, — дайте ему больше времени"
    ),
    "switch_stale.tail_reachable": (
        "Он доступен — для него мало времени опроса, это не упавший коммутатор"
    ),
    "switch_stale.unlisted": "его больше нет в switches:",
    "switch_stale.silent": (
        "он перестал отвечать — со второго пропущенного опроса за ним "
        "следит switch_down"
    ),
    "switch_stale.polled": "полный опрос снова завершился",
    # port counters
    "port_discards.raise": (
        "{discards:.0f} отбрасываний в минуту (вход: {in_rate:.0f}, выход: "
        "{out_rate:.0f}) в {at!w} (порог {limit:g} в минуту)"
    ),
    "port_util.raise": (
        "загрузка {util:.0f}% от {speed} Мбит/с в {at!w} (порог {limit:g}%)"
    ),
    "port_errors.raise": (
        "{errors:.1f} ошибок в минуту (вход: {in_rate:.1f}, выход: "
        "{out_rate:.1f}{share}) в {at!w} (порог {limit})"
    ),
    "port_errors.share": ", {percent:.3f}% кадров",
    "port_errors.limit": "{per_minute:g} в минуту",
    "port_errors.limit_share": "{per_minute:g} в минуту и {percent:g}% кадров",
    "threshold.clear": "снова ниже порога",
    # lag_degraded
    "lag_degraded.raise": "в работе {up} из {total} участников LAG",
    "lag_degraded.clear": "в работе все участники LAG ({total})",
    # port_frame_corruption
    "port_frame_corruption.raise": "{finding}{errors}{confirmed}",
    "port_frame_corruption.one": (
        "{count:#искажённая копия|искажённые копии|искажённых копий} "
        "{sample}{maker} в таблице MAC ({copies}) — все одного адреса: "
        "вероятнее неисправен его сетевой адаптер; попробуйте устройство "
        "через другой адаптер"
    ),
    "port_frame_corruption.maker": " ({maker})",
    "port_frame_corruption.many": (
        "{count:#искажённая копия|искажённые копии|искажённых копий} "
        "{addresses:#адреса|адресов|адресов} в таблице MAC ({copies}) — "
        "вероятнее кабель, патч-корд, порт или неуправляемый коммутатор за ним"
    ),
    "port_frame_corruption.errors": "; входящих ошибок за {minutes:g} мин: {errors}",
    "port_frame_corruption.confirmed": "; подтверждено счётчиками ошибок порта",
    "port_frame_corruption.clear": "ни одного искажённого MAC за {window!W}",
    # port_flapping
    "port_flapping.raise": (
        "линк сменил состояние {flaps:#раз|раза|раз} за {window:g} мин, "
        "последний — в {last!T}"
    ),
    "port_flapping.clear": "ни одной смены линка за {window:g} мин",
    # unmanaged_bridge_detected
    "unmanaged_bridge_detected.raise": (
        "{name} ({chassis}{address}) объявляет себя мостом за {switch}, "
        "порт {port}, — коммутатор, который никто не опрашивает"
    ),
    "unmanaged_bridge_detected.assumed": (
        "{name} ({chassis}{address}) за {switch}, порт {port}, — вероятно, "
        "мост: коммутатор не сообщает возможностей ни одного соседа, так что "
        "это вывод, а не его собственное заявление"
    ),
    "unmanaged_bridge_detected.address": ", {ip}",
    "unmanaged_bridge_detected.clear": "пропал из LLDP на {window!W}",
    "unmanaged_bridge_detected.uplink": "{switch} {port} указан в uplink_ports",
    "unmanaged_bridge_detected.known": "указан в known_bridges",
    "unmanaged_bridge_detected.router": "это маршрутизатор, который опрашивает MoonLan",
    "unmanaged_bridge_detected.switch": "это коммутатор, который опрашивает MoonLan",
    "unmanaged_bridge_detected.polled": "это {switch}, коммутатор, который опрашивает MoonLan",
    # spanning tree
    "stp_root_changed.raise": "{switch} теперь следует за корнем {root} (был {was})",
    "stp_root_changed.clear": "корень {root} снова стабилен",
    "stp_topology_change.raise": (
        "{switch} в {at!w}: {delta:#изменение|изменения|изменений} топологии "
        "за один скан (предел {limit})"
    ),
    "stp_topology_change.clear": (
        "{delta:#изменение|изменения|изменений} топологии с прошлого скана"
    ),
    "stp.no_tree": "коммутатор больше не в дереве",
    "stp_fragmented.raise": (
        "{count:#отдельное остовное дерево|отдельных остовных дерева|"
        "отдельных остовных деревьев} — {detail}. Не обязательно "
        "неисправность: BPDU не тегируются и обрабатываются в VLAN порта, на "
        "который пришли, поэтому сегменты, чьи магистральные порты в разных "
        "VLAN, образуют отдельные деревья по замыслу. Проверьте членство "
        "магистралей в VLAN, прежде чем считать это неисправностью"
    ),
    "stp_fragmented.single": "одно дерево",
    "stp_fragmented.none": "ни на одном коммутаторе не работает остовное дерево",
    # loop detection
    "loop_detection_disabled.raise": (
        "{switch}: Loop Detection выключен глобально, и {stp} — петли на нём "
        "никто не отслеживает"
    ),
    "loop_detection_disabled.stp_hidden": (
        "остовное дерево на этом коммутаторе не видно по SNMP"
    ),
    "loop_detection_disabled.stp_off": "остовное дерево на этом коммутаторе не работает",
    "loop_detection_disabled.stp_on": "на этом коммутаторе работает остовное дерево",
    "loop_detection_disabled.clear": "Loop Detection снова включён",
    "loop_detected.raise": (
        "{switch}, порт {port}: Loop Detection сообщает о петле (сырой статус "
        "{raw}) с {since!S}. Коммутатор заблокировал порт{recovery}"
    ),
    "loop_detected.recovery": (
        " и освободит его через {seconds} с после того, как петля пропадёт"
    ),
    "loop_detected.clear": "петля пропала{held}; порт снова сообщает {raw}",
    "loop_detected.held": " через {seconds!H}",
    # new_mac
    "new_mac.by": "новое устройство производства {maker}",
    "new_mac.unregistered": "новое устройство, его производителя нет в реестре IEEE,",
    "new_mac.local": "новое устройство со случайным или заданным вручную адресом",
    "new_mac.unknown": "новое устройство",
    "new_mac.on_switch": "{who} на {switch}",
    "new_mac.on_port": "{who} на {switch} {port}",
    "new_mac.none": "",
    # about MoonLan itself
    "tls_cert_expiring.raise": (
        "сертификат, который отдаёт MoonLan, кончается {ends!D}. Замените "
        "{path} и перезапустите MoonLan: сертификат читается при запуске, "
        "одного нового файла мало"
    ),
    "tls_cert_expiring.clear": "отдаётся сертификат, действующий до {ends!D}",
    "passkey_clone_suspected.raise": (
        "ключ {label!r} пользователя {account} ответил со счётчиком подписей "
        "{counter} после {stored} (с {address}): возможно, есть копия ключа. "
        "Вход с ним отклонён; если ключ не у владельца, удалите его — "
        "python -m moonlan.users remove-passkey {account} {number}"
    ),
    # any alarm
    "manual.clear": "снята вручную",
    "janitor.gone": "предмета тревоги больше нет",
    "legacy.subject": "устаревший ключ предмета",
    "legacy.errors": "поднята по сумме ошибок и отбрасываний",
    "flapping.raise": (
        "{count:#подъём|подъёма|подъёмов} за {window!W}, уведомления приглушены"
    ),
    "flapping.ended": "флаппинг закончился",
    # a channel's test from Settings
    "test.subject": "Настройки",
    "test.shared": "тестовое сообщение общим получателям; отправитель — {who}",
    "test.page": "страница",
}

TEMPLATES: dict[str, dict[str, str]] = {"en": EN, "ru": RU}
LANGUAGES = tuple(TEMPLATES)

# A notification's own words for a key (v0.8.16), where they differ
# from the ones alarms.message keeps. The second line of a notification
# already says what the alarm is about, so these do not name it again;
# and a moment here carries its preposition ("at 08:55", "since 08:55
# on 1 Dec" — see when()), so the template has none before it: {at!w}
# is "at …", {since!w:since} is "since …".
NOTICE_EN: dict[str, str] = {
    "host_down.raise": "has not answered ping {since!w:since}",
    "host_down.clear": "answers ping again",
    "port_hosts_down.raise": (
        "{devices} devices went silent at once {at!w}; still silent: "
        "{count} of {devices}: {silent}"
    ),
    "switch_down.raise": "has not answered SNMP {since!w:since}",
    "switch_stale.since_poll": (
        "{did} finished a full poll {at!w:since}; the map shows {shown}"
    ),
    "switch_stale.since_start": (
        "{did} finished a full poll since the service started {at!w}; the "
        "map shows an empty node"
    ),
    "port_discards.raise": (
        "{discards:.0f} discards per minute (in: {in_rate:.0f}, out: "
        "{out_rate:.0f}) {at!w} (threshold {limit:g} per minute)"
    ),
    "port_util.raise": (
        "utilization {util:.0f}% of {speed} Mbit/s {at!w} (threshold {limit:g}%)"
    ),
    "port_errors.raise": (
        "{errors:.1f} errors per minute (in: {in_rate:.1f}, out: "
        "{out_rate:.1f}{share}) {at!w} (threshold {limit})"
    ),
    "port_flapping.raise": (
        "the link changed state {flaps} times in {window:g} min, last {last!T}"
    ),
    "unmanaged_bridge_detected.raise": (
        "announces itself as a bridge behind {switch} port {port} — a switch "
        "nobody polls{address}"
    ),
    "unmanaged_bridge_detected.assumed": (
        "is probably a bridge behind {switch} port {port} — the switch "
        "reports no capabilities for any neighbour, so this is an inference, "
        "not its own claim{address}"
    ),
    "unmanaged_bridge_detected.address": "; its address is {ip}",
    "stp_root_changed.raise": "now follows root {root} (was {was})",
    "stp_topology_change.raise": (
        "{delta} topology changes in one scan {at!w} (limit {limit})"
    ),
    "loop_detection_disabled.raise": (
        "Loop Detection is switched off globally and {stp} — nothing is "
        "watching for loops on it"
    ),
    "loop_detected.raise": (
        "Loop Detection reports a loop (raw status {raw}) {since!S:since}. "
        "The port is blocked by the switch{recovery}"
    ),
    # how long it lasted is the tail of a clear: said once
    "loop_detected.clear": (
        "the loop is gone, the port is back to normal (Loop Detection status {raw})"
    ),
}

NOTICE_RU: dict[str, str] = {
    "host_down.raise": "не отвечает на пинг {since!w:since}",
    "host_down.clear": "снова отвечает на пинг",
    "port_hosts_down.raise": (
        "{devices:#устройство замолчало|устройства замолчали|устройств замолчали} "
        "разом {at!w}; молчат {count} из {devices}: {silent}"
    ),
    "switch_down.raise": "не отвечает по SNMP {since!w:since}",
    "switch_stale.since_poll": "{did} полный опрос {at!w:since}; на карте — {shown}",
    "switch_stale.since_start": (
        "{did} полный опрос с запуска службы {at!w}; на карте — пустой узел"
    ),
    "port_discards.raise": (
        "{discards:.0f} отбрасываний в минуту (вход: {in_rate:.0f}, выход: "
        "{out_rate:.0f}) {at!w} (порог {limit:g} в минуту)"
    ),
    "port_util.raise": (
        "загрузка {util:.0f}% от {speed} Мбит/с {at!w} (порог {limit:g}%)"
    ),
    "port_errors.raise": (
        "{errors:.1f} ошибок в минуту (вход: {in_rate:.1f}, выход: "
        "{out_rate:.1f}{share}) {at!w} (порог {limit})"
    ),
    "port_flapping.raise": (
        "линк сменил состояние {flaps:#раз|раза|раз} за {window:g} мин, "
        "последний — {last!T}"
    ),
    "unmanaged_bridge_detected.raise": (
        "объявляет себя мостом за {switch}, порт {port}, — коммутатор, "
        "который никто не опрашивает{address}"
    ),
    "unmanaged_bridge_detected.assumed": (
        "за {switch}, порт {port}, — вероятно, мост: коммутатор не сообщает "
        "возможностей ни одного соседа, так что это вывод, а не его "
        "собственное заявление{address}"
    ),
    "unmanaged_bridge_detected.address": "; его адрес — {ip}",
    "stp_root_changed.raise": "теперь следует за корнем {root} (был {was})",
    "stp_topology_change.raise": (
        "{delta:#изменение|изменения|изменений} топологии за один скан {at!w} "
        "(предел {limit})"
    ),
    "loop_detection_disabled.raise": (
        "Loop Detection выключен глобально, и {stp} — петли на нём никто не "
        "отслеживает"
    ),
    "loop_detected.raise": (
        "Loop Detection сообщает о петле (сырой статус {raw}) {since!S:since}. "
        "Коммутатор заблокировал порт{recovery}"
    ),
    "loop_detected.clear": (
        "петля пропала, порт снова в норме (статус Loop Detection {raw})"
    ),
}

NOTICES: dict[str, dict[str, str]] = {"en": NOTICE_EN, "ru": NOTICE_RU}

# The title of each alarm type, the page's al_<type> (web/i18n.js)
TITLES: dict[str, dict[str, str]] = {
    "en": {
        "host_down": "Host down",
        "switch_down": "Switch down",
        "switch_stale": "Switch data not refreshing",
        "port_errors": "Port errors",
        "port_discards": "Port discards",
        "port_util": "High port load",
        "new_mac": "New device",
        "port_hosts_down": "Mass host outage",
        "lag_degraded": "LAG degraded",
        "port_frame_corruption": "Frame corruption",
        "unmanaged_bridge_detected": "Unmanaged bridge",
        "stp_root_changed": "STP root changed",
        "stp_topology_change": "STP topology changes",
        "stp_fragmented": "STP fragmented",
        "port_flapping": "Port flapping",
        "loop_detected": "Loop detected",
        "loop_detection_disabled": "Loop detection off",
        "tls_cert_expiring": "Certificate ending",
        "passkey_clone_suspected": "Key may be copied",
    },
    "ru": {
        "host_down": "Хост недоступен",
        "switch_down": "Коммутатор недоступен",
        "switch_stale": "Данные коммутатора не обновляются",
        "port_errors": "Ошибки на порту",
        "port_discards": "Отбрасывания на порту",
        "port_util": "Высокая загрузка порта",
        "new_mac": "Новое устройство",
        "port_hosts_down": "Массовое отключение хостов",
        "lag_degraded": "Деградация LAG",
        "port_frame_corruption": "Повреждение кадров",
        "unmanaged_bridge_detected": "Неучтённый мост",
        "stp_root_changed": "Смена корня STP",
        "stp_topology_change": "Изменения топологии STP",
        "stp_fragmented": "Фрагментация STP",
        "port_flapping": "Флаппинг порта",
        "loop_detected": "Петля на порту",
        "loop_detection_disabled": "Loop Detection выключен",
        "tls_cert_expiring": "Сертификат кончается",
        "passkey_clone_suspected": "Ключ, возможно, скопирован",
    },
}

# The head word of a notification line
HEADS: dict[str, dict[str, str]] = {
    "en": {
        "critical": "CRITICAL", "warning": "WARNING", "info": "INFO",
        "cleared": "CLEARED", "flapping": "FLAPPING",
    },
    "ru": {
        "critical": "КРИТИЧНО", "warning": "ВНИМАНИЕ", "info": "ИНФО",
        "cleared": "СНЯТА", "flapping": "ФЛАППИНГ",
    },
}

# The other words of a notification
WORDS: dict[str, dict[str, str]] = {
    "en": {
        "port": "port", "lasted": "cleared after {duration}",
        "network": "the network", "open": "“", "close": "”",
    },
    "ru": {
        "port": "порт", "lasted": "длилась {duration}",
        "network": "вся сеть", "open": "«", "close": "»",
    },
}

# The units of a duration: seconds, minutes, hours, days
UNITS = {"en": ("s", "min", "h", "d"), "ru": ("с", "мин", "ч", "дн")}

# A moment in a notification (v0.8.16): today the time alone, this year
# with the day, another year with the year too — the preposition with it
MOMENTS: dict[str, dict[str, str]] = {
    "en": {
        "at": "at {clock}", "at_day": "on {day} at {clock}",
        "since": "since {clock}", "since_day": "since {clock} on {day}",
    },
    "ru": {
        "at": "в {clock}", "at_day": "{day} в {clock}",
        "since": "с {clock}", "since_day": "с {clock} {day}",
    },
}
MONTHS: dict[str, tuple[str, ...]] = {
    "en": ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep",
           "Oct", "Nov", "Dec"),
    "ru": ("января", "февраля", "марта", "апреля", "мая", "июня", "июля",
           "августа", "сентября", "октября", "ноября", "декабря"),
}


# ---------- units ----------

def window(seconds: float, lang: str = "en") -> str:
    """A configured window: whole hours or whole minutes"""
    seconds = int(seconds)
    if lang != "en":
        _s, minutes, hours, _d = UNITS.get(lang, UNITS["en"])
        if seconds % 3600 == 0:
            return f"{seconds // 3600} {hours}"
        return f"{seconds // 60} {minutes}"
    if seconds % 3600 == 0:
        return f"{seconds // 3600}h"
    return f"{seconds // 60}m"


def held(seconds: float, lang: str = "en") -> str:
    """How long something lasted, to the second under a minute. The
    English words are the ones the engine always wrote ("1 m 12 s");
    a notification uses duration()."""
    if lang != "en":
        return duration(seconds, lang)
    seconds = max(0, int(seconds))
    if seconds < 60:
        return f"{seconds} s"
    if seconds < 3600:
        return f"{seconds // 60} m {seconds % 60} s"
    return f"{seconds // 3600} h {(seconds % 3600) // 60} m"


def duration(seconds: float, lang: str = "en") -> str:
    """How long an alarm lasted, for a notification read off the page:
    "45 s", "1 min 12 s", "2 h 5 min", "75 d 14 h" — the page's
    fmtDuration is shorter ("1m"), too short for a message on its own.
    The two largest units, the second one even at zero ("3 d 0 h")."""
    s, minutes, hours, days = UNITS.get(lang, UNITS["en"])
    seconds = max(0, int(seconds))
    if seconds < 60:
        return f"{seconds} {s}"
    if seconds < 3600:
        return f"{seconds // 60} {minutes} {seconds % 60} {s}"
    if seconds < 86400:
        return f"{seconds // 3600} {hours} {(seconds % 3600) // 60} {minutes}"
    return f"{seconds // 86400} {days} {(seconds % 86400) // 3600} {hours}"


def plural(n, forms: list[str], lang: str) -> str:
    """The form of a word for the number n: one|few|many in Russian,
    one|other in English; a fraction takes the last"""
    if n != int(n):
        return forms[-1]
    n = abs(int(n))
    if lang == "ru" and len(forms) == 3:
        if n % 10 == 1 and n % 100 != 11:
            return forms[0]
        if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
            return forms[1]
        return forms[2]
    return forms[0] if n == 1 else forms[-1]


def moment(ts: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))


def when(ts: float | None, how: str = "at", lang: str = "en",
         now: float | None = None) -> str:
    """A moment as a notification says it, its preposition included:
    "at 08:55", "on 1 Dec at 08:55", "since 08:55 on 1 Dec 2025"; in
    Russian "в 08:55", "1 декабря в 08:55", "с 08:55 1 декабря 2025".
    Today and this year are the service's local time, as alarms.message
    writes its moments; `how` is "at" or "since". No moment: "at ?".
    Never the seconds (v0.8.17): the saved text has them."""
    words = MOMENTS.get(lang, MOMENTS["en"])
    how = "since" if how == "since" else "at"
    if not ts:
        return words["at"].format(clock="?")
    at = time.localtime(ts)
    today = time.localtime(time.time() if now is None else now)
    clock = time.strftime("%H:%M", at)
    if (at.tm_year, at.tm_yday) == (today.tm_year, today.tm_yday):
        return words[how].format(clock=clock)
    day = f"{at.tm_mday} {MONTHS.get(lang, MONTHS['en'])[at.tm_mon - 1]}"
    if at.tm_year != today.tm_year:
        day += f" {at.tm_year}"
    return words[how + "_day"].format(clock=clock, day=day)


@dataclass(frozen=True)
class _Moment:
    """A moment a notification's template writes with when()"""

    ts: float | None


# ---------- Text ----------

def cut(text: str, width: int | None) -> str:
    """A name shortened to `width` characters, "…" included"""
    if width is None or len(text) <= width:
        return text
    return text[:max(1, width - 1)].rstrip() + "…"


def written(ref, names: Names | None, short: bool = False,
            width: int | None = None) -> str:
    """A reference as a notification writes it: "<name> (<address>)",
    or the address alone when nothing names it; `short` — the name
    alone. Without names, as plain() writes it."""
    if names is None:
        return cut(str(ref), width)
    name = names(ref)
    if isinstance(ref, Device):
        address = ref.ip or names(Address(ref.mac)) or ref.mac
        name = name or (ref.plain if ref.plain not in ("", ref.ip, ref.mac) else "")
    elif isinstance(ref, Switch):
        address = ref.ip
        name = name or (ref.plain if ref.plain != ref.ip else "")
    elif isinstance(ref, Bridge):
        address = ref.chassis
    else:
        return cut(name or str(ref), width)
    if name == address:
        name = ""
    if short:
        return cut(name or address, width)
    return f"{cut(name, width)} ({address})" if name else address


class _Writer(string.Formatter):
    """str.format with this module's conversions and references"""

    def __init__(self, lang: str, names: Names | None, width: int | None = None,
                 notice: bool = False, now: float | None = None):
        self.lang = lang
        self.names = names
        self.width = width
        self.notice = notice
        self.now = now

    def convert_field(self, value, conversion):
        if self.notice and conversion in ("w", "S", "T"):
            return _Moment(value)
        if conversion == "w":
            return moment(value)
        if conversion == "S":
            return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(value))
        if conversion == "T":
            return time.strftime("%H:%M:%S", time.localtime(value)) if value else "?"
        if conversion == "D":
            return time.strftime("%Y-%m-%d", time.localtime(value))
        if conversion == "W":
            return window(value, self.lang)
        if conversion == "H":
            return held(value, self.lang)
        return super().convert_field(value, conversion)

    def format_field(self, value, format_spec):
        if isinstance(value, _Moment):
            return when(value.ts, format_spec or "at", self.lang, self.now)
        if isinstance(value, Text):
            return _write(value.key, value.params, self.lang, self.names, self.width,
                          self.notice, self.now)
        if isinstance(value, (Device, Switch, Bridge)):
            return written(value, self.names, width=self.width)
        if isinstance(value, Devices):
            return written_list([written(d, self.names, width=self.width)
                                 for d in value.items])
        if format_spec.startswith("#"):
            forms = format_spec[1:].split("|")
            return f"{value} {plural(value, forms, self.lang)}"
        return super().format_field(value, format_spec)


def _write(key: str, params: dict, lang: str, names: Names | None,
           width: int | None = None, notice: bool = False,
           now: float | None = None) -> str:
    template = NOTICES.get(lang, NOTICE_EN).get(key) if notice else None
    if template is None:
        template = TEMPLATES.get(lang, EN).get(key, EN[key])
    return _Writer(lang, names, width, notice, now).vformat(template, (), params)


class Text(str):
    """An alarm text: a catalogue key and its parameters. Its value as
    a str is plain(), the words alarms.message and the journal keep."""

    key: str
    params: dict

    def __new__(cls, key: str, /, **params):
        self = super().__new__(cls, _write(key, params, "en", None))
        self.key = key
        self.params = params
        return self

    def __getnewargs_ex__(self):
        return (self.key,), self.params

    def plain(self) -> str:
        return str.__str__(self)

    def render(self, lang: str = "en", names: Names | None = None,
               width: int | None = None, *, notice: bool = False,
               now: float | None = None) -> str:
        """The text in `lang`; `notice` — in a notification's words
        (NOTICE_EN, NOTICE_RU) and moments (when()), relative to `now`"""
        if lang == "en" and names is None and width is None and not notice:
            return self.plain()
        return _write(self.key, self.params, lang, names, width, notice, now)


def title(alarm_type: str, lang: str = "en") -> str:
    return TITLES.get(lang, TITLES["en"]).get(alarm_type) or alarm_type


def head(word: str, lang: str = "en") -> str:
    return HEADS.get(lang, HEADS["en"]).get(word, word.upper())


def fields(template: str) -> set[str]:
    """The parameter names a template uses"""
    return {
        name for _text, name, _spec, _conv in string.Formatter().parse(template)
        if name
    }


# ---------- a notification ----------

# what the subject of each kind of alarm is
SWITCH_SUBJECTS = frozenset({
    "switch_down", "switch_stale", "stp_root_changed", "stp_topology_change",
    "loop_detection_disabled",
})
DEVICE_SUBJECTS = frozenset({"host_down", "new_mac"})
BRIDGE_SUBJECTS = frozenset({"unmanaged_bridge_detected"})
PORT_SUBJECTS = frozenset({
    "port_errors", "port_discards", "port_util", "port_hosts_down",
    "lag_degraded", "port_frame_corruption", "port_flapping", "loop_detected",
})

TELEGRAM_LIMIT = 4096
# how far names are cut, one step after another, while a message is
# longer than its channel takes
WIDTHS = (48, 32, 20, 12, 6)


def subject_ref(alarm_type: str, subject: str, message=None):
    """What an alarm is about, as a reference; None — the subject is
    written as it is. A device is the one in the text when the text
    has it, with its address."""
    if alarm_type in SWITCH_SUBJECTS:
        return Switch(subject)
    if alarm_type in DEVICE_SUBJECTS:
        for value in getattr(message, "params", {}).values():
            if isinstance(value, Device) and value.mac == subject:
                return value
        return Device(subject)
    if alarm_type in BRIDGE_SUBJECTS:
        return Bridge(subject)
    if alarm_type in PORT_SUBJECTS:
        ip, sep, port = subject.partition(":")
        if not sep:
            return None
        if port.startswith("lag[") and port.endswith("]"):
            return Lag(ip, port[4:-1])
        return Port(ip, port)
    return None


def write_subject(alarm_type: str, subject: str, lang: str = "en",
                  names: Names | None = None, message=None, short: bool = False,
                  width: int | None = None) -> str:
    """The line of what an alarm is about: "core-sw (10.1.0.10), port
    Gi0/8 “Room 2”", "core-sw (10.1.0.10), LAG 1 · Gi0/1+Gi0/2", a
    device, a bridge; `short` — names without addresses or labels, for
    a mail's subject"""
    words = WORDS.get(lang, WORDS["en"])
    ref = subject_ref(alarm_type, subject, message)
    if ref is None:
        if alarm_type == "stp_fragmented" and subject == "network":
            return words["network"]
        return subject
    if isinstance(ref, (Port, Lag)):
        switch = written(Switch(ref.ip), names, short, width)
        if isinstance(ref, Lag):
            number = names(ref) if names is not None else None
            lag = f"LAG {number} · {ref.members}" if number else f"LAG {ref.members}"
            return f"{switch}, {lag}"
        line = f"{switch}, {words['port']} {ref.port}"
        label = names(ref) if names is not None and not short else None
        if label:
            line += f" {words['open']}{cut(label, width)}{words['close']}"
        return line
    return written(ref, names, short, width)


def head_word(severity: str, cleared: bool = False, head: str | None = None,
              lang: str = "en") -> str:
    """CRITICAL / CLEARED / FLAPPING … in the language"""
    if head is not None:
        return HEADS.get(lang, HEADS["en"]).get(head.lower(), head)
    return HEADS.get(lang, HEADS["en"]).get(
        "cleared" if cleared else severity, severity.upper()
    )


def one_line(alarm_type: str, subject: str, severity: str, message,
             cleared: bool = False, head: str | None = None,
             lang: str = "en") -> str:
    """The notification line as it always was, in a language:
    "[MoonLan] CRITICAL port_hosts_down: <subject> — <text>". In English
    it is the line MoonLan has sent since v0.4; the demo logs it."""
    text = f"[MoonLan] {head_word(severity, cleared, head, lang)} {alarm_type}: {subject}"
    body = message.render(lang) if isinstance(message, Text) else str(message or "")
    return f"{text} — {body}" if body else text


@dataclass(frozen=True)
class Notice:
    """One notification in one language: the head line, the line of
    what it is about, the text; a mail's subject and the syslog line"""

    head: str
    subject: str
    body: str
    mail_subject: str
    syslog: str

    def text(self) -> str:
        return "\n".join(line for line in (self.head, self.subject, self.body) if line)


def compose(alarm_type: str, subject: str, severity: str, message,
            lang: str = "en", names: Names | None = None, *,
            cleared: bool = False, head: str | None = None,
            raised_at: float | None = None, now: float | None = None,
            limit: int | None = None) -> Notice:
    """A notification of one alarm event, `limit` characters at most
    for text(): names are cut, step by step, rather than the message.
    Its moments and how long the alarm lasted are relative to `now`."""
    now = time.time() if now is None else now
    for width in (None, *WIDTHS):
        notice = _compose(alarm_type, subject, severity, message, lang, names,
                          cleared, head, raised_at, now, width)
        if limit is None or len(notice.text()) <= limit:
            return notice
    over = len(notice.text()) - limit
    body = notice.body[:max(0, len(notice.body) - over - 1)] + "…"
    return Notice(notice.head, notice.subject, body, notice.mail_subject,
                  notice.syslog)


def _compose(alarm_type, subject, severity, message, lang, names, cleared,
             head, raised_at, now, width) -> Notice:
    words = WORDS.get(lang, WORDS["en"])
    word = head_word(severity, cleared, head, lang)
    name = title(alarm_type, lang)
    first = f"[MoonLan] {word} — {name}"
    about = write_subject(alarm_type, subject, lang, names, message, width=width)
    if isinstance(message, Text):
        body = message.render(lang, names, width, notice=True, now=now)
    else:
        body = str(message or "")
    if cleared and head is None and raised_at:
        lasted = words["lasted"].format(duration=duration(now - raised_at, lang))
        body = f"{body} · {lasted}" if body else lasted
    short = write_subject(alarm_type, subject, lang, names, message, short=True,
                          width=width)
    quoted = f"{words['open']}{name}{words['close']}"
    syslog = f"[MoonLan] {word} {alarm_type} {quoted}: {about}"
    return Notice(
        head=first, subject=about, body=body,
        mail_subject=f"{first}: {short}",
        syslog=f"{syslog} — {body}" if body else syslog,
    )
