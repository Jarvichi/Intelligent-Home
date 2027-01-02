"""The layers of a picture with people: place, people, foreground (Andrew, 2 Jan 2027)."""
import os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import customers, neighbours, place_picture as pic, world

PEOPLE_PLACES = [world.slug(n) for n in world.TOWN] + [customers.slug(h) + e for h in neighbours.OWNERS for e in neighbours.MESS_ENDS]


def px(rows, x, y):
    return tuple(rows[y][3 * x:3 * x + 3])


class Layers(unittest.TestCase):
    def test_every_picture_with_people_has_a_foreground(self):
        for name in PEOPLE_PLACES:
            self.assertIsNotNone(pic.front_mask(name), '%s: add it to front_layers.py in claude_scripts' % name)

    def test_faces_are_never_covered(self):
        left, top, w, h = pic.FACE
        for name in PEOPLE_PLACES:
            mask = pic.front_mask(name)
            for x, y in pic.STAND:
                for row in mask[y + top:y + top + h]:
                    self.assertFalse(any(row[3 * (x + left):3 * min(pic.W, x + left + w)]), name)

    def test_people_stand_behind_the_foreground(self):
        for name in ('cafe', 'grocery-shop', 'garden-shop'):
            mask, bare = pic.front_mask(name), pic._under(name, '', None)
            shown = pic.rows(pic._with(name, None, (1, 1, 1)), pic.W, pic.H, 3)
            solid = [(x, y) for y in range(pic.H) for x in range(pic.W) if mask[y][3 * x] == 255]
            self.assertTrue(solid)
            self.assertTrue(all(px(shown, x, y) == px(bare, x, y) for x, y in solid), name)

    def test_someone_she_is_meeting_is_in_front(self):
        mask, bare = pic.front_mask('grocery-shop'), pic._under('grocery-shop', '', None)
        shown = pic.rows(pic._with('grocery-shop', None, (1, 1, 1), frozenset([1])), pic.W, pic.H, 3)
        self.assertTrue(any(mask[y][3 * x] == 255 and px(shown, x, y) != px(bare, x, y) for y in range(pic.H) for x in range(pic.W)))


if __name__ == '__main__':
    unittest.main()
