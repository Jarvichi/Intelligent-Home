"""Persona work queue (task #737 P3b). Synthetic data only."""
import datetime, os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import assistantdb, levels, persona_work, tuning, mcp_prompt


class Store:
    def __init__(self): self.evs = []
    def read_inbox(self, after, limit): return [e for e in self.evs if e['id'] > after][:limit]


class Tb:
    def _brain(self, tool, a): return ('R' * 400, False)
    def mcp_path(self, k): return '/mcp/' + k
    def allowed_tool_names(self, k): return ['mcp__ih__send_message']


class App:
    def __init__(self, adb):
        self.adb, self.t = adb, datetime.datetime(2026, 12, 21, 12, 0).timestamp()
        self.stores = {'rob': Store()}; self.cfg = {'rob': {'levels': dict(levels.GENERIC)}}
        self.toolbox, self.completed, self.replies, self.leased = Tb(), [], [], True
        class S:
            doc_get = staticmethod(lambda n: adb.read_doc('tuning', n)); doc_set = staticmethod(lambda n, d: adb.write_doc('tuning', n, d))
        self.tuning = tuning.Tuning(S, self.clock, lambda: 0.99)
    def clock(self): return self.t
    def now(self): return datetime.datetime.fromtimestamp(self.t)
    def lv(self, k): return self.cfg[k]['levels']
    def lease(self, k, b): return (200, {'ok': True}) if self.leased else (409, {'ok': False})
    def behaviour(self, k, in_chat=True): return {'prompt': '- be short', 'emoji_max': 1, 'gif_ok': False, 'levels': dict(levels.GENERIC)}
    def note_read(self, k, part): return 200, {'text': 'N' * 300}
    def picture_turn(self, key, evs, results): return {}
    def complete_message(self, k, b): self.completed.append(b['event_id']); return 200, {'ok': True}
    def usage_texts_view(self, k): return 200, {'notime': ['holding text']}
    def rng_choice(self, s): return s[0]
    def recent_sent(self, k, since): return [{'ts': self.t - 60, 'text': 'already told her about the vet'}]
    def reply(self, k, b): self.replies.append(b['text']); return 200, {'sent': True}


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.adb = assistantdb.get(self.tmp.name, clock=lambda: 1.0); self.adb.open()
        self.app = App(self.adb); self.w = persona_work.Work(self.app)
    def tearDown(self):
        assistantdb.forget(self.tmp.name); self.tmp.cleanup()

    def msg(self, i, text='hello', mid='555'):
        self.app.stores['rob'].evs.append({'id': i, 'type': 'message', 'text': text, 'msg_id': mid, 'progress_seq': 1})

    def test_first_claim_starts_at_newest_and_never_replays(self):
        self.msg(1); self.msg(2)
        self.assertEqual(self.w.claim('rob', {'holder': 'h'})[1]['why'], 'cursor started')
        self.assertIsNone(self.w.claim('rob', {'holder': 'h'})[1]['work'])

    def test_claim_marks_a_spoken_turn_until_it_is_reported(self):
        self.w.claim('rob', {'holder': 'h'})
        self.app.stores['rob'].evs.append({'id': 3, 'type': 'voice', 'text': 'hi', 'voice_id': 'v1'})
        work = self.w.claim('rob', {'holder': 'h'})[1]['work']
        self.assertTrue(self.w.screen_turn('rob'))
        self.w.result('rob', {'id': work['id'], 'ok': True})
        self.assertFalse(self.w.screen_turn('rob'))

    def test_claim_renders_events_prompt_and_result_moves_cursor(self):
        self.w.claim('rob', {'holder': 'h'}); self.msg(3, 'is the boiler on?')
        code, r = self.w.claim('rob', {'holder': 'h'}); work = r['work']
        self.assertIn('#3 message: is the boiler on? [msg 555]', work['prompt'])
        self.assertIn('behaviour for your reply', work['prompt']); self.assertIn('Progress receipt', work['prompt'])
        self.assertEqual((work['typing_msg'], work['new_session'], work['mcp']), ('555', True, '/mcp/rob'))
        self.assertIn('YOU ARE ROB', work['system']); self.assertIn('HOW YOU WORK', work['system'])
        self.assertIsNone(self.w.claim('rob', {'holder': 'h'})[1]['work'])             # one open claim at a time
        self.assertEqual(self.w.result('rob', {'id': work['id'], 'ok': True, 'sid': 'a' * 36})[0], 200)
        self.assertEqual(self.app.completed, [3])
        self.assertEqual(self.w.state('rob')['cursor'], 3)
        self.msg(4); w2 = self.w.claim('rob', {'holder': 'h'})[1]['work']
        self.assertEqual((w2['sid'], w2['new_session']), ('a' * 36, False))

    def test_self_prompt_text_and_id_reach_the_persona(self):
        self.w.claim('rob', {'holder': 'h'})
        self.app.stores['rob'].evs += [
            {'id': 1, 'type': 'self_prompt', 'source': 'special_day', 'prompt_id': 'special_day_morning', 'text': 'Send one personal greeting.'},
            {'id': 2, 'type': 'self_prompt', 'source': 'self', 'silent': True, 'prompt_id': 'memory_tidy', 'text': 'INTERNAL: tidy your notes.'}]
        prompt = self.w.claim('rob', {'holder': 'h'})[1]['work']['prompt']
        self.assertIn('#1 self_prompt special_day_morning: Send one personal greeting.', prompt)
        self.assertIn('#2 self_prompt memory_tidy: INTERNAL: tidy your notes.', prompt)

    def test_failure_keeps_events_and_sends_the_canned_notice_once(self):
        self.w.claim('rob', {'holder': 'h'}); self.msg(3)
        for n in (1, 2, 3):
            wk = self.w.claim('rob', {'holder': 'h'})[1]['work']
            r = self.w.result('rob', {'id': wk['id'], 'ok': False})[1]
            self.assertEqual(self.w.state('rob')['cursor'], 0)                          # events given back, not lost
        self.assertEqual(self.app.replies, ['holding text'])                            # once per failure streak
        self.assertEqual(r['wait_s'], 120)
        self.assertEqual(len(self.w.claim('rob', {'holder': 'h'})[1]['work']['events']), 1)

    def test_a_retry_is_told_what_was_already_sent(self):
        self.w.claim('rob', {'holder': 'h'}); self.msg(3)
        first = self.w.claim('rob', {'holder': 'h'})[1]['work']
        self.assertNotIn('ALREADY SENT', first['prompt'])                               # first attempt: nothing to warn about
        self.w.result('rob', {'id': first['id'], 'ok': False})
        again = self.w.claim('rob', {'holder': 'h'})[1]['work']['prompt']
        self.assertIn('ALREADY SENT', again); self.assertIn('already told her about the vet', again)

    def test_command_is_handled_in_the_add_on(self):
        self.w.claim('rob', {'holder': 'h'}); self.msg(3, 'set rob gif 3')
        p = self.w.claim('rob', {'holder': 'h'})[1]['work']['prompt']
        self.assertIn('COMMAND handled by the add-on', p); self.assertEqual(self.app.completed, [3])

    def test_lease_refusal_and_stale_claim(self):
        self.app.leased = False
        self.assertEqual(self.w.claim('rob', {'holder': 'x'})[0], 409)
        self.app.leased = True; self.w.claim('rob', {'holder': 'h'}); self.msg(3)
        first = self.w.claim('rob', {'holder': 'h'})[1]['work']
        self.app.t += persona_work.CLAIM_TTL_S + 1
        self.assertEqual(self.w.claim('rob', {'holder': 'h'})[1]['work']['events'], first['events'])   # given back, not lost
        self.assertEqual(self.w.result('rob', {'id': first['id'], 'ok': True})[0], 409)

    def test_handoff_result_wakes_and_is_marked_delivered_on_ok(self):
        self.w.claim('rob', {'holder': 'h'})
        self.assertEqual(self.w.results_add('rob', {'ref': 'r1', 'text': 'boiler fixed'})[0], 200)
        work = self.w.claim('rob', {'holder': 'h'})[1]['work']
        self.assertIn('boiler fixed', work['prompt']); self.assertIn('HANDOFF RESULT READY', work['prompt'])
        self.w.result('rob', {'id': work['id'], 'ok': True})
        self.assertEqual(self.w.results_pending('rob'), [])
        self.app.t = datetime.datetime(2026, 12, 21, 23, 0).timestamp()                 # night: results wait for the morning
        self.w.results_add('rob', {'ref': 'r2', 'text': 'later'})
        self.assertIsNone(self.w.claim('rob', {'holder': 'h'})[1]['work'])

    def test_compact_is_offered_when_big_and_quiet(self):
        self.w.claim('rob', {'holder': 'h'}); self.msg(3)
        wk = self.w.claim('rob', {'holder': 'h'})[1]['work']
        self.w.result('rob', {'id': wk['id'], 'ok': True, 'sid': 'b' * 36, 'context_tokens': 120000})
        self.assertFalse(self.w.claim('rob', {'holder': 'h'})[1]['compact'])             # not quiet yet
        self.app.t += persona_work.COMPACT_IDLE_S + 1
        self.assertTrue(self.w.claim('rob', {'holder': 'h'})[1]['compact'])
        self.w.compact_result('rob', {'ok': True})
        self.assertFalse(self.w.claim('rob', {'holder': 'h'})[1]['compact'])

    def test_cutover_import_keeps_cursor_and_session(self):
        self.msg(1); self.msg(2); self.msg(3)
        self.w.set_cursor('rob', 2, 'c' * 36); self.w.set_cursor('rob', 2, 'not a session')
        wk = self.w.claim('rob', {'holder': 'h'})[1]['work']
        self.assertEqual((wk['events'], wk['sid']), ([3], 'c' * 36))

    def test_voice_rule_levels(self):
        self.assertIn('level is 0', mcp_prompt.voice_rule(0)); self.assertIn('1 reply in 3', mcp_prompt.voice_rule(9))


if __name__ == '__main__':
    unittest.main()


class VersionTest(unittest.TestCase):
    def test_banner_version_matches_config(self):          # the log banner said 0.50.0 for weeks
        import main as appmain
        cfg = open(os.path.join(os.path.dirname(__file__), '..', 'config.yaml')).read()
        self.assertIn('version: "%s"' % appmain.VERSION, cfg)
