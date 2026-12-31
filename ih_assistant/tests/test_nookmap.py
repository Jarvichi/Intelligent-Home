"""The map of The Nook: default links, the owner's own places and links, and where each resident is."""
import json, os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
sys.path.insert(0, os.path.dirname(__file__))
import nookmap as N
import world as W
from test_outfit import Base

PIE = {'op': 'add_place', 'name': 'Pie Stall', 'what': 'hot pies from a cart'}


class Map(Base):
    def change(self, **body):
        return self.app.world_map_change(body)

    def pairs(self):
        return {(x['a'], x['b']) for x in self.app.world_map()['graph']['links']}

    def test_the_default_links_are_the_games_own_routes(self):
        pairs = self.pairs()
        for pair in (('home', 'Bramble Bottom'), ('Bramble Bottom', 'library'), ('home', 'old stile'), ('old oak', 'home'),
                     ('train station', 'Lantern Bay'), ('train station', 'airport'), ('airport', 'Snowcap Peak')):
            self.assertIn(pair, pairs)
        ids = [n['id'] for n in self.app.world_map()['graph']['nodes']]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all(a in ids and b in ids for a, b in pairs))

    def test_a_new_place_is_linked_saved_and_visitable(self):
        self.assertEqual(self.app.world_map_change(PIE), (200, {'ok': True}))
        self.assertIn(('Pie Stall', 'Bramble Bottom'), self.pairs())
        self.assertEqual(N.saved(self.app.adb)['places'][0]['opens'], 9 * 60)
        self.assertIn('Bramble Bottom: go there first', self.call('clara_world', {'action': 'visit', 'place': 'Pie Stall'})[0])
        self.call('clara_world', {'action': 'go', 'to': 'town'})
        self.at(2027, 1, 13, 12, 30)
        said, err = self.call('clara_world', {'action': 'visit', 'place': 'pie stall'})
        self.assertFalse(err, said)
        self.assertIn('hot pies from a cart. Next to it: Bramble Bottom.', said)
        self.assertEqual(self.app.world_place(), 'town-centre')          # no picture of its own: the general one
        look = self.call('clara_world')[0]
        self.assertIn('hot pies from a cart', look)
        self.assertIn('at the Pie Stall', look)
        self.assertIn('at the Pie Stall', self.app.behaviour('clara')['prompt'])
        self.assertEqual([r['node'] for r in self.app.world_map()['residents']], ['Pie Stall'])
        self.assertIn('Pie Stall', self.call('clara_world', {'action': 'visit', 'place': 'moon'})[0])
        self.at(2027, 1, 13, 18, 1)          # shut: she is no longer in it
        self.assertNotIn('at the Pie Stall', self.call('clara_world')[0])
        self.assertIn('shut', self.call('clara_world', {'action': 'visit', 'place': 'Pie Stall'})[0])

    def test_removing_the_place_she_is_in(self):
        self.app.world_map_change(PIE)
        self.call('clara_world', {'action': 'go', 'to': 'town'})
        self.at(2027, 1, 13, 12, 30)
        self.call('clara_world', {'action': 'visit', 'place': 'Pie Stall'})
        self.assertEqual(self.change(op='remove_place', name='pie stall')[0], 200)
        self.assertIsNone(self.state()['world']['spot'])
        self.assertNotIn(('Pie Stall', 'Bramble Bottom'), self.pairs())
        self.assertFalse(self.call('clara_world', {'action': 'go', 'to': 'home'})[1])

    def test_links_are_the_owners_to_add_and_remove_and_the_games_are_fixed(self):
        self.assertEqual(self.change(op='add_link', a='library', b='pub')[0], 200)
        self.assertIn(('library', 'pub'), self.pairs())
        for body in ({'op': 'add_link', 'a': 'pub', 'b': 'library'}, {'op': 'add_link', 'a': 'pub', 'b': 'pub'},
                     {'op': 'add_link', 'a': 'pub', 'b': 'moon'}, {'op': 'remove_link', 'a': 'home', 'b': 'Bramble Bottom'},
                     {'op': 'remove_place', 'name': 'library'}, {'op': 'other'}):
            self.assertEqual(self.app.world_map_change(body)[0], 400, body)
        self.assertEqual(self.change(op='remove_link', a='pub', b='library')[0], 200)
        self.assertNotIn(('library', 'pub'), self.pairs())

    def test_bad_places_are_refused_and_nothing_is_saved(self):
        self.app.world_map_change(PIE)
        for extra in ({'name': 'x'}, {'name': 'a' * 31}, {'name': 'Library'}, {'name': 'pie stall'}, {'name': 'town'},
                      {'name': '<b>'}, {'name': 'two\nlines <'}, {'what': ''}, {'what': 'x' * 81}, {'what': 'say "{x}"'},
                      {'opens': '25:00'}, {'opens': '18:00', 'shuts': '09:00'}, {'next_to': 'moon'}):
            body = dict(PIE, name='Tea Hut', **{k: v for k, v in extra.items() if k != 'name'})
            body.update(extra)
            self.assertEqual(self.app.world_map_change(body)[0], 400, extra)
        self.assertEqual([p['name'] for p in N.saved(self.app.adb)['places']], ['Pie Stall'])
        for i in range(N.PLACES_MAX - 1):
            self.assertEqual(self.app.world_map_change(dict(PIE, name='Stall %d' % i, next_to='none'))[0], 200)
        self.assertEqual(self.app.world_map_change(dict(PIE, name='One more'))[0], 400)

    def test_every_resident_is_shown_from_their_own_world(self):
        self.app = self.make(town_residents=['clara', 'rob'])
        self.assertEqual([(r['key'], r['node']) for r in self.app.world_map()['residents']], [('clara', 'home'), ('rob', 'home')])
        self.app._world(lambda w, now: W.set_off(w, now, 'town', 'bike'), who='rob')
        self.at(2027, 1, 13, 12, 30)
        self.assertEqual({r['key']: r['node'] for r in self.app.world_map()['residents']}, {'clara': 'home', 'rob': 'Bramble Bottom'})

    def test_off_means_no_writes(self):
        self.app = self.make(clara_world=False)
        self.assertEqual(self.app.world_map_change(PIE)[0], 409)
        self.assertEqual(N.saved(self.app.adb)['places'], [])


if __name__ == '__main__':
    unittest.main()
