"""ih_octopus service: dry run books nothing, live books once, safety stops, page server. Fake Home Assistant, no network."""
import json, sys, tempfile, unittest, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import main

SUN = datetime(2026, 12, 20, 0, 0, tzinfo=timezone.utc)
NOW = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)
TOK, EV = 'sensor.octopus_energy_x_octoplus_weekend_happy_hour_tokens', 'event.octopus_energy_x_octoplus_power_up_events'
STAT = 'octopus_energy:electricity_m_n_previous_accumulative_consumption'


def slots():
    return [{'code': c, 'start': (SUN + timedelta(hours=h)).isoformat(), 'end': (SUN + timedelta(hours=h + 1)).isoformat(), 'token_cost': 2}
            for c, h in (('a', 11), ('b', 12), ('c', 13))]


class FakeHA:
    def __init__(self, tokens='4', pause='on', old='off', status='', booked_after=True):
        self.s = {TOK: tokens, 'input_boolean.auto_book_free_electricity': pause, 'automation.octopus_auto_book_free_hours': old,
                  'input_text.free_electricity_auto_book_status': status}
        self.attrs = {'available_events': slots(), 'events': []}
        self.calls, self.booked_after = [], booked_after

    def get(self, path, timeout=30):
        if path == 'states':
            return [{'entity_id': TOK, 'state': self.s[TOK]}, {'entity_id': EV, 'state': 'x'}, {'entity_id': 'sensor.other', 'state': '1'}]
        if path == 'config':
            return {'time_zone': 'Europe/London'}
        if path == 'states/' + EV:
            return {'state': 'x', 'attributes': self.attrs}
        if path.startswith('states/'):
            return {'state': self.s.get(path[7:])}
        raise AssertionError(path)

    def state(self, e):
        return self.s.get(e)

    def ws(self, msg):
        if msg['type'] == 'recorder/list_statistic_ids':
            return [{'statistic_id': STAT}, {'statistic_id': 'octopus_energy:electricity_m_n_previous_accumulative_consumption_peak'}]
        rows = []
        for w in range(1, 9):
            for h, k in ((11, 0.5), (12, 3.0), (13, 3.0)):
                rows.append({'start': int((SUN - timedelta(weeks=w) + timedelta(hours=h)).timestamp() * 1000), 'change': k})
        return {STAT: rows}

    def call_service(self, domain, service, data=None):
        self.calls.append((domain, service, data))
        if service == 'join_octoplus_weekend_happy_hour_event' and self.booked_after:
            self.attrs['events'] = [{'start': slots()[0]['start'], 'end': slots()[2]['end']}]
        if service == 'set_value':
            self.s[data['entity_id']] = data['value']


def make(ha, **opts):
    d = tempfile.mkdtemp()
    o = {**main.DEFAULTS, **opts}
    return main.Service(o, ha=ha, now=lambda: NOW, sleep=lambda s: None, data_dir=d)


def booking_calls(ha):
    return [c for c in ha.calls if c[1] == 'join_octoplus_weekend_happy_hour_event']


class Dry(unittest.TestCase):
    def test_dry_run_never_books_and_scores_from_usage(self):
        ha = FakeHA()
        svc = make(ha)
        d = svc.tick()
        self.assertEqual(booking_calls(ha), [])
        self.assertEqual(d['action'], 'book')
        self.assertEqual(d['pairs'][0]['codes'], ['b', 'c'])        # the two busy hours, not 11:00
        self.assertTrue(ha.s['input_text.free_electricity_auto_book_status'].startswith('would book'))
        self.assertFalse(d['flat_scores'])

    def test_dry_run_keeps_a_real_booked_status(self):
        ha = FakeHA(status='booked 7,8')
        make(ha).tick()
        self.assertEqual(ha.s['input_text.free_electricity_auto_book_status'], 'booked 7,8')

    def test_paused_waits(self):
        ha = FakeHA(pause='off')
        self.assertEqual(make(ha).tick()['action'], 'wait')

    def test_entities_missing_reports_problem(self):
        ha = FakeHA()
        ha.get = lambda path, timeout=30: [] if path == 'states' else {}
        svc = make(ha)
        self.assertIsNone(svc.tick())
        self.assertIn('not found', svc.snapshot()['last_error'])

    def test_state_survives_restart(self):
        ha = FakeHA()
        svc = make(ha)
        svc.tick()
        again = main.Service(svc.o, ha=ha, now=lambda: NOW, data_dir=str(svc.path.parent))
        self.assertTrue(again.snapshot()['log'])


class Live(unittest.TestCase):
    def test_live_blocked_while_old_automation_on(self):
        ha = FakeHA(old='on')
        svc = make(ha, dry=False)
        svc.tick()
        self.assertEqual(booking_calls(ha), [])
        self.assertTrue(any('still on' in x['text'] for x in svc.snapshot()['log']))

    def test_live_books_the_best_pair_once(self):
        ha = FakeHA()
        svc = make(ha, dry=False)
        svc.tick()
        self.assertEqual([c[2]['event_code'] for c in booking_calls(ha)], ['b', 'c'])
        self.assertEqual(ha.s['input_text.free_electricity_auto_book_status'], 'booked b,c')
        svc.tick()                                                   # now a future hour is booked, and the cool-down holds
        self.assertEqual(len(booking_calls(ha)), 2)

    def test_live_failure_says_failed(self):
        ha = FakeHA(booked_after=False)
        make(ha, dry=False).tick()
        self.assertTrue(ha.s['input_text.free_electricity_auto_book_status'].startswith('failed '))

    def test_cooldown_stops_a_second_attempt_even_if_still_unbooked(self):
        ha = FakeHA(booked_after=False)
        svc = make(ha, dry=False)
        svc.tick()
        n = len(booking_calls(ha))
        svc.tick()
        self.assertEqual(len(booking_calls(ha)), n)


class Server(unittest.TestCase):
    def test_health_and_api(self):
        svc = make(FakeHA())
        svc.tick()
        main.INGRESS_PEER = ''
        srv = main.serve(svc, 0, True)
        try:
            port = srv.server_address[1]
            self.assertEqual(urllib.request.urlopen('http://127.0.0.1:%d/healthz' % port).read(), b'ok')
            j = json.load(urllib.request.urlopen('http://127.0.0.1:%d/api/data' % port))
            self.assertEqual((j['mode'], j['last']['action']), ('dry', 'book'))
            self.assertIn(b'Octopus free hours', urllib.request.urlopen('http://127.0.0.1:%d/' % port).read())
        finally:
            srv.shutdown()


if __name__ == '__main__':
    unittest.main()
