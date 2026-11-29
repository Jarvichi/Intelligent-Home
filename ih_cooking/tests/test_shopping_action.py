"""Shopping action with fake Shopping add-on, fake HA and fake Discord; placeholder data only."""
import json, pathlib, sys, tempfile, time, types, unittest
from unittest import mock
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'app'))
import shoppingaction as sa
import main


class Fake:
    def __init__(self, code=200, body=None, boom=False):
        self.code, self.body, self.boom, self.calls = code, body or {}, boom, []
    def post(self, path, body):
        self.calls.append((path, body))
        if self.boom: raise TimeoutError('x')
        return self.code, self.body


def store(tmp, live=True, groups_on=True):
    d = pathlib.Path(tmp); (d / 'recipes').mkdir()
    (d / 'recipes' / 'example.json').write_text(json.dumps({'title': 'Example', 'name': 'Example', 'shopping': ['Example item']}))
    (d / 'staples.json').write_text(json.dumps({'groups': {'usual': {'name': 'Usual', 'items': ['Example staple']}}}))
    (d / 'mealplan.json').write_text(json.dumps({'mon': 'example', 'tue': 'Freestyle'}))
    opts = {'shopping_url': 'http://x', 'shopping_token': 't', 'shopping_apply_live': live, 'ha_token': 'h', 'ha_url': 'http://ha',
            'shopping_list_entity': 'todo.shopping_list', 'manage_plan': False, 'plan_entity_prefix': '',
            'cook': {'discord_token': 'd', 'owner_dm': '1'}}
    return types.SimpleNamespace(data=str(d), opts=opts, opener=None, plan=lambda: ({'mon': 'example', 'tue': 'Freestyle'}, 'file'))


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        sa._UNCLEAR['on'] = False
        self.old = time.time() - 3 * 3600
        p = mock.patch.object(sa.cookengine, 'HAClient'); self.ha = p.start(); self.addCleanup(p.stop)
        self.set_changed(self.old)
        p = mock.patch.object(sa.cookengine, 'DiscordClient'); self.dc = p.start(); self.addCleanup(p.stop)

    def set_changed(self, ts):
        import datetime
        self.ha.return_value.call.return_value = {'last_changed': datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).isoformat()}

    def run_with(self, fake, fn, *a):
        with mock.patch.object(sa, '_client', return_value=fake):
            return fn(*a)

    def test_preview_ok_and_groups_sent(self):
        st = store(self.tmp.name); f = Fake(body={'add': ['Example item'], 'skipped': [], 'revision': 'r1'})
        code, r = self.run_with(f, sa.preview, st)
        self.assertEqual(code, 200); self.assertEqual(f.calls[0], ('/meal/preview', {'groups': ['usual'], 'include_completed': False}))
        self.assertEqual(r['recipes'], ['Example']); self.assertFalse(r['frozen'])

    def test_preview_not_configured(self):
        st = store(self.tmp.name); st.opts['shopping_url'] = ''
        self.assertEqual(sa.preview(st)[0], 503)

    def test_apply_dry_sends_nothing(self):
        st = store(self.tmp.name, live=False); f = Fake()
        code, r = self.run_with(f, sa.apply, st, {'revision': 'r1'})
        self.assertTrue(r['dry_run']); self.assertEqual(f.calls, []); self.dc.assert_not_called()

    def test_apply_frozen_within_two_hours(self):
        st = store(self.tmp.name); self.set_changed(time.time() - 600); f = Fake()
        code, r = self.run_with(f, sa.apply, st, {'revision': 'r1'})
        self.assertEqual(code, 409); self.assertTrue(r['frozen']); self.assertEqual(f.calls, [])

    def test_apply_ok_sends_notice_once(self):
        st = store(self.tmp.name); f = Fake(body={'ok': True, 'added': 2, 'ledger_recorded': True})
        code, r = self.run_with(f, sa.apply, st, {'revision': 'r1'})
        self.assertEqual((code, r['added'], r['notice_sent']), (200, 2, True)); self.assertEqual(len(f.calls), 1)
        text = self.dc.return_value.dm.call_args[0][1]
        self.assertTrue(text.startswith('🛒 **Shopping for the week**')); self.assertIn('**Meals** (Example)', text)
        self.assertIn('- Example staple', text); self.assertTrue(text.endswith('Shopping list._'))

    def test_timeout_is_unclear_not_retried_and_blocks_next(self):
        st = store(self.tmp.name); f = Fake(boom=True)
        code, r = self.run_with(f, sa.apply, st, {'revision': 'r1'})
        self.assertTrue(r['uncertain']); self.assertEqual(len(f.calls), 1); self.dc.return_value.dm.assert_not_called()
        code, r = self.run_with(Fake(body={'ok': True}), sa.apply, st, {'revision': 'r1'})
        self.assertEqual(code, 409); self.assertTrue(r['uncertain'])

    def test_uncertain_add_from_shopping_blocks_and_no_notice(self):
        st = store(self.tmp.name); f = Fake(502, {'ok': False, 'uncertain': True, 'added': 1, 'reason': 'add_unconfirmed'})
        code, r = self.run_with(f, sa.apply, st, {'revision': 'r1'})
        self.assertTrue(r['uncertain']); self.dc.return_value.dm.assert_not_called(); self.assertTrue(sa._UNCLEAR['on'])

    def test_plan_changed_is_clear_failure_no_notice(self):
        st = store(self.tmp.name); f = Fake(502, {'ok': False, 'uncertain': False, 'added': 0, 'reason': 'plan_changed'})
        code, r = self.run_with(f, sa.apply, st, {'revision': 'r1'})
        self.assertFalse(r.get('uncertain')); self.assertFalse(sa._UNCLEAR['on']); self.dc.return_value.dm.assert_not_called()

    def test_revision_required(self):
        self.assertEqual(sa.apply(store(self.tmp.name), {})[0], 422)

    def test_unknown_list_time_holds(self):
        st = store(self.tmp.name); self.ha.return_value.call.side_effect = OSError()
        code, r = self.run_with(Fake(), sa.apply, st, {'revision': 'r1'})
        self.assertEqual(code, 409)

    def test_routes_exist(self):
        st = store(self.tmp.name); st.opts['shopping_url'] = ''
        self.assertEqual(main.ingress_api(st, 'POST', '/shopping/preview', {})[0], 503)
        self.assertEqual(main.ingress_api(st, 'POST', '/shopping/apply', {'revision': 'x'})[0], 503)


if __name__ == '__main__':
    unittest.main()
