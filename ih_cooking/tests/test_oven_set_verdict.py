"""oven 'set' step: success only when the cavity heads for the NEW temperature; otherwise stop + restart with a warning."""
import pathlib, sys, tempfile, unittest
from unittest import mock
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'app'))
import cookengine as C

V = C.Engine.set_verdict

class Verdict(unittest.TestCase):
    def test_8_nov_climbing_to_old_setpoint_is_not_ok(self):
        self.assertEqual(V(150, 170, 200, old=220, sp=220), 'unproven')
    def test_climb_past_old_or_sensor_agrees(self):
        self.assertEqual(V(150, 170, 200, old=165, sp=None), 'ok')
        self.assertEqual(V(150, 170, 200, old=220, sp=200), 'ok')
    def test_down(self):
        self.assertEqual(V(220, 215, 180), 'ok'); self.assertEqual(V(220, 226, 180), 'wrong')
    def test_unknown(self):
        self.assertEqual(V(None, 170, 200), 'unproven')

class Fallback(unittest.TestCase):
    def test_restart_when_cavity_never_heads_for_target(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        t = [0.0]; e = C.Engine({'mode': 'dry'}, tmp.name, ts=lambda: t[0])
        pp = mock.patch.object(C.Engine, 'live', new=property(lambda s: True)); pp.start(); self.addCleanup(pp.stop)
        calls, shouts = [], []
        cav = iter([150, 160, 170, 180, 185, 190, 200, 205]); last = [150]
        def state(ent):
            if ent == e.OVEN_OP: return {'state': 'Run'}
            if ent == e.OVEN: last[0] = next(cav, last[0]); return {'state': str(last[0])}
            if ent == e.OVEN_SET: return {'state': '240'}
            return {'state': '1800'}
        e.state = state; e.sleep = lambda s: t.__setitem__(0, t[0] + s)
        e._cook_svc = lambda c, s, d: (calls.append(s), (True, ''))[1]
        e._signpost = lambda x: None; e._shout = shouts.append
        e.oven_stop = lambda m=30: calls.append('stop') or True
        e.oven_start = lambda *a, **k: calls.append(('start',) + a[:3]) or True
        e.oven_set_temp(200)
        self.assertIn('stop', calls); self.assertIn(('start', 200, 'HotAir', 31), calls)
        self.assertTrue(any("don't touch the dial" in s for s in shouts))

if __name__ == '__main__': unittest.main()
