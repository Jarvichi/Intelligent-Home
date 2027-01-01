"""Tired after a late night (feelings.py): in bed by 23:00 or not."""
import datetime, os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
sys.path.insert(0, os.path.dirname(__file__))
import feelings as F
from test_outfit import Base, ts

IDLE = (('media_player.clara_screen_speaker', 'idle'),)


class HA:
    def __init__(self):
        self.calls, self.speaker = [], 'idle'

    def call_service(self, domain, service, data):
        self.calls.append(data.get('name'))

    def get(self, path):
        return {}

    def state(self, entity):
        return self.speaker if entity == IDLE[0][0] else None


class Tired(Base):
    def setUp(self):
        super().setUp()
        self.app.ha = self.ha = HA()
        self.call('clara_world', {})

    def bed(self, at, start=True):
        r = {'to': 'bed', 'at': int(ts(*at)), 'room': 'bed'} if start else None
        self.app.stores['clara'].update_state(lambda s: s['world'].__setitem__('routine', r))

    def tick(self, *when):
        self.at(*when)
        self.app.tick_tired('clara', IDLE)
        return F.tired(self.state().get('tired'), self.app.now())

    def test_up_past_eleven_is_tired_the_next_day_only(self):
        self.tick(2027, 1, 13, 23, 1)
        self.assertTrue(self.tick(2027, 1, 14, 9))
        self.assertIn('LITTLE TIRED', self.app.feelings_line('clara'))
        self.assertEqual(self.ha.calls, ['tired_yawn'])
        self.tick(2027, 1, 14, 9, 3)
        self.assertEqual(self.ha.calls, ['tired_yawn'])                  # not again so soon
        self.tick(2027, 1, 14, 9, 11)
        self.assertEqual(self.ha.calls, ['tired_yawn', 'tired_yawn'])
        self.bed((2027, 1, 14, 21))
        self.assertFalse(self.tick(2027, 1, 14, 23, 1))
        self.assertFalse(self.tick(2027, 1, 15, 9))
        self.assertNotIn('TIRED', self.app.feelings_line('clara'))

    def test_in_bed_by_eleven_is_not_tired_even_if_up_again_later(self):
        self.bed((2027, 1, 13, 22))
        self.tick(2027, 1, 13, 23, 1)
        self.bed(None, start=False)
        self.tick(2027, 1, 14, 2)
        self.assertFalse(self.tick(2027, 1, 14, 9))
        self.assertEqual(self.ha.calls, [])

    def test_still_getting_ready_at_eleven_is_late_and_a_lie_in_keeps_it(self):
        self.bed((2027, 1, 13, 22, 30))                              # in at 23:15
        self.tick(2027, 1, 13, 23, 1)
        self.assertTrue(self.tick(2027, 1, 14, 8))
        self.assertEqual(self.ha.calls, [])                          # in bed: nothing on the screen

    def test_a_nap_clears_it(self):
        self.tick(2027, 1, 14, 0, 30)
        self.bed((2027, 1, 14, 13))
        self.assertFalse(self.tick(2027, 1, 14, 14))
        self.bed(None, start=False)
        self.assertFalse(self.tick(2027, 1, 14, 16))

    def test_a_busy_screen_is_left_alone(self):
        self.ha.speaker = 'playing'
        self.tick(2027, 1, 13, 23, 1)
        self.tick(2027, 1, 14, 9)
        self.assertEqual(self.ha.calls, [])

    def test_a_night_nobody_saw_counts_only_if_a_party_ran_late(self):
        when = datetime.datetime(2027, 1, 14, 9, tzinfo=datetime.timezone.utc)
        for late in (True, False):
            rec = F.night_look(None, when, False, None, None, lambda t: late)
            self.assertEqual(F.tired(rec, when), late)

    def test_the_owner_can_set_it(self):
        self.assertEqual(self.app.feelings_set({'tired': True})[0], 200)
        self.assertTrue(F.tired(self.state()['tired'], self.app.now()))


if __name__ == '__main__':
    unittest.main()
