"""birthdays_feed and contracts plugins: temp folders and fakes only, no live data (all names and dates below are invented)."""
import datetime
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import ihlib.state
from plugins import birthdays_feed as B
from plugins import contracts as C

TODAY = datetime.date(2026, 12, 3)


def note(root, rel, title, body='', head=''):
    p = os.path.join(root, 'people', rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w') as f:
        f.write('---\ntitle: "%s"\n%s---\n%s' % (title, head, body))


class Ctx:
    def __init__(self, folder, settings, dry=False, now=None, opts=None, status=200):
        self.settings, self.dry = dict(settings), dry
        self.now = now or datetime.datetime(2026, 12, 3, 9, 0)
        self.state = ihlib.state.Store(folder)
        self.published, self.logs, self.posts, self._opts, self.status = {}, [], [], opts or {}, status

    def log(self, m): self.logs.append(m)
    def option(self, n): return self._opts.get(n, '')
    def publish(self, e, s, a=None): self.published[e] = (s, a); return True

    @property
    def http(self):
        outer = self
        class H:
            def post_json(self, url, obj, headers=None, timeout=20):
                outer.posts.append((url, obj, headers))
                return outer.status
        return H()


class Birthdays(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        r = self.t.name
        note(r, 'family/amy-test.md', 'Amy Tester (private)', head='date of birth: 2010-12-03\n')       # today, family, year known
        note(r, 'friends/bob.md', 'Bob Example', 'Birthday 3 December (year not known)')                 # today, friend
        note(r, 'friends/cat.md', 'Cat: Sample', 'Birthday 10 December')                                 # in 7 days
        note(r, 'friends/dan.md', 'Dan Late', 'Birthday 17 December')                                    # in 14 days
        note(r, 'friends/eve.md', 'Eve Far', 'Birthday 18 December')                                     # 15 days
        note(r, 'friends/gone/fred.md', 'Fred Gone', 'Birthday 5 December')
        note(r, 'friends/gone/fred2.md', 'Fred Gone notes', head='date of death: 2020-01-01\n')          # whole folder skipped
        note(r, 'friends/.hidden/ghost.md', 'Ghost X', 'Birthday 4 December')                             # hidden skipped
        note(r, 'friends/ben-malik/note.md', 'Ben', 'Birthday 6 December')                                # no surname: folder name
        self.found = B.scan(r)

    def tearDown(self): self.t.cleanup()

    def test_names_first_only_and_skips(self):
        names = {k[0] for k in self.found}
        self.assertEqual(names, {'Amy', 'Bob', 'Cat', 'Dan', 'Eve', 'Ben'})

    def test_week_view_includes_today_for_everyone(self):
        self.assertEqual(B.lines(self.found, TODAY, 7), ['Amy|0', 'Bob|0', 'Ben|3', 'Cat|7'])

    def test_kindle_view_has_no_line_for_a_friend_today_but_family_stays(self):
        self.assertEqual(B.lines(self.found, TODAY, 14, kindle=True), ['Amy|0', 'Ben|3', 'Cat|7', 'Dan|14'])

    def test_state_is_cut_at_250(self):
        self.assertEqual(B.upcoming_state(self.found, TODAY), 'Amy|0;Ben|3;Cat|7;Dan|14')
        many = {('N%d' % i, (12, 4)): (12, 4, None, 'N', False) for i in range(100)}
        self.assertEqual(len(B.upcoming_state(many, TODAY)), 250)

    def test_items_age_only_with_year(self):
        its = B.items(self.found, TODAY, 8)
        by = {i['n']: i for i in reversed(its)}   # first (soonest) wins
        self.assertEqual(by['Amy']['age'], 16)
        self.assertIsNone(by['Bob']['age'])
        self.assertEqual(by['Ben']['full'], 'Ben Malik')
        self.assertEqual(by['Cat']['d'], 'Thu 10 Dec')
        self.assertEqual(len(B.items(self.found, TODAY, 2)), 2)
        self.assertEqual([i['k'] for i in its], sorted(i['k'] for i in its))

    def test_run_publishes_both_twins(self):
        c = Ctx(self.t.name + '-state', dict(B.DEFAULTS, folder=self.t.name))
        self.assertTrue(B.run(c))
        s, a = c.published['sensor.upcoming_birthdays_ih']
        self.assertEqual(s, 'Amy|0;Ben|3;Cat|7;Dan|14')
        self.assertEqual(a['week7'], 'Amy|0\nBob|0\nBen|3\nCat|7')
        s, a = c.published['sensor.kindle_birthdays_ih']
        self.assertEqual(s, '8')   # 366 days ahead: today's two birthdays come round again on day 365, as in the old script
        self.assertEqual(len(a['items']), 8)

    def test_dry_publishes_nothing_and_logs_no_names(self):
        c = Ctx(self.t.name + '-state', dict(B.DEFAULTS, folder=self.t.name), dry=True)
        self.assertTrue(B.run(c))
        self.assertEqual(c.published, {})
        self.assertNotIn('Amy', ' '.join(c.logs))

    def test_missing_folder(self):
        c = Ctx(self.t.name, dict(B.DEFAULTS, folder='/nonexistent-x'))
        self.assertFalse(B.run(c))


ROWS = [
    {'id': 'car', 'name': 'Test car lease', 'kind': 'car lease', 'start': '2024-01-15', 'end': '2027-03-10', 'who': ['zed', 'claire'],
     'monthly_payment': 200, 'balance_snapshot': {'as_of': '2026-10-20', 'amount': 1000}, 'payment_day': 28},
    {'id': 'ins', 'name': 'Test insurance', 'kind': 'insurance', 'start': '2026-01-01', 'end': '2026-12-20', 'who': ['rob']},
    {'id': 'old', 'name': 'Old thing', 'kind': 'other', 'start': '2025-01-01', 'end': '2026-11-01', 'who': ['claire']},
    {'id': 'est', 'name': 'Loan', 'kind': 'loan', 'start': '2026-06-01', 'end': '2027-05-31', 'who': ['claire'], 'monthly_payment': 50.5},
]


class Contracts(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.state = ihlib.state.Store(self.t.name)
        self.state.save('contracts', ROWS)

    def tearDown(self): self.t.cleanup()

    def test_add_months_clamps(self):
        self.assertEqual(C.addm(datetime.date(2027, 3, 31), 1), datetime.date(2027, 2, 28))
        self.assertEqual(C.addm(datetime.date(2027, 3, 10), 6), datetime.date(2026, 9, 10))

    def test_lease_balance_counts_payment_days_after_anchor(self):
        f = C.lease_financials(ROWS[0], TODAY)   # 28 Oct, 28 Nov passed after 20 Oct -> 2 payments
        self.assertEqual((f['projected_balance'], f['remaining_payments']), (600.0, 3))
        self.assertEqual(f['monthly_payment'], 200.0)

    def test_lease_estimate_without_snapshot(self):
        f = C.lease_financials(ROWS[3], TODAY)   # Dec 2026 .. May 2027 = 6 months
        self.assertEqual((f['estimated_payments'], f['estimated_scheduled_total']), (6, 303.0))

    def test_balance_never_negative(self):
        c = dict(ROWS[0], balance_snapshot={'as_of': '2025-01-01', 'amount': 100})
        self.assertEqual(C.lease_financials(c, TODAY)['projected_balance'], 0.0)

    def test_bad_payment_rejected(self):
        with self.assertRaises(ValueError):
            C.lease_financials({'monthly_payment': 0}, TODAY)

    def test_load_sorted_and_reminder_months(self):
        rows = C.load(ROWS, TODAY)
        self.assertEqual([r['id'] for r in rows], ['old', 'ins', 'car', 'est'][:0] or [r['id'] for r in sorted(ROWS, key=lambda r: r['end'])])
        car = next(r for r in rows if r['id'] == 'car')
        self.assertEqual((car['months'], car['reminders']), ([6, 3], ['2026-09-10', '2026-12-10']))
        self.assertEqual(next(r for r in rows if r['id'] == 'ins')['months'], [1])
        self.assertEqual(next(r for r in rows if r['id'] == 'old')['percent'], 100)

    def test_md_table(self):
        out = C.md(C.load(ROWS[1:2], TODAY)).split('\n')
        self.assertEqual(len(out), 3)
        self.assertIn('Test insurance', out[2])

    def test_due_reminders_once_and_only_in_window(self):
        rows = C.load(ROWS, TODAY)
        due = C.due_reminders(rows, {}, TODAY)
        keys = sorted(k for k, _, _ in due)
        self.assertEqual(keys, ['car:6', 'ins:1'])          # old ended; car:3 not yet (10 Dec)
        self.assertEqual(C.due_reminders(rows, {'car:6': 'x', 'ins:1': 'x'}, TODAY), [])
        txt = dict((k, t) for k, t, _ in due)
        self.assertEqual(txt['car:6'], 'Contract reminder: Test car lease ends 2027-03-10 (6 months to go) - time to organise a new car.')
        self.assertIn('(1 month to go) - check renewal or switch.', txt['ins:1'])

    def settings(self, **kw): return dict(C.DEFAULTS, **kw)

    def test_run_publishes_twin_without_sending_by_default(self):
        c = Ctx(self.t.name, self.settings(), opts={'assistant_token': 't'})
        self.assertTrue(C.run(c))
        s, a = c.published['sensor.contracts_ih']
        self.assertEqual((s, a['unit_of_measurement']), ('4', 'contracts'))
        self.assertEqual(c.posts, [])

    def test_run_sends_through_assistant_route_and_logs_sent(self):
        c = Ctx(self.t.name, self.settings(remind=True, persona_map={'zed': 'clara'}), opts={'assistant_token': 'tok', 'assistant_url': 'http://x:1/'})
        C.run(c)
        urls = sorted(u for u, _, _ in c.posts)
        self.assertEqual(urls, ['http://x:1/persona/claire/reply', 'http://x:1/persona/clara/reply', 'http://x:1/persona/rob/reply'])
        self.assertTrue(all(h == {'Authorization': 'Bearer tok'} for _, _, h in c.posts))
        self.assertEqual(sorted(self.state.load('sent')), ['car:6', 'ins:1'])
        c2 = Ctx(self.t.name, self.settings(remind=True), opts={'assistant_token': 'tok'})
        C.run(c2)
        self.assertEqual(c2.posts, [])                      # once each

    def test_failed_send_is_retried_later(self):
        c = Ctx(self.t.name, self.settings(remind=True), opts={'assistant_token': 'tok'}, status=500)
        C.run(c)
        self.assertEqual(self.state.load('sent'), {})
        self.assertTrue(any('FAILED' in l for l in c.logs))

    def test_no_token_sends_nothing_and_keeps_pending(self):
        c = Ctx(self.t.name, self.settings(remind=True))
        C.run(c)
        self.assertEqual((c.posts, self.state.load('sent')), ([], {}))

    def test_no_reminders_before_eight(self):
        c = Ctx(self.t.name, self.settings(remind=True), opts={'assistant_token': 'tok'}, now=datetime.datetime(2026, 12, 3, 7, 0))
        C.run(c)
        self.assertEqual(c.posts, [])

    def test_dry_sends_and_saves_nothing(self):
        c = Ctx(self.t.name, self.settings(remind=True), dry=True, opts={'assistant_token': 'tok'})
        C.run(c)
        self.assertEqual((c.posts, c.published, self.state.load('sent')), ([], {}, {}))

    def test_no_data_file_skips(self):
        c = Ctx(self.t.name + '-empty', self.settings())
        self.assertFalse(C.run(c))


if __name__ == '__main__':
    unittest.main()
