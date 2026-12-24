"""Previous-day costs go to the day the sensor reports; 'Today' in a cached cinema listing means the day it was fetched."""
import datetime, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from providers import costs as C, showtimes as S
from test_costs import NOW, FakeHA, hub, states


def dated(start, **kw):
    s = states(**kw)
    for x in s:
        if 'previous_accumulative' in x['entity_id']:
            x['attributes']['last_reset'] = start
    return s


class Costs(unittest.TestCase):
    def test_late_previous_day_value_does_not_overwrite_yesterday(self):
        h = hub()
        h.costs.collect(FakeHA(dated('2026-12-07T00:00:00+00:00', e='1.50', pe='4.00', pg='2.00')), NOW)
        nxt = NOW + 86400          # 9 Dec: the previous-day sensors still hold 7 Dec
        h.costs.collect(FakeHA(dated('2026-12-07T00:00:00+00:00', e='0.10', g='0.10', pe='4.00', pg='2.00')), nxt)
        days = {x['day']: x for x in C.get(h.costs, {}, nxt)['days']}
        self.assertEqual((days['2026-12-08']['electricity'], days['2026-12-08']['gas']), (1.5, 0.8))
        self.assertEqual(days['2026-12-07']['electricity'], 4.0)


class Showtimes(unittest.TestCase):
    def test_today_label_is_the_fetch_day(self):
        at = 1_796_660_000.0      # 7 Dec
        sh = S.Showtimes({'serpapi_key': 'FAKE'}, clock=lambda: at, cache_path=os.path.join(tempfile.mkdtemp(), 'c.json'))
        rows = [{'day': 'Today', 'movie': 'A', 'type': '', 'times': ['18:00']}, {'day': 'Tomorrow', 'movie': 'A', 'type': '', 'times': ['19:00']}]
        sh.listing = lambda film, cinema, now: (rows, at, True)
        out = S.get(sh, {'cinema': 'X', 'date': '2026-12-08'}, at + 86400)
        self.assertEqual([r['times'] for r in out['showings']], [['19:00']])


if __name__ == '__main__': unittest.main()
