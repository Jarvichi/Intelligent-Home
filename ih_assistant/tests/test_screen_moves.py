"""Movements for Clara's screen (task 877). Fake store and Home Assistant only."""
import json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import mcp_toolbox as M
import screen_moves as S


class Store:
    def __init__(self):
        self.s = {}

    def state(self):
        return json.loads(json.dumps(self.s))

    def update_state(self, fn):
        fn(self.s)


class HA:
    def __init__(self):
        self.calls = []

    def call_service(self, domain, service, data=None):
        self.calls.append((domain, service, data))


class App:
    def __init__(self):
        self.stores, self.ha, self.opts = {'clara': Store()}, HA(), {'api_token': 't'}

    def log(self, m): pass
    def is_live(self, k): return True


def move(name='wave', **kw):
    return dict({'name': name, 'steps': [{'ms': 800, 'eyes': 'happy', 'angle': 5}, {'ms': 400}]}, **kw)


class Moves(unittest.TestCase):
    def test_save_replace_delete(self):
        app = App()
        empty = S.answer(app)
        self.assertEqual([m['name'] for m in empty['moves']], ['the_look', 'tired_yawn', 'mood_beans', 'mood_inspired', 'mood_relaxed', 'mood_proud', 'dance_sway', 'dance_hop', 'dance_twirl'])
        self.assertEqual(S.save(app, move())[0], 200)
        first = S.answer(app)
        self.assertNotEqual(first['version'], empty['version'])
        self.assertEqual(S.save(app, move(idle='day', weight=2, repeat=3))[0], 200)
        self.assertEqual([m['name'] for m in S.answer(app)['moves']], ['the_look', 'tired_yawn', 'mood_beans', 'mood_inspired', 'mood_relaxed', 'mood_proud', 'dance_sway', 'dance_hop', 'dance_twirl', 'wave'])
        self.assertIn('wave', S.names(app))
        self.assertEqual(S.delete(app, 'wave')[0], 200)
        self.assertEqual(S.delete(app, 'wave')[0], 404)
        self.assertEqual(S.answer(app), empty)

    def test_refused(self):
        app = App()
        bad = [None, move('nod'), move('Big Name'), move(colour='red'), move(idle='noon'), move(repeat=21),
               move(steps=[]), move(steps=[{'ms': 399}]), move(steps=[{'ms': 800, 'guitar': True}]),
               move(steps=[{'ms': 800, 'mouth': 'grin'}]), move(steps=[{'ms': 800, 'angle': 90}]),
               move(steps=[{'ms': 800, 'angle': 1.5}]), move(steps=[{'ms': 800, 'headphones': 1}]),
               move(steps=[{'ms': 800}] * 41), move(steps=[{'ms': 10000}] * 4, repeat=2)]
        for m in bad:
            self.assertEqual(S.save(app, m)[0], 400, m)
        self.assertEqual(S.answer(app)['moves'], list(S.SHIPPED))

    def test_size_and_count_limits(self):
        app = App()
        codes = [S.save(app, move('m%d' % i))[0] for i in range(S.MAX_MOVES)]
        free = S.MAX_MOVES - len(S.SHIPPED)
        self.assertEqual(codes, [200] * free + [400] * len(S.SHIPPED))
        app = App()
        big = [{'ms': 400, 'eyes': 'closed', 'brows': 'surprised', 'mouth': 'talk_small', 'prop': 'book_turn'}] * 40
        codes = [S.save(app, move('b%d' % i, steps=big))[0] for i in range(10)]
        self.assertIn(400, codes)
        self.assertLessEqual(len(json.dumps(S.answer(app), separators=(',', ':'))), S.MAX_BYTES)

    def test_a_picture_on_the_card_is_a_prop(self):
        app = App()
        sweep = move('sweep', steps=[{'ms': 800, 'prop': 'broom'}])
        self.assertEqual(S.save(app, sweep)[0], 400)
        with tempfile.TemporaryDirectory() as tmp:
            app.data_dir = tmp
            os.makedirs(os.path.join(tmp, 'screen_card', 'props'))
            open(os.path.join(tmp, 'screen_card', 'props', 'broom.bin'), 'wb').close()
            self.assertEqual(S.save(app, sweep)[0], 200)
            self.assertIn('sweep', S.names(app))

    def test_shipped_movements_pass_the_checks_and_can_be_replaced(self):
        for m in S.SHIPPED:
            self.assertEqual(S.clean(m), m)
        app = App()
        box = M.Toolbox(app, 8830)
        self.assertFalse(box.call('clara', 'screen_face', {'gesture': 'the_look'})['isError'])
        self.assertEqual(app.ha.calls, [('esphome', 'clara_screen_gesture', {'name': 'the_look'})])
        self.assertEqual(S.save(app, move('the_look'))[0], 200)
        self.assertEqual(S.answer(app)['moves'], list(S.SHIPPED[1:]) + [S.clean(move('the_look'))])
        self.assertEqual(S.delete(app, 'the_look')[0], 200)
        self.assertEqual(S.answer(app)['moves'], list(S.SHIPPED))

    def test_face_tool_plays_builtin_and_saved(self):
        app = App()
        S.save(app, move())
        box = M.Toolbox(app, 8830)
        for name in ('tea', 'make_tea', 'wave'):
            self.assertFalse(box.call('clara', 'screen_face', {'gesture': name})['isError'])
        self.assertTrue(box.call('clara', 'screen_face', {'gesture': 'dance'})['isError'])
        self.assertEqual([c[2]['name'] for c in app.ha.calls], ['tea', 'make_tea', 'wave'])


if __name__ == '__main__':
    unittest.main()
