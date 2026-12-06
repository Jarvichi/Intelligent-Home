"""One path out per chat: check-ins, usage notices, ask and GIFs share the reply lock. run: python3 tests/test_send_lock_all.py"""
import os, sys, tempfile, threading, time, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
from store import PersonaStore
from main import Assistant


class FakeDiscord:
    def __init__(self):
        self.active = 0; self.peak = 0; self.sent = []; self.last_id = '1'
    def send(self, ch, text, rt):
        self.active += 1; self.peak = max(self.peak, self.active); time.sleep(0.03); self.active -= 1
        self.sent.append(text); return True


class SendLock(unittest.TestCase):
    def make(self):
        a = Assistant.__new__(Assistant)
        self.tmp = tempfile.TemporaryDirectory()
        a.clock = lambda: 1793955600.0; a.tz = None
        a.stores = {'aa': PersonaStore(self.tmp.name, 'aa', a.clock)}
        a.log = lambda *x: None
        a.cfg = {'aa': {'checkin_send': True, 'quiet_if_messaged_h': 2.0}}
        a.discord = {'aa': FakeDiscord()}
        a.is_live = lambda key: True
        a._channel = lambda key: 'ch'
        a.pick_text = lambda key: 'hello there'
        a.watch_sent = lambda key: None
        a._stamp_home = lambda key, ev: ev
        a.minutes_since_message = lambda key: None
        return a

    def test_lock_is_reentrant(self):
        a = self.make()
        with a._send_lock('aa'):
            with a._send_lock('aa'):
                pass

    def test_gif_inside_reply_lock_does_not_deadlock(self):
        a = self.make(); a._send_gif_locked = lambda key, w, asked=False: 'sent (new)'
        done = []
        def run():
            with a._send_lock('aa'):
                done.append(a.send_gif('aa', 'cat'))
        t = threading.Thread(target=run); t.start(); t.join(3)
        self.assertEqual(done, ['sent (new)'])

    def test_checkin_and_other_send_do_not_overlap(self):
        a = self.make(); d = a.discord['aa']
        def other():
            with a._send_lock('aa'):
                d.send('ch', 'reply', None)
        ts = [threading.Thread(target=lambda: a.queue_checkin('aa', '10:00', 'r')), threading.Thread(target=other)]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual(d.peak, 1); self.assertEqual(len(d.sent), 2)

    def test_checkin_dropped_after_fresh_message(self):
        a = self.make(); a.minutes_since_message = lambda key: 3.0
        a.queue_checkin('aa', '10:00', 'r')
        self.assertEqual(a.discord['aa'].sent, [])
        ev = a.stores['aa'].read_inbox(0, 10)[-1]
        self.assertIs(ev['sent'], False)

    def test_checkin_goes_out_when_quiet(self):
        a = self.make(); a.minutes_since_message = lambda key: 300.0
        a.queue_checkin('aa', '10:00', 'r')
        self.assertEqual(a.discord['aa'].sent, ['hello there'])
        self.assertIs(a.stores['aa'].read_inbox(0, 10)[-1]['sent'], True)


if __name__ == '__main__':
    unittest.main()
