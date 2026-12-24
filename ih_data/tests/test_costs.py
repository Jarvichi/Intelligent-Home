"""ih_data costs topic: sensor reading, daily rows, rollover, missing sensors, client scope, params. No network."""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import hub as H
from providers import costs as C
from ihlib import db as ihdb

NOW = 1_796_731_200.0   # 2026-12-08 12:00 UTC
TOK = 'client-token-0123456789'


def st(eid, state, unit='GBP'):
    return {'entity_id': eid, 'state': state, 'attributes': {'unit_of_measurement': unit}}


def states(e='1.50', g='0.80', pe='4.00', pg='2.00', heat='0.40'):
    t = 'sensor.octopus_energy_cost_tracker_energy_cost_'
    return [st('sensor.octopus_energy_electricity_m1_x1_current_accumulative_cost', e), st('sensor.octopus_energy_gas_m2_x2_current_accumulative_cost', g),
            st('sensor.octopus_energy_electricity_m1_x1_previous_accumulative_cost', pe), st('sensor.octopus_energy_gas_m2_x2_previous_accumulative_cost', pg),
            st(t + 'electricity_week', '10'), st(t + 'electricity_month', '30'), st(t + 'gas_week', '5'), st(t + 'gas_month', '15'),
            st('sensor.heating_cost_today', heat), st('sensor.other', '9')]


class FakeHA:
    def __init__(self, s): self.s = s
    def get(self, path, timeout=30):
        assert path == 'states'
        return self.s


def hub(clients=('clara',), clock=lambda: NOW):
    d = tempfile.mkdtemp()
    o = {'clients': ['clara:' + TOK, 'other:' + TOK + 'x'], 'costs_clients': list(clients)}
    return H.Hub(ihdb.open(os.path.join(d, 'ih.db'), H.MIGRATIONS), None, o, clock=clock)


class T(unittest.TestCase):
    def test_collect_and_read(self):
        h = hub()
        h.costs.collect(FakeHA(states()), NOW)
        s, b = h.get('costs', {}, 'clara')
        self.assertEqual(s, 200)
        d = b['data']
        self.assertEqual(d['currency'], 'GBP')
        self.assertEqual(d['today'], {'day': '2026-12-08', 'electricity': 1.5, 'gas': 0.8, 'heating': 0.4, 'total': 2.3})
        self.assertEqual(d['week']['total'], 15.0)
        self.assertEqual(d['month']['total'], 45.0)
        self.assertEqual([x['day'] for x in d['days']], ['2026-12-08', '2026-12-07'])
        self.assertEqual(d['days'][1]['total'], 6.0)      # yesterday finished from the previous-day sensors

    def test_unavailable_never_overwrites(self):
        h = hub()
        h.costs.collect(FakeHA(states()), NOW)
        h.costs.collect(FakeHA(states(e='unavailable', g='unknown', heat='x', pe='unavailable')), NOW + 900)
        d = h.get('costs', {}, 'clara')[1]['data']
        self.assertEqual(d['today']['electricity'], 1.5)
        self.assertEqual(d['today']['heating'], 0.4)
        self.assertEqual(d['days'][1]['electricity'], 4.0)

    def test_last_value_wins_and_rollover(self):
        h = hub()
        h.costs.collect(FakeHA(states(e='1.50')), NOW)
        h.costs.collect(FakeHA(states(e='2.25')), NOW + 900)
        nxt = NOW + 86400
        h.costs.collect(FakeHA(states(e='0.10', pe='2.50')), nxt)
        d = h.get('costs', {}, 'clara')[1]['data'] if False else C.get(h.costs, {}, nxt)
        self.assertEqual([x['day'] for x in d['days']], ['2026-12-09', '2026-12-08', '2026-12-07'])
        self.assertEqual(d['days'][1]['electricity'], 2.5)    # the finished "previous" value replaces the last live one
        self.assertEqual(d['today']['electricity'], 0.1)

    def test_tracker_fallback_and_other_unit(self):
        h = hub()
        s = [x for x in states() if 'electricity_m1_x1_current' not in x['entity_id'] and 'gas_m2_x2_current' not in x['entity_id']]
        s.append(st('sensor.octopus_energy_cost_tracker_energy_cost_electricity', '3.10'))
        s.append(st('sensor.octopus_energy_gas_m2_x2_current_accumulative_cost', '90', unit='p'))
        h.costs.collect(FakeHA(s), NOW)
        d = C.get(h.costs, {}, NOW)
        self.assertEqual(d['today']['electricity'], 3.1)
        self.assertIsNone(d['today']['gas'])               # pence are not pounds: skipped, not guessed

    def test_empty_and_params(self):
        h = hub()
        s, b = h.get('costs', {}, 'clara')
        self.assertEqual((s, b['data']['count'], b['data']['today']), (200, 0, None))
        self.assertEqual(h.get('costs', {'days': '0'}, 'clara')[0], 400)
        self.assertEqual(h.get('costs', {'days': '367'}, 'clara')[0], 400)
        self.assertEqual(h.get('costs', {'days': 'x'}, 'clara')[0], 400)
        self.assertEqual(h.get('costs', {'days': '366'}, 'clara')[0], 200)

    def test_days_limit(self):
        h = hub()
        for i in range(5):
            h.costs.collect(FakeHA(states()), NOW + i * 86400)
        d = C.get(h.costs, {'days': '2'}, NOW + 4 * 86400)
        self.assertEqual(d['count'], 2)

    def test_client_scope(self):
        h = hub()
        h.costs.collect(FakeHA(states()), NOW)
        self.assertEqual(h.get('costs', {}, 'other')[0], 403)         # a client not named in costs_clients
        self.assertEqual(h.get('costs', {}, 'clara')[0], 200)
        self.assertEqual(h.get('costs', {}, 'ingress page', count=False)[0], 200)
        self.assertNotIn('data', h.get('costs', {}, 'other')[1])
        self.assertEqual(hub(clients=()).get('costs', {}, 'clara')[0], 403)   # default: nobody

    def test_read_only_no_ha_call_on_read(self):
        h = hub()
        h.costs.collect(FakeHA(states()), NOW)
        self.assertEqual(h.get('costs', {}, 'clara')[0], 200)      # hub has ha=None: reading never calls Home Assistant

    def test_text(self):
        h = hub()
        h.costs.collect(FakeHA(states()), NOW)
        self.assertIn('today: electricity 1.5', h.text('costs', h.get('costs', {}, 'clara')[1]))


if __name__ == '__main__':
    unittest.main()
