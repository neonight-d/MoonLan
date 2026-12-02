"""No module of moonlan/ uses another module's private names (v0.8.17).

After server.py was taken apart (v0.8.12–v0.8.14), 50 functions with a
leading underscore were called from other modules; v0.8.17 gave them
public names. An underscore says "for this module only", and this test
keeps it true: no module of moonlan/ imports a name with one leading
underscore from another module of moonlan/, and none reaches such a
name through another module (`hosts._x`, `moonlan.mapping.hosts._x`).
There are no exceptions: a name another module needs is public.

The tests may look inside a module; they are not checked.

Run with:  python -m unittest discover -s tests
"""

import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "moonlan"


def module_name(path: Path) -> str:
    parts = list(path.relative_to(ROOT).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


MODULES = {module_name(path): path for path in PACKAGE.rglob("*.py")}


def private(name: str) -> bool:
    return name.startswith("_") and not name.startswith("__")


def resolve(module: str, is_package: bool, level: int, target: str | None) -> str:
    """The absolute name of `from <level dots><target> import …`."""
    if not level:
        return target or ""
    base = module.split(".")
    if not is_package:
        base.pop()
    if level > 1:
        base = base[:len(base) - (level - 1)]
    return ".".join(base + ([target] if target else []))


def foreign_private(source: str, module: str, is_package: bool = False) -> list[str]:
    """Every private name of another moonlan module that `source` uses."""
    tree = ast.parse(source)
    found = []
    modules = {}  # a name in this file -> the moonlan module it stands for
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.asname:
                    modules[alias.asname] = alias.name
                else:
                    head = alias.name.split(".")[0]
                    modules[head] = head
        elif isinstance(node, ast.ImportFrom):
            source_module = resolve(module, is_package, node.level, node.module)
            for alias in node.names:
                sub = f"{source_module}.{alias.name}"
                if sub in MODULES:
                    modules[alias.asname or alias.name] = sub
                elif (private(alias.name) and source_module in MODULES
                      and source_module != module):
                    found.append(f"line {node.lineno}: from {source_module} import {alias.name}")

    def dotted(node) -> str | None:
        if isinstance(node, ast.Name):
            return modules.get(node.id)
        if isinstance(node, ast.Attribute):
            head = dotted(node.value)
            return f"{head}.{node.attr}" if head else None
        return None

    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and private(node.attr):
            owner = dotted(node.value)
            if owner in MODULES and owner != module:
                found.append(f"line {node.lineno}: {owner}.{node.attr}")
    return found


class PublicNamesTest(unittest.TestCase):
    def test_no_module_uses_another_modules_private_names(self):
        self.assertGreater(len(MODULES), 40)
        broken = {}
        for name, path in sorted(MODULES.items()):
            found = foreign_private(path.read_text(encoding="utf-8"), name,
                                    path.name == "__init__.py")
            if found:
                broken[name] = found
        self.assertEqual(broken, {})


class CheckTest(unittest.TestCase):
    """The check sees every way in, and nothing that is allowed."""

    def check(self, source, module="moonlan.mapping.build"):
        return foreign_private(source, module)

    def test_imports_by_name(self):
        for source in ("from .hosts import _x",
                       "from .hosts import public, _x",
                       "from ..derived import _x as y",
                       "from moonlan.mapping.hosts import _x",
                       "def f():\n    from .upkeep import _x\n"):
            with self.subTest(source):
                self.assertEqual(len(self.check(source)), 1)

    def test_reached_through_a_module(self):
        for source in ("from . import hosts\nhosts._x()",
                       "from .. import derived as d\nd._x",
                       "import moonlan.derived\nmoonlan.derived._x",
                       "import moonlan.mapping.hosts as h\nh._x",
                       "from moonlan import startup\nstartup._x()"):
            with self.subTest(source):
                self.assertEqual(len(self.check(source)), 1)

    def test_what_is_allowed(self):
        for source in ("from .hosts import x",
                       "from . import hosts\nhosts.x()",
                       "from moonlan import __version__",
                       "from .build import _own",           # the module itself
                       "import json\njson._default_encoder",  # not moonlan
                       "from .runtime import rt\nrt._x",      # an object, not a module
                       "def f(hosts):\n    return hosts._x"):
            with self.subTest(source):
                self.assertEqual(self.check(source), [])

    def test_a_package_resolves_from_itself(self):
        self.assertEqual(
            len(foreign_private("from .hosts import _x", "moonlan.mapping", True)), 1)
        self.assertEqual(resolve("moonlan.mapping", True, 1, "hosts"), "moonlan.mapping.hosts")
        self.assertEqual(resolve("moonlan.mapping.build", False, 2, None), "moonlan")


if __name__ == "__main__":
    unittest.main()
