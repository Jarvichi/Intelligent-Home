"""Copy trail: server-side snapshot fields, and the WHERE1 / WHERE1u string format (Python reference + the browser encoder under node)."""
import base64, json, os, shutil, subprocess, sys, tempfile, unittest, zlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_forward as F
import ui_server

HERE = os.path.dirname(os.path.abspath(__file__))
UI = os.path.join(HERE, '..', 'app', 'ui')


# ---- reference implementation of the format (the same decode as claude_scripts/where/decode_trail.py) ----
def encode(obj, compress=True):
    raw = json.dumps(obj, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
    body = zlib.compress(raw) if compress else raw
    return ('WHERE1:' if compress else 'WHERE1u:') + base64.urlsafe_b64encode(body).decode().rstrip('=')


def decode(text):
    text = ''.join(text.split())
    if text.startswith('WHERE1u:'):
        raw, body = False, text[8:]
    elif text.startswith('WHERE1:'):
        raw, body = True, text[7:]
    else:
        raise ValueError('not a WHERE1 string')
    data = base64.urlsafe_b64decode(body + '=' * (-len(body) % 4))
    return json.loads((zlib.decompress(data) if raw else data).decode('utf-8'))


def sample(n=40):
    trail = [[60 * i + 5, ['moved', 'deduced', 'held'][i % 3], 'living_room', 'hallway',
              'followed on from the hallway (walking chain); a sensor on the way (kitchen) did not fire; moved on timing %d' % i] for i in range(n)]
    return {'v': 1, 'now': 1800000000, 'ver': '2.0.4', 'who': 'andrew',
            'ans': {'room': 'living_room', 'conf': 'weak', 'basis': 'motion_only', 'txt': 'Andrew: home, probably in the Living room (from motion only).'},
            'trail': trail, 'act': [['hallway', 30, 1], ['kitchen', 200, 0]], 'ev': [['sensor', 'hallway', 30], ['recovered', 'kitchen', 200]],
            'belief': [['living_room', 0.61], ['hallway', 0.22], ['kitchen', 0.1]], 'miss': {'hallway': 2}, 'unassigned': 1,
            'health': {'unknown': [], 'untrained': 1}}


class Format(unittest.TestCase):
    def test_round_trip_both_forms(self):
        o = sample()
        self.assertEqual(decode(encode(o)), o)
        self.assertEqual(decode(encode(o, False)), o)
        self.assertTrue(encode(o).startswith('WHERE1:') and encode(o, False).startswith('WHERE1u:'))
        self.assertNotIn('=', encode(o))

    def test_unicode_and_whitespace(self):
        o = sample(1)
        o['ans']['txt'] = 'Caf\u00e9 \u2192 hall'
        s = encode(o)
        self.assertEqual(decode(s[:20] + '\n ' + s[20:]), o)

    def test_typical_trail_fits_one_discord_message(self):
        self.assertLess(len(encode(sample())), 2000)

    def test_rejects_other_strings(self):
        with self.assertRaises(ValueError):
            decode('hello')

    def test_decoder_script_matches(self):
        path = '/homeassistant/claude_scripts/where/decode_trail.py'
        if not os.path.exists(path):
            self.skipTest('decoder not installed here')
        out = subprocess.run([sys.executable, path, encode(sample())], capture_output=True, text=True, check=True).stdout
        self.assertIn('Trail (newest first):', out)
        self.assertIn('living_room', out)


@unittest.skipUnless(shutil.which('node'), 'node not available')
class BrowserEncoder(unittest.TestCase):
    def run_node(self, extra=''):
        script = ("const W=require(%r);const j=%s;" % (os.path.join(UI, 'trail_copy.js'), json.dumps(self.payload())) + extra)
        return subprocess.run(['node', '-e', script], capture_output=True, text=True, check=True).stdout

    def payload(self):
        o = sample(45)
        snap = {'now': o['now'], 'people': {'andrew': {'trail': [[o['now'] - t[0]] + t[1:] for t in o['trail']], 'belief': o['belief']}},
                'act': o['act'], 'ev': o['ev'], 'miss': o['miss'], 'unassigned': 1, 'health': o['health']}
        return {'version': '2.0.4', 'snapshot': snap, 'people': [{'person': 'andrew', 'room': 'living_room', 'confidence': 'weak', 'basis': 'motion_only', 'text': o['ans']['txt']}]}

    def test_deflate_form_decodes_in_python(self):
        s = self.run_node("W.encode(W.build(j,'andrew')).then(x=>process.stdout.write(x));")
        self.assertTrue(s.startswith('WHERE1:'), s[:20])
        o = decode(s)
        self.assertEqual(o['v'], 1)
        self.assertEqual(o['who'], 'andrew')
        self.assertLessEqual(len(o['trail']), 40)
        self.assertEqual(o['trail'][0], [5, 'moved', 'living_room', 'hallway', sample()['trail'][0][4]])
        self.assertEqual(o['ans']['room'], 'living_room')
        self.assertEqual(o['belief'], sample()['belief'])
        self.assertLess(len(s), 2000)

    def test_plain_form_without_compressionstream(self):
        s = self.run_node("delete globalThis.CompressionStream;W.encode(W.build(j,'andrew')).then(x=>process.stdout.write(x));")
        self.assertTrue(s.startswith('WHERE1u:'))
        self.assertEqual(decode(s)['trail'][1][0], 65)

    def test_over_long_trail_is_cut_to_fit(self):
        s = self.run_node("j.snapshot.people.andrew.trail.forEach(t=>t[4]=Array.from({length:40},()=>Math.random().toString(36)).join(''));"
                          "W.encode(W.build(j,'andrew')).then(x=>process.stdout.write(x));")
        self.assertLessEqual(len(s), 1900)
        self.assertGreaterEqual(len(decode(s)['trail']), 1)


class Payload(F.Sim):
    def test_snapshot_fields(self):
        self.home(andrew=False, rob=False)
        self.seed('claire', {'bedroom': 1.0})
        self.engine()
        self.edge('landing', 10)
        self.tick()
        snap = ui_server.public_data(self.e, '2.0.4')['snapshot']
        self.assertEqual(snap['now'], self.t)
        self.assertEqual(set(snap['people']), {'claire', 'andrew', 'rob'})
        c = snap['people']['claire']
        self.assertLessEqual(len(c['trail']), 40)
        self.assertTrue(all(len(t) == 5 for t in c['trail']))
        self.assertTrue(c['belief'] and len(c['belief']) <= 5 and all(isinstance(p, float) for _, p in c['belief']))
        self.assertEqual(c['belief'], sorted(c['belief'], key=lambda b: -b[1]))
        self.assertTrue(all(len(a) == 3 for a in snap['act']))
        self.assertIsInstance(snap['miss'], dict)
        self.assertIsInstance(snap['unassigned'], int)
        self.assertEqual(set(snap['health']), {'unknown', 'untrained'})
        json.dumps(snap)

    def test_unassigned_counts_last_ten_minutes_only(self):
        self.home(claire=False, andrew=False, rob=False)
        self.engine()
        self.e.unassigned = [{'at': self.t - 100, 'room': 'kitchen'}, {'at': self.t - 900, 'room': 'kitchen'}]
        self.tick()
        self.assertEqual(ui_server.snapshot_data(self.e)['unassigned'], 1)


class Wiring(unittest.TestCase):
    def test_ui_has_button_and_script(self):
        ui = open(os.path.join(UI, 'ui.js')).read()
        self.assertIn('Copy trail', ui)
        self.assertIn("document.execCommand('copy')", ui)
        self.assertIn('trail_copy.js', open(os.path.join(UI, 'index.html')).read())
        self.assertIn('/trail_copy.js', ui_server.ASSETS)


if __name__ == '__main__':
    unittest.main()
