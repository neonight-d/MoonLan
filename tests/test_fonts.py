"""The page's own fonts (v0.8.18; GNOME's three since v0.8.19).

Eight families in web/vendor/fonts, each with its licence, every file's
origin and SHA-256 in SOURCES.md, all declared in style.css with
relative addresses and font-display: swap — served by MoonLan, no
internet. The default set (Inter + DejaVu Sans Mono) is at most 400 KB,
all of them together at most 2 MB. About lists them.

Run with:  python -m unittest discover -s tests
"""

import hashlib
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import service_fixture  # noqa: E402,F401  (sets MOONLAN_CONFIG first)
from asgi_client import call  # noqa: E402
from web_source import STYLE, WEB  # noqa: E402

from moonlan import about, server  # noqa: E402

FONTS = WEB / "vendor" / "fonts"
SOURCES = (FONTS / "SOURCES.md").read_text(encoding="utf-8")
FACES = re.findall(r"@font-face \{(.*?)\}", STYLE, re.S)
LICENCES = ("OFL.txt", "LICENSE.txt", "LICENSE", "COPYING")


def urls():
    return [u for face in FACES for u in re.findall(r'url\("([^"]+)"\)', face)]


class FilesTest(unittest.TestCase):
    def test_every_url_is_a_file_here(self):
        self.assertEqual(len(urls()), 12)
        for url in urls():
            with self.subTest(url):
                self.assertTrue(url.startswith("vendor/fonts/"), "relative, from MoonLan")
                self.assertTrue((WEB / url).is_file())

    def test_every_file_is_declared(self):
        on_disk = {str(p.relative_to(WEB)) for p in FONTS.rglob("*.woff2")}
        self.assertEqual(on_disk, set(urls()))

    def test_every_face_swaps(self):
        for face in FACES:
            with self.subTest(face[:60]):
                self.assertIn("font-display: swap;", face)
                self.assertIn('format("woff2")', face)

    def test_every_family_has_its_licence(self):
        folders = [p for p in FONTS.iterdir() if p.is_dir()]
        self.assertEqual(sorted(p.name for p in folders),
                         sorted(folder for *_, folder in about.FONTS))
        for folder in folders:
            with self.subTest(folder.name):
                self.assertTrue(any((folder / name).is_file() for name in LICENCES))

    def test_no_reserved_font_name(self):
        # what is before the licence's own text: the copyright lines,
        # where an OFL font names its Reserved Font Names (v0.8.19)
        for folder in [p for p in FONTS.iterdir() if p.is_dir()]:
            for name in LICENCES:
                path = folder / name
                if not path.is_file():
                    continue
                text = path.read_text(encoding="utf-8")
                head = text.split("SIL OPEN FONT LICENSE")[0] if "SIL OPEN FONT LICENSE" in text else text
                with self.subTest(str(path.relative_to(FONTS))):
                    self.assertNotRegex(head, r"(?i)reserved\s+font\s+names?\s+[\"“']")
                    self.assertNotIn("with Reserved Font Name", head)

    def test_the_sizes(self):
        size = lambda folder: sum(p.stat().st_size for p in (FONTS / folder).glob("*.woff2"))
        self.assertLessEqual(size("inter") + size("dejavu-sans-mono"), 400 * 1024)
        self.assertLessEqual(sum(p.stat().st_size for p in FONTS.rglob("*.woff2")), 2048 * 1024)

    def test_the_hashes_in_sources(self):
        rows = re.findall(r"^\| `([^`]+)` \|.*\| `([0-9a-f]{64})` \|$", SOURCES, re.M)
        listed = {path for path, _ in rows}
        every = {str(p.relative_to(FONTS)) for p in FONTS.rglob("*") if p.is_file() and p.name != "SOURCES.md"}
        self.assertEqual(listed, every)
        for path, digest in rows:
            with self.subTest(path):
                self.assertEqual(hashlib.sha256((FONTS / path).read_bytes()).hexdigest(), digest)

    def test_sources_says_where_and_how(self):
        for word in ("pyftsubset", "github.com/rsms/inter/releases",
                     "github.com/dejavu-fonts/dejavu-fonts/releases",
                     "github.com/JetBrains/JetBrainsMono/releases",
                     "github.com/notofonts/latin-greek-cyrillic/releases",
                     "download.gnome.org/sources/cantarell-fonts/0.303/cantarell-fonts-0.303.1.tar.xz",
                     "download.gnome.org/sources/adwaita-fonts/51/adwaita-fonts-51.0.tar.xz",
                     "SOURCE_DATE_EPOCH", "OFL-FAQ", "Reserved Font Name"):
            self.assertIn(word, SOURCES)


class ServedTest(unittest.TestCase):
    def test_moonlan_serves_them(self):
        for url in urls():
            with self.subTest(url):
                answer = call(server.app, "GET", "/" + url)
                self.assertEqual(answer.status, 200)
                self.assertEqual(answer.body, (WEB / url).read_bytes())


class AboutTest(unittest.TestCase):
    def test_about_lists_them_in_the_browser(self):
        rows = {r["name"]: r for r in about.components()}
        for name, version, licence, _ in about.FONTS:
            with self.subTest(name):
                self.assertEqual(rows[name], {"name": name, "version": version,
                                              "license": licence, "where": "browser"})
                self.assertIn(f"{name} {version}", SOURCES)


if __name__ == "__main__":
    unittest.main()
