"""Assistant diary (task #566): synthetic data on a temp brain folder only."""
import sys, tempfile, unittest
from datetime import datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import brainlib, diary

NOW = datetime(2026, 12, 10, 9, 30)


class T(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup)
        self.b = brainlib.Brain(self.t.name + '/notes', self.t.name + '/data', read_only=False)

    def add(self, text='Lesson with the instructor', **kw):
        body = {'text': text, 'author': 'clara', 'date': '2026-12-10'}
        body.update(kw)
        return diary.add(self.b, body, NOW)

    def read(self, **q):
        return diary.read(self.b, q, NOW)

    def test_create_on_first_entry_and_hub(self):
        r = self.add(topic='rob-learning-to-drive')
        self.assertTrue(r['created_day'])
        note = self.b.t_brain_read({'path': 'diary/2026-12-10.md'})
        self.assertIn('[event] Lesson with the instructor -> [[diary/topics/rob-learning-to-drive]] ^' + r['id'], note)
        self.assertIn('[[diary/2026-12-10]]', self.b.t_brain_read({'path': 'diary/diary.md'}))
        r2 = self.add('Second thing')
        self.assertFalse(r2['created_day'])
        self.assertEqual(self.b.t_brain_read({'path': 'diary/diary.md'}).count('[[diary/2026-12-10]]'), 1)

    def test_topic_stub_and_backlink(self):
        self.add(topic='rob-learning-to-drive')
        stub = self.b.t_brain_read({'path': 'diary/topics/rob-learning-to-drive.md'})
        self.assertIn('Diary: [[diary/2026-12-10]]', stub)
        self.add('Next lesson', date='2026-12-12', topic='rob-learning-to-drive')
        stub = self.b.t_brain_read({'path': 'diary/topics/rob-learning-to-drive.md'})
        self.assertIn('[[diary/2026-12-12]]', stub)
        self.assertEqual(stub.count('[[diary/2026-12-10]]'), 1)

    def test_replace_marks_old_line(self):
        a = self.add('Monday I am doing X', kind='event')
        b = self.add('Monday I am doing Y', replaces=a['id'])
        note = self.b.t_brain_read({'path': 'diary/2026-12-10.md'})
        self.assertIn('Monday I am doing X ^%s [superseded by ^%s]' % (a['id'], b['id']), note)
        text = self.read()['text']
        self.assertNotIn('doing X', text)
        self.assertIn('doing Y', text)
        self.assertIn('doing X', self.read(history=True)['text'])

    def test_cancel_done_and_kinds(self):
        a = self.add('Dentist', kind='event'); d = self.add('Receive the parcel', kind='todo')
        n = self.add('Agreed to try the new rota', kind='note'); f = self.add('Rob has a theory test booked', kind='fact')
        diary.mark(self.b, {'id': a['id'], 'status': 'cancelled', 'reason': 'rebooked'})
        diary.mark(self.b, {'id': d['id'], 'status': 'done'})
        self.assertIn('[cancelled: rebooked]', self.b.t_brain_read({'path': 'diary/2026-12-10.md'}))
        txt = self.read()['text']
        self.assertNotIn('Dentist', txt)
        self.assertIn('Receive the parcel', txt)              # done today still shows
        self.assertIn('new rota', txt); self.assertIn('theory test', txt)
        with self.assertRaises(diary.DiaryError):
            diary.mark(self.b, {'id': a['id'], 'status': 'done'})   # already marked
        with self.assertRaises(diary.DiaryError):
            diary.mark(self.b, {'id': 'zzzz', 'status': 'done'})
        with self.assertRaises(diary.DiaryError):
            diary.mark(self.b, {'id': d['id'], 'status': 'cancelled'})  # reason needed

    def test_done_and_old_hidden(self):
        a = self.add('Old todo', kind='todo', date='2026-12-08')
        diary.mark(self.b, {'id': a['id'], 'status': 'done'})
        self.assertNotIn('Old todo', self.read()['text'])
        self.assertIn('Old todo', self.read(history=True)['text'])

    def test_window_edges(self):
        for d in ('2026-12-02', '2026-12-03', '2026-12-24', '2026-12-25'):     # -8, -7, +14, +15 from 2026-12-10
            self.add('on ' + d, date=d)
        r = self.read()
        self.assertEqual(r['window'], ['2026-12-03', '2026-12-24'])
        txt = r['text']
        self.assertIn('on 2026-12-03', txt); self.assertIn('on 2026-12-24', txt)
        self.assertNotIn('on 2026-12-02', txt); self.assertNotIn('on 2026-12-25', txt)
        self.assertIn('1 later entries, 1 earlier entries: ask by date', txt)
        self.assertIn('on 2026-12-25', self.read(date='2026-12-25')['text'])
        self.assertIn('on 2026-12-02', self.read(**{'from': '2026-12-01', 'to': '2026-12-02'})['text'])

    def test_topic_read_ignores_window(self):
        self.add('far away lesson', date='2027-03-01', topic='rob-learning-to-drive')
        self.add('other', date='2026-12-10')
        txt = self.read(topic='rob-learning-to-drive')['text']
        self.assertIn('far away lesson', txt); self.assertNotIn('other', txt)

    def test_refusals(self):
        for bad in ('Rob has a doctor appointment about his medication', 'Pay off the mortgage', 'password: abcdefghijklmnop12'):
            with self.assertRaises(ValueError):
                self.add(bad)
        with self.assertRaises(diary.DiaryError):
            self.add('fine', private=True)
        with self.assertRaises(diary.DiaryError):
            self.add('has [[link]] inside')
        with self.assertRaises(diary.DiaryError):
            self.add('x', kind='weird')
        with self.assertRaises(diary.DiaryError):
            self.add('x', date='2026-13-40')
        self.assertFalse(Path(self.t.name, 'notes', 'diary').exists())   # nothing written by refused entries

    def test_read_only_brain_refuses(self):
        ro = brainlib.Brain(self.t.name + '/n2', self.t.name + '/d2', read_only=True)
        with self.assertRaises(ValueError):
            diary.add(ro, {'text': 'x', 'author': 'a'}, NOW)

    def test_ids_unique(self):
        ids = {self.add('same text')['id'] for _ in range(30)}
        self.assertEqual(len(ids), 30)

    def note(self, path, title, body='x'):
        self.b._write(path, '---\ntitle: "%s"\ntype: note\nstatus: current\n---\n# %s\n\n%s\n' % (title, title, body), 'test', 'seed')

    def test_related_notes_are_linked_both_ways_on_a_new_topic(self):
        self.note('lifestyle/vehicles/vauxhaul-corsa.md', 'Vauxhall Corsa (Rob)')
        self.add(topic='rob-learning-to-drive', related=['lifestyle/vehicles/vauxhaul-corsa', 'no/such-note', 'diary/2026-12-10'])
        t = self.b.t_brain_read({'path': 'diary/topics/rob-learning-to-drive.md'})
        self.assertIn('[[lifestyle/vehicles/vauxhaul-corsa]]', t); self.assertIn('related:', t); self.assertNotIn('no/such-note', t); self.assertNotIn('[[diary/2026-12-10]]\n- ', t)
        self.assertIn('Diary topic: [[diary/topics/rob-learning-to-drive]]', self.b.t_brain_read({'path': 'lifestyle/vehicles/vauxhaul-corsa.md'}))

    def test_related_as_comma_text_and_added_later_to_an_existing_topic(self):
        self.note('lifestyle/vehicles/polestar-2.md', 'Polestar 2 (next car)')
        self.add(topic='new-car')
        self.add('Test drive', topic='new-car', related='lifestyle/vehicles/polestar-2, nothing/here')
        t = self.b.t_brain_read({'path': 'diary/topics/new-car.md'})
        self.assertEqual(t.count('[[lifestyle/vehicles/polestar-2]]'), 2)   # related: entry + See also line
        self.add('Again', topic='new-car', related='lifestyle/vehicles/polestar-2')
        self.assertEqual(self.b.t_brain_read({'path': 'diary/topics/new-car.md'}).count('[[lifestyle/vehicles/polestar-2]]'), 2)   # no duplicate

    def test_new_topic_gets_suggested_notes_when_two_words_match_a_title(self):
        self.note('lifestyle/vehicles/polestar-2.md', 'Polestar 2 (Andrew\'s next car)'); self.note('lifestyle/vehicles/vw-troc.md', 'VW T-Roc', 'car')
        self.add(topic='new-car-polestar')
        t = self.b.t_brain_read({'path': 'diary/topics/new-car-polestar.md'})
        self.assertIn('[[lifestyle/vehicles/polestar-2]]', t); self.assertNotIn('vw-troc', t)   # one word ('car') is not enough
        self.assertIn('Diary topic:', self.b.t_brain_read({'path': 'lifestyle/vehicles/polestar-2.md'}))

    def test_no_match_leaves_the_plain_stub(self):
        self.note('people/friends/ben-public.md', 'Ben (public)')
        self.add(topic='ben-birthday')
        t = self.b.t_brain_read({'path': 'diary/topics/ben-birthday.md'})
        self.assertNotIn('See also', t); self.assertNotIn('related:', t)


if __name__ == '__main__':
    unittest.main()
