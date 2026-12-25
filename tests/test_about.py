"""About (v0.8.1): which build is running, what it runs on, and the
server's own facts for an administrator only."""

import asyncio
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import service_fixture  # noqa: F401  (sets MOONLAN_CONFIG first)
from asgi_client import call
from web_source import NODE, run_page

from moonlan import __version__, about, server, signin
from moonlan.access import Principal
from moonlan.routes import system

ROOT = Path(__file__).resolve().parent.parent
SHA = "317bd0c2f5a1e9d0c4b7a8e6f3d2c1b0a9e8d7c6"
OTHER = "d47f2de0000000000000000000000000000000aa"


class ApiTest(unittest.TestCase):
    def ask(self, who, sign_in_on=True):
        token = signin._current.set(who)
        try:
            with mock.patch.object(server.rt.sign_in, "sign_in_on", lambda: sign_in_on):
                return asyncio.run(system.api_about())
        finally:
            signin._current.reset(token)

    def test_the_server_block_for_an_administrator_only(self):
        for who in (Principal("v", "viewer"), Principal("u", "user")):
            with self.subTest(role=who.role):
                self.assertNotIn("server", self.ask(who))
        block = self.ask(Principal("a", "admin"))["server"]
        self.assertEqual(set(block), {"python", "os", "started_at", "uptime", "sign_in", "https"})
        self.assertIs(block["sign_in"], True)
        self.assertIn(block["https"], ("own", "proxy", "off"))
        # sign-in off: everybody is the administrator
        self.assertIs(self.ask(None, sign_in_on=False)["server"]["sign_in"], False)

    def test_what_everybody_sees(self):
        body = self.ask(Principal("v", "viewer"))
        self.assertEqual(body["version"], __version__)
        self.assertEqual(body["copyright"], "2026 neonight-d")
        self.assertEqual({"loaded", "date", "command"}, set(body["ieee"]))
        names = [c["name"] for c in body["components"]]
        self.assertEqual(names, ["FastAPI", "Starlette", "Uvicorn", "pysnmp", "PyYAML",
                                 "fido2", "cryptography",
                                 # optional, the daily DNS recheck (v0.8.20)
                                 "dnspython", "vis-network",
                                 # the page's fonts (v0.8.18, tests/test_fonts.py)
                                 "Inter", "DejaVu Sans Mono", "JetBrains Mono", "Noto Sans",
                                 "Noto Sans Mono",
                                 # GNOME's (v0.8.19)
                                 "Cantarell", "Adwaita Sans", "Adwaita Mono"])
        fastapi = body["components"][0]
        self.assertTrue(fastapi["version"])  # installed: the tests run on it

    def test_a_package_that_is_not_installed(self):
        missing = about.importlib.metadata.PackageNotFoundError
        with mock.patch.object(about.importlib.metadata, "version", side_effect=missing):
            rows = about.components()
        self.assertTrue(all(r["version"] is None for r in rows if r["where"] == "server"))
        self.assertEqual([r["version"] for r in rows if r["name"] == "vis-network"], ["9.1.9"])

    def test_the_licence(self):
        answer = call(server.app, "GET", "/api/about/license")
        self.assertEqual(answer.status, 200)
        self.assertEqual(answer.body.decode("utf-8"), (ROOT / "LICENSE").read_text(encoding="utf-8"))
        self.assertTrue(answer.header("content-type")[0].startswith("text/plain"))


class BuildTest(unittest.TestCase):
    """The commit, read out of .git without running git"""

    def clone(self, head="ref: refs/heads/main\n"):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / ".git" / "refs" / "heads").mkdir(parents=True)
        (root / ".git" / "HEAD").write_text(head)
        return root

    def test_a_branch_in_its_own_file(self):
        root = self.clone()
        (root / ".git" / "refs" / "heads" / "main").write_text(SHA + "\n")
        self.assertEqual(about.build_hash(root), SHA[:7])

    def test_a_branch_in_packed_refs(self):
        root = self.clone()
        (root / ".git" / "packed-refs").write_text(
            "# pack-refs with: peeled fully-peeled sorted\n"
            f"{OTHER} refs/heads/other\n"
            f"{SHA} refs/heads/main\n"
            f"^{OTHER}\n"
        )
        self.assertEqual(about.build_hash(root), SHA[:7])

    def test_the_branch_file_wins_over_packed_refs(self):
        root = self.clone()
        (root / ".git" / "packed-refs").write_text(f"{OTHER} refs/heads/main\n")
        (root / ".git" / "refs" / "heads" / "main").write_text(SHA + "\n")
        self.assertEqual(about.build_hash(root), SHA[:7])

    def test_a_detached_head(self):
        self.assertEqual(about.build_hash(self.clone(SHA + "\n")), SHA[:7])

    def test_a_worktree(self):
        main = self.clone()
        (main / ".git" / "refs" / "heads" / "feature").write_text(SHA + "\n")
        tree = main / ".git" / "worktrees" / "feature"
        tree.mkdir(parents=True)
        (tree / "HEAD").write_text("ref: refs/heads/feature\n")
        (tree / "commondir").write_text("../..\n")
        checkout = main / "checkout"
        checkout.mkdir()
        (checkout / ".git").write_text(f"gitdir: {tree}\n")
        self.assertEqual(about.build_hash(checkout), SHA[:7])

    def test_no_clone_no_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(about.build_hash(Path(tmp)))
        # a branch nobody has committed to yet
        self.assertIsNone(about.build_hash(self.clone()))
        # not a hash
        root = self.clone()
        (root / ".git" / "refs" / "heads" / "main").write_text("garbage\n")
        self.assertIsNone(about.build_hash(root))


class DnspythonTest(unittest.TestCase):
    """dnspython in About (v0.8.20): optional like fido2, not below 2.9.2"""

    def test_installed_and_recent_enough(self):
        row = next(r for r in about.components() if r["name"] == "dnspython")
        self.assertEqual((row["license"], row["where"]), ("ISC", "server"))
        self.assertGreaterEqual(tuple(int(p) for p in row["version"].split(".")[:3]), (2, 9, 2))

    def test_not_installed_says_none(self):
        real = about.importlib.metadata.version

        def version(dist):
            if dist == "dnspython":
                raise about.importlib.metadata.PackageNotFoundError(dist)
            return real(dist)
        with mock.patch.object(about.importlib.metadata, "version", version):
            row = next(r for r in about.components() if r["name"] == "dnspython")
        self.assertIsNone(row["version"])

    def test_the_requirement(self):
        lines = [line.strip() for line in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()]
        self.assertIn("dnspython>=2.9.2,<3", lines)


class CryptographyTest(unittest.TestCase):
    """cryptography in About (v0.8.21): optional for SNMPv3 authPriv, >= 44.0.0"""

    def test_installed_and_recent_enough(self):
        row = next(r for r in about.components() if r["name"] == "cryptography")
        self.assertEqual(
            (row["license"], row["where"]),
            ("Apache-2.0 OR BSD-3-Clause", "server"),
        )
        self.assertGreaterEqual(
            tuple(int(p) for p in row["version"].split(".")[:3]), (44, 0, 0)
        )

    def test_not_installed_says_none(self):
        real = about.importlib.metadata.version

        def version(dist):
            if dist == "cryptography":
                raise about.importlib.metadata.PackageNotFoundError(dist)
            return real(dist)

        with mock.patch.object(about.importlib.metadata, "version", version):
            row = next(r for r in about.components() if r["name"] == "cryptography")
        self.assertIsNone(row["version"])

    def test_the_requirement(self):
        lines = [
            line.strip()
            for line in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
        ]
        self.assertIn("cryptography>=44.0.0", lines)


class LicenceTableTest(unittest.TestCase):
    def test_every_requirement_has_its_licence(self):
        def key(name):
            return re.sub(r"[-_.]+", "-", name).lower()

        required = set()
        for line in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines():
            line = line.split("#")[0].strip()
            if line:
                required.add(key(re.match(r"[A-Za-z0-9_.-]+", line).group(0)))
        table = {key(dist): licence for _, dist, licence in about.COMPONENTS}
        self.assertEqual(sorted(required - set(table)), [])
        for licence in table.values():
            # ISC: dnspython (v0.8.20)
            self.assertRegex(licence, r"^(MIT|ISC|BSD-[23]-Clause|Apache-2\.0|MPL-2\.0)( (OR|AND) |, |$)")

    def test_the_browser_component_is_the_one_the_page_loads(self):
        index = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
        for name, version, _ in about.BROWSER_COMPONENTS:
            # served by MoonLan itself since v0.8.3
            self.assertIn(f'src="vendor/{name}-{version}/', index)
            self.assertTrue((ROOT / "web" / "vendor" / f"{name}-{version}").is_dir())

    def test_the_copyright_line_is_the_licence_file_s(self):
        self.assertEqual(about.copyright_line("MIT License\n\nCopyright (c) 2026 neonight-d\n"),
                         "2026 neonight-d")
        self.assertIsNone(about.copyright_line("no such line"))


@unittest.skipUnless(NODE, "node is not installed")
class AboutThanksWebTest(unittest.TestCase):
    def test_about_panel_credits_claude_gemini_and_antigravity(self):
        script = r"""
const fakeEl = (tag) => {
  const el = {
    tag, attrs: {}, children: [], textContent: "",
    className: "",
    classList: {
      add() {}, remove() {}, toggle() { return false; },
      contains() { return true; },
    },
    setAttribute(k, v) { this.attrs[k] = String(v); },
    getAttribute(k) { return this.attrs[k]; },
    addEventListener() {},
    replaceChildren(...items) { this.children = items; },
    append(...items) { this.children.push(...items); },
    appendChild(item) { this.children.push(item); return item; },
  };
  return el;
};
document = {
  createElement: fakeEl,
  createTextNode: (t) => String(t),
  getElementById: () => fakeEl("div"),
};
els.aboutBody = fakeEl("div");
els.about = fakeEl("div");
els.aboutClose = fakeEl("button");
me = { sign_in: true, role: "viewer" };
aboutData = {
  version: "0.8.21", build: "abc1234", copyright: "2026 neonight-d",
  components: [], ieee: { loaded: false, date: null, command: "cmd" },
};
const flatten = (node) => {
  if (node == null) return [];
  if (typeof node === "string") return [node];
  if (Array.isArray(node)) return node.flatMap(flatten);
  return [node, ...(node.children || []).flatMap(flatten)];
};
const inspect = (language) => {
  lang = language;
  renderAbout();
  const thanks = els.aboutBody.children.find((c) => c && c.className === "about-thanks");
  const all = flatten(thanks);
  const text = all.map((n) => (typeof n === "string" ? n : n.textContent || "")).join("");
  const links = all
    .filter((n) => n && typeof n === "object" && n.tag === "a")
    .map((a) => ({ text: a.textContent, href: a.href || a.attrs.href, target: a.target || a.attrs.target, rel: a.rel || a.attrs.rel }));
  return { text, links };
};
__done({ en: inspect("en"), ru: inspect("ru") });
"""
        out = run_page(script)
        expected_urls = {
            "https://github.com/anthropics/claude-code",
            "https://www.anthropic.com/",
            "https://gemini.google.com",
            "https://about.google",
        }
        for language in ("en", "ru"):
            with self.subTest(lang=language):
                self.assertIn("Google Antigravity", out[language]["text"])
                links = out[language]["links"]
                self.assertEqual({lnk["href"] for lnk in links}, expected_urls)
                for lnk in links:
                    self.assertEqual(lnk["target"], "_blank")
                    self.assertEqual(lnk["rel"], "noopener noreferrer")


if __name__ == "__main__":
    unittest.main()
