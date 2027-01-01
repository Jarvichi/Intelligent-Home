"""The pictures for the screen's TF card (task 954)."""
import base64, os, struct, sys, tempfile, unittest, zlib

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


if __name__ == '__main__':
    unittest.main()
