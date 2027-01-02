"""Task 926: the town hall, the mayor and clerk, and the parish newsletter that comes in the post."""
import datetime, os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import journey; journey.INSTANT = True     # this file is about something else: no walking, waiting or busy time (test_journey.py)
sys.path.insert(0, os.path.dirname(__file__))
import customers as C
import newsletter as N
import place_picture
import world as W
from test_outfit import Base

UTC = datetime.timezone.utc


def ts(*a):
    return datetime.datetime(*a, tzinfo=UTC).timestamp()


def names(spot, *a):
    return [C.name(n) for n in C.present(spot, datetime.datetime(*a), W.HOURS)]


class Hall(unittest.TestCase):
    def test_the_mayor_and_clerk_are_in_at_their_hours(self):
        self.assertEqual(names('town hall', 2027, 1, 4, 10, 0)[:2], ['Mayor Jenkins', 'Clerk Addams'])
        self.assertIn('Clerk Addams', names('town hall', 2027, 1, 4, 9, 0))
        self.assertNotIn('Mayor Jenkins', names('town hall', 2027, 1, 4, 9, 0))
        self.assertNotIn('Clerk Addams', names('town hall', 2027, 1, 4, 12, 30))
        self.assertEqual(names('town hall', 2027, 1, 4, 16, 30), [])
        self.assertFalse(any(C.stranger(n) for n in C.regulars('town hall')))

    def test_the_picture_with_them_in_it(self):
        name = C.picture('town hall', datetime.datetime(2027, 1, 4, 10), W.HOURS)
        self.assertRegex(name, r'^town-hall-c4344\d\d$')
        self.assertLessEqual(len(name), 40)                    # what the screen accepts
        self.assertTrue(place_picture.png('town-hall.png'))
        self.assertNotEqual(place_picture.png(name + '.png'), place_picture.png('town-hall.png'))


class Post(unittest.TestCase):
    def test_a_fortnight_apart_and_then_no_more(self):
        first = ts(2027, 1, 4, 15)
        self.assertEqual(N.arrived(first, first), 1)
        self.assertEqual(N.arrived(first, ts(2027, 1, 18, 7, 59)), 1)
        self.assertEqual(N.arrived(first, ts(2027, 1, 18, 8)), 2)
        self.assertEqual(N.arrived(first, ts(2028, 1, 1)), len(N.ISSUES))
        self.assertIn('NIGHTCLUB', N.ISSUES[0][1])

    def test_told_only_while_new_and_unread(self):
        first = ts(2027, 1, 4, 15)
        self.assertEqual(N.fresh(first, 0, first), N.ISSUES[0][0])
        self.assertEqual(N.fresh(first, 1, first), '')
        self.assertEqual(N.fresh(first, 0, ts(2027, 1, 8, 15)), '')


class InTheAddOn(Base):
    def world(self, **args):
        return self.call('clara_world', args)

    def prompt(self):
        return self.app.behaviour('clara')['prompt']

    def test_she_is_told_reads_it_and_nothing_is_sent(self):
        self.assertIn('"unread":1', self.world()[0])
        self.assertIn('the post has brought "%s"' % N.ISSUES[0][0], self.prompt())
        sent = list(self.app.discord['clara'].__dict__.items())
        text, err = self.world(action='post')
        self.assertFalse(err, text)
        self.assertIn('NIGHTCLUB', text)
        self.assertNotIn('the post has brought', self.prompt())
        self.assertIn('NIGHTCLUB', self.world(action='post')[0])          # the latest again
        self.assertEqual(sent, list(self.app.discord['clara'].__dict__.items()))
        self.at(2027, 3, 20, 12)                                          # all four have come: oldest unread first
        for title, _ in N.ISSUES[1:]:
            self.assertTrue(self.world(action='post')[0].startswith(title))
        self.assertEqual(self.state()['world']['post_read'], len(N.ISSUES))

    def test_a_world_saved_before_gets_its_first_issue_once(self):
        old = W.new()
        self.app.stores['clara'].update_state(lambda s: s.__setitem__('world', old))
        self.prompt()
        first = self.state()['world']['post_from']
        self.at(2027, 1, 14, 12)
        self.prompt()
        self.assertEqual(self.state()['world']['post_from'], first)

    def test_she_can_visit_the_town_hall(self):
        self.world(action='go', to='town')
        self.at(2027, 1, 13, 14)
        text, err = self.world(action='visit', place='town hall')
        self.assertFalse(err, text)
        self.assertIn('Mayor Jenkins', self.prompt())
        self.assertTrue(self.app.world_place().startswith('town-hall-c4344'))


if __name__ == '__main__':
    unittest.main()
