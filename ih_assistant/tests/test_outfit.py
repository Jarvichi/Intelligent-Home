"""Task 879: the screen's outfit layers, the daily outfit, the picture that follows it and the shopping trip. Placeholder shapes, faked renderer and Discord."""
import datetime, io, json, os, sys, tempfile, threading, unittest, urllib.error, urllib.request, zoneinfo
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
sys.path.insert(0, os.path.dirname(__file__))
import character as C
import mcp_toolbox as M
import outfit
from main import Assistant, load_options, make_handler
from test_character import PNG, bundle, dot, part

UTC = zoneinfo.ZoneInfo('UTC')


def ts(*a):
    return datetime.datetime(*a, tzinfo=datetime.timezone.utc).timestamp()


class Fake:
    def __init__(self):
        self.calls, self.files = [], []

    def call(self, method, path, data=None):
        self.calls.append((method, path, data))
        return [] if method == 'GET' else {}

    def open_dm(self, uid):
        return 'chan'

    def send_file(self, channel, path, filename, content_type, text):
        with open(path, 'rb') as f:
            self.files.append((filename, content_type, text, f.read()))
        return True


def wardrobe():
    b = bundle()
    b['slots']['torso'] = {'t-shirt': part('a01'), 'festive jumper': part('a02'), 'box': part('a03'), 'crate': part('a04', seasons=['winter'])}
    b['slots']['accessory'].update({'earrings': part('b01', anchor='head'), 'santa hat': part('b02', anchor='head'), 'beanie': part('b03', anchor='head'),
                                    'book': part('b04', anchor='body'), 'cape': {'layers': {'back': dot('b05')}, 'anchor': 'head'}})
    b['default'] = {'head': 'plain', 'face': 'neutral', 'hair': 'plain', 'neck': 'plain', 'torso': 'box', 'accessories': ['earrings']}
    return b


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.av = os.path.join(self.tmp.name, 'avatars'); os.mkdir(self.av)
        os.environ['IHP_AVATARS'] = self.av; self.addCleanup(os.environ.pop, 'IHP_AVATARS', None)
        open(os.path.join(self.av, 'clara-usual.png'), 'wb').write(PNG)
        self.t, self.drawn = [ts(2027, 1, 13, 12)], []          # a Wednesday
        self.app = self.make()
        self.app.character.import_bundle('clara', wardrobe())

    def make(self, **extra):
        path = os.path.join(self.tmp.name, 'options.json')
        pers = [{'key': k, 'bot_token': 't', 'user_id': str(i), 'live': True, 'avatar_normal': 'clara-usual.png'} for i, k in enumerate(('clara', 'rob'), 1)]
        with open(path, 'w') as f:
            json.dump(dict({'mode': 'live', 'timezone': 'UTC', 'api_token': 'api', 'screen_token': 'scr', 'personas': pers}, **extra), f)
        opts, _ = load_options(path)
        a = Assistant(opts, self.tmp.name, lambda *x: None, clock=lambda: self.t[0], tz=UTC, rng=lambda: 0.0)
        a.discord = {'clara': Fake()}

        def renderer(**kw):
            self.drawn.append(kw)
            return PNG
        a.character.renderer = renderer
        a.toolbox = M.Toolbox(a, 0)
        return a

    def at(self, *when):
        self.t[0] = ts(*when)

    def doc(self):
        return self.app.character.load('clara')

    def state(self):
        return self.app.stores['clara'].state()

    def events(self):
        return [e for e in self.app.stores['clara'].read_inbox(0, 100) if e.get('prompt_id') == 'shopping_trip']

    def call(self, name, args=None):
        r = self.app.toolbox.call('clara', name, args or {})
        return ' '.join(c.get('text', '') for c in r['content']), r['isError']


class Screen(Base):
    def test_layers_in_screen_coordinates_without_date_hats(self):
        self.app.character.wear('clara', {'accessories': ['earrings', 'santa hat']})
        info = self.app.screen_outfit.info()
        self.assertEqual((info['head'], info['back'], info['hat']), (True, False, False))
        self.drawn.clear()
        self.assertEqual(self.app.screen_outfit.png('head'), PNG)
        svg = self.drawn[0]['svg_string']
        self.assertIn('#b01', svg)
        self.assertNotIn('#b02', svg)          # the santa hat is the screen's, by date
        self.assertNotIn('#111', svg)          # no head
        self.assertEqual((self.drawn[0]['width'], 'viewBox="-0.869565 -22 521.739 521.739"' in svg), (300, True))
        self.assertIsNone(self.app.screen_outfit.png('back'))
        self.assertIsNone(self.app.screen_outfit.png('head.png/../x'))

    def test_version_follows_the_outfit(self):
        first = self.app.screen_outfit.info()['version']
        self.assertEqual(self.app.screen_outfit.info()['version'], first)
        self.app.character.wear('clara', {'torso': 'crate', 'accessories': ['beanie', 'cape']})
        info = self.app.screen_outfit.info()
        self.assertNotEqual(info['version'], first)
        self.assertEqual((info['hat'], info['back']), (True, True))

    def test_hair_and_a_chosen_mouth_are_sent(self):
        info = self.app.screen_outfit.info()
        self.assertEqual((info['hair'], info['hair_back'], info['mouth']), (True, True, False))   # the mouth of a face stays the screen's
        self.assertEqual(self.app.screen_outfit.png('hair'), PNG)
        self.assertIn('#772', self.drawn[-1]['svg_string'])
        self.assertIsNone(self.app.screen_outfit.png('mouth'))
        self.app.character.wear('clara', {'mouth': 'round'})
        chosen = self.app.screen_outfit.info()
        self.assertEqual(chosen['mouth'], True)
        self.assertNotEqual(chosen['version'], info['version'])
        self.assertEqual(self.app.screen_outfit.png('mouth'), PNG)
        self.assertIn('#552', self.drawn[-1]['svg_string'])

    def test_lip_colour_ignores_teeth(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest('no PIL')
        img = Image.new('RGBA', (20, 10), (0, 0, 0, 0))
        img.paste((142, 30, 90, 255), (0, 0, 10, 5))
        img.paste((255, 255, 255, 255), (0, 5, 20, 10))
        buf = io.BytesIO()
        img.save(buf, 'PNG')
        self.assertEqual(outfit.lip_colour(buf.getvalue()), '#8e1e5a')
        self.assertEqual(outfit.lip_colour(b'not a picture'), '')

    def test_no_art_no_outfit(self):
        a = self.make()
        a.character.save('clara', C.empty())
        self.assertIsNone(a.screen_outfit.info())

    def test_http_needs_the_screen_token(self):
        srv = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(self.app))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close); self.addCleanup(srv.shutdown)

        def get(path, token='scr', method='GET'):
            req = urllib.request.Request('http://127.0.0.1:%d%s' % (srv.server_port, path), method=method, headers={'Authorization': 'Bearer ' + token})
            try:
                with urllib.request.urlopen(req, timeout=5) as r:
                    return r.status, r.read()
            except urllib.error.HTTPError as e:
                return e.code, b''
        code, body = get('/screen/outfit')
        self.assertEqual((code, sorted(json.loads(body))), (200, ['back', 'hair', 'hair_back', 'hat', 'head', 'lips', 'look', 'mouth', 'sleeve', 'version']))
        self.assertEqual(get('/screen/outfit/body.png'), (200, PNG))
        self.assertEqual(get('/screen/outfit/back.png')[0], 404)
        self.assertEqual(get('/screen/outfit', 'no')[0], 401)
        self.assertEqual(get('/screen/outfit', 'api')[0], 401)
        for path in ('/persona/clara/inbox', '/status', '/screen/outfit/x.png'):        # the screen token opens nothing else
            self.assertEqual(get(path)[0], 401, path)
        self.assertNotEqual(get('/screen/outfit', method='POST')[0], 200)


class Daily(Base):
    def test_once_a_morning_another_outfit(self):
        self.at(2027, 1, 14, 5, 59)
        self.assertIsNone(self.app.outfit_daily('clara'))
        self.at(2027, 1, 14, 6, 0)
        got = self.app.outfit_daily('clara')
        self.assertNotEqual(got['torso'], 'box')
        self.assertNotIn(got['torso'], ('festive jumper', 't-shirt'))          # January
        self.assertNotIn('santa hat', got['accessories'])
        self.assertNotIn('book', got['accessories'])
        self.assertIsNone(self.app.outfit_daily('clara'))
        self.at(2027, 1, 15, 7)
        self.assertNotEqual(self.app.outfit_daily('clara')['torso'], got['torso'])

    def test_a_choice_made_today_stays_until_tomorrow(self):
        self.at(2027, 1, 14, 1)
        self.app.character.wear('clara', {'torso': 't-shirt'})
        self.at(2027, 1, 14, 9)
        self.assertIsNone(self.app.outfit_daily('clara'))
        self.assertEqual(C.current(self.doc())['torso'], 't-shirt')
        self.at(2027, 1, 15, 9)
        self.assertIsNotNone(self.app.outfit_daily('clara'))

    def test_seasons(self):
        day = datetime.date
        self.assertTrue(outfit.suits('festive jumper', {}, day(2027, 12, 26)))
        self.assertFalse(outfit.suits('festive jumper', {}, day(2027, 12, 27)))
        self.assertTrue(outfit.suits('witch hat', {}, day(2027, 10, 31)))
        self.assertFalse(outfit.suits('t-shirt', {}, day(2027, 1, 5)))
        self.assertTrue(outfit.suits('t-shirt', {'seasons': ['winter']}, day(2027, 1, 5)))
        self.assertTrue(outfit.suits('party dress', {}, day(2027, 1, 5)))
        self.assertTrue(outfit.is_hat('party hat'))
        self.assertFalse(outfit.is_hat('earrings'))

    def test_option_off(self):
        a = self.make(daily_outfit=False, shopping_trip=False)
        self.at(2027, 1, 16, 12)
        a.tick_outfit('clara')
        self.assertNotIn('outfit_day', a.stores['clara'].state())
        self.assertEqual(a.discord['clara'].calls, [])


class Picture(Base):
    def patches(self):
        return [d for m, p, d in self.app.discord['clara'].calls if m == 'PATCH' and p == '/users/@me']

    def follow(self):
        """See the look, let it stand, then look again."""
        self.t[0] += outfit.PICTURE_CHECK_S
        self.app.outfit_picture('clara')
        self.t[0] += outfit.PICTURE_SETTLE_S + 1
        return self.app.outfit_picture('clara')

    def usual(self):
        self.app.stores['clara'].update_state(lambda s: s.__setitem__('avatar_current', 'clara-usual.png'))
        self.follow()
        self.t[0] += 3600

    def test_several_edits_make_one_picture(self):
        self.usual()
        for torso in ('crate', 't-shirt', 'crate'):
            self.app.character.wear('clara', {'torso': torso})
            self.assertIsNone(self.app.outfit_picture('clara'))
            self.t[0] += 40
        self.t[0] += outfit.PICTURE_SETTLE_S
        self.assertIsNotNone(self.app.outfit_picture('clara'))
        self.assertEqual(len(self.patches()), 2)

    def test_a_change_replaces_a_chosen_picture_but_a_later_choice_stays(self):
        self.usual()
        open(os.path.join(self.av, 'holiday.png'), 'wb').write(PNG)
        self.app.identity('clara', {'avatar_file': 'holiday.png', 'picture_source': 'chat'})
        self.assertIsNone(self.follow())                              # the choice stays
        self.t[0] += 3600
        self.app.character.wear('clara', {'torso': 'crate'})
        self.assertIsNotNone(self.follow())
        self.t[0] += 3600
        self.app.character.wear('clara', {'torso': 't-shirt'})
        self.app.identity('clara', {'avatar_file': 'holiday.png', 'picture_source': 'chat'})   # chosen after the change
        self.assertIsNone(self.follow())

    def test_the_daily_outfit_leaves_a_chosen_picture(self):
        self.usual()
        self.app.stores['clara'].update_state(lambda s: s.__setitem__('avatar_current', 'made-clara-1.png'))
        self.at(2027, 1, 14, 7)
        self.assertIsNotNone(self.app.outfit_daily('clara'))
        n = len(self.patches())
        self.assertIsNone(self.follow())
        self.assertEqual(len(self.patches()), n)

    def test_discord_limit_then_the_latest_look(self):
        self.usual()
        for torso in ('crate', 't-shirt'):
            self.app.character.wear('clara', {'torso': torso})
            self.assertIsNotNone(self.follow())
        self.app.character.wear('clara', {'torso': 'box', 'accessories': []})
        self.assertIsNone(self.follow())                              # two this hour already
        self.t[0] += 3600
        self.assertIsNotNone(self.app.outfit_picture('clara'))

    def test_the_screen_look_ignores_the_weather_coat(self):
        before = self.app.screen_outfit.info()['look']
        self.app.stores['clara'].update_state(lambda s: s.__setitem__('feelings', {'wear': {'rain': True, 'chilly': True}, 'at': self.t[0]}))
        self.assertEqual(self.app.screen_outfit.info()['look'], before)
        self.app.character.wear('clara', {'torso': 'crate'})
        self.assertNotEqual(self.app.screen_outfit.info()['look'], before)

    def test_the_weather_coat_changes_no_picture(self):
        self.usual()
        n = len(self.patches())
        self.app.stores['clara'].update_state(lambda s: s.__setitem__('feelings', {'wear': {'rain': True, 'chilly': True}, 'at': self.t[0]}))
        self.assertIsNone(self.follow())
        self.assertEqual(len(self.patches()), n)

    def test_follows_with_the_daily_outfit_off(self):
        self.app = self.make(daily_outfit=False)
        self.app.character.wear('clara', {'torso': 'crate'})
        self.app.tick_outfit('clara')
        self.t[0] += outfit.PICTURE_SETTLE_S + 1
        self.app.tick_outfit('clara')
        self.assertEqual(len(self.patches()), 1)

    def test_follows_the_outfit_over_the_usual_picture(self):
        self.app.stores['clara'].update_state(lambda s: s.__setitem__('avatar_current', 'clara-usual.png'))
        name = self.follow()
        self.assertTrue(name.startswith('character-clara-'))
        self.assertEqual(len(self.patches()), 1)
        self.assertEqual(self.state()['avatar_current'], name)
        self.at(2027, 1, 13, 13)
        self.assertIsNone(self.app.outfit_picture('clara'))          # same outfit
        self.app.character.wear('clara', {'torso': 'crate'})
        self.at(2027, 1, 13, 14)
        self.assertIsNotNone(self.follow())

    def test_a_picture_somebody_chose_is_left_alone(self):
        for chosen in ('made-clara-1.png', 'holiday.jpg', 'none'):
            self.app.stores['clara'].update_state(lambda s: s.update({'avatar_current': chosen, 'outfit_picture': ''}))
            self.t[0] += 3600
            self.assertIsNone(self.follow(), chosen)
        self.assertEqual(self.patches(), [])


class Shopping(Base):
    def setUp(self):
        super().setUp()
        self.app.world_look()
        self.app.stores['clara'].update_state(lambda s: s['world'].update(place='town', spot='clothes shop'))    # task 937: kept only there

    def draw(self, name, slot='torso', colour='c01'):
        more = {'anchor': 'body'} if slot == 'accessory' else {}
        text, err = self.call('character_new', dict({'slot': slot, 'name': name, 'layers': {'main': dot(colour)}, 'seasons': ['winter']}, **more))
        self.assertFalse(err, text)
        return self.call('character_keep', {'id': self.doc()['pending']['id'], 'keep': True})

    def test_weekly_at_the_weekend_once(self):
        self.app.shop_weekly('clara')
        self.assertEqual(self.events(), [])
        self.at(2027, 1, 16, 10)                                       # Saturday before 11
        self.app.shop_weekly('clara')
        self.assertEqual(self.events(), [])
        self.at(2027, 1, 16, 11)
        self.assertTrue(self.app.shop_weekly('clara'))
        self.assertIn('character_new', self.events()[0]['text'])
        self.at(2027, 1, 17, 12)
        self.assertFalse(self.app.shop_weekly('clara'))
        self.assertEqual(self.app.selfdone('clara', {'prompt_id': 'shopping_trip', 'action': 'other'})[0], 200)

    def test_waits_for_quiet_hours_and_usage(self):
        self.at(2027, 1, 16, 23)
        self.assertFalse(self.app.shop_weekly('clara'))
        self.at(2027, 1, 17, 12)
        self.app.usage_out = lambda: (True, None)
        self.assertFalse(self.app.shop_weekly('clara'))
        self.assertNotIn('shop_week', self.state())
        self.assertEqual(self.app.shop_now('clara')[0], 409)

    def test_two_things_kept_each_shown(self):
        self.assertIn('character_new', self.call('character_shop')[0])
        self.assertIn('sent the picture', self.draw('moon jumper')[0])
        self.draw('moon pin', 'accessory')
        text, err = self.draw('third', colour='c03')
        self.assertTrue(err)
        files = self.app.discord['clara'].files
        self.assertEqual([(f[0], f[1]) for f in files], [('new-outfit.png', 'image/png')] * 2)
        self.assertIn('moon jumper', files[0][2])
        self.assertIn('moon jumper', self.doc()['slots']['torso'])
        self.assertNotIn('third', self.doc()['slots']['torso'])
        self.assertEqual(self.doc()['slots']['torso']['moon jumper']['seasons'], ['winter'])

    def test_only_her_own_things_can_be_removed(self):
        self.draw('moon jumper')
        self.assertEqual(self.app.discord['clara'].files, [])          # no trip open: nothing is posted
        self.app.character.wear('clara', {'torso': 'moon jumper'})
        self.assertTrue(self.call('character_remove', {'slot': 'torso', 'name': 'box'})[1])
        self.assertFalse(self.call('character_remove', {'slot': 'torso', 'name': 'moon jumper'})[1])
        self.assertNotIn('moon jumper', self.doc()['slots']['torso'])
        self.assertEqual(C.current(self.doc())['torso'], 'box')

    def test_wardrobe_cap(self):
        C.WARDROBE_MAX, old = 9, C.WARDROBE_MAX
        self.addCleanup(setattr, C, 'WARDROBE_MAX', old)
        text, err = self.call('character_new', {'slot': 'torso', 'name': 'more', 'layers': {'main': dot('c04')}})
        self.assertTrue(err)
        self.assertIn('wardrobe is full', text)

    def test_owner_sends_her_now_once_a_day(self):
        self.assertEqual(self.app.shop_now('clara')[0], 200)
        self.assertEqual(len(self.events()), 1)
        self.assertEqual(self.app.shop_now('clara')[0], 429)
        self.assertEqual(self.app.shop_now('rob')[0], 404)


if __name__ == '__main__':
    unittest.main()
