"""The pictures for the screen's TF card (task 954)."""
import base64, io, os, struct, sys, tempfile, unittest, wave, zlib

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import screen_card


def pack(w=2, h=3, fill=7):
    body = bytes([fill]) * (w * h * 3)
    return struct.pack('<4sHHHHII', b'CLRA', 1, 0, w, h, len(body), zlib.crc32(body)) + body


def put(root, name, data):
    return screen_card.change(root, {'name': name, 'data': base64.b64encode(data).decode()})


class Card(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = os.path.join(tmp.name, 'screen_card')

    def test_nothing_yet(self):
        self.assertIsNone(screen_card.manifest(self.root))
        self.assertIsNone(screen_card.read(self.root, 'props/book'))

    def test_stored_listed_and_read(self):
        data = pack()
        self.assertEqual(put(self.root, 'props/book', data)[0], 200)
        self.assertEqual(screen_card.read(self.root, 'props/book'), data)
        lines = screen_card.manifest(self.root).splitlines()
        self.assertEqual(lines[0], 'clara-card 1')
        self.assertEqual(lines[2], 'props/book %d %08x' % (len(data), zlib.crc32(data[20:])))
        before = lines[1]
        put(self.root, 'props/book', pack(fill=8))
        self.assertNotEqual(screen_card.manifest(self.root).splitlines()[1], before)

    def test_bad_names_and_files_are_refused(self):
        for name in ('../x', 'props/../x', 'props', 'other/book', 'props/Book', None):
            self.assertEqual(put(self.root, name, pack())[0], 400, name)
        broken = pack()[:-1] + b'\x00'
        for data in (b'', b'junk', broken, pack()[:-1], pack() + b'x'):
            self.assertEqual(put(self.root, 'props/book', data)[0], 400)
        self.assertEqual(screen_card.change(self.root, {'name': 'props/book', 'data': '!!'})[0], 400)
        self.assertIsNone(screen_card.manifest(self.root))
        self.assertIsNone(screen_card.read(self.root, '../../etc/passwd'))

    def test_keep_removes_the_rest(self):
        put(self.root, 'props/book', pack())
        put(self.root, 'arms/arm_book', pack())
        self.assertEqual(screen_card.change(self.root, {'keep': []})[0], 400)
        self.assertEqual(screen_card.change(self.root, {'keep': ['props/book']}), (200, {'ok': True, 'removed': 1}))
        self.assertEqual(screen_card.names(self.root), ['props/book'])

    def test_layout_and_movements_are_served_with_the_pictures(self):
        put(self.root, 'props/broom', pack())
        put(self.root, 'arms/arm_broom', pack())
        layout = {'props/broom': {'x': 10, 'y': -2, 'arm': 'arm_broom'}}
        self.assertEqual(screen_card.change(self.root, {'layout': layout})[0], 200)
        lines = screen_card.manifest(self.root).splitlines()
        self.assertTrue(lines[3].endswith(' 10 -2 2 3 arm_broom - - 0'), lines[3])
        self.assertEqual(len(lines[2].split()), 3)   # not in the layout
        text = '{"moves":[{"name":"sweep","steps":[{"ms":800,"prop":"broom"}]}]}'
        self.assertEqual(screen_card.change(self.root, {'moves': text})[0], 200)
        self.assertEqual(screen_card.moves(self.root), text.encode())
        self.assertEqual(screen_card.manifest(self.root).splitlines()[-1],
                         'moves.json %d %08x' % (len(text), zlib.crc32(text.encode())))
        self.assertEqual(screen_card.move_names(self.root), ['sweep'])
        self.assertEqual(screen_card.layer_names(self.root), {'broom', 'arm_broom'})

    def test_bad_layout_and_movements_are_refused(self):
        for layout in ([], {'broom': {'x': 0, 'y': 0}}, {'props/broom': {'x': 0}}, {'props/broom': {'x': 999, 'y': 0}},
                       {'props/broom': {'x': 0, 'y': 0, 'arm': 'a b'}}, {'props/broom': {'x': 0, 'y': 0, 'z': 1}}):
            self.assertEqual(screen_card.change(self.root, {'layout': layout})[0], 400, layout)
        for text in (None, '', '{}', '{"moves":[]}', '{"moves":[{"name":"x y","steps":[1]}]}', '[' * 70000):
            self.assertEqual(screen_card.change(self.root, {'moves': text})[0], 400, str(text)[:40])
        self.assertIsNone(screen_card.moves(self.root))

    def test_sounds(self):
        def wav(rate=16000, n=10):
            out = io.BytesIO()
            with wave.open(out, 'wb') as w:
                w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate), w.writeframes(bytes(2 * n))
            return out.getvalue()

        def send(name, data):
            return screen_card.change(self.root, {'sound': name, 'data': base64.b64encode(data).decode()})[0]

        put(self.root, 'props/book', pack())
        data = wav()
        self.assertEqual(send('giggle', data), 200)
        self.assertEqual(screen_card.sound(self.root, 'giggle'), data)
        self.assertIn('sound/giggle.wav %d %08x' % (len(data), zlib.crc32(data)), screen_card.manifest(self.root).splitlines())
        for name, bad in (('../x', data), ('A', data), ('x', b'junk'), ('x', wav(rate=44100)), ('x', wav(n=200000))):
            self.assertEqual(send(name, bad), 400, name)
        self.assertIsNone(screen_card.sound(self.root, '../layout'))
        self.assertEqual(screen_card.change(self.root, {'keep_sounds': []}), (200, {'ok': True, 'removed': 1}))
        self.assertNotIn('sound/', screen_card.manifest(self.root))

    def test_sound_rules_in_the_movements(self):
        moves = '"moves":[{"name":"sweep","steps":[{"ms":800}]}]'
        ok = '{%s,"sounds":{"asleep":{"sound":"snore","every":20,"volume":0.25,"night":false}}}' % moves
        self.assertEqual(screen_card.change(self.root, {'moves': ok})[0], 200)
        for rules in ('[]', '{"asleep":{}}', '{"asleep":{"sound":"../x"}}', '{"asleep":{"sound":"snore","every":1}}',
                      '{"asleep":{"sound":"snore","volume":2}}', '{"asleep":{"sound":"snore","loud":1}}'):
            self.assertEqual(screen_card.change(self.root, {'moves': '{%s,"sounds":%s}' % (moves, rules)})[0], 400, rules)


if __name__ == '__main__':
    unittest.main()
