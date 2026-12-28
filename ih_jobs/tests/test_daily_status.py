"""daily_status plugin: card text, birthdays from week7, dry/live posting. Fake states, fictional entities."""
import datetime as dt
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import ihlib.state
import pluginhost
from plugins import daily_status as D

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 12, 17, 6, 0, tzinfo=UTC)
S = dict(D.DEFAULTS, channel_id='123', electricity_kwh_entity='sensor.e_kwh', electricity_cost_entity='sensor.e_cost',
         gas_kwh_entity='sensor.g_kwh', gas_cost_entity='sensor.g_cost', bins_entity='calendar.bins', car_history_entity='sensor.car_hist',
         dishwasher_entity='input_boolean.dw', low_batteries_entity='sensor.lowb', calendar_entity='calendar.fam')


def states(**kw):
    base = {
        'sensor.weather_forecast': {'state': 'x', 'attributes': {'daily': [{'temperature': 8.4, 'templow': 1.2, 'precipitation': 2.0, 'condition': 'partlycloudy'}]}},
        'sensor.e_kwh': {'state': '9.46'}, 'sensor.e_cost': {'state': '2.5'}, 'sensor.g_kwh': {'state': '30.04'}, 'sensor.g_cost': {'state': '1.2'},
        'input_boolean.dw': {'state': 'on'}, 'sensor.lowb': {'state': '2'},
        'calendar.bins': {'state': 'off', 'attributes': {'start_time': '2026-12-18 00:00:00', 'message': 'Green Collection'}},
        'sensor.car_hist': {'state': 'x', 'attributes': {'last': {'end': '2026-12-17 01:30', 'why': 'charged', 'p': '20 → 80%', 'cost': '£1.20'}}},
    }
    base.update(kw)
    return base


class Card(unittest.TestCase):
    def test_full_card(self):
        ev = [{'summary': 'Dentist', 'start': {'dateTime': '2026-12-17T09:30:00+00:00'}}, {'summary': 'Bob birthday', 'start': {'date': '2026-12-20'}},
              {'summary': 'Cat birthday', 'start': {'date': '2026-12-19'}}]
        title, body, col, cond = D.build(states(), ev, NOW, S, 'Ann Smith|0\nBob Jones|3\n')
        self.assertEqual(title, 'Good morning · Thursday 17 December')
        self.assertEqual(col, 3447003)
        self.assertEqual(cond, 'partlycloudy')
        for want in ('**Today:** 8° (low 1°)', 'partly cloudy', 'cold, dress warm', '☔ **Wet:** 2.0 mm', 'Yesterday: 9.5 kWh (£2.50)',
                     'Gas yesterday: 30.0 kWh (£1.20)', 'Green tomorrow', 'Car charged 20% → 80%, cost £1.20', 'Dishwasher needs unloading',
                     '2 low batteries', 'Today (family calendar): Dentist at 09:30', "Ann Smith's birthday TODAY", "Bob Jones's birthday in 3 days",
                     'Cat birthday in 2 days'):
            self.assertIn(want, body)
        self.assertNotIn('Bob birthday', body)   # first name already listed from week7

    def test_old_charge_and_missing_entities_are_left_out(self):
        st = states(**{'sensor.car_hist': {'state': 'x', 'attributes': {'last': {'end': '2026-12-16 08:00', 'why': 'charged', 'p': '1 → 2', 'cost': '£1'}}}})
        _, body, _, _ = D.build(st, [], NOW, dict(S, gas_kwh_entity='', dishwasher_entity=''))
        self.assertNotIn('Car', body)
        self.assertNotIn('Gas', body)
        self.assertNotIn('Dishwasher', body)

    def test_no_weather_still_builds(self):
        title, body, col, cond = D.build({}, [], NOW, S)
        self.assertEqual((body, col, cond), ('', 1752220, 'cloudy'))


class Fake:
    def __init__(self, st, events):
        self.st, self.ev = st, events

    def get(self, path, timeout=30):
        return [dict(v, entity_id=k) for k, v in self.st.items()]

    def calendar_events(self, e, a, b):
        return self.ev


class Run(unittest.TestCase):
    def ctx(self, dry, sent, tmp):
        logs = []
        icons = os.path.join(tmp, 'icons')
        os.makedirs(icons, exist_ok=True)
        open(os.path.join(icons, 'weather_cloudy.png'), 'wb').write(b'PNG')
        settings = dict(S, icons_dir=icons)
        d = pluginhost.Discord({'discord_token': 't'}, dry, logs.append)
        d.post_rich = (lambda orig: lambda *a, **k: (sent.append((a, k)) or True) if not dry else orig(*a, **k))(d.post_rich)
        c = pluginhost.PluginCtx('daily_status', settings, dry, NOW, Fake(states(), []), d, ihlib.state.Store(os.path.join(tmp, 'daily_status')), logs.append)
        return c, logs

    def test_dry_posts_nothing_and_logs_card(self):
        with tempfile.TemporaryDirectory() as tmp:
            sent = []
            c, logs = self.ctx(True, sent, tmp)
            self.assertTrue(D.run(c))
            self.assertEqual(sent, [])
            self.assertTrue(any('[DRY] embed' in l and 'Good morning' in l for l in logs))
            self.assertEqual(c.state.load('state'), {})

    def test_live_posts_once_a_day_with_thumbnail(self):
        with tempfile.TemporaryDirectory() as tmp:
            sent = []
            c, _ = self.ctx(False, sent, tmp)
            D.run(c)
            D.run(c)
            self.assertEqual(len(sent), 1)
            args, kw = sent[0]
            self.assertEqual(args[0], '123')
            self.assertEqual(kw['file'], ('weather_cloudy.png', b'PNG'))
            self.assertEqual(kw['embeds'][0]['thumbnail']['url'], 'attachment://weather_cloudy.png')

    def test_birthdays_come_from_the_feed_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            person = os.path.join(tmp, 'brain', 'people', 'friends', 'ann-smith')
            os.makedirs(person)
            open(os.path.join(person, 'ann.md'), 'w').write('---\ntitle: Ann Smith\ndate of birth: 1990-12-19\n---\n')
            sent = []
            c, _ = self.ctx(False, sent, tmp)
            c._opts = {'plugins': [{'name': 'birthdays_feed', 'settings': json.dumps({'folder': os.path.join(tmp, 'brain')})}]}
            D.run(c)
            self.assertIn("Ann's birthday in 2 days", sent[0][1]['embeds'][0]['description'])

    def test_card_still_posts_without_birthday_notes(self):
        with tempfile.TemporaryDirectory() as tmp:
            sent = []
            c, logs = self.ctx(False, sent, tmp)
            c._opts = {'plugins': [{'name': 'birthdays_feed', 'settings': json.dumps({'folder': os.path.join(tmp, 'none')})}]}
            D.run(c)
            self.assertEqual(len(sent), 1)
            self.assertNotIn("'s birthday", sent[0][1]['embeds'][0]['description'])
            self.assertTrue(any('birthdays not available' in l for l in logs))

    def test_not_configured(self):
        with tempfile.TemporaryDirectory() as tmp:
            c, _ = self.ctx(True, [], tmp)
            c.settings['channel_id'] = ''
            self.assertFalse(D.run(c))


if __name__ == '__main__':
    unittest.main()
