"""Agents dashboard data: workers sensor text and the job notes store."""
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import agents as AG
from store import StoreError

VIEW = {'workers': [
    dict(worker='queue', title='Do the thing', stage='planning', detail='Read a.md', elapsed_s=185, stalled=False, progress='2/3', ref='x', age_s=4),
    dict(worker='overnight', title='', stage='implementing', detail='', elapsed_s=3000, stalled=True, progress='')]}


class Workers(unittest.TestCase):
    def test_empty(self):
        s = AG.sensor_state({'workers': []})
        self.assertEqual((s['state'], s['attributes']['md'], s['attributes']['rows']), ('0', 'No worker is running.', []))

    def test_rows_and_text(self):
        s = AG.sensor_state(VIEW)
        self.assertEqual(s['state'], '2')
        md = s['attributes']['md'].splitlines()
        self.assertEqual(md[0], '- Work queue: Do the thing, **Planning**, 3 min (Read a.md - 2/3)')
        self.assertEqual(md[1], '- Overnight worker: (no title), **Stalled** (last: Implementing), 50 min')
        self.assertNotIn('ref', s['attributes']['rows'][0])

    def test_publish_modes(self):
        posts = []
        ha = type('H', (), {'post': lambda self, p, b: posts.append((p, b))})()
        AG.publish(ha, 'sensor.x', 'dry', VIEW, lambda *a: None)
        AG.publish(ha, '', 'live', VIEW, lambda *a: None)
        self.assertEqual(posts, [])
        AG.publish(ha, 'sensor.x', 'live', VIEW, lambda *a: None)
        self.assertEqual(posts[0][0], 'states/sensor.x')
        self.assertEqual(posts[0][1]['state'], '2')


class Notes(unittest.TestCase):
    JID = '20261104-101500-3'

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.n = AG.JobNotes(self.d)

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def test_unknown_job_is_empty(self):
        self.assertEqual(self.n.get(self.JID), {'id': self.JID, 'note': '', 'flagged': False, 'closed': False, 'note_updated': ''})

    def test_save_flag_close_reopen_keep_each_other(self):
        r = self.n.set(self.JID, note='  look again  ')
        self.assertEqual(r['note'], 'look again')
        self.assertTrue(r['note_updated'])
        self.assertTrue(self.n.set(self.JID, flagged=True)['flagged'])
        r = self.n.set(self.JID, closed=True)
        self.assertEqual((r['note'], r['flagged'], r['closed']), ('look again', True, True))
        self.assertFalse(self.n.set(self.JID, closed=False)['closed'])
        self.assertEqual(AG.JobNotes(self.d).get(self.JID)['note'], 'look again')   # survives a restart

    def test_note_is_capped(self):
        self.assertEqual(len(self.n.set(self.JID, note='x' * 5000)['note']), AG.NOTE_CAP)

    def test_bad_input(self):
        for args in (('../etc', 'x'), ('2026', 'x'), (self.JID, 5)):
            with self.assertRaises(StoreError):
                self.n.set(*args)
        with self.assertRaises(StoreError):
            self.n.set(self.JID, flagged='yes')
        with self.assertRaises(StoreError):
            self.n.get('bad id')


if __name__ == '__main__':
    unittest.main()
