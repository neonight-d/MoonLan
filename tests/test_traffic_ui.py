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

// Compact X-axis label formatting in RU & EN (using dmy24 and auto)
const sampleTs = Math.floor(Date.UTC(2026, 4, 15, 14, 30, 45) / 1000);
lang = "ru";
const shortTimesRu = withTimeFormat("dmy24", () => ({
  h1: fmtShortTrafficTime(sampleTs, "1h"),
  h24: fmtShortTrafficTime(sampleTs, "24h"),
  d7: fmtShortTrafficTime(sampleTs, "7d"),
  d30: fmtShortTrafficTime(sampleTs, "30d"),
}));
lang = "en";
const shortTimesEn = withTimeFormat("dmy24", () => ({
  h1: fmtShortTrafficTime(sampleTs, "1h"),
  h24: fmtShortTrafficTime(sampleTs, "24h"),
  d7: fmtShortTrafficTime(sampleTs, "7d"),
  d30: fmtShortTrafficTime(sampleTs, "30d"),
}));

// Lightweight DOM recorder for renderTrafficChart structure verification
const makeEl = (tag) => {
  const el = {
    tagName: tag.toUpperCase(),
    className: "",
    textContent: "",
    attrs: {},
    dataset: {},
    children: [],
    style: {},
    classList: {
      add(c) { el.className = (el.className + " " + c).trim(); },
      remove(c) {
        el.className = el.className
          .split(/\s+/)
          .filter((x) => x && x !== c)
          .join(" ");
      },
      contains(c) { return el.className.split(/\s+/).includes(c); },
    },
    setAttribute(k, v) { el.attrs[k] = String(v); },
    append(...nodes) { for (const n of nodes) el.children.push(n); },
    replaceChildren() { el.children = []; },
    addEventListener() {},
    getBoundingClientRect() { return { left: 0, width: 320, height: 120 }; },
  };
  return el;
};
const origDoc = document;
__define("document", {
  createElement: (tag) => makeEl(tag),
  createElementNS: (_ns, tag) => makeEl(tag),
  createTextNode: (text) => ({ nodeType: 3, textContent: String(text), children: [] }),
});
const chartArea = makeEl("div");
withTimeFormat("dmy24", () => {
  renderTrafficChart(chartArea, {
    enabled: true,
    device: "sw:10.0.0.10",
    port: "Po1",
    range: "24h",
    resolution: "raw",
    gap_threshold_seconds: 300,
    from_ts: sampleTs - 3600,
    to_ts: sampleTs,
    speed_bps: 1_000_000_000,
    summary: {
      rx_avg: 100_000_000, rx_max: 200_000_000,
      tx_avg: 50_000_000, tx_max: 80_000_000,
    },
    points: [
      { ts: sampleTs - 3600, rx_bps: 100_000_000, tx_bps: 50_000_000 },
      { ts: sampleTs - 1800, rx_bps: 200_000_000, tx_bps: 80_000_000 },
      { ts: sampleTs, rx_bps: 150_000_000, tx_bps: 60_000_000 },
    ],
  });
});
__define("document", origDoc);

const walk = (node, out = []) => {
  if (!node || typeof node !== "object") return out;
  out.push(node);
  for (const ch of node.children || []) walk(ch, out);
  return out;
};
const findCls = (root, cls) =>
  walk(root).filter((n) => (n.className || "").split(/\s+/).includes(cls));
const svgNode = walk(chartArea).find((n) => n.tagName === "SVG");
const svgWrap = findCls(chartArea, "traffic-svg-wrap")[0];
const chartStruct = {
  hasPlotGrid: findCls(chartArea, "traffic-plot-grid").length === 1,
  yAxisLabels: (findCls(chartArea, "traffic-y-axis")[0]?.children || [])
    .map((c) => c.textContent),
  xAxisLabels: (findCls(chartArea, "traffic-x-axis")[0]?.children || [])
    .map((c) => c.textContent),
  xAxisRange: findCls(chartArea, "traffic-x-axis")[0]?.dataset?.range,
  svgTextCount: walk(svgNode).filter((n) => n.tagName === "TEXT").length,
  svgHasPreserveAspectNone: svgNode?.attrs?.preserveAspectRatio === "none",
  tooltipInWrap: svgWrap ? findCls(svgWrap, "traffic-tooltip").length === 1 : false,
  dotsInWrap: svgWrap ? findCls(svgWrap, "traffic-dot").length === 2 : false,
};

__done({
  segs, unitsEn, unitsRu, spark, sparkEmpty,
  shortTimesRu, shortTimesEn, chartStruct,
});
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

    def test_short_traffic_time_formats(self):
        for lang_key in ("shortTimesRu", "shortTimesEn"):
            fmt = self.out[lang_key]
            # 1h: time only (HH:MM), no date/year
            self.assertRegex(fmt["h1"], r"^\d{2}:\d{2}$")
            # 24h: compact day.month time, no 4-digit year
            self.assertNotIn("2026", fmt["h24"])
            self.assertIn(":", fmt["h24"])
            # 7d / 30d: compact day.month, no year and no time
            for key in ("d7", "d30"):
                self.assertNotIn("2026", fmt[key])
                self.assertNotIn(":", fmt[key])

    def test_render_traffic_chart_uses_html_axes_and_in_plot_tooltip(self):
        cs = self.out["chartStruct"]
        self.assertTrue(cs["hasPlotGrid"])
        self.assertEqual(len(cs["yAxisLabels"]), 3)
        self.assertEqual(len(cs["xAxisLabels"]), 3)
        self.assertEqual(cs["xAxisRange"], "24h")
        self.assertEqual(cs["svgTextCount"], 0)
        self.assertTrue(cs["svgHasPreserveAspectNone"])
        self.assertTrue(cs["tooltipInWrap"])
        self.assertTrue(cs["dotsInWrap"])
        for lbl in cs["xAxisLabels"]:
            self.assertNotIn("2026", lbl)


if __name__ == "__main__":
    unittest.main()
