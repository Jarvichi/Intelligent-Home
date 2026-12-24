"""github_issues plugin: fake GitHub server and fake Tasks API on localhost. Fictional values only."""
import datetime
import json
import os
import re
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import ihlib.state
import ui_server
from plugins import github_issues as G

TOKEN = 'ghp_fakeTOKENvalue1234567890'
TASKS_TOKEN = 'tasks-fake-token-abcdef'


class Fake:
    def __init__(self):
        self.issues, self.comments, self.labels, self.calls = {}, {}, set(), []
        self.fail_comment = False
        self.next_task = 600
        self.tasks = []

    def add(self, n, title='Bug', body='text', labels=(), state='open', pr=False, author='o'):
        i = {'number': n, 'title': title, 'body': body, 'state': state, 'html_url': 'https://example.test/issues/%d' % n,
             'labels': [{'name': x} for x in labels], 'user': {'login': author}}
        if pr:
            i['pull_request'] = {}
        self.issues[n] = i


def make_server(fake):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, obj, code=200):
            b = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header('Content-Length', str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def body(self):
            n = int(self.headers.get('Content-Length') or 0)
            return json.loads(self.rfile.read(n) or b'{}')

        def do_GET(self):
            fake.calls.append(('GET', self.path))
            p = self.path.split('?')[0]
            if p == '/repos/o/r/issues':
                return self.send([i for i in fake.issues.values() if i['state'] == 'open'])
            m = re.fullmatch(r'/repos/o/r/issues/(\d+)/comments', p)
            if m:
                return self.send([{'body': b} for b in fake.comments.get(int(m.group(1)), [])])
            m = re.fullmatch(r'/repos/o/r/labels/(.+)', p)
            if m:
                return self.send({}, 200 if m.group(1) in fake.labels else 404)
            self.send({}, 404)

        def do_POST(self):
            b = self.body()
            fake.calls.append(('POST', self.path, b))
            if self.path == '/tasks':
                assert self.headers['Authorization'] == 'Bearer ' + TASKS_TOKEN
                fake.next_task += 1
                fake.tasks.append(b)
                return self.send({'task': {'id': fake.next_task}})
            assert self.headers['Authorization'] == 'Bearer ' + TOKEN
            if self.path == '/repos/o/r/labels':
                fake.labels.add(b['name'])
                return self.send({}, 201)
            m = re.fullmatch(r'/repos/o/r/issues/(\d+)/comments', self.path)
            if m:
                if fake.fail_comment:
                    return self.send({}, 500)
                fake.comments.setdefault(int(m.group(1)), []).append(b['body'])
                return self.send({}, 201)
            m = re.fullmatch(r'/repos/o/r/issues/(\d+)/labels', self.path)
            if m:
                fake.issues[int(m.group(1))]['labels'] += [{'name': x} for x in b['labels']]
                return self.send({}, 200)
            self.send({}, 404)
    srv = ThreadingHTTPServer(('127.0.0.1', 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


class Ctx:
    def __init__(self, folder, url, dry, token=TOKEN, seed=None):
        self.settings = dict(G.DEFAULTS, repo='o/r', github_api=url, tasks_url=url, seed=seed if seed is not None else {})
        self.dry, self.logs = dry, []
        self.now = datetime.datetime(2026, 12, 8, 3, 0, 0)
        self.state = ihlib.state.Store(folder)
        self._o = {'github_token': token, 'tasks_token': TASKS_TOKEN}

        class H:
            opener = None
        self.http = H()

    def option(self, n):
        return self._o.get(n, '')

    def log(self, m):
        self.logs.append(m)


class T(unittest.TestCase):
    def setUp(self):
        self.fake = Fake()
        self.srv = make_server(self.fake)
        self.url = 'http://127.0.0.1:%d' % self.srv.server_address[1]
        self.folder = tempfile.mkdtemp()
        self.addCleanup(self.srv.shutdown)

    def run_it(self, dry=False, **kw):
        c = Ctx(self.folder, self.url, dry, **kw)
        ok = G.run(c)
        return ok, c

    def posts(self, prefix):
        return [c for c in self.fake.calls if c[0] == 'POST' and c[1].startswith(prefix)]

    def test_new_issue_becomes_task_then_comment_and_label(self):
        self.fake.add(7, 'Fix ih_games crash', 'details here')
        ok, c = self.run_it()
        self.assertTrue(ok)
        t = self.fake.tasks[0]
        self.assertEqual(t['title'], 'IH games: Fix ih_games crash (GH #7)')
        self.assertEqual(t['priority'], 'high')
        self.assertEqual(t['due'], '2026-12-15')
        self.assertIn('https://example.test/issues/7', t['description'])
        self.assertIn('details here', t['description'])
        self.assertEqual(self.fake.comments[7], ['Tracked as IH Task #601'])
        self.assertIn('ih-task', self.fake.labels)
        self.assertEqual(self.posts('/repos/o/r/labels').__len__(), 1)   # label created because it was missing
        self.assertEqual(G.read_links(self.folder), [{'issue': 7, 'task': 601, 'commented': True, 'labeled': True}])

    def test_title_without_addon_name(self):
        self.fake.add(8, 'Plain title')
        self.run_it()
        self.assertEqual(self.fake.tasks[0]['title'], 'IH: Plain title (GH #8)')

    def test_restart_makes_no_duplicates(self):
        self.fake.add(7)
        self.run_it()
        self.fake.issues[7]['labels'] = []   # even if GitHub shows no label
        self.fake.comments[7] = []           # and no comment
        self.run_it()
        self.assertEqual(len(self.fake.tasks), 1)

    def test_skips_labelled_commented_and_pull_requests(self):
        self.fake.add(1, labels=['ih-task'])
        self.fake.add(2)
        self.fake.comments[2] = ['IH Task #55 is here']
        self.fake.add(3, pr=True)
        self.fake.add(4, state='closed')
        ok, _ = self.run_it()
        self.assertTrue(ok)
        self.assertEqual(self.fake.tasks, [])
        self.assertEqual(self.posts('/repos'), [])

    def test_only_listed_authors_default_repo_owner(self):
        self.fake.add(5, author='someone')
        self.fake.add(6, author='O')            # case does not matter
        self.fake.add(439, author='someone')    # already has a row: still left alone
        ok, c = self.run_it(seed={'439': 500})
        self.assertTrue(ok)
        self.assertEqual([t['title'] for t in self.fake.tasks], ['IH: Bug (GH #6)'])
        self.assertEqual(sorted(self.fake.comments), [6])
        self.assertFalse([x for x in self.fake.calls if re.search(r'/issues/(5|439)/', x[1])])
        self.assertIn('skipped 2 issue(s) from authors not listed in allowed_authors', c.logs)
        self.assertNotIn('someone', ' '.join(c.logs))

    def test_allowed_authors_setting(self):
        for v in ('Helper, other', ['HELPER', 'other']):
            self.assertEqual(G.allowed_authors({'repo': 'o/r', 'allowed_authors': v}), {'helper', 'other'})
        self.assertEqual(G.allowed_authors({'repo': 'Own/r', 'allowed_authors': []}), {'own'})
        self.fake.add(5, author='helper')
        self.fake.add(6)
        c = Ctx(self.folder, self.url, False)
        c.settings['allowed_authors'] = 'Helper'
        self.assertTrue(G.run(c))
        self.assertEqual([t['title'] for t in self.fake.tasks], ['IH: Bug (GH #5)'])

    def test_dry_writes_nothing(self):
        self.fake.add(7)
        ok, c = self.run_it(dry=True, token='')
        self.assertTrue(ok)
        self.assertEqual([x for x in self.fake.calls if x[0] == 'POST'], [])
        self.assertEqual(G.read_links(self.folder), [])
        self.assertTrue(any('[DRY]' in m and '#7' in m for m in c.logs))

    def test_seed_gets_comment_and_label_on_first_live_run_only(self):
        self.fake.add(439)
        ok, _ = self.run_it(seed={'439': 500})
        self.assertTrue(ok)
        self.assertEqual(self.fake.tasks, [])
        self.assertEqual(self.fake.comments[439], ['Tracked as IH Task #500'])
        self.assertEqual(G.read_links(self.folder)[0], {'issue': 439, 'task': 500, 'commented': True, 'labeled': True})
        self.run_it(seed={'439': 500})
        self.assertEqual(len(self.fake.comments[439]), 1)

    def test_seed_in_dry_only_logs(self):
        self.fake.add(439)
        _, c = self.run_it(dry=True, seed={'439': 500})
        self.assertEqual([x for x in self.fake.calls if x[0] == 'POST'], [])
        self.assertTrue(any('#439' in m and 'would get' in m for m in c.logs))

    def test_closed_seeded_issue_untouched(self):
        self.fake.add(439, state='closed')
        self.run_it(seed={'439': 500})
        self.assertEqual([x for x in self.fake.calls if x[0] == 'POST'], [])

    def test_failed_comment_retried_without_new_task(self):
        self.fake.add(7)
        self.fake.fail_comment = True
        ok, _ = self.run_it()
        self.assertFalse(ok)
        self.assertEqual(len(self.fake.tasks), 1)
        self.assertEqual(G.read_links(self.folder)[0]['commented'], False)
        self.fake.fail_comment = False
        ok, _ = self.run_it()
        self.assertTrue(ok)
        self.assertEqual(len(self.fake.tasks), 1)
        self.assertEqual(self.fake.comments[7], ['Tracked as IH Task #601'])
        self.assertTrue(G.read_links(self.folder)[0]['labeled'])

    def test_live_without_token_skips(self):
        self.fake.add(7)
        ok, c = self.run_it(token='REPLACE_ME')
        self.assertFalse(ok)
        self.assertEqual(self.fake.calls, [])

    def test_token_never_in_log(self):
        self.fake.add(7)
        self.fake.fail_comment = True
        _, c = self.run_it()
        text = '\n'.join(c.logs)
        self.assertNotIn(TOKEN, text)
        self.assertNotIn(TASKS_TOKEN, text)

    def test_page_payload(self):
        self.fake.add(7)
        self.run_it()
        p = ui_server.github_payload(os.path.dirname(self.folder) if False else None)
        self.assertFalse(p['available'])   # default /data has nothing
        data = tempfile.mkdtemp()
        os.rename(self.folder, os.path.join(data, 'github_issues'))
        p = ui_server.github_payload(data)
        self.assertTrue(p['available'])
        self.assertEqual(p['rows'][0]['task'], 601)
        self.assertEqual(p['last']['created'], 1)


if __name__ == '__main__':
    unittest.main()
