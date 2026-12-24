"""Calendar errors never give an all-clear; a moved oven step runs once; resume skips passed messages; the plan sensor is re-posted."""
import datetime, pathlib, sys, tempfile, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'app'))
import cookengine as C
import weeklypost as W


class Store:
    def __init__(self, tmp, res, **o):
        self.data = tmp; self.res = res; self.opts = dict(o); self.opener = None
    def log(self, m): pass
    def clashes(self, days, today): return self.res
    def plan(self): return {'mon': 'Pasta'}, 'file'


class Clashes(unittest.TestCase):
    def poster(self, res):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.sent = []
        st = Store(t.name, res, clash_post_enabled=True, clash_post_live=True)
        return W.ClashPoster(st, send=lambda x: (self.sent.append(x) or True, 'sent'), now=lambda: datetime.datetime(2026, 12, 6, 9, 30))

    def test_calendar_errors_do_not_post_an_all_clear(self):
        p = self.poster({'days': [{}] * 7, 'clashes': [], 'errors': ['calendar.a: HTTPError']})
        self.assertEqual(p.tick(), 'failed'); self.assertEqual(self.sent, []); self.assertEqual(p._last(), '')

    def test_timezone_warning_alone_still_posts(self):
        p = self.poster({'days': [{}] * 7, 'clashes': [], 'errors': ['timezone X unavailable, using UTC']})
        self.assertEqual(p.tick(), 'sent')


class Base(unittest.TestCase):
    def mk(self, hour, minute):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.clock = datetime.datetime(2026, 11, 22, hour, minute); self.t = [1000.0]
        e = C.Engine({'mode': 'dry'}, t.name, ha=None, now=lambda: self.clock, ts=lambda: self.t[0], sleep=lambda s: None, spawn=lambda f: f())
        e.state = lambda x: {'state': 'unknown'}; e.call = lambda *a, **k: {}
        e.tell = lambda *a, **k: None; e.voice = lambda *a, **k: None
        self.ovens = []; e.oven_action = lambda spec, session=False: self.ovens.append(spec) or True
        return e


class MovedOvenStep(Base):
    def test_plus_five_does_not_start_the_oven_again(self):
        e = self.mk(17, 0)
        e.dump('plan.json', {'title': 'T', 'eat': '18:00', 'steps': [{'at': '17:00', 'text': 'Oven on', 'short': 'Oven on', 'oven': {'action': 'start', 'temp': 200}}]})
        e.dump('state.json', {'done': [], 'told': [], 'oven': False})
        e.tick(); self.assertEqual(len(self.ovens), 1)
        e.dump('shownext.json', ['17:00 Oven on']); self.t[0] += 100
        self.assertTrue(e.delay(5, 0)['ok'])
        self.clock = self.clock.replace(minute=5); e.tick()
        self.assertEqual(len(self.ovens), 1)


class Resume(Base):
    def test_resume_does_not_repeat_passed_messages(self):
        e = self.mk(17, 55); e._loop = lambda: None
        sent = []; e.discord_dm = lambda *a, **k: sent.append(a)
        recipe = {C.RK + 'nudges': [[10, 'table'], [0, 'food']], 'title': 'T', 'steps': [{'before': 60, 'text': 'Roast in'}, {'before': 0, 'text': 'Serve'}]}
        self.assertTrue(e.start_cook(recipe, 't', '18:00', resume=True)['ok']); e.thread.join(5)
        e.tick()
        self.assertEqual(sent, [])
        self.clock = self.clock.replace(hour=18, minute=0); e.tick()
        self.assertEqual(len(sent), 1)          # the nudge still to come is sent


class PlanSensor(unittest.TestCase):
    def test_unchanged_plan_is_posted_again_later(self):
        posts = []
        class R:
            def __enter__(s): return s
            def __exit__(s, *a): return False
            def read(s, *a): return b'{}'
            status = 200
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        st = Store(t.name, {}, plan_publish_entity='sensor.p', ha_token='x', ha_url='http://ha')
        st.opener = lambda req, timeout=None: posts.append(1) or R()
        clock = [1000.0]
        p = W.PlanPublisher(st, now=lambda: clock[0])
        self.assertEqual(p.tick(), 'published'); clock[0] += 60
        self.assertEqual(p.tick(), 'same'); clock[0] += 600
        self.assertEqual(p.tick(), 'published'); self.assertEqual(len(posts), 2)


if __name__ == '__main__': unittest.main()
