"""The fonts switch and the map's canvas (v0.8.18).

A setting of this browser (moonlan-fonts): inter-dejavu by default,
inter-jetbrains, noto or system, put on <html data-fonts>; style.css
gives each set --font-ui and --font-mono and every font-family of the
page reads them. The map's canvas takes a font by name, and ui-monospace
— what it was given for the addresses — only Safari knows: Chrome and
Firefox wrote them in their canvas default, with serifs. Now every
node, link and default of the canvas names the set's own list, loaded
first, and the set changes on the map at once.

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
from web_source import APP, NODE, STYLE, page_script, strings  # noqa: E402

PAGE = r"""
lang = "en";
const loads = [];
const root = { attrs: {}, setAttribute(k, v) { this.attrs[k] = String(v); } };
const docStub = document;
__define("document", new Proxy({
  documentElement: root,
  fonts: { load: (font) => { loads.push(font); return Promise.resolve([]); } },
}, { get: (target, key) => (key in target ? target[key] : docStub[key]) }));
const nodes = new Map([
  ["sw:10.1.0.1", { id: "sw:10.1.0.1" }],
  ["host:02:ee:00:00:00:05", { id: "host:02:ee:00:00:00:05" }],
  ["bridge:02:ee:00:00:00:07", { id: "bridge:02:ee:00:00:00:07" }],
  ["uplink:10.1.0.1", { id: "uplink:10.1.0.1" }],
]);
const edges = new Map([["e1", { id: "e1", font: { color: "#888", size: 11, strokeWidth: 0, face: "old" } }]]);
const options = [];
let redraws = 0;
nodesDs = __visDataSet({ getIds: () => [...nodes.keys()],
            update: (rows) => rows.forEach((r) => nodes.set(r.id, { ...nodes.get(r.id), ...r })) });
edgesDs = __visDataSet({ get: () => [...edges.values()],
            update: (rows) => rows.forEach((r) => edges.set(r.id, { ...edges.get(r.id), ...r })) });
network = __visNetwork({ setOptions: (o) => options.push(o), redraw: () => redraws++ });
const faces = () => Object.fromEntries([...nodes].map(([id, n]) => [id.split(":")[0], n.font.face]));
(async () => {
  const out = { start: fontSet() };
  await applyFonts();
  out.first = { attr: root.attrs["data-fonts"], loads: loads.splice(0), faces: faces(),
                edge: edges.get("e1").font, redraws };
  setFonts("noto");
  await canvasFontsReady;
  out.noto = { attr: root.attrs["data-fonts"], loads: loads.splice(0), faces: faces(),
               edge: edges.get("e1").font.face, stored: localStorage.getItem("moonlan-fonts"),
               options: options[options.length - 1], redraws };
  setFonts("system");
  await canvasFontsReady;
  out.system = { attr: root.attrs["data-fonts"], loads: loads.splice(0), faces: faces() };
  setFonts("comic");
  await canvasFontsReady;
  out.unknown = { attr: root.attrs["data-fonts"], set: fontSet() };
  // a named node's caption: its markup takes the faces too
  nodeNames = new Map([["host:02:ee:00:00:00:05", "Room 2 printer"]]);
  setFonts("inter-jetbrains");
  await canvasFontsReady;
  out.named = nodeFont("host:02:ee:00:00:00:05");
  out.tag = portTagFont(10);
  __done(out);
})();
"""


def run(kept=None):
    script = page_script(PAGE)
    if kept is not None:
        script = script.replace(
            "\nconst __DATA",
            "\nlocalStorage.setItem(\"moonlan-fonts\", %s);\nconst __DATA" % json.dumps(kept), 1)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "page.js"
        path.write_text(script, encoding="utf-8")
        done = subprocess.run([NODE, str(path)], capture_output=True, text=True,
                              timeout=60, check=True)
    return json.loads(done.stdout.strip().splitlines()[-1])


DEJAVU = '"DejaVu Sans Mono", Consolas, "Liberation Mono", Menlo, monospace'
INTER = '"Inter", system-ui, "Segoe UI", Roboto, "Liberation Sans", sans-serif'


@unittest.skipUnless(NODE, "node is not installed")
class SwitchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = run()

    def test_the_default_set(self):
        first = self.out["first"]
        self.assertEqual(self.out["start"], "inter-dejavu")
        self.assertEqual(first["attr"], "inter-dejavu")
        self.assertEqual(first["faces"], {"sw": INTER, "host": DEJAVU, "bridge": INTER, "uplink": INTER})
        self.assertEqual(first["edge"]["face"], INTER)
        # the rest of the link's font is kept
        self.assertEqual(first["edge"]["size"], 11)
        # the page's own start drew it too
        self.assertGreaterEqual(first["redraws"], 1)

    def test_both_weights_of_both_families_are_loaded_first(self):
        self.assertEqual(sorted(self.out["first"]["loads"]), sorted([
            '400 14px "Inter"', '700 14px "Inter"',
            '400 14px "DejaVu Sans Mono"', '700 14px "DejaVu Sans Mono"']))

    def test_a_new_set_at_once(self):
        noto = self.out["noto"]
        self.assertEqual((noto["attr"], noto["stored"]), ("noto", "noto"))
        self.assertTrue(noto["faces"]["host"].startswith('"Noto Sans Mono", '))
        self.assertTrue(noto["faces"]["sw"].startswith('"Noto Sans", '))
        self.assertTrue(noto["edge"].startswith('"Noto Sans", '))
        self.assertEqual(noto["options"]["nodes"]["font"]["face"], noto["faces"]["sw"])
        self.assertEqual(noto["options"]["edges"]["font"]["face"], noto["faces"]["sw"])
        self.assertEqual(noto["redraws"], self.out["first"]["redraws"] + 1)

    def test_the_system_set_loads_nothing(self):
        system = self.out["system"]
        self.assertEqual(system["attr"], "system")
        self.assertEqual(system["loads"], [])
        self.assertTrue(system["faces"]["sw"].startswith("system-ui, "))
        self.assertTrue(system["faces"]["host"].startswith('"Cascadia Mono", Consolas, '))

    def test_an_unknown_set_is_the_default(self):
        self.assertEqual(self.out["unknown"], {"attr": "inter-dejavu", "set": "inter-dejavu"})
        self.assertEqual(run("comic")["start"], "inter-dejavu")
        self.assertEqual(run("noto")["first"]["attr"], "noto")

    def test_markup_and_tags(self):
        named = self.out["named"]
        mono = '"JetBrains Mono", Consolas, "Liberation Mono", Menlo, monospace'
        self.assertEqual(named["face"], mono)
        self.assertEqual(named["bold"]["face"], mono)
        self.assertEqual(named["mono"]["face"], mono)
        self.assertEqual(self.out["tag"], "600 10px " + INTER)


def css_block(selector):
    body = STYLE[STYLE.index(selector + " {"):]
    return body[:body.index("}")]


class SourceTest(unittest.TestCase):
    def test_no_canvas_font_without_fallbacks(self):
        self.assertNotIn("ui-monospace", APP)
        self.assertNotIn('face: "system-ui"', APP)
        self.assertEqual(re.findall(r"arial", APP, re.I), [])
        # every face given to vis comes from the set
        for face in re.findall(r"face: ([^,}\n]+)", APP):
            with self.subTest(face):
                self.assertRegex(face.strip(), r"^(faces\.(ui|mono)|base\.face|canvasFonts\(\)\.(ui|mono))$")

    def test_every_font_family_reads_the_variables(self):
        rest = re.sub(r"@font-face \{.*?\}", "", STYLE, flags=re.S)
        for value in re.findall(r"font-family:\s*([^;]+);", rest):
            with self.subTest(value):
                self.assertIn(value, ("var(--font-ui)", "var(--font-mono)", "inherit"))

    def test_the_families(self):
        # one attribute for each kind (v0.8.19), every family ending in
        # the system's own
        self.assertIn(':root,\n:root[data-font-ui="inter"] {', STYLE)
        self.assertIn(':root,\n:root[data-font-mono="dejavu-mono"] {', STYLE)
        for name, first in (("inter", '"Inter"'), ("adwaita-sans", '"Adwaita Sans"'),
                            ("cantarell", '"Cantarell"'), ("noto-sans", '"Noto Sans"')):
            block = css_block(f':root[data-font-ui="{name}"]')
            self.assertIn(f"--font-ui: {first}, system-ui", block)
        for name, first in (("dejavu-mono", '"DejaVu Sans Mono"'), ("jetbrains-mono", '"JetBrains Mono"'),
                            ("adwaita-mono", '"Adwaita Mono"'), ("noto-mono", '"Noto Sans Mono"')):
            block = css_block(f':root[data-font-mono="{name}"]')
            self.assertIn(f"--font-mono: {first}, Consolas, ", block)
        self.assertIn('--font-ui: system-ui, "Segoe UI", Roboto, "Noto Sans", "Liberation Sans", sans-serif;',
                      css_block(':root[data-font-ui="system"]'))
        self.assertIn('--font-mono: ui-monospace, "Cascadia Mono", Consolas, "DejaVu Sans Mono", '
                      '"Liberation Mono", Menlo, monospace;', css_block(':root[data-font-mono="system"]'))
        self.assertNotIn("data-fonts", STYLE)
        self.assertIn("button, input, select, textarea { font-family: inherit; }", STYLE)

    def test_every_family_of_app_js_in_the_style(self):
        for attr, table in (("data-font-ui", "FONT_UI"), ("data-font-mono", "FONT_MONO")):
            block = APP[APP.index(f"const {table} = {{"):]
            block = block[:block.index("\n};")]
            for name in re.findall(r'^  "?([a-z-]+)"?: \{ family:', block, re.M):
                with self.subTest((attr, name)):
                    self.assertIn(f':root[{attr}="{name}"] {{', STYLE)

    def test_words(self):
        for lang in ("en", "ru"):
            table = strings(lang)
            for key in ("fontsLabel", "fontSamplePort", "fontSet_inter_dejavu", "fontSet_inter_jetbrains",
                        "fontSet_noto", "fontSet_system", "fontSet_adwaita", "fontSet_cantarell",
                        "fontSet_custom", "fontSetHint_inter_dejavu", "fontSetHint_adwaita",
                        "fontSetHint_cantarell", "fontUiLabel", "fontMonoLabel", "fontFamily_system",
                        "fontNoteGnome48", "fontNoteGnomeOld"):
                with self.subTest((lang, key)):
                    self.assertTrue(table.get(key))
        self.assertEqual(strings("ru")["fontSet_system"], "Системные")
        self.assertEqual(strings("ru")["fontSet_custom"], "Свой…")
        self.assertEqual(strings("ru")["fontSetHint_cantarell"], "GNOME до 48")


if __name__ == "__main__":
    unittest.main()
