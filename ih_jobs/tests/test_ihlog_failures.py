import os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import main as M

SECRET = 'sekrit-key-value-12345'


class FailureLines(unittest.TestCase):
    def test_forward_failure_has_type_reason_and_no_secret(self):
        lines = []
        with tempfile.TemporaryDirectory() as d:
            mod = M.Module({'register_key': SECRET}, data=d, log=lines.append)
        mod.children['x'] = {'url': 'http://child:1'}

        def boom(req, timeout=0):
            raise ValueError('bad thing with ' + SECRET)
        self.assertFalse(mod.forward('x', opener=boom))
        text = ' '.join(lines)
        self.assertIn('forward x failed: ValueError: bad thing', text)
        self.assertNotIn(SECRET, text)

    def test_push_failure_has_type_reason_and_no_secret(self):
        lines = []

        def boom(req, timeout=0):
            raise OSError('refused ' + SECRET)
        with tempfile.TemporaryDirectory() as d:
            opts = M.load_options(os.path.join(d, 'none.json'))
            opts.update({'ingest_url': 'http://x', 'ingest_token': SECRET})
            mod = M.Module(opts, data=d, log=lines.append)
            M.push(mod, {}, opener=boom, log=lines.append)
        text = ' '.join(lines)
        self.assertIn('ih push failed: OSError: refused', text)
        self.assertNotIn(SECRET, text)


if __name__ == '__main__':
    unittest.main()
