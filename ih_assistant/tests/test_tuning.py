"""Behaviour tuning in the add-on (task #737 P3a). Synthetic data only."""
import datetime, os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import levels as L
import tuning


class Store:
    def __init__(self): self.d = {}
    def doc_get(self, n): return self.d.get(n)
    def doc_set(self, n, v): self.d[n] = v


def at(h, d=1):
    return datetime.datetime(2026, 12, d, h, 0).timestamp()


BASE = dict(L.GENERIC)


class T(unittest.TestCase):
    def make(self, now=None, roll=0.0):
        self.s = Store()
        return tuning.Tuning(self.s, clock=lambda: now or at(12), rng=lambda: roll)

    def test_parse_commands_exact_shapes_only(self):
        t = self.make()
        self.assertEqual(t.parse_command('set rob gif 3'), ('set', 'rob', 'gif_level', 3))
        self.assertEqual(t.parse_command('Set clara humor 11'), ('set', 'clara', 'humour_level', 11))
        self.assertEqual(t.parse_command('levels claire'), ('show', 'claire'))
        for junk in ('set rob gif 12', 'please set rob gif 3', 'set rob gif', 'hello'):
            self.assertIsNone(t.parse_command(junk))

    def test_who_may_change_what(self):
        t = self.make()
        self.assertTrue(t.can_edit('clara', 'rob'))                   # Andrew's chat: any persona
        self.assertTrue(t.can_edit('rob', 'rob'))
        self.assertFalse(t.can_edit('rob', 'claire'))
        self.assertIn('not allowed', t.run_command('set claire gif 1', 'rob', lambda p: BASE))

    def test_set_then_effective_with_eleven(self):
        t = self.make()
        self.assertIn('set rob gif to 3', t.run_command('set rob gif 3', 'rob', lambda p: BASE))
        lv, eleven = t.effective('rob', BASE); self.assertEqual((lv['gif_level'], eleven), (3, []))
        self.assertIn('one louder', t.run_command('set rob emoji 11', 'rob', lambda p: BASE))
        lv, eleven = t.effective('rob', BASE); self.assertEqual((lv['emoji_level'], eleven), (10, ['emoji_level']))
        self.assertIn('overrides: emoji_level, gif_level', t.run_command('levels rob', 'rob', lambda p: BASE))
        self.assertEqual(t.effective('claire', BASE)[0]['gif_level'], BASE['gif_level'])   # others untouched

    def test_calibration_rules(self):
        t = self.make(now=at(12))
        self.assertIsNone(t.next_question('rob', first_of_chat=True))
        self.assertIsNone(t.next_question('rob', checkin=True))
        self.assertIsNone(t.next_question('stranger'))
        self.assertEqual(t.next_question('rob')[0], 'gif_level')
        self.assertIsNone(self.make(now=at(23)).next_question('rob'))          # never at night
        self.assertIsNone(self.make(roll=0.9).next_question('rob'))            # only a fraction of eligible replies
        self.assertTrue(t.mark_asked('rob', 'gif_level'))
        self.assertIsNone(t.next_question('rob'))                              # pending answer / 7 day gap
        self.assertFalse(t.mark_asked('rob', 'nonsense'))

    def test_answer_moves_a_small_step_and_logs(self):
        t = self.make(now=at(12))
        t.mark_asked('rob', 'gif_level')
        note = t.apply_answer('rob', '1', {'gif_level': 7})
        self.assertIn('gif 7 -> 5', note)                                      # max step 2
        self.assertEqual(t.effective('rob', BASE)[0]['gif_level'], 5)
        self.assertEqual(self.s.d['overrides']['_log'][-1]['source'], 'asked')
        self.assertIsNone(t.apply_answer('rob', '1', {'gif_level': 5}))        # question cleared
        t.mark_asked('rob', 'funny_level')
        self.assertIn('fine', t.apply_answer('rob', 'fine thanks', {'funny_level': 5}))
        self.assertIsNone(self.make().parse_answer('this is a long ordinary chat message about something else entirely'))

    def test_calibration_lines_and_first_of_chat(self):
        t = self.make(now=at(12))
        msgs = [{'type': 'message', 'text': 'hi'}]
        self.assertEqual(t.calibration_lines('rob', msgs, BASE), [])           # the first message of a chat never gets a question
        out = t.calibration_lines('rob', msgs, BASE)
        self.assertTrue(out and 'calibration_asked' in out[0])
        self.assertEqual(t.calibration_lines('rob', [{'type': 'checkin_due'}], BASE), [])


if __name__ == '__main__':
    unittest.main()
