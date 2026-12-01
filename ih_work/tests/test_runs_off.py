"""Both run switches off = no pace-gated pickup; handoffs and run-now still go through; a run or a switch brings the pace gate back."""
import json, os, sys, unittest

sys.path.insert(0, os.path.dirname(__file__))
from test_service import Base


class RunsOff(Base):
    def setUp(self):
        pass

    def settings(self, night, day):
        with open(os.path.join(self.dir, 'run_settings.json'), 'w') as f:
            json.dump(dict(night=dict(enabled=night), day=dict(enabled=day)), f)

    def test_both_off_blocks_pace_pickup(self):
        self.make(); self.settings(False, False); self.add('1')
        r = self.svc.claim('w')
        self.assertFalse(r['claimed']); self.assertIn('worker off', r['reason'])
        self.assertIn('worker off', self.svc.status()['next_pickup']['reason'])

    def test_handoff_and_runnow_still_go_through(self):
        self.make(); self.settings(False, False)
        self.svc.store.enqueue('other', 'handoff-x', 'h', 'do it')
        self.assertTrue(self.svc.claim('w')['claimed'])
        self.svc.store.enqueue('todo', 'runnow-9', 'r', 'do it')
        self.svc.store.finish(self.svc.store.list(['running', 'claimed'])[0]['id'], 'w', True, summary='x')
        self.assertTrue(self.svc.claim('w')['claimed'])

    def test_day_switch_covers_the_day_band(self):
        self.make(); self.settings(True, False); self.add('1')          # DAY clock: night on, day off
        r = self.svc.claim('w')
        self.assertFalse(r['claimed']); self.assertIn('day run is switched off', r['reason'])
        npk = self.svc.status()['next_pickup']
        self.assertIn('day run is switched off', npk['reason']); self.assertIsNotNone(npk['at'])

    def test_day_on_restores_day_pickup(self):
        self.make(); self.settings(False, True); self.add('1')
        self.assertTrue(self.svc.claim('w')['claimed'])

    def test_stop_still_wins(self):
        self.make(stop=True); self.settings(True, True); self.add('1')
        self.assertIn('STOP', self.svc.claim('w')['reason'])


if __name__ == '__main__':
    unittest.main()
