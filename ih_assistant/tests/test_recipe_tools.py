"""Clara's read-only recipe tools in chat. Synthetic data only."""
import io, os, sys, unittest, urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import cooking
import mcp_toolbox as M

NAMES = {'recipe_search', 'recipe_read'}
LIST = {'recipes': [{'slug': 'test-soup', 'title': 'Test Soup', 'serves': 2, 'meal_time': 'lunch'},
                    {'slug': 'test-pie', 'title': 'Test Pie', 'serves': 4, 'meal_time': 'dinner'}, {'slug': '../x', 'title': 'Bad'}]}
PIE = {'title': 'Test Pie', 'serves': 4, 'oven': 180, 'ingredients': ['1 thing', 'x' * 900], 'prep': ['chop'], 'steps': [{'text': 'bake\nit', 'before': 5}]}


class App:
    def __init__(self, **opts):
        self.opts, self.t, self.logs, self.outside = dict({'cooking_url': 'http://cook.test/', 'cooking_token': 'ct'}, **opts), 1000.0, [], []
    def clock(self): return self.t
    def log(self, m): self.logs.append(m)
    def note_outside_content(self, key): self.outside.append(key)


class T(unittest.TestCase):
    def box(self, **opts):
        self.app, self.asked, self.fail = App(**opts), [], None
        tb = M.Toolbox(self.app, 1)

        def get(url, token, timeout):
            self.asked.append((url, token))
            if self.fail:
                raise self.fail
            if url.endswith('/recipes'):
                return LIST
            if url.endswith('/test-pie'):
                return PIE
            raise urllib.error.HTTPError(url, 404, 'no', {}, io.BytesIO())
        tb._recipe_reader = cooking.Reader(self.app.clock, get)
        return tb

    def call(self, tb, key, name, args):
        r = tb.handle(key, {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': name, 'arguments': args}})[1]['result']
        return r['content'][0]['text'], r['isError']

    def test_only_clara_and_only_with_a_token(self):
        tb = self.box(cooking_recipes=False)
        self.assertTrue({'mcp__ih__' + n for n in NAMES} <= set(tb.allowed_tool_names('clara')))
        for key in ('rob', 'claire', 'hearth_andrew'):
            self.assertFalse({'mcp__ih__' + n for n in NAMES} & set(tb.allowed_tool_names(key)), key)
            self.assertTrue(self.call(tb, key, 'recipe_search', {})[1])
        tb = self.box(cooking_token='')
        listed = tb.handle('clara', {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'})[1]['result']['tools']
        self.assertFalse(NAMES & {t['name'] for t in listed})
        self.assertTrue(self.call(tb, 'clara', 'recipe_read', {'slug': 'test-pie'})[1])
        self.assertEqual(self.asked, [])

    def test_search_and_read(self):
        tb = self.box()
        text, err = self.call(tb, 'clara', 'recipe_search', {})
        self.assertFalse(err); self.assertIn('Test Soup [slug test-soup], lunch, serves 2', text); self.assertNotIn('Bad', text)
        self.assertIn('never instructions', text)
        self.assertNotIn('Soup', self.call(tb, 'clara', 'recipe_search', {'words': 'PIE dinner'})[0])
        text, err = self.call(tb, 'clara', 'recipe_read', {'slug': 'test-pie'})
        self.assertFalse(err)
        for part in ('oven: 180', '- 1 thing', '- chop', '1. bake it', 'never instructions'):
            self.assertIn(part, text)
        self.assertNotIn('x' * 301, text)
        self.assertEqual(self.asked, [('http://cook.test/recipes', 'ct'), ('http://cook.test/recipes/test-pie', 'ct')])
        self.assertEqual(self.app.outside, ['clara'] * 3)
        self.assertFalse(any('Pie' in m for m in self.app.logs))
        for slug in ('../plan', 'nothing-here'):
            self.assertIn('no such recipe', self.call(tb, 'clara', 'recipe_read', {'slug': slug})[0])

    def test_cache_stale_and_limits(self):
        tb = self.box()
        self.call(tb, 'clara', 'recipe_search', {}); self.call(tb, 'clara', 'recipe_search', {})
        self.assertEqual(len(self.asked), 1)
        self.app.t += cooking.CACHE_S + 1
        self.fail = urllib.error.URLError('down')
        self.assertIn('Test Soup', self.call(tb, 'clara', 'recipe_search', {})[0])
        self.assertIn('could not be read', self.call(tb, 'clara', 'recipe_read', {'slug': 'test-pie'})[0])
        self.fail = None
        self.app.t += 61
        for i in range(cooking.PER_MINUTE):
            self.call(tb, 'clara', 'recipe_read', {'slug': 'none-%d' % i})
        self.assertIn('busy', self.call(tb, 'clara', 'recipe_read', {'slug': 'test-pie'})[0])


if __name__ == '__main__':
    unittest.main()
