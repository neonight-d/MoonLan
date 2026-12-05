"""The page's tests stand in for the map through one pair of helpers (v0.8.20).

A test that runs app.js in node puts its own network, nodesDs and
edgesDs in, with the few methods it cares about. A hand-made object
fell over the day app.js called a method it did not have — v0.8.19's
refreshCanvasFonts calls setOptions after the test's own end, and the
export test failed whenever that call won the race. __visNetwork(given)
and __visDataSet(given) of web_source.PAGE_PRELUDE keep what the test
gives and answer anything else with the stub the rest of vis is.

This test reads the JavaScript the tests hand to node — the string
literals of tests/*.py, not their Python: test_stp_verdict and
test_language have Python dicts named network — and finds no
assignment of network, nodesDs or edgesDs that does not go through a
helper.

Run with:  python -m unittest discover -s tests
"""

import ast
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from web_source import NODE, PAGE_PRELUDE, page_script  # noqa: E402

TESTS = Path(__file__).resolve().parent
ASSIGNED = re.compile(r"(?<![\w.$])(network|nodesDs|edgesDs)\s*=(?!=)\s*([^\n;]*)")
ALLOWED = re.compile(r"^(__visNetwork\(|__visDataSet\(|null\b|undefined\b)")


def js_strings(path):
    """The string literals of a test file, with their line numbers"""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield node.lineno, node.value


def stray(path):
    found = []
    for line, text in js_strings(path):
        for match in ASSIGNED.finditer(text):
            if not ALLOWED.match(match.group(2).strip()):
                found.append(f"{path.name}:{line}: {match.group(0).strip()[:70]}")
    return found


class SourceTest(unittest.TestCase):
    def test_every_stand_in_goes_through_a_helper(self):
        found = [hit for path in sorted(TESTS.glob("*.py")) if path.name != Path(__file__).name
                 for hit in stray(path)]
        self.assertEqual(found, [])

    def test_the_helpers_are_used(self):
        users = [path.name for path in TESTS.glob("test_*.py")
                 if path.name != Path(__file__).name and "__visNetwork(" in path.read_text(encoding="utf-8")]
        self.assertGreaterEqual(len(users), 7)

    def test_python_dicts_are_not_taken_for_javascript(self):
        sample = TESTS / "_sample_stub.py"
        try:
            sample.write_text('network = {"10.0.0.10": 1}\nCODE = "network = { redraw() {} };"\n',
                              encoding="utf-8")
            self.assertEqual(stray(sample), ['_sample_stub.py:2: network = { redraw() {} }'])
        finally:
            sample.unlink()

    def test_in_the_prelude(self):
        self.assertIn("const __visNetwork = (given) =>", PAGE_PRELUDE)
        self.assertIn("const __visDataSet = (given) =>", PAGE_PRELUDE)


@unittest.skipUnless(NODE, "node is not installed")
class HelperTest(unittest.TestCase):
    def test_given_kept_anything_else_a_stub(self):
        code = r"""
let redraws = 0;
network = __visNetwork({ redraw: () => redraws++, scale: 2 });
nodesDs = __visDataSet({ get: () => [1, 2] });
network.redraw();
// methods nobody gave: any call, any chain, no throw
network.setOptions({ nodes: {} });
network.getScale();
network.body.data.nodes.update([]);
nodesDs.update([{ id: 1 }]);
network.later = 5;
__done({ redraws, scale: network.scale, got: nodesDs.get(), later: network.later,
         thenable: typeof network.then, given: Object.keys(network) });
"""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "page.js"
            path.write_text(page_script(code), encoding="utf-8")
            done = subprocess.run([NODE, str(path)], capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        out = json.loads(done.stdout.strip().splitlines()[-1])
        self.assertEqual(out, {"redraws": 1, "scale": 2, "got": [1, 2], "later": 5,
                               "thenable": "undefined", "given": ["redraw", "scale", "later"]})


if __name__ == "__main__":
    unittest.main()
