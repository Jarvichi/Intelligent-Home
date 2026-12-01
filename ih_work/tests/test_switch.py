"""Worker master switch: OFF = nothing starts (pace pickups, handoffs, run-now); ON restores; the stop option cannot be overridden."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(__file__))
from test_service import Base


class Switch(Base):
    def test_on_by_default(self):
        self.make()
        self.assertEqual(self.svc.switch_view(), dict(on=True, by_option=False, by_switch=False))
        self.assertTrue(self.svc.status()['switch']['on'])

    def test_off_blocks_pace_pickup_handoff_and_runnow(self):
        self.make(); self.add('1')
        self.svc.store.enqueue('other', 'handoff-x', 'h', 'do it')
        self.svc.store.enqueue('todo', 'runnow-9', 'r', 'do it')
        self.assertEqual(self.svc.set_switch(False), dict(on=False, by_option=False, by_switch=True))
        for _ in range(3):
            r = self.svc.claim('w')
            self.assertFalse(r['claimed'])
            self.assertIn('STOP', r['reason'])

    def test_on_again_restores_work(self):
        self.make(); self.add('1')
        self.svc.set_switch(False); self.svc.set_switch(True)
        self.assertTrue(self.svc.claim('w')['claimed'])
        self.assertFalse(os.path.exists(os.path.join(self.dir, 'STOP')))

    def test_stop_option_is_not_overridden(self):
        self.make(stop=True); self.add('1')
        v = self.svc.set_switch(True)
        self.assertEqual((v['on'], v['by_option']), (False, True))
        self.assertFalse(self.svc.claim('w')['claimed'])

    def test_survives_a_restart(self):
        self.make(); self.svc.set_switch(False)
        self.assertTrue(os.path.exists(os.path.join(self.dir, 'STOP')))


if __name__ == '__main__':
    unittest.main()
