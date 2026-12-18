"""ih_data octopus_free topic: sessions today, bookable slots with token cost, token balance, unavailable (stale). Fake states, no network."""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import hub as H
from ihlib import db as ihdb

TOK = 'client-token-0123456789'
import datetime
D = datetime.datetime(2026, 12, 18, 12, 30, tzinfo=datetime.timezone.utc)
NOW = D.timestamp()
FREE = 'event.octopus_energy_a_x_octoplus_free_electricity_session_events'
PU = 'event.octopus_energy_a_x_octoplus_power_up_events'
TK = 'sensor.octopus_energy_a_x_octoplus_weekend_happy_hour_tokens'


def st(eid, state, **attrs):
    return {'entity_id': eid, 'state': state, 'attributes': attrs, 'last_updated': '2026-12-18T09:00:00+00:00'}


def ev(i, s, e): return {'id': i, 'start': s, 'end': e, 'duration_in_minutes': 60.0}


class FakeHA:
    def __init__(self, s): self.s = s
    def get(self, path, timeout=30):
        assert path == 'states'
        return self.s


def states(tokens='9', free_state='2026-12-18T00:00:00+00:00'):
    return [st(FREE, free_state, events=[ev('1', '2026-12-13T12:00:00+00:00', '2026-12-13T13:00:00+00:00'),
                                         ev('2', '2026-12-18T12:00:00+00:00', '2026-12-18T13:00:00+00:00'),
                                         ev('3', '2026-12-18T13:00:00+00:00', '2026-12-18T14:00:00+00:00'),
                                         ev('4', '2026-12-20T12:00:00+00:00', '2026-12-20T13:00:00+00:00')]),
            st(PU, '2026-12-18T00:00:00+00:00', available_events=[dict(ev('9', '2026-12-19T12:00:00+00:00', '2026-12-19T13:00:00+00:00'), token_cost=4),
                                                                   dict(ev('10', '2026-12-21T12:00:00+00:00', '2026-12-21T13:00:00+00:00'), token_cost=12)]),
            st(TK, tokens), st('sensor.other', 'x')]


def hub(s):
    d = tempfile.mkdtemp()
    return H.Hub(ihdb.open(os.path.join(d, 'ih.db'), H.MIGRATIONS), FakeHA(s), {'clients': ['clara:' + TOK]}, clock=lambda: NOW)


class T(unittest.TestCase):
    def test_normal(self):
        code, b = hub(states()).get('octopus_free', {}, 'clara')
        self.assertEqual(code, 200)
        d = b['data']
        self.assertEqual([r['start'][11:16] for r in d['today']], ['12:00', '13:00'])
        self.assertEqual([r['live_now'] for r in d['today']], [True, False])
        self.assertTrue(d['live_now'])
        self.assertEqual(len(d['upcoming']), 1)
        self.assertEqual([r['token_cost'] for r in d['bookable']], [4, 12])
        self.assertEqual(d['tokens'], 9)
        self.assertEqual(d['affordable'], [d['bookable'][0]['start']])

    def test_none_today_and_text(self):
        h = hub([st(FREE, 'x', events=[]), st(TK, '0')])
        code, b = h.get('octopus_free', {}, 'clara')
        self.assertEqual((code, b['data']['today'], b['data']['tokens']), (200, [], 0))
        self.assertIn('No free-electricity session today', h.text('octopus_free', b))

    def test_unavailable_is_503_without_last_good(self):
        h = hub([st(FREE, 'unavailable'), st(TK, 'unavailable')])
        self.assertEqual(h.get('octopus_free', {}, 'clara')[0], 503)

    def test_missing_entities_is_503(self):
        self.assertEqual(hub([st('sensor.other', '1')]).get('octopus_free', {}, 'clara')[0], 503)


if __name__ == '__main__':
    unittest.main()
