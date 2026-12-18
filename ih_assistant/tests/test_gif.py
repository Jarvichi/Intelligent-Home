import io, json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
from store import PersonaStore
from main import Assistant

GIF = b'GIF89a' + b'\x00' * 20


class FakeDiscord:
    def __init__(self): self.files = []; self.last_file_id = None
    def send_file(self, ch, path, name='x.gif'): self.files.append(path); self.last_file_id = 'm%d' % len(self.files); return True


class Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False


class GifTests(unittest.TestCase):
    def make(self, level=10, key='k', data='default', rolls=None):
        a = Assistant.__new__(Assistant)
        self.tmp = tempfile.TemporaryDirectory(); self.now = [100000.0]
        a.data_dir = self.tmp.name
        a.opts = {'giphy_api_key': key, 'gif_gap_minutes': 10}; a.log = lambda *x: None; a.clock = lambda: self.now[0]
        self.rolls = list(rolls or [])
        a.rng = lambda: self.rolls.pop(0) if self.rolls else 0.9   # default: no reuse, pick the last candidate
        a.cfg = {'pp': {'user_id': '1', 'levels': {'gif_level': level}}}
        a.stores = {'pp': PersonaStore(self.tmp.name, 'pp', a.clock)}
        a.discord = {'pp': FakeDiscord()}; a._channel = lambda k: 'ch'
        if data == 'default':
            data = [{'id': 'abc123', 'images': {'downsized': {'url': 'https://media.giphy.com/media/abc123/x.gif'}}}]
        self.urls = []
        def op(url, timeout=0):
            self.urls.append(url)
            return Resp(json.dumps({'data': data}).encode() if 'api.giphy.com' in url else GIF)
        a.gif_opener = op
        return a

    def test_new_gif_is_attached_cached_and_gap_applies(self):
        a = self.make()
        self.assertEqual(a.send_gif('pp', 'well done'), 'sent (new)')
        self.assertTrue(a.discord['pp'].files[0].endswith('abc123.gif'))
        self.assertTrue(os.path.exists(a.discord['pp'].files[0]))
        self.assertIn('rating=pg', self.urls[0])
        self.assertEqual(a.send_gif('pp', 'well done'), 'skipped: too soon')
        self.now[0] += 601
        self.rolls = [0.0, 0.0, 0.0]   # level roll passes; reuse roll 0.0 < 0.5 -> reuse
        n = len(self.urls)
        self.assertEqual(a.send_gif('pp', 'well done'), 'sent (reused)')
        self.assertEqual(len(self.urls), n)   # no extra GIPHY call

    def test_reuse_needs_a_fitting_picture(self):
        a = self.make()
        a.send_gif('pp', 'well done'); self.now[0] += 601
        self.rolls = [0.0, 0.0]
        a.opts['giphy_api_key'] = ''
        self.assertEqual(a.send_gif('pp', 'monday morning coffee'), 'no key')   # nothing fits, no key

    def test_asked_gif_ignores_level_roll_and_gap(self):
        a = self.make(level=0)
        self.assertEqual(a.send_gif('pp', 'celebrate', asked=True), 'sent (new)')
        self.assertEqual(a.send_gif('pp', 'celebrate more', asked=True), 'sent (new)')

    def test_gates_and_failures(self):
        self.assertEqual(self.make(level=0).send_gif('pp', 'celebrate'), 'skipped: level')
        self.assertEqual(self.make(key='').send_gif('pp', 'celebrate'), 'no key')
        self.assertEqual(self.make(data=[]).send_gif('pp', 'celebrate'), 'none found')
        self.assertEqual(self.make().send_gif('pp', ' a '), 'no words')
        bad = self.make(data=[{'id': 'x1y2z3', 'images': {'downsized': {'url': 'http://evil.example/x.gif'}}}])
        self.assertEqual(bad.send_gif('pp', 'celebrate'), 'none found')

    def test_giphy_down_falls_back_to_cache_and_errors_never_raise(self):
        a = self.make()
        a.send_gif('pp', 'celebrate party'); self.now[0] += 601
        a.gif_opener = lambda *x, **y: (_ for _ in ()).throw(OSError('down'))
        self.rolls = [0.0, 0.9]   # level passes, no reuse roll -> try GIPHY -> down -> cached one
        self.assertEqual(a.send_gif('pp', 'celebrate party'), 'sent (reused)')

    def test_bad_gif_is_never_reused_or_fetched_again(self):
        a = self.make()
        a.send_gif('pp', 'good night'); self.now[0] += 601
        self.assertEqual(a.gif_verdict_set('abc123', 'bad')[0], 200)
        self.assertFalse(os.path.exists(os.path.join(a.data_dir, 'gifs', 'abc123.gif')))
        self.rolls = [0.0, 0.0, 0.0]   # level passes, reuse roll would reuse
        self.assertEqual(a.send_gif('pp', 'good night'), 'none found')   # GIPHY only offers the banned id
        self.assertEqual(len(a.discord['pp'].files), 1)

    def test_bad_survives_trim_and_unknown_id_can_be_banned(self):
        a = self.make()
        self.assertEqual(a.gif_verdict_set('zzz999', 'bad')[0], 200)
        items = a.gif_cache() + [{'id': 'n%d' % i, 'file': 'n%d.gif' % i, 'tokens': ['x']} for i in range(400)]
        a.gif_cache_save(items)
        self.assertIn('zzz999', [i['id'] for i in a.gif_cache()])
        self.assertEqual(a.gif_verdict_set('nope', 'good')[0], 404)
        self.assertEqual(a.gif_verdict_set('bad id!', 'bad')[0], 400)
        self.assertEqual(a.gif_verdict_set('zzz999', 'clear')[0], 200)
        self.assertEqual(a.gif_ratings()[1]['bad'], [])

    def test_good_is_preferred(self):
        a = self.make()
        for gid in ('aaa111', 'bbb222'):
            os.makedirs(os.path.join(a.data_dir, 'gifs'), exist_ok=True)
            open(os.path.join(a.data_dir, 'gifs', gid + '.gif'), 'wb').write(GIF)
        a.gif_cache_save([{'id': 'aaa111', 'file': 'aaa111.gif', 'tokens': ['party']}, {'id': 'bbb222', 'file': 'bbb222.gif', 'tokens': ['party'], 'verdict': 'good'}])
        self.rolls = [0.0, 0.6, 0.9]   # level; 0.6 < 0.7 (would fail the plain 0.5); pick 0.9 -> last of [a, b, b]
        self.assertEqual(a.send_gif('pp', 'party'), 'sent (reused)')
        self.assertTrue(a.discord['pp'].files[0].endswith('bbb222.gif'))

    def test_reaction_rates_the_gif_and_reply_within_window(self):
        a = self.make()
        a.send_gif('pp', 'well done')
        self.assertEqual(a.stores['pp'].state()['gif_sent'][0]['msg_id'], 'm1')
        self.assertTrue(a.gif_rate_message('pp', 'm1', 'good'))
        self.assertFalse(a.gif_rate_message('pp', 'other', 'bad'))
        self.assertEqual(a.gif_ratings()[1]['good'][0]['id'], 'abc123')
        self.assertFalse(a.gif_rate_last('pp', 'lovely'))
        self.assertTrue(a.gif_rate_last('pp', 'Never again!'))
        self.assertEqual([i['id'] for i in a.gif_cache() if i.get('verdict') == 'bad'], ['abc123'])
        self.now[0] += 1801
        self.assertFalse(a.gif_rate_last('pp', 'use again'))   # too late

    def test_tick_reactions_thumbs_down_bans(self):
        a = self.make()
        a.send_gif('pp', 'well done')
        d = a.discord['pp']
        def call(method, path):
            if path.endswith('/messages/m1'):
                return {'reactions': [{'count': 1, 'me': False, 'emoji': {'name': '\U0001F44E', 'id': None}}]}
            return [{'id': '1'}]
        d.call = call
        a.react_every = lambda k: 0
        self.assertEqual(a.tick_reactions('pp'), 0)   # a rating, not a chat event
        self.assertEqual([i['id'] for i in a.gif_cache() if i.get('verdict') == 'bad'], ['abc123'])

    def test_cache_backup_made_once(self):
        a = self.make()
        a.send_gif('pp', 'well done')
        a.gif_verdict_set('abc123', 'good')
        self.assertTrue(os.path.exists(os.path.join(a.data_dir, 'gif_cache.json.bak')))


if __name__ == '__main__':
    unittest.main()
