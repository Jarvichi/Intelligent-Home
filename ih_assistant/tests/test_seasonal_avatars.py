import datetime, json, os, sys, tempfile, unittest, zoneinfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import seasonal_avatars as sa
from main import Assistant, load_options

UTC = datetime.timezone.utc
PNG = b'\x89PNG\r\n\x1a\nxx'
JPG = b'\xff\xd8\xffxx'


class Fake:
    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    def call(self, method, path, data=None):
        if self.fail:
            from discord_io import DiscordError
            raise DiscordError('http 500')
        self.calls.append((method, path, data))


class Parse(unittest.TestCase):
    def test_wanted(self):
        self.assertEqual(sa.wanted('', {}, 'Christmas'), '')
        self.assertEqual(sa.wanted('a.jpg', {'Christmas': 'x.jpg'}, 'Christmas'), 'x.jpg')
        self.assertEqual(sa.wanted('a.jpg', {'Christmas': 'x.jpg'}, ''), 'a.jpg')
        self.assertEqual(sa.wanted('none', {'Christmas': 'x.png'}, ''), 'none')

    def test_parse(self):
        self.assertEqual(sa.parse_normal('None'), 'none')
        self.assertEqual(sa.parse_normal('../a.png'), '')
        self.assertEqual(sa.parse_seasons(['Christmas=a.png', 'bad', 'X=../b.png']), {'Christmas': 'a.png'})


class Defaults(unittest.TestCase):
    def test_bundled_personas_need_no_options(self):
        cfg = {k: {'live': True} for k in ('clara', 'rob', 'claire', 'hearth', 'hearth_a', 'hearth_b', 'other')}
        sa.apply_defaults(cfg, set(cfg) - {'hearth'})   # 'hearth' itself has no bot
        self.assertEqual(sa.wanted(cfg['clara']['avatar_normal'], cfg['clara']['avatar_seasons'], ''), 'clara-portrait.jpg')
        self.assertEqual(cfg['rob']['avatar_normal'], 'none')
        self.assertEqual(cfg['claire']['avatar_seasons'], {'Christmas': 'claire-xmas.png'})
        self.assertEqual(cfg['hearth_a']['avatar_normal'], 'hearth.jpg')
        for k in ('hearth', 'hearth_b', 'other'):
            self.assertNotIn('avatar_normal', cfg[k])

    def test_options_win(self):
        cfg = {'clara': {'live': True, 'avatar_normal': 'mine.jpg'}, 'hearth_a': {'live': True},
               'hearth_b': {'live': True, 'avatar_seasons': {'Christmas': 'x.png'}}}
        sa.apply_defaults(cfg, set(cfg))
        self.assertEqual(cfg['clara'], {'live': True, 'avatar_normal': 'mine.jpg'})
        self.assertEqual(cfg['hearth_a'], {'live': True})

    def test_bundled_files_exist(self):
        d = os.path.join(os.path.dirname(__file__), '..', 'app', 'avatars')
        for pair in sa.DEFAULTS.values():
            for f in pair:
                self.assertTrue(f == sa.CLEAR or os.path.getsize(os.path.join(d, f)) <= 1024 * 1024, f)


class Tick(unittest.TestCase):
    def make(self, when, **extra):
        self.t = [when.timestamp()]
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.av = tempfile.mkdtemp(); os.environ['IHP_AVATARS'] = self.av
        self.addCleanup(os.environ.pop, 'IHP_AVATARS', None)
        open(os.path.join(self.av, 'n.jpg'), 'wb').write(JPG)
        open(os.path.join(self.av, 'x.png'), 'wb').write(PNG)
        path = os.path.join(tmp.name, 'options.json')
        pers = [{'key': 'aa', 'bot_token': 't', 'user_id': '1', 'live': True, 'avatar_normal': 'n.jpg', 'avatar_seasons': ['Christmas=x.png']},
                {'key': 'bb', 'bot_token': 't', 'user_id': '2', 'live': True, 'avatar_normal': 'none', 'avatar_seasons': ['Christmas=x.png']},
                {'key': 'cc', 'bot_token': 't', 'user_id': '3', 'live': True}]
        json.dump(dict({'mode': 'live', 'timezone': 'UTC', 'personas': pers, 'seasonal_avatar_auto_swap': True}, **extra), open(path, 'w'))
        opts, _ = load_options(path)
        a = Assistant(opts, tmp.name, lambda *x: None, clock=lambda: self.t[0], tz=zoneinfo.ZoneInfo('UTC'))
        a.discord = {k: Fake() for k in ('aa', 'bb', 'cc')}
        return a

    def test_before_during_after(self):
        a = self.make(datetime.datetime(2026, 12, 20, 12, tzinfo=UTC))
        for k in a.discord: a.tick_avatar(k)
        self.assertTrue(a.discord['aa'].calls[0][2]['avatar'].startswith('data:image/png;base64,'))
        self.assertEqual(len(a.discord['bb'].calls), 1)
        self.assertEqual(a.discord['cc'].calls, [])   # not managed
        self.t[0] = datetime.datetime(2026, 12, 25, 12, tzinfo=UTC).timestamp()   # repeat in season: nothing
        for k in a.discord: a.tick_avatar(k)
        self.assertEqual(len(a.discord['aa'].calls), 1)
        self.t[0] = datetime.datetime(2027, 1, 1, 23, tzinfo=UTC).timestamp()   # still Christmas
        a.tick_avatar('aa'); self.assertEqual(len(a.discord['aa'].calls), 1)
        self.t[0] = datetime.datetime(2027, 1, 2, 1, tzinfo=UTC).timestamp()   # swap
        for k in a.discord: a.tick_avatar(k)
        self.assertTrue(a.discord['aa'].calls[1][2]['avatar'].startswith('data:image/jpeg;base64,'))
        self.assertEqual(a.discord['bb'].calls[1][2], {'avatar': None})
        self.t[0] += 7200
        a.tick_avatar('aa'); self.assertEqual(len(a.discord['aa'].calls), 2)   # repeat does nothing

    def test_missed_days_catch_up(self):
        a = self.make(datetime.datetime(2026, 12, 20, 12, tzinfo=UTC))
        a.tick_avatar('aa')
        self.t[0] = datetime.datetime(2027, 1, 9, 12, tzinfo=UTC).timestamp()   # add-on was down on 2 Jan
        a.tick_avatar('aa')
        self.assertTrue(a.discord['aa'].calls[-1][2]['avatar'].startswith('data:image/jpeg'))

    def test_failure_retries_and_option_off(self):
        a = self.make(datetime.datetime(2026, 12, 20, 12, tzinfo=UTC))
        a.discord['aa'] = Fake(fail=True)
        a.tick_avatar('aa'); self.assertIsNone(a.stores['aa'].state().get('avatar_applied'))
        a.discord['aa'] = Fake(); self.t[0] += 3601
        a.tick_avatar('aa'); self.assertEqual(len(a.discord['aa'].calls), 1)
        off = self.make(datetime.datetime(2026, 12, 20, 12, tzinfo=UTC), seasonal_avatars=False)
        off.tick_avatar('aa'); self.assertEqual(off.discord['aa'].calls, [])


if __name__ == '__main__':
    unittest.main()
