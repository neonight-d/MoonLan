"""Fonts by set or one by one: GNOME's sets and "Custom…" (v0.8.19).

A text font and a monospaced one, each on an attribute of its own —
<html data-font-ui> and <html data-font-mono>; style.css reads them.
Six sets give a pair each (Adwaita Sans + Adwaita Mono and Cantarell +
DejaVu Sans Mono are new); "Custom…" shows two more lists under the
set, a text font and a monospaced one, starting from the pair in use
the first time and coming back as left. The map's canvas takes the
pair's lists, both weights of both families loaded first. Anything
unknown is the default.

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
from web_source import NODE, page_script  # noqa: E402

PAGE = r"""
lang = "en";
const loads = [];
const root = { attrs: {}, setAttribute(k, v) { this.attrs[k] = String(v); } };
const docStub2 = document;
__define("document", new Proxy({
  createElement: (tag) => fake(tag),
  documentElement: root,
  fonts: { load: (font) => { loads.push(font); return Promise.resolve([]); } },
}, { get: (target, key) => (key in target ? target[key] : docStub2[key]) }));
const nodes = new Map([["sw:10.1.0.1", { id: "sw:10.1.0.1" }], ["host:02:ee:00:00:00:05", { id: "host:02:ee:00:00:00:05" }]]);
nodesDs = __visDataSet({ getIds: () => [...nodes.keys()],
            update: (rows) => rows.forEach((r) => nodes.set(r.id, { ...nodes.get(r.id), ...r })) });
edgesDs = __visDataSet({ get: () => [], update: () => {} });
network = __visNetwork({ setOptions: () => {}, redraw: () => {} });
els.settings = fake("div"); els.settings.classList.add("hidden");
els.account = fake("div"); els.account.classList.add("hidden");
const deep = (el) => (el.children || []).flatMap((c) => (typeof c === "object" ? [c, ...deep(c)] : []));
const seen = () => ({
  set: fontSet(), attrs: { ...root.attrs },
  canvas: { ui: nodes.get("sw:10.1.0.1").font.face, mono: nodes.get("host:02:ee:00:00:00:05").font.face },
  loads: loads.splice(0),
  stored: ["moonlan-fonts", "moonlan-font-ui", "moonlan-font-mono"].map((k) => localStorage.getItem(k)),
});
// the lists of "On this device": the set, and "Custom…"'s two
function lists() {
  me = { sign_in: false };
  const every = deep(deviceSettings(true).reduce((box, part) => { box.append(part); return box; }, fake("div")));
  return every.filter((el) => el.classList && el.classList.contains("select-box")).map((box) => ({
    kind: box.className.replace("select-box ", ""),
    value: box.select.children.find((o) => o.getAttribute("selected") !== null)?.getAttribute("value") ?? null,
    options: box.select.children.map((o) => o.getAttribute("value")),
    labels: box.select.children.map((o) => o.textContent),
  }));
}
(async () => {
  const out = { start: (await applyFonts(), seen()) };
  out.sets = {};
  for (const name of ["inter-dejavu", "inter-jetbrains", "noto", "adwaita", "cantarell", "system"]) {
    setFonts(name);
    await canvasFontsReady;
    out.sets[name] = seen();
  }
  setFonts("adwaita");
  await canvasFontsReady;
  loads.length = 0;
  out.adwaitaLists = lists();
  // "Custom…" the first time: the pair in use
  setFonts("custom");
  await canvasFontsReady;
  out.custom = { ...seen(), lists: lists() };
  setCustomFont("ui", "cantarell");
  await canvasFontsReady;
  out.cantarell = seen();
  setCustomFont("mono", "system");
  await canvasFontsReady;
  out.monoSystem = seen();
  setCustomFont("mono", "comic");
  out.unknownFamily = fontPair();
  // back to a set, the lists gone; and "Custom…" again as it was left
  setFonts("noto");
  await canvasFontsReady;
  out.noto = { ...seen(), lists: lists().map((l) => l.kind) };
  setFonts("custom");
  await canvasFontsReady;
  out.again = seen();
  setFonts("comic");
  out.unknownSet = fontSet();
  __done(out);
})();
"""

KEPT = r"""
const root = { attrs: {}, setAttribute(k, v) { this.attrs[k] = String(v); } };
const docStub2 = document;
__define("document", new Proxy({ documentElement: root, fonts: { load: () => Promise.resolve([]) } },
  { get: (target, key) => (key in target ? target[key] : docStub2[key]) }));
applyFonts();
__done({ set: fontSet(), pair: fontPair(), attrs: root.attrs, canvas: canvasFonts() });
"""


def run(code, kept=None):
    script = page_script(DOM + code)
    if kept:
        sets = "".join("localStorage.setItem(%s, %s);\n" % (json.dumps(k), json.dumps(v)) for k, v in kept.items())
        script = script.replace("\nconst __DATA", "\n" + sets + "const __DATA", 1)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "page.js"
        path.write_text(script, encoding="utf-8")
        done = subprocess.run([NODE, str(path)], capture_output=True, text=True,
                              timeout=60, check=True)
    return json.loads(done.stdout.strip().splitlines()[-1])


UI_TAIL = 'system-ui, "Segoe UI", Roboto, "Liberation Sans", sans-serif'
MONO_TAIL = 'Consolas, "Liberation Mono", Menlo, monospace'


@unittest.skipUnless(NODE, "node is not installed")
class PairTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = run(PAGE)

    def test_every_set_gives_its_pair(self):
        expected = {
            "inter-dejavu": ("inter", "dejavu-mono", "Inter", "DejaVu Sans Mono"),
            "inter-jetbrains": ("inter", "jetbrains-mono", "Inter", "JetBrains Mono"),
            "noto": ("noto-sans", "noto-mono", "Noto Sans", "Noto Sans Mono"),
            "adwaita": ("adwaita-sans", "adwaita-mono", "Adwaita Sans", "Adwaita Mono"),
            "cantarell": ("cantarell", "dejavu-mono", "Cantarell", "DejaVu Sans Mono"),
        }
        for name, (ui, mono, ui_family, mono_family) in expected.items():
            seen = self.out["sets"][name]
            with self.subTest(name):
                self.assertEqual(seen["attrs"], {"data-fonts": name, "data-font-ui": ui, "data-font-mono": mono})
                self.assertEqual(seen["canvas"], {"ui": f'"{ui_family}", {UI_TAIL}',
                                                  "mono": f'"{mono_family}", {MONO_TAIL}'})
                self.assertEqual(sorted(seen["loads"]), sorted(
                    f'{w} 14px "{f}"' for f in (ui_family, mono_family) for w in ("400", "700")))
                self.assertEqual(seen["stored"], [name, None, None])
        system = self.out["sets"]["system"]
        self.assertEqual(system["attrs"], {"data-fonts": "system", "data-font-ui": "system",
                                           "data-font-mono": "system"})
        self.assertEqual(system["loads"], [])
        self.assertTrue(system["canvas"]["mono"].startswith('"Cascadia Mono", Consolas, '))
        self.assertNotIn("ui-monospace", system["canvas"]["mono"])

    def test_the_default(self):
        self.assertEqual(self.out["start"]["attrs"],
                         {"data-fonts": "inter-dejavu", "data-font-ui": "inter", "data-font-mono": "dejavu-mono"})

    def test_the_set_list(self):
        fonts = self.out["adwaitaLists"]
        self.assertEqual([l["kind"] for l in fonts], ["time-format", "font-set"])
        self.assertEqual(fonts[1]["options"], ["inter-dejavu", "inter-jetbrains", "noto", "adwaita",
                                               "cantarell", "system", "custom"])
        self.assertEqual(fonts[1]["labels"][3:], ["Adwaita Sans + Adwaita Mono", "Cantarell + DejaVu Sans Mono",
                                                  "System", "Custom…"])
        self.assertEqual(fonts[1]["value"], "adwaita")

    def test_custom_starts_from_the_pair_in_use(self):
        custom = self.out["custom"]
        self.assertEqual(custom["attrs"], {"data-fonts": "custom", "data-font-ui": "adwaita-sans",
                                           "data-font-mono": "adwaita-mono"})
        self.assertEqual(custom["stored"], ["custom", "adwaita-sans", "adwaita-mono"])
        kinds = {l["kind"]: l for l in custom["lists"]}
        self.assertEqual(list(kinds), ["time-format", "font-set", "font-ui", "font-mono"])
        self.assertEqual(kinds["font-ui"]["options"], ["inter", "adwaita-sans", "cantarell", "noto-sans", "system"])
        self.assertEqual(kinds["font-ui"]["labels"], ["Inter", "Adwaita Sans", "Cantarell", "Noto Sans", "System"])
        self.assertEqual(kinds["font-mono"]["options"],
                         ["dejavu-mono", "jetbrains-mono", "adwaita-mono", "noto-mono", "system"])
        self.assertEqual((kinds["font-ui"]["value"], kinds["font-mono"]["value"]), ("adwaita-sans", "adwaita-mono"))

    def test_a_pair_of_one_s_own(self):
        cantarell = self.out["cantarell"]
        self.assertEqual(cantarell["attrs"]["data-font-ui"], "cantarell")
        self.assertEqual(cantarell["attrs"]["data-font-mono"], "adwaita-mono")
        self.assertEqual(cantarell["stored"], ["custom", "cantarell", "adwaita-mono"])
        self.assertEqual(cantarell["canvas"]["ui"], f'"Cantarell", {UI_TAIL}')
        self.assertEqual(sorted(cantarell["loads"]), sorted(
            ['400 14px "Cantarell"', '700 14px "Cantarell"', '400 14px "Adwaita Mono"', '700 14px "Adwaita Mono"']))
        system = self.out["monoSystem"]
        self.assertEqual(system["stored"], ["custom", "cantarell", "system"])
        self.assertEqual(sorted(system["loads"]), ['400 14px "Cantarell"', '700 14px "Cantarell"'])
        self.assertEqual(self.out["unknownFamily"], {"ui": "cantarell", "mono": "system"})

    def test_a_set_hides_the_lists_and_custom_comes_back(self):
        noto = self.out["noto"]
        self.assertEqual(noto["lists"], ["time-format", "font-set"])
        # the pair of custom stays kept for its return
        self.assertEqual(noto["stored"], ["noto", "cantarell", "system"])
        again = self.out["again"]
        self.assertEqual(again["attrs"], {"data-fonts": "custom", "data-font-ui": "cantarell",
                                          "data-font-mono": "system"})
        self.assertEqual(self.out["unknownSet"], "inter-dejavu")


@unittest.skipUnless(NODE, "node is not installed")
class KeptTest(unittest.TestCase):
    def test_a_custom_pair_survives_a_reload(self):
        out = run(KEPT, {"moonlan-fonts": "custom", "moonlan-font-ui": "cantarell",
                         "moonlan-font-mono": "adwaita-mono"})
        self.assertEqual(out["set"], "custom")
        self.assertEqual(out["attrs"], {"data-fonts": "custom", "data-font-ui": "cantarell",
                                        "data-font-mono": "adwaita-mono"})
        self.assertEqual(out["canvas"]["mono"], f'"Adwaita Mono", {MONO_TAIL}')

    def test_unknown_values(self):
        default = {"ui": "inter", "mono": "dejavu-mono"}
        for kept in ({"moonlan-fonts": "comic"}, {"moonlan-fonts": "constructor"},
                     {"moonlan-fonts": "custom", "moonlan-font-ui": "comic", "moonlan-font-mono": "toString"},
                     {"moonlan-fonts": "custom"}):
            with self.subTest(kept):
                out = run(KEPT, kept)
                self.assertEqual(out["pair"], default)
        out = run(KEPT, {"moonlan-fonts": "custom", "moonlan-font-ui": "noto-sans", "moonlan-font-mono": "comic"})
        self.assertEqual(out["pair"], {"ui": "noto-sans", "mono": "dejavu-mono"})


if __name__ == "__main__":
    unittest.main()
