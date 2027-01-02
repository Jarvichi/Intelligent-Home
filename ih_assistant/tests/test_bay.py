"""The places of Lantern Bay: visiting them, the holiday money, and their moving pictures."""
import os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import journey; journey.INSTANT = True     # this file is about something else: no walking, waiting or busy time (test_journey.py)
sys.path.insert(0, os.path.dirname(__file__))
import bay
import feelings
import nookmap
import place_picture
import world as W
from test_outfit import Base, ts

NOON = ts(2027, 1, 13, 12)          # a Wednesday
DAY = 86400


def there(now=NOON, days=2, **more):
    """A world on holiday at Lantern Bay, well after arriving."""
    w = W.new()
    w['holiday'] = dict({'to': 'Lantern Bay', 'leaves': now - 9000, 'flies': now - 3600, 'lands': now - 3600, 'back': now + days * DAY,
                         'by': 'train', 'purse': 50}, **more)
    return w


class Rules(unittest.TestCase):
    def test_only_there_open_and_not_in_bed(self):
        self.assertRaisesRegex(W.WorldError, 'you have to be there', W.visit_bay, W.new(), 'fudge shop', NOON)
        w = there()
        self.assertRaisesRegex(W.WorldError, 'there is', W.visit_bay, w, 'moon', NOON)
        self.assertRaisesRegex(W.WorldError, '8:00 to 10:00 and 18:00 to 21:00', W.visit_bay, w, 'kittiwake restaurant', NOON)
        W.visit_bay(w, 'fudge shop', NOON)
        self.assertEqual((w['holiday']['spot'], w['holiday']['at']), ('fudge shop', int(NOON)))
        W.visit_bay(w, 'fudge shop', NOON + 500)
        self.assertEqual(w['holiday']['at'], int(NOON))                    # still inside, not at the door again
        W.settle(w, ts(2027, 1, 13, 18))
        self.assertNotIn('spot', w['holiday'])                             # it shut
        self.assertRaisesRegex(W.WorldError, 'in bed', W.visit_bay, there(in_bed=True), 'fudge shop', NOON)
        self.assertRaisesRegex(W.WorldError, 'train', W.visit_bay, there(days=0), 'fudge shop', NOON)

    def test_the_holiday_money_is_spent_first(self):
        w = there()
        w['coins'] = 30
        W.visit_bay(w, 'shell shop', NOON)
        self.assertEqual(W.buy(w, NOON, 'shell box'), 'bought')
        self.assertEqual((w['holiday']['purse'], w['coins'], w['ledger']), (40, 30, []))
        self.assertEqual(W.buy(w, NOON, 'shell box'), 'owned')
        self.assertEqual(w['holiday']['purse'], 40)
        w['holiday']['purse'] = 3
        self.assertEqual(W.buy(w, NOON, 'shell necklace'), 'bought')
        self.assertEqual((w['holiday']['purse'], w['coins']), (0, 25))
        self.assertEqual(W.buy(w, NOON, 'listen to the conch'), 'done')
        w['coins'] = 1
        self.assertRaisesRegex(W.WorldError, 'you have 1', W.buy, w, NOON, 'ice cream')

    def test_carts_anywhere_the_rest_only_at_its_place(self):
        w = there()
        self.assertEqual(W.buy(w, NOON, 'ice cream'), 'bought')
        self.assertRaisesRegex(W.WorldError, 'trinket shop', W.buy, w, NOON, 'sun hat')
        W.visit_bay(w, 'trinket shop', NOON)
        self.assertEqual(W.buy(w, NOON, 'postcard'), 'bought')
        self.assertEqual(w['holiday']['purse'], 44)

    def test_supper_is_not_served_at_breakfast_and_the_claw_pays_only_toys(self):
        w = there(ts(2027, 1, 13, 9))
        W.visit_bay(w, 'kittiwake restaurant', ts(2027, 1, 13, 9))
        self.assertRaisesRegex(W.WorldError, 'served', W.buy, w, ts(2027, 1, 13, 9), 'hotel supper')
        W.visit_bay(w, 'lantern arcade', NOON)
        coins = w['coins']
        won = int(NOON) - int(NOON) % 3
        self.assertEqual([W.buy(w, won + 1, 'claw machine'), W.buy(w, won, 'claw machine'), W.buy(w, won, 'claw machine')],
                         ['played', 'won', 'played'])
        self.assertIn(bay.PRIZE, w['things'])
        self.assertEqual(w['coins'], coins)

    def test_a_holiday_saved_before_the_purse_and_a_day_trip(self):
        old = there(days=0)['holiday']
        del old['purse']
        old['back'] = old['lands'] + 3 * DAY + W.RIDE_MINUTES * 60
        self.assertEqual(W.holiday_money(old), 150)
        self.assertEqual(W.holiday_money(dict(old, day=True)), 0)

    def test_the_train_takes_the_money_as_the_purse(self):
        w = W.new()
        w.update(place='town', coins=200, ticket={'to': 'Lantern Bay', 'from': 0, 'nights': 3})
        W.take_train(w, NOON)
        self.assertEqual((w['coins'], w['holiday']['purse']), (50, 150))


STILL = ('fossil-museum-inside', 'lantern-workshop-inside', 'trinket-shop-inside')
WINDOWLESS = STILL + ('kittiwake-hotel-inside',)


class Pictures(unittest.TestCase):
    def test_every_picture_with_a_sky_follows_it(self):
        for slug in [s for p in bay.PLACES.values() for s in (p['outside'], p['inside']) if s and s != 'train-station']:
            name = place_picture.moving(slug)
            night = place_picture.under_sky(name, 2, 3)
            if slug in WINDOWLESS:
                self.assertEqual(night, name, slug)
                continue
            self.assertEqual(night, name + '-w23', slug)
            self.assertNotEqual(place_picture.png(night + '.png'), place_picture.png(name + '.png'), slug)
            text = place_picture.loop_text(night + '-loop.txt')
            self.assertEqual(text, place_picture.loop_text(name + '-loop.txt'))
            _, frames, _, *n = [int(v) for v in text.split()]
            width, height = max(n[2::4]), sum(n[3::4]) * frames
            self.assertEqual(len(place_picture.rows(place_picture.png(night + '-loop.png'), width, height, 3)), height, slug)

    def test_every_place_has_pictures_the_screen_can_move(self):
        for name, p in bay.PLACES.items():
            for slug in (p['outside'], p['inside']):
                if not slug:
                    continue
                alias = place_picture.moving(slug)
                self.assertEqual(place_picture.slug_of(alias), slug)
                if slug == 'train-station' or slug in STILL:               # nothing there that would move
                    self.assertEqual(alias, slug)
                    self.assertTrue(place_picture.png(alias + '.png'))
                    continue
                self.assertRegex(alias, r'^own-[0-9a-f]{12}$')
                still = place_picture.png(alias + '.png')
                ms, frames, boxes, *rest = [int(n) for n in place_picture.loop_text(alias + '-loop.txt').split()]
                sizes = [rest[i:i + 4] for i in range(0, 4 * boxes, 4)]
                width, height = max(s[2] for s in sizes), sum(s[3] for s in sizes)
                self.assertLessEqual(boxes, nookmap.BOXES_MAX)
                self.assertLessEqual(sum(s[2] * s[3] for s in sizes), nookmap.BOXES_AREA)
                self.assertLessEqual(width * height * frames, nookmap.ATLAS_AREA)
                self.assertTrue(nookmap.MS_MIN <= ms <= nookmap.MS_MAX and 2 <= frames <= nookmap.FRAMES_MAX)
                self.assertEqual(len(place_picture.rows(still, 448, 368, 3)), 368)
                atlas = place_picture.png(alias + '-loop.png')
                self.assertEqual(len(place_picture.rows(atlas, width, height * frames, 3)), height * frames)

    def test_the_map_has_them_under_lantern_bay(self):
        doc = {'places': [], 'links': [], 'whats': {}, 'hidden': [], 'pictures': {}, 'asked': {}}
        graph = nookmap.graph(doc)
        nodes = {n['id']: n for n in graph['nodes']}
        self.assertEqual(set(nookmap.next_to(doc, 'Lantern Bay')) - {nookmap.STATION}, set(bay.PLACES))
        for name in bay.PLACES:
            self.assertEqual((nodes[name]['kind'], nodes[name]['may_ask']), ('bay', False))
            self.assertTrue(os.path.exists(os.path.join(nookmap.FOLDER, nodes[name]['picture'] + '.png')), name)

    def test_outsides_count_as_out_of_doors(self):
        self.assertIn('winkle-light', feelings.OUT_AND_ABOUT)
        self.assertNotIn('winkle-light-inside', feelings.OUT_AND_ABOUT)


class InTheAddOn(Base):
    def world(self, **args):
        return self.call('clara_world', args)

    def put(self, w):
        self.app.stores[W.KEY].update_state(lambda s: s.__setitem__('world', w))

    def shown(self):
        return place_picture.slug_of(self.app.world_place())

    def test_visit_look_buy_and_the_screen(self):
        self.at(2027, 1, 13, 12)
        self.put(there(self.app.clock()))
        self.assertEqual(self.shown(), 'lantern-bay')
        text, err = self.world(action='visit', place='fudge shop')
        self.assertFalse(err, text)
        self.assertIn('at the fudge shop', text)
        self.assertEqual(self.shown(), 'fudge-shop')
        self.at(2027, 1, 13, 12, 3)
        self.assertEqual(self.shown(), 'fudge-shop-inside')
        text, err = self.world(action='buy', item='vanilla fudge')
        self.assertFalse(err, text)
        self.assertIn('47 buttons of holiday money left', text)
        look = self.world()[0]
        self.assertIn('at_lantern_bay', look)
        self.assertIn('"holiday_money_left":47', look)
        self.assertFalse(self.world(action='visit', place='lantern station')[1])
        self.at(2027, 1, 13, 12, 9)
        self.assertEqual(self.app.world_place(), 'train-station')
        self.app.world_bedtime()
        self.assertEqual(self.app.world_place(), 'hotel-room')
        self.app.world_get_up()
        self.assertEqual(self.app.world_place(), 'lantern-bay')


if __name__ == '__main__':
    unittest.main()
