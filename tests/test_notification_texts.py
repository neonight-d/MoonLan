"""What a notification says, in English and in Russian (v0.8.15, v0.8.16).

A notification used to be one line with the code of the alarm type and
bare addresses: "[MoonLan] CRITICAL port_hosts_down: 10.1.0.21:Gi0/8 —
6 devices went silent …". Now Telegram and a mail get three lines —
the head word and the title of the type, what it is about by the names
people know it by, the text — and a clear says how long the alarm
lasted. Syslog keeps one line, with the type's code for filters.

v0.8.16: the text does not name again what the second line says; a
moment is "at 08:55" today, "on 1 Dec at 08:55" this year, with the
year another year; a loop's clear says how long it lasted once; a
device known by its MAC alone is written by its address when the
inventory has one.

The samples of every alarm type, both languages, with names and
without — the text, what Telegram is sent, a mail's subject and the
syslog line — are held to tests/fixtures/notification-samples.txt,
written only on request:

    MOONLAN_RECORD_SAMPLES=1 python -m unittest tests.test_notification_texts

Run with:  python -m unittest discover -s tests
"""

import asyncio
import logging
import os
import re
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import service_fixture  # noqa: E402,F401  (a config for server)

from moonlan import alarm_names, server  # noqa: E402
from moonlan.alarm_texts import (  # noqa: E402
    TELEGRAM_LIMIT, Address, Bridge, Device, Devices, Lag, Port, Switch, Text,
    compose, duration, held, one_line, when,
)
from moonlan.alarms import (  # noqa: E402
    FLAP_TYPES, SEVERITIES, _mass_text, stale_cleared_words, stale_switch_message,
)
from moonlan.config import Config  # noqa: E402
from moonlan.notify import Notifier, Recipient, mark, telegram_html  # noqa: E402
from moonlan.snmp_collector import PortInfo, SwitchData  # noqa: E402

HERE = Path(__file__).resolve().parent
SAMPLES = HERE / "fixtures" / "notification-samples.txt"
RECORD = os.environ.get("MOONLAN_RECORD_SAMPLES") == "1"

T = 1798761600  # 2027-01-01 00:00 UTC
# a moment in the middle of a year: 2027-06-15 08:55:41 UTC
M = 1813049741
DAY = 86400
ACCESS, CORE = "10.1.0.21", "10.1.0.10"
PRINTER = Device("02:ee:00:00:00:05", "10.1.6.5", "10.1.6.5")


def names(ref):
    """A names function as alarm_names gives, over a small network"""
    if isinstance(ref, Switch):
        return {ACCESS: "access-sw-1", CORE: "core-sw"}.get(ref.ip)
    if isinstance(ref, Device):
        return {"02:ee:00:00:00:05": "Printer, room 2"}.get(ref.mac)
    if isinstance(ref, Port):
        return "Room 2" if ref.port == "Gi0/8" else None
    if isinstance(ref, Lag):
        return "1"
    if isinstance(ref, Bridge):
        return "ap-hall"
    if isinstance(ref, Address):
        return {"02:ee:00:00:00:07": "10.1.6.77"}.get(ref.mac)
    return None


def silent():
    others = [Device(f"02:ee:00:00:00:{i:02x}", f"10.1.6.{i}", f"10.1.6.{i}")
              for i in range(6, 11)]
    return [PRINTER] + others


BRIDGE_WORDS = {
    "name": "ap-hall", "chassis": "02:ee:00:00:55:01",
    "address": Text("unmanaged_bridge_detected.address", ip="10.1.6.40"),
    "switch": Switch(ACCESS), "port": "Gi0/9",
}

# type -> (subject, raise, clear or None). Built when asked, not at the
# import: a Text is written when it is made, and the samples are
# written in UTC, which the test sets first.
def cases():
    return {
        "host_down": ("02:ee:00:00:00:05",
                      Text("host_down.raise", device=PRINTER, since=T),
                      Text("host_down.clear", device=PRINTER)),
        "switch_down": (ACCESS,
                        Text("switch_down.raise", switch=Switch(ACCESS, "access-sw-1"), since=T),
                        Text("switch_down.clear")),
        "switch_stale": (ACCESS,
                         stale_switch_message("access-sw-1", {"answered": True, "polled_at": T}, ACCESS),
                         stale_cleared_words({"answered": True})),
        "port_errors": (f"{ACCESS}:Gi0/8",
                        Text("port_errors.raise", errors=12.5, in_rate=12.0, out_rate=0.5,
                             share=Text("port_errors.share", percent=0.25), at=T,
                             limit=Text("port_errors.limit_share", per_minute=10, percent=0.1)),
                        Text("threshold.clear")),
        "port_discards": (f"{ACCESS}:Gi0/8",
                          Text("port_discards.raise", discards=150, in_rate=100, out_rate=50,
                               at=T, limit=100),
                          Text("threshold.clear")),
        "port_util": (f"{ACCESS}:Gi0/25",
                      Text("port_util.raise", util=93.4, speed=1000, at=T, limit=90),
                      Text("threshold.clear")),
        "new_mac": ("02:ee:00:00:00:07",
                    Text("new_mac.on_port", who=Text("new_mac.by", maker="Example Corp"),
                         switch=Switch(ACCESS, f"access-sw-1 ({ACCESS})"), port="Gi0/9"),
                    None),
        "port_hosts_down": (f"{ACCESS}:Gi0/8", _mass_text(T, 6, silent()),
                            Text("port_hosts_down.clear", answering=6, devices=6)),
        "lag_degraded": (f"{CORE}:lag[Gi0/1+Gi0/2]",
                         Text("lag_degraded.raise", up=1, total=2),
                         Text("lag_degraded.clear", total=2)),
        "port_frame_corruption": (
            f"{ACCESS}:Gi0/11",
            Text("port_frame_corruption.raise",
                 finding=Text("port_frame_corruption.one", count=6, sample="02:ee:00:00:00:21",
                              maker=Text("port_frame_corruption.maker", maker="Example Corp"),
                              copies="02:ee:00:00:01:21, 02:ee:00:00:02:21"),
                 errors=Text("port_frame_corruption.errors", minutes=10, errors=31),
                 confirmed=Text("port_frame_corruption.confirmed")),
            Text("port_frame_corruption.clear", window=600)),
        "unmanaged_bridge_detected": (
            "02:ee:00:00:55:01", Text("unmanaged_bridge_detected.raise", **BRIDGE_WORDS),
            Text("unmanaged_bridge_detected.clear", window=600)),
        "stp_root_changed": (CORE,
                             Text("stp_root_changed.raise", switch=Switch(CORE, "core-sw"),
                                  root="8000.02ee00000001", was="8000.02ee00000002"),
                             Text("stp_root_changed.clear", root="8000.02ee00000001")),
        "stp_topology_change": (CORE,
                                Text("stp_topology_change.raise", switch=Switch(CORE, "core-sw"),
                                     at=T, delta=5, limit=2),
                                Text("stp_topology_change.clear", delta=0)),
        "stp_fragmented": ("network",
                           Text("stp_fragmented.raise", count=2,
                                detail=f"8000.02ee00000001: {CORE}; 8000.02ee00000003: 10.1.0.22"),
                           Text("stp_fragmented.single")),
        "port_flapping": (f"{ACCESS}:Gi0/3",
                          Text("port_flapping.raise", flaps=4, window=10.0, last=T),
                          Text("port_flapping.clear", window=10.0)),
        "loop_detected": (f"{ACCESS}:Gi0/4",
                          Text("loop_detected.raise", switch=Switch(ACCESS, "access-sw-1"),
                               port="Gi0/4", raw="2", since=T,
                               recovery=Text("loop_detected.recovery", seconds=60)),
                          Text("loop_detected.clear", held=Text("loop_detected.held", seconds=72),
                               raw="1")),
        "loop_detection_disabled": (
            "10.1.0.22",
            Text("loop_detection_disabled.raise", switch=Switch("10.1.0.22", "access-sw-2"),
                 stp=Text("loop_detection_disabled.stp_off")),
            Text("loop_detection_disabled.clear")),
        "tls_cert_expiring": ("moonlan.test",
                              Text("tls_cert_expiring.raise", ends=T, path="/etc/moonlan/cert.pem"),
                              Text("tls_cert_expiring.clear", ends=T + 86400 * 365)),
        "passkey_clone_suspected": (
            "vera: key 1",
            Text("passkey_clone_suspected.raise", label="key 1", account="vera", counter=3,
                 stored=9, address="10.1.6.5", number=1),
            None),
    }


def notice_lines(notice, sign):
    """The text (a mail's body), then what Telegram is sent — in the Bot
    API's HTML since v0.8.16 — a mail's subject and the syslog line"""
    telegram = telegram_html(notice.text().splitlines(), sign).splitlines()
    return [*notice.text().splitlines(), *("  telegram: " + line for line in telegram),
            "  mail: " + notice.mail_subject, "  syslog: " + notice.syslog]


# moments a notification writes: the same day, the day before, a year
# before — to the minute and to the second
MOMENTS = (("today", M - 3600), ("yesterday", M - DAY), ("last year", M - 365 * DAY))


def events():
    """(heading, type, subject, message, compose's keywords) of every
    sample: each type raised, cleared and flapping, then the moments
    and a new device with an address and without"""
    for alarm_type, (subject, raised, cleared) in cases().items():
        yield f"{alarm_type} raise", alarm_type, subject, raised, {"now": T + 60}
        if cleared is not None:
            yield (f"{alarm_type} clear", alarm_type, subject, cleared,
                   {"cleared": True, "raised_at": T, "now": T + 72})
        if alarm_type in FLAP_TYPES:
            yield (f"{alarm_type} flapping", alarm_type, subject,
                   Text("flapping.raise", count=3, window=7200), {"head": "FLAPPING", "now": T + 60})
    for word, at in MOMENTS:
        yield (f"moment {word}", "host_down", PRINTER.mac,
               Text("host_down.raise", device=PRINTER, since=at), {"now": M})
        # a loop's template writes its moment with seconds in the saved
        # text (!S); a notification never does (v0.8.17)
        yield (f"moment {word} loop", "loop_detected", f"{ACCESS}:Gi0/4",
               Text("loop_detected.raise", switch=Switch(ACCESS, "access-sw-1"), port="Gi0/4",
                    raw="2", since=at, recovery=""), {"now": M})
        yield (f"moment {word} at", "port_hosts_down", f"{ACCESS}:Gi0/8",
               _mass_text(at, 6, silent()), {"now": M})
    yield ("new_mac address unknown", "new_mac", "02:ee:00:00:00:08",
           Text("new_mac.on_switch", who=Text("new_mac.unknown"), switch=Switch(ACCESS)),
           {"now": T + 60})


def samples() -> list[str]:
    lines = []
    for heading, alarm_type, subject, message, extra in events():
        for lang in ("en", "ru"):
            for named, how in ((names, "names"), (None, "addresses")):
                lines.append(f"## {heading} {lang} {how}")
                severity = SEVERITIES[alarm_type]
                sign = mark(severity, extra.get("cleared", False), extra.get("head"))
                lines += notice_lines(compose(
                    alarm_type, subject, severity, message, lang, named, **extra), sign)
    return lines


class UtcTest(unittest.TestCase):
    """Times in the samples are written in UTC"""

    @classmethod
    def setUpClass(cls):
        cls._tz = os.environ.get("TZ")
        os.environ["TZ"] = "UTC"
        time.tzset()

    @classmethod
    def tearDownClass(cls):
        if cls._tz is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = cls._tz
        time.tzset()


class SamplesTest(UtcTest):
    def test_every_type_in_both_languages(self):
        lines = samples()
        if RECORD:
            SAMPLES.write_text("\n".join(lines) + "\n", encoding="utf-8")
            return
        kept = SAMPLES.read_text(encoding="utf-8").splitlines()
        for index, (old, new) in enumerate(zip(kept, lines)):
            self.assertEqual(new, old, f"line {index + 1} of {SAMPLES.name}")
        self.assertEqual(len(lines), len(kept))

    def test_no_seconds_in_any_notification(self):
        # v0.8.17: Telegram, mail and syslog alike, in either zone; the
        # pairs of a MAC are not a time
        clock = re.compile(r"(?<![\w:])\d{2}:\d{2}:\d{2}(?![\w:])")
        for zone in ("UTC", "Europe/Moscow"):
            os.environ["TZ"] = zone
            time.tzset()
            with self.subTest(zone):
                lines = samples()
                self.assertEqual([line for line in lines if clock.search(line)], [])
                self.assertTrue(any(re.search(r"\b\d{2}:\d{2}\b", line) for line in lines))
        os.environ["TZ"] = "UTC"
        time.tzset()
        self.assertTrue(clock.search("since 07:55:41"))
        self.assertFalse(clock.search("02:ee:00:00:00:08"))

    def test_the_look_of_a_raise_and_a_clear(self):
        subject, raised, cleared = cases()["port_hosts_down"]
        notice = compose("port_hosts_down", subject, "critical", raised, "ru", names, now=T + 60)
        self.assertEqual(notice.head, "[MoonLan] КРИТИЧНО — Массовое отключение хостов")
        self.assertEqual(notice.subject, "access-sw-1 (10.1.0.21), порт Gi0/8 «Room 2»")
        self.assertTrue(notice.body.startswith(
            "6 устройств замолчали разом в 00:00; молчат 6 из 6: "
            "Printer, room 2 (10.1.6.5), 10.1.6.6, 10.1.6.7"))
        self.assertEqual(notice.mail_subject,
                         "[MoonLan] КРИТИЧНО — Массовое отключение хостов: access-sw-1, порт Gi0/8")
        done = compose("port_hosts_down", subject, "critical", cleared, "en", names,
                       cleared=True, raised_at=T, now=T + 72)
        self.assertEqual(done.text().splitlines(), [
            "[MoonLan] CLEARED — Mass host outage",
            "access-sw-1 (10.1.0.21), port Gi0/8 “Room 2”",
            "6 of 6 devices answer again · cleared after 1 min 12 s",
        ])
        flap = compose("port_hosts_down", subject, "critical",
                       Text("flapping.raise", count=3, window=7200), "ru", names, head="FLAPPING")
        self.assertEqual(flap.body, "3 подъёма за 2 ч, уведомления приглушены")
        self.assertTrue(flap.head.startswith("[MoonLan] ФЛАППИНГ — "))

    def test_an_aggregate_a_device_a_bridge(self):
        lag = compose("lag_degraded", f"{CORE}:lag[Gi0/1+Gi0/2]", "warning",
                      cases()["lag_degraded"][1], "ru", names)
        self.assertEqual(lag.subject, "core-sw (10.1.0.10), LAG 1 · Gi0/1+Gi0/2")
        bare = compose("lag_degraded", f"{CORE}:lag[Gi0/1+Gi0/2]", "warning",
                       cases()["lag_degraded"][1], "en", None)
        self.assertEqual(bare.subject, "10.1.0.10, LAG Gi0/1+Gi0/2")
        host = compose("host_down", "02:ee:00:00:00:05", "warning", cases()["host_down"][1], "en", names)
        self.assertEqual(host.subject, "Printer, room 2 (10.1.6.5)")
        bridge = compose("unmanaged_bridge_detected", "02:ee:00:00:55:01", "warning",
                         cases()["unmanaged_bridge_detected"][1], "en", names)
        self.assertEqual(bridge.subject, "ap-hall (02:ee:00:00:55:01)")

    def test_syslog_has_the_code_of_the_type(self):
        for lang in ("en", "ru"):
            notice = compose("port_flapping", f"{ACCESS}:Gi0/3", "warning",
                             cases()["port_flapping"][1], lang, names)
            self.assertNotIn("\n", notice.syslog)
            self.assertIn(" port_flapping ", notice.syslog)

    def test_the_text_does_not_name_the_subject_again(self):
        for heading, alarm_type, subject, message, extra in events():
            for lang in ("en", "ru"):
                for named in (names, None):
                    notice = compose(alarm_type, subject, SEVERITIES[alarm_type], message,
                                     lang, named, **extra)
                    with self.subTest(heading, lang=lang, names=bool(named)):
                        for part in subject_parts(notice.subject):
                            self.assertNotIn(part, notice.body)

    def test_a_loops_clear_says_how_long_once(self):
        subject, _raised, cleared = cases()["loop_detected"]
        for lang, words in (("en", "the loop is gone, the port is back to normal "
                                   "(Loop Detection status 1) · cleared after 1 min 12 s"),
                            ("ru", "петля пропала, порт снова в норме (статус Loop Detection 1)"
                                   " · длилась 1 мин 12 с")):
            notice = compose("loop_detected", subject, "critical", cleared, lang, names,
                             cleared=True, raised_at=T, now=T + 72)
            self.assertEqual(notice.body, words)
        # alarms.message keeps its words
        self.assertEqual(cleared, "the loop is gone after 1 m 12 s; the port reports 1 again")

    def test_a_device_by_its_address(self):
        text = Text("new_mac.on_switch", who=Text("new_mac.unknown"), switch=Switch(ACCESS))
        known = compose("new_mac", "02:ee:00:00:00:07", "info", text, "en", names, now=T)
        self.assertEqual(known.subject, "10.1.6.77")
        unknown = compose("new_mac", "02:ee:00:00:00:08", "info", text, "en", names, now=T)
        self.assertEqual(unknown.subject, "02:ee:00:00:00:08")
        named = compose("new_mac", "02:ee:00:00:00:07", "info", text, "en",
                        lambda ref: "pc-7" if isinstance(ref, Device) else names(ref), now=T)
        self.assertEqual(named.subject, "pc-7 (10.1.6.77)")

    def test_the_manual_clear_has_no_duration(self):
        notice = compose("host_down", "02:ee:00:00:00:05", "warning", Text("manual.clear"),
                         "ru", names, cleared=True)
        self.assertEqual(notice.body, "снята вручную")


def subject_parts(line: str) -> list[str]:
    """What the second line names: names and addresses ("access-sw-1
    (10.1.0.21)" is both), and the port with its word"""
    parts = []
    for piece in line.split(", "):
        piece = piece.split(" «")[0].split(" “")[0]
        if piece.startswith(("port ", "порт ", "LAG ")):
            parts.append(piece)
            continue
        name, _, address = piece.partition(" (")
        parts += [name, address.rstrip(")")] if address else [name]
    return [p for p in parts if p and p not in ("the network", "вся сеть")]


class MomentTest(unittest.TestCase):
    """A moment in a notification, in the service's local time"""

    def zone(self, name):
        saved = os.environ.get("TZ")
        os.environ["TZ"] = name
        time.tzset()

        def back():
            if saved is None:
                os.environ.pop("TZ", None)
            else:
                os.environ["TZ"] = saved
            time.tzset()
        self.addCleanup(back)

    def test_today_this_year_another_year(self):
        for zone, clock in (("UTC", "07:55"), ("Europe/Moscow", "10:55")):
            self.zone(zone)
            with self.subTest(zone):
                at = M - 3600
                self.assertEqual(when(at, "at", "ru", M), f"в {clock}")
                self.assertEqual(when(at, "since", "en", M), f"since {clock}")
                self.assertEqual(when(at - DAY, "at", "ru", M), f"14 июня в {clock}")
                self.assertEqual(when(at - DAY, "since", "ru", M), f"с {clock} 14 июня")
                self.assertEqual(when(at - DAY, "at", "en", M), f"on 14 Jun at {clock}")
                self.assertEqual(when(at - DAY, "since", "en", M), f"since {clock} on 14 Jun")
                self.assertEqual(when(at - 365 * DAY, "at", "ru", M), f"15 июня 2026 в {clock}")
                self.assertEqual(when(at - 365 * DAY, "at", "en", M), f"on 15 Jun 2026 at {clock}")
                self.assertEqual(when(0, "at", "en", M), "at ?")

    def test_the_day_turns_at_local_midnight(self):
        # 20:59 UTC on 15 June is 23:59 in Moscow; half an hour later it
        # is still the 15th in UTC and already the 16th in Moscow
        evening = M + 12 * 3600 + 3 * 60 + 19
        later = evening + 31 * 60
        self.zone("Europe/Moscow")
        self.assertEqual(when(evening, "at", "ru", evening + 30), "в 23:59")
        self.assertEqual(when(evening, "at", "ru", later), "15 июня в 23:59")
        self.assertEqual(when(evening, "since", "en", later), "since 23:59 on 15 Jun")
        self.zone("UTC")
        self.assertEqual(when(evening, "at", "ru", later), "в 20:59")
        self.assertEqual(when(evening, "at", "en", evening + 4 * 3600), "on 15 Jun at 20:59")


class DurationTest(unittest.TestCase):
    def test_the_four_ranges(self):
        for seconds, en, ru in ((45, "45 s", "45 с"), (72, "1 min 12 s", "1 мин 12 с"),
                                (7500, "2 h 5 min", "2 ч 5 мин"),
                                (75 * 86400 + 14 * 3600 + 59, "75 d 14 h", "75 дн 14 ч")):
            self.assertEqual(duration(seconds, "en"), en)
            self.assertEqual(duration(seconds, "ru"), ru)

    def test_the_borders(self):
        # v0.8.17: days; the second unit is written at zero too
        for seconds, en, ru in ((59, "59 s", "59 с"), (60, "1 min 0 s", "1 мин 0 с"),
                                (3599, "59 min 59 s", "59 мин 59 с"),
                                (3600, "1 h 0 min", "1 ч 0 мин"),
                                (86399, "23 h 59 min", "23 ч 59 мин"),
                                (86400, "1 d 0 h", "1 дн 0 ч"),
                                (3 * 86400, "3 d 0 h", "3 дн 0 ч"),
                                (1814 * 3600 + 60, "75 d 14 h", "75 дн 14 ч")):
            with self.subTest(seconds):
                self.assertEqual(duration(seconds, "en"), en)
                self.assertEqual(duration(seconds, "ru"), ru)

    def test_the_english_held_is_the_saved_text(self):
        # plain() writes it; it has no days
        for seconds, text in ((45, "45 s"), (72, "1 m 12 s"), (7500, "2 h 5 m"),
                              (1814 * 3600 + 60, "1814 h 1 m")):
            self.assertEqual(held(seconds, "en"), text)
        self.assertEqual(held(1814 * 3600 + 60, "ru"), "75 дн 14 ч")

    def test_a_loop_gone_after_days(self):
        lasted = Text("loop_detected.held", seconds=1814 * 3600 + 60)
        self.assertEqual(lasted.render("en"), " after 1814 h 1 m")
        self.assertEqual(lasted.render("ru"), " через 75 дн 14 ч")

    def test_russian_plurals(self):
        for n, word in ((1, "1 устройство замолчало"), (3, "3 устройства замолчали"),
                        (5, "5 устройств замолчали"), (11, "11 устройств замолчали"),
                        (22, "22 устройства замолчали")):
            text = _mass_text(T, n, [PRINTER])
            self.assertTrue(text.render("ru").startswith(word), text.render("ru"))


class StaleRussianTest(UtcTest):
    """switch_stale in Russian (v0.8.17): what the map shows, after the
    start or saved before the restart; the English text is the saved one"""

    def test_after_the_start_and_before_the_restart(self):
        run = "на карте — данные последнего полного опроса после запуска службы"
        saved = "на карте — данные последнего полного опроса, сохранённые до перезапуска"
        for source, words in (("run", run), ("saved", saved)):
            message = stale_switch_message(
                "access-sw-1", {"answered": True, "polled_at": T, "source": source}, ACCESS)
            with self.subTest(source):
                self.assertIn("с 2027-01-01 00:00; " + words + ". ", message.render("ru"))
                notice = compose("switch_stale", ACCESS, "warning", message, "ru", names,
                                 now=T + 60)
                self.assertEqual(notice.body.split(". ")[0],
                                 "отвечает, но не завершил полный опрос с 00:00; " + words)
                self.assertNotIn("на карте —", str(message))


class StaleSinceStartTest(UtcTest):
    """switch_stale in Russian, nothing read since the start (v0.8.18):
    "на карте — пустой узел", with the dash since_poll has since
    v0.8.17, in the full text and in the notification's"""

    def test_the_dash(self):
        message = stale_switch_message(
            "access-sw-1", {"answered": False, "polled_at": 0, "started_at": T}, ACCESS)
        self.assertIn("с запуска службы в 2027-01-01 00:00; на карте — пустой узел. ",
                      message.render("ru"))
        notice = compose("switch_stale", ACCESS, "warning", message, "ru", names, now=T + 60)
        self.assertTrue(notice.body.split(". ")[0].endswith(
            " полный опрос с запуска службы в 00:00; на карте — пустой узел"), notice.body)
        # English keeps its words
        self.assertNotIn("—", message.render("en").split(". ")[0])


class LengthTest(unittest.TestCase):
    def test_telegram_fits_with_any_names(self):
        def long_names(ref):
            return "N" * 3000 if not isinstance(ref, Lag) else None

        subject, raised, _ = cases()["port_hosts_down"]
        notice = compose("port_hosts_down", subject, "critical", raised, "ru", long_names,
                         limit=TELEGRAM_LIMIT)
        self.assertLessEqual(len(notice.text()), TELEGRAM_LIMIT)
        self.assertIn("молчат 6 из 6", notice.text())
        self.assertIn("…", notice.text())


class OneLineTest(unittest.TestCase):
    def test_the_old_line_in_english(self):
        message = Text("lag_degraded.raise", up=1, total=2)
        self.assertEqual(
            one_line("lag_degraded", "10.1.0.10 LAG Gi0/1+Gi0/2", "warning", message),
            "[MoonLan] WARNING lag_degraded: 10.1.0.10 LAG Gi0/1+Gi0/2 — 1 of 2 LAG members are up")
        self.assertEqual(
            one_line("lag_degraded", "x", "warning", message, cleared=True, lang="ru"),
            "[MoonLan] СНЯТА lag_degraded: x — в работе 1 из 2 участников LAG")


class Channels(Notifier):
    """A notifier whose channels write down what they would send"""

    def __init__(self, config):
        super().__init__(config)
        self.sent = []

    def ready(self, channel):
        return True

    def shared(self, channel):
        return [Recipient("ops@example.test" if channel == "email" else "1")]

    def deliver(self, channel, recipients, text, severity="info", subject=None, html=None):
        self.sent.append((channel, text, subject))
        return 0


class NotifierTest(unittest.TestCase):
    def notifier(self):
        cfg = Config()
        cfg.alarm_notify = {"port_hosts_down": ["email", "telegram", "syslog"]}
        notifier = Channels(cfg)
        notifier.names = lambda: names
        return notifier

    def test_each_channel_in_its_form(self):
        notifier = self.notifier()
        subject, raised, cleared = cases()["port_hosts_down"]
        asyncio.run(notifier.notify("port_hosts_down", subject, "critical", raised))
        asyncio.run(notifier.notify("port_hosts_down", subject, "critical", cleared,
                                    cleared=True, raised_at=time.time() - 72))
        sent = {(c, i) for i, (c, _t, _s) in enumerate(notifier.sent)}
        self.assertEqual(len(sent), 6)
        by = {}
        for channel, text, mail in notifier.sent:
            by.setdefault(channel, []).append((text, mail))
        self.assertEqual(len(by["email"][0][0].splitlines()), 3)
        self.assertEqual(by["email"][0][1],
                         "[MoonLan] CRITICAL — Mass host outage: access-sw-1, port Gi0/8")
        self.assertIn("access-sw-1 (10.1.0.21), port Gi0/8 “Room 2”", by["telegram"][0][0])
        self.assertIn(" port_hosts_down ", by["syslog"][0][0])
        self.assertIn("cleared after 1 min 1", by["telegram"][1][0])

    def test_names_that_fail_cost_the_names_only(self):
        notifier = self.notifier()

        def broken():
            raise OSError("the database is locked")
        notifier.names = broken
        subject, raised, _ = cases()["port_hosts_down"]
        with self.assertLogs("moonlan.notify", logging.WARNING):
            asyncio.run(notifier.notify("port_hosts_down", subject, "critical", raised))
        self.assertIn("10.1.0.21, port Gi0/8", notifier.sent[0][1])

    def test_the_demo_logs_the_old_line(self):
        cfg = Config()
        cfg.alarm_notify = {"lag_degraded": ["syslog"]}
        notifier = Notifier(cfg, demo=True)
        with self.assertLogs("moonlan.notify", logging.INFO) as logs:
            asyncio.run(notifier.notify(
                "lag_degraded", f"{CORE}:lag[Gi0/1+Gi0/2]", "warning",
                Text("lag_degraded.raise", up=1, total=2), display="10.1.0.10 LAG Gi0/1+Gi0/2"))
        self.assertEqual(logs.records[0].getMessage(),
                         "NOTIFY (demo): [MoonLan] WARNING lag_degraded: 10.1.0.10 LAG "
                         "Gi0/1+Gi0/2 — 1 of 2 LAG members are up")


class NamesTest(unittest.TestCase):
    """alarm_names reads the notes and the switches when asked"""

    def test_from_the_notes_and_the_switches(self):
        rt = server.rt
        data = SwitchData(ip=ACCESS)
        data.sys_name = "access-sw-1"
        data.ports = {8: PortInfo(if_index=8, name="Gi0/8"),
                      9: PortInfo(if_index=9, name="Gi0/9")}
        data.port_labels = {9: "uplink to room 3"}
        notes = {
            f"sw:{CORE}": {"label": "core in the server room"},
            "host:02:ee:00:00:00:05": {"label": "Printer, room 2"},
            f"pseudo:{ACCESS}:Gi0/8": {"label": "Room 2"},
        }
        topology = {
            "hosts": [{"mac": "02:ee:00:00:00:06", "name": "pc-6.example.test"}],
            "bridges": [{"chassis_id": "02:ee:00:00:55:01", "name": "ap-hall"}],
            "switches": [],
        }
        with mock.patch.object(rt.db, "notes", return_value=notes), \
                mock.patch.object(rt.state, "as_dict", return_value=topology), \
                mock.patch.dict(rt.switch_data, {ACCESS: data}, clear=True):
            name = alarm_names.namer()
            self.assertEqual(name(Switch(ACCESS)), "access-sw-1")
            self.assertEqual(name(Switch(CORE)), "core in the server room")
            self.assertEqual(name(Device("02:ee:00:00:00:05")), "Printer, room 2")
            self.assertEqual(name(Device("02:ee:00:00:00:06")), "pc-6.example.test")
            self.assertIsNone(name(Device("02:ee:00:00:00:99")))
            self.assertEqual(name(Port(ACCESS, "Gi0/8")), "Room 2")
            self.assertEqual(name(Port(ACCESS, "Gi0/9")), "uplink to room 3")
            self.assertIsNone(name(Lag(ACCESS, "Gi0/1+Gi0/2")))
            self.assertEqual(name(Bridge("02:ee:00:00:55:01")), "ap-hall")


if __name__ == "__main__":
    unittest.main()
