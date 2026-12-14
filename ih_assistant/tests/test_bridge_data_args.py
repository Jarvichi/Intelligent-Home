import os, sys, unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'bridge'))
import assistant_bridge as B


class DataArgs(unittest.TestCase):
    def test_params_are_encoded(self):
        """0.47.1: name=value args used to reach urlencode as lists, which raises TypeError on Python 3.13."""
        with mock.patch.object(B, 'call', return_value=(200, {'ok': True, 'text': 'x'})) as c, \
             mock.patch.object(sys, 'argv', ['x', 'data', 'aa', 'route', 'from=Taunton', 'to=Ilminster']), mock.patch('builtins.print'):
            B.main()
        self.assertEqual(c.call_args[0][1], '/persona/aa/data/route?from=Taunton&to=Ilminster&format=text')

    def test_spaces_in_value(self):
        with mock.patch.object(B, 'call', return_value=(200, {'ok': True, 'text': 'x'})) as c, \
             mock.patch.object(sys, 'argv', ['x', 'data', 'aa', 'streaming', 'title=The Bear']), mock.patch('builtins.print'):
            B.main()
        self.assertEqual(c.call_args[0][1], '/persona/aa/data/streaming?title=The+Bear&format=text')


if __name__ == '__main__':
    unittest.main()
