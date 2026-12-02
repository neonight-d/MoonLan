"""The page's durations with days (v0.8.17).

fmtDuration() wrote hours past a day: an alarm that stood 75 days was
"1814h 1m" in the alarms panel. From a day it writes days and hours,
"75d 14h" / "75д 14ч" — what the service's uptime already wrote, and
the uptime now uses the same function.

Run with:  python -m unittest discover -s tests
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from web_source import APP, NODE, run_page  # noqa: E402

CASES = (
    (45, "45s", "45с"),
    (72, "1m", "1м"),
    (7500, "2h 5m", "2ч 5м"),
    (86399, "23h 59m", "23ч 59м"),
    (86400, "1d 0h", "1д 0ч"),
    (1814 * 3600 + 60, "75d 14h", "75д 14ч"),
)

PAGE = """
const out = {};
for (const l of ["en", "ru"]) {
  lang = l;
  out[l] = %s.map((s) => fmtDuration(s));
}
__done(out);
""" % [seconds for seconds, _, _ in CASES]


@unittest.skipUnless(NODE, "node is not installed")
class FmtDurationTest(unittest.TestCase):
    def test_days_from_a_day(self):
        out = run_page(PAGE)
        self.assertEqual(out["en"], [en for _, en, _ in CASES])
        self.assertEqual(out["ru"], [ru for _, _, ru in CASES])


class SourceTest(unittest.TestCase):
    def test_one_function_for_the_uptime_too(self):
        self.assertNotIn("fmtUptime", APP)


if __name__ == "__main__":
    unittest.main()
