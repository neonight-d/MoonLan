"""Node-based unit tests for pure SVG traffic charts and sparklines (v0.9.0)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from web_source import NODE, run_page

SCRIPT = r"""
lang = "en";
const getX = (ts) => ts;
const getY = (val) => 100 - val;

// Honest gap on null value AND on timestamp jump > gapThresholdSec
const pts = [
  { ts: 0, rx_bps: 10 },
  { ts: 10, rx_bps: 20 },
  { ts: 20, rx_bps: null },
  { ts: 30, rx_bps: 30 },
  { ts: 100, rx_bps: 40 },
  { ts: 110, rx_bps: 50 },
];
const segs = buildSvgLinePaths(pts, getX, getY, "rx_bps", 25);

const unitsEn = {
  bps: fmtBps(500),
  kbps: fmtBps(1500),
  mbps: fmtBps(25_000_000),
  gbps: fmtBps(1_500_000_000),
  none: fmtBps(null),
  badge100: fmtSpeedBadge(100_000_000),
  badge1g: fmtSpeedBadge(1_000_000_000),
  badge2g: fmtSpeedBadge(2_000_000_000),
};

lang = "ru";
const unitsRu = {
  mbps: fmtBps(25_000_000),
  gbps: fmtBps(1_500_000_000),
};

const spark = buildSparklineMarkup({
  speed_bps: 1_000_000_000,
  points: [
    { ts: 0, rx: 500_000_000, tx: 100_000_000 },
    { ts: 1, rx: 500_000_000, tx: 200_000_000 },
    { ts: 2, rx: null, tx: null },
    { ts: 3, rx: 1_000_000_000, tx: 500_000_000 },
    { ts: 4, rx: 800_000_000, tx: 400_000_000 },
  ],
}, 60, 18);

const sparkEmpty = buildSparklineMarkup({ speed_bps: 1_000_000_000, points: [] });

__done({ segs, unitsEn, unitsRu, spark, sparkEmpty });
"""


@unittest.skipUnless(NODE, "needs node to run the page's JavaScript")
class TrafficUiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = run_page(SCRIPT, {})

    def test_svg_line_paths_break_on_null_and_time_gaps(self):
        # Expected 3 contiguous segments: [0,10], [30], [100,110]
        self.assertEqual(len(self.out["segs"]), 3)
        self.assertIn("M0.0,90.0L10.0,80.0", self.out["segs"][0])
        self.assertIn("M30.0,70.0", self.out["segs"][1])
        self.assertIn("M100.0,60.0L110.0,50.0", self.out["segs"][2])

    def test_units_and_speed_badges_in_en_and_ru(self):
        en = self.out["unitsEn"]
        self.assertEqual(en["bps"], "500 bps")
        self.assertEqual(en["kbps"], "1.5 Kbps")
        self.assertEqual(en["mbps"], "25.0 Mbps")
        self.assertEqual(en["gbps"], "1.50 Gbps")
        self.assertEqual(en["none"], "—")
        self.assertEqual(en["badge100"], "100M")
        self.assertEqual(en["badge1g"], "1G")
        self.assertEqual(en["badge2g"], "2G")
        ru = self.out["unitsRu"]
        self.assertIn("Мбит/с", ru["mbps"])
        self.assertIn("Гбит/с", ru["gbps"])

    def test_sparkline_markup_has_separate_rx_tx_and_breaks_gaps(self):
        svg = self.out["spark"]
        self.assertIn("<svg", svg)
        self.assertEqual(svg.count('class="sp-rx"'), 2)
        self.assertEqual(svg.count('class="sp-tx"'), 2)
        self.assertEqual(self.out["sparkEmpty"], "")


if __name__ == "__main__":
    unittest.main()
