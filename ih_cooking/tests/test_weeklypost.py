"""Sunday clash post and plan sensor publisher: fake store, fake send, no network, no oven."""
import json, pathlib, sys, tempfile, unittest
from datetime import datetime
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'app'))
import weeklypost as W

RES = {'days': [1], 'errors': [], 'clashes': [
    {'date': '2026-12-08', 'meal': 'Pasta', 'away': {'Sam': ['Football 17:30-18:30'], 'Alex': ['Trip (all day)']},
     'unassigned': ['Party 18:00-19:00'], 'home': ['Kim'], 'eating': 1, 'all_out': False},
    {'date': '2026-12-09', 'meal': '', 'away': {'Kim': ['Away (all day)']}, 'unassigned': [], 'home': [], 'eating': 0, 'all_out': True}]}


class FakeStore:
    def __init__(self, tmp, **o):
        self.data = tmp; self.logs = []; self.opts = dict(o); self.res = RES; self.posted = []; self.opener = None
    def log(self, m): self.logs.append(m)
    def clashes(self, days, today): return self.res
    def plan(self): return {'mon': 'Pasta', 'tue': ''}, 'file'


class Format(unittest.TestCase):
    def test_message(self):
        m = W.message(RES, owner='Sam')
        self.assertIn('**Meals this week**', m)
        self.assertIn('Tue 8 Dec', m)
        self.assertIn('You are out: Football 17:30 to 18:30.', m)
        self.assertIn('Alex is out: Trip (all day).', m)
        self.assertIn('Party 18:00 to 19:00.', m)
        self.assertIn('Planned: Pasta. 1 eating (Kim).', m)
        self.assertIn('No meal planned.', m)

    def test_no_clashes(self):
        self.assertEqual(W.message({'clashes': []}), 'No meal clashes this week.')

    def test_due_window(self):
        sun = lambda h: datetime(2026, 12, 6, h, 5)
        self.assertEqual(W.due(sun(9), ''), '2026-12-06')
        self.assertIsNone(W.due(sun(8), ''))
        self.assertIsNone(W.due(sun(12), ''))
        self.assertIsNone(W.due(datetime(2026, 12, 7, 9, 5), ''))          # Monday
        self.assertIsNone(W.due(sun(10), '2026-12-06'))                   # already done today


class Poster(unittest.TestCase):
    def mk(self, **o):
        self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup)
        self.st = FakeStore(self.t.name, **o); self.sent = []
        self.now = datetime(2026, 12, 6, 9, 30)
        def send(text): self.sent.append(text); return True, 'sent'
        return W.ClashPoster(self.st, send=send, now=lambda: self.now)

    def test_off_by_default(self):
        p = self.mk(); self.assertEqual(p.tick(), 'off'); self.assertEqual(self.sent, [])

    def test_dry_does_not_send_or_mark(self):
        p = self.mk(clash_post_enabled=True)
        self.assertEqual(p.tick(), 'dry'); self.assertEqual(self.sent, [])
        self.assertEqual(p._last(), '')

    def test_live_sends_once_per_sunday(self):
        p = self.mk(clash_post_enabled=True, clash_post_live=True)
        self.assertEqual(p.tick(), 'sent'); self.assertEqual(len(self.sent), 1)
        self.assertEqual(p.tick(), 'not due'); self.assertEqual(len(self.sent), 1)

    def test_failed_send_retries(self):
        p = self.mk(clash_post_enabled=True, clash_post_live=True)
        p.send = lambda text: (False, 'send failed: URLError')
        self.assertEqual(p.tick(), 'failed'); self.assertEqual(p._last(), '')

    def test_no_calendar_data_posts_nothing(self):
        p = self.mk(clash_post_enabled=True, clash_post_live=True)
        self.st.res = {'days': [], 'errors': ['ha_token not set'], 'clashes': []}
        self.assertEqual(p.tick(), 'failed'); self.assertEqual(self.sent, [])

    def test_not_sunday(self):
        p = self.mk(clash_post_enabled=True, clash_post_live=True)
        self.now = datetime(2026, 12, 8, 9, 30)
        self.assertEqual(p.tick(), 'not due')

    def test_http_send_needs_settings(self):
        p = self.mk(clash_post_enabled=True, clash_post_live=True)
        ok, why = W.ClashPoster(self.st)._send_http('x')
        self.assertFalse(ok); self.assertIn('not set', why)

    def test_http_send_body(self):
        seen = {}
        class R:
            def __enter__(s): return s
            def __exit__(s, *a): return False
            def read(s): return b'{"ok": true, "dry": false}'
        def opener(req, timeout=0): seen['url'] = req.full_url; seen['body'] = json.loads(req.data); return R()
        p = self.mk(clash_post_url='http://x:1/', clash_post_token='t', clash_post_channel='house')
        p.st.opener = opener
        self.assertEqual(p._send_http('hi'), (True, 'sent'))
        self.assertEqual(seen['url'], 'http://x:1/identity/say')
        self.assertEqual(seen['body'], {'persona': 'house', 'channel': 'house', 'text': 'hi'})


class Plan(unittest.TestCase):
    def test_payload_and_off(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        st = FakeStore(t.name, ha_token='x')
        p = W.PlanPublisher(st)
        self.assertEqual(p.tick(), 'off')
        pl = p.payload()
        self.assertEqual(pl['state'], 'ok')
        self.assertEqual(pl['attributes']['mon'], 'Pasta'); self.assertEqual(pl['attributes']['source'], 'file')
        self.assertEqual(set(pl['attributes']), set(W.DAYS) | {'source'})

    def test_publish_once_then_same(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        calls = []
        class R:
            def __enter__(s): return s
            def __exit__(s, *a): return False
            def read(s): return b'{}'
        def opener(req, timeout=0): calls.append((req.get_method(), req.full_url)); return R()
        st = FakeStore(t.name, ha_token='x', ha_url='http://ha', plan_publish_entity='sensor.test_plan'); st.opener = opener
        p = W.PlanPublisher(st)
        self.assertEqual(p.tick(), 'published'); self.assertEqual(p.tick(), 'same')
        self.assertEqual(calls, [('POST', 'http://ha/api/states/sensor.test_plan')])


if __name__ == '__main__':
    unittest.main()
