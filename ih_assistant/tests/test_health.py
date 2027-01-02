"""Task 929: the pharmacy and the doctor's surgery. Medicine costs buttons and shortens a cold; the doctor is free."""
import datetime, os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import journey; journey.INSTANT = True     # this file is about something else: no walking, waiting or busy time (test_journey.py)
sys.path.insert(0, os.path.dirname(__file__))
import customers as C
import feelings as F
import place_picture
import world as W
from test_outfit import Base


class Cold(unittest.TestCase):
    def test_one_day_shorter_once_and_never_before_today(self):
        state = {'since': '2027-01-13', 'days': 4}
        day = datetime.date(2027, 1, 13)
        self.assertTrue(F.remedy(state, day))
        self.assertEqual(state['days'], 3)
        self.assertFalse(F.remedy(state, day))
        for state, at in (({'since': '2027-01-10', 'days': 4}, day), ({}, day)):      # last day, well
            self.assertFalse(F.remedy(state, at))


class Staff(unittest.TestCase):
    def test_they_are_in_while_open_and_have_pictures(self):
        for spot, who in (('pharmacy', 'Mrs Honeysett'), ('surgery', 'Dr Fairweather')):
            when = datetime.datetime(2027, 1, 13, 10)
            self.assertEqual(C.name(C.present(spot, when, W.HOURS)[0]), who)
            name = C.picture(spot, when, W.HOURS)
            self.assertLessEqual(len(name), 40)
            self.assertRegex(name, r'^[a-z0-9-]+$')
            for f in (spot + '.png', name + '.png', name + '-anim.png'):
                self.assertTrue(place_picture.png(f), f)
        self.assertEqual([C.PEOPLE[n][1] for n in (0, 42, 43)], ['Mrs Pennywhistle', 'Mayor Jenkins', 'Clerk Addams'])   # numbers never move


class InTheAddOn(Base):
    def world(self, **args):
        return self.call('clara_world', args)

    def cold(self, since='2027-01-13', days=4):
        self.app.stores['clara'].update_state(lambda s: s.__setitem__('feelings', {'since': since, 'days': days}))

    def in_town(self):
        self.world(action='go', to='town')
        self.at(2027, 1, 13, 14)

    def test_the_remedy_costs_buttons_and_shortens_the_cold(self):
        self.cold()
        self.assertIn('sells a remedy', self.app.behaviour('clara')['prompt'])
        self.in_town()
        text, err = self.world(action='buy', item='cold remedy')
        self.assertFalse(err, text)
        self.assertEqual((self.state()['feelings']['days'], self.state()['world']['coins']), (3, 8))
        self.assertTrue(self.world(action='buy', item='cold remedy')[1])
        self.assertEqual(self.state()['world']['coins'], 8)
        self.assertNotIn('sells a remedy', self.app.behaviour('clara')['prompt'])

    def test_nothing_is_taken_when_well_or_short_of_buttons(self):
        self.in_town()
        self.assertIn('not got a cold', self.world(action='buy', item='cold remedy')[0])
        self.cold()
        self.app.stores['clara'].update_state(lambda s: s['world'].update(coins=2))
        self.assertTrue(self.world(action='buy', item='cold remedy')[1])
        self.assertEqual((self.state()['feelings'], self.state()['world']['coins']), ({'since': '2027-01-13', 'days': 4}, 2))

    def test_the_doctor_is_free_and_her_note_means_no_missed_shift(self):
        self.in_town()
        self.app.stores['clara'].update_state(lambda s: s['world'].update(job='garden shop'))
        coins = self.state()['world']['coins']
        self.assertIn('splendidly well', self.world(action='doctor')[0])
        self.cold()
        text, err = self.world(action='doctor')
        self.assertFalse(err, text)
        self.assertIn('Saturday 16 January', text)
        self.world(action='doctor')
        w = self.state()['world']
        self.assertEqual((w['coins'], w['leave']), (coins, [['2027-01-13', '2027-01-16']]))
        self.at(2027, 1, 18, 9)
        self.world()
        self.assertEqual((self.state()['world'].get('missed', []), self.state()['world']['job']), ([], 'garden shop'))

    def test_the_surgery_must_be_open_and_she_must_be_there(self):
        self.assertTrue(self.world(action='doctor')[1])           # at home
        self.in_town()
        self.at(2027, 1, 13, 19)
        self.assertIn('shut', self.world(action='doctor')[0])


if __name__ == '__main__':
    unittest.main()
