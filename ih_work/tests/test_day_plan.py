import os, sys, unittest
from datetime import date, datetime, timedelta, timezone
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import day_plan as D

TZ = timezone(timedelta(hours=0))
NOW = datetime(2026, 12, 3, 12, 0, tzinfo=TZ)


def auto(alias, at, state='on', last=None, weekday=None, actions=None, aid='x'):
    cfg = {'id': aid, 'alias': alias, 'triggers': [{'trigger': 'time', 'at': at}], 'actions': actions or [{'action': 'light.turn_on'}]}
    if weekday:
        cfg['conditions'] = [{'condition': 'time', 'weekday': weekday}]
    return {'entity_id': 'automation.' + aid, 'state': state, 'last_triggered': last, 'config': cfg}


class DayPlan(unittest.TestCase):
    def rows(self, autos=(), tasks=(), items=(), att=None, ok=None):
        return D.build(list(autos), list(tasks), list(items), att, ok, NOW, ('Pat', 'Sam'))

    def test_time_trigger_and_done_mark(self):
        r = self.rows([auto('Morning', '07:30:00', last=datetime(2026, 12, 3, 7, 31, tzinfo=TZ)),
                       auto('Evening', ['18:00', 'sensor.late'])])['rows']
        by = {(x['what'], x['time']): x for x in r}
        self.assertTrue(by[('Morning', '07:30')]['done'])
        self.assertFalse(by[('Evening', '18:00')]['done'])
        self.assertIn(('Evening', ''), by)   # entity-based time has no clock time

    def test_yesterday_run_is_not_done(self):
        r = self.rows([auto('A', '07:30', last=datetime(2026, 12, 2, 7, 31, tzinfo=TZ))])['rows']
        self.assertFalse([x for x in r if x['what'] == 'A'][0]['done'])

    def test_off_weekday_and_dated_alias_skipped(self):
        r = self.rows([auto('Mon only', '08:00', weekday=['mon']), auto('Thu ok', '08:00', weekday=['thu']),
                       auto('One-off 4 Dec', '09:00'), auto('One-off 3 Dec', '09:00'), auto('Off', '10:00', state='off')])['rows']
        names = {x['what'] for x in r}
        self.assertIn('Thu ok', names); self.assertIn('One-off 3 Dec', names)
        self.assertFalse(names & {'Mon only', 'One-off 4 Dec', 'Off'})

    def test_message_kind_and_who(self):
        r = self.rows([auto('Tell Sam', '08:00', actions=[{'action': 'notify.mobile'}])])['rows']
        x = [y for y in r if y['what'] == 'Tell Sam'][0]
        self.assertEqual((x['kind'], x['who']), ('message', 'Sam'))

    def test_tasks_due_today_overdue_and_future(self):
        t = [dict(id=1, title='today', due='2026-12-03', stage='planning'), dict(id=2, title='old open', due='2026-12-01', stage='approved'),
             dict(id=3, title='old done', due='2026-12-01', stage='done'), dict(id=4, title='later', due='2026-12-09', stage='planning'),
             dict(id=5, title='done today', due='2026-12-03', stage='done')]
        r = {x['what'][:2]: x for x in self.rows(tasks=t)['rows'] if x['kind'] == 'check'}
        self.assertEqual(set(r), {'#1', '#2', '#5'})
        self.assertTrue(r['#5']['done']); self.assertFalse(r['#1']['done']); self.assertIn('overdue', r['#2']['what'])

    def test_backup_and_overnight(self):
        r = self.rows(att=datetime(2026, 12, 3, 5, 16, tzinfo=TZ), ok=datetime(2026, 12, 3, 5, 30, tzinfo=TZ),
                      items=[{'status': 'done', 'finished_at': '2026-12-03T02:10:00+00:00'}, {'status': 'done', 'finished_at': '2026-12-03T14:00:00+00:00'}])['rows']
        b = [x for x in r if x['kind'] == 'backup'][0]; o = [x for x in r if x['kind'] == 'overnight'][0]
        self.assertTrue(b['done']); self.assertEqual(b['time'], '05:16')
        self.assertIn('1 job', o['what'])

    def test_nothing_ran_yet(self):
        r = self.rows()['rows']
        self.assertFalse(any(x['done'] for x in r)); self.assertEqual(len(r), 2)

    def test_sorted_untimed_last(self):
        r = self.rows([auto('Z', 'sensor.s'), auto('A', '23:00')])['rows']
        self.assertEqual(r[-1]['what'], 'Z')


class Fetch(unittest.TestCase):
    def test_fetch_all_with_fakes(self):
        class HA:
            def get(self, p, timeout=30):
                if p == 'states':
                    return [{'entity_id': 'automation.a', 'state': 'on', 'attributes': {'id': 'aid1', 'last_triggered': '2026-12-03T07:31:00+00:00'}}]
                if p.endswith('aid1'):
                    return {'id': 'aid1', 'alias': 'Morning', 'triggers': [{'trigger': 'time', 'at': '07:30:00'}], 'actions': []}
                raise OSError
            def state(self, e):
                return '2026-12-03T05:30:00+00:00' if 'last_' in e else None
        D._cfg_cache.clear()
        out = D.fetch_all(HA(), lambda: (_ for _ in ()).throw(OSError()), [], TZ, clock=lambda: NOW.timestamp())
        self.assertTrue([x for x in out['rows'] if x['what'] == 'Morning'][0]['done'])
        self.assertEqual(out['count'], len(out['rows']))


if __name__ == '__main__':
    unittest.main()
