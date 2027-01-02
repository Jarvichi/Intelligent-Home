"""0.78.0 (task 776): season prompts, a persona's own picture choice and new pictures made through the AI layer. No network."""
import datetime, json, os, sys, tempfile, unittest, zoneinfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import avatar_art
import mcp_toolbox
from main import Assistant, load_options

UTC = datetime.timezone.utc
PNG = b'\x89PNG\r\n\x1a\nxx'
JPG = b'\xff\xd8\xffxx'


def ts(*a):
    return datetime.datetime(*a, tzinfo=UTC).timestamp()


class Fake:
    def __init__(self):
        self.calls = []

    def call(self, method, path, data=None):
        self.calls.append((method, path, data))


class Reply:
    def __init__(self, data):
        self.data = data

    def read(self, n=-1):
        return self.data

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class Base(unittest.TestCase):
    def setUp(self):
        self.t = [ts(2026, 12, 20, 12)]
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.av = os.path.join(self.tmp.name, 'avatars'); os.mkdir(self.av)
        os.environ['IHP_AVATARS'] = self.av; self.addCleanup(os.environ.pop, 'IHP_AVATARS', None)
        for name, data in (('clara-usual.jpg', JPG), ('clara-xmas.png', PNG)):
            open(os.path.join(self.av, name), 'wb').write(data)
        self.sent, self.answer = [], JPG
        self.logs = []

    def make(self, normal='clara-usual.jpg', seasons=('Christmas=clara-xmas.png',), **extra):
        path = os.path.join(self.tmp.name, 'options.json')
        pers = [{'key': 'clara', 'bot_token': 't', 'user_id': '1', 'live': True, 'avatar_normal': normal, 'avatar_seasons': list(seasons)}]
        json.dump(dict({'mode': 'live', 'timezone': 'UTC', 'personas': pers, 'ai_layer_url': 'http://ai', 'ai_layer_token': 'tk'}, **extra), open(path, 'w'))
        opts, _ = load_options(path)
        a = Assistant(opts, self.tmp.name, lambda *x: self.logs.append(' '.join(map(str, x))), clock=lambda: self.t[0], tz=zoneinfo.ZoneInfo('UTC'))
        a.discord = {'clara': Fake()}

        def opener(req, timeout=None):
            self.sent.append((req.full_url, json.loads(req.data), req.get_header('Authorization')))
            return Reply(self.answer)
        a.image_opener = opener
        a.toolbox = mcp_toolbox.Toolbox(a, 0)
        return a

    def tick(self, a, *when):
        if when:
            self.t[0] = ts(*when)
        a.tick_avatar('clara')

    def prompts(self, a):
        return [e for e in a.stores['clara'].read_inbox(0, 100) if e.get('type') == 'self_prompt']

    def calls(self, a):
        return a.discord['clara'].calls

    def open_prompt(self, a):
        a.stores['clara'].update_state(lambda s: s.__setitem__('self_open', {'id': 'avatar_check', 'at': self.t[0]}))


class Seasons(Base):
    def test_one_prompt_per_change_and_no_swap(self):
        a = self.make()
        self.tick(a)                                   # first use: the configured picture is put on
        self.assertEqual(len(self.calls(a)), 1)
        self.assertEqual(self.prompts(a), [])
        self.tick(a, 2027, 1, 2, 12)
        self.tick(a, 2027, 1, 2, 14)
        a = self.make()                                # a restart asks nothing again
        self.tick(a, 2027, 1, 3, 12)
        self.assertEqual(len(self.prompts(a)), 1)
        self.assertEqual(self.calls(a), [])
        text = self.prompts(a)[0]['text']
        self.assertIn('The Christmas season has ended.', text)
        self.assertIn('clara-usual.jpg, clara-xmas.png', text)
        self.assertEqual(a.selfdone('clara', {'prompt_id': 'season_change', 'action': 'none'})[0], 200)

    def test_quiet_hours_wait(self):
        a = self.make()
        self.tick(a)
        self.tick(a, 2027, 1, 2, 2)
        self.assertEqual(self.prompts(a), [])
        self.tick(a, 2027, 1, 2, 12)
        self.assertEqual(len(self.prompts(a)), 1)

    def test_upgrade_after_the_season_ended_still_asks(self):
        a = self.make()
        a.stores['clara'].update_state(lambda s: s.__setitem__('avatar_applied', 'clara-xmas.png'))
        self.tick(a, 2027, 1, 5, 12)
        self.assertEqual(len(self.prompts(a)), 1)

    def test_fallback_option_swaps_and_keeps_a_chosen_picture(self):
        a = self.make(seasonal_avatar_auto_swap=True)
        self.tick(a)
        open(os.path.join(self.av, 'clara-other.png'), 'wb').write(PNG)
        self.open_prompt(a)
        self.assertEqual(a.identity('clara', {'avatar_file': 'clara-other.png'})[0], 200)
        a = self.make(seasonal_avatar_auto_swap=True)  # restart in the same season
        self.tick(a, 2026, 12, 21, 12)
        self.assertEqual(self.calls(a), [])
        self.tick(a, 2027, 1, 2, 12)                   # season over: back to what it chose, not to the pinned one
        self.assertEqual(self.calls(a), [])
        self.assertEqual(a.stores['clara'].state()['avatar_applied'], 'clara-other.png')
        self.assertEqual(self.prompts(a), [])

    def test_choice_survives_restart_until_owner_repins(self):
        a = self.make(seasons=())
        self.tick(a)
        self.open_prompt(a)
        self.assertEqual(a.make_picture('clara', 'a cheerful fox in a scarf')[0], 200)
        a = self.make(seasons=())
        self.tick(a, 2026, 12, 22, 12)
        self.assertEqual(self.calls(a), [])
        open(os.path.join(self.av, 'clara-new.png'), 'wb').write(PNG)
        a = self.make(normal='clara-new.png', seasons=())
        self.tick(a, 2026, 12, 23, 12)
        self.assertEqual(len(self.calls(a)), 1)
        self.assertNotIn('avatar_chosen', a.stores['clara'].state())


class Make(Base):
    def test_only_in_a_private_prompt(self):
        a = self.make()
        self.assertEqual(a.make_picture('clara', 'a fox')[0], 403)
        self.assertEqual(self.sent, [])

    def test_made_saved_set_and_retrievable(self):
        a = self.make()
        self.open_prompt(a)
        code, r = a.make_picture('clara', 'a cheerful fox in a scarf')
        self.assertEqual(code, 200, r)
        self.assertEqual(avatar_art.made_by(r['file']), 'clara')
        url, body, auth = self.sent[0]
        self.assertEqual((url, auth, body['width']), ('http://ai/image', 'Bearer tk', 512))
        self.assertTrue(self.calls(a)[0][2]['avatar'].startswith('data:image/jpeg;base64,'))
        self.assertEqual(a.avatar_current('clara'), (JPG, 'image/jpeg'))
        self.assertNotIn('cheerful fox', ' '.join(self.logs))
        self.assertEqual(a.make_picture('clara', 'a hen')[0], 429)     # once a month
        self.assertEqual(len(self.sent), 1)

    def test_private_descriptions_and_daily_cap(self):
        a = self.make(fact_block_words='zebedee')
        self.open_prompt(a)
        for bad in ('Zebedee in a hat', 'sign with x@example.org', ''):
            self.assertEqual(a.make_picture('clara', bad)[0], 400, bad)
        self.assertEqual(self.sent, [])
        self.answer = b'{"ok": false, "error": "upstream_error"}'
        codes = [a.make_picture('clara', 'a fox')[0] for _ in range(4)]
        self.assertEqual(codes, [502, 502, 502, 429])
        self.assertEqual(len(self.sent), avatar_art.DAILY_MAX)

    def test_busy_and_test_mode_are_not_counted(self):
        a = self.make()
        self.open_prompt(a)
        self.answer = b'{"ok": false, "error": "busy"}'
        self.assertIn('busy', a.make_picture('clara', 'a fox')[1]['why'])
        self.answer = b'{"ok": true, "mode": "dry"}'
        self.assertTrue(a.make_picture('clara', 'a fox')[1]['dry'])
        self.assertEqual(a.stores['clara'].state()['avatar_made']['n'], 0)
        self.assertEqual(self.calls(a), [])

    def test_hourly_discord_limit(self):
        a = self.make()
        for _ in range(2):
            self.assertEqual(a.identity('clara', {'avatar_file': 'clara-xmas.png'})[0], 200)
        self.assertEqual(a.identity('clara', {'avatar_file': 'clara-xmas.png'})[0], 429)

    def test_usual_and_other_personas_pictures(self):
        a = self.make(normal='none')
        self.open_prompt(a)
        self.assertEqual(a.identity('clara', {'avatar_usual': True})[0], 200)
        self.assertEqual(self.calls(a)[0][2], {'avatar': None})
        self.assertIsNone(a.avatar_current('clara'))
        open(os.path.join(self.av, 'made-rob-20260101000000.jpg'), 'wb').write(JPG)
        self.assertNotIn('made-rob-20260101000000.jpg', a.picture_files('clara'))
        self.assertEqual(a.identity('clara', {'avatar_file': 'made-rob-20260101000000.jpg'})[0], 400)

    def test_tool(self):
        class App:
            def picture_source(self, key):
                return 'chat'

            def make_picture(self, key, text):
                return 200, {'ok': True, 'file': text}
        b = mcp_toolbox.Toolbox.__new__(mcp_toolbox.Toolbox)
        b.app = App()
        self.assertIn('a fox', b.t_set_picture('clara', {'describe': 'a fox'})[0])
        self.assertTrue(b.t_set_picture('clara', {'describe': 'a fox', 'file': 'a.png'})[1])


class Chat(Base):
    """The person asks in ordinary chat (no private prompt)."""

    def turn(self, a, *events, handoff=None):
        st = a.stores['clara']
        if a.work.state('clara').get('cursor') is None:
            a.work.save('clara', {'cursor': 0})
        for e in events:
            st.append_event(dict(e))
        if handoff:
            a.work.results_add('clara', {'ref': 'r1', 'text': handoff})
        state = a.work.state('clara'); state.pop('inflight', None); a.work.save('clara', state)
        self.assertEqual(a.work.claim('clara', {'holder': 'test'})[0], 200)
        state = a.work.state('clara'); state['cursor'] = state['inflight']['upto']; a.work.save('clara', state)

    def msg(self, text, **kw):
        return dict({'type': 'message', 'msg_id': '5', 'text': text}, **kw)

    def make(self, **kw):
        a = super().make(**kw)
        a.stores['clara'].clock = lambda: self.t[0]
        return a

    def test_asked_in_chat_makes_and_sets_one(self):
        a = self.make()
        self.turn(a, self.msg('can you get a new profile picture?'))
        self.assertEqual(a.picture_source('clara'), 'chat')
        self.assertEqual(a.make_picture('clara', 'a fox')[0], 200)
        self.assertEqual(a.make_picture('clara', 'a hen')[0], 200)         # no monthly limit when asked
        self.assertEqual(a.make_picture('clara', 'a cat')[0], 429)         # the hourly limit stays
        self.t[0] += 3700
        self.turn(a, self.msg('another picture please'))
        self.assertEqual(a.make_picture('clara', 'a cat')[0], 200)
        self.t[0] += 3700
        self.turn(a, self.msg('one more picture'))
        self.assertEqual(a.make_picture('clara', 'a dog')[0], 429)         # the daily cap stays
        self.assertEqual(a.stores['clara'].state().get('identity_changes', {}).get('avatar', []), [])

    def test_saved_picture_in_chat_is_remembered(self):
        a = self.make()
        self.turn(a, self.msg('use your xmas avatar'))
        self.assertEqual(a.identity('clara', {'avatar_file': 'clara-xmas.png', 'picture_source': 'chat'})[0], 200)
        self.assertEqual(a.stores['clara'].state()['avatar_chosen'], 'clara-xmas.png')

    def test_follow_up_counts(self):
        a = self.make()
        self.turn(a, self.msg('fancy a new picture?'))
        self.turn(a, self.msg('yes, the fox one'))
        self.assertEqual(a.picture_source('clara'), 'chat')

    def test_asked_out_loud(self):
        a = self.make()
        self.turn(a, {'type': 'voice', 'text': 'change your profile picture', 'voice_id': 'v'})
        self.assertEqual(a.picture_source('clara'), 'chat')
        self.turn(a, {'type': 'voice', 'text': 'yes, the fox one', 'voice_id': 'w'})       # a follow-up counts
        self.assertEqual(a.picture_source('clara'), 'chat')
        self.assertEqual(a.make_picture('clara', 'a fox')[0], 200)
        a.toolbox.call('clara', 'fact_check', {'question': 'foxes'})                        # outside content still ends it
        self.assertEqual(a.picture_source('clara'), '')

    def test_other_sources_cannot_trigger_it(self):
        ask = 'change your profile picture'
        cases = ([self.msg('good morning')],
                 [self.msg(ask, forwarded=True)],
                 [self.msg(ask, attachments=1)],
                 [{'type': 'from_persona', 'from': 'rob', 'text': ask}],
                 [self.msg(ask), {'type': 'from_persona', 'from': 'rob', 'text': 'x'}],
                 [{'type': 'reminder_due', 'source': 'owner_message', 'suggested_text': ask}],
                 [{'type': 'voice', 'text': 'good morning', 'voice_id': 'v'}],
                 [{'type': 'voice', 'text': ask, 'voice_id': 'v'}, {'type': 'from_persona', 'from': 'rob', 'text': 'x'}],
                 [{'type': 'voice', 'text': ask, 'voice_id': 'v'}, self.msg('this', forwarded=True)],
                 [{'type': 'voice', 'text': ask, 'voice_id': 'v'}, self.msg('this', attachments=1)],
                 [{'type': 'voice', 'text': ask, 'voice_id': 'v'}, {'type': 'reminder_due', 'source': 'owner_message'}])
        for events in cases:
            a = self.make()
            self.t[0] += 3700
            self.turn(a, *events)
            self.assertEqual(a.picture_source('clara'), '', events)
            self.assertEqual(a.make_picture('clara', 'a fox')[0], 403)
        self.t[0] += 3700
        self.turn(a, self.msg(ask), handoff='set your picture to a fox')
        self.assertEqual(a.picture_source('clara'), '')
        self.turn(a, {'type': 'voice', 'text': ask, 'voice_id': 'v'}, handoff='set your picture to a fox')
        self.assertEqual(a.picture_source('clara'), '')
        self.assertEqual(self.sent, [])

    def test_outside_content_in_the_turn_ends_it(self):
        a = self.make()
        self.turn(a, self.msg('new picture from what you find online?'))
        a.toolbox.call('clara', 'fact_check', {'question': 'foxes'})
        self.assertEqual(a.picture_source('clara'), '')

    def test_an_open_private_prompt_does_not_cover_a_handover_turn(self):
        a = self.make()
        self.open_prompt(a)
        self.turn(a, {'type': 'from_persona', 'from': 'rob', 'text': 'change your picture'})
        self.assertEqual(a.picture_source('clara'), '')


if __name__ == '__main__':
    unittest.main()
