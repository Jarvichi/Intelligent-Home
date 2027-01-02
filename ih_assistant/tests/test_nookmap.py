"""The map of The Nook: default links, the owner's own places and links, and where each resident is."""
import base64, io, json, os, struct, sys, unittest, zlib

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import journey; journey.INSTANT = True     # this file is about something else: no walking, waiting or busy time (test_journey.py)
sys.path.insert(0, os.path.dirname(__file__))
import feelings as F
import houserooms as H
import nookmap as N
import place_picture as P
import ui_server as U
import world as W
from test_outfit import Base

class House(Base):
    def test_home_has_rooms_with_pictures_and_no_crossed_layout(self):
        h = self.app.world_map()['house']
        at = {r['id']: (r['col'], r['row']) for r in h['rooms']}
        self.assertEqual(len(at), len(F.PLACES))
        self.assertEqual({r['name'] for r in h['rooms']}, {{'lights': 'soft lights'}.get(p, p) for p in F.PLACES})
        self.assertEqual(len(set(at.values())), len(at))
        for r in h['rooms']:
            self.assertTrue(U.picture('/api/picture/%s.png' % r['picture']), r['picture'])
        for a, b in h['links']:
            self.assertEqual(max(abs(at[a][0] - at[b][0]), abs(at[a][1] - at[b][1])), 1, (a, b))

    def test_the_room_is_marked_only_when_the_screen_said_so_lately(self):
        self.assertEqual(self.app.world_map()['house']['now'], '')
        for said, room in (('snug', 'snug'), ('dressing room', 'dressing'), ('lights', 'lights')):
            self.app.stores['clara'].update_state(lambda s: s.__setitem__('feelings', {'place': said, 'at': self.t[0]}))
            self.assertEqual(self.app.world_map()['house']['now'], room)
        self.t[0] += H.FRESH_S
        self.assertEqual(self.app.world_map()['house']['now'], '')
        self.assertEqual(H.view({'place': 'snug', 'at': 100}, 100, False)['note'], 'She is not at home just now.')


PIE = {'op': 'add_place', 'name': 'Pie Stall', 'what': 'hot pies from a cart'}


class Map(Base):
    def make(self, **extra):
        return super().make(**dict({'town_neighbours': False, 'clara_habits': False}, **extra))      # she stays where she is put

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
        self.at(2027, 1, 13, 23, 0)          # a neighbour is where their diary or routine says (neighbours.py): asleep at home
        self.assertEqual([(r['key'], r['node']) for r in self.app.world_map()['residents']], [('clara', 'home'), ('rob', 'mill cottage')])
        self.app._world(lambda w, now: W.set_off(w, now, 'town', 'bike'), who='rob')
        self.at(2027, 1, 13, 23, 1)
        self.assertEqual({r['key']: r['node'] for r in self.app.world_map()['residents']}, {'clara': 'home', 'rob': 'home'})     # still on the way

    def test_off_means_no_writes(self):
        self.app = self.make(clara_world=False)
        self.assertEqual(self.app.world_map_change(PIE)[0], 409)
        self.assertEqual(N.saved(self.app.adb)['places'], [])


def png(colour=2, size=(448, 368), how=0, pixel=(10, 20, 30, 255)):
    n = 3 if colour == 2 else 4
    raw = (bytes([how]) + bytes(pixel[:n]) * size[0]) * size[1]
    chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', size[0], size[1], 8, colour, 0, 0, 0))
            + chunk(b'tEXt', b'a\0secret') + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))


def b64(data):
    return base64.b64encode(data).decode()


class Inbox:
    def __init__(self, fail=False):
        self.sent, self.fail = [], fail

    def __call__(self, req, timeout=0):
        if self.fail:
            raise OSError('down')
        self.sent.append((req.full_url, json.loads(req.data)))
        return io.BytesIO(b'{}')


class Editing(Base):
    def make(self, **extra):
        return super().make(**dict({'town_neighbours': False}, **extra))

    def change(self, **body):
        code, out = self.app.world_map_change(body)
        return code if code == 200 else (code, out['why'])

    def graph(self):
        return self.app.world_map()['graph']

    def node(self, name):
        return next(n for n in self.graph()['nodes'] if n['id'] == name)

    def pairs(self):
        return {(x['a'], x['b']) for x in self.graph()['links']}

    def in_town(self):
        self.call('clara_world', {'action': 'go', 'to': 'town'})
        self.at(2027, 1, 13, 12, 30)

    def test_places_show_a_shipped_picture_or_none(self):
        self.app.world_map_change(PIE)
        got = {n['id']: n['picture'] for n in self.graph()['nodes']}
        self.assertEqual((got['library'], got['Bramble Bottom'], got['old stile'], got['Lantern Bay']), ('library', 'town-centre', 'old-stile', 'lantern-bay'))
        self.assertEqual({n for n, p in got.items() if not p}, {'home', 'airport', 'Pie Stall'})
        self.assertFalse(self.node('home')['may_ask'])
        self.assertTrue(self.node('Pie Stall')['may_ask'])

    def test_edit_a_place_keeps_links_and_the_one_in_it(self):
        self.app.world_map_change(PIE)
        self.change(op='add_link', a='Pie Stall', b='library')
        self.in_town()
        self.call('clara_world', {'action': 'visit', 'place': 'Pie Stall'})
        self.assertEqual(self.change(op='edit_place', name='pie stall', to='Cake Stall', what='cakes', opens='08:00', shuts='20:00'), 200)
        self.assertEqual(self.state()['world']['spot'], 'Cake Stall')
        self.assertIn(('Cake Stall', 'library'), self.pairs())
        self.assertIn('at the Cake Stall', self.call('clara_world')[0])
        self.assertEqual(self.change(op='edit_place', name='Cake Stall', what='cakes', opens='08:00', shuts='09:00'), 200)      # now shut
        self.assertIsNone(self.state()['world']['spot'])
        for extra in ({'to': 'library'}, {'name': 'library'}, {'what': ''}):
            self.assertEqual(self.change(**dict({'op': 'edit_place', 'name': 'Cake Stall', 'what': 'x'}, **extra))[0], 400, extra)

    def test_a_game_places_description_only(self):
        self.assertEqual(self.change(op='describe', name='library', what='a quiet corner with a cat'), 200)
        self.assertEqual(self.node('library')['what'], 'a quiet corner with a cat')
        self.in_town()
        self.assertIn('a quiet corner with a cat.', self.call('clara_world', {'action': 'visit', 'place': 'library'})[0])
        self.assertIn('a quiet corner with a cat', self.call('clara_world', {'about': 'Bramble Bottom'})[0])      # a long look leaves the map out
        self.assertEqual(self.change(op='describe', name='library', what=''), 200)
        self.assertEqual(self.node('library')['what'], W.TOWN['library'])
        self.assertEqual(self.change(op='describe', name='library', what='{x}\n<b>')[0], 400)
        self.assertEqual(self.change(op='edit_place', name='library', to='Books', what='x')[0], 400)

    def test_game_links_are_hidden_and_restored_and_strand_nobody(self):
        for a, b, _ in N.builtin_links():
            self.assertEqual(self.change(op='hide_link', a=a, b=b), 200)
        self.assertEqual(self.graph()['links'], [])
        self.assertEqual(self.change(op='add_link', a='home', b='Bramble Bottom')[0], 400)
        self.assertFalse(self.call('clara_world', {'action': 'go', 'to': 'town'})[1])
        self.at(2027, 1, 13, 12, 30)
        self.assertFalse(self.call('clara_world', {'action': 'visit', 'place': 'library'})[1])
        self.assertEqual(self.change(op='restore_link', a='Bramble Bottom', b='home'), 200)
        self.assertEqual(self.pairs(), {('home', 'Bramble Bottom')})
        self.assertEqual(self.change(op='hide_link', a='library', b='pub')[0], 400)

    def test_edit_an_own_link(self):
        self.change(op='add_link', a='library', b='pub')
        self.assertEqual(self.change(op='edit_link', a='pub', b='library', to_a='library', to_b='bar'), 200)
        self.assertIn(('library', 'bar'), self.pairs())
        self.assertNotIn(('library', 'pub'), self.pairs())
        self.assertEqual(self.change(op='edit_link', a='library', b='bar', to_a='bar', to_b='bar')[0], 400)
        self.assertIn(('library', 'bar'), self.pairs())
        self.assertEqual(self.change(op='edit_link', a='home', b='Bramble Bottom', to_a='home', to_b='bar')[0], 400)

    def test_an_imported_picture_is_validated_shown_and_removed(self):
        self.app.world_map_change(PIE)
        for bad in ('!!', b64(b'nope'), b64(png(size=(447, 368))), b64(png()[:-20]), b64(png(how=7)), None):
            self.assertEqual(self.change(op='set_picture', name='Pie Stall', png=bad)[0], 400)
        for name in ('library', 'home', 'moon'):
            self.assertEqual(self.change(op='set_picture', name=name, png=b64(png()))[0], 400, name)
        self.assertEqual(self.change(op='set_picture', name='Pie Stall', png=b64(png(6, how=1, pixel=(0, 0, 0, 0)))), 200)
        first = self.node('Pie Stall')['picture']
        self.assertRegex(first, r'^own-[0-9a-f]{12}$')
        self.assertEqual(self.change(op='set_picture', name='Pie Stall', png=b64(png(how=2))), 200)
        name = self.node('Pie Stall')['picture']
        stored = P.png(name + '.png')
        self.assertNotIn(b'secret', stored)
        self.assertEqual(len(P.rows(stored, 448, 368, 3)), 368)
        self.assertIsNone(P.png(first + '.png'))
        self.in_town()
        self.call('clara_world', {'action': 'visit', 'place': 'Pie Stall'})
        self.assertEqual(self.app.world_place(), name)
        os.environ['IHP_DATA'] = self.tmp.name; self.addCleanup(os.environ.pop, 'IHP_DATA', None)
        self.assertEqual(U.picture('/api/picture/%s.png' % name), stored)
        self.assertEqual(self.change(op='remove_picture', name='Pie Stall'), 200)
        self.assertEqual(self.app.world_place(), 'town-centre')
        self.assertIsNone(P.png(name + '.png'))

    def test_a_picture_with_moving_parts(self):
        self.app.world_map_change(PIE)
        frames = {'ms': 700, 'boxes': [[10, 20, 40, 8], [100, 0, 20, 4]], 'png': b64(png(size=(40, 24), pixel=(200, 0, 0, 255)))}
        for bad in (dict(frames, ms=100), dict(frames, ms='700'), dict(frames, boxes=[]), dict(frames, boxes=[[440, 0, 9, 4]]),
                    dict(frames, boxes=[[0, 0, 448, 368]]), dict(frames, png=b64(png(size=(40, 25)))), dict(frames, png='!!'),
                    dict(frames, png=b64(png(size=(40, 96)))), 'x', {}):
            self.assertEqual(self.change(op='set_picture', name='Pie Stall', png=b64(png()), frames=bad)[0], 400, bad)
        self.assertEqual(self.change(op='set_picture', name='Pie Stall', png=b64(png()), frames=frames), 200)
        name = self.node('Pie Stall')['picture']
        self.assertEqual(P.loop_text(name + '-loop.txt'), b'700 3 2 10 20 40 8 100 0 20 4')    # still + 2 frames of 12 rows
        atlas = P.rows(P.png(name + '-loop.png'), 40, 36, 3)
        self.assertEqual(bytes(atlas[0]), bytes((10, 20, 30)) * 40)                         # the still picture's own box
        self.assertEqual(bytes(atlas[8]), bytes((10, 20, 30)) * 20 + bytes(60))             # the narrower box, padded
        self.assertEqual(bytes(atlas[12]), bytes((200, 0, 0)) * 40)
        self.assertEqual(self.change(op='set_picture', name='Pie Stall', png=b64(png())), 200)    # still again: another name
        self.assertNotEqual(self.node('Pie Stall')['picture'], name)
        for end in ('.png', '-loop.png'):
            self.assertIsNone(P.png(name + end))
        self.assertIsNone(P.loop_text(name + '-loop.txt'))
        self.assertIsNone(P.loop_text('../x-loop.txt'))

    def test_a_picture_with_a_sky_mask(self):
        self.app.world_map_change(PIE)
        frames = {'ms': 700, 'boxes': [[10, 0, 40, 8]], 'png': b64(png(size=(40, 8), pixel=(200, 0, 0, 255)))}
        sky = b64(png(pixel=(255, 0, 0, 255)))
        moving = b64(png(size=(40, 8), pixel=(0, 255, 0, 255)))     # in the later frame something of its own covers the sky
        for bad in ({'mask': '!!'}, {'mask': b64(png(size=(40, 8)))}, {'mask': sky, 'frames': frames},
                    {'frames': dict(frames, mask=moving)}, {'mask': sky, 'frames': dict(frames, mask=b64(png(size=(40, 16))))}):
            self.assertEqual(self.change(**dict({'op': 'set_picture', 'name': 'Pie Stall', 'png': b64(png())}, **bad))[0], 400, bad)
        self.assertEqual(self.change(op='set_picture', name='Pie Stall', png=b64(png()), mask=sky, frames=dict(frames, mask=moving)), 200)
        name = self.node('Pie Stall')['picture']
        self.assertEqual(P.under_sky(name, 0, 1), name)                                     # a fair day: as drawn
        night = P.under_sky(name, 2, 3)
        self.assertEqual(night, name + '-w23')
        dark = bytes(P.rows(P._read(os.path.join(P.FOLDER, 'sky', '23.png')), 448, 368, 3)[0][30:150])
        self.assertEqual(bytes(P.rows(P.png(night + '.png'), 448, 368, 3)[0][30:150]), dark)
        self.assertEqual(P.loop_text(night + '-loop.txt'), P.loop_text(name + '-loop.txt'))
        atlas = P.rows(P.png(night + '-loop.png'), 40, 16, 3)
        self.assertEqual(bytes(atlas[0]), dark)                                             # still frame: the night sky
        self.assertEqual(bytes(atlas[8]), bytes((200, 0, 0)) * 40)                          # later frame: its own colour
        self.assertEqual(self.change(op='remove_picture', name='Pie Stall'), 200)
        self.assertEqual(os.listdir(P.OWN_FOLDER), [])
        self.assertIsNone(P.png(night + '.png'))

    def test_a_picture_without_a_mask_stays_as_drawn(self):
        self.app.world_map_change(PIE)
        self.assertEqual(self.change(op='set_picture', name='Pie Stall', png=b64(png())), 200)
        name = self.node('Pie Stall')['picture']
        self.assertEqual(P.under_sky(name, 2, 3), name)
        self.assertIsNone(P.png(name + '-w23.png'))

    def test_the_page_serves_only_pictures(self):
        self.assertTrue(U.picture('/api/picture/library.png').startswith(b'\x89PNG'))
        for path in ('/api/picture/../main.png', '/api/picture/v2/bike.png', '/api/picture/own-zz.png', '/api/picture/nothing.png', '/api/picture/library'):
            self.assertIsNone(U.picture(path), path)

    def test_asking_claude_once(self):
        self.app.world_map_change(PIE)
        self.assertIn('not set up', self.app.world_map()['no_inbox'])
        self.assertEqual(self.change(op='ask_picture', name='Pie Stall')[0], 503)
        self.app = self.make(inbox_token='it', inbox_url='http://inbox.test')
        self.app.inbox_opener = Inbox(fail=True)
        self.assertEqual(self.change(op='ask_picture', name='Pie Stall')[0], 400)
        self.assertFalse(self.node('Pie Stall')['asked'])
        inbox = self.app.inbox_opener = Inbox()
        self.assertEqual(self.app.world_map_change({'op': 'ask_picture', 'name': 'pie stall'}), (200, {'ok': True, 'already': False}))
        self.assertEqual(self.app.world_map_change({'op': 'ask_picture', 'name': 'Pie Stall'}), (200, {'ok': True, 'already': True}))
        url, body = inbox.sent[0]
        self.assertEqual((len(inbox.sent), url, body['kind'], body['source']), (1, 'http://inbox.test/events', 'owner_request', 'nook_map'))
        self.assertIn('OWNER REQUEST', body['text'])
        self.assertIn('Place: Pie Stall\nDescription: hot pies from a cart', body['text'])
        self.assertLess(len(body['text']), 1900)
        self.assertTrue(self.node('Pie Stall')['asked'])
        self.assertEqual(self.change(op='ask_picture', name='library')[0], 400)
        self.change(op='set_picture', name='Pie Stall', png=b64(png()))
        self.assertFalse(self.node('Pie Stall')['asked'])

    def test_the_owners_items(self):
        self.app = self.make(town_residents=['clara', 'rob'])
        coins = self.app.world_map()['buttons']
        self.assertEqual(self.change(op='give', resident='clara', name='Blue Kite', note='from the beach'), 200)
        self.assertEqual(self.change(op='give', resident='rob', name='Fishing Rod'), 200)
        got = {r['key']: r['belongings'] for r in self.app.world_map()['residents']}
        self.assertIn({'name': 'Blue Kite', 'note': 'from the beach', 'from': 'you'}, got['clara'])
        self.assertEqual([t['name'] for t in got['rob'] if t['from'] == 'you'], ['Fishing Rod'])
        self.assertEqual(self.app.world_map()['buttons'], coins)
        self.assertNotIn('Blue Kite', self.state()['world']['things'])
        self.assertIn('Blue Kite', self.call('clara_world')[0])
        for name in ('camera', 'Trainers', 'walking boots', 'blue kite', W.ENCLOSURE, 'torch', 'x', '<i>', 'a' * 31):
            self.assertEqual(self.change(op='give', resident='clara', name=name)[0], 400, name)
        self.assertEqual(self.change(op='give', resident='clara', name='Ball', note='two\n{lines}')[0], 400)
        self.assertEqual(self.change(op='give', resident='claire', name='Ball')[0], 400)
        self.assertEqual(self.change(op='take', resident='clara', name='camera')[0], 400)
        self.assertEqual(self.change(op='take', resident='clara', name='blue kite'), 200)
        self.assertNotIn('Blue Kite', self.call('clara_world')[0])
        for i in range(N.GIVEN_MAX):
            self.assertEqual(self.change(op='give', resident='clara', name='Thing %d' % i), 200)
        self.assertEqual(self.change(op='give', resident='clara', name='One more')[0], 400)


if __name__ == '__main__':
    unittest.main()
