"""The template editor: file rules, backups, and the ingress routes (preview never writes, a failing test picture blocks a save)."""
import http.client
import importlib.util
import json
import pathlib
import sys
import tempfile
import threading
import unittest
from http.server import HTTPServer

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'app'))
import kindle_html
import main
import template_editor

HAVE_JINJA = importlib.util.find_spec('jinja2') is not None
needs_jinja = unittest.skipUnless(HAVE_JINJA, 'jinja2 is installed in the add-on image, not on every test machine')
PNG = b'\x89PNG\r\n\x1a\n' + b'0' * 5000


class EditorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        root = pathlib.Path(self.tmp.name)
        self.builtin = root / 'builtin'; self.builtin.mkdir()
        (self.builtin / 'main.html').write_text('<p>built-in main</p>'); (self.builtin / 'kindle.css').write_text('body{}'); (self.builtin / 'notes.txt').write_text('x')
        self.mine = root / 'mine'
        self.reloads = []
        self.editor = template_editor.Editor(self.mine, self.builtin, lambda: self.reloads.append(1))

    def test_lists_only_template_files_and_shows_the_source(self):
        files = {f['name']: f for f in self.editor.listing()}
        self.assertEqual(sorted(files), ['kindle.css', 'main.html'])
        self.assertFalse(files['main.html']['custom']); self.assertEqual(files['main.html']['screen'], 'main')
        self.assertEqual(self.editor.read('main.html')['text'], '<p>built-in main</p>')

    def test_rejects_names_that_are_not_templates(self):
        for name in ('../x', 'main.html/../../x', '/etc/passwd', 'notes.txt', 'new.html', '', None, 5, 'default/main.html'):
            with self.assertRaises(template_editor.EditorError, msg=repr(name)):
                self.editor.read(name)
            with self.assertRaises(template_editor.EditorError, msg=repr(name)):
                self.editor.save(name, '<p>x</p>')

    def test_rejects_bad_text(self):
        for text in (None, 5, '', '   ', 'a\x00b', 'x' * (template_editor.MAX_BYTES + 1)):
            with self.assertRaises(template_editor.EditorError, msg=repr(text)[:20]):
                self.editor.save('main.html', text)
        self.assertFalse((self.mine / 'main.html').exists())

    def test_failed_test_picture_saves_nothing(self):
        with self.assertRaises(template_editor.EditorError) as ctx:
            self.editor.save('main.html', '<p>new</p>', lambda n, t: 'TemplateSyntaxError: oops')
        self.assertIn('Not saved', str(ctx.exception)); self.assertIn('oops', str(ctx.exception))
        self.assertFalse((self.mine / 'main.html').exists()); self.assertEqual(self.reloads, [])

    def test_save_keeps_the_previous_copy_and_reloads(self):
        tested = []
        self.editor.save('main.html', '<p>one</p>', lambda n, t: tested.append((n, t)))
        self.assertEqual(tested, [('main.html', '<p>one</p>')])
        self.assertFalse((self.mine / 'backup' / 'main.html').exists())   # the first save has no earlier copy: the built-in file is the way back
        self.editor.save('main.html', '<p>two</p>')
        self.assertEqual((self.mine / 'main.html').read_text(), '<p>two</p>')
        self.assertEqual((self.mine / 'backup' / 'main.html').read_text(), '<p>one</p>')
        self.assertTrue(self.editor.read('main.html')['custom']); self.assertEqual(len(self.reloads), 2)
        self.assertEqual([p.name for p in self.mine.iterdir() if p.name.endswith('.tmp')], [])

    def test_reset_uses_the_built_in_file_and_restore_brings_the_copy_back(self):
        self.editor.save('main.html', '<p>mine</p>')
        out = self.editor.reset('main.html')
        self.assertFalse(out['custom']); self.assertEqual(out['text'], '<p>built-in main</p>'); self.assertTrue(out['backup'])
        out = self.editor.restore('main.html')
        self.assertTrue(out['custom']); self.assertEqual(out['text'], '<p>mine</p>'); self.assertFalse(out['backup'])

    def test_restore_swaps_copy_and_backup(self):
        self.editor.save('main.html', '<p>one</p>'); self.editor.save('main.html', '<p>two</p>')
        self.assertEqual(self.editor.restore('main.html')['text'], '<p>one</p>')
        self.assertEqual(self.editor.restore('main.html')['text'], '<p>two</p>')

    def test_restore_without_backup_is_refused(self):
        with self.assertRaises(template_editor.EditorError):
            self.editor.restore('main.html')

    def test_reset_of_a_built_in_file_changes_nothing(self):
        self.assertFalse(self.editor.reset('main.html')['custom']); self.assertFalse((self.mine / 'backup' / 'main.html').exists())


class DraftTests(unittest.TestCase):
    def test_draft_is_visible_only_inside_the_with_block_and_to_this_thread(self):
        seen = []
        with kindle_html.draft({'main.html': 'x'}):
            self.assertEqual(kindle_html._local.drafts, {'main.html': 'x'})
            t = threading.Thread(target=lambda: seen.append(getattr(kindle_html._local, 'drafts', None))); t.start(); t.join()
        self.assertEqual(seen, [None]); self.assertFalse(kindle_html._local.drafts)

    def test_draft_is_cleared_after_an_error(self):
        with self.assertRaises(RuntimeError):
            with kindle_html.draft({'a': 'b'}):
                raise RuntimeError()
        self.assertFalse(kindle_html._local.drafts)

    @needs_jinja
    def test_draft_text_is_rendered_and_a_syntax_error_is_raised(self):
        import jinja2
        with kindle_html.draft({'menu.html': 'DRAFT {{ rows|length }}'}):
            self.assertEqual(kindle_html.render('menu.html', rows=[1, 2], css=''), 'DRAFT 2')
        with kindle_html.draft({'menu.html': '{% if %}'}):
            with self.assertRaises(jinja2.TemplateSyntaxError):
                kindle_html.render('menu.html', rows=[])
        self.assertNotIn('DRAFT', kindle_html.render('menu.html', rows=[]))   # nothing stayed behind

    @needs_jinja
    def test_a_copy_added_later_is_used_after_reload(self):
        with tempfile.TemporaryDirectory() as folder:
            kindle_html.configure(pathlib.Path(folder))
            self.addCleanup(kindle_html.configure, None)
            self.assertNotIn('MINE', kindle_html.render('menu.html', rows=[]))
            (pathlib.Path(folder) / 'menu.html').write_text('MINE')
            kindle_html.reload()
            self.assertEqual(kindle_html.render('menu.html', rows=[]), 'MINE')


class FakeHtml:
    last_error = ''
    def __init__(self): self.sources = []; self.fail = None
    def shoot(self, source, size=None):
        self.sources.append(source)
        if self.fail: self.last_error = self.fail; return None
        return PNG


class RouteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        root = pathlib.Path(self.tmp.name)
        builtin = root / 'builtin'; builtin.mkdir()
        for n in ('main.html', 'menu.html', 'dinner.html', 'base.html', 'kindle.css'): (builtin / n).write_text('built-in ' + n)
        self.mine = root / 'mine'
        self.html = FakeHtml()
        self.editor = template_editor.Editor(self.mine, builtin)
        self.saved_menu = main.screens_html.menu
        self.menu_calls = []
        def fake_menu(*a):
            self.menu_calls.append(dict(getattr(kindle_html._local, 'drafts', None) or {}))
            if self.menu_calls[-1].get('menu.html') == 'BROKEN': raise ValueError('bad template')
            return '<html>menu</html>'
        main.screens_html.menu = fake_menu
        self.addCleanup(setattr, main.screens_html, 'menu', self.saved_menu)
        server = HTTPServer(('127.0.0.1', 0), main.make_handler(None, True, '127.0.0.1', html=self.html, editor=self.editor, snapshot=lambda: {}))
        threading.Thread(target=server.serve_forever, daemon=True).start(); self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
        self.port = server.server_port

    def call(self, method, path, body=None):
        c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=5); self.addCleanup(c.close)
        c.request(method, path, json.dumps(body) if body is not None else None, {'Content-Type': 'application/json'} if body is not None else {})
        r = c.getresponse(); raw = r.read()
        return r.status, (json.loads(raw) if r.getheader('Content-Type') == 'application/json' else raw)

    def test_list_and_read(self):
        status, out = self.call('GET', '/api/templates')
        self.assertEqual(status, 200); self.assertIn('main.html', [f['name'] for f in out['files']]); self.assertIn('menu', out['screens'])
        self.assertEqual(self.call('GET', '/api/templates/file?name=main.html')[1]['text'], 'built-in main.html')
        self.assertEqual(self.call('GET', '/api/templates/file?name=../x')[0], 400)

    def test_preview_draws_the_draft_and_writes_nothing(self):
        status, out = self.call('POST', '/api/templates/preview', {'name': 'menu.html', 'text': '<p>draft</p>', 'screen': 'menu'})
        self.assertEqual((status, out), (200, PNG)); self.assertEqual(self.menu_calls[-1], {'menu.html': '<p>draft</p>'})
        self.assertFalse(self.mine.exists() and any(self.mine.iterdir()))
        self.assertFalse(getattr(kindle_html._local, 'drafts', None))

    def test_broken_template_gives_an_error_not_a_picture(self):
        status, out = self.call('POST', '/api/templates/preview', {'name': 'menu.html', 'text': 'BROKEN', 'screen': 'menu'})
        self.assertEqual(status, 422); self.assertIn('bad template', out['error'])

    def test_save_is_refused_when_the_test_picture_fails(self):
        status, out = self.call('POST', '/api/templates/save', {'name': 'menu.html', 'text': 'BROKEN'})
        self.assertEqual(status, 400); self.assertIn('Not saved', out['error']); self.assertFalse((self.mine / 'menu.html').exists())
        self.html.fail = 'TimeoutExpired: chromium'
        status, out = self.call('POST', '/api/templates/save', {'name': 'menu.html', 'text': '<p>ok</p>'})
        self.assertEqual(status, 400); self.assertIn('chromium', out['error']); self.assertFalse((self.mine / 'menu.html').exists())

    def test_save_reset_restore_round_trip(self):
        status, out = self.call('POST', '/api/templates/save', {'name': 'menu.html', 'text': '<p>ok</p>'})
        self.assertEqual(status, 200); self.assertTrue(out['custom']); self.assertEqual((self.mine / 'menu.html').read_text(), '<p>ok</p>')
        self.assertFalse(self.call('POST', '/api/templates/reset', {'name': 'menu.html'})[1]['custom'])
        self.assertEqual(self.call('POST', '/api/templates/restore', {'name': 'menu.html'})[1]['text'], '<p>ok</p>')

    def test_shared_files_are_tested_on_other_screens_too(self):
        # news and story are faked too: their real pages need jinja2, which may be missing where the tests run
        fakes = [(main.kindle_html, 'page')] + [(main.screens_html, n) for n in ('dinner', 'news_list', 'news_story')]
        for mod, name in fakes:
            self.addCleanup(setattr, mod, name, getattr(mod, name))
            setattr(mod, name, lambda *a, _n=name: '<html>%s</html>' % _n)
        self.assertEqual(self.call('POST', '/api/templates/save', {'name': 'kindle.css', 'text': 'body{}'})[0], 200)
        self.assertGreaterEqual(len(self.html.sources), 2)

    def test_bad_requests(self):
        self.assertEqual(self.call('POST', '/api/templates/save', {'name': '../../etc/passwd', 'text': 'x'})[0], 400)
        self.assertEqual(self.call('POST', '/api/templates/preview', {'name': 'menu.html', 'text': 'x', 'screen': 'nope'})[0], 422)
        self.assertEqual(self.call('POST', '/api/templates/save', {'name': 'menu.html', 'text': 'x' * 70000})[0], 400)
        self.assertEqual(self.call('POST', '/api/templates/bogus', {'name': 'menu.html'})[0], 404)

    def test_editor_is_unavailable_without_the_html_renderer(self):
        server = HTTPServer(('127.0.0.1', 0), main.make_handler(None, True, '127.0.0.1')); threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
        c = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=5); self.addCleanup(c.close); c.request('GET', '/api/templates')
        self.assertEqual(c.getresponse().status, 503)


if __name__ == '__main__':
    unittest.main()
