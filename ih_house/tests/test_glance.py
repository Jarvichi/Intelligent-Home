"""Today tab, top part: date, weather, festive line, birthdays, lights per floor, links."""
import os
import sys
import unittest
from datetime import date, datetime, timedelta, timezone
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import glance as G
import house as H
import ui_server as U

NOW = datetime(2026, 3, 10, 9, 30, tzinfo=timezone.utc)


def st(state, **attrs):
    return {'state': state, 'attributes': attrs}


def hour(n, temp):
    return {'datetime': (NOW.replace(minute=0) + timedelta(hours=n)).isoformat(), 'condition': 'sunny', 'temperature': temp}


def day(n, high):
    return {'datetime': (NOW.replace(hour=12) + timedelta(days=n)).isoformat(), 'condition': 'rainy', 'temperature': high, 'templow': 2}


class Weather(unittest.TestCase):
    def test_now_hours_days(self):
        w = G.weather({'sensor.weather_forecast': st('x', hourly=[hour(n, n) for n in range(-1, 12)], daily=[day(n, 10 + n) for n in range(3)])}, NOW)
        self.assertEqual(w['now'], {'condition': 'sunny', 'temp': 0.0})
        self.assertEqual([h['temp'] for h in w['hours']], [1, 2, 3, 4, 5, 6])
        self.assertEqual([(d['day'], d['high']) for d in w['days']], [('Wednesday', 11.0), ('Thursday', 12.0)])

    def test_fallback_and_missing(self):
        w = G.weather({'weather.forecast_home': st('cloudy', temperature=7)}, NOW)
        self.assertEqual(w['now'], {'condition': 'cloudy', 'temp': 7.0})
        self.assertFalse(G.weather({}, NOW)['available'])
        self.assertFalse(G.weather({'sensor.weather_forecast': st('x', hourly='bad', daily=[None, {'datetime': 'no'}])}, NOW)['available'])


class Festive(unittest.TestCase):
    def test_days(self):
        f = lambda *d: G.festive({}, date(*d))
        self.assertEqual(f(2026, 4, 5), 'Happy Easter!')
        self.assertEqual(f(2026, 6, 21), 'Father’s Day')
        self.assertEqual(f(2026, 12, 25), 'Merry Christmas!')
        self.assertEqual(f(2026, 12, 1), '24 sleeps till Christmas')
        self.assertEqual(f(2026, 10, 20), 'Halloween in 11 days')
        self.assertEqual(f(2026, 3, 10), '')
        self.assertEqual(G.festive({G.HALLOWEEN: st('on')}, date(2026, 10, 2)), 'Haunted house')


class Birthdays(unittest.TestCase):
    def test_rows(self):
        feed = {'items': [{'n': 'Alex', 'd': 'Tue 10 Mar', 'k': 0, 'age': None, 'fam': True}, {'n': 'Sam', 'k': 0, 'fam': False},
                          {'n': 'Jo', 'd': 'Fri 13 Mar', 'k': 3, 'age': 9, 'fam': False}, {'n': 'Kit', 'k': 30}, 'bad', {'n': 'x', 'k': 'y'}]}
        out = G.birthdays(feed)
        self.assertEqual([(r['name'], r['days'], r['age']) for r in out['rows']], [('Alex', 0, None), ('Jo', 3, 9)])
        for bad in (None, {}, {'ok': False}):
            self.assertFalse(G.birthdays(bad)['available'])


class Lights(unittest.TestCase):
    REG = {'floors': [{'floor_id': 'up', 'name': '1st Floor', 'level': 1}, {'floor_id': 'out', 'name': 'Outside', 'level': 0},
                      {'floor_id': 'gf', 'name': 'Ground Floor', 'level': 0}],
           'area_floor': {'hall': 'gf', 'bed': 'up'}, 'devices': {'d1': {'area_id': 'bed'}},
           'entities': {'light.hall': {'area_id': 'hall'}, 'light.bed': {'device_id': 'd1'}}}

    def test_count_per_floor(self):
        by = {'light.hall': st('on'), 'light.bed': st('on'), 'light.stray': st('on'), 'light.off': st('off'),
              'light.group': st('on', entity_id=['light.hall']), 'light.hue_room': st('on', is_hue_group=True)}
        out = G.lights(by, self.REG)
        self.assertEqual([(f['floor'], f['on']) for f in out['floors']], [('Ground Floor', 1), ('1st Floor', 1), ('Outside', 0), ('Other', 1)])
        self.assertEqual([f['href'].rsplit('/', 1)[1] for f in out['floors']], ['ground', 'first', 'outdoors', 'overview'])
        self.assertEqual(out['total'], 3)

    def test_no_registry_or_lights(self):
        self.assertEqual(G.lights({'light.a': st('on')}, None)['floors'][0]['floor'], 'All rooms')
        self.assertFalse(G.lights({}, self.REG)['available'])


class Tab(unittest.TestCase):
    def test_first_tab_and_payload(self):
        out = H.build_all({'light.a': st('on')}, None, NOW.date(), now=NOW)
        self.assertEqual(out['tabs'][0]['slug'], 'today')
        g = out['data']['today']['glance']
        self.assertEqual(g['date'], 'Tuesday 10 March')
        self.assertFalse(g['birthdays']['available'])

    def test_family_loses_admin_links(self):
        full = H.build_all({'light.a': st('on')}, None, NOW.date(), now=NOW)
        self.assertEqual(U.payload_for(full, False)['data']['today']['glance']['links'], [])
        self.assertEqual(len(U.payload_for(full, True)['data']['today']['glance']['links']), 1)
        self.assertEqual(len(full['data']['today']['glance']['links']), 1)


class Fetch(unittest.TestCase):
    def setUp(self):
        U._birthdays.update(t=0.0, key=None, v=None)

    def test_no_token_no_request(self):
        with mock.patch('urllib.request.urlopen') as u:
            self.assertIsNone(U.fetch_birthdays({}))
        u.assert_not_called()

    def test_token_sent_cached_and_kept_on_failure(self):
        resp = mock.MagicMock()
        resp.__enter__.return_value.read.return_value = b'{"items": []}'
        opts = {'jobs_token': 'example', 'jobs_url': 'http://jobs.test/'}
        with mock.patch('urllib.request.urlopen', return_value=resp) as u:
            self.assertEqual(U.fetch_birthdays(opts, now=1000), {'items': []})
            self.assertEqual(U.fetch_birthdays(opts, now=1100), {'items': []})
        self.assertEqual(u.call_count, 1)
        self.assertEqual(u.call_args[0][0].full_url, 'http://jobs.test/plugin/birthdays_feed')
        self.assertEqual(u.call_args[0][0].get_header('Authorization'), 'Bearer example')
        with mock.patch('urllib.request.urlopen', side_effect=OSError):
            self.assertEqual(U.fetch_birthdays(opts, now=5000), {'items': []})


if __name__ == '__main__':
    unittest.main()
