"""Shared IH page components (elements.js / elements.css): node logic tests, syntax, house rules.
Run: python3 -m unittest discover -s ih_ui/tests"""
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
UI = ROOT / "ih_ui"
COMPONENTS = ["ih-chip", "ih-button", "ih-card", "ih-metric", "ih-page-heading", "ih-tools-menu", "ih-segmented",
              "ih-collapsible-row", "ih-filter-panel", "ih-table", "ih-dialog", "ih-empty", "ih-loading", "ih-error"]


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class Elements(unittest.TestCase):
    def test_logic(self):
        r = subprocess.run(["node", str(UI / "tests" / "test_elements.js")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_syntax(self):
        for f in ("elements.js", "components.js", "section-tabs.js"):
            r = subprocess.run(["node", "--check", str(UI / f)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, f + r.stderr)


class Rules(unittest.TestCase):
    def test_no_innerhtml_or_cdn(self):
        js = (UI / "elements.js").read_text()
        css = (UI / "elements.css").read_text()
        self.assertNotIn("innerHTML", js)
        self.assertNotRegex(js + css, r"https?://")
        self.assertIn("window.IHElements", js)

    def test_css_uses_tokens_only(self):
        css = (UI / "elements.css").read_text()
        self.assertNotRegex(css, r"#[0-9a-fA-F]{3,8}\b")   # no literal colours; tokens only

    def test_documented_and_in_demo(self):
        readme = (UI / "README.md").read_text()
        demo = (UI / "demo.html").read_text()
        js = (UI / "elements.js").read_text()
        for c in COMPONENTS:
            self.assertIn("define('%s'" % c, js, c)
            self.assertIn("### `%s`" % c, readme, c)
            self.assertIn("<" + c, demo, c)

    def test_components_js_does_not_shadow(self):
        defs = (UI / "components.js").read_text().split("const defs", 1)[1].split("};", 1)[0]
        for c in COMPONENTS:
            self.assertNotIn("'%s'" % c, defs, c)


if __name__ == "__main__":
    unittest.main()
