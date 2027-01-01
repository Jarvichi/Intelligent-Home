"""Her savings account: opened once with 100 buttons, paid in and out at the bank, interest by the clock."""
import datetime, os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
sys.path.insert(0, os.path.dirname(__file__))
import bank as B
import world as W
from test_outfit import Base

FRI = datetime.date(2027, 1, 1)


def opened(coins=20, today=FRI):
    w = {'coins': coins}
    B.settle(w, today, W.COINS_MAX)
    return w


class Rules(unittest.TestCase):
    def test_opened_with_a_hundred_once(self):
        w = opened()
        self.assertEqual((w['savings'], w['coins']), (100, 20))
        w['savings'] = 0
        B.settle(w, FRI, W.COINS_MAX)
        B.settle(w, datetime.date(2027, 3, 1), W.COINS_MAX)
        self.assertEqual(w['savings'], 0)

    def test_paid_on_fridays_only_and_caught_up_after_time_away(self):
        w = opened()
        B.settle(w, datetime.date(2027, 1, 7), W.COINS_MAX)          # Thursday
        self.assertEqual(w['savings'], 100)
        B.settle(w, datetime.date(2027, 1, 8), W.COINS_MAX)
        B.settle(w, datetime.date(2027, 1, 8), W.COINS_MAX)
        self.assertEqual(w['savings'], 101)
        B.settle(w, datetime.date(2027, 1, 29), W.COINS_MAX)         # three more Fridays at once
        self.assertEqual(w['savings'], 104)
        self.assertEqual([x['on'] for x in w['bank']['statement'][1:]], ['2027-01-08', '2027-01-15', '2027-01-22', '2027-01-29'])
        w2 = opened(today=datetime.date(2027, 1, 2))                  # opened on a Saturday: the next Friday
        B.settle(w2, datetime.date(2027, 1, 8), W.COINS_MAX)
        self.assertEqual(w2['savings'], 101)

    def test_parts_are_carried_over_and_interest_is_capped(self):
        w = opened()
        w['savings'] = 50
        B.settle(w, datetime.date(2027, 1, 8), W.COINS_MAX)
        self.assertEqual(w['savings'], 50)
        B.settle(w, datetime.date(2027, 1, 15), W.COINS_MAX)
        self.assertEqual(w['savings'], 51)
        w['savings'] = 5000
        B.settle(w, datetime.date(2027, 1, 22), W.COINS_MAX)
        self.assertEqual(w['savings'], 5010)

    def test_money_moves_and_never_below_nothing(self):
        w = opened()
        self.assertEqual(B.move(w, FRI, 20, True), '')
        self.assertEqual((w['savings'], w['coins']), (120, 0))
        self.assertEqual(B.move(w, FRI, 120, False), '')
        self.assertEqual((w['savings'], w['coins']), (0, 120))
        for bad in (None, 0, -1, 1.5, True, '5'):
            self.assertTrue(B.move(w, FRI, bad, True))
        self.assertTrue(B.move(w, FRI, 1, False))
        self.assertTrue(B.move(w, FRI, 121, True))
        self.assertEqual((w['savings'], w['coins']), (0, 120))


class InTheAddOn(Base):
    def world(self, **args):
        return self.call('clara_world', args)

    def saved(self):
        return self.state()['world']

    def test_the_present_arrives_by_itself_once_and_survives_restarts(self):
        # a world saved before the bank existed, as after the update
        self.app.stores['clara'].update_state(lambda s: s.__setitem__('world', dict(W.new(), job=None, post_from=0, rota_from='2027-01-13', coins=3)))
        self.assertIn('savings account', self.app.behaviour('clara')['prompt'])          # any look saves it
        self.assertEqual((self.saved()['savings'], self.saved()['coins']), (100, 3))
        for _ in range(2):
            self.app = self.make()
            self.world()
        self.assertEqual(self.saved()['savings'], 100)
        self.at(2027, 1, 16, 12)
        self.app = self.make()
        self.assertIn('"balance": 101', self.world()[0])
        self.assertNotIn('savings account', self.app.behaviour('clara')['prompt'])

    def test_she_pays_in_and_takes_out_at_the_bank(self):
        self.assertTrue(self.world(action='withdraw', amount=10)[1])                     # at home
        self.world(action='go', to='town')
        self.at(2027, 1, 13, 12, 30)
        text, err = self.world(action='withdraw', amount=60)
        self.assertFalse(err, text)
        self.assertIn('40 in your savings, 76 on you', text)
        self.assertFalse(self.world(action='deposit', amount=6)[1])
        self.assertEqual((self.saved()['savings'], self.saved()['coins'], self.saved()['spot']), (46, 70, 'bank'))
        self.assertTrue(self.world(action='withdraw', amount=47)[1])
        self.at(2027, 1, 13, 19)
        self.assertTrue(self.world(action='withdraw', amount=1)[1])                      # shut


if __name__ == '__main__':
    unittest.main()
