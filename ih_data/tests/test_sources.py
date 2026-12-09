"""ih_data sources page: one card per topic, ready flags, no secrets, usage counts, preview does not count as use. No network."""
import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import hub as H
import sources as S
from ihlib import db as ihdb

NOW = 1_796_660_000.0
SECRET = 'SECRET-KEY-123'


class FakeHA:
    def get(self, path):
        return [] if path == 'states' else {}


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = ihdb.open(os.path.join(self.tmp.name, 'ih.db'), H.MIGRATIONS)

    def tearDown(self):
        self.db.close(); self.tmp.cleanup()

    def hub(self, opts):
        return H.Hub(self.db, FakeHA(), dict({'clients': ['t:client-token-0123456789']}, **opts), clock=lambda: NOW)

    def test_every_topic_has_a_card(self):
        cards = self.hub({}).sources()
        self.assertEqual([c['topic'] for c in cards], sorted(H.PROVIDERS))
        for c in cards:
            self.assertTrue(c['title'] and c['source'] and c['holds'] and c['example'].startswith('/data/'), c['topic'])
        self.assertEqual(set(S.SOURCES), set(H.PROVIDERS))

    def test_ready_flags(self):
        by = {c['topic']: c for c in self.hub({'serpapi_key': SECRET, 'fires_url': 'http://h.invalid:1/p', 'fires_token': SECRET}).sources()}
        self.assertTrue(by['fires']['ready'] and by['fires']['safe'])
        self.assertTrue(by['showtimes']['ready'] and not by['showtimes']['safe'])    # ready but paid: never auto-loaded
        self.assertFalse(by['bus']['ready']); self.assertFalse(by['car']['ready'])
        self.assertNotIn(SECRET, json.dumps(list(by.values())))

    def test_usage_and_preview_not_counted(self):
        h = self.hub({})
        h._count('t', 'weather', NOW)
        h.get('weather', {}, 'ingress page', count=False)
        c = {x['topic']: x for x in h.sources()}['weather']
        self.assertEqual((c['today'], c['clients_today']), (1, ['t']))


if __name__ == '__main__':
    unittest.main()
