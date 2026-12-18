"""ih_data octopus topic: entities found by name, slots, booked count, usage profile, no entities, no history. No network."""
import os, sys, tempfile, unittest
from datetime import datetime, timezone
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import hub as H
from ihlib import db as ihdb
from providers import octopus as O

NOW = 1_796_731_200.0   # 2026-12-08 12:00 UTC (a Tuesday)
TOK = 'client-token-0123456789'
TOKEN_ID = 'sensor.octopus_energy_acct1_octoplus_weekend_happy_hour_tokens'
EVENT_ID = 'event.octopus_energy_acct1_octoplus_power_up_events'
FREE_ID = 'event.octopus_energy_acct1_octoplus_free_electricity_session_events'
STAT = 'octopus_energy:electricity_meter1_previous_accumulative_consumption'


def iso(h):
    return datetime.fromtimestamp(NOW + h * 3600, timezone.utc).isoformat()


class FakeHA:
    def __init__(self, tokens='6', avail=None, booked=None, entities=True, stats=True, free=None, only_free=False):
        self.entities, self.stats = entities, stats
        self.s = {TOKEN_ID: {'entity_id': TOKEN_ID, 'state': tokens, 'attributes': {}},
                  EVENT_ID: {'entity_id': EVENT_ID, 'state': 'x', 'attributes': {'available_events': avail or [], 'events': booked or []}}}
        if free is not None:
            self.s[FREE_ID] = {'entity_id': FREE_ID, 'state': 'x', 'attributes': {'events': free}}
        if only_free:
            del self.s[TOKEN_ID], self.s[EVENT_ID]

    def get(self, path, timeout=30):
        if path == 'states':
            return list(self.s.values()) if self.entities else [{'entity_id': 'light.x', 'state': 'on'}]
        if path == 'config':
            return {'time_zone': 'Europe/London'}
        return self.s[path.split('/', 1)[1]]

    def ws(self, msg):
        if not self.stats:
            raise OSError('down')
        if msg['type'] == 'recorder/list_statistic_ids':
            return [{'statistic_id': STAT}, {'statistic_id': 'sensor.other'}]
        rows = [{'start': (NOW - 7 * 86400) * 1000, 'change': 0.5}, {'start': (NOW - 14 * 86400) * 1000, 'change': 1.5},
                {'start': (NOW - 100 * 86400) * 1000, 'change': 9.0}, {'start': (NOW - 3600) * 1000, 'change': -1}]
        return {STAT: rows}


def hub(ha):
    d = tempfile.mkdtemp()
    return H.Hub(ihdb.open(os.path.join(d, 'ih.db'), H.MIGRATIONS), ha, {'clients': ['jobs:' + TOK]}, clock=lambda: NOW)


class T(unittest.TestCase):
    def test_facts(self):
        slots = [{'code': 'A', 'start': iso(30), 'end': iso(31), 'token_cost': 2}, {'code': 'B', 'start': iso(31), 'end': iso(32)},
                 {'code': 'OLD', 'start': iso(-5), 'end': iso(-4), 'token_cost': 2}, {'code': '', 'start': iso(40), 'end': iso(41)},
                 {'code': 'BAD', 'start': 'nope', 'end': iso(41)}]
        h = hub(FakeHA(avail=slots, booked=[{'end': iso(2)}, {'end': iso(-2)}]))
        s, b = h.get('octopus', {}, 'jobs')
        d = b['data']
        self.assertEqual(s, 200)
        self.assertEqual((d['tokens'], d['booked_future'], d['usage_ok'], d['weeks'], d['timezone']), (6, 1, True, 8, 'Europe/London'))
        self.assertEqual([(x['code'], x['token_cost']) for x in d['available']], [('A', 2), ('B', None)])
        # 7 and 14 days of data are placed by local weekday and hour; the 100-day-old row and the negative one are dropped
        self.assertEqual(len(d['usage']), 1)
        self.assertEqual((d['usage'][0]['weekday'], d['usage'][0]['hour'], d['usage'][0]['kwh'], d['usage'][0]['samples']), (1, 12, 1.0, 2))

    def test_no_entities_is_503(self):
        s, b = hub(FakeHA(entities=False)).get('octopus', {}, 'jobs')
        self.assertEqual(s, 503)

    def test_no_history_still_answers(self):
        s, b = hub(FakeHA(stats=False)).get('octopus', {}, 'jobs')
        self.assertEqual((s, b['data']['usage_ok'], b['data']['usage'], b['data']['tokens']), (200, False, [], 6))

    def test_unreadable_tokens_is_null(self):
        s, b = hub(FakeHA(tokens='unavailable')).get('octopus', {}, 'jobs')
        self.assertIsNone(b['data']['tokens'])

    def test_text_and_listed(self):
        h = hub(FakeHA())
        s, b = h.get('octopus', {}, 'jobs')
        self.assertIn('6 token(s)', h.text('octopus', b))
        self.assertIn('octopus', [t['topic'] for t in h.topics('jobs')])

    def test_free_sessions(self):
        def e(a, b): return {'start': iso(a), 'end': iso(b), 'duration_in_minutes': 60.0}
        # NOW is 12:00 UTC (12:00 London, winter); today is the 8th
        free = [e(-2, -1), e(0, 1), e(2, 3), e(24, 25), e(24 * 20, 24 * 20 + 1), {'start': 'nope', 'end': iso(1)}]
        s, b = hub(FakeHA(free=free)).get('octopus', {}, 'jobs')
        d = b['data']
        self.assertEqual(s, 200)
        self.assertEqual([r['start'][11:16] for r in d['today']], ['10:00', '12:00', '14:00'])
        self.assertEqual([r['live_now'] for r in d['today']], [False, True, False])
        self.assertTrue(d['live_now'])
        self.assertEqual(len(d['upcoming']), 1)
        self.assertEqual(d['today'][1]['minutes'], 60)
        self.assertEqual(d['tokens'], 6)         # old fields unchanged

    def test_no_free_entity_gives_empty_lists(self):
        d = hub(FakeHA()).get('octopus', {}, 'jobs')[1]['data']
        self.assertEqual((d['today'], d['upcoming'], d['live_now']), ([], [], False))

    def test_free_entity_alone_is_enough_and_text(self):
        h = hub(FakeHA(free=[], only_free=True))
        s, b = h.get('octopus', {}, 'jobs')
        self.assertEqual((s, b['data']['tokens']), (200, None))
        self.assertIn('No free-electricity session today', h.text('octopus', b))

    def test_read_only(self):
        for name in ('book', 'join', 'call_service', 'post'):
            self.assertFalse(hasattr(O, name))


if __name__ == '__main__':
    unittest.main()
