"""ih_data parcels topic: Evri sensor reading, none on the way, unavailable (stale), unknown attributes, client scope. No network."""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import hub as H
from ihlib import db as ihdb

NOW = 1_796_731_200.0
TOK = 'client-token-0123456789'


def st(eid, state, **attrs):
    return {'entity_id': eid, 'state': state, 'attributes': attrs, 'last_updated': '2026-12-08T09:00:00+00:00'}


class FakeHA:
    def __init__(self, s): self.s = s
    def get(self, path, timeout=30):
        assert path == 'states'
        return self.s


def hub(states, clients=('clara',), clock=lambda: NOW):
    d = tempfile.mkdtemp()
    o = {'clients': ['clara:' + TOK, 'other:' + TOK + 'x'], 'parcels_clients': list(clients)}
    return H.Hub(ihdb.open(os.path.join(d, 'ih.db'), H.MIGRATIONS), FakeHA(states), o, clock=clock)


class T(unittest.TestCase):
    def test_normal(self):
        h = hub([st('sensor.evri_parcel_one', 'Out for delivery', expected_delivery='2026-12-09', tracking_number='H0123456789', postcode='AB1 2CD'),
                 st('sensor.evri_parcel_two', 'Delivered', last_update='2026-12-07'), st('sensor.other', 'x')])
        s, b = h.get('parcels', {}, 'clara')
        self.assertEqual(s, 200)
        d = b['data']
        self.assertEqual((d['count'], d['on_the_way'], d['sensors']), (2, 1, 2))
        p = d['parcels'][0]
        self.assertEqual((p['status'], p['expected'], p['delivered']), ('Out for delivery', '2026-12-09', False))
        self.assertTrue(d['parcels'][1]['delivered'])
        self.assertNotIn('H0123456789', str(b))
        self.assertNotIn('AB1', str(b))

    def test_none_on_the_way(self):
        s, b = hub([st('sensor.other', '1')]).get('parcels', {}, 'clara')
        self.assertEqual(s, 200)
        self.assertEqual((b['data']['count'], b['data']['parcels']), (0, []))
        self.assertEqual(H.PROVIDERS['parcels'].text(b['data']), 'No parcels on the way.')

    def test_count_sensor_is_not_a_parcel(self):
        d = hub([st('sensor.evri_tracked_parcels', '3')]).get('parcels', {}, 'clara')[1]['data']
        self.assertEqual(d['count'], 0)

    def test_list_sensor(self):
        d = hub([st('sensor.evri_tracked_parcels', '2', parcels=[{'status': 'In transit', 'eta': 'Tue', 'tracking_number': 'X1'}, {'status': 'Delivered'}])]).get('parcels', {}, 'clara')[1]['data']
        self.assertEqual((d['count'], d['on_the_way']), (2, 1))
        self.assertNotIn('X1', str(d))

    def test_unavailable_serves_stale(self):
        good = [st('sensor.evri_a', 'In transit')]
        t = [NOW]
        h = hub(good, clock=lambda: t[0])
        self.assertEqual(h.get('parcels', {}, 'clara')[0], 200)
        h.ha.s = [st('sensor.evri_a', 'unavailable')]
        t[0] = NOW + 600
        s, b = h.get('parcels', {}, 'clara')
        self.assertEqual((s, b['stale']), (200, True))
        t[0] = NOW + 7 * 3600
        self.assertEqual(h.get('parcels', {}, 'clara')[0], 503)

    def test_unknown_attributes(self):
        d = hub([st('sensor.evri_a', 'In transit', weird=['x'], other={'a': 1})]).get('parcels', {}, 'clara')[1]['data']
        self.assertEqual(d['parcels'][0]['expected'], None)

    def test_scope(self):
        h = hub([], clients=())
        self.assertEqual(h.get('parcels', {}, 'clara')[0], 403)
        h = hub([])
        self.assertEqual(h.get('parcels', {}, 'other')[0], 403)
        self.assertEqual(h.get('parcels', {}, 'ingress page')[0], 200)

    def test_on_health_card(self):
        self.assertIn('parcels', H.PROVIDERS)


if __name__ == '__main__':
    unittest.main()
