import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import ownermsg as O


class OwnerMsg(unittest.TestCase):
    def test_short_is_one_event(self):
        self.assertEqual(O.events(' hi '), [('hi', {'kind': 'message_from_owner'})])

    def test_empty(self):
        self.assertEqual(O.events('  '), [])

    def test_long_split_in_parts(self):
        ev = O.events(('word ' * 400).strip())
        self.assertGreater(len(ev), 1)
        self.assertTrue(all(len(t) <= 900 for t, _ in ev))
        self.assertEqual(ev[0][1]['part'], '1/%d' % len(ev))

    def test_no_space_cut(self):
        self.assertEqual([len(p) for p in O.split('x' * 1800)], [850, 850, 100])

    def test_cap(self):
        self.assertEqual(len(O.clean('y' * 9000)), 4000)


if __name__ == '__main__':
    unittest.main()
