import io
import json
import os
import sys
import unittest
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import appliances
import house
import ui_server as U

NOW = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
D, O = 'abc123', 'make_oven_1'
OP = 'BSH.Common.EnumType.OperationState.'


def st(eid, state):
    return {'entity_id': eid, 'state': state, 'attributes': {}}


def states(dish='Run', oven='Inactive'):
    s = '_bsh_common_status_'
    return house.index_states([
        st('sensor.%s%soperationstate' % (D, s), OP + dish), st('binary_sensor.%s_dishcare_dishwasher_option_extradry' % D, 'off'),
        st('sensor.%s_active_program' % D, 'Dishcare.Dishwasher.Program.Eco50'), st('binary_sensor.%s%sdoorstate' % (D, s), 'off'),
        st('sensor.%s_bsh_common_option_programprogress' % D, '33'),
        st('sensor.%s_bsh_common_option_remainingprogramtime' % D, '2026-01-01T13:30:00+00:00'),
        st('sensor.%s%soperationstate' % (O, s), OP + oven), st('sensor.%s_cooking_oven_status_currentcavitytemperature' % O, '194'),
        st('number.%s_cooking_oven_option_setpointtemperature' % O, 'unavailable'), st('binary_sensor.%s%sdoorstate' % (O, s), 'on'),
        st('sensor.washer' + s + 'operationstate', OP + 'Run'), st('script.overnight_wash', 'off')])


class Cards(unittest.TestCase):
    def test_running_and_idle(self):
        d = appliances.payload(states(), NOW)
        dish, oven = d['cards']
        self.assertEqual([dish[k] for k in ('state', 'program', 'progress', 'left_min', 'door')], ['Run', 'Eco 50', 33, 90, 'Closed'])
        self.assertEqual([oven[k] for k in ('state', 'left_min', 'door', 'temp', 'target')], ['Inactive', None, 'Open', 194, None])
        self.assertTrue(d['wash'])

    def test_stale_values_hidden_when_not_running(self):
        dish = appliances.payload(states(dish='Finished'), NOW)['cards'][0]
        self.assertEqual([dish['program'], dish['progress'], dish['left_min']], [None, None, None])

    def test_delayed_start_and_nothing_found(self):
        self.assertEqual(appliances.payload(states(dish='DelayedStart'), NOW)['cards'][0]['state'], 'Delayed start')
        self.assertEqual(appliances.payload({}, NOW), {'cards': [], 'wash': False})
        self.assertTrue(house.energy_payload(states(), {}, NOW)['available'])


class Ha:
    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    def call_service(self, *a):
        if self.fail:
            raise OSError
        self.calls.append(a)


class Wash(unittest.TestCase):
    def test_fixed_action(self):
        ha = Ha()
        self.assertEqual(appliances.start_wash({'confirm': True, 'script': 'other'}, ha)[0], 200)
        self.assertEqual(ha.calls, [('script', 'overnight_wash')])
        for bad in ({}, {'confirm': 'yes'}, None, []):
            self.assertEqual(appliances.start_wash(bad, ha)[0], 400)
        self.assertEqual(len(ha.calls), 1)
        self.assertEqual(appliances.start_wash({'confirm': True}, Ha(fail=True))[0], 502)

    def post(self, user, ha, peer=U.PEER):
        body = json.dumps({'confirm': True}).encode()
        h = U.Handler.__new__(U.Handler)
        h.client_address, h.path, h.rfile = (peer, 1), '/api/overnight_wash', io.BytesIO(body)
        h.headers = {'Content-Length': str(len(body)), U.USER_HEADER: user}
        got = []
        h.reply = lambda code, *a: got.append(code)
        h.send_error = lambda code, *a: got.append(code)
        old, U.get_ha = U.get_ha, lambda: ha
        try:
            h.do_POST()
        finally:
            U.get_ha = old
        return got[0]

    def test_admin_only(self):
        U._admins.update(t=__import__('time').time(), ids=frozenset({'adm'}))
        try:
            ha = Ha()
            self.assertEqual(self.post('fam', ha), 403)
            self.assertEqual(self.post('', ha), 403)
            self.assertEqual(self.post('adm', ha, peer='10.0.0.9'), 403)
            self.assertEqual(ha.calls, [])
            self.assertEqual(self.post('adm', ha), 200)
            self.assertEqual(ha.calls, [('script', 'overnight_wash')])
        finally:
            U._admins.update(t=0.0, ids=frozenset())


if __name__ == '__main__':
    unittest.main()
