"""Task 783: the background cut-out of newly made pictures. The model is faked: no numpy, no network."""
import json, os, subprocess, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
sys.path.insert(0, os.path.dirname(__file__))
import cutout
from main import load_options
from test_own_avatar import Base, JPG

CUT = b'\x89PNG\r\n\x1a\ncut'


def child(out=CUT, code=0, seen=None):
    def run(cmd, **kw):
        if seen is not None:
            seen.append(cmd)
        with open(cmd[3], 'wb') as f:
            f.write(out)
        return subprocess.CompletedProcess(cmd, code)
    return run


class Apply(unittest.TestCase):
    def setUp(self):
        real = cutout.free_mb
        self.addCleanup(setattr, cutout, 'free_mb', real)
        cutout.free_mb = lambda: 4000

    def test_ok_and_every_fallback(self):
        self.assertEqual(cutout.apply(JPG, 1000, child()), (CUT, ''))
        self.assertEqual(cutout.apply(JPG, 1000, child(code=cutout.EMPTY)), (None, 'empty'))
        self.assertEqual(cutout.apply(JPG, 1000, child(code=1)), (None, 'failed'))
        self.assertEqual(cutout.apply(JPG, 1000, child(out=b'junk')), (None, 'failed'))
        self.assertEqual(cutout.apply(JPG, 9, child()), (None, 'too_big'))

        def slow(cmd, **kw):
            raise subprocess.TimeoutExpired(cmd, kw['timeout'])
        self.assertEqual(cutout.apply(JPG, 1000, slow), (None, 'timeout'))

    def test_low_memory_and_no_model_start_nothing(self):
        seen = []
        cutout.free_mb = lambda: 300
        self.assertEqual(cutout.apply(JPG, 1000, child(seen=seen)), (None, 'low_memory'))
        self.assertEqual(seen, [])
        os.environ['IHP_CUTOUT_MODEL'] = '/nonexistent/isnet.onnx'; self.addCleanup(os.environ.pop, 'IHP_CUTOUT_MODEL', None)
        self.assertEqual(cutout.apply(JPG, 1000), (None, 'not_installed'))

    def test_option(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'o.json')
            for given, want in (({}, ['clara']), ({'cutout_personas': []}, []), ({'cutout_personas': ['rob']}, ['rob'])):
                with open(p, 'w') as f:
                    json.dump(given, f)
                self.assertEqual(load_options(p)[0]['cutout_personas'], want)


class Made(Base):
    def setUp(self):
        super().setUp()
        real = cutout.free_mb
        self.addCleanup(setattr, cutout, 'free_mb', real)
        cutout.free_mb = lambda: 4000

    def made(self, run, **opts):
        a = self.make(**opts)
        a.cutout_run = run
        self.open_prompt(a)
        code, r = a.make_picture('clara', 'a cheerful fox in a scarf')
        self.assertEqual(code, 200, r)
        return a, r

    def test_saved_and_set_as_transparent_png(self):
        a, r = self.made(child())
        self.assertTrue(r['file'].endswith('.png'))
        self.assertEqual(a.avatar_current('clara'), (CUT, 'image/png'))
        self.assertTrue(self.calls(a)[0][2]['avatar'].startswith('data:image/png;base64,'))
        self.assertIn('head and torso, plain background', self.sent[0][1]['prompt'])

    def test_failure_keeps_the_picture_as_made(self):
        a, r = self.made(child(code=1))
        self.assertEqual(a.avatar_current('clara'), (JPG, 'image/jpeg'))
        self.assertIn('background not cut out (failed)', ' '.join(self.logs))

    def test_off(self):
        seen = []
        a, r = self.made(child(seen=seen), cutout_personas=[])
        self.assertEqual(seen, [])
        self.assertNotIn('plain background', self.sent[0][1]['prompt'])


if __name__ == '__main__':
    unittest.main()
