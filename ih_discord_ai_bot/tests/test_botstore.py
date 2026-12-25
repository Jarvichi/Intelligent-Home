"""State in /data/ih.db: import of the old files, restart, degraded mode. Temp folders, fake client, no network."""
import json
import os
import sys
import tempfile
import unittest

os.environ.setdefault('IH_TEST', '1')
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import main
from ihlib import db


class Clock:
    def __init__(self):
        self.t = 1000000.0

    def __call__(self):
        return self.t


def make(data, clock=None):
    opts = main.load_options('/nonexistent')
    opts.update(shadow=True, allowed_user_ids=['111'], channel_keys=['ask'], api_token='')

    class Client:
        dry, active, last_hello, rejected = True, True, None, {}

        def post(self, ck, text, reply_to=None, tag=None):
            return {'ok': True}

    m = main.Module(opts, bus=object(), data=data, threaded=False, clock=clock or Clock())
    m.client = Client()
    return m


def msg(mid, age=1):
    return {'type': 'message', 'msg_id': mid, 'channel_key': 'ask', 'author_id': '111', 'allowed': True, 'content': 'hi', 'age_s': age}


def write(data, name, value):
    with open(os.path.join(data, name), 'w') as fh:
        fh.write(value if isinstance(value, str) else json.dumps(value))


class Store(unittest.TestCase):
    def setUp(self):
        self.data = tempfile.mkdtemp()

    def test_old_files_are_imported_once_and_old_messages_stay_answered(self):
        write(self.data, 'seen.json', ['1', '2'])
        write(self.data, 'reacted.json', {'90': {'rid': 'r1', 'users': ['111']}})
        for _ in range(2):   # the second round is a restart
            m = make(self.data)
            m.on_in(msg('1'))
            m.on_in(msg('2'))
            self.assertEqual(m.ignored_why['duplicate'], 2)
            self.assertEqual(m.reacted['90'], {'rid': 'r1', 'users': ['111']})
        self.assertEqual(sorted(os.listdir(os.path.join(self.data, 'trash'))), ['reacted.json', 'seen.json'])
        self.assertFalse(os.path.exists(os.path.join(self.data, 'seen.json')))
        self.assertEqual(m.status()['db']['schema_version'], 1)
        self.assertFalse(m.status()['db']['degraded'])

    def test_new_ids_and_votes_survive_a_restart_and_stay_bounded(self):
        m = make(self.data)
        m.on_in(msg('7'))
        for i in range(main.SEEN_MAX + 5):
            m.remember(str(1000 + i))
        m.reacted['90'] = {'rid': 'r1', 'users': ['111']}
        m.save_reacted('90')
        again = make(self.data)
        self.assertEqual(len(again.seen), main.SEEN_MAX)
        self.assertEqual(list(again.seen), list(m.seen))
        self.assertEqual(again.reacted['90']['users'], ['111'])

    def test_broken_seen_file_stays_and_earlier_messages_are_not_answered(self):
        write(self.data, 'seen.json', '[broken')
        clock = Clock()
        m = make(self.data, clock)
        clock.t += 10
        m.on_in(msg('1', age=60))
        self.assertEqual(m.ignored_why['history_unknown'], 1)
        m.on_in(msg('2', age=2))
        self.assertIn('2', m.seen)
        self.assertEqual(m.status()['db']['import_errors'], ['seen.json'])
        self.assertTrue(os.path.exists(os.path.join(self.data, 'seen.json')))

    def test_damaged_database_is_degraded_not_fatal(self):
        make(self.data).remember('1')
        for suffix in ('-wal', '-shm'):
            if os.path.exists(os.path.join(self.data, 'ih.db' + suffix)):
                os.remove(os.path.join(self.data, 'ih.db' + suffix))
        write(self.data, 'ih.db', 'this is not a database' * 100)
        for _ in range(2):
            clock = Clock()
            m = make(self.data, clock)
            self.assertTrue(m.status()['db']['degraded'])
            m.on_in(msg('1', age=30))
            self.assertEqual(m.ignored_why['history_unknown'], 1)

    def test_snapshot_passes_the_restore_check(self):
        m = make(self.data)
        m.remember('1')
        m.store.snapshot()
        self.assertEqual(m.status()['db']['restore_check'], 'ok')
        check = db.restore_check(os.path.join(self.data, 'backup', m.status()['db']['snapshot']))
        self.assertEqual(check['tables']['seen'], 1)


if __name__ == '__main__':
    unittest.main()
