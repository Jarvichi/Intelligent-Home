"""backupaddons job: no change, new add-on, skipped add-on, write off / on, dry, Supervisor error. Fakes only."""
import os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
from jobs import backupaddons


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


class T(unittest.TestCase):
    def test_up_to_date(self):
        c, w = Ctx(write_enabled=True), Ws(['aaa_one', 'bbb_two'])
        self.assertTrue(backupaddons.run(c, inst(), w))
        self.assertEqual(c.states[backupaddons.ENTITY][0], 'ok')
        self.assertEqual(w.sent, [])

    def test_new_addon_report_only(self):
        c, w = Ctx(write_enabled=False), Ws(['aaa_one'])
        backupaddons.run(c, inst(), w)
        s, a = c.states[backupaddons.ENTITY]
        self.assertEqual((s, a['added'], a['removed']), ('would_change', ['bbb_two'], []))
        self.assertEqual(w.sent, [])

    def test_skipped_left_out_and_removed(self):
        c, w = Ctx(write_enabled=False), Ws(['aaa_one', 'bbb_two', 'abc_ytuner'])
        backupaddons.run(c, inst(), w)
        self.assertEqual(c.states[backupaddons.ENTITY][1]['removed'], ['abc_ytuner'])

    def test_custom_skip_option(self):
        c, w = Ctx(write_enabled=True, skip_addons='two'), Ws(['aaa_one', 'bbb_two'])
        backupaddons.run(c, inst(), w)
        self.assertEqual(w.sent[0]['create_backup']['include_addons'], ['aaa_one', 'abc_playwright-browser', 'abc_ytuner'])

    def test_write_on_live(self):
        c, w = Ctx(write_enabled=True), Ws(['aaa_one'])
        backupaddons.run(c, inst(), w)
        self.assertEqual(w.sent, [{'type': 'backup/config/update', 'create_backup': {'include_all_addons': False, 'include_addons': ['aaa_one', 'bbb_two']}}])
        self.assertEqual(c.states[backupaddons.ENTITY][0], 'changed')

    def test_write_on_but_dry(self):
        c, w = Ctx(dry=True, write_enabled=True), Ws(['aaa_one'])
        backupaddons.run(c, inst(), w)
        self.assertEqual(w.sent, [])
        self.assertTrue(any('[DRY]' in m for m in c.logs))

    def test_include_all_counts_as_change(self):
        c, w = Ctx(write_enabled=False), Ws([], all_on=True)
        backupaddons.run(c, inst(), w)
        self.assertEqual(c.states[backupaddons.ENTITY][0], 'would_change')

    def test_supervisor_error_raises_and_writes_nothing(self):
        def boom(ctx):
            raise RuntimeError('403')
        c, w = Ctx(write_enabled=True), Ws(['aaa_one'])
        with self.assertRaises(RuntimeError):
            backupaddons.run(c, boom, w)
        self.assertEqual(w.sent, [])

    def test_is_skipped(self):
        self.assertTrue(backupaddons.is_skipped('x_ytuner', ['ytuner']))
        self.assertTrue(backupaddons.is_skipped('x_ytuner', ['x_ytuner']))
        self.assertFalse(backupaddons.is_skipped('x_ytuner2', ['ytuner']))


if __name__ == '__main__':
    unittest.main()
