import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'app'))
from providers import bus_deck


def decks(pages, **kw):
    calls = []

    def get(url):
        calls.append(url)
        v = pages.get(url)
        if v is None:
            raise OSError('404')
        return v
    d = bus_deck.Decks(getter=get, sleep=lambda s: None, background=False, **kw)
    d.calls = calls
    return d


class TDeck(unittest.TestCase):
    def test_kind_of(self):
        self.assertEqual(bus_deck.kind_of('ADL Enviro400'), 'double')
        self.assertEqual(bus_deck.kind_of('Yutong U11DD'), 'double')
        self.assertEqual(bus_deck.kind_of('Wright GB Kite Electroliner'), 'single')
        self.assertIsNone(bus_deck.kind_of(''))

    def test_unknown_then_looked_up(self):
        d = decks({'https://bustimes.org/vehicles/fbos-30005': '<meta property="og:description" content="Yutong U11DD">'})
        self.assertIsNone(d.deck('FBOS-30005'))
        d.run()
        self.assertEqual(d.deck('FBOS-30005'), 'double')
        self.assertEqual(d.calls, ['https://bustimes.org/vehicles/fbos-30005'])

    def test_fleet_list_fallback(self):
        fleet = '<tr id="fbos-63703-ab12"><td>Wright GB Kite</td></tr>'
        d = decks({'https://bustimes.org/operators/x/vehicles': fleet}, fleet_url='https://bustimes.org/operators/x/vehicles')
        d.deck('FBOS-63703')
        d.run()
        self.assertEqual(d.deck('FBOS-63703'), 'single')

    def test_failure_not_retried_for_6h(self):
        d = decks({})
        d.deck('FBOS-1')
        d.run()
        self.assertIsNone(d.deck('FBOS-1'))
        self.assertEqual(d.queue, [])

    def test_pinned_and_bad_fleet_url(self):
        d = decks({}, lines=['34470:double', '63705:Wright GB Kite', 'bad line'])
        self.assertEqual(d.deck('FBOS-34470'), 'double')
        self.assertEqual(d.deck('FBOS-63705'), 'single')
        self.assertEqual(decks({}, fleet_url='https://evil.example/').fleet_url, '')


if __name__ == '__main__':
    unittest.main()
