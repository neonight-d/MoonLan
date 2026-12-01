"""The catalogue of alarm texts (v0.8.15).

The engine writes every alarm text as `Text(key, **params)`
(moonlan/alarm_texts.py). Its plain() form is the English the engine
wrote before, byte for byte — the older text tests prove that, unedited
— and these tests hold the catalogue together:

- every key a module uses (found by walking the calls to Text) is in
  every language, with the parameters its template has, and no key of
  the catalogue is left unused;
- the titles of the alarm types are the page's al_<type> (web/i18n.js),
  in each language the catalogue has;
- the engine hands the notifier the Text itself, not only its words.

Run with:  python -m unittest discover -s tests
"""

import ast
import re
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from web_source import strings  # noqa: E402

from moonlan import alarm_texts  # noqa: E402
from moonlan.alarm_texts import (  # noqa: E402
    Device, Devices, Switch, Text, fields,
)
from moonlan.alarms import SEVERITIES, AlarmEngine  # noqa: E402
from moonlan.config import Config  # noqa: E402
from moonlan.db import Database  # noqa: E402

PACKAGE = Path(__file__).resolve().parent.parent / "moonlan"


def _keys_of(node):
    """The catalogue keys an expression can be: a string, either branch
    of `a if c else b`, the values and the default of `{...}.get(x, d)`"""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, ast.IfExp):
        return _keys_of(node.body) + _keys_of(node.orelse)
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr == "get" and isinstance(node.func.value, ast.Dict)):
        keys = [k for v in node.func.value.values for k in _keys_of(v)]
        return keys + [k for a in node.args[1:] for k in _keys_of(a)]
    return None


def _dicts(tree):
    """name -> its keys, for every `name = {"k": ...}` in a module"""
    out = {}
    for node in ast.walk(tree):
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name)
                and isinstance(node.value, ast.Dict)):
            out[node.targets[0].id] = {
                k.value for k in node.value.keys if isinstance(k, ast.Constant)
            }
    return out


def text_calls():
    """[(where, key, parameter names)] of every Text(...) in the package"""
    calls = []
    for path in sorted(PACKAGE.rglob("*.py")):
        if path.name == "alarm_texts.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        dicts = _dicts(tree)
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id == "Text"):
                continue
            where = f"{path.relative_to(PACKAGE)}:{node.lineno}"
            keys = _keys_of(node.args[0]) if node.args else None
            if keys is None:
                raise AssertionError(f"{where}: a key the test cannot read")
            params = set()
            for kw in node.keywords:
                if kw.arg is not None:
                    params.add(kw.arg)
                elif isinstance(kw.value, ast.Name) and kw.value.id in dicts:
                    params |= dicts[kw.value.id]
                else:
                    raise AssertionError(f"{where}: parameters the test cannot read")
            calls += [(where, key, params) for key in keys]
    return calls


class CatalogueTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.calls = text_calls()

    def test_every_key_used_is_there_with_its_parameters(self):
        self.assertGreater(len(self.calls), 50)
        for lang, templates in alarm_texts.TEMPLATES.items():
            for where, key, params in self.calls:
                with self.subTest(lang=lang, key=key, where=where):
                    self.assertIn(key, templates)
                    self.assertEqual(fields(templates[key]), params)

    def test_no_key_is_left_unused(self):
        used = {key for _where, key, _params in self.calls}
        self.assertEqual(set(alarm_texts.EN) - used, set())

    def test_the_languages_have_the_same_keys_and_parameters(self):
        for lang, templates in alarm_texts.TEMPLATES.items():
            with self.subTest(lang=lang):
                self.assertEqual(set(templates), set(alarm_texts.EN))
                for key, template in templates.items():
                    self.assertEqual(fields(template), fields(alarm_texts.EN[key]), key)
            self.assertEqual(set(alarm_texts.HEADS[lang]), set(alarm_texts.HEADS["en"]))

    def test_a_notifications_own_words(self):
        """v0.8.16: NOTICE_EN / NOTICE_RU — the same keys in both, each a
        key of the catalogue, using none but its parameters; a moment
        there has no preposition before it, it carries its own"""
        notices = alarm_texts.NOTICES
        self.assertEqual(set(notices), set(alarm_texts.TEMPLATES))
        for lang, templates in notices.items():
            with self.subTest(lang=lang):
                self.assertEqual(set(templates), set(alarm_texts.NOTICE_EN))
                for key, template in templates.items():
                    self.assertIn(key, alarm_texts.EN)
                    self.assertLessEqual(fields(template), fields(alarm_texts.EN[key]), key)
                    for word in (" at {", " since {", " в {", " с {", " on {"):
                        self.assertNotRegex(template, re.escape(word) + r"\w+![wST]", key)
        # the keys whose words name what the alarm is about, and those with a moment
        self.assertEqual(set(alarm_texts.NOTICE_EN), {
            "host_down.raise", "host_down.clear", "port_hosts_down.raise",
            "switch_down.raise", "switch_stale.since_poll", "switch_stale.since_start",
            "port_discards.raise", "port_util.raise", "port_errors.raise",
            "port_flapping.raise", "unmanaged_bridge_detected.raise",
            "unmanaged_bridge_detected.assumed", "unmanaged_bridge_detected.address",
            "stp_root_changed.raise", "stp_topology_change.raise",
            "loop_detection_disabled.raise", "loop_detected.raise", "loop_detected.clear",
        })
        for key, template in alarm_texts.EN.items():
            if re.search(r"![wST]\}", template):
                self.assertIn(key, alarm_texts.NOTICE_EN, "a moment of " + key)

    def test_the_titles_are_the_pages(self):
        for lang, titles in alarm_texts.TITLES.items():
            page = strings(lang)
            with self.subTest(lang=lang):
                self.assertEqual(set(titles), set(SEVERITIES))
                for alarm_type, title in titles.items():
                    self.assertEqual(title, page[f"al_{alarm_type}"], alarm_type)


class TextTest(unittest.TestCase):
    def test_a_text_is_its_plain_words(self):
        text = Text("lag_degraded.raise", up=1, total=2)
        self.assertEqual(text, "1 of 2 LAG members are up")
        self.assertIs(type(text.plain()), str)
        self.assertEqual(text.key, "lag_degraded.raise")
        self.assertEqual(text.params, {"up": 1, "total": 2})

    def test_references_and_nested_texts(self):
        devices = Devices(tuple(
            Device(f"02:ee:00:00:00:{i:02x}", f"10.1.6.{i}", f"10.1.6.{i}")
            for i in range(1, 8)
        ))
        text = Text("port_hosts_down.raise", devices=7, at=0, count=7, silent=devices)
        self.assertTrue(text.endswith(
            "7 of 7: 10.1.6.1, 10.1.6.2, 10.1.6.3, 10.1.6.4, 10.1.6.5 …"))
        named = text.render("en", lambda ref: f"pc-{ref.ip}")
        self.assertIn("pc-10.1.6.1 (10.1.6.1), pc-10.1.6.2 (10.1.6.2)", named)
        self.assertNotIn("pc-10.1.6.6", named)
        # a reference the names do not know is written as plain() does
        stale = Text("switch_stale.raise",
                     head=Text("switch_stale.since_start", switch=Switch("10.1.0.21", "access-sw-1"),
                               did=Text("switch_stale.did_not"), at=0),
                     tail=Text("switch_stale.tail_unknown"))
        self.assertTrue(stale.startswith("access-sw-1 has not finished a full poll"))
        # a name the names do not know: the one it had, with its address
        self.assertTrue(stale.render("en", lambda ref: None).startswith(
            "access-sw-1 (10.1.0.21) has not finished a full poll"))
        self.assertTrue(stale.render("en", lambda ref: "core-2").startswith(
            "core-2 (10.1.0.21) has not"))

    def test_the_conversions(self):
        at = 1764500000
        self.assertEqual(
            Text("port_flapping.raise", flaps=4, window=10.0, last=at),
            f"the link changed state 4 times in 10 min, last at "
            f"{time.strftime('%H:%M:%S', time.localtime(at))}")
        self.assertTrue(Text("port_flapping.raise", flaps=4, window=10.0, last=0).endswith("last at ?"))
        self.assertEqual(Text("loop_detected.held", seconds=72), " after 1 m 12 s")
        self.assertEqual(Text("flapping.raise", count=3, window=7200),
                         "3 raises in 2h, notifications muted")
        self.assertEqual(Text("port_frame_corruption.clear", window=600),
                         "no distorted MAC in 10m")
        self.assertEqual(
            Text("passkey_clone_suspected.raise", label="key", account="vera", counter=3,
                 stored=9, address="10.1.0.5", number=1)[:22],
            "key 'key' of vera answ")

    def test_it_survives_a_copy(self):
        import copy
        import pickle
        text = Text("host_down.clear", device=Device("02:ee:00:00:00:01", "10.1.0.5", "pc"))
        for twin in (copy.deepcopy(text), pickle.loads(pickle.dumps(text))):
            self.assertEqual(twin, text)
            self.assertEqual(twin.key, text.key)


class Notifier:
    def __init__(self):
        self.sent = []

    async def notify(self, alarm_type, subject, severity, message, **kwargs):
        self.sent.append(message)


class EngineTest(unittest.IsolatedAsyncioTestCase):
    async def test_the_notifier_gets_the_text_itself(self):
        db = Database(":memory:")
        self.addCleanup(db.close)
        notifier = Notifier()
        cfg = Config()
        engine = AlarmEngine(db, notifier, cfg.thresholds, cfg.notifications)
        meta = {"02:ee:00:00:00:01": {"ip": "10.1.0.5", "monitored": True}}
        with self.assertLogs("moonlan.alarms", "INFO"):
            for _ in range(3):
                await engine.on_ping({"02:ee:00:00:00:01": False}, meta)
            await engine.on_ping({"02:ee:00:00:00:01": True}, meta)
        self.assertEqual([m.key for m in notifier.sent],
                         ["host_down.raise", "host_down.clear"])
        device = notifier.sent[0].params["device"]
        self.assertEqual((device.mac, device.ip), ("02:ee:00:00:00:01", "10.1.0.5"))
        row = db.alarms(False, 5)[0]
        self.assertEqual(row["message"], notifier.sent[0].plain())


if __name__ == "__main__":
    unittest.main()
