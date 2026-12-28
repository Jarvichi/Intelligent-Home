"""House payload builders and the battery stock write. Fictional entities only."""
import os
import sys
import unittest
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import house as H

TODAY = date(2026, 12, 11)


def st(eid, state, **a):
    return {'entity_id': eid, 'state': state, 'attributes': a}


class FakeHA:
    def __init__(self, states):
        self.states, self.calls = states, []

    def get(self, path):
        e = path.split('/', 1)[1]
        if e not in self.states:
            raise RuntimeError('404')
        return self.states[e]

    def call_service(self, d, s, data):
        self.calls.append((d, s, data))


class Heating(unittest.TestCase):
    def test_rooms_and_status(self):
        b = H.index_states([st('climate.lounge', 'heat', current_temperature=17.5, temperature=21, hvac_action='heating', friendly_name='Lounge'),
                            st('climate.study', 'heat', current_temperature=21, temperature=21, hvac_action='idle'),
                            st('climate.hall_nest', 'heat', current_temperature=20, temperature=20),
                            st('climate.bed', 'unavailable'),
                            st('sensor.ih_warmup_lounge', '40'), st('sensor.ih_mould_risk', 'watch')])
        d = H.heating_payload(b, ['nest'])
        by = {r['name']: r for r in d['rooms']}
        self.assertNotIn('Hall Nest', by)
        self.assertEqual(by['Lounge']['status'], 'heating')
        self.assertEqual(by['Lounge']['warmup_min'], 40)
        self.assertEqual(by['Study']['status'], 'ok')
        self.assertEqual(by['Bed']['status'], 'unavailable')
        self.assertEqual(d['mould'], 'watch')
        self.assertEqual(d['summary']['coldest']['name'], 'Lounge')

    def test_race(self):
        race = {'last': {'day': 'Sat', 'start': '16:33', 'rooms': [['Lounge', 12], ['Study', 30], ['Hall', 'open'], ['Bed', 'warm'], ['x', 'bad'], 'junk']},
                'avg': {'Lounge': [15, 4], 'Study': [28, 1]}, 'days': 14}
        r = H.heating_payload(H.index_states([st('sensor.heating_race', 'now', race=race)]))['race']
        self.assertEqual((r['day'], r['start'], r['days']), ('Sat', '16:33', 14))
        self.assertEqual([(x['name'], x['result'], x['minutes'], x['usual']) for x in r['rooms']],
                         [('Lounge', 'done', 12, 15), ('Study', 'done', 30, None), ('Hall', 'open', None, None), ('Bed', 'warm', None, None)])

    def test_race_missing_or_empty(self):
        self.assertIsNone(H.heating_payload({})['race'])
        self.assertIsNone(H.race_payload(H.index_states([st('sensor.heating_race', 'unavailable')])))
        for race in (None, {}, {'last': None}, 'junk', {'last': {'rooms': 5}, 'avg': []}):
            self.assertEqual(H.race_payload(H.index_states([st('sensor.heating_race', 'now', race=race)]))['rooms'], [])

    def test_missing(self):
        self.assertFalse(H.heating_payload({})['available'])
        self.assertFalse(H.heating_payload(H.index_states(None))['available'])


class Where(unittest.TestCase):
    def test_where_answer(self):
        w = H.where_payload({'people': {'a': {'person': 'a', 'home': True, 'room': 'kitchen', 'confidence': 'likely'}, 'b': {'person': 'b', 'home': False}}})
        self.assertEqual(w['source'], 'where')
        self.assertEqual(w['people'][0]['room'], 'kitchen')

    def test_odds_cut_down(self):
        raw = {'people': [{'person': 'a', 'home': True, 'room': 'snug', 'rooms': [{'room': 'hall', 'p': 0.1}, {'room': 'snug', 'p': 1.7}, {'room': '', 'p': 0.5}, {'room': 'x', 'p': 'bad'}], 'moving': {'text': 'to the hall'}}]}
        pe = H.where_payload(raw)['people'][0]
        self.assertEqual(pe['odds'], [{'room': 'snug', 'p': 1.0}, {'room': 'hall', 'p': 0.1}])
        self.assertEqual(pe['moving'], 'to the hall')
        self.assertEqual(H.where_payload({'people': [{'person': 'a', 'home': True}]})['people'][0]['odds'], [])

    def test_story_cut_down_and_sorted(self):
        raw = {'people': [{'person': 'a', 'home': True}], 'story': [
            {'at': 100, 'updated_at': 100, 'kind': 'either', 'text': 'Motion: A or B.'},
            {'at': 100, 'updated_at': 160, 'kind': 'seen', 'text': 'B was in the bedroom, so it was A.', 'was': 'Motion: A or B.'},
            {'at': 'x', 'text': 'bad'}, {'text': ''}, 'junk']}
        st_ = H.where_payload(raw)['story']
        self.assertEqual([x['at'] for x in st_], [160, 100])
        self.assertEqual(st_[0]['was'], 'Motion: A or B.')
        self.assertEqual(H.where_payload({'people': []})['story'], [])
        self.assertEqual(H.where_payload(None, {})['story'], [])

    def test_fallback_person_states(self):
        w = H.where_payload(None, H.index_states([st('person.sam', 'home', friendly_name='Sam')]))
        self.assertEqual(w['source'], 'person')
        self.assertTrue(w['people'][0]['home'])

    def test_nothing(self):
        self.assertFalse(H.where_payload('junk', {})['available'])


class Batteries(unittest.TestCase):
    def test_forecast_and_audit(self):
        fc = {'sensor.a': {'n': 'A', 'p': 80, 'c': '2026-12-20', 'a': 'Hall', 'k': 'door'}, 'sensor.b': {'n': 'B', 'p': 90, 'c': '2027-06-01'}, 'x': 5}
        au = [{'entity': 'input_number.battery_stock_aa', 'type': 'AA', 'status': 'BUY', 'buy': '2'}, {'entity': 'sensor.evil', 'type': 'X'}]
        d = H.battery_payload(fc, [{'line': ' swapped '}], TODAY, au)
        self.assertTrue(d['forecast'][0]['due'])
        self.assertFalse(d['forecast'][1]['due'])
        self.assertEqual(len(d['audit']), 1)
        self.assertEqual(d['swap_log'], ['swapped'])

    def test_garbage(self):
        self.assertFalse(H.battery_payload(None, 3, TODAY)['available'])


class Stock(unittest.TestCase):
    def ha(self, v='3', mx=10):
        return FakeHA({'input_number.battery_stock_aa': st('input_number.battery_stock_aa', v, max=mx)})

    def test_up_down_clamp(self):
        h = self.ha()
        self.assertEqual(H.stock_change({'type': 'aa', 'delta': 1}, h), (200, {'ok': True, 'type': 'aa', 'stock': 4}))
        self.assertEqual(H.stock_change({'type': 'aa', 'delta': -50}, h)[1]['stock'], 0)
        self.assertEqual(H.stock_change({'type': 'aa', 'delta': 50}, h)[1]['stock'], 10)
        self.assertEqual(h.calls[0][2]['entity_id'], 'input_number.battery_stock_aa')

    def test_rejects(self):
        h = self.ha()
        for body in ({'type': 'light.x', 'delta': 1}, {'type': 'aa', 'delta': 0}, {'type': 'aa', 'delta': 51}, {'type': 'aa', 'delta': True}, {'type': 'aa', 'delta': '1'}, None, {'type': '../x', 'delta': 1}):
            self.assertEqual(H.stock_change(body, h)[0], 400)
        self.assertEqual(h.calls, [])

    def test_unknown_and_ha_down(self):
        self.assertEqual(H.stock_change({'type': 'zz', 'delta': 1}, self.ha())[0], 502)
        self.assertEqual(H.stock_change({'type': 'aa', 'delta': 1}, self.ha('unknown'))[0], 404)


class SecurityEnergyNetworks(unittest.TestCase):
    def test_security(self):
        b = H.index_states([st('lock.front', 'unlocked'), st('binary_sensor.win', 'on', device_class='window'), st('binary_sensor.m', 'on', device_class='motion')])
        d = H.security_payload(b)
        self.assertEqual((d['summary']['unlocked'], d['summary']['open'], d['summary']['contacts']), (1, 1, 1))

    def test_energy(self):
        m = 'sensor.octopus_energy_electricity_abc_123_'
        d = H.energy_payload(H.index_states([st(m + 'current_demand', '350'), st(m + 'current_rate', '0.3'), st('sensor.heating_cost_today', '6.7'), st('sensor.p', '9', device_class='power')]))
        self.assertTrue(d['available'])
        self.assertEqual(d['power'][0]['value'], 350)
        self.assertEqual([g['title'] for g in d['groups']], ['Electricity now', 'Running costs'])
        self.assertFalse(H.energy_payload(H.index_states([st('sensor.p', '9')]))['available'])

    def test_car_left_out(self):
        d = H.security_payload(H.index_states([st('lock.t_roc', 'unlocked', friendly_name='T-Roc Central Locking'), st('lock.k', 'locked')]))
        self.assertEqual(d['summary']['locks'], 1)

    def test_person_stale_tracker(self):
        from datetime import datetime, timezone
        now = datetime(2026, 12, 11, 14, 0, tzinfo=timezone.utc)
        by = H.index_states([st('person.r', 'home', friendly_name='Jo', device_trackers=['device_tracker.p']),
                             {'entity_id': 'device_tracker.p', 'state': 'home', 'attributes': {}, 'last_reported': '2026-12-11T10:10:00+00:00'}])
        d = H.where_payload(None, by, now)
        self.assertIsNone(d['people'][0]['home'])
        by['device_tracker.p']['last_reported'] = '2026-12-11T13:30:00+00:00'
        self.assertTrue(H.where_payload(None, by, now)['people'][0]['home'])

    def test_wifi_matter_thread(self):
        by = H.index_states([st('sensor.hall_internet_status', 'online', friendly_name='Hall Internet status'), st('sensor.k_internet_status', 'offline', friendly_name='Kitchen Internet status'),
                             st('sensor.dining_room_tp_link_router_total_clients', '44')])
        d = H.networks_payload(by, None, {'matter': [{'name': 'Button', 'online': True}, {'name': 'Dial', 'online': False}], 'thread': [{'network_name': 'Home', 'channel': 25, 'preferred': True}]})
        self.assertEqual((len(d['wifi']['nodes']), d['wifi']['offline'], d['wifi']['clients']['total']), (2, ['Kitchen'], 44))
        self.assertEqual((d['matter']['count'], d['matter']['offline']), (2, ['Dial']))
        self.assertEqual(d['thread']['networks'][0]['channel'], 25)

    def test_networks_zha(self):
        d = H.networks_payload({}, [{'name': 'Coord', 'device_type': 'Coordinator', 'lqi': 255, 'available': True}, {'name': 'TRV', 'device_type': 'EndDevice', 'lqi': 60, 'available': True}, {'name': 'Gone', 'device_type': 'Router', 'lqi': 0, 'available': False, 'ieee': 'x'}])
        self.assertEqual((d['zigbee']['count'], len(d['zigbee']['offline'])), (2, 1))

    def test_networks(self):
        d = H.networks_payload(H.index_states([st('sensor.z1', '1', linkquality=120), st('sensor.z2', 'unavailable', linkquality=0)]))
        self.assertEqual(d['zigbee']['count'], 2)
        self.assertEqual(len(d['zigbee']['offline']), 1)
        self.assertFalse(H.networks_payload({})['available'])


class Registry(unittest.TestCase):
    def test_build_all_and_isolation(self):
        out = H.build_all({}, None, TODAY, [])
        slugs = [t['slug'] for t in out['tabs']]
        self.assertEqual(slugs[0], 'status')
        for s in ('heating', 'where', 'batteries', 'security', 'energy', 'networks'):
            self.assertIn(s, slugs)
            self.assertFalse(out['data'][s]['available'])
        self.assertTrue(out['data']['status']['issues'])

    def test_one_entry_adds_a_tab_and_a_broken_one_is_contained(self):
        tabs = H.TABS + [{'slug': 'boom', 'title': 'Boom', 'icon': 'mdi:x', 'build': lambda c: 1 / 0}]
        out = H.build_all({}, None, TODAY, [], tabs)
        self.assertIn('boom', [t['slug'] for t in out['tabs']])
        self.assertFalse(out['data']['boom']['available'])
        self.assertIn('data', out)


class Server(unittest.TestCase):
    def test_load_all_ha_down(self):
        import ui_server

        class Bad:
            def get(self, p):
                raise RuntimeError('down')
        out = ui_server.load_all(Bad(), {}, TODAY, where={})
        self.assertFalse(out['ha_ok'])


if __name__ == '__main__':
    unittest.main()

