import os, sys, unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'bridge'))
import assistant_bridge as B


class WhenHomeParse(unittest.TestCase):
    def test_old_syntax(self):
        self.assertEqual(B.parse_when_home(['Buy milk']), {'trigger': 'arrive_home', 'text': 'Buy milk'})
        self.assertEqual(B.parse_when_home(['Buy milk', '12']), {'trigger': 'arrive_home', 'text': 'Buy milk', 'expires_h': 12.0})
        self.assertEqual(B.parse_when_home(['milk', '12']), {'trigger': 'arrive_home', 'text': 'milk', 'expires_h': 12.0})

    def test_person_syntax(self):
        self.assertEqual(B.parse_when_home(['Robin', 'Do the bins']), {'trigger': 'arrive_home', 'person': 'robin', 'text': 'Do the bins'})
        self.assertEqual(B.parse_when_home(['robin', 'Do the bins', '6']), {'trigger': 'arrive_home', 'person': 'robin', 'text': 'Do the bins', 'expires_h': 6.0})


class RemindCommand(unittest.TestCase):
    def run_cmd(self, argv, reply):
        with mock.patch.object(B, 'call', return_value=reply) as c, mock.patch.object(sys, 'argv', ['x'] + argv), \
             mock.patch('builtins.print') as pr:
            B.main()
        return c, pr

    def test_when_home_own(self):
        c, pr = self.run_cmd(['remind', 'aa', '--when-home', 'Buy milk'], (200, {'ok': True, 'id': 'i1', 'due': None}))
        c.assert_called_once_with('POST', '/persona/aa/remind', {'trigger': 'arrive_home', 'text': 'Buy milk'})
        self.assertIn('i1', pr.call_args[0][0])

    def test_when_home_person(self):
        c, _ = self.run_cmd(['remind', 'aa', '--when-home', 'robin', 'Do the bins'], (200, {'ok': True, 'id': 'i2', 'due': None}))
        c.assert_called_once_with('POST', '/persona/aa/remind', {'trigger': 'arrive_home', 'person': 'robin', 'text': 'Do the bins'})

    def test_failure_reported(self):
        _, pr = self.run_cmd(['remind', 'aa', '--when-home', 'x'], (400, {'ok': False, 'why': 'no presence switch'}))
        self.assertIn('failed 400', pr.call_args[0][0])

    def test_list_shows_whose_arrival(self):
        r = {'ok': True, 'reminders': [{'due': None, 'trigger': 'arrive_home', 'person': 'robin', 'repeat': 'none', 'text': 'bins', 'id': 'i2'}]}
        _, pr = self.run_cmd(['reminders', 'aa'], (200, r))
        self.assertIn('when robin gets home', pr.call_args[0][0])


if __name__ == '__main__':
    unittest.main()
