"""Telegram with a bold first line and a mark (v0.8.16).

The first line of a Telegram notification is the mark of its kind and
the head in bold, in the Bot API's HTML: 🔴 critical, 🟠 warning, 🔵 info,
✅ a clear, 🔁 flapping, its start and its end. parse_mode is sent for
the alarms and a channel's check only; the bot's own messages — a code,
a link — are as they were. Everything put in is escaped. The 4096
characters are the visible text. Should Telegram refuse the markup, the
same message goes once as plain text, and the log says so once. A mail
and syslog stay plain text.

Run with:  python -m unittest discover -s tests
"""

import asyncio
import html
import io
import re
import sys
import time
import unittest
import unittest.mock
import urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import service_fixture  # noqa: E402,F401  (a config for server)
from test_notification_texts import ACCESS, cases, names  # noqa: E402
from test_subscriptions import Setup  # noqa: E402

from moonlan import notify  # noqa: E402
from moonlan.alarm_texts import TELEGRAM_LIMIT, Lag, Text  # noqa: E402
from moonlan.config import Config  # noqa: E402
from moonlan.notify import Notifier, Recipient  # noqa: E402


def refusal(words: str, code: int = 400) -> urllib.error.HTTPError:
    body = ('{"ok":false,"error_code":%d,"description":"%s"}' % (code, words)).encode()
    return urllib.error.HTTPError("https://api.telegram.org/bot…/sendMessage", code,
                                  "Bad Request", {}, io.BytesIO(body))


class Bot:
    """The Bot API's sendMessage, refusing what it is told to"""

    def __init__(self, refuse=None):
        self.calls = []
        self.refuse = refuse

    def __call__(self, method, payload=None, timeout=10):
        self.calls.append(dict(payload or {}))
        if self.refuse and "parse_mode" in (payload or {}):
            raise self.refuse()
        return {"ok": True}


def notifier(bot=None, names_of=names) -> Notifier:
    cfg = Config()
    cfg.notifications.telegram.enabled = True
    cfg.notifications.telegram.bot_token = "1:TEST"
    cfg.notifications.telegram.chat_ids = [100]
    cfg.notifications.cooldown_seconds = 0
    cfg.alarm_notify = {t: ["telegram"] for t in cases()}
    n = Notifier(cfg)
    n.telegram_call = bot or Bot()
    n.names = (lambda: names_of) if names_of else None
    return n


def visible(markup: str) -> str:
    """What Telegram shows of a message in its HTML"""
    return html.unescape(re.sub(r"</?b>", "", markup))


class MarkTest(unittest.TestCase):
    def sent(self, *args, **kwargs):
        bot = Bot()
        asyncio.run(notifier(bot).notify(*args, **kwargs))
        return bot.calls[-1]

    def test_a_mark_for_each_head(self):
        subject, raised, cleared = cases()["port_hosts_down"]
        for severity, sign in (("critical", "🔴"), ("warning", "🟠"), ("info", "🔵")):
            with self.subTest(severity):
                call = self.sent("port_hosts_down", subject, severity, raised)
                self.assertEqual(call["parse_mode"], "HTML")
                first = call["text"].splitlines()[0]
                self.assertTrue(first.startswith(sign + " <b>[MoonLan] "), first)
                self.assertTrue(first.endswith("</b>"))
        cleared_call = self.sent("port_hosts_down", subject, "critical", cleared, cleared=True,
                                 raised_at=time.time() - 72)
        self.assertTrue(cleared_call["text"].startswith("✅ <b>[MoonLan] CLEARED — "))
        for words in (Text("flapping.raise", count=3, window=7200), Text("flapping.ended")):
            with self.subTest(words.key):
                call = self.sent("port_hosts_down", subject, "critical", words, head="FLAPPING")
                self.assertTrue(call["text"].startswith("🔁 <b>[MoonLan] FLAPPING — "))

    def test_the_lines_after_the_first_are_as_before(self):
        subject, raised, _ = cases()["port_hosts_down"]
        call = self.sent("port_hosts_down", subject, "critical", raised)
        lines = call["text"].splitlines()
        self.assertEqual(len(lines), 3)
        self.assertEqual(lines[1], "access-sw-1 (10.1.0.21), port Gi0/8 “Room 2”")
        self.assertNotIn("<b>", "".join(lines[1:]))


class EscapeTest(unittest.TestCase):
    def test_what_is_put_in_is_text(self):
        def tricky(ref):
            if isinstance(ref, Lag):
                return None
            return {"Switch": "<script>", "Port": "A & B"}.get(type(ref).__name__)

        bot = Bot()
        subject, raised, _ = cases()["port_hosts_down"]
        asyncio.run(notifier(bot, tricky).notify("port_hosts_down", subject, "critical", raised))
        markup = bot.calls[-1]["text"]
        self.assertNotIn("<script>", markup)
        self.assertIn("&lt;script&gt; (10.1.0.21), port Gi0/8 “A &amp; B”", markup)
        self.assertEqual(visible(markup).splitlines()[1], "<script> (10.1.0.21), port Gi0/8 “A & B”")
        # only the bold of the first line is markup
        self.assertEqual(re.findall(r"<[^>]*>", markup), ["<b>", "</b>"])

    def test_the_title_too(self):
        markup = notify.telegram_html(["[MoonLan] a <i>title</i> & co", "x"], "🔵")
        self.assertEqual(markup, "🔵 <b>[MoonLan] a &lt;i&gt;title&lt;/i&gt; &amp; co</b>\nx")


class LengthTest(unittest.TestCase):
    def test_the_visible_text_fits_with_long_names(self):
        def long_names(ref):
            return "N&<" * 1500 if not isinstance(ref, Lag) else None

        bot = Bot()
        subject, raised, _ = cases()["port_hosts_down"]
        asyncio.run(notifier(bot, long_names).notify("port_hosts_down", subject, "critical",
                                                      raised))
        shown = visible(bot.calls[-1]["text"])
        self.assertLessEqual(notify.visible_length(shown), TELEGRAM_LIMIT)
        self.assertIn("…", shown)

    def test_the_mark_counts_against_the_limit(self):
        # 🔴 is two UTF-16 code units, ✅ one; and the space after either
        limits = []
        real = notify.compose

        def compose(*args, **kwargs):
            limits.append(kwargs.get("limit"))
            return real(*args, **kwargs)

        subject, raised, cleared = cases()["port_hosts_down"]
        n = notifier()
        with unittest.mock.patch.object(notify, "compose", compose):
            asyncio.run(n.notify("port_hosts_down", subject, "critical", raised))
            asyncio.run(n.notify("port_hosts_down", subject, "critical", cleared, cleared=True))
        self.assertEqual(limits, [TELEGRAM_LIMIT - 3, TELEGRAM_LIMIT - 2])


class PlainAgainTest(unittest.TestCase):
    def test_refused_markup_goes_once_as_plain_text(self):
        bot = Bot(refuse=lambda: refusal("Bad Request: can't parse entities: unsupported tag"))
        subject, raised, _ = cases()["port_hosts_down"]
        n = notifier(bot)
        with self.assertLogs("moonlan.notify", "WARNING") as logs:
            asyncio.run(n.notify("port_hosts_down", subject, "critical", raised))
        self.assertEqual(len(bot.calls), 2)
        self.assertEqual(bot.calls[0]["parse_mode"], "HTML")
        self.assertNotIn("parse_mode", bot.calls[1])
        self.assertTrue(bot.calls[1]["text"].startswith("[MoonLan] CRITICAL — Mass host outage\n"))
        self.assertEqual(visible(bot.calls[0]["text"]), "🔴 " + bot.calls[1]["text"])
        self.assertEqual(len(logs.records), 1)
        self.assertIn("sent as plain text", logs.records[0].getMessage())
        self.assertIn("a shared recipient", logs.records[0].getMessage())

    def test_another_refusal_is_a_failure_and_no_retry(self):
        bot = Bot(refuse=lambda: refusal("Bad Request: chat not found"))
        n = notifier(bot)
        with self.assertLogs("moonlan.notify", "ERROR"):
            failed = n.deliver("telegram", [Recipient("100")], "plain", html="<b>plain</b>")
        self.assertEqual((failed, len(bot.calls)), (1, 1))


class WhereTest(unittest.TestCase):
    """parse_mode for the alarms and the checks; the bot's own words
    without it; a mail and syslog without marks or markup"""

    def test_the_checks_have_it_the_bots_words_do_not(self):
        s = Setup(self)
        s.notifier.send_each = Notifier.send_each.__get__(s.notifier)
        s.accounts.confirm_subscription(s.anna, "telegram", "555", time.time())
        s.subs.test(s.anna, "anna", "telegram", "en")
        self.assertEqual(s.bot.sent[-1]["parse_mode"], "HTML")
        self.assertTrue(s.bot.sent[-1]["text"].startswith("🔵 <b>[MoonLan] "))
        s.subs._reply(555, "Linked: anna & co")
        self.assertEqual(s.bot.sent[-1], {"chat_id": 555, "text": "Linked: anna & co"})

    def test_the_settings_check(self):
        markup = notify.check_html("[MoonLan] INFO test: Settings — a test, sent by a&b")
        self.assertEqual(markup, "🔵 <b>[MoonLan] INFO test: Settings — a test, sent by a&amp;b</b>")
        from moonlan.routes import settings as routes_settings
        source = Path(routes_settings.__file__).read_text(encoding="utf-8")
        self.assertIn("html=notify.check_html(text)", source)

    def test_mail_and_syslog_are_plain(self):
        sent = []

        class Recording(Notifier):
            def ready(self, channel):
                return True

            def send_each(self, channel, recipients, text, severity="info", subject=None,
                          html=None):
                sent.append((channel, text, subject, html))
                return []

        cfg = Config()
        cfg.notifications.email.mail_to = ["ops@example.test"]
        cfg.alarm_notify = {"port_hosts_down": ["email", "syslog"]}
        n = Recording(cfg)
        n.names = lambda: names
        subject, raised, _ = cases()["port_hosts_down"]
        asyncio.run(n.notify("port_hosts_down", subject, "critical", raised))
        self.assertEqual({c for c, *_ in sent}, {"email", "syslog"})
        for channel, text, mail_subject, markup in sent:
            with self.subTest(channel):
                self.assertIsNone(markup)
                for sign in notify.MARKS.values():
                    self.assertNotIn(sign, text + (mail_subject or ""))
                self.assertNotIn("<b>", text)

    def test_the_demo_line_is_as_before(self):
        cfg = Config()
        cfg.alarm_notify = {"port_hosts_down": ["telegram"]}
        demo = Notifier(cfg, demo=True)
        subject, raised, _ = cases()["port_hosts_down"]
        with self.assertLogs("moonlan.notify", "INFO") as logs:
            asyncio.run(demo.notify("port_hosts_down", subject, "critical", raised,
                                    display=f"{ACCESS} Gi0/8"))
        line = logs.records[0].getMessage()
        self.assertTrue(line.startswith("NOTIFY (demo): [MoonLan] CRITICAL port_hosts_down: "))
        self.assertNotIn("<b>", line)


if __name__ == "__main__":
    unittest.main()
