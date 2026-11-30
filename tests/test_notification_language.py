"""The language of the notifications (v0.8.15).

The shared recipients and syslog get them in notifications.language, a
setting of a new kind — a choice — that holds at once. A personal
subscription keeps the language of its code (the page's when it was
confirmed), can choose another, or none: then it follows the shared
one. One event is written once per language its recipients need — two
texts at most — and the cooldown is per (type, subject) whatever the
language.

Run with:  python -m unittest discover -s tests
"""

import asyncio
import sqlite3
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_settings import Snapshot  # noqa: E402
from test_subscriptions import Setup  # noqa: E402

from asgi_client import call  # noqa: E402
from test_lag_fold import DOM  # noqa: E402
from web_source import NODE, run_page  # noqa: E402
from moonlan import alarm_texts, auth, notify, server, settings, signin, subscriptions  # noqa: E402
from moonlan.alarm_texts import Text  # noqa: E402
from moonlan.db import Database  # noqa: E402

RAISE = Text("lag_degraded.raise", up=1, total=2)
SUBJECT = "10.1.0.10:lag[Gi0/1+Gi0/2]"


class RoutingTest(unittest.TestCase):
    def setUp(self):
        self.s = Setup(self)
        self.s.cfg.notifications.email.mail_to = ["noc@example.local"]
        self.s.cfg.alarm_notify["lag_degraded"] = ["email"]
        self.s.cfg.notifications.cooldown_seconds = 0

    def confirm(self, user_id, name, address, lang):
        self.s.subs.send_code(user_id, name, address, lang, now=time.time() - 120)
        self.s.subs.confirm_code(user_id, name, self.s.code())

    def sent(self):
        """address -> the head line of what it got last"""
        self.s.mail.clear()
        asyncio.run(self.s.notifier.notify("lag_degraded", SUBJECT, "warning", RAISE))
        return {address: text.splitlines()[0]
                for _channel, addresses, text, _subject in self.s.mail
                for address in addresses}

    def test_the_code_language_goes_to_the_subscription(self):
        self.confirm(self.s.anna, "anna", "anna@example.local", "ru")
        self.assertEqual(self.s.accounts.subscriptions_of(self.s.anna)["email"]["lang"], "ru")
        self.assertEqual(self.s.subs.state(self.s.anna)["subscriptions"]["email"]["lang"], "ru")

    def test_shared_by_the_setting_personal_by_its_own(self):
        self.confirm(self.s.anna, "anna", "anna@example.local", "ru")
        self.confirm(self.s.olga, "olga", "olga@example.local", "en")
        self.s.subs.change(self.s.olga, "email", {"lang": None})
        got = self.sent()
        self.assertEqual(got["noc@example.local"], "[MoonLan] WARNING — LAG degraded")
        self.assertEqual(got["olga@example.local"], "[MoonLan] WARNING — LAG degraded")
        self.assertEqual(got["anna@example.local"], "[MoonLan] ВНИМАНИЕ — Деградация LAG")
        # a change in Settings holds at the next notification
        settings.save(self.s.cfg, self.s.journal, {"notifications.language": "ru"}, "x")
        got = self.sent()
        self.assertEqual(got["noc@example.local"], "[MoonLan] ВНИМАНИЕ — Деградация LAG")
        self.assertEqual(got["olga@example.local"], "[MoonLan] ВНИМАНИЕ — Деградация LAG")

    def test_two_texts_at_most(self):
        self.confirm(self.s.anna, "anna", "anna@example.local", "ru")
        self.confirm(self.s.olga, "olga", "olga@example.local", "en")
        with mock.patch.object(notify, "compose", wraps=notify.compose) as composed:
            self.sent()
        self.assertEqual(sorted(c.kwargs["lang"] for c in composed.call_args_list), ["en", "ru"])

    def test_the_cooldown_is_not_per_language(self):
        self.confirm(self.s.anna, "anna", "anna@example.local", "ru")
        self.s.cfg.notifications.cooldown_seconds = 300
        self.assertEqual(len(self.sent()), 2)
        self.assertEqual(self.sent(), {})

    def test_a_wrong_language_is_refused(self):
        self.confirm(self.s.anna, "anna", "anna@example.local", "en")
        for bad in ("de", 1, ""):
            with self.subTest(lang=bad), self.assertRaises(subscriptions.Refused) as refused:
                self.s.subs.change(self.s.anna, "email", {"lang": bad})
            self.assertEqual((refused.exception.error, refused.exception.status), ("bad_lang", 400))

    def test_the_demo_line_is_in_the_shared_language(self):
        cfg = self.s.cfg
        cfg.notifications.language = "ru"
        demo = notify.Notifier(cfg, demo=True)
        with self.assertLogs("moonlan.notify", "INFO") as logs:
            asyncio.run(demo.notify("lag_degraded", SUBJECT, "warning", RAISE,
                                    display="10.1.0.10 LAG Gi0/1+Gi0/2"))
        self.assertEqual(logs.records[0].getMessage(),
                         "NOTIFY (demo): [MoonLan] ВНИМАНИЕ lag_degraded: 10.1.0.10 LAG "
                         "Gi0/1+Gi0/2 — в работе 1 из 2 участников LAG")


class MigrationTest(unittest.TestCase):
    def test_a_v0814_database_gets_the_column(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "moonlan.db"
            old = sqlite3.connect(path)
            old.executescript("""
                CREATE TABLE subscriptions (
                    user_id INTEGER NOT NULL, channel TEXT NOT NULL,
                    address TEXT NOT NULL, confirmed_at REAL NOT NULL,
                    enabled INTEGER DEFAULT 1, alarm_types TEXT DEFAULT NULL,
                    PRIMARY KEY (user_id, channel));
                INSERT INTO subscriptions VALUES (1, 'email', 'anna@example.local', 1, 1, NULL);
            """)
            old.commit()
            old.close()
            with self.assertLogs("moonlan.db", "INFO") as logs:
                db = Database(str(path))
            self.addCleanup(db.close)
            self.assertIn("DB migration: added subscriptions.lang column",
                          [r.getMessage() for r in logs.records])
            row = db.subscriptions_of(1)["email"]
            self.assertIsNone(row["lang"])
            self.assertEqual(row["address"], "anna@example.local")


class ChoiceTest(unittest.TestCase):
    def setUp(self):
        Snapshot(self)

    def test_a_value_not_among_the_choices(self):
        answer = call(server.app, "PUT", "/api/settings", json_body={"notifications.language": "de"})
        self.assertEqual(answer.status, 400)
        self.assertEqual(answer.json()["errors"], {
            "notifications.language": {"code": "choice", "options": ["en", "ru"]}})

    def test_described_saved_and_reset(self):
        answer = call(server.app, "PUT", "/api/settings", json_body={"notifications.language": "ru"})
        self.assertEqual(answer.status, 200)
        entry = next(s for s in answer.json()["settings"] if s["key"] == "notifications.language")
        self.assertEqual((entry["kind"], entry["section"], entry["options"], entry["value"],
                          entry["default"]), ("choice", "channels", ["en", "ru"], "ru", "en"))
        self.assertEqual(server.rt.notifier.language(), "ru")
        answer = call(server.app, "DELETE", "/api/settings/notifications.language")
        self.assertEqual(answer.status, 200)
        self.assertEqual(server.rt.config.notifications.language, "en")
        self.assertEqual(server.rt.notifier.language(), "en")

    def test_the_setting_test_message_is_in_the_shared_language(self):
        settings.apply(server.rt.config, "notifications.language", "ru")
        text = notify.format_text("test", Text("test.subject").render("ru"), "info",
                                  Text("test.shared", who=Text("test.page")), False, lang="ru")
        self.assertEqual(text, "[MoonLan] ИНФО test: Настройки — тестовое сообщение общим "
                               "получателям; отправитель — страница")
        self.assertEqual(
            notify.format_text("test", Text("test.subject"), "info",
                               Text("test.shared", who="anna"), False),
            "[MoonLan] INFO test: Settings — a test message to the shared recipients, sent by anna")


class ApiTest(unittest.TestCase):
    """PATCH /api/me/notifications/{channel} with lang, through the service"""

    def setUp(self):
        self.db = server.rt.accounts
        self.clean()
        self.addCleanup(self.clean)

    def clean(self):
        with self.db._lock, self.db._conn:
            for table in ("sessions", "users", "subscriptions", "subscription_codes"):
                self.db._conn.execute(f"DELETE FROM {table}")

    def account(self, name, role):
        row = self.db.add_user(name, role, auth.hash_password("x" * 12))
        token = auth.new_token()
        self.db.add_session(auth.token_hash(token), row["id"], time.time(),
                            second_factor=True)
        return row["id"], f"{signin.SESSION_COOKIE}={token}"

    def test_lang_on_the_patch(self):
        self.account("anton", "admin")
        anna, cookie = self.account("anna", "viewer")
        self.db.confirm_subscription(anna, "email", "anna@example.local", time.time())
        path = "/api/me/notifications/email"
        answer = call(server.app, "PATCH", path, cookie=cookie, json_body={"lang": "fr"})
        self.assertEqual((answer.status, answer.json()["error"]), (400, "bad_lang"))
        answer = call(server.app, "PATCH", path, cookie=cookie, json_body={"lang": "ru"})
        self.assertEqual(answer.status, 200)
        self.assertEqual(answer.json()["subscriptions"]["email"]["lang"], "ru")
        mine = call(server.app, "GET", "/api/me/notifications", cookie=cookie).json()
        self.assertEqual(mine["subscriptions"]["email"]["lang"], "ru")
        self.assertIn(mine["shared_lang"], alarm_texts.LANGUAGES)
        answer = call(server.app, "PATCH", path, cookie=cookie, json_body={"lang": None})
        self.assertIsNone(answer.json()["subscriptions"]["email"]["lang"])


PAGE = r"""
const findAll = (el, cls, out = []) => {
  if (el.classList && el.classList.contains(cls)) out.push(el);
  for (const c of el.children || []) findAll(c, cls, out);
  return out;
};
const buttons = (el) => findAll(el, "set-choice")[0].children;
"""


@unittest.skipUnless(NODE, "node is not installed")
class PageTest(unittest.TestCase):
    def test_a_choice_is_two_buttons(self):
        out = run_page(DOM + PAGE + r"""
const s = { key: "notifications.language", kind: "choice", options: ["en", "ru"], value: "en",
            default: "en", section: "channels", applies: "now", unit: "",
            label: "set_notifications_language", hint: "setHint_notifications_language" };
settingsData = { settings: [s], can_edit: true };
els.settingsBody = fake("div");
els.settingsBody.querySelector = () => null;
const drawn = settingField(s, true);
const group = buttons(drawn);
group[1].click();
__done({ codes: group.map((b) => b.textContent), draft: settingsDraft[s.key],
         pressed: group.map((b) => b.getAttribute("aria-pressed")) });
""")
        self.assertEqual(out, {"codes": ["English", "Русский"], "draft": "ru",
                               "pressed": ["false", "true"]})

    def test_the_line_in_my_notifications(self):
        out = run_page(DOM + PAGE + r"""
me = { sign_in: true, name: "anna", role: "viewer" };
lang = "ru";
myNotes = { subscriptions: { email: { lang: null }, telegram: null } };
const none = myLanguage().length;
const line = myLanguage()[0];
myNotes = { subscriptions: { email: null, telegram: null } };
__done({ texts: buttons(line).map((b) => b.textContent),
         pressed: buttons(line).map((b) => b.getAttribute("aria-pressed")),
         label: line.children[0].textContent, empty: myLanguage().length, none });
""")
        self.assertEqual(out["texts"], ["как в общих", "Русский", "English"])
        self.assertEqual(out["pressed"], ["true", "false", "false"])
        self.assertEqual(out["label"], "Язык уведомлений")
        self.assertEqual(out["empty"], 0)


if __name__ == "__main__":
    unittest.main()
