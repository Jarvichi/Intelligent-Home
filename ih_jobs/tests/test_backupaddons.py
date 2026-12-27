"""backupaddons job: no change, new add-on, skip list, dry / live, errors, registration. Fakes only."""
import json, os, sys, unittest

APP = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app')
sys.path.insert(0, APP)
from jobs import backupaddons
import main


class Ctx:
    def __init__(self, dry=False, **opts):
        self.dry, self.opts, self.logs, self.states = dry, opts, [], {}

    def log(self, m):
        self.logs.append(m)

    def set_state(self, e, s, a):
        self.states[e] = (s, a)


class Ws:
    def __init__(self, include, all_on=False):
        self.cfg = {'config': {'create_backup': {'include_all_addons': all_on, 'include_addons': include}}}
        self.sent = []

    def __call__(self, ctx, msg):
        if msg['type'] == 'backup/config/info':
            return self.cfg
        self.sent.append(msg)
        return None


SLUGS = ['aaa_one', 'bbb_two', 'abc_playwright-browser', 'abc_ytuner']


def inst(slugs=SLUGS):
    return lambda ctx: sorted(slugs)


class Job(unittest.TestCase):
    def test_up_to_date(self):
        c, w = Ctx(), Ws(['aaa_one', 'bbb_two'])
        self.assertTrue(backupaddons.run(c, inst(), w))
        self.assertEqual(c.states[backupaddons.ENTITY][0], 'ok')
        self.assertEqual(w.sent, [])

    def test_dry_reports_only(self):
        c, w = Ctx(dry=True), Ws(['aaa_one', 'abc_ytuner'])
        backupaddons.run(c, inst(), w)
        s, a = c.states[backupaddons.ENTITY]
        self.assertEqual((s, a['added'], a['removed']), ('would_change', ['bbb_two'], ['abc_ytuner']))
        self.assertEqual(w.sent, [])
        self.assertTrue(any('[DRY]' in m for m in c.logs))

    def test_live_writes(self):
        c, w = Ctx(), Ws(['aaa_one'])
        backupaddons.run(c, inst(), w)
        self.assertEqual(w.sent, [{'type': 'backup/config/update', 'create_backup': {'include_all_addons': False, 'include_addons': ['aaa_one', 'bbb_two']}}])
        self.assertEqual(c.states[backupaddons.ENTITY][0], 'changed')

    def test_custom_skip(self):
        c, w = Ctx(skip_addons='two'), Ws(['aaa_one'])
        backupaddons.run(c, inst(), w)
        self.assertEqual(w.sent[0]['create_backup']['include_addons'], ['aaa_one', 'abc_playwright-browser', 'abc_ytuner'])

    def test_include_all_counts_as_change(self):
        c, w = Ctx(dry=True), Ws([], all_on=True)
        backupaddons.run(c, inst(), w)
        self.assertEqual(c.states[backupaddons.ENTITY][0], 'would_change')

    def test_supervisor_error_or_empty_list_writes_nothing(self):
        def boom(ctx):
            raise RuntimeError('403')
        for fn in (boom, inst([])):
            w = Ws(['aaa_one'])
            with self.assertRaises(RuntimeError):
                backupaddons.run(Ctx(), fn, w)
            self.assertEqual(w.sent, [])

    def test_is_skipped(self):
        self.assertTrue(backupaddons.is_skipped('x_ytuner', ['ytuner']))
        self.assertTrue(backupaddons.is_skipped('x_ytuner', ['x_ytuner']))
        self.assertFalse(backupaddons.is_skipped('x_ytuner2', ['ytuner']))


class Registration(unittest.TestCase):
    def test_registered_and_dry_until_listed(self):
        self.assertIn('backupaddons', main.JOBS)
        self.assertIs(main.RUNNERS['backupaddons'], backupaddons.run)
        opts = dict(mode='live', live_jobs=['backupstore'], old_loops_disabled=True)
        self.assertEqual(main.Module(opts, data='/nonexistent').mode('backupaddons'), 'dry')

    def test_manifest_schedule(self):
        with open(os.path.join(APP, 'manifest.json')) as f:
            sch = {s['job']: s for s in json.load(f)['schedules']}
        self.assertEqual((sch['backupaddons']['kind'], sch['backupaddons']['at'], sch['backupaddons']['tz']), ('daily', '04:30', 'Europe/London'))


if __name__ == '__main__':
    unittest.main()
