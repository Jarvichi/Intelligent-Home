"""One path out per chat: stale drafts are held. run: python3 tests/test_reply_stale_guard.py"""
import json, os, sys, tempfile, threading, time, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
from store import PersonaStore
from main import Assistant


class Stale(unittest.TestCase):
    def make(self):
        a = Assistant.__new__(Assistant)
        self.tmp = tempfile.TemporaryDirectory()
        a.clock = lambda: 1793955600.0; a.tz = None
        a.stores = {'aa': PersonaStore(self.tmp.name, 'aa', a.clock)}
        a.log = lambda *x: None
        a.sent = []
        a._reply_locked = lambda key, body: (time.sleep(0.05), a.sent.append(body['text']), (200, {'ok': True, 'sent': True}))[2]
        a._auto_reply = lambda key, body: body.get('auto') is True
        return a

    def msg(self, a, n=1):
        for _ in range(n):
            a.stores['aa'].append_event({'type': 'message', 'text': 'x'})

    def test_no_based_on_is_never_held(self):
        a = self.make(); self.msg(a)
        self.assertEqual(a.reply('aa', {'text': 'hi'})[0], 200)

    def test_current_draft_goes_out(self):
        a = self.make(); self.msg(a)
        last = a.stores['aa'].read_inbox(0, 10)[-1]['id']
        self.assertEqual(a.reply('aa', {'text': 'hi', 'based_on': last})[0], 200)

    def test_newer_message_makes_it_stale(self):
        a = self.make(); self.msg(a)
        last = a.stores['aa'].read_inbox(0, 10)[-1]['id']
        self.msg(a)
        code, r = a.reply('aa', {'text': 'old answer', 'based_on': last})
        self.assertEqual(code, 409); self.assertTrue(r['stale']); self.assertEqual(len(r['newer']), 1)
        self.assertEqual(a.sent, [])
        self.assertNotIn('text', r['newer'][0])               # ids and times only

    def test_explicit_correction_goes_out(self):
        a = self.make(); self.msg(a)
        last = a.stores['aa'].read_inbox(0, 10)[-1]['id']; self.msg(a)
        self.assertEqual(a.reply('aa', {'text': 'Correction: ...', 'based_on': last, 'stale_ok': True})[0], 200)

    def test_auto_replies_and_bad_input(self):
        a = self.make(); self.msg(a)
        last = a.stores['aa'].read_inbox(0, 10)[-1]['id']; self.msg(a)
        self.assertEqual(a.reply('aa', {'text': 'ok', 'based_on': last, 'auto': True})[0], 200)
        for bad in (-1, 'x', True, 1.5):
            self.assertEqual(a.reply('aa', {'text': 'ok', 'based_on': bad})[0], 400)

    def test_replies_are_serialised_per_chat(self):
        a = self.make(); active = []; peak = [0]
        def slow(key, body):
            active.append(1); peak[0] = max(peak[0], len(active)); time.sleep(0.05); active.pop(); return 200, {'ok': True}
        a._reply_locked = slow
        ts = [threading.Thread(target=a.reply, args=('aa', {'text': 't%d' % i})) for i in range(5)]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual(peak[0], 1)


if __name__ == '__main__':
    unittest.main()
