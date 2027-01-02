"""The town calendar (towncalendar.py, task 951 stage 7): market day, village fete and quiz night, joined by the calendar."""
import datetime, os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import journey; journey.INSTANT = True     # this file is about something else: no walking, waiting or busy time (test_journey.py)
sys.path.insert(0, os.path.dirname(__file__))
import camera
import place_picture as pic
import towncalendar as C
import test_tired
from test_cures import Screen
from test_outfit import Base


class Calendar(Base):
    tick = test_tired.Tired.tick

    def setUp(self):
        super().setUp()
        self.app.ha = self.ha = Screen()
        self.at(2027, 1, 13, 10)
        self.call('clara_world', {})

    def world(self, **change):
        self.app.stores['clara'].update_state(lambda s: s['world'].update(change))

    def saved(self):
        return self.state()['world']

    def do(self, action, **more):
        said, err = self.call('clara_world', dict({'action': action}, **more))
        self.assertFalse(err, said)
        return said

    def no(self, action, **more):
        said, err = self.call('clara_world', dict({'action': action}, **more))
        self.assertTrue(err, said)
        return said

    def town(self, spot=None):
        self.world(place='town', spot=spot, trip=None)

    def join(self, item, day, hour, minute=0, month=1):
        self.at(2027, month, day, hour, minute)
        self.world(coins=50, current=0, activity=None, job=None)
        self.town()
        return self.do('buy', item=item)

    def test_market_day_is_saturday_and_ends_by_itself(self):
        self.assertIn('You are browsing', self.join('market day', 16, 10))
        self.assertEqual(self.saved()['coins'], 45)
        self.assertEqual(pic.slug_of(self.app.world_place()), 'market-day')
        self.at(2027, 1, 16, 11, 1)
        self.do('look')
        w = self.saved()
        self.assertIsNone(w.get('activity'))
        self.assertEqual(w['event_keepsakes'], ['market day'])
        self.assertEqual(w['found']['move'], 'show_basket')
        self.assertIn('beans', w['moods'])
        self.assertIn('souvenir-market-day', C.keepsakes(w, 'kitchen'))
        self.town()
        self.assertIn('already', self.no('buy', item='market day'))

    def test_only_when_it_is_on(self):
        for item, day, hour in (('market day', 15, 10), ('village fete', 10, 12), ('quiz night', 14, 12), ('quiz night', 13, 19)):
            self.at(2027, 1, day, hour)
            self.world(coins=50)
            self.town()
            self.assertIn('not on now', self.no('buy', item=item), (item, day))
        self.assertIn('You are at the village fete', self.join('village fete', 3, 12))

    def test_quiz_is_over_at_nine_and_the_prize_is_paid_once(self):
        won = lost = False
        for day, month in ((7, 1), (14, 1), (21, 1), (28, 1), (4, 2), (11, 2), (18, 2), (25, 2)):
            self.join('quiz night', day, 19, month=month)
            self.at(2027, month, day, 21, 1)
            self.do('look')
            self.do('look')
            w = self.saved()
            self.assertIsNone(w.get('activity'))
            if 'won:' in w['done']:
                won = True
            else:
                lost = True
        self.assertTrue(won and lost)
        self.assertEqual(w['quizzes']['played'], 8)
        self.assertEqual(sum('quiz night prize' in str(row) for row in w['ledger']), w['quizzes']['won'])

    def test_the_movement_is_hers_only_after(self):
        self.assertEqual(self.app.world_locked('show_coconut'), 'village fete')
        self.join('village fete', 3, 12)
        self.at(2027, 1, 3, 14, 1)
        self.do('look')
        self.assertEqual(self.app.world_locked('show_coconut'), '')

    def test_next_dates(self):
        at = datetime.datetime(2027, 1, 2, 15)          # a Saturday, after the market has stopped letting people in
        self.assertEqual(C.next_day('market day', at), datetime.date(2027, 1, 9))
        self.assertEqual(C.next_day('village fete', at), datetime.date(2027, 1, 3))
        self.assertEqual(C.next_day('quiz night', at), datetime.date(2027, 1, 7))

    def test_every_picture_is_there(self):
        for item in C.EVENTS:
            self.assertIn(C.SLUGS[item], pic.NAMES)
            self.assertTrue(pic.png(pic.moving(C.SLUGS[item]) + '.png'))
            self.assertTrue(camera.keepsakes(camera.room(C.ROOMS[item], (0, 0), 1), [C.keepsake(item)]))


if __name__ == '__main__':
    unittest.main()
