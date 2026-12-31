"""The read-only key (read_token) opens GET /recipes and GET /recipes/<slug>, nothing else. Real Store, real bearer handler."""
import json
import pathlib
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'app'))
import cooking
import main

FULL, READ = 'full-fixture-token', 'read-fixture-token'
REFUSED = [('GET', p) for p in ('/', '/status', '/capabilities', '/plan', '/clashes', '/staples', '/publication', '/recipe-snapshot',
                                '/cook', '/cook/menu', '/cook/display', '/recipes/sample/x', '/recipes/..', '/recipesx', '/nothing')]
REFUSED += [('POST', p) for p in ('/recipes', '/recipes/sample', '/shop', '/shop/merge', '/staples/rename', '/publish', '/import',
                                  '/cook', '/cook/stop', '/cook/menu-start', '/cook/display-action', '/cook/display-actions',
                                  '/cook/done', '/cook/ack', '/cook/tick', '/cook/delay', '/oven/start', '/oven/set', '/oven/stop')]
REFUSED += [('PUT', p) for p in ('/recipes', '/recipes/sample', '/plan')]


class ReadToken(unittest.TestCase):
    def serve(self, **options):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = pathlib.Path(temp.name)
        (root / 'seed').mkdir()
        options_file = root / 'options.json'
        options_file.write_text(json.dumps(options))
        st = cooking.Store(str(root / 'data'), str(root / 'seed'), cooking.load_options(str(options_file)))
        recipes = pathlib.Path(st.rdir)
        recipes.mkdir(parents=True, exist_ok=True)
        (recipes / 'sample.json').write_text(json.dumps({'title': 'Sample', 'steps': [{'before': 0, 'text': 'Serve'}]}))
        server = ThreadingHTTPServer(('127.0.0.1', 0), main.make_handler(st))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        def close():
            server.shutdown()
            server.server_close()
            thread.join()
        self.addCleanup(close)
        self.st, self.url = st, 'http://127.0.0.1:%d' % server.server_port

    def code(self, method, path, header):
        request = urllib.request.Request(self.url + path, method=method, data=None if method == 'GET' else b'{}',
                                         headers={} if header is None else {'Authorization': header})
        try:
            response = urllib.request.urlopen(request, timeout=3)
        except urllib.error.HTTPError as e:
            response = e
        with response:
            return response.status

    def test_reads_recipes_only(self):
        self.serve(api_token=FULL, read_token=READ)
        for path in ('/recipes', '/recipes/', '/recipes/sample'):
            self.assertEqual(self.code('GET', path, 'Bearer ' + READ), 200, path)
        self.assertEqual(self.code('GET', '/recipes/none', 'Bearer ' + READ), 404)
        for method, path in REFUSED:
            self.assertEqual(self.code(method, path, 'Bearer ' + READ), 403, (method, path))
        self.assertEqual(self.st.calls, 0)          # no Home Assistant call was made for a refused request
        self.assertIsNone(self.st.engine)           # and the cook engine was never started

    def test_full_token_unchanged(self):
        self.serve(api_token=FULL, read_token=READ)
        for path in ('/recipes', '/recipes/sample', '/plan', '/staples', '/status'):
            self.assertEqual(self.code('GET', path, 'Bearer ' + FULL), 200, path)

    def test_empty_read_token_never_authenticates(self):
        for options in ({'api_token': FULL}, {'api_token': FULL, 'read_token': ''}, {'api_token': FULL, 'read_token': '   '}, {}):
            self.serve(**options)
            for header in (None, '', 'Bearer', 'Bearer ', 'Bearer    ', 'Bearer None'):
                self.assertEqual(self.code('GET', '/recipes', header), 401, (options, header))

    def test_wrong_keys_and_no_api_token(self):
        self.serve(read_token=READ)
        self.assertEqual(self.code('GET', '/recipes', 'Bearer ' + READ), 200)
        self.assertEqual(self.code('GET', '/status', 'Bearer ' + READ), 403)
        for header in (None, 'Bearer ', READ, 'Bearer ' + READ + 'x', 'Bearer n\u00f6'):
            self.assertEqual(self.code('GET', '/recipes', header), 401, header)

    def test_read_token_is_treated_as_a_secret(self):
        self.serve(api_token=FULL, read_token=READ)
        self.assertIn(READ, self.st.secrets)


if __name__ == '__main__':
    unittest.main()
