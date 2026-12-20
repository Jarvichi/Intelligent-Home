import os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
from store import PersonaStore
from main import Assistant

DAY = 86400.0


class SafetyNet(unittest.TestCase):
    def make(self, tmp):
        a = Assistant.__new__(Assistant)
        a.now_t = 1_800_000_000.0
        a.clock = lambda: a.now_t
        a.stores = {'aa': PersonaStore(tmp, 'aa', a.clock)}
        return a

    def inbound(self, a, ago_days):
        a.last_message_ts = lambda key: a.now_t - ago_days * DAY

    def out(self, a, st, n, ago_days):
        for i in range(n):
            a.stores['aa'].log_outbox({'kind': 'checkin', 'chars': 5, 'mode': 'live', 'ok': True})
        # log_outbox stamps with the clock; ages are simulated by moving the inbound time instead

    def test_answering_gives_none(self):
        with tempfile.TemporaryDirectory() as t:
            a = self.make(t); self.inbound(a, 0.5)
            self.assertIsNone(a.safety_net('aa'))

    def test_never_messaged_gives_none(self):
        with tempfile.TemporaryDirectory() as t:
            a = self.make(t); a.last_message_ts = lambda key: None
            self.assertIsNone(a.safety_net('aa'))

    def test_one_unanswered_must_send_no_ask(self):
        with tempfile.TemporaryDirectory() as t:
            a = self.make(t); self.inbound(a, 3)
            a.stores['aa'].log_outbox({'kind': 'checkin', 'chars': 5, 'mode': 'live', 'ok': True})
            r = a.safety_net('aa')
            self.assertTrue(r['must_send']); self.assertFalse(r['ask_frequency']); self.assertEqual(r['unanswered'], 1)

    def test_three_unanswered_asks_once_a_week(self):
        with tempfile.TemporaryDirectory() as t:
            a = self.make(t); self.inbound(a, 5)
            for _ in range(3):
                a.stores['aa'].log_outbox({'kind': 'reply', 'chars': 5, 'mode': 'live', 'ok': True})
            self.assertTrue(a.safety_net('aa')['ask_frequency'])
            self.assertFalse(a.safety_net('aa')['ask_frequency'])      # not again the same week
            a.now_t += 8 * DAY
            self.inbound(a, 13)
            for _ in range(0):
                pass
            a.stores['aa'].log_outbox({'kind': 'checkin', 'chars': 5, 'mode': 'live', 'ok': True})
            self.assertTrue(a.safety_net('aa')['ask_frequency'])       # a week later: allowed again


if __name__ == '__main__':
    unittest.main()
