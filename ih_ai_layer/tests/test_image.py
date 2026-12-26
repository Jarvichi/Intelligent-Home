"""0.18.0: POST /image (picture generation). No network."""
import json, os, sys, tempfile, threading, unittest, urllib.error, urllib.request
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import ailayer
import main

JPG = b'\xff\xd8\xffpicture'


class Reply:
    def __init__(self, data):
        self.data = data

    def read(self, n=-1):
        return self.data

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class Base(unittest.TestCase):
    def make(self, key='', shadow=False, enabled=True, settings='', data=JPG, fail=None, **extra):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.sent, self.t, self.logs = [], [1000.0], []

        def opener(req, timeout=None):
            self.sent.append(req)
            if fail:
                raise urllib.error.HTTPError(req.full_url, fail, 'x', {}, None)
            return Reply(data)
        opts = dict({'api_token': 'adm', 'games_art_token': 'games', 'assistant_facts_token': 'facts', 'pollinations_key': key, 'shadow': shadow,
                     'providers': [{'name': 'pollinations', 'enabled': enabled, 'settings': settings}]}, **extra)
        path = os.path.join(tmp.name, 'options.json')
        json.dump(opts, open(path, 'w'))
        return ailayer.Layer(ailayer.load_options(path), data=tmp.name, log=self.logs.append, provider_opener=opener, clock=lambda: self.t[0])


class Image(Base):
    def test_free_url_without_a_key(self):
        layer = self.make()
        code, r = layer.image({'prompt': 'a red fox', 'width': 512, 'height': 256, 'seed': 7, 'caller': 'ih_assistant'})
        self.assertEqual((code, r['ok'], r['data'], r['content_type']), (200, True, JPG, 'image/jpeg'))
        url = self.sent[0].full_url
        self.assertTrue(url.startswith('https://image.pollinations.ai/prompt/a%20red%20fox?'), url)
        for part in ('width=512', 'height=256', 'seed=7', 'safe=true'):
            self.assertIn(part, url)
        self.assertIsNone(self.sent[0].get_header('Authorization'))
        row = layer.usage_lines()[-1]
        self.assertEqual((row['what'], row['ai'], row['ok'], row['by']), ('image', 'pollinations', True, 'ih_assistant'))
        self.assertNotIn('red fox', ' '.join(self.logs))

    def test_free_spacing(self):
        layer = self.make()
        layer.image({'prompt': 'one'})
        self.t[0] += 10
        r = layer.image({'prompt': 'two'})[1]
        self.assertEqual((r['ok'], r['error']), (False, 'busy'))
        self.assertGreater(r['retry_after'], 0)
        self.t[0] += 40
        self.assertTrue(layer.image({'prompt': 'three'})[1]['ok'])
        self.assertEqual(len(self.sent), 2)

    def test_keyed_url_uses_a_header(self):
        layer = self.make(key='secretkey')
        self.assertTrue(layer.image({'prompt': 'a fox'})[1]['ok'])
        self.assertTrue(layer.image({'prompt': 'a hen'})[1]['ok'])     # no free spacing with a key
        req = self.sent[0]
        self.assertTrue(req.full_url.startswith('https://gen.pollinations.ai/image/a%20fox?'))
        self.assertEqual(req.get_header('Authorization'), 'Bearer secretkey')
        self.assertNotIn('secretkey', req.full_url + ' '.join(self.logs))

    def test_shadow_sends_nothing(self):
        for kw in ({'shadow': True}, {'settings': '{"shadow": true}'}):
            r = self.make(**kw).image({'prompt': 'a fox'})[1]
            self.assertEqual((r['ok'], r['mode'], 'data' in r), (True, 'dry', False))
            self.assertEqual(self.sent, [])

    def test_guard_and_scrub(self):
        layer = self.make(guard_words=['zebedee'])
        self.assertEqual(layer.image({'prompt': 'a portrait of Zebedee'})[1]['error'], 'guard_name')
        self.assertEqual(layer.image({'prompt': 'sign for someone@example.org'})[1]['error'], 'guard_email')
        self.assertEqual(self.sent, [])
        layer.image({'prompt': 'poster 123456789'})
        self.assertNotIn('123456789', self.sent[0].full_url)

    def test_caps(self):
        layer = self.make(key='k', settings='{"daily_cap": 1}')
        self.assertTrue(layer.image({'prompt': 'a'})[1]['ok'])
        self.assertEqual(layer.image({'prompt': 'b'})[1]['error'], 'cap')
        paid = self.make(key='k', settings='{"free_tier": false}')
        self.assertEqual(paid.image({'prompt': 'a'})[1]['error'], 'spend_cap')
        self.assertEqual(self.sent, [])

    def test_disabled_stop_and_failures(self):
        self.assertEqual(self.make(enabled=False).image({'prompt': 'a'})[1]['error'], 'not_available')
        self.assertEqual(self.make(data=b'<html>').image({'prompt': 'a'})[1]['error'], 'not_an_image')
        self.assertEqual(self.make(fail=429).image({'prompt': 'a'})[1]['error'], 'busy')
        self.assertEqual(self.make(fail=500).image({'prompt': 'a'})[1]['error'], 'upstream_error')

    def test_bad_input(self):
        layer = self.make()
        for bad in ({}, {'prompt': ' '}, {'prompt': 'x' * 601}, {'prompt': 'a', 'width': 5000}, {'prompt': 'a', 'height': '512'}, {'prompt': 'a', 'seed': -1}):
            self.assertEqual(layer.image(bad)[0], 400, bad)
        self.assertEqual(self.sent, [])


class Http(Base):
    def test_route_auth_and_bytes(self):
        layer = self.make()
        srv = ThreadingHTTPServer(('127.0.0.1', 0), main.make_handler(layer))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close); self.addCleanup(srv.shutdown)

        def post(token):
            req = urllib.request.Request('http://127.0.0.1:%d/image' % srv.server_port, data=json.dumps({'prompt': 'a fox'}).encode(),
                                         headers={'Authorization': 'Bearer ' + token})
            try:
                with urllib.request.urlopen(req, timeout=5) as x:
                    return x.status, x.headers['Content-Type'], x.read()
            except urllib.error.HTTPError as e:
                return e.code, '', b''
        self.assertEqual(post('nope')[0], 401)
        self.assertEqual(post('games')[0], 403)
        self.assertEqual(post('facts')[0], 403)
        self.assertEqual(self.sent, [])
        self.assertEqual(post('adm'), (200, 'image/jpeg', JPG))


if __name__ == '__main__':
    unittest.main()
