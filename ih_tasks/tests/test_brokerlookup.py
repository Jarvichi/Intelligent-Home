"""Broker-first lookup of the inbox token and address, with fallback to the options. No live broker is used."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import brokerlookup as BL
import main as APP

OPTS = {'inbox_url': 'http://opt-host:1', 'inbox_token': 'OPTTOKEN', 'broker_url': 'http://b:8790', 'broker_key': 'k'}


class Fake:
    def __init__(self, secret=None, row=None, err=None, boom=False):
        self.secret, self.row, self.last_error, self.boom = secret, row, err, boom
    def get_secret(self, n):
        if self.boom: raise RuntimeError('x')
        return self.secret
    def find_addon(self, n):
        return self.row


def run(opts, client):
    lines = []
    out = BL.effective(opts, lines.append, client=client, seen={})
    return out, lines


class T(unittest.TestCase):
    def test_broker_answer_used(self):
        out, lines = run(OPTS, Fake('BTOKEN', {'url': 'http://inbox:8800'}))
        self.assertEqual((out['inbox_token'], out['inbox_url']), ('BTOKEN', 'http://inbox:8800'))
        self.assertEqual(lines, ['inbox token: broker', 'inbox url: broker'])

    def test_not_set_up_uses_options(self):
        out, lines = run({**OPTS, 'broker_url': '', 'broker_key': ''}, Fake('BTOKEN', {'url': 'http://x:1'}))
        self.assertEqual((out['inbox_token'], out['inbox_url']), ('OPTTOKEN', 'http://opt-host:1'))
        self.assertIn('inbox token: option (broker: broker not set up)', lines)

    def test_broker_down_or_wrong_key(self):
        out, lines = run(OPTS, Fake(None, None, 'http_403'))
        self.assertEqual((out['inbox_token'], out['inbox_url']), ('OPTTOKEN', 'http://opt-host:1'))
        self.assertIn('inbox token: option (broker: http_403)', lines)

    def test_broker_raises(self):
        out, lines = run(OPTS, Fake(boom=True))
        self.assertEqual(out['inbox_token'], 'OPTTOKEN')
        self.assertIn('inbox token: option (broker: RuntimeError)', lines)

    def test_mixed(self):
        out, lines = run(OPTS, Fake('BTOKEN', None, 'URLError'))
        self.assertEqual((out['inbox_token'], out['inbox_url']), ('BTOKEN', 'http://opt-host:1'))
        self.assertEqual(lines[0], 'inbox token: broker')
        self.assertTrue(lines[1].startswith('inbox url: option'))

    def test_no_secret_in_logs(self):
        for c in (Fake('BTOKEN', {'url': 'http://inbox:8800'}), Fake(None, None, 'x'), Fake(boom=True)):
            out, lines = run(OPTS, c)
            for l in lines:
                for s in ('BTOKEN', 'OPTTOKEN'):
                    self.assertNotIn(s, l)

    def test_logged_once_until_change(self):
        lines, seen = [], {}
        for _ in range(3):
            BL.effective(OPTS, lines.append, client=Fake('T', {'url': 'http://i:1'}), seen=seen)
        self.assertEqual(len(lines), 2)
        BL.effective(OPTS, lines.append, client=Fake(None), seen=seen)
        self.assertEqual(len(lines), 4)

    def test_options_loaded(self):
        import json, tempfile
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'o.json')
            json.dump({'broker_url': ' http://b:1 ', 'broker_key': 'kk'}, open(p, 'w'))
            o = APP.load_options(p)
            self.assertEqual((o['broker_url'], o['broker_key']), ('http://b:1', 'kk'))
            self.assertEqual(APP.load_options(os.path.join(d, 'none.json'))['broker_url'], '')


if __name__ == '__main__':
    unittest.main()
