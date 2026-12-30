"""Send a parcel: it travels, she is told once, and it stays among her belongings."""
import os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
sys.path.insert(0, os.path.dirname(__file__))
from test_outfit import Base


class Parcels(Base):
    def state(self):
        return self.app.stores['clara'].state()

    def told(self):
        seen = []
        real = self.app.event
        self.app.event = lambda key, body: (seen.append(body), real(key, body))[1]
        return seen

    def test_now_is_delivered_at_once_and_kept(self):
        seen = self.told()
        code, _ = self.app.parcel_send({'name': 'snow globe', 'note': 'for you', 'does': 'snows when shaken', 'when': 'now'})
        self.assertEqual(code, 200)
        self.assertIn('snow globe', self.state()['world']['things'])
        self.assertEqual(len(seen), 1)
        self.assertIn('snows when shaken', seen[0]['suggested_text'])
        self.assertEqual(self.app.parcel_list()[1]['parcels'][0]['status'], 'delivered')
        self.assertEqual(self.app.world_look()['presents'], [{'name': 'snow globe', 'note': 'for you', 'does': 'snows when shaken'}])
        self.app.tick_parcels('clara')
        self.assertEqual(len(seen), 1)                    # told once only

    def test_tomorrow_waits_a_day(self):
        seen = self.told()
        self.app.parcel_send({'name': 'scarf'})
        self.app.tick_parcels('clara')
        self.assertEqual((len(seen), self.app.parcel_list()[1]['parcels'][0]['status']), (0, 'on its way'))
        self.t[0] += 24 * 3600
        self.app.tick_parcels('clara')
        self.assertEqual(len(seen), 1)

    def test_bad_bodies_and_the_limit(self):
        for body in (None, {}, {'name': ' '}, {'name': 'x', 'when': 'never'}, {'name': 'x', 'note': 3}):
            self.assertEqual(self.app.parcel_send(body)[0], 400, body)
        for n in range(10):
            self.assertEqual(self.app.parcel_send({'name': 'thing %d' % n})[0], 200)
        self.assertEqual(self.app.parcel_send({'name': 'one more'})[0], 429)

    def test_the_same_name_twice_keeps_both(self):
        for _ in range(2):
            self.app.parcel_send({'name': 'rose', 'when': 'now'})
        self.assertEqual(len([n for n in self.state()['world']['things'] if n.startswith('rose')]), 2)


if __name__ == '__main__':
    unittest.main()
