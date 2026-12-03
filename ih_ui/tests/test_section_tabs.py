"""Shared section tab bar (Tasks, Work, Runner, Jobs, Usage): same files on all five pages, links only, no innerHTML.
Run: python3 -m unittest discover -s ih_ui/tests"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PAGES = {"ih_tasks": "tasks", "ih_work": "work", "ih_work_runner": "runner", "ih_jobs": "jobs", "ih_usage_trace": "usage"}
SERVERS = {"ih_tasks": "app/main.py", "ih_work": "app/ui_server.py", "ih_work_runner": "app/ui_server.py",
           "ih_jobs": "app/ui_server.py", "ih_usage_trace": "app/main.py"}


class SectionTabs(unittest.TestCase):
    def test_component_rules(self):
        js = (ROOT / "ih_ui" / "section-tabs.js").read_text()
        self.assertNotIn("innerHTML", js)
        self.assertIn("customElements.define('ih-section-tabs'", js)
        for slug in PAGES:
            self.assertIn("'%s'" % slug, js)

    def test_pages_have_bar_and_current_tab(self):
        for d, cur in PAGES.items():
            ui = ROOT / d / "app" / "ui"
            page = (ui / "index.html").read_text()
            self.assertIn('<ih-section-tabs data-current="%s">' % cur, page, d)
            self.assertIn("ih-section-tabs.js", page, d)
            self.assertIn("ih-section-tabs.css", page, d)
            self.assertEqual((ui / "ih-section-tabs.js").read_text(), (ROOT / "ih_ui" / "section-tabs.js").read_text(), d)
            self.assertEqual((ui / "ih-section-tabs.css").read_text(), (ROOT / "ih_ui" / "section-tabs.css").read_text(), d)
            server = (ROOT / d / SERVERS[d]).read_text()
            self.assertRegex(server, r"/ih-section-tabs\.js['\"]", d)
            self.assertRegex(server, r"/ih-section-tabs\.css['\"]", d)

    def test_panel_titles_are_unique(self):
        titles = [re.search(r'panel_title:\s*"([^"]+)"', (ROOT / d / "config.yaml").read_text()).group(1) for d in PAGES]
        self.assertEqual(len(titles), len(set(titles)), titles)


if __name__ == "__main__":
    unittest.main()
