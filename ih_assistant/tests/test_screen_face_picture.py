"""Task 776: the two read-only addresses Clara's screen uses to follow her profile picture. No network outside this machine."""
import io, json, os, sys, threading, unittest, urllib.error, urllib.request
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
sys.path.insert(0, os.path.dirname(__file__))
import place_picture
import screen_face
from main import make_handler, AVATAR_MAX
import test_own_avatar as own

try:
    from PIL import Image
except ImportError:
    Image = None


class Face(own.Base):
    def setUp(self):
        super().setUp()
        self.a = self.make(screen_token='scr', api_token='api')

    def current(self, name):
        self.a.stores['clara'].update_state(lambda s: s.__setitem__('avatar_current', name))

    def test_usual_pictures_and_others(self):
        self.assertEqual(screen_face.info(self.a), {'name': '', 'usual': True})
        self.current('clara-usual.jpg')
        self.assertEqual(screen_face.info(self.a), {'name': 'clara-usual.jpg', 'usual': True})
        self.current('clara-xmas.png')
        self.assertEqual(screen_face.info(self.a), {'name': 'clara-xmas.png', 'usual': False})
        open(os.path.join(self.av, 'character-clara-1.png'), 'wb').write(own.PNG)
        self.current('character-clara-1.png')
        self.assertTrue(screen_face.info(self.a)['usual'])
        self.current('gone.png')
        self.assertEqual(screen_face.info(self.a), {'name': '', 'usual': True})

    def test_png_none_without_a_readable_picture(self):
        self.assertIsNone(screen_face.png(self.a, AVATAR_MAX, lambda raw: raw))
        self.current('clara-xmas.png')
        self.assertEqual(screen_face.png(self.a, AVATAR_MAX, lambda raw: raw), own.PNG)
        self.assertIsNone(screen_face.png(self.a, 3, lambda raw: raw))
        self.assertIsNone(screen_face.png(self.a, AVATAR_MAX, lambda raw: 1 / 0))

    @unittest.skipUnless(Image, 'Pillow not installed')
    def test_shrink(self):
        big = io.BytesIO()
        Image.new('RGB', (900, 600), (200, 0, 0)).save(big, 'JPEG')
        img = Image.open(io.BytesIO(screen_face.shrink(big.getvalue())))
        self.assertEqual((img.format, img.size, img.mode), ('PNG', (300, 200), 'RGBA'))

    def get(self, path, token):
        req = urllib.request.Request('http://127.0.0.1:%d%s' % (self.port, path), headers={'Authorization': 'Bearer ' + token} if token else {})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def serve(self, a):
        srv = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(a))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close); self.addCleanup(srv.shutdown)
        self.port = srv.server_address[1]

    def test_only_the_screen_token(self):
        self.serve(self.a)
        self.current('clara-xmas.png')
        for path in ('/screen/face', '/screen/face/info'):
            for token in ('', 'nope', 'api'):
                self.assertEqual(self.get(path, token)[0], 401, (path, token))
        code, body = self.get('/screen/face/info', 'scr')
        self.assertEqual((code, json.loads(body)), (200, {'name': 'clara-xmas.png', 'usual': False}))
        self.assertEqual(self.get('/status', 'scr')[0], 401)

    def test_place_picture(self):
        self.serve(self.a)
        for token in ('', 'api'):
            self.assertEqual(self.get('/screen/place/town.png', token)[0], 401)
        code, body = self.get('/screen/place/town.png', 'scr')
        self.assertEqual((code, body[:8], body[16:24]), (200, b'\x89PNG\r\n\x1a\n', (448).to_bytes(4, 'big') + (368).to_bytes(4, 'big')))
        for slug in place_picture.NAMES:
            code, body = self.get('/screen/place/%s.png' % slug, 'scr')
            self.assertEqual((code, body[:8], body[16:24]), (200, b'\x89PNG\r\n\x1a\n', (448).to_bytes(4, 'big') + (368).to_bytes(4, 'big')), slug)
        self.assertEqual(len(place_picture.NAMES), 20 + 2 * 16 + 2)   # + the shop window at dusk and night
        for name in place_picture.SCENES:
            self.assertEqual(self.get('/screen/place/%s-front.png' % name, 'scr')[1][24:26], b'\x08\x06', name)   # see-through
        self.assertEqual(place_picture.answer('bike'), 'bike|133|66')
        self.assertEqual(place_picture.answer('travel-agent'), 'travel-agent')
        for token in ('', 'api'):
            self.assertEqual(self.get('/screen/place/now', token)[0], 401)
        self.assertEqual(self.get('/screen/place/now', 'scr'), (200, b''))
        for name in ('beach.png', '..', 'town'):
            self.assertEqual(self.get('/screen/place/' + name, 'scr')[0], 404, name)

    def test_no_picture_and_no_clara(self):
        self.serve(self.a)
        self.assertEqual(self.get('/screen/face', 'scr')[0], 404)
        self.a.stores['rob'] = self.a.stores.pop('clara')
        self.assertEqual(self.get('/screen/face', 'scr')[0], 404)
        self.assertEqual(self.get('/screen/face/info', 'scr')[0], 404)


if __name__ == '__main__':
    unittest.main()
