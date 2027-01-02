"""Good moods and treats (rewards.py, task 951): activities and treats grant a mood that wears off; nothing is ever taken for not going."""
import json, os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import journey; journey.INSTANT = True     # this file is about something else: no walking, waiting or busy time (test_journey.py)
sys.path.insert(0, os.path.dirname(__file__))
import feelings as F
import place_picture as pic
import rewards as R
import screen_moves
import world as W
from test_cures import PLACE, Screen
from test_outfit import Base, ts
from test_tired import IDLE
import test_tired


class Rewards(Base):
    tick = test_tired.Tired.tick

    def setUp(self):
        super().setUp()
        self.app.ha = self.ha = Screen()
        self.at(2027, 1, 13, 10)
        self.call('clara_world', {})
        self.world(coins=100)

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

    def moods(self):
        return sorted(json.loads(self.do('look'))['good_moods'])

    def test_every_treat_is_sold_and_every_mood_has_a_movement(self):
        for item, t in R.TREATS.items():
            self.assertEqual(W.MENU[t[0]][item], t[1])
            self.assertIn(item, W.ITEMS)
            self.assertIn(t[2], R.MOODS)
        shipped = {m['name'] for m in screen_moves.SHIPPED}
        for move in screen_moves.SHIPPED:
            screen_moves.clean(move)
        self.assertTrue(set(R.MOVES.values()) <= shipped)
        for spot in ('bakery', 'sweet shop', 'ice-cream van', 'flower stall'):
            self.assertTrue(pic.png(W.slug(spot) + '.png'))

    def test_a_bun_costs_buttons_and_the_mood_wears_off(self):
        self.town()
        self.assertIn('full of beans for 3 hours', self.do('buy', item='iced bun'))
        self.assertEqual((self.saved()['coins'], self.saved().get('treats', {})), (97, {}))
        self.assertIn('FULL OF BEANS until 13:00', self.app.mood_line('clara'))
        self.at(2027, 1, 13, 13, 1)
        self.assertEqual((self.moods(), self.app.mood_line('clara')), ([], ''))
        self.assertEqual(self.saved()['coins'], 97)                   # nothing lost for the mood ending

    def test_again_extends_but_does_not_pile_up(self):
        w = {}
        R.grant(w, 'proud', 100)
        R.grant(w, 'proud', 200)
        self.assertEqual(w['moods'], {'proud': 200 + 4 * 3600})

    def test_too_dear_costs_nothing(self):
        self.town()
        self.world(coins=1)
        self.no('buy', item='rainbow sundae')
        self.assertEqual((self.saved()['coins'], self.saved().get('moods', {})), (1, {}))

    def test_shut_shop(self):
        self.at(2027, 1, 13, 17)
        self.town()
        self.no('buy', item='iced bun')

    def test_sweets_go_in_her_pocket(self):
        self.town()
        self.do('buy', item='sherbet lemons')
        self.assertEqual(self.saved()['treats'], {'sherbet lemons': 3})
        self.assertEqual(self.moods(), [])
        self.do('treat', item='sherbet lemons')
        self.assertEqual((self.saved()['treats'], self.moods()), ({'sherbet lemons': 2}, ['full of beans']))
        self.do('buy', item='sherbet lemons')
        self.do('buy', item='sherbet lemons')
        self.no('buy', item='sherbet lemons')                          # plenty: nothing paid
        self.assertEqual((self.saved()['treats']['sherbet lemons'], self.saved()['coins']), (8, 85))
        self.no('treat', item='bath bomb')

    def test_a_bath_bomb_is_used_at_home_and_rewards_when_done(self):
        self.town()
        self.do('buy', item='bath bomb')
        self.no('treat', item='bath bomb')                             # not in town
        self.world(place='home', spot=None)
        self.do('treat', item='bath bomb')
        self.assertEqual(self.ha.now[PLACE], 'bathroom')
        self.assertIn('fizzing bubble bath', self.do('look'))
        self.assertEqual(self.moods(), [])
        self.at(2027, 1, 13, 10, 21)
        self.assertEqual(self.moods(), ['relaxed'])
        self.app.tick_tired('clara', IDLE)
        self.assertEqual(self.ha.now[PLACE], 'auto')

    def test_called_away_the_treat_goes_back(self):
        self.world(treats={'bunch of tulips': 1})
        self.do('treat', item='bunch of tulips')
        self.do('go', to='town', by='bike')
        self.assertEqual(self.moods(), [])
        self.assertEqual(self.saved()['treats'], {'bunch of tulips': 1})
        self.assertNotIn('treat', self.saved())

    def test_spa_salon_hike_and_holiday(self):
        self.town()
        self.assertIn('relaxed for 3 hours', self.do('buy', item='spa hour'))
        self.do('buy', item='haircut')
        self.assertEqual(self.moods(), ['proud', 'relaxed'])
        w = self.saved()
        w.update(place='home', hike={'started': 0, 'ends': ts(2027, 1, 13, 12)}, holiday=None)
        W.settle(w, ts(2027, 1, 13, 12, 1), None)
        self.assertIn('beans', R.active(w, ts(2027, 1, 13, 12, 1)))
        w.update(holiday={'to': 'Lantern Bay', 'back': ts(2027, 1, 13, 13), 'day': True})
        W.settle(w, ts(2027, 1, 13, 13, 1), None)
        self.assertIn('inspired', R.active(w, ts(2027, 1, 13, 13, 1)))

    def test_full_of_beans_ends_tiredness_and_shows_on_her_screen(self):
        self.tick(2027, 1, 13, 23, 1)
        self.assertTrue(self.tick(2027, 1, 14, 9))
        self.town()
        self.do('buy', item='iced bun')
        self.ha.gestures.clear()
        self.assertFalse(self.tick(2027, 1, 14, 9, 1))
        self.assertEqual(self.ha.gestures, ['mood_beans'])
        self.tick(2027, 1, 14, 9, 3)
        self.assertEqual(self.ha.gestures, ['mood_beans'])             # not again so soon
        self.assertFalse(self.tick(2027, 1, 14, 13))                   # gone, and still not tired
        self.assertEqual(self.ha.gestures, ['mood_beans'])

    def test_no_movement_while_the_screen_is_busy(self):
        self.town()
        self.do('buy', item='iced bun')
        self.ha.speaker, self.ha.gestures = 'responding', []
        self.tick(2027, 1, 13, 10, 10)
        self.assertEqual(self.ha.gestures, [])

    def test_chat_turns_only_and_only_hers(self):
        self.town()
        self.do('buy', item='iced bun')
        self.assertEqual(self.app.mood_line('rob'), '')


if __name__ == '__main__':
    unittest.main()
