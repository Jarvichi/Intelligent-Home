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

    def test_hub_down_raises_clear_error_no_public_call(self):
        g, h = self.geo({'/data/places': None, '/data/route': None, 'nominatim': [{'lat': '52', 'lon': '-1'}], 'osrm': {'routes': [{'distance': 1609.34}]}})
        with self.assertRaises(cc.HubError) as c:
            g.geocode1('x')
        self.assertIn('ih_data hub', str(c.exception))
        with self.assertRaises(cc.HubError):
            g.miles([51, 0], [52, -1])
        self.assertTrue(all(c[0].startswith(HUB) for c in h.calls))
        self.assertEqual(g.cache, {})

    def test_bad_hub_answer_raises(self):
        g, h = self.geo({'/data/places': {'ok': False}, '/data/route': {'ok': True, 'data': {}}})
        with self.assertRaises(cc.HubError):
            g.geocode1('x')
        with self.assertRaises(cc.HubError):
            g.miles([51, 0], [52, -1])

    def test_estimate_used_not_cached(self):
        est = {'ok': True, 'data': {'km': 32.18688, 'minutes': 40, 'estimate': True, 'stale': True}}
        g, h = self.geo({'/data/route': est}, cache={})
        self.assertAlmostEqual(g.miles([51, 0], [52, -1]), 20.0, places=3)
        self.assertEqual(g.cache, {})

    def test_no_hub_options_raises_and_calls_nothing(self):
        for url, tok in (('', ''), (HUB, ''), ('', 'tok')):
            g, h = self.geo({'nominatim': [{'lat': '52', 'lon': '-1'}]}, url, tok)
            with self.assertRaises(cc.HubError) as c:
                g.geocode1('x')
            self.assertIn('data_url', str(c.exception))
            self.assertEqual(h.calls, [])

    def test_no_public_urls_left(self):
        src = open(cc.__file__).read().lower()
        self.assertNotIn('nominatim.openstreetmap', src)
        self.assertNotIn('project-osrm', src)


if __name__ == '__main__':
    unittest.main()
