import os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
from main import Assistant


class Lease(unittest.TestCase):
    def make(self):
        a = Assistant.__new__(Assistant)
        a.t = 1000.0
        a.clock = lambda: a.t
        a.log = lambda *x: None
        return a

    def test_second_holder_refused_until_expiry(self):
        a = self.make()
        self.assertEqual(a.lease('clara', {'holder': 'r1'})[0], 200)
        self.assertEqual(a.lease('clara', {'holder': 'r1'})[0], 200)      # renew
        self.assertEqual(a.lease('clara', {'holder': 'r2'})[0], 409)      # a duplicate runner
        a.t += 200
        self.assertEqual(a.lease('clara', {'holder': 'r2'})[0], 200)      # the first one died: free after the ttl

    def test_personas_are_separate_and_holder_required(self):
        a = self.make()
        a.lease('clara', {'holder': 'r1'})
        self.assertEqual(a.lease('rob', {'holder': 'r2'})[0], 200)
        self.assertEqual(a.lease('rob', {})[0], 400)


if __name__ == '__main__':
    unittest.main()
