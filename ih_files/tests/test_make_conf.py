import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'app'))
import make_conf  # noqa: E402

OPTS = {
    'allow_hosts': ['10.0.0.0/8'],
    'users': [{'name': 'person_a', 'password': 'x'}, {'name': 'person_b', 'password': 'x'}],
    'brain_user': 'person_a',
}


class MakeConfTest(unittest.TestCase):
    def test_one_share_per_user(self):
        text, names = make_conf.build(OPTS)
        self.assertEqual(names, ['person_a', 'person_b'])
        self.assertIn('[person_a]\n  path = /share/files/person_a\n  valid users = person_a\n', text)
        self.assertIn('[person_b]\n  path = /share/files/person_b\n  valid users = person_b\n', text)

    def test_family_and_guest_use_all_users(self):
        text, _ = make_conf.build(OPTS)
        self.assertIn('[family]\n  path = /share/files/family\n  valid users = person_a person_b\n', text)
        self.assertIn('valid users = person_a person_b guest\n', text)

    def test_hosts_allow(self):
        text, _ = make_conf.build(OPTS)
        self.assertIn('hosts allow = 127.0.0.1 10.0.0.0/8\n', text)

    def test_brain_only_for_named_user(self):
        text, _ = make_conf.build(OPTS)
        self.assertIn('[brain]', text)
        self.assertIn('valid users = person_a\n  force user = root', text)

    def test_no_brain_when_empty_or_unknown(self):
        for b in ('', None, 'nobody'):
            o = dict(OPTS, brain_user=b)
            self.assertNotIn('[brain]', make_conf.build(o)[0])

    def test_bad_and_reserved_names_dropped(self):
        o = dict(OPTS, users=[{'name': 'guest'}, {'name': 'Bad Name'}, {'name': 'ok'},
                              {'name': 'ok'}, {'name': 'brain'}, {}])
        self.assertEqual(make_conf.build(o)[1], ['ok'])

    def test_no_users(self):
        text, names = make_conf.build({'users': []})
        self.assertEqual(names, [])
        self.assertIn('[guest]', text)


if __name__ == '__main__':
    unittest.main()
