"""Seasons in the persona prompt. Synthetic data only."""
import datetime, json, os, sys, tempfile, unittest, zoneinfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import seasons
from main import Assistant, load_options

D = datetime.date
UTC = datetime.timezone.utc


class Calendar(unittest.TestCase):
    def test_christmas_edges(self):
        self.assertEqual(seasons.current(D(2026, 11, 30)), '')
        for day in (D(2026, 12, 1), D(2026, 12, 25), D(2026, 12, 31), D(2027, 1, 1)):
            self.assertEqual(seasons.current(day), 'Christmas', day)
        self.assertEqual(seasons.current(D(2027, 1, 2)), '')

    def test_halloween_edges(self):
        self.assertEqual(seasons.current(D(2026, 10, 24)), '')
        self.assertEqual(seasons.current(D(2026, 10, 25)), 'Halloween')
        self.assertEqual(seasons.current(D(2026, 10, 31)), 'Halloween')
        self.assertEqual(seasons.current(D(2026, 11, 1)), '')

    def test_line(self):
        self.assertEqual(seasons.line(D(2026, 6, 1)), '')
        text = seasons.line(D(2026, 12, 10))
        for part in ('Christmas', 'own voice', 'emoji and GIF limits', 'urgent'):
            self.assertIn(part, text)
        self.assertNotIn('\n', text)


class Behaviour(unittest.TestCase):
    def make(self, when, tz='UTC', **extra):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        opts, _ = load_options_from(dict({'timezone': tz, 'personas': [{'key': 'aa'}, {'key': 'hearth_aa'}]}, **extra), tmp.name)
        return Assistant(opts, tmp.name, lambda *x: None, clock=lambda: when.timestamp(), tz=zoneinfo.ZoneInfo(tz))

    def prompt(self, a, key='aa'):
        return a.behaviour(key)['prompt']

    def test_in_and_out_of_season_for_every_persona(self):
        on = self.make(datetime.datetime(2026, 12, 10, 12, tzinfo=UTC))
        off = self.make(datetime.datetime(2027, 1, 2, 12, tzinfo=UTC))
        for key in ('aa', 'hearth_aa'):
            self.assertIn('Christmas season', self.prompt(on, key))
            self.assertNotIn('season', self.prompt(off, key))

    def test_caps_unchanged(self):
        on = self.make(datetime.datetime(2026, 12, 10, 12, tzinfo=UTC)).behaviour('aa')
        off = self.make(datetime.datetime(2026, 11, 10, 12, tzinfo=UTC)).behaviour('aa')
        for field in ('levels', 'emoji_max', 'checkins_per_day_cap'):
            self.assertEqual(on[field], off[field])

    def test_local_date_not_utc(self):
        # 11:30 UTC on 30 November is already 1 December in Auckland and still 30 November in London
        when = datetime.datetime(2026, 11, 30, 11, 30, tzinfo=UTC)
        self.assertIn('Christmas season', self.prompt(self.make(when, 'Pacific/Auckland')))
        self.assertNotIn('Christmas season', self.prompt(self.make(when, 'Europe/London')))
        # 03:00 UTC on 2 January is still 1 January in New York
        when = datetime.datetime(2027, 1, 2, 3, 0, tzinfo=UTC)
        self.assertIn('Christmas season', self.prompt(self.make(when, 'America/New_York')))
        self.assertNotIn('Christmas season', self.prompt(self.make(when, 'Europe/London')))

    def test_option_off(self):
        a = self.make(datetime.datetime(2026, 12, 10, 12, tzinfo=UTC), seasonal=False)
        self.assertNotIn('Christmas', self.prompt(a))


def load_options_from(options, folder):
    path = os.path.join(folder, 'options.json')
    with open(path, 'w') as f:
        json.dump(options, f)
    return load_options(path)


if __name__ == '__main__':
    unittest.main()
