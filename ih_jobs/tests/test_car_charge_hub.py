import json, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
from plugins import car_charge as cc


class Http:
    """Fake ihlib Http: routes by URL substring; a value of None raises (service down)."""
    def __init__(self, routes):
        self.routes, self.calls = routes, []
    def get_json(self, url, headers=None, timeout=20, min_interval=0.0):
        self.calls.append((url, dict(headers or {})))
        for key, val in self.routes.items():
            if key in url:
                if val is None:
                    raise OSError('down')
                return val
        raise OSError('no route')


HUB = 'http://hub:8870'
PLACES = {'ok': True, 'data': {'found': True, 'lat': 51.5, 'lon': -0.12, 'name': 'x', 'matched': 'x', 'stale': False}}
ROUTE = {'ok': True, 'data': {'km': 16.09344, 'minutes': 20, 'estimate': False, 'stale': False}}


class HubGeo(unittest.TestCase):
    def geo(self, routes, url=HUB, token='tok', cache=None):
        h = Http(routes)
        return cc.Geo(h, {} if cache is None else cache, 'ua', lambda m: None, url, token), h

    def test_hub_used_with_bearer_and_cached(self):
        g, h = self.geo({'/data/places': PLACES, '/data/route': ROUTE})
        self.assertEqual(g.geocode('Somewhere, SW1A 1AA'), [51.5, -0.12])
        self.assertAlmostEqual(g.miles([51.0, 0.0], [51.5, -0.12]), 10.0, places=3)
        self.assertTrue(all(c[0].startswith(HUB) and c[1]['Authorization'] == 'Bearer tok' for c in h.calls))
        n = len(h.calls); g.geocode('Somewhere, SW1A 1AA'); g.miles([51.0, 0.0], [51.5, -0.12]); self.assertEqual(len(h.calls), n)

    def test_not_found_is_cached_none_and_no_public_call(self):
        g, h = self.geo({'/data/places': {'ok': True, 'data': {'found': False}}})
        self.assertIsNone(g.geocode('nowhere'))
        self.assertTrue(all(c[0].startswith(HUB) for c in h.calls))

    def test_hub_down_falls_back_to_public(self):
        g, h = self.geo({'/data/places': None, '/data/route': None, 'nominatim': [{'lat': '52', 'lon': '-1'}], 'osrm': {'routes': [{'distance': 1609.34}]}})
        self.assertEqual(g.geocode1('x'), [52.0, -1.0])
        self.assertAlmostEqual(g.miles([51, 0], [52, -1]), 1.0, places=3)
        self.assertTrue(any('nominatim' in c[0] for c in h.calls) and any('osrm' in c[0] for c in h.calls))

    def test_estimate_used_not_cached(self):
        est = {'ok': True, 'data': {'km': 32.18688, 'minutes': 40, 'estimate': True, 'stale': True}}
        g, h = self.geo({'/data/route': est}, cache={})
        self.assertAlmostEqual(g.miles([51, 0], [52, -1]), 20.0, places=3)
        self.assertEqual(g.cache, {})

    def test_no_hub_options_means_public_only(self):
        for url, tok in (('', ''), (HUB, ''), ('', 'tok')):
            g, h = self.geo({'nominatim': [{'lat': '52', 'lon': '-1'}]}, url, tok)
            g.geocode1('x'); self.assertTrue(all('nominatim' in c[0] for c in h.calls))


if __name__ == '__main__':
    unittest.main()
