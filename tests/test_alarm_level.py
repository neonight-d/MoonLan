"""The alarms panel's level filter (v0.8.18).

Informational "Discards on a port" snowed the panel under. Three
buttons at its top — All, Warning and up, Critical — set a floor by
`severity` for both lists, the bell in the header and the phone's tab.
The choice is kept in this browser (moonlan-alarm-level); a value it
does not know is All. What the filter takes out of a list is counted
under it, "Hidden by the filter: N · Show all", and a list it empties
says so instead of "None".

Run with:  python -m unittest discover -s tests
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_lag_fold import DOM  # noqa: E402
from web_source import APP, INDEX, NODE, page_script, strings  # noqa: E402


def alarm(i, severity, type_="port_discards"):
    return {"id": i, "type": type_, "severity": severity, "subject": "10.1.6.%d" % i,
            "display": "access-sw-%d" % i, "ts_raised": 1, "ts_cleared": 2}


DATA = {
    "active": [alarm(1, "info"), alarm(2, "warning", "port_errors"),
               alarm(3, "critical", "switch_down"), alarm(4, "info")],
    "cleared": [alarm(5, "info"), alarm(6, "info"), alarm(7, "warning", "port_errors")],
}

PAGE = r"""
lang = "en";
const deep = (el) => (el.children || []).flatMap((c) => (typeof c === "object" ? [c, ...deep(c)] : []));
els.alarmsBody = fake("div");
els.alarmLevel = fake("div");
for (const name of ["alarmsBadge", "tabAlarmsBadge", "tabAlarms", "alarmsBtn"]) els[name] = fake("span");
labelIcon = (button, text) => button.setAttribute("aria-label", text);

function look() {
  const body = els.alarmsBody.children;
  const lists = [];
  for (const el of body) {
    if (el.tag === "h4") lists.push({ title: el.textContent, items: [], empty: null, hidden: null });
    const list = lists[lists.length - 1];
    if (el.tag === "ul") list.items = el.children.map((li) => deep(li).find((c) => c.className.startsWith("sev ")).className.slice(8));
    if (el.className === "no-alarms") list.empty = el.textContent;
    if (el.className === "alarm-hidden") list.hidden = el.textContent;
  }
  return {
    levels: els.alarmLevel.children.map((b) => b.textContent),
    pressed: els.alarmLevel.children.filter((b) => b.getAttribute("aria-pressed") === "true").map((b) => b.dataset.level),
    lists,
    badge: els.alarmsBadge.textContent,
    badgeHidden: els.alarmsBadge.classList.contains("hidden"),
    critical: els.alarmsBadge.classList.contains("critical"),
    tab: [els.tabAlarmsBadge.textContent, els.tabAlarmsBadge.classList.contains("critical")],
    tabLabel: els.tabAlarms.getAttribute("aria-label"),
    bellLabel: els.alarmsBtn.getAttribute("aria-label"),
    stored: localStorage.getItem("moonlan-alarm-level"),
  };
}

const out = { start: alarmLevel };
lastAlarms = __DATA;
activeAlarms = __DATA.active;
renderBadge();
renderAlarms();
out.all = look();
setAlarmLevel("warning");
out.warning = look();
setAlarmLevel("critical");
out.critical = look();
// "Show all" under a list
deep(els.alarmsBody).find((el) => el.className === "link-btn").click();
out.showAll = look();
// critical only, and none of them critical: no badge
activeAlarms = __DATA.active.filter((a) => a.severity !== "critical");
lastAlarms = { active: activeAlarms, cleared: [] };
setAlarmLevel("critical");
out.noneCritical = look();
// a list empty before the filter keeps its own word
lastAlarms = { active: [], cleared: [] };
activeAlarms = [];
renderAlarms();
out.empty = look();
lang = "ru";
lastAlarms = __DATA;
activeAlarms = __DATA.active;
setAlarmLevel("warning");
out.ru = look();
__done(out);
"""


def run(kept=None):
    script = page_script(DOM + PAGE, DATA)
    if kept is not None:
        script = script.replace(
            "\nconst __DATA",
            "\nlocalStorage.setItem(\"moonlan-alarm-level\", %s);\nconst __DATA" % json.dumps(kept),
            1)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "page.js"
        path.write_text(script, encoding="utf-8")
        done = subprocess.run([NODE, str(path)], capture_output=True, text=True,
                              timeout=60, check=True)
    return json.loads(done.stdout.strip().splitlines()[-1])


@unittest.skipUnless(NODE, "node is not installed")
class LevelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = run()

    def test_all_by_default(self):
        out = self.out
        self.assertEqual(out["start"], "all")
        self.assertEqual(out["all"]["levels"], ["All", "Warning and up", "Critical"])
        self.assertEqual(out["all"]["pressed"], ["all"])
        active, cleared = out["all"]["lists"]
        self.assertEqual(active["items"], ["info", "warning", "critical", "info"])
        self.assertEqual(cleared["items"], ["info", "info", "warning"])
        self.assertIsNone(active["hidden"])
        self.assertIsNone(cleared["hidden"])
        self.assertEqual((out["all"]["badge"], out["all"]["critical"]), ("4", True))

    def test_warning_and_up_on_both_lists(self):
        seen = self.out["warning"]
        active, cleared = seen["lists"]
        self.assertEqual(active["items"], ["warning", "critical"])
        self.assertEqual(active["hidden"], "Hidden by the filter: 2 · Show all")
        self.assertEqual(cleared["items"], ["warning"])
        self.assertEqual(cleared["hidden"], "Hidden by the filter: 2 · Show all")
        self.assertEqual((seen["pressed"], seen["stored"]), (["warning"], "warning"))

    def test_critical_on_both_lists(self):
        active, cleared = self.out["critical"]["lists"]
        self.assertEqual(active["items"], ["critical"])
        self.assertEqual(active["hidden"], "Hidden by the filter: 3 · Show all")
        # emptied by the filter: said so, and what it hid counted
        self.assertEqual(cleared["items"], [])
        self.assertEqual(cleared["empty"], "No alarms of the chosen level")
        self.assertEqual(cleared["hidden"], "Hidden by the filter: 3 · Show all")

    def test_show_all(self):
        seen = self.out["showAll"]
        self.assertEqual((seen["pressed"], seen["stored"]), (["all"], "all"))
        self.assertEqual([len(x["items"]) for x in seen["lists"]], [4, 3])

    def test_the_badge_counts_what_is_shown(self):
        for level, count, critical in (("all", "4", True), ("warning", "2", True), ("critical", "1", True)):
            with self.subTest(level):
                seen = self.out[level]
                self.assertEqual((seen["badge"], seen["badgeHidden"], seen["critical"]), (count, False, critical))
                self.assertEqual(seen["tab"], [count, critical])
                self.assertEqual(seen["tabLabel"], "Alarms: " + count)
                self.assertTrue(seen["bellLabel"].endswith(": " + count))
        # nothing shown: no badge, and the labels without a number
        seen = self.out["noneCritical"]
        self.assertTrue(seen["badgeHidden"])
        self.assertEqual(seen["tabLabel"], "Alarms")
        self.assertNotIn(":", seen["bellLabel"])
        # without the critical one, warning is not red
        self.assertEqual(self.out["noneCritical"]["lists"][0]["empty"], "No alarms of the chosen level")

    def test_an_empty_list_keeps_its_word(self):
        active, cleared = self.out["empty"]["lists"]
        self.assertEqual(active["empty"], "None")
        self.assertIsNone(active["hidden"])

    def test_russian(self):
        seen = self.out["ru"]
        self.assertEqual(seen["levels"], ["Все", "Внимание и выше", "Критичные"])
        self.assertEqual(seen["lists"][0]["hidden"], "Скрыто фильтром: 2 · Показать все")

    def test_kept_and_unknown(self):
        self.assertEqual(run("critical")["start"], "critical")
        self.assertEqual(run("everything")["start"], "all")
        self.assertEqual(run("everything")["all"]["pressed"], ["all"])


class SourceTest(unittest.TestCase):
    def test_the_row_is_under_the_heading(self):
        panel = INDEX[INDEX.index('<div id="alarms"'):]
        self.assertLess(panel.index('data-i18n="alarmsTitle"'), panel.index('id="alarm-level"'))
        self.assertLess(panel.index('id="alarm-level"'), panel.index('class="panel-scroll"'))

    def test_the_map_frames_still_count_every_alarm(self):
        body = APP[APP.index("function switchHasAlarm("):]
        self.assertNotIn("alarmVisible", body[:body.index("\n}\n")])

    def test_words(self):
        for lang in ("en", "ru"):
            table = strings(lang)
            for key in ("alarmLevelLabel", "alarmLevel_all", "alarmLevel_warning", "alarmLevel_critical",
                        "alarmsHiddenByLevel", "alarmsShowAll", "alarmsNoneAtLevel"):
                with self.subTest((lang, key)):
                    self.assertTrue(table.get(key))


if __name__ == "__main__":
    unittest.main()
