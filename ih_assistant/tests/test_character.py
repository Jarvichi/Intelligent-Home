"""Task 861: the layered character. Placeholder shapes only, no real art. No network; the renderer is faked."""
import json, os, sys, tempfile, unittest, zoneinfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import avatar_art
import character as C
import mcp_prompt
import mcp_toolbox as M
from main import Assistant, load_options

PNG = b'\x89PNG\r\n\x1a\nxx'
TOOLS = {'character_look', 'character_wear', 'character_new', 'character_keep', 'character_picture'}


def dot(name):
    return '<circle cx="1" cy="1" r="1" fill="#%s"/>' % name


def part(colour, layer='main', **more):
    return dict({'layers': {layer: dot(colour)}}, **more)


def bundle():
    return {'slots': {
        'head': {'plain': part('111')},
        'eye_left': {'open': part('221'), 'happy': part('222')},
        'eye_right': {'open': part('331'), 'happy': part('332')},
        'brows': {'flat': part('441')},
        'mouth': {'closed': part('551', viseme='closed'), 'round': part('552', viseme='round')},
        'face': {'neutral': {'parts': {'eye_left': 'open', 'eye_right': 'open', 'mouth': 'closed', 'brows': 'flat'}},
                 'joy': {'parts': {'eye_left': 'happy', 'eye_right': 'happy', 'mouth': 'round'}, 'layers': {'extra': dot('661')}, 'pose': {'tilt': 90}}},
        'hair': {'plain': {'layers': {'back': dot('771'), 'front': dot('772')}}},
        'neck': {'plain': part('881')},
        'torso': {'box': part('991'), 'crate': part('992')},
        'accessory': {'hat': part('aa1', anchor='head'), 'mug': part('aa2', anchor='body')},
    }, 'default': {'head': 'plain', 'face': 'neutral', 'hair': 'plain', 'neck': 'plain', 'torso': 'box', 'accessories': ['hat']}}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.av = os.path.join(self.tmp.name, 'avatars')
        os.environ['IHP_AVATARS'] = self.av; self.addCleanup(os.environ.pop, 'IHP_AVATARS', None)
        self.drawn = []
        self.app = self.make(True)

    def make(self, live):
        path = os.path.join(self.tmp.name, 'options.json')
        pers = [{'key': k, 'bot_token': 't', 'user_id': str(i), 'live': live} for i, k in enumerate(('clara', 'rob'), 1)]
        with open(path, 'w') as f:
            json.dump({'mode': 'live', 'timezone': 'UTC', 'api_token': 'tk', 'personas': pers}, f)
        opts, _ = load_options(path)
        app = Assistant(opts, self.tmp.name, lambda *a: None, tz=zoneinfo.ZoneInfo('UTC'))

        def renderer(**kw):
            self.drawn.append(kw)
            return PNG
        app.character.renderer = renderer
        return app

    def call(self, name, args=None, key='clara', app=None):
        r = M.Toolbox(app or self.app, 8830).call(key, name, args or {})
        texts = [c['text'] for c in r['content'] if c['type'] == 'text']
        return texts[0], r['isError'], any(c['type'] == 'image' for c in r['content'])

    def doc(self):
        return self.app.character.load('clara')


class Sanitise(unittest.TestCase):
    def test_drawing_is_rebuilt_and_id_dropped(self):
        out = C.sanitise('<g id="x" transform="translate(3 4) scale(1.5)"><path d="M0 0 Q1-2 3 4Z" fill="none" stroke="#abcdef" stroke-width="3"/></g>')
        self.assertIn('<path ', out)
        self.assertNotIn('id=', out)
        self.assertEqual(C.sanitise(out), out)

    def test_anything_active_or_referring_is_refused(self):
        bad = ['<script>alert(1)</script>', '<image href="/data/options.json"/>', '<use href="#a"/>', '<a href="https://example.com"><path d="M0 0"/></a>',
               '<path d="M0 0" onload="x()"/>', '<path d="M0 0" style="fill:red"/>', '<path d="M0 0" fill="url(https://example.com/x)"/>',
               '<path d="M0 0" xmlns:x="http://www.w3.org/1999/xlink" x:href="file:///etc/passwd"/>', '<style>@import "x"</style>', '<foreignObject/>',
               '<text>hi</text>', '<!DOCTYPE x [<!ENTITY a "b">]><path d="M0 0"/>', '<?xml-stylesheet href="x"?><path d="M0 0"/>', '<svg/>',
               '<path d="M0 0"/></svg><script/><svg>', 'just words', '', '<g>words</g>', '<circle r="1e99"/>', '<g transform="url(x)"/>', '<g>' * 20 + '</g>' * 20,
               '<path d="%s"/>' % ('M0 0 ' * 5000), '<path xmlns="urn:other" d="M0 0"/>']
        for text in bad:
            with self.assertRaises(C.CharacterError, msg=text[:80]):
                C.sanitise(text)


class Model(Base):
    def setUp(self):
        super().setUp()
        self.assertEqual(self.app.character.import_bundle('clara', bundle()), 16)

    def svg(self, **changes):
        doc = self.doc()
        return C.compose(doc, C.merged(doc, C.current(doc), changes))

    def test_layers_stack_and_head_moves_over_still_body(self):
        s = self.svg(accessories=['hat', 'mug'])
        order = ['id="head-behind"', '#771', 'id="body"', '#881', '#991', '#aa2', 'id="head"', '#111', '#221', '#331', '#441', '#551', '#772', '#aa1']
        self.assertEqual(sorted(order, key=s.index), order)
        doc = self.doc()
        moved = C.compose(doc, C.current(doc), {'tilt': 5, 'lift': -3})
        self.assertEqual(moved.count('transform="translate(0 -3) rotate(5 260 300)"'), 2)
        self.assertIn('<g id="body">', moved)

    def test_wink_mouth_swap_and_face_reset(self):
        s = self.svg(eye_right='happy', mouth='round')
        self.assertTrue('#221' in s and '#332' in s and '#552' in s and '#331' not in s and '#551' not in s)
        doc = self.doc()
        joy = C.merged(doc, {'face': 'neutral', 'mouth': 'closed'}, {'face': 'joy'})
        self.assertNotIn('mouth', joy)
        self.assertIn('rotate(15 ', C.compose(doc, joy))          # pose clamped
        self.assertNotIn('mouth', C.merged(doc, {'face': 'joy', 'mouth': 'round'}, {'mouth': 'face'}))
        self.assertEqual(doc['slots']['mouth']['round']['viseme'], 'round')

    def test_import_is_all_or_nothing_and_keeps_other_parts(self):
        with self.assertRaises(C.CharacterError):
            self.app.character.import_bundle('clara', {'slots': {'torso': {'ok': part('123'), 'bad': {'layers': {'main': '<script/>'}}}}})
        self.assertNotIn('ok', self.doc()['slots']['torso'])
        self.app.character.import_bundle('clara', {'slots': {'torso': {'extra': part('123')}}})
        self.assertEqual(sorted(self.doc()['slots']['torso']), ['box', 'crate', 'extra'])
        with self.assertRaises(C.CharacterError):
            self.app.character.import_bundle('rob', bundle())


class Tools(Base):
    def setUp(self):
        super().setUp()
        self.app.opts['clara_world'] = False      # task 937: with the game on, new clothes are kept only in its clothes shop (test_routine)
        self.app.character.import_bundle('clara', bundle())

    def test_only_clara_has_the_tools(self):
        for key in ('clara', 'rob', 'claire', 'hearth_clara', 'hearth_rob'):
            names = {t['name'] for t in M.tools_for(key)}
            self.assertEqual(TOOLS & names, TOOLS if key == 'clara' else set(), key)
        self.assertTrue(self.call('character_wear', {'torso': 'crate'}, key='rob')[1])
        self.assertIn('character_look', mcp_prompt.setup('clara'))
        self.assertNotIn('character_look', mcp_prompt.setup('rob'))

    def test_look_saves_nothing_wear_saves(self):
        text, err, image = self.call('character_look', {'torso': 'crate'})
        self.assertTrue(image and not err and '"crate"' in text)
        self.assertEqual(self.doc()['current'], {})
        self.assertFalse(self.call('character_wear', {'torso': 'crate', 'accessories': []})[1])
        self.assertEqual((self.doc()['current']['torso'], self.doc()['current']['accessories']), ('crate', []))
        self.assertTrue(self.call('character_wear', {'torso': 'nothing'})[1])

    def test_new_part_is_previewed_then_kept_or_dropped(self):
        for slot, extra in (('torso', {'layers': {'main': dot('bbb')}}), ('accessory', {'layers': {'main': dot('bbb')}, 'anchor': 'head'}),
                            ('face', {'parts': {'eye_left': 'open', 'eye_right': 'happy', 'mouth': 'round'}})):
            text, err, image = self.call('character_new', dict({'slot': slot, 'name': 'Extra One'}, **extra))
            self.assertTrue(image and not err, text)
            self.assertNotIn('extra one', self.doc()['slots'][slot])
            pid = text.split('id = ')[1].split(':')[0]
            self.assertFalse(self.call('character_keep', {'id': pid, 'keep': True})[1])
            self.assertIn('extra one', self.doc()['slots'][slot])
            self.assertTrue(self.call('character_keep', {'id': pid, 'keep': True})[1])
        text = self.call('character_new', {'slot': 'brows', 'name': 'up', 'layers': {'main': dot('ccc')}})[0]
        self.call('character_keep', {'id': text.split('id = ')[1].split(':')[0], 'keep': False})
        self.assertNotIn('up', self.doc()['slots']['brows'])
        self.assertEqual(self.doc()['current'], {})

    def test_bad_parts_are_not_held(self):
        for a in ({'slot': 'torso', 'name': 'box', 'layers': {'main': dot('123')}}, {'slot': 'torso', 'name': 'x', 'layers': {'main': '<script/>'}},
                  {'slot': 'accessory', 'name': 'x', 'layers': {'main': dot('123')}}, {'slot': 'face', 'name': 'x', 'parts': {'eye_left': 'open'}},
                  {'slot': 'tail', 'name': 'x', 'layers': {'main': dot('123')}}, {'slot': 'mouth', 'name': '../x', 'layers': {'main': dot('123')}}):
            self.assertTrue(self.call('character_new', a)[1], a)
        self.assertIsNone(self.doc()['pending'])

    def test_picture_is_saved_as_her_own_file_and_not_set(self):
        sent = []
        self.app.discord = {'clara': type('D', (), {'call': lambda s, *a: sent.append(a)})()}
        for i in range(C.PICTURES_KEEP + 2):
            self.app.clock = lambda i=i: 1800000000 + i
            text, err, _ = self.call('character_picture')
            self.assertFalse(err, text)
        files = sorted(os.listdir(self.av))
        self.assertEqual(len(files), C.PICTURES_KEEP)
        self.assertEqual({avatar_art.made_by(f) for f in files}, {'clara'})
        self.assertNotIn(files[0], self.app.picture_files('rob'))
        self.assertEqual(sent, [])
        self.assertTrue(self.call('character_picture', {'background': 'url(x)'})[1])

    def test_dry_saves_nothing(self):
        app = self.make(False)
        for name, a in (('character_wear', {'torso': 'crate'}), ('character_new', {'slot': 'brows', 'name': 'up', 'layers': {'main': dot('1')}}), ('character_picture', {})):
            self.assertIn('[dry]', self.call(name, a, app=app)[0])
        self.assertEqual(self.doc()['current'], {})
        self.assertFalse(os.path.exists(self.av))

    def test_renderer_trouble_is_said_plainly(self):
        def panic(**kw):
            raise BaseException('panic')
        self.app.character.renderer = panic
        self.assertIn('could not be rendered', self.call('character_look')[0])


class NoArt(Base):
    def test_nothing_loaded(self):
        text, err, _ = self.call('character_look')
        self.assertTrue(err and 'no character art' in text)


if __name__ == '__main__':
    unittest.main()
