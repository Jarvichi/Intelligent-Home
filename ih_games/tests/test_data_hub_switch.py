"""ih_games asks the ih_data hub first and falls back to its own fetch. Fake replies only."""
import datetime, io, json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import data_client
from providers import destiny, psn_trophy_titles, steam_library


class Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False


class Ctx:
    def __init__(self, reply, opts=None, hub_down=False):
        self.opts = dict({'data_url': 'http://hub.invalid:8870', 'data_token': 'tok-0123456789abcdef'}, **(opts or {}))
        self.data_dir, self.logs, self.reqs, self.reply, self.hub_down = tempfile.mkdtemp(), [], [], reply, hub_down
    def log(self, m): self.logs.append(m)
    def open(self, req, timeout=0):
        self.reqs.append(req)
        if 'hub.invalid' in req.full_url:
            if self.hub_down: raise OSError('down')
            return Resp(json.dumps(self.reply).encode())
        raise OSError('direct path used: ' + req.full_url.split('?')[0])


def ok(data, stale=False): return {'ok': True, 'data': data, 'stale': stale}


class T(unittest.TestCase):
    def test_client_off_without_token(self):
        c = Ctx(ok({}), {'data_token': ''})
        self.assertFalse(data_client.enabled(c))
        self.assertIsNone(data_client.get(c, 'steam', 'pa'))
        self.assertEqual(c.reqs, [])

    def test_client_sends_token_only_to_hub_and_survives_bad_replies(self):
        c = Ctx(ok({'a': 1}))
        self.assertEqual(data_client.get(c, 'steam', 'pa'), {'a': 1})
        self.assertEqual(c.reqs[0].headers['Authorization'], 'Bearer tok-0123456789abcdef')
        self.assertIsNone(data_client.get(Ctx({'ok': False}), 'steam', 'pa'))
        self.assertIsNone(data_client.get(Ctx(ok({}), {'data_url': 'file:///x'}), 'steam', 'pa'))
        d = Ctx(ok({}), hub_down=True)
        self.assertIsNone(data_client.get(d, 'steam', 'pa'))
        self.assertNotIn('tok-0123', ' '.join(d.logs))

    def test_steam_library_from_hub_without_key(self):
        rows = [{'game': 'Alpha', 'app_id': '10', 'time': None, 'playtime_min': 5}]
        c = Ctx(ok({'owned_games': rows}))
        steam_library.run(c, {'key': 'pa'})
        feed = json.load(open(os.path.join(c.data_dir, 'feeds', 'steam_library_pa.json')))
        self.assertEqual(feed['owned_games'], rows)
        self.assertTrue(any('via ih_data' in m for m in c.logs))
        self.assertEqual(len(c.reqs), 1)     # nothing went to Steam

    def test_steam_library_falls_back_to_direct_when_hub_down(self):
        c = Ctx(ok({}), {'steam_api_key': 'K'}, hub_down=True)
        steam_library.run(c, {'key': 'pa', 'steam_id': '7' * 17})
        self.assertTrue(any('owned-game lookup failed' in m for m in c.logs))     # it tried Steam itself
        self.assertFalse(os.path.exists(os.path.join(c.data_dir, 'feeds', 'steam_library_pa.json')))

    def test_steam_library_off_without_key_or_hub(self):
        c = Ctx(ok({}), {'data_token': ''})
        steam_library.run(c, {'key': 'pa'})
        self.assertEqual(c.reqs, [])

    def test_destiny_from_hub(self):
        chars = [{'class': 'Hunter', 'power': 1800, 'hours': 10, 'last': '2026-12-01T10:00:00Z'}]
        acts = [{'t': '2026-12-01T09:00:00Z', 'class': 'Hunter', 'mode': 4, 'name': 'Raid', 'kills': 1, 'deaths': 0, 'secs': 600}]
        c = Ctx(ok({'characters': chars, 'activities': acts}))
        destiny.run(c, {'key': 'pa', 'destiny_type': 3, 'destiny_id': '1'}, now=datetime.datetime(2026, 12, 2, tzinfo=datetime.timezone.utc))
        feed = json.load(open(os.path.join(c.data_dir, 'feeds', 'destiny_pa.json')))
        self.assertEqual(feed['current']['characters'], chars)
        self.assertEqual(len(c.reqs), 1)

    def test_destiny_hub_down_no_key_does_nothing_harmful(self):
        c = Ctx(ok({}), hub_down=True)
        with self.assertRaises(RuntimeError):     # the job runner logs and retries next round; nothing is written
            destiny.run(c, {'key': 'pa', 'destiny_type': 3, 'destiny_id': '1'})
        self.assertFalse(os.path.exists(os.path.join(c.data_dir, 'feeds', 'destiny_pa.json')))

    def test_psn_titles_from_hub(self):
        titles = [{'title': 'G', 'platform': 'PS5', 'progress': 1, 'earned': {}, 'defined': {}, 'last_updated': None}]
        c = Ctx(ok({'titles': titles}))
        psn_trophy_titles.run(c, {'key': 'pa', 'psn_online_id': 'PsnName'})
        feed = json.load(open(os.path.join(c.data_dir, 'feeds', 'psn_trophy_titles_pa.json')))
        self.assertEqual(feed['titles'], titles)

    def test_psn_hub_down_no_token_records_failure(self):
        c = Ctx(ok({}), hub_down=True)
        psn_trophy_titles.run(c, {'key': 'pa', 'psn_online_id': 'PsnName'})
        st = json.load(open(os.path.join(c.data_dir, 'state_psn_trophy_titles_pa.json')))
        self.assertFalse(st['ok'])


if __name__ == '__main__':
    unittest.main()
