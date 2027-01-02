"""What she does by herself (habits.py, needs.py): after a shift, with her needs, and never over anything chosen."""
import datetime, os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import journey
sys.path.insert(0, os.path.dirname(__file__))
import habits as H
import needs as N
import world as W
from test_outfit import Base, ts

UTC = datetime.timezone.utc
CALM = {'talking': False, 'ill': False, 'tired': False, 'wet': False}


def sense(**more):
    return lambda: dict(CALM, **more)


def clock(at):
    return datetime.datetime.fromtimestamp(at, UTC).strftime('%a %H:%M')


def fresh(start, **more):
    return {'world': dict(W.new(), checked='2027-01-03', rota_from='2027-01-01', job='garden shop', **more)}


def live(state, start, end, senses=None, step=120, on_look=None):
    """Look at her world every `step` seconds -> (world, [(time, what changed)])."""
    said, last = [], None
    at = start
    while at <= end:
        w = W.load(state, at, UTC, senses or sense())
        r = w.get('routine')
        home = w['place'] == 'home'
        now_is = (('to ' + w['trip']['to']) if w.get('trip') else 'on the hike' if w.get('hike') else
                  'asleep' if home and r and r['to'] == 'bed' else
                  'working at the ' + w['shift']['job'] if w.get('shift') else
                  'at home: ' + (w['potter']['why'] if w.get('potter') else 'napping' if w.get('nap') else 'about the house') if home else
                  'town: ' + (w.get('spot') or (w.get('stroll') or {}).get('to') or 'the square'))
        if now_is != last:
            said.append((at, now_is + H.words(w) if w.get('trip') else now_is))
            last = now_is
        if on_look:
            on_look(w, at)
        at += step
    return w, said


def after_shift(coins=20, **senses):
    """A Monday shift at the garden shop, over at 13:00."""
    state = fresh(0, place='town', spot='garden shop', coins=coins, came_by='bike', worked=['2027-01-04'],
                  shift={'job': 'garden shop', 'ends': int(ts(2027, 1, 4, 13)), 'pay': 16},
                  pantry={k: 8 for k in ('oats', 'milk', 'bread', 'cheese', 'apples', 'pasta', 'tomatoes', 'onions')})
    W.load(state, ts(2027, 1, 4, 12, 58), UTC, sense(**senses))
    return state


class AfterAShift(unittest.TestCase):
    def test_a_few_minutes_then_she_leaves(self):
        state = after_shift()
        w = W.load(state, ts(2027, 1, 4, 13, 1), UTC, sense())
        self.assertEqual((w['spot'], w.get('trip')), ('garden shop', None))
        self.assertTrue(3 <= (w['after']['at'] - ts(2027, 1, 4, 13)) / 60 <= 9)
        w, said = live(state, ts(2027, 1, 4, 13, 10), ts(2027, 1, 4, 16))
        self.assertEqual((w['place'], w.get('trip'), w.get('own'), w.get('after')), ('home', None, None, None))

    def test_the_same_day_goes_the_same_way_and_a_restart_keeps_it(self):
        one = live(after_shift(coins=60), ts(2027, 1, 4, 13), ts(2027, 1, 4, 16))[1]
        self.assertEqual(one, live(after_shift(coins=60), ts(2027, 1, 4, 13), ts(2027, 1, 4, 16))[1])

    def test_a_short_cupboard_is_the_errand(self):
        state = after_shift(coins=30)
        state['world']['pantry'] = {}
        w, said = live(state, ts(2027, 1, 4, 13), ts(2027, 1, 4, 16))
        self.assertIn('town: grocery shop', [x for _, x in said])
        self.assertTrue(w['pantry'])
        self.assertEqual(w['place'], 'home')

    def test_not_while_talking_and_not_over_a_choice(self):
        w = W.load(after_shift(), ts(2027, 1, 4, 13, 30), UTC, sense(talking=True))
        self.assertEqual((w.get('trip'), w['spot']), (None, 'garden shop'))
        state = after_shift()
        H.chosen(state['world'], ts(2027, 1, 4, 13, 1))
        w = W.load(state, ts(2027, 1, 4, 13, 30), UTC, sense())
        self.assertEqual((w.get('trip'), w.get('after'), w['spot']), (None, None, 'garden shop'))
        w, _ = live(state, ts(2027, 1, 4, 13, 30), ts(2027, 1, 4, 17), step=600)
        self.assertEqual(w['place'], 'home')             # and once that has stood long enough, she comes home

    def test_a_cold_goes_straight_home(self):
        w = W.load(after_shift(coins=80), ts(2027, 1, 4, 13, 30), UTC, sense(ill=True))
        self.assertEqual(w['trip']['to'], 'home')

    def test_off_means_she_stays(self):
        state = after_shift()
        w = W.load(state, ts(2027, 1, 4, 16), UTC, False)
        self.assertEqual((w['place'], w.get('trip'), 'after' in w, 'habits' in w), ('town', None, False, False))


class Needs(unittest.TestCase):
    def test_levels_creep_up_and_come_down(self):
        w = dict(W.new(), habits=True)
        t = ts(2027, 1, 4, 9)
        N.of(w, t)
        self.assertGreater(N.of(w, t + 86400)['level']['fresh_air'], 60)
        N.fed(w, 'gerald', t + 86400)
        self.assertLess(w['needs']['level']['fresh_air'], 20)

    def test_the_most_pressing_need_is_answered_and_the_reserve_kept(self):
        now = ts(2027, 1, 5, 11)
        w = dict(W.new(), habits=True, coins=100)
        N.of(w, now)['level'].update({k: 0 for k in N.NEEDS}, comfort=95)
        import random
        got = H.pick(w, now, UTC, dict(CALM), ['spa hour', 'read'], random.Random(1))
        self.assertEqual(got, ('spa hour', 'comfort'))
        w['coins'] = 30                                   # 25 for the spa would leave less than she keeps
        self.assertIsNone(H.pick(w, now, UTC, dict(CALM), ['spa hour'], random.Random(1)))

    def test_a_hike_needs_shoes_dry_weather_and_a_morning(self):
        w = dict(W.new(), habits=True)
        self.assertFalse(H.possible(w, ts(2027, 1, 5, 10), UTC, 'hike', CALM))
        w['things']['trainers'] = {'at': 0}
        self.assertTrue(H.possible(w, ts(2027, 1, 5, 10), UTC, 'hike', CALM))
        self.assertFalse(H.possible(w, ts(2027, 1, 5, 10), UTC, 'hike', dict(CALM, wet=True)))
        self.assertFalse(H.possible(w, ts(2027, 1, 5, 14), UTC, 'hike', CALM))

    def test_big_things_stay_wants_and_nothing_to_tell_at_night(self):
        w = dict(W.new(), habits=True, coins=5000)
        night, noon = ts(2027, 1, 5, 23), ts(2027, 1, 5, 12)
        N.of(w, noon)['level'].update(holiday=90, clothes=90, sharing=80)
        N.wants(w, night, W.local(night, UTC))
        self.assertEqual(sorted(w['wants']), ['clothes', 'holiday'])
        self.assertEqual(N.want_line(w, W.local(night, UTC)), '')
        N.wants(w, noon, W.local(noon, UTC))
        self.assertIn('never start a chat', N.want_line(w, W.local(noon, UTC)))
        self.assertIsNone(w.get('ticket'))
        self.assertEqual(w['coins'], 5000)


class AWeek(unittest.TestCase):
    def test_a_week_of_it(self):
        state = fresh(0, coins=60, things={'trainers': {'at': 0}})
        bed = []

        def nights(w, at):
            d = W.local(at, UTC)
            if d.hour == 22 and d.minute < 2 and w['place'] == 'home':
                W.bedtime(w, at, UTC)
                w['alarm'] = {'at': '07:30', 'set': at}
                bed.append(at)
        moves = []

        def watch(w, at):
            nights(w, at)
            moves.append((at, w['place'], bool(w.get('trip'))))
        w, said = live(state, ts(2027, 1, 4, 7), ts(2027, 1, 10, 23), on_look=watch)
        if os.environ.get('SHOW_WEEK'):
            print('\n'.join('%s  %s' % (clock(at), x) for at, x in said))
            print({k: round(v) for k, v in w['needs']['level'].items()}, w['coins'], w.get('wants'))
        trips = [x for _, x in said if x.startswith('to ')]
        self.assertTrue(4 <= len(trips) <= 30, trips)
        for at, place, moving in moves:                  # never out and idle at night
            if not moving and W.local(at, UTC).hour >= 23:
                self.assertEqual(place, 'home', clock(at))
        self.assertLess(len(said), 7 * 20)               # long calm stretches
        self.assertGreaterEqual(w['coins'] + w.get('current', 0), 0)
        shifts = [x for _, x in said if x == 'working at the garden shop']
        self.assertTrue(shifts)
        self.assertEqual((w.get('missed', []), (w.get('late_points') or [])), ([], []))


class InTheAddOn(Base):
    def test_the_tool_says_how_she_is_and_a_choice_puts_down_what_she_took_up(self):
        said, err = self.call('clara_world', {})
        self.assertIn('how_you_are', said)
        self.app.stores['clara'].update_state(lambda s: s['world'].update(nap={'until': self.t[0] + 900, 'where': 'sofa', 'own': True}))
        self.app.world_chose()
        self.assertNotIn('nap', self.state()['world'])
        self.assertEqual(self.state()['world']['chose'], self.t[0])

    def test_a_message_lately_is_a_conversation(self):
        self.assertFalse(self.app._world_talking())
        self.app.last_message_ts = lambda key: self.t[0] - 60
        self.assertTrue(self.app._world_talking())


if __name__ == '__main__':
    unittest.main()
