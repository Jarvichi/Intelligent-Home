"""octopus_booking plugin: dry never books, live books once, cool-down, old-automation block, status line kept. Fake hub and Home Assistant."""
import datetime as dt
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import ihlib.state
import pluginhost
from plugins import octopus_booking as B

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
SUN = dt.datetime(2026, 12, 20, 0, 0, tzinfo=UTC)
EV = 'event.octopus_energy_acct_octoplus_power_up_events'
S = dict(B.DEFAULTS)


def slot(code, hour, cost=2):
    a = SUN + dt.timedelta(hours=hour)
    return {'code': code, 'start': a.isoformat(), 'end': (a + dt.timedelta(hours=1)).isoformat(), 'token_cost': cost}


def facts(**kw):
    d = {'tokens': 6, 'available': [slot('A', 10), slot('B', 11)], 'booked_future': 0, 'usage': [{'weekday': 6, 'hour': 10, 'kwh': 1.0}], 'usage_ok': True,
         'weeks': 8, 'timezone': 'Europe/London'}
    d.update(kw)
    return d


class Http:
    def __init__(self, data): self.data, self.urls = data, []
    def get_json(self, url, headers=None, timeout=30):
        self.urls.append((url, headers))
        if self.data is None:
            raise OSError('down')
        return {'ok': True, 'data': self.data}


class HA:
    def __init__(self, st=None, after_booking=1):
        self.st = {'input_boolean.auto_book_free_electricity': 'on', 'automation.octopus_auto_book_free_hours': 'off', 'input_text.free_electricity_auto_book_status': ''}
        self.st.update(st or {})
        self.calls, self.after_booking = [], after_booking

    def state(self, e): return self.st.get(e)

    def get(self, path, timeout=30):
        if path == 'states':
            return [{'entity_id': EV, 'state': 'x'}]
        n = self.after_booking if any(c[1] == 'join_octoplus_weekend_happy_hour_event' for c in self.calls) else 0
        return {'attributes': {'events': [{'end': (NOW + dt.timedelta(days=3)).isoformat()}] * n}}

    def call_service(self, domain, service, data=None):
        self.calls.append((domain, service, data))
        if service == 'set_value':
            self.st[data['entity_id']] = data['value']


class Run(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        B.SLEEP = lambda s: None

    def tearDown(self):
        self.tmp.cleanup()

    def ctx(self, dry, data=None, ha=None, settings=None):
        self.logs = []
        self.ha = ha or HA()
        self.http = Http(facts() if data is None else data)
        c = pluginhost.PluginCtx('octopus_booking', dict(S, **(settings or {})), dry, NOW, self.ha, None, ihlib.state.Store(os.path.join(self.tmp.name, 'octopus_booking')),
                                 self.logs.append, http=self.http, opts={'data_url': 'http://hub.invalid:1', 'data_token': 'tok'})
        return c

    def booked_calls(self):
        return [c for c in self.ha.calls if c[1] == 'join_octoplus_weekend_happy_hour_event']

    def test_dry_never_books_and_writes_would_book(self):
        c = self.ctx(True)
        self.assertTrue(B.run(c))
        self.assertEqual(self.booked_calls(), [])
        self.assertTrue(self.ha.st['input_text.free_electricity_auto_book_status'].startswith('would book '))
        st = B.read_state(c.state.folder)
        self.assertEqual(st['last']['action'], 'book')
        self.assertEqual(st['last']['pairs'][0]['codes'], ['A', 'B'])
        self.assertEqual(st.get('last_attempt', 0), 0)

    def test_dry_keeps_booked_status_line(self):
        c = self.ctx(True, ha=HA({'input_text.free_electricity_auto_book_status': 'booked X,Y'}))
        B.run(c)
        self.assertEqual(self.ha.st['input_text.free_electricity_auto_book_status'], 'booked X,Y')

    def test_live_books_once_then_cooldown(self):
        c = self.ctx(False)
        self.assertTrue(B.run(c))
        self.assertEqual([x[2]['event_code'] for x in self.booked_calls()], ['A', 'B'])
        self.assertTrue(all(x[2]['entity_id'] == EV for x in self.booked_calls()))
        self.assertEqual(self.ha.st['input_text.free_electricity_auto_book_status'], 'booked A,B')
        self.assertGreater(B.read_state(c.state.folder)['last_attempt'], 0)
        # a second run right after (still looks bookable) must not book again: 6 h wait
        self.ha.after_booking = 0
        B.run(self.ctx(False, ha=self.ha))
        self.assertEqual(len(self.booked_calls()), 2)

    def test_attempt_saved_before_booking(self):
        c = self.ctx(False)
        seen = []
        orig = self.ha.call_service
        self.ha.call_service = lambda d, s, data=None: (seen.append(B.read_state(c.state.folder).get('last_attempt', 0)) if s == 'join_octoplus_weekend_happy_hour_event' else None, orig(d, s, data))[1]
        B.run(c)
        self.assertTrue(seen and all(x > 0 for x in seen))

    def test_failed_when_nothing_appears(self):
        c = self.ctx(False, ha=HA(after_booking=0))
        B.run(c)
        self.assertTrue(self.ha.st['input_text.free_electricity_auto_book_status'].startswith('failed '))

    def test_old_automation_blocks_live(self):
        c = self.ctx(False, ha=HA({'automation.octopus_auto_book_free_hours': 'on'}))
        B.run(c)
        self.assertEqual(self.booked_calls(), [])
        self.assertIn('old automation', B.read_state(c.state.folder)['log'][0]['text'])
        self.assertEqual(B.read_state(c.state.folder).get('last_attempt', 0), 0)

    def test_already_booked_waits(self):
        c = self.ctx(False, data=facts(booked_future=1))
        B.run(c)
        self.assertEqual(self.booked_calls(), [])
        self.assertIn('already booked', B.read_state(c.state.folder)['last']['reason'])

    def test_paused_and_no_tokens_wait(self):
        B.run(self.ctx(False, ha=HA({'input_boolean.auto_book_free_electricity': 'off'})))
        self.assertEqual(self.booked_calls(), [])
        B.run(self.ctx(False, data=facts(tokens=0)))
        self.assertEqual(self.booked_calls(), [])

    def test_hub_down_or_unset_books_nothing(self):
        c = self.ctx(False, data=False)
        self.http.data = None
        self.assertFalse(B.run(c))
        self.assertIn('ih_data hub', B.read_state(c.state.folder)['last_error'])
        c = self.ctx(False)
        c._opts = {}
        self.assertFalse(B.run(c))
        self.assertEqual(self.booked_calls(), [])

    def test_kill_switch_means_dry(self):
        d = tempfile.mkdtemp()
        open(os.path.join(d, 'STOP_octopus_booking'), 'w').close()
        h = pluginhost.Host.__new__(pluginhost.Host)
        h.cfg, h.data = {'octopus_booking': {'live': True}}, d
        self.assertEqual(h.mode('octopus_booking')[0], 'dry')

    def test_ui_payload_names_and_statuses_only(self):
        import ui_server
        self.assertFalse(ui_server.octopus_payload(self.tmp.name)['available'])
        c = self.ctx(True)
        B.run(c)
        out = ui_server.octopus_payload(self.tmp.name)
        self.assertTrue(out['available'])
        self.assertEqual(out['rows'][0], {'id': 'mode', 'item': 'Mode', 'status': 'dry'})
        self.assertTrue(any(r['item'] == 'Pair 1' for r in out['rows']))
        self.assertNotIn('event.octopus', str(out))

    def test_discovered(self):
        self.assertIn('octopus_booking', pluginhost.discover())


if __name__ == '__main__':
    unittest.main()
