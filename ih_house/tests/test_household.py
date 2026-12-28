"""Bedtime check, away-motion warning and the fixed household actions (including a non-admin user)."""
import json
import os
import sys
import threading
import unittest
import urllib.error
import urllib.request
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import house as H
import household as B
import ui_server as U


def st(eid, state, **attrs):
    return {'entity_id': eid, 'state': state, 'attributes': attrs}


class FakeHA:
    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    def call_service(self, *a):
        if self.fail:
            raise RuntimeError('down')
        self.calls.append(a)


class Payload(unittest.TestCase):
    def test_check(self):
        b = H.index_states([st(B.CHECK_SENSOR, '22:00', lights='Downstairs: Hall', doors='', alarm='Not set', media='', plugs='', oven='', bins='', fire=False)])
        d = B.bedtime_payload(b, date(2026, 12, 28))
        rows = {r['name']: r for r in d['checks']}
        self.assertFalse(rows['Lights']['ok'])
        self.assertEqual(rows['Doors'], {'name': 'Doors', 'ok': True, 'text': 'Shut and locked'})
        self.assertFalse(d['fire'])
        self.assertFalse(d['controls']['lock_up']['available'])

    def test_missing(self):
        d = B.bedtime_payload({}, date(2026, 12, 28))
        self.assertFalse(d['available'])
        self.assertEqual(d['checks'], [])

    def test_halloween_season(self):
        off, on = H.index_states([st(B.HALLOWEEN, 'off')]), H.index_states([st(B.HALLOWEEN, 'on')])
        show = lambda b, day: B.bedtime_payload(b, day)['controls']['halloween']['available']
        self.assertFalse(show(off, date(2026, 12, 28)))
        self.assertTrue(show(off, date(2026, 10, 3)))
        self.assertTrue(show(off, date(2026, 11, 1)))
        self.assertTrue(show(on, date(2026, 12, 28)))

    def test_away(self):
        b = H.index_states([st(B.AWAY_FLAG, 'on'), st(B.AWAY_LOG, 'hall@12-27 14:05,bad,attic@12-27 14:06')])
        self.assertEqual(H.security_payload(b)['away'], [{'room': 'Hall', 'when': '12-27 14:05'}])
        b[B.AWAY_FLAG]['state'] = 'off'
        self.assertEqual(H.security_payload(b)['away'], [])

    def test_away_not_on_kindle(self):
        out = U.kindle_payload({'ha_ok': True, 'data': {'security': {'away': [{'room': 'Hall'}], 'locks': []}, 'bedtime': {}}})
        self.assertEqual(out['data'], {'security': {'locks': []}})


class Actions(unittest.TestCase):
    def test_fixed_list(self):
        ha = FakeHA()
        for body in (None, {}, {'action': 'light.turn_on'}, {'action': ['lock_up']}, {'action': 'lock_up'}, {'action': 'alarm_night', 'confirm': 'yes'},
                     {'action': 'wake_time', 'value': '25:00'}, {'action': 'wake_time', 'value': '07:00\n'}):
            self.assertEqual(B.run_action(body, ha)[0], 400, body)
        self.assertEqual(ha.calls, [])

    def test_client_cannot_choose_entity(self):
        ha = FakeHA()
        B.run_action({'action': 'halloween_on', 'entity_id': 'lock.x', 'service': 'unlock'}, ha)
        B.run_action({'action': 'wake_time', 'value': '06:45'}, ha)
        B.run_action({'action': 'alarm_night', 'confirm': True}, ha)
        self.assertEqual(ha.calls, [('input_boolean', 'turn_on', {'entity_id': B.HALLOWEEN}),
                                    ('input_datetime', 'set_datetime', {'entity_id': B.WAKE_TIME, 'time': '06:45:00'}),
                                    ('alarm_control_panel', 'alarm_arm_home', {'entity_id': B.ALARM})])
        self.assertNotIn('time', B.ACTIONS['wake_time'][2])

    def test_ha_down(self):
        self.assertEqual(B.run_action({'action': 'pause_ads'}, FakeHA(fail=True))[0], 502)


class Server(unittest.TestCase):
    def setUp(self):
        self.ha, self.old = FakeHA(), (U.PEER, U.get_ha, dict(U._admins))
        U.PEER, U.get_ha = '127.0.0.1', lambda: self.ha
        U._admins.update(t=9e12, ids=frozenset({'adm'}))
        self.srv = U.make_server(0, '127.0.0.1')
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        U.PEER, U.get_ha = self.old[:2]
        U._admins.update(self.old[2])

    def post(self, path, body, user='fam', typ='application/json'):
        head = {'Content-Type': typ}
        if user:
            head[U.USER_HEADER] = user
        req = urllib.request.Request('http://127.0.0.1:%d%s' % (self.srv.server_port, path), data=json.dumps(body).encode(), headers=head)
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status
        except urllib.error.HTTPError as e:
            e.close()
            return e.code

    def test_non_admin_can_act(self):
        self.assertEqual(self.post('/api/action', {'action': 'lock_up', 'confirm': True}), 200)
        self.assertEqual(self.ha.calls, [('script', 'turn_on', {'entity_id': B.LOCK_SCRIPT})])

    def test_non_admin_cannot_do_admin_writes(self):
        self.assertEqual(self.post('/api/battery/stock', {'type': 'aa', 'delta': 1}), 403)
        self.assertEqual(self.post('/api/floorplan', {'plan': {}}), 403)
        self.assertEqual(self.ha.calls, [])

    def test_refused(self):
        self.assertEqual(self.post('/api/action', {'action': 'pause_ads'}, user=None), 403)
        self.assertEqual(self.post('/api/action', {'action': 'pause_ads'}, typ='text/plain'), 400)
        U.PEER = '172.30.32.2'
        self.assertEqual(self.post('/api/action', {'action': 'pause_ads'}), 403)
        self.assertEqual(self.ha.calls, [])


if __name__ == '__main__':
    unittest.main()
