"""The electronics shop: a town place that sells the camera over the counter, with mail order as the other way."""
import datetime, os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import journey; journey.INSTANT = True     # this file is about something else: no walking, waiting or busy time (test_journey.py)
sys.path.insert(0, os.path.dirname(__file__))
import customers as C
import place_picture
import world as W
from test_outfit import Base

SHOP = 'electronics shop'


class Shop(unittest.TestCase):
    def test_shopkeeper_in_while_open_and_pictures_load(self):
        when = datetime.datetime(2027, 1, 13, 10)
        self.assertEqual(C.name(C.present(SHOP, when, W.HOURS)[0]), 'Bilberry Fuse')
        name = C.picture(SHOP, when, W.HOURS)
        self.assertLessEqual(len(name), 40)                                  # what the screen accepts
        for f in (W.slug(SHOP) + '.png', name + '.png', name + '-anim.png'):
            self.assertTrue(place_picture.png(f), f)
        self.assertEqual(W.MENU[SHOP]['camera'], W.CAMERA_PRICE)
        self.assertIn('camera', W.ITEMS)


class Buying(Base):
    def setUp(self):
        super().setUp()
        self.world()

    def world(self, **args):
        return self.call('clara_world', args)

    def put(self, **keys):
        self.app.stores['clara'].update_state(lambda s: s['world'].update(keys))

    def saved(self):
        return self.state()['world']

    def test_over_the_counter_in_town_at_once_and_never_twice(self):
        self.put(place='town', coins=50)
        text, err = self.world(action='buy', item='camera')
        self.assertFalse(err, text)
        self.assertEqual((self.saved()['coins'], self.saved()['spot'], 'camera' in self.saved()['things']), (30, SHOP, True))
        self.assertFalse(self.saved().get('order'))
        self.assertIn('already have', self.world(action='buy', item='camera')[0])
        self.assertEqual(self.saved()['coins'], 30)

    def test_already_ordered_is_not_paid_again_at_the_counter(self):
        self.put(coins=50)
        self.assertIn('mail order', self.world(action='buy', item='camera')[0])
        self.put(place='town')
        self.assertIn('Nothing more paid', self.world(action='buy', item='camera')[0])
        self.assertEqual(self.saved()['coins'], 30)

    def test_shop_shut_means_mail_order(self):
        self.put(place='town', coins=50)
        self.at(2027, 1, 13, 20)
        self.assertIn('mail order', self.world(action='buy', item='camera')[0])
        self.assertNotIn('camera', self.saved()['things'])

    def test_too_few_buttons_and_the_other_things(self):
        self.put(place='town', coins=10)
        self.assertIn('costs 20', self.world(action='buy', item='camera')[0])
        self.assertFalse(self.world(action='buy', item='batteries')[1])
        self.assertFalse(self.world(action='buy', item='torch')[1])
        self.assertEqual((self.saved()['coins'], 'torch' in self.saved()['things'], 'batteries' in self.saved()['things']), (1, True, False))


if __name__ == '__main__':
    unittest.main()
