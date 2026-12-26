import io, json, os, sys, unittest, urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
from main import Assistant, DATA_SPECS, DEFAULT_DATA_TOPICS, check_data_query, parse_data_tokens, parse_data_topics

TOK = {'clara': 'clara-token-abcdefabcdef', 'robin': 'robin-token-0123456789ab'}


class Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False


def make(opener=None, tokens=TOK, topics=None):
    a = Assistant.__new__(Assistant)
    a.opts = {'data_tokens': tokens, 'data_url': 'http://x:8870', 'data_topics': topics if topics is not None else {'clara': {'weather', 'car', 'rail', 'bus'}}}
    a.logs = []; a.log = lambda *x: a.logs.append(' '.join(str(i) for i in x))
    a.data_opener = opener
    return a


class DataTests(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse_data_tokens(['Clara:abcdefghijklmnop', 'bad', 'robin:short', 'x y:abcdefghijklmnop']), {'clara': 'abcdefghijklmnop'})
        self.assertEqual(parse_data_tokens(None), {})

    def test_own_token_and_url(self):
        seen = []
        def op(req, timeout=None):
            seen.append((req.full_url, req.get_header('Authorization'), timeout))
            return Resp(json.dumps({'ok': True, 'data': {'x': 1}}).encode())
        a = make(op)
        c, r = a.data_view('clara', 'car/abc', {'days': '2'})
        self.assertTrue(r['ok']); self.assertEqual(r['data'], {'x': 1})
        a.data_view('robin', 'weather')
        self.assertEqual(seen[0][:2], ('http://x:8870/data/car/abc?days=2', 'Bearer ' + TOK['clara']))
        self.assertEqual(seen[1][:2], ('http://x:8870/data/weather', 'Bearer ' + TOK['robin']))
        self.assertLessEqual(seen[0][2], 10)

    def test_no_token_for_persona(self):
        def op(*a, **k): raise AssertionError('must not call')
        c, r = make(op).data_view('sam', 'weather')
        self.assertFalse(r['ok']); self.assertIn('not set up', r['text'])

    def test_bad_topic(self):
        def op(*a, **k): raise AssertionError('must not call')
        a = make(op)
        for t in ('../x', 'a/../b', 'A b', '', 'a/b/c/d'):
            self.assertEqual(a.data_view('clara', t)[0], 400)

    def test_404_is_not_available_and_401_refused_no_token_logged(self):
        def mk(code):
            def op(req, timeout=None): raise urllib.error.HTTPError(req.full_url, code, 'no', {}, None)
            return op
        a = make(mk(404)); c, r = a.data_view('clara', 'rail')
        self.assertFalse(r['ok']); self.assertIn('not available yet', r['text'])
        a = make(mk(401)); c, r = a.data_view('clara', 'rail')
        self.assertIn('refused', r['text'])
        self.assertNotIn(TOK['clara'], ' '.join(a.logs))

    def test_unreachable_and_unreadable(self):
        def boom(req, timeout=None): raise OSError('down')
        a = make(boom); c, r = a.data_view('clara', 'bus', {'route': '1'})
        self.assertIn('could not reach', r['text']); self.assertNotIn(TOK['clara'], ' '.join(a.logs))
        c, r = make(lambda req, timeout=None: Resp(b'[1]')).data_view('clara', 'bus', {'route': '1'})
        self.assertFalse(r['ok'])

    def test_stale(self):
        c, r = make(lambda req, timeout=None: Resp(json.dumps({'data': {}, 'stale': True}).encode())).data_view('robin', 'weather')
        self.assertTrue(r['stale'])


class ScopeTests(unittest.TestCase):
    def test_default_list_has_no_private_topics(self):
        for t in ('car', 'fires', 'costs', 'games', 'health', 'phone', 'money'):
            self.assertNotIn(t, DEFAULT_DATA_TOPICS)
        self.assertTrue({'weather', 'news', 'rail', 'flights', 'flight_schedule', 'streaming', 'apple_music_search', 'apple_music_playlists'} <= set(DEFAULT_DATA_TOPICS))

    def test_default_deny_before_hub(self):
        def op(*a, **k): raise AssertionError('hub must not be called')
        a = make(op, topics={})
        for t in ('car', 'car/abc', 'costs', 'games/steam', 'fires'):
            c, r = a.data_view('robin', t)
            self.assertFalse(r['ok']); self.assertIn('not allowed', r['text'])
        self.assertIn('not allowed', a.logs[0])

    def test_own_line_replaces_default(self):
        self.assertEqual(parse_data_topics(['Clara: weather, car', 'bad line', 'robin:']), {'clara': {'weather', 'car'}, 'robin': set()})
        a = make(lambda *x, **k: Resp(b'{}'), topics={'robin': {'news'}})
        self.assertIn('not allowed', a.data_view('robin', 'weather')[1]['text'])
        self.assertTrue(a.data_view('robin', 'news')[1]['ok'])
        self.assertEqual(a.data_view('clara', 'weather')[1]['ok'], True)    # no line for clara: default list

    def test_query_checked_per_topic(self):
        ok, err = check_data_query('flight_schedule', {'flight': 'BA2037', 'date': '2026-12-20'}); self.assertIsNone(err)
        for bad in ({'flight': 'BA2037'}, {'flight': 'BA2037', 'date': 'tomorrow'}, {'flight': 'BA2037', 'date': '2026-12-20', 'pnr': 'ABC123'},
                    {'flight': 'BA 2037/../x', 'date': '2026-12-20'}):
            self.assertIsNotNone(check_data_query('flight_schedule', bad)[1], bad)
        self.assertIsNone(check_data_query('apple_music_playlists', {})[1])
        self.assertIsNone(check_data_query('apple_music_playlists', {'name': 'Heavy Rotation'})[1])
        self.assertIsNotNone(check_data_query('apple_music_playlists', {'name': 'a/../b#x\n'})[1])
        self.assertIsNotNone(check_data_query('apple_music_playlists', {'q': 'x'})[1])
        self.assertIsNone(check_data_query('apple_music_search', {'q': "Guns N' Roses"})[1])
        self.assertIsNotNone(check_data_query('apple_music_search', {'q': 'a&b=c#x\n'})[1])
        self.assertIsNotNone(check_data_query('apple_music_search', {})[1])
        self.assertIsNone(check_data_query('streaming', {'title': "Marvel's The Avengers: Endgame"})[1])
        self.assertIsNotNone(check_data_query('streaming', {'title': 'a&b=c#x\n'})[1])
        self.assertIsNotNone(check_data_query('rail', {'from': 'PADDINGTON'})[1])
        self.assertEqual(check_data_query('car', {'x': '1', 'Bad-key': '2'})[0], {'x': '1'})      # no spec: generic rule only

    def test_bad_query_does_not_reach_hub(self):
        def op(*a, **k): raise AssertionError('must not call')
        a = make(op, topics={'clara': {'flight_schedule'}})
        c, r = a.data_view('clara', 'flight_schedule', {'flight': 'BA2037', 'date': '2026-12-20', 'booking': 'XYZ'})
        self.assertEqual(c, 400); self.assertIn('does not take', r['text'])

    def test_plain_text_answer_and_query(self):
        seen = []
        def op(req, timeout=None):
            seen.append(req.full_url); return Resp(b'BA2037 2026-12-20: LGW 10:00, terminal N -> EDI 11:25, Scheduled.\n')
        a = make(op, topics={'clara': {'flight_schedule', 'streaming'}})
        c, r = a.data_view('clara', 'flight_schedule', {'flight': 'BA2037', 'date': '2026-12-20'}, plain=True)
        self.assertEqual(r, {'ok': True, 'available': True, 'text': 'BA2037 2026-12-20: LGW 10:00, terminal N -> EDI 11:25, Scheduled.'})
        self.assertEqual(seen[0], 'http://x:8870/data/flight_schedule?flight=BA2037&date=2026-12-20&format=text')
        a.data_view('clara', 'streaming', {'title': 'The Bear'}, plain=True)
        self.assertIn('title=The+Bear&format=text', seen[1])
        self.assertNotIn('BA2037', ' '.join(a.logs))      # query values and answers are never logged

    def test_hub_403_and_400(self):
        def mk(code, body=b''):
            def op(req, timeout=None): raise urllib.error.HTTPError(req.full_url, code, 'x', {}, io.BytesIO(body))
            return op
        c, r = make(mk(403)).data_view('clara', 'weather'); self.assertIn('not allowed', r['text'])
        c, r = make(mk(400, b'{"error": "flight must be 3 to 8 letters"}')).data_view('clara', 'bus', {'route': '1'})
        self.assertIn('flight must be 3 to 8 letters', r['text'])

    def test_topic_list_is_intersection_with_hub(self):
        hub = {'topics': [{'topic': 'weather', 'description': 'w'}, {'topic': 'car', 'description': 'c'}, {'topic': 'flight_schedule', 'description': 'f'}]}
        a = make(lambda req, timeout=None: Resp(json.dumps(hub).encode()), topics={'clara': {'weather', 'car', 'streaming', 'flight_schedule'}, 'robin': {'weather'}})
        c, r = a.data_topics_view('clara')
        self.assertEqual([t['topic'] for t in r['topics']], ['car', 'flight_schedule', 'weather'])     # streaming: the hub does not list it for this token
        self.assertIn('date=', [t for t in r['topics'] if t['topic'] == 'flight_schedule'][0]['how'])
        self.assertEqual([t['topic'] for t in a.data_topics_view('robin')[1]['topics']], ['weather'])
        a = make(lambda req, timeout=None: Resp(json.dumps(hub).encode()), topics={})
        self.assertNotIn('car', [t['topic'] for t in a.data_topics_view('robin')[1]['topics']])

    def test_every_spec_topic_is_in_default_or_private(self):
        self.assertTrue(set(DATA_SPECS) - {'bus_times'} <= set(DEFAULT_DATA_TOPICS))
        self.assertNotIn('bus_times', DEFAULT_DATA_TOPICS)      # only a persona the owner lists it for


if __name__ == '__main__':
    unittest.main()
