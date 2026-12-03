"""The format of dates and times, a setting of this browser (v0.8.18).

Every date and time of the page goes through its helpers — fmtTime,
fmtDayTime, fmtDate, fmtDay, fmtClock, clock — which write it in the
format chosen under "On this device": as the page's language has it
(auto, what the page always did), 24-hour, ISO 8601, 12-hour, or
relative, "5 min ago", for a moment read in passing (fmtTime and
fmtDayTime). Relative, an element keeps its moment in data-ts, is said
again every 30 seconds in place and has the exact time in its tooltip.
The exported sheet stays absolute. "On this device" is a section of
Settings too, for every role and with sign-in off — without the box of
"Hide menu items my role cannot use" then.

The times are checked in a fixed zone, UTC, and at a fixed now.

Run with:  python -m unittest discover -s tests
"""

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_lag_fold import DOM  # noqa: E402
from web_source import APP, NODE, function, page_script, strings  # noqa: E402

HELPERS = ["fmtTime", "fmtDayTime", "fmtDate", "fmtDay", "fmtClock", "clock"]

# 2026-12-03 11:50:49 UTC; 2026-01-05 15:04:09; 2026-07-08 00:07:03
MORNING = 1796298649
AFTERNOON = 1767625449
MIDNIGHT = 1783469223
NOW = MORNING + 86400 * 30

PAGE = r"""
process.env.TZ = "UTC";
Date.now = () => __DATA.now * 1000;
const out = { start: timeFormat(), cells: {}, auto: {}, relative: {} };
const HELPERS = { fmtTime, fmtDayTime, fmtDate, fmtDay, fmtClock, clock };
for (const l of ["en", "ru"]) {
  lang = l;
  out.cells[l] = {};
  for (const format of ["auto", "dmy24", "iso", "mdy12", "relative"]) {
    out.cells[l][format] = {};
    for (const [name, helper] of Object.entries(HELPERS)) {
      out.cells[l][format][name] = __DATA.moments.map((ts) => withTimeFormat(format, () => helper(ts)));
    }
  }
  // what the page wrote before v0.8.18
  const d = (ts) => new Date(ts * 1000);
  out.auto[l] = __DATA.moments.map((ts) => ({
    fmtTime: d(ts).toLocaleString(locale()),
    fmtDayTime: d(ts).toLocaleString(locale(), { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }),
    fmtDate: d(ts).toLocaleDateString(locale()),
    fmtDay: d(ts).toLocaleDateString(locale(), { day: "2-digit", month: "2-digit" }),
    fmtClock: d(ts).toLocaleTimeString(locale(), { hour: "2-digit", minute: "2-digit" }),
    clock: d(ts).toLocaleTimeString(locale()),
  }));
  // the edges of relative, and a moment ahead of the clock
  out.relative[l] = __DATA.ago.map((ago) => withTimeFormat("relative", () =>
    [fmtTime(__DATA.now - ago), fmtDayTime(__DATA.now - ago)]));
  out.relativeAuto = out.relativeAuto || {};
  out.relativeAuto[l] = __DATA.ago.map((ago) => autoTime(__DATA.now - ago));
}
lang = "en";
out.missing = withTimeFormat("iso", () => [fmtTime(0), fmtDate(null), fmtDayTime(undefined)]);
out.exported = withTimeFormat("relative", () => fmtTime(__DATA.now - 300, true));
out.exportedIso = withTimeFormat("iso", () => fmtTime(__DATA.now - 300, true));
out.options = TIME_FORMATS.map(timeFormatOption);
out.now = withTimeFormat("iso", timeFormatNow);

// the elements of relative moments, and the tick every 30 seconds
setTimeFormat("relative");
out.stored = localStorage.getItem("moonlan-time-format");
const stamped = [timeEl(__DATA.now - 30), timeEl(__DATA.now - 3000, "daytime"),
                 stampTime(fake("span"), __DATA.now - 90, "time",
                           () => "Last sign-in " + fmtTime(__DATA.now - 90))];
const old = timeEl(__DATA.now - 86400 * 10);
const docStub = document;
__define("document", new Proxy({
  createElement: (tag) => fake(tag),
  querySelectorAll: (sel) => (sel === "[data-ts]" ? stamped.filter((el) => el.dataset.ts) : []),
}, { get: (target, key) => (key in target ? target[key] : docStub[key]) }));
const look = (el) => ({ text: el.textContent, ts: el.dataset.ts || null, kind: el.dataset.tsKind || null, title: el.title });
out.before = stamped.map(look);
out.old = look(old);
Date.now = () => (__DATA.now + 120) * 1000;
tickTimes();
out.after = stamped.map(look);
out.markup = String(timeHtml(__DATA.now - 600));
setTimeFormat("dmy24");
out.markupFixed = String(timeHtml(__DATA.now - 600));
out.plain = look(timeEl(__DATA.now - 30));
// not relative: the tick changes nothing
stamped[0].textContent = "kept";
tickTimes();
out.untouched = stamped[0].textContent;
__done(out);
"""

AGO = [59, 60, 59 * 60, 3600, 23 * 3600, 24 * 3600, 6 * 86400 + 23 * 3600, 7 * 86400, -60]


def run(kept=None, code=PAGE):
    script = page_script(DOM + code, {
        "moments": [MORNING, AFTERNOON, MIDNIGHT], "now": NOW, "ago": AGO})
    if kept is not None:
        script = script.replace(
            "\nconst __DATA",
            "\nlocalStorage.setItem(\"moonlan-time-format\", %s);\nconst __DATA" % json.dumps(kept),
            1)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "page.js"
        path.write_text(script, encoding="utf-8")
        done = subprocess.run([NODE, str(path)], capture_output=True, text=True,
                              timeout=60, check=True)
    return json.loads(done.stdout.strip().splitlines()[-1])


# helper -> format -> what it writes of MORNING, AFTERNOON, MIDNIGHT,
# the same in both languages
FIXED = {
    "fmtTime": {
        "dmy24": ["03.12.2026 11:50:49", "05.01.2026 15:04:09", "08.07.2026 00:07:03"],
        "iso": ["2026-12-03 11:50:49", "2026-01-05 15:04:09", "2026-07-08 00:07:03"],
        "mdy12": ["12/3/2026 11:50:49 AM", "1/5/2026 3:04:09 PM", "7/8/2026 12:07:03 AM"],
    },
    "fmtDayTime": {
        "dmy24": ["03.12 11:50", "05.01 15:04", "08.07 00:07"],
        "iso": ["12-03 11:50", "01-05 15:04", "07-08 00:07"],
        "mdy12": ["12/3 11:50 AM", "1/5 3:04 PM", "7/8 12:07 AM"],
    },
    "fmtDate": {
        "dmy24": ["03.12.2026", "05.01.2026", "08.07.2026"],
        "iso": ["2026-12-03", "2026-01-05", "2026-07-08"],
        "mdy12": ["12/3/2026", "1/5/2026", "7/8/2026"],
    },
    "fmtDay": {
        "dmy24": ["03.12", "05.01", "08.07"],
        "iso": ["12-03", "01-05", "07-08"],
        "mdy12": ["12/3", "1/5", "7/8"],
    },
    "fmtClock": {
        "dmy24": ["11:50", "15:04", "00:07"],
        "iso": ["11:50", "15:04", "00:07"],
        "mdy12": ["11:50 AM", "3:04 PM", "12:07 AM"],
    },
    "clock": {
        "dmy24": ["11:50:49", "15:04:09", "00:07:03"],
        "iso": ["11:50:49", "15:04:09", "00:07:03"],
        "mdy12": ["11:50:49 AM", "3:04:09 PM", "12:07:03 AM"],
    },
}

RELATIVE = {
    "en": ["just now", "1 min ago", "59 min ago", "1 h ago", "23 h ago", "1 d ago", "6 d ago"],
    "ru": ["только что", "1 мин назад", "59 мин назад", "1 ч назад", "23 ч назад", "1 дн назад", "6 дн назад"],
}


@unittest.skipUnless(NODE, "node is not installed")
class HelpersTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = run()

    def test_auto_by_default(self):
        self.assertEqual(self.out["start"], "auto")

    def test_auto_is_what_the_page_wrote(self):
        for lang in ("en", "ru"):
            for name in HELPERS:
                with self.subTest((lang, name)):
                    self.assertEqual(self.out["cells"][lang]["auto"][name],
                                     [m[name] for m in self.out["auto"][lang]])
        # and that is the language's own
        self.assertEqual(self.out["cells"]["ru"]["auto"]["fmtTime"][0], "03.12.2026, 11:50:49")
        self.assertRegex(self.out["cells"]["en"]["auto"]["fmtTime"][0], r"^12/3/2026, 11:50:49\sAM$")

    def test_the_fixed_formats(self):
        for lang in ("en", "ru"):
            for name, formats in FIXED.items():
                for format, expected in formats.items():
                    with self.subTest((lang, name, format)):
                        self.assertEqual(self.out["cells"][lang][format][name], expected)

    def test_relative_is_for_moments(self):
        # thirty days ago is older than a week: as auto, in every helper
        for lang in ("en", "ru"):
            cells = self.out["cells"][lang]
            for name in HELPERS:
                with self.subTest((lang, name)):
                    self.assertEqual(cells["relative"][name], cells["auto"][name])

    def test_the_edges_of_relative(self):
        for lang in ("en", "ru"):
            seen = self.out["relative"][lang]
            for i, expected in enumerate(RELATIVE[lang]):
                with self.subTest((lang, AGO[i])):
                    self.assertEqual(seen[i], [expected, expected])
            # a week, and a moment ahead of the clock: as auto
            self.assertEqual(seen[7][0], self.out["relativeAuto"][lang][7])
            self.assertEqual(seen[8][0], self.out["relativeAuto"][lang][8])
            self.assertNotIn("ago", seen[8][1])
            self.assertNotIn("назад", seen[8][1])

    def test_nothing_is_a_dash(self):
        self.assertEqual(self.out["missing"], ["—", "—", "—"])

    def test_the_exported_sheet_is_absolute(self):
        self.assertNotIn("ago", self.out["exported"])
        self.assertRegex(self.out["exported"], r"^1/2/2027, 11:45:49\sAM$")
        self.assertEqual(self.out["exportedIso"], "2027-01-02 11:45:49")

    def test_the_options_show_an_example(self):
        # the name, and the example on a line of its own (v0.8.19)
        options = [o["label"] + " — " + o["hint"] for o in self.out["options"]]
        self.assertEqual([o["value"] for o in self.out["options"]],
                         ["auto", "dmy24", "iso", "mdy12", "relative"])
        self.assertRegex(options[0], r"^As the page language — 1/2/2027, 11:50:49\sAM$")
        self.assertEqual(options[1], "24-hour — 02.01.2027 11:50:49")
        self.assertEqual(options[2], "ISO 8601 — 2027-01-02 11:50:49")
        self.assertEqual(options[3], "12-hour — 1/2/2027 11:50:49 AM")
        self.assertEqual(options[4], "Relative — 5 min ago")
        self.assertEqual(self.out["now"], "Now: 2027-01-02 11:50:49")


@unittest.skipUnless(NODE, "node is not installed")
class LiveTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = run()

    def test_relative_elements_keep_their_moment(self):
        before = self.out["before"]
        self.assertEqual([b["text"] for b in before], ["just now", "50 min ago", "Last sign-in 1 min ago"])
        self.assertEqual([b["ts"] for b in before], [str(NOW - 30), str(NOW - 3000), str(NOW - 90)])
        self.assertEqual([b["kind"] for b in before], ["time", "daytime", "time"])
        # the exact time, as the language writes it, in the tooltip
        self.assertRegex(before[0]["title"], r"^1/2/2027, 11:50:19\sAM$")
        self.assertTrue(before[2]["title"].startswith("Last sign-in "))
        self.assertNotIn("ago", before[2]["title"])
        # older than a week: not relative, nothing to tick
        self.assertIsNone(self.out["old"]["ts"])
        self.assertEqual(self.out["old"]["title"], "")

    def test_the_tick_says_them_again(self):
        self.assertEqual([a["text"] for a in self.out["after"]],
                         ["2 min ago", "52 min ago", "Last sign-in 3 min ago"])
        self.assertEqual(self.out["untouched"], "kept")

    def test_markup(self):
        self.assertRegex(self.out["markup"],
                         r'^<span data-ts="%d" data-ts-kind="time" title="[^"]+">12 min ago</span>$' % (NOW - 600))
        self.assertNotIn("<span", self.out["markupFixed"])
        self.assertIsNone(self.out["plain"]["ts"])

    def test_kept(self):
        self.assertEqual(self.out["stored"], "relative")
        self.assertEqual(run("iso", "__done({f: timeFormat()});")["f"], "iso")
        self.assertEqual(run("hourglass", "__done({f: timeFormat()});")["f"], "auto")


SETTINGS = r"""
lang = "en";
els.settingsBody = fake("div");
els.settings = fake("div");
els.accountBody = fake("div");
const deep = (el) => (el.children || []).flatMap((c) => (typeof c === "object" ? [c, ...deep(c)] : []));
function device() {
  const section = els.settingsBody.children.find((el) =>
    el.classList && el.classList.contains("set-section") &&
    el.children[0].getAttribute("aria-controls") === "set-section-device");
  if (!section) return null;
  const every = deep(section);
  const select = every.find((el) => el.tag === "select");
  return {
    title: section.children[0].children[0].text,
    place: els.settingsBody.children.indexOf(section),
    formats: select ? select.children.map((o) => o.getAttribute("value")) : null,
    chosen: select ? select.children.filter((o) => o.getAttribute("selected") !== null).map((o) => o.getAttribute("value")) : null,
    box: every.some((el) => el.tag === "input" && el.getAttribute("type") === "checkbox"),
    language: every.some((el) => el.classList && el.classList.contains("device-lang")),
  };
}
function show(role, signIn, hide) {
  me = signIn ? { sign_in: true, name: "anna", role } : { sign_in: false };
  localStorage.setItem(HIDE_UNAVAILABLE_KEY, hide ? "1" : "0");
  settingsData = { sections: ["map", "polling"], settings: [], alarm_types: [], channels: {},
                   can_edit: !signIn || role === "admin", sign_in: signIn };
  renderSettings();
  return device();
}
const out = {};
for (const role of ["viewer", "user", "admin"]) {
  out[role] = { hidden: show(role, true, true), shown: show(role, true, false) };
}
out.off = show("viewer", false, true);
me = { sign_in: true, name: "anna", role: "viewer" };
const card = deviceSettings();
out.card = { heading: card.children[0].textContent };
__done(out);
"""


@unittest.skipUnless(NODE, "node is not installed")
class DeviceSectionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = run(code=SETTINGS)

    def test_every_role_has_it_after_my_notifications(self):
        for role in ("viewer", "user", "admin"):
            for how in ("hidden", "shown"):
                with self.subTest((role, how)):
                    seen = self.out[role][how]
                    self.assertEqual(seen["title"], "On this device")
                    self.assertEqual(seen["place"], 1)
                    self.assertEqual(seen["formats"], ["auto", "dmy24", "iso", "mdy12", "relative"])
                    self.assertEqual(seen["chosen"], ["auto"])
                    self.assertTrue(seen["box"])
                    self.assertTrue(seen["language"])

    def test_sign_in_off_without_the_box(self):
        seen = self.out["off"]
        self.assertEqual((seen["title"], seen["place"]), ("On this device", 1))
        self.assertFalse(seen["box"])
        self.assertTrue(seen["formats"])

    def test_the_card_keeps_its_heading(self):
        self.assertEqual(self.out["card"]["heading"], "On this device")


@unittest.skipUnless(NODE, "node is not installed")
class SyncTest(unittest.TestCase):
    def test_a_choice_in_one_place_is_in_the_other(self):
        out = run(code=r"""
lang = "en";
els.settingsBody = fake("div");
els.settings = fake("div");
const deep = (el) => (el.children || []).flatMap((c) => (typeof c === "object" ? [c, ...deep(c)] : []));
me = { sign_in: true, name: "anna", role: "viewer" };
settingsData = { sections: [], settings: [], alarm_types: [], channels: {}, can_edit: false, sign_in: true };
panelRedraws.clear();
redrawOnLanguage(els.settings, renderSettings);
renderSettings();
setTimeFormat("mdy12");
const select = deep(els.settingsBody).find((el) => el.tag === "select");
__done({ chosen: select.children.filter((o) => o.getAttribute("selected") !== null).map((o) => o.getAttribute("value")) });
""")
        self.assertEqual(out["chosen"], ["mdy12"])


@unittest.skipUnless(NODE, "node is not installed")
class SentencesTest(unittest.TestCase):
    """A moment inside a sentence: the element of the sentence keeps it,
    the whole sentence with the exact time in its tooltip; a tooltip
    itself is never relative"""

    def test_sentences_and_tooltips(self):
        out = run(code=r"""
process.env.TZ = "UTC";
Date.now = () => __DATA.now * 1000;
lang = "en";
const deep = (el) => (el.children || []).flatMap((c) => (typeof c === "object" ? [c, ...deep(c)] : []));
setTimeFormat("relative");
const ago = __DATA.now - 90;
const state = userState({ last_login: ago, sessions: 1, notifications: [], passkeys: [], totp: true, role: "user" });
const login = deep(state).find((el) => el.dataset && el.dataset.ts);
const changed = settingChangedLine({ updated_by: "anna", updated_at: ago });
__done({
  login: [login.textContent, login.dataset.ts, login.title],
  changed: [changed.textContent, changed.dataset.ts, changed.title],
  tooltip: fmtDayTime(ago, true),
  monitor: String(monitorText({ ping_up: true, last_ping_ok: ago })),
});
""")
        login, changed = out["login"], out["changed"]
        self.assertEqual(login[1], str(NOW - 90))
        self.assertIn("1 min ago", login[0])
        self.assertNotIn("ago", login[2])
        self.assertIn("anna", changed[0])
        self.assertIn("1 min ago", changed[0])
        self.assertEqual(changed[1], str(NOW - 90))
        self.assertIn("anna", changed[2])
        self.assertNotIn("ago", changed[2])
        self.assertNotIn("ago", out["tooltip"])
        self.assertIn('data-ts="%d"' % (NOW - 90), out["monitor"])


class SourceTest(unittest.TestCase):
    def test_no_date_formatting_outside_the_helpers(self):
        rest = APP
        for name in ("autoTime", "fmtDate", "fmtDay", "fmtDayTime", "fmtClock", "clock"):
            rest = rest.replace(function(name), "")
        self.assertEqual(re.findall(r"\.toLocale(?:String|DateString|TimeString)\(", rest), [])

    def test_the_tick_is_started(self):
        self.assertIn("setInterval(tickTimes, 30 * 1000);", APP)

    def test_words(self):
        for lang in ("en", "ru"):
            table = strings(lang)
            for key in ("setSection_device", "timeFormatLabel", "relJustNow", "relMinutes",
                        "relHours", "relDays", *("timeFormat_" + f for f in
                                                 ("auto", "dmy24", "iso", "mdy12", "relative"))):
                with self.subTest((lang, key)):
                    self.assertTrue(table.get(key))
        self.assertEqual(strings("ru")["timeFormat_auto"], "Как в языке интерфейса")
        self.assertEqual(strings("en")["timeFormat_auto"], "As the page language")


if __name__ == "__main__":
    unittest.main()
