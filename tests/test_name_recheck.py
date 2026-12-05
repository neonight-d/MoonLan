"""Names from reverse DNS checked again once a day (v0.8.19).

MoonLan took a host's name from reverse DNS once and kept it for good:
on the network this was written for a phone kept a provider's
placeholder name for months after its record was gone. A seventh loop
— not in _build_map, so the effects fixture stays as it is, and not in
the demo — asks again about every name a day after its last check, the
oldest first, thirty a pass. An answer is one of three: a name, surely
no record (the name is taken off, and the hourly search looks for one
again), or nothing either way (the name stays, asked again in an
hour). A change and a removal are journal events of "devices".

Run with:  python -m unittest discover -s tests
"""

import asyncio
import contextlib
import io
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from service_fixture import SWITCHES  # noqa: E402,F401

from moonlan import journal, lifecycle, server  # noqa: E402
from moonlan.db import Database  # noqa: E402
from moonlan.mapping import hosts  # noqa: E402
from web_source import strings  # noqa: E402

DAY = 86400


def mac(n):
    return f"02:ee:00:00:01:{n:02x}"


class OutcomeTest(unittest.IsolatedAsyncioTestCase):
    """reverse_dns_outcome: what socket.gethostbyaddr's answer means"""

    async def outcome(self, effect):
        def lookup(ip):
            if isinstance(effect, BaseException):
                raise effect
            if callable(effect):
                return effect(ip)
            return effect, [], [ip]
        with mock.patch.object(hosts.socket, "gethostbyaddr", lookup):
            return await hosts.reverse_dns_outcome("10.1.6.5")

    async def test_a_name(self):
        self.assertEqual(await self.outcome("pc-1.example.test"), ("name", "pc-1.example.test"))

    async def test_surely_no_record(self):
        for exc in (socket.herror(1, "Unknown host"), socket.herror(4, "No address associated with name"),
                    socket.gaierror(socket.EAI_NONAME, "Name or service not known")):
            with self.subTest(exc):
                self.assertEqual(await self.outcome(exc), ("missing", ""))

    async def test_nothing_either_way(self):
        for exc in (socket.herror(2, "Host name lookup failure"), socket.herror(3, "Unknown server error"),
                    socket.gaierror(socket.EAI_AGAIN, "Temporary failure"), OSError("network is down"),
                    TimeoutError()):
            with self.subTest(exc):
                self.assertEqual(await self.outcome(exc), ("unknown", ""))

    async def test_a_timeout(self):
        def slow(ip):
            time.sleep(0.3)
            return "late.example.test", [], [ip]
        with mock.patch.object(hosts, "DNS_TIMEOUT", 0.05):
            self.assertEqual(await self.outcome(slow), ("unknown", ""))

    async def test_the_old_lookup_is_as_it_was(self):
        # the effects fixture replaces it: it stays, with its two answers
        self.assertTrue(callable(hosts._reverse_dns))
        with mock.patch.object(hosts.socket, "gethostbyaddr", side_effect=socket.herror(1, "x")):
            self.assertEqual(await hosts._reverse_dns("10.1.6.5"), "")


class DbCase(unittest.IsolatedAsyncioTestCase):
    """A database of its own, rt's DNS memory saved and given back"""

    def setUp(self):
        self._db = server.rt.db
        self._tmp = tempfile.TemporaryDirectory()
        server.rt.db = Database(Path(self._tmp.name) / "names.db")
        self._checked = dict(server.rt.dns_checked)
        self._unsure = set(server.rt.dns_unsure)
        server.rt.dns_checked.clear()
        server.rt.dns_unsure.clear()
        self.answers = {}
        self.asked = []
        # every PTR record (v0.8.20): nothing either way unless a test
        # gives the records — no test asks a real DNS
        self.ptr = {}
        self.ptr_asked = []

    def tearDown(self):
        server.rt.db.close()
        server.rt.db = self._db
        server.rt.dns_checked.clear()
        server.rt.dns_checked.update(self._checked)
        server.rt.dns_unsure.clear()
        server.rt.dns_unsure.update(self._unsure)
        self._tmp.cleanup()

    def host(self, n, name, ip=None):
        with server.rt.db._lock, server.rt.db._conn:
            server.rt.db._conn.execute(
                "INSERT INTO hosts (mac, ip, name, first_seen, last_seen) VALUES (?, ?, ?, 1, 1)",
                (mac(n), ip if ip is not None else f"10.1.6.{n}", name))

    async def fake(self, ip):
        self.asked.append(ip)
        return self.answers.get(ip, ("name", "same"))

    async def fake_ptr(self, ip):
        self.ptr_asked.append(ip)
        answer = self.ptr.get(ip, ("unknown", []))
        return answer() if callable(answer) else answer

    async def recheck(self, now=None):
        with mock.patch.object(hosts, "reverse_dns_outcome", self.fake), \
                mock.patch.object(hosts, "reverse_dns_names", self.fake_ptr), \
                mock.patch.object(hosts.time, "time", return_value=now or 1_000_000.0):
            return await hosts.recheck_names()

    def names(self):
        return {m: name for m, _, name in server.rt.db.hosts_with_name()}

    def events(self):
        return [(e["event"], e["mac"], e["details"]) for e in server.rt.db.journal(100)]


class RecheckTest(DbCase):
    async def test_three_outcomes(self):
        self.host(1, "same")
        self.host(2, "old.example.test")
        self.host(3, "unused.example.test")
        self.host(4, "kept.example.test")
        self.answers = {"10.1.6.2": ("name", "new.example.test"), "10.1.6.3": ("missing", ""),
                        "10.1.6.4": ("unknown", "")}
        with self.assertLogs("moonlan", level="INFO") as logged:
            counts = await self.recheck()
        self.assertEqual(counts, {"checked": 4, "changed": 1, "removed": 1})
        self.assertEqual(self.names(), {mac(1): "same", mac(2): "new.example.test", mac(4): "kept.example.test"})
        self.assertEqual(sorted(self.events()), sorted([
            ("dns_name_changed", mac(2), "old.example.test → new.example.test"),
            ("dns_name_cleared", mac(3), "unused.example.test")]))
        self.assertEqual([r.getMessage() for r in logged.records],
                         ["Reverse DNS recheck: 4 checked, 1 changed, 1 removed"])
        self.assertEqual(server.rt.dns_unsure, {mac(4)})
        # a name taken off goes back to the hourly search for one
        self.assertIn((mac(3), "10.1.6.3"), server.rt.db.hosts_without_name())

    async def test_nothing_changed_says_nothing(self):
        self.host(1, "same")
        with self.assertNoLogs("moonlan", level="INFO"):
            counts = await self.recheck()
        self.assertEqual(counts, {"checked": 1, "changed": 0, "removed": 0})
        self.assertEqual(self.events(), [])

    async def test_a_day_and_an_hour(self):
        self.host(1, "same")
        self.host(2, "kept.example.test")
        self.answers = {"10.1.6.2": ("unknown", "")}
        start = 1_000_000.0
        await self.recheck(start)
        self.assertEqual(sorted(self.asked), ["10.1.6.1", "10.1.6.2"])
        # the same name kept: its time noted, nothing else
        self.assertEqual(server.rt.dns_checked, {mac(1): start, mac(2): start})
        self.asked.clear()
        await self.recheck(start + 3599)
        self.assertEqual(self.asked, [])
        # an answer of nothing either way: again in an hour
        await self.recheck(start + 3600)
        self.assertEqual(self.asked, ["10.1.6.2"])
        self.asked.clear()
        # now it answers: back to once a day
        self.answers = {}
        await self.recheck(start + 7200)
        self.assertEqual(self.asked, ["10.1.6.2"])
        self.assertEqual(server.rt.dns_unsure, set())
        self.asked.clear()
        await self.recheck(start + DAY - 1)
        self.assertEqual(self.asked, [])
        await self.recheck(start + DAY)
        self.assertEqual(self.asked, ["10.1.6.1"])
        self.asked.clear()
        await self.recheck(start + 7200 + DAY)
        self.assertEqual(self.asked, ["10.1.6.2"])

    async def test_thirty_a_pass_the_oldest_first(self):
        for n in range(1, 41):
            self.host(n, "same")
        now = 1_000_000.0
        # ten checked long ago, the rest never since the start
        for n in range(31, 41):
            server.rt.dns_checked[mac(n)] = now - 3 * DAY - n
        counts = await self.recheck(now)
        self.assertEqual(counts["checked"], 30)
        # never checked counts as the oldest of all
        asked = set(self.asked)
        self.assertEqual(len(asked), 30)
        self.assertEqual(len(asked & {f"10.1.6.{n}" for n in range(1, 31)}), 30)
        self.asked.clear()
        await self.recheck(now + 60)
        # the next pass: the ten left, the oldest of them first in line
        self.assertEqual(sorted(self.asked), sorted(f"10.1.6.{n}" for n in range(31, 41)))

    async def test_without_an_ip_or_a_name_not_asked(self):
        self.host(1, "")
        self.host(2, "noip.example.test", ip="")
        counts = await self.recheck()
        self.assertEqual((counts["checked"], self.asked), (0, []))

    async def test_a_note_s_name_is_not_touched(self):
        self.host(3, "unused.example.test")
        server.rt.db.set_note("host:" + mac(3), "Room 2 phone", "on the desk", "manual", "anna", 1.0)
        self.answers = {"10.1.6.3": ("missing", "")}
        await self.recheck()
        self.assertEqual(self.names(), {})
        note = server.rt.db.note("host:" + mac(3))
        self.assertEqual((note["label"], note["note"]), ("Room 2 phone", "on the desk"))


class HoldTest(DbCase):
    """A name the recheck took off is not taken back by that host for
    seven days (v0.8.20), by the journal — a restart keeps it"""

    def setUp(self):
        super().setUp()
        self._held = {m: dict(n) for m, n in server.rt.dns_held.items()}
        server.rt.dns_held.clear()
        server.rt._dns_attempts.clear()
        self.lookups = {}

    def tearDown(self):
        server.rt.dns_held.clear()
        server.rt.dns_held.update(self._held)
        server.rt._dns_attempts.clear()
        super().tearDown()

    async def lookup(self, ip):
        return self.lookups.get(ip, "")

    async def resolve(self, now):
        server.rt._dns_attempts.clear()
        with mock.patch.object(hosts, "_reverse_dns", self.lookup), \
                mock.patch.object(hosts.time, "time", return_value=now):
            await hosts.resolve_names()

    async def clear_by_recheck(self, now):
        self.host(3, "unused.example.test")
        self.answers = {"10.1.6.3": ("missing", "")}
        await self.recheck(now)
        self.assertEqual(self.names(), {})

    async def test_the_same_name_is_held_another_one_taken(self):
        now = 1_000_000.0
        await self.clear_by_recheck(now)
        self.lookups = {"10.1.6.3": "unused.example.test"}
        with self.assertLogs("moonlan", level="INFO") as logged:
            await self.resolve(now + 3600)
        self.assertEqual(self.names(), {})
        self.assertEqual([r.getMessage() for r in logged.records],
                         ["Reverse DNS: held back 1 names removed in the last 7 days"])
        # in another case too: DNS names are not case-sensitive
        self.lookups = {"10.1.6.3": "UNUSED.example.test"}
        await self.resolve(now + 7200)
        self.assertEqual(self.names(), {})
        self.lookups = {"10.1.6.3": "phone-3.example.test"}
        await self.resolve(now + 10800)
        self.assertEqual(self.names(), {mac(3): "phone-3.example.test"})
        self.assertEqual(self.events(), [("dns_name_cleared", mac(3), "unused.example.test")])

    async def test_seven_days_and_a_second(self):
        now = 1_000_000.0
        await self.clear_by_recheck(now)
        self.lookups = {"10.1.6.3": "unused.example.test"}
        await self.resolve(now + 7 * DAY)
        self.assertEqual(self.names(), {})
        await self.resolve(now + 7 * DAY + 1)
        self.assertEqual(self.names(), {mac(3): "unused.example.test"})

    async def test_a_restart_keeps_it(self):
        now = 1_000_000.0
        await self.clear_by_recheck(now)
        # a new process: nothing in memory, the same journal
        server.rt.dns_held.clear()
        server.rt.dns_checked.clear()
        with mock.patch.object(hosts.time, "time", return_value=now + DAY):
            await hosts.load_held_names()
        self.assertEqual(server.rt.dns_held, {mac(3): {"unused.example.test": now}})
        self.lookups = {"10.1.6.3": "unused.example.test"}
        await self.resolve(now + DAY + 60)
        self.assertEqual(self.names(), {})
        # and a journal older than seven days holds nothing
        with mock.patch.object(hosts.time, "time", return_value=now + 8 * DAY):
            await hosts.load_held_names()
        self.assertEqual(server.rt.dns_held, {})

    async def test_only_its_own_host(self):
        now = 1_000_000.0
        await self.clear_by_recheck(now)
        self.host(4, "")
        self.lookups = {"10.1.6.3": "unused.example.test", "10.1.6.4": "unused.example.test"}
        await self.resolve(now + 3600)
        self.assertEqual(self.names(), {mac(4): "unused.example.test"})

    async def test_the_recheck_does_not_write_a_held_name(self):
        now = 1_000_000.0
        await self.clear_by_recheck(now)
        self.lookups = {"10.1.6.3": "phone-3.example.test"}
        await self.resolve(now + 3600)
        self.answers = {"10.1.6.3": ("name", "unused.example.test")}
        with self.assertLogs("moonlan", level="INFO") as logged:
            counts = await self.recheck(now + 2 * DAY)
        self.assertEqual((counts["changed"], counts["removed"]), (0, 0))
        self.assertEqual(self.names(), {mac(3): "phone-3.example.test"})
        self.assertIn("Reverse DNS: held back 1 names removed in the last 7 days",
                      [r.getMessage() for r in logged.records])
        self.assertEqual(len(self.events()), 1)

    async def test_the_journal_s_query(self):
        db = server.rt.db
        db.add_event(100.0, "dns_name_cleared", mac(1), "A.example.test")
        db.add_event(200.0, "dns_name_cleared", mac(1), "b.example.test")
        db.add_event(50.0, "dns_name_cleared", mac(2), "old.example.test")
        db.add_event(300.0, "dns_name_changed", mac(2), "x → y")
        self.assertEqual(db.recently_cleared_names(90.0),
                         {mac(1): {"a.example.test": 100.0, "b.example.test": 200.0}})


class EveryPtrTest(DbCase):
    """Several PTR records of an address do not change the name (v0.8.20)"""

    async def test_three_records_in_any_order_ten_passes(self):
        self.host(5, "b.example.test")
        records = ["a.example.test", "b.example.test", "c.example.test"]
        now = 1_000_000.0
        for n in range(10):
            order = records[n % 3:] + records[:n % 3]
            # gethostbyaddr gives the first of them, DNS the lot
            self.answers = {"10.1.6.5": ("name", order[0])}
            self.ptr = {"10.1.6.5": ("name", order)}
            await self.recheck(now + n * DAY)
            self.assertEqual(self.names(), {mac(5): "b.example.test"})
        self.assertEqual(self.events(), [])

    async def test_not_among_them_gethostbyaddr_s_answer(self):
        self.host(5, "old.example.test")
        self.answers = {"10.1.6.5": ("name", "b.example.test")}
        self.ptr = {"10.1.6.5": ("name", ["c.example.test", "b.example.test"])}
        await self.recheck()
        self.assertEqual(self.names(), {mac(5): "b.example.test"})
        self.assertEqual(self.events(), [("dns_name_changed", mac(5), "old.example.test → b.example.test")])

    async def test_none_from_gethostbyaddr_the_first_by_name(self):
        self.host(5, "old.example.test")
        self.answers = {"10.1.6.5": ("missing", "")}
        self.ptr = {"10.1.6.5": ("name", ["c.example.test", "a.example.test", "b.example.test"])}
        await self.recheck()
        self.assertEqual(self.names(), {mac(5): "a.example.test"})
        self.assertEqual(self.events(), [("dns_name_changed", mac(5), "old.example.test → a.example.test")])

    async def test_the_same_name_asks_no_further(self):
        # gethostbyaddr through NSS, /etc/hosts included: the same name
        self.host(5, "files.example.test")
        self.answers = {"10.1.6.5": ("name", "files.example.test")}
        await self.recheck()
        self.assertEqual(self.ptr_asked, [])
        # in another case it is the same name too
        self.answers = {"10.1.6.5": ("name", "FILES.example.test")}
        await self.recheck(1_000_000.0 + DAY)
        self.assertEqual(self.ptr_asked, [])
        self.assertEqual(self.events(), [])

    async def test_missing_records_and_no_answer(self):
        self.host(5, "gone.example.test")
        self.host(6, "kept.example.test")
        self.answers = {"10.1.6.5": ("missing", ""), "10.1.6.6": ("missing", "")}
        self.ptr = {"10.1.6.5": ("missing", []), "10.1.6.6": ("name", ["kept.example.test"])}
        await self.recheck()
        self.assertEqual(self.names(), {mac(6): "kept.example.test"})
        self.assertEqual(self.events(), [("dns_name_cleared", mac(5), "gone.example.test")])

    async def test_every_record_unknown_keeps_step_one(self):
        self.host(5, "old.example.test")
        self.answers = {"10.1.6.5": ("name", "new.example.test")}
        self.ptr = {"10.1.6.5": ("unknown", [])}
        with self.assertLogs("moonlan", level="DEBUG") as logged:
            await self.recheck()
        self.assertEqual(self.names(), {mac(5): "new.example.test"})
        self.assertIn("Reverse DNS recheck: every PTR record of 10.1.6.5 not read",
                      [r.getMessage() for r in logged.records])

    async def test_without_dnspython_as_in_v0_8_19(self):
        self.host(5, "b.example.test")
        self.answers = {"10.1.6.5": ("name", "a.example.test")}
        self.ptr = {"10.1.6.5": ("name", ["a.example.test", "b.example.test"])}
        with mock.patch.object(hosts, "DNSPYTHON", False):
            await self.recheck()
        self.assertEqual(self.ptr_asked, [])
        self.assertEqual(self.names(), {mac(5): "a.example.test"})
        with mock.patch.object(lifecycle, "DNSPYTHON", False), \
                self.assertLogs("moonlan", level="INFO") as logged:
            lifecycle.log_dns_tools()
        self.assertEqual([r.getMessage() for r in logged.records],
                         ["dnspython not installed: the daily DNS recheck compares one name only"])
        with mock.patch.object(lifecycle, "DNSPYTHON", True), self.assertNoLogs("moonlan", level="INFO"):
            lifecycle.log_dns_tools()


class PtrNamesTest(unittest.IsolatedAsyncioTestCase):
    """reverse_dns_names: dnspython's answer, normalised (v0.8.20)"""

    async def names(self, effect):
        def lookup(ip):
            if isinstance(effect, BaseException):
                raise effect
            return effect
        with mock.patch.object(hosts, "ptr_lookup", lookup):
            return await hosts.reverse_dns_names("10.1.6.5")

    async def test_normalised(self):
        self.assertEqual(await self.names(["B.Example.Test.", "a.example.test.", "b.example.test"]),
                         ("name", ["b.example.test", "a.example.test"]))

    async def test_missing(self):
        import dns.resolver
        self.assertEqual(await self.names(dns.resolver.NXDOMAIN()), ("missing", []))
        self.assertEqual(await self.names(dns.resolver.NoAnswer()), ("missing", []))
        self.assertEqual(await self.names([]), ("missing", []))

    async def test_unknown(self):
        import dns.exception
        import dns.resolver
        for exc in (dns.exception.Timeout(), dns.resolver.NoNameservers(), OSError("down"), ValueError("x")):
            with self.subTest(exc):
                self.assertEqual(await self.names(exc), ("unknown", []))

    async def test_without_dnspython(self):
        with mock.patch.object(hosts, "DNSPYTHON", False):
            self.assertEqual(await self.names(["a.example.test"]), ("unknown", []))

    def test_the_import_failing(self):
        # a process where dnspython cannot be imported: MoonLan's module
        # still loads, and says so
        root = Path(__file__).resolve().parent.parent
        code = ("import sys; sys.modules['dns'] = None\n"
                "from moonlan.mapping import hosts\n"
                "import asyncio\n"
                "print(hosts.DNSPYTHON, asyncio.run(hosts.reverse_dns_names('10.1.6.5')))")
        done = subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True, text=True,
                              timeout=60, env={**os.environ, "PYTHONPATH": str(root)})
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.strip(), "False ('unknown', [])")

    def test_the_system_resolver_and_the_timeout(self):
        import dns.resolver
        made = []

        class Resolver:
            def __init__(self):
                made.append(self)

            def resolve(self, name, kind):
                self.asked = (name.to_text(), kind)
                return [mock.Mock(target=mock.Mock(to_text=lambda: "a.example.test."))]
        with mock.patch.object(dns.resolver, "Resolver", Resolver):
            self.assertEqual(hosts.ptr_lookup("10.1.6.5"), ["a.example.test."])
        resolver = made[0]
        self.assertEqual(resolver.asked, ("5.6.1.10.in-addr.arpa.", "PTR"))
        self.assertEqual((resolver.timeout, resolver.lifetime), (hosts.DNS_TIMEOUT, hosts.DNS_TIMEOUT))


class JournalTest(unittest.TestCase):
    def test_both_events_are_devices(self):
        for event in ("dns_name_changed", "dns_name_cleared"):
            with self.subTest(event):
                self.assertEqual(journal.EVENT_GROUP[event], "devices")

    def test_words_on_the_page(self):
        en, ru = strings("en"), strings("ru")
        self.assertEqual(en["ev_dns_name_changed"], "DNS name changed")
        self.assertEqual(en["ev_dns_name_cleared"], "DNS name removed")
        self.assertEqual(ru["ev_dns_name_changed"], "Имя из DNS изменилось")
        self.assertEqual(ru["ev_dns_name_cleared"], "Имя из DNS снято")


class LoopTest(unittest.IsolatedAsyncioTestCase):
    def test_the_demo_does_not_start_it(self):
        demo = server.rt.config.demo
        try:
            server.rt.config.demo = False
            names = [loop.__name__ for loop in lifecycle.loops()]
            self.assertEqual(len(names), 7)
            self.assertEqual(names[-1], "periodic_name_recheck")
            server.rt.config.demo = True
            names = [loop.__name__ for loop in lifecycle.loops()]
            self.assertEqual(len(names), 6)
            self.assertNotIn("periodic_name_recheck", names)
        finally:
            server.rt.config.demo = demo

    async def test_five_minutes_then_every_ten(self):
        slept, passes = [], []

        async def sleep(seconds):
            slept.append(seconds)
            if len(slept) > 3:
                raise asyncio.CancelledError

        async def recheck():
            passes.append(len(slept))
            if len(passes) == 2:
                raise RuntimeError("DNS server on fire")

        with mock.patch.object(lifecycle.asyncio, "sleep", sleep), \
                mock.patch.object(lifecycle, "recheck_names", recheck), \
                contextlib.redirect_stderr(io.StringIO()), \
                self.assertLogs("moonlan", level="ERROR") as logged:
            with self.assertRaises(asyncio.CancelledError):
                await lifecycle.periodic_name_recheck()
        self.assertEqual(slept, [300, 600, 600, 600])
        # a pass that failed is logged, and the loop goes on
        self.assertEqual(passes, [1, 2, 3])
        self.assertIn("Reverse DNS recheck failed", logged.output[0])

    def test_not_in_the_map_s_build(self):
        build = (Path(hosts.__file__).parent / "build.py").read_text(encoding="utf-8")
        self.assertNotIn("recheck_names", build)
        self.assertNotIn("reverse_dns_outcome", build)


if __name__ == "__main__":
    unittest.main()
