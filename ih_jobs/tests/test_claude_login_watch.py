"""claude_login_watch plugin: fake status file, fake clock, fake Discord."""
import datetime as dt
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import ihlib.state
from plugins import claude_login_watch as P

T0 = dt.datetime(2026, 12, 7, 8, 0, tzinfo=dt.timezone.utc)


class Disc:
    def __init__(self):
        self.sent = []

    def dm(self, user, text, token_option=None):
        self.sent.append(text)
        return True


class Ctx:
    def __init__(self, folder, status_file, now, dry=False):
        self.settings = dict(P.DEFAULTS, user_id='1', status_file=status_file)
        self.now, self.dry, self.state, self.discord, self.logs = now, dry, ihlib.state.Store(folder), Disc(), []

    def log(self, m):
        self.logs.append(m)


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.file = os.path.join(self.dir, 'status.json')

    def write(self, logged_in=True, expires='2027-01-05T13:00:00Z', checked=None, now=T0):
        with open(self.file, 'w') as f:
            json.dump({'loggedIn': logged_in, 'expiresAt': expires, 'checked': (now.timestamp() if checked is None else checked)}, f)

    def run_at(self, minutes=0, dry=False):
        now = T0 + dt.timedelta(minutes=minutes)
        ctx = Ctx(self.dir, self.file, now, dry)
        P.run(ctx)
        return ctx


class Login(Base):
    def test_fine_and_far_from_expiry_is_silent(self):
        self.write()
        self.assertEqual(self.run_at().discord.sent, [])

    def test_logged_out_dm_once_then_every_3h_then_back(self):
        self.write(False)
        self.assertEqual(len(self.run_at(0).discord.sent), 1)
        self.write(False, now=T0 + dt.timedelta(minutes=5))
        self.assertEqual(self.run_at(5).discord.sent, [])
        self.write(False, now=T0 + dt.timedelta(minutes=185))
        self.assertEqual(len(self.run_at(185).discord.sent), 1)
        self.write(True, now=T0 + dt.timedelta(minutes=190))
        c = self.run_at(190)
        self.assertEqual(len(c.discord.sent), 1)
        self.assertIn('back', c.discord.sent[0])
        self.write(True, now=T0 + dt.timedelta(minutes=195))
        self.assertEqual(self.run_at(195).discord.sent, [])

    def test_expiry_warning_once_a_day(self):
        self.write(expires='2026-12-09T08:00:00Z')
        c = self.run_at(0)
        self.assertEqual(len(c.discord.sent), 1)
        self.assertIn('2.0 days', c.discord.sent[0])
        self.write(expires='2026-12-09T08:00:00Z', now=T0 + dt.timedelta(minutes=5))
        self.assertEqual(self.run_at(5).discord.sent, [])

    def test_stale_file_alerts_once_and_recovers(self):
        self.write(checked=(T0 - dt.timedelta(minutes=60)).timestamp())
        self.assertEqual(len(self.run_at(0).discord.sent), 1)
        self.assertEqual(self.run_at(5).discord.sent, [])
        self.write(now=T0 + dt.timedelta(minutes=10))
        c = self.run_at(10)
        self.assertEqual(len(c.discord.sent), 1)
        self.assertIn('running again', c.discord.sent[0])

    def test_missing_file_counts_as_stale(self):
        self.assertEqual(len(self.run_at(0).discord.sent), 1)

    def test_dry_sends_and_saves_nothing(self):
        self.write(False)
        c = self.run_at(0, dry=True)
        self.assertEqual(c.discord.sent, [])
        self.assertTrue(any('logged out' in l for l in c.logs))
        self.assertEqual(self.run_at(1).discord.sent[0][:6], 'Claude')   # nothing was saved, so a live run still alerts

    def test_no_user_id_does_nothing(self):
        self.write(False)
        ctx = Ctx(self.dir, self.file, T0)
        ctx.settings['user_id'] = ''
        P.run(ctx)
        self.assertEqual(ctx.discord.sent, [])


if __name__ == '__main__':
    unittest.main()
