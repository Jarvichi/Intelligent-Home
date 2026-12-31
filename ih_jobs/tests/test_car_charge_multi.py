import datetime as dt, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
from plugins import car_charge as cc

TZ = dt.timezone.utc
NOW = dt.datetime(2027, 3, 1, 19, 35, tzinfo=TZ)
TRIP = [{'start': {'dateTime': '2027-03-02T10:00:00+00:00'}, 'location': 'Farplace', 'summary': 'SECRET TITLE', 'uid': 'u1'}]


def entry(prefix, **kw):
    e = {k + '_entity': '%s.%s' % (prefix, k) for k in ('calendar', 'soc', 'range', 'charge_state', 'plug', 'target')}
    e.update(kw)
    return e


FIRST = entry('a', user_id='1', recipient_name='Alex', signoff='Bot', car_name='Carone')
EXTRA = entry('b', id='two', user_id='2', recipient_name='Sam', car_name='Cartwo', plug_value='Connected')


class Store:
    def __init__(self): self.d = {}
    def load(self, k, default=None): return self.d.get(k, {} if default is None else default)
    def save(self, k, v): self.d[k] = v


class Ha:
    def __init__(self, states, events): self.states, self.events = states, events
    def state(self, e): return self.states.get(e)
    def get(self, p): return {'attributes': {'latitude': 51.0, 'longitude': 0.0}}
    def calendar_events(self, e, t0, t1): return [x for x in self.events.get(e, []) if t0 <= dt.datetime.fromisoformat(x['start']['dateTime']) < t1]


class Http:
    def get_json(self, url, **kw):
        if '/data/places' in url: return {'ok': True, 'data': {'found': True, 'lat': 52.0, 'lon': 0.0}}
        return {'ok': True, 'data': {'km': 160.9344}}


class Discord:
    def __init__(self): self.sent = []
    def dm(self, user, text, **kw): self.sent.append((user, text))


class Ctx:
    def __init__(self, settings, states, events):
        self.settings = dict(cc.DEFAULTS, **settings)
        self.now, self.dry, self.data = NOW, False, None
        self.ha, self.http, self.discord, self.state = Ha(states, events), Http(), Discord(), Store()
        self.logs = []
        self.log = self.logs.append
    def option(self, k): return 'http://hub' if k == 'data_url' else 'tok'
    def sibling_state(self, p): return Store()


def states(soc_b=80, range_b=50, plug_b='Disconnected', soc_a=80):
    return {'a.soc': str(soc_a), 'a.range': '300', 'a.plug': 'NOT_LOCKED', 'a.charge_state': 'x', 'a.target': '80',
            'b.soc': str(soc_b), 'b.range': str(range_b), 'b.plug': plug_b, 'b.charge_state': 'Idle', 'b.target': '90'}


class Extra(unittest.TestCase):
    def run_(self, st, events, extra=EXTRA):
        c = Ctx(dict(FIRST, cars=[extra]), st, events)
        ok = cc.run(c)
        return c, ok, [t for u, t in c.discord.sent if u == '2' and t]

    def test_trip_needs_plugging_in_no_titles(self):
        c, ok, sent = self.run_(states(), {'b.calendar': TRIP})
        self.assertTrue(ok)
        self.assertEqual(len(sent), 1)
        self.assertIn('Farplace', sent[0]); self.assertNotIn('SECRET', sent[0])
        self.assertEqual(c.state.d['state.two']['sent'][NOW.date().isoformat()], 'sent')
        self.assertFalse([u for u, _ in c.discord.sent if u == '1'])

    def test_silent_when_enough_or_plugged_or_no_trip(self):
        for st, ev in ((states(range_b=300), {'b.calendar': TRIP}), (states(plug_b='Connected'), {'b.calendar': TRIP}), (states(), {})):
            _, ok, sent = self.run_(st, ev)
            self.assertTrue(ok); self.assertEqual(sent, [])

    def test_low_and_unplugged(self):
        self.assertIn('down to 20%', self.run_(states(soc_b=20), {})[2][0])
        self.assertEqual(self.run_(states(soc_b=20, plug_b='Connected'), {})[2], [])

    def test_first_car_output_unchanged_by_extra(self):
        ev = {'a.calendar': TRIP, 'b.calendar': TRIP}
        alone = Ctx(FIRST, states(soc_a=20), ev); cc.run(alone)
        both = self.run_(states(soc_a=20), ev)[0]
        self.assertTrue(alone.discord.sent)
        self.assertEqual([x for x in both.discord.sent if x[0] == '1'], alone.discord.sent)
        self.assertEqual(both.state.d['state'], alone.state.d['state'])

    def test_extra_without_own_recipient_is_skipped(self):
        e = {k: v for k, v in EXTRA.items() if k != 'user_id'}
        c, ok, _ = self.run_(states(soc_b=10), {}, e)
        self.assertFalse(ok)
        self.assertFalse([t for _, t in c.discord.sent if 'Cartwo' in t])


if __name__ == '__main__':
    unittest.main()
