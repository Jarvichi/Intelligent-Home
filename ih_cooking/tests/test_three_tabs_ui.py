"""Static checks for the Plan / Recipes / Shopping tabs (task 632)."""
import pathlib
import re
import unittest

UI = pathlib.Path(__file__).resolve().parents[1] / 'app' / 'ui'


class ThreeTabsUi(unittest.TestCase):
    def setUp(self):
        self.html = (UI / 'index.html').read_text()
        self.js = {n: (UI / n).read_text() for n in ('meal-plan.js', 'shopping.js')}

    def ids(self):
        return set(re.findall(r'\bid="([^"]+)"', self.html))

    def test_three_tabs(self):
        for tab in ('tab-plan', 'tab-recipes', 'tab-shop'):
            self.assertIn(tab, self.ids())
        self.assertNotIn('Meal planner</button>', self.html)

    def test_every_id_used_by_scripts_exists(self):
        ids = self.ids()
        for name, src in self.js.items():
            for ref in re.findall(r"\$\('#([A-Za-z0-9_-]+)'\)", src):
                self.assertIn(ref, ids, f'{name} uses #{ref}')

    def test_shopping_lives_in_its_own_panel(self):
        shop = self.html.split('id="shop-panel"')[1].split('</section>')[0]
        for ref in ('staples-box', 'shop-preview', 'shop-apply', 'shop-list'):
            self.assertIn(ref, shop)
        plan = self.html.split('id="plan-panel"')[1].split('</section>')[0]
        self.assertNotIn('shop-preview', plan)
        self.assertIn('plan-next', plan)

    def test_no_dropdowns_in_plan_and_writes_stay_gated(self):
        self.assertNotIn('createElement(\'select\')', self.js['meal-plan.js'])
        self.assertIn('editable=view.editable===true', self.js['meal-plan.js'])
        self.assertIn('b.disabled=!editable', self.js['meal-plan.js'])

    def test_quick_buttons(self):
        for label in ('Leftovers', 'Takeaway', 'Eating out', 'Freestyle', 'Clear day'):
            self.assertIn(label, self.js['meal-plan.js'] + self.html)


if __name__ == '__main__':
    unittest.main()
