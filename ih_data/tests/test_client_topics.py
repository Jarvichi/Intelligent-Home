"""ih_data 0.17.0: per-client topic list (client_topics). A client with a line may ask only those topics; no line = unchanged. No network."""
import http.client, json, os, sys, tempfile, threading, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import hub as H
import main as MAIN
from ihlib import db as ihdb

TOK = {'clara': 'clara-token-0123456789', 'old': 'old-token-0123456789abc', 'ops': 'ops-token-0123456789abc'}
NOW = 1_796_660_000.0


class FakeHA:
    def get(self, path, timeout=30):
        raise OSError('no ha')


def hub(topics, **extra):
    d = tempfile.mkdtemp()
    o = {'clients': ['%s:%s' % kv for kv in TOK.items()], 'client_topics': topics, 'costs_clients': ['clara', 'old']}
    o.update(extra)
    return H.Hub(ihdb.open(os.path.join(d, 'ih.db'), H.MIGRATIONS), FakeHA(), o, clock=lambda: NOW)


class T(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(H.parse_client_topics(['Clara: weather, News ', 'ops:*', 'bad', 'x:', 'y:a b,../c']), {'clara': {'weather', 'news'}, 'ops': {'*'}})
        self.assertEqual(H.parse_client_topics(None), {})

    def test_listed_only(self):
        h = hub(['clara:weather,flight_schedule'])
        self.assertEqual([t['topic'] for t in h.topics('clara')], ['flight_schedule', 'weather'])
        for t in ('car', 'costs', 'games', 'fires', 'news', 'rail'):
            s, b = h.get(t, {}, 'clara')
            self.assertEqual(s, 403, t)
            self.assertNotIn('data', b)
        self.assertNotEqual(h.get('weather', {}, 'clara')[0], 403)

    def test_denied_topic_with_sub_path_and_not_counted(self):
        h = hub(['clara:weather'])
        self.assertEqual(h.get('car/abc', {}, 'clara')[0], 403)
        self.assertEqual(h.usage(), [])        # a refused request is not counted as use of the topic

    def test_no_line_keeps_everything(self):
        h = hub(['clara:weather'])
        self.assertEqual(len(h.topics('old')), len(H.PROVIDERS))
        self.assertNotEqual(h.get('car', {}, 'old')[0], 403)
        self.assertEqual(len(h.topics()), len(H.PROVIDERS))      # ingress page / status

    def test_listing_does_not_help_costs_without_costs_clients(self):
        h = hub(['ops:*'])
        self.assertEqual(h.get('costs', {}, 'ops')[0], 403)      # '*' does not override costs_clients / games_clients
        self.assertEqual(h.get('games/steam', {}, 'ops')[0], 403)

    def test_unknown_topic_does_not_list_hidden_ones(self):
        h = hub(['clara:weather'])
        s, b = h.get('nope', {}, 'clara')
        self.assertEqual((s, b['topics']), (404, ['weather']))

    def test_health_filtered(self):
        h = hub(['clara:weather,news'])
        self.assertEqual({x['topic'] for x in h.health_for('clara')['topics']}, {'weather', 'news'})
        self.assertEqual(len(h.health_for('old')['topics']), len(H.PROVIDERS))

    def test_http_listing(self):
        h = hub(['clara:weather'])
        srv = MAIN.Server(('127.0.0.1', 0), MAIN.make_handler(h))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            def call(path, tok):
                c = http.client.HTTPConnection('127.0.0.1', srv.server_address[1]); c.request('GET', path, headers={'Authorization': 'Bearer ' + tok})
                r = c.getresponse(); return r.status, json.loads(r.read())
            s, b = call('/data', TOK['clara']); self.assertEqual([t['topic'] for t in b['topics']], ['weather'])
            self.assertEqual(call('/data/car', TOK['clara'])[0], 403)
            self.assertEqual(len(call('/data', TOK['old'])[1]['topics']), len(H.PROVIDERS))
        finally:
            srv.shutdown()


if __name__ == '__main__':
    unittest.main()
