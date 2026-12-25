"""Joined-up memory (task #759). Synthetic chats only."""
import datetime, os, sqlite3, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import assistantdb, chatmemory, mcp_prompt, mcp_toolbox as M
from main import Assistant
from store import PersonaStore

NOW = datetime.datetime(2026, 11, 7, 14, 5)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.logs = []
        self.boot()

    def boot(self):
        self.adb = assistantdb.get(self.tmp.name, clock=lambda: 1_800_000_000.0); self.adb.open()
        a = self.app = Assistant.__new__(Assistant)
        a.adb, a.now, a.log, a.tz, a.clock = self.adb, lambda: NOW, self.logs.append, None, lambda: 1_800_000_000.0
        a.stores = {k: PersonaStore(self.tmp.name, k, a.clock, self.adb) for k in ('clara', 'rob')}

    def restart(self):
        assistantdb.forget(self.tmp.name); self.boot()

    def tearDown(self):
        assistantdb.forget(self.tmp.name); self.tmp.cleanup()

    def say(self, who, text, day='01', key='clara', mid=None):
        self.app.remember_chat(key, who, text, mid, '2026-10-%sT09:30:00Z' % day)

    def mem(self, op, key='clara', **a):
        return self.app.memory(key, op, {k.rstrip('_'): v for k, v in a.items()})


class Recall(Base):
    def test_words_and_dates_after_a_restart(self):
        self.say('me', 'Which boiler engineer do you use?', '01')
        self.say('them', 'The boilers are done by Example Heating', '01')
        self.say('them', 'Lunch was nice', '05')
        self.restart()
        text, err = self.mem('recall', words='what did you say about the boiler?')
        self.assertFalse(err)
        self.assertIn('2026-10-01 09:30 THEM: The boilers are done by Example Heating', text)
        self.assertNotIn('Lunch', text)
        self.assertIn('Lunch', self.mem('recall', from_='2026-10-04', to='2026-10-05')[0])
        self.assertIn('Nothing found', self.mem('recall', words='boiler', from_='2026-10-02')[0])

    def test_around_shows_what_was_said_next_to_it(self):
        for i, t in enumerate(['shall I book the MOT?', 'yes, Tuesday']):
            self.say('me' if i == 0 else 'them', t)
        self.assertIn('yes, Tuesday', self.mem('recall', around=1)[0])
        self.assertTrue(self.mem('recall', around=99)[1])

    def test_odd_input_is_not_query_syntax(self):
        self.say('them', 'the cat "Tom" AND (friends)')
        for words in ('a "b', 'AND', 'cat OR (', 'NEAR(cat', 'col:cat', 'the'):
            self.assertFalse(self.mem('recall', words=words)[1], words)
        self.assertTrue(self.mem('recall')[1])
        self.assertTrue(self.mem('recall', words='cat', from_='yesterday')[1])

    def test_private_to_the_persona(self):
        self.say('them', 'secret surprise party', key='rob')     # not a memory persona: nothing is kept
        self.assertEqual(self.adb.chat_search('rob', None, None, None, 10), [])
        self.assertTrue(self.mem('recall', key='rob', words='party')[1])
        self.adb.chat_insert('rob', '2026-10-01 09:00', 'them', 'other person party')
        self.assertIn('Nothing found', self.mem('recall', words='party')[0])
        self.assertEqual(self.adb.chat_around('clara', 1, 5), [])

    def test_secrets_duplicates_and_logs(self):
        self.say('them', 'password: abcdefghij1234', mid='7')
        self.say('them', 'password: abcdefghij1234', mid='7')
        rows = self.adb.chat_search('clara', None, None, None, 10)
        self.assertEqual([r['text'] for r in rows], [chatmemory.NOT_KEPT])
        self.assertNotIn('abcdefghij1234', ' '.join(self.logs))

    def test_forget_removes_text_and_index(self):
        self.say('them', 'zanzibar trip plan')
        self.assertIn('forgotten: 1', self.mem('forget', messages=[1])[0])
        self.assertIn('Nothing found', self.mem('recall', words='zanzibar')[0])
        con = sqlite3.connect(self.adb.path)
        self.assertEqual(con.execute("SELECT COUNT(*) FROM chat_fts WHERE chat_fts MATCH 'zanzibar'").fetchone()[0], 0)
        con.close()

    def test_first_start_copies_the_inbox_once(self):
        st = self.app.stores['clara']
        st.append_event({'type': 'message', 'msg_id': '11', 'text': 'my sister visits in May'})
        st.append_event({'type': 'checkin_due'})
        self.app.import_chat_memory()
        self.assertIn('sister visits', self.mem('recall', words='sister')[0])
        self.mem('forget', messages=[1])
        self.app.import_chat_memory()                            # flagged: a forgotten message does not come back
        self.assertIn('Nothing found', self.mem('recall', words='sister')[0])


class Promises(Base):
    def test_open_list_close_and_restart(self):
        self.assertEqual(chatmemory.open_block(self.adb, 'clara'), '')
        self.assertFalse(self.mem('promise_add', who='them', what='send the meter reading', by='2026-11-10')[1])
        self.assertIn('already', self.mem('promise_add', who='them', what='Send the meter reading')[0])
        self.mem('promise_add', who='me', what='ask about the dentist')
        self.restart()
        block = chatmemory.open_block(self.adb, 'clara')
        self.assertIn('#1 they said they would: send the meter reading (since 2026-11-07, by 2026-11-10)', block)
        self.assertIn('#2 you promised: ask about the dentist', block)
        self.assertFalse(self.mem('promise_done', number=1, note='sent')[1])
        self.assertTrue(self.mem('promise_done', number=1)[1])
        self.assertNotIn('meter', chatmemory.open_block(self.adb, 'clara'))
        self.assertEqual(chatmemory.open_block(self.adb, 'rob'), '')

    def test_bad_values(self):
        for a in ({'who': 'x', 'what': 'y'}, {'who': 'me', 'what': ''}, {'who': 'me', 'what': 'y', 'by': 'soon'}):
            self.assertTrue(self.mem('promise_add', **a)[1])


class FakeDiscord:
    last_id = None
    def __init__(self, incoming): self.incoming = incoming
    def messages_after(self, ch, after, n): return self.incoming
    def send(self, ch, text, reply_to): return True
    def call(self, m, p, b=None): return {'id': '999'}


class Wired(Base):
    """The real send and receive paths feed the memory, and the open list reaches the turn."""
    def wire(self):
        a = self.app
        a.cfg = {'clara': {'user_id': 'u1', 'levels': {}}}
        a.discord = {'clara': FakeDiscord([{'id': '21', 'author': {'id': 'u1'}, 'content': 'the plumber comes Friday', 'attachments': []},
                                           {'id': '22', 'author': {'id': 'bot'}, 'content': 'not theirs', 'attachments': []}])}
        a.stores['clara'].update_state(lambda s: s.__setitem__('last_seen', '20'))
        a._channel = lambda k: 'c'
        a.is_live = lambda k: True
        a._stamp_home = lambda k, ev: ev
        for name in ('maybe_intro', 'gif_rate_last', 'trace_message', 'typing_now', 'usage_note_message', 'watch_sent', 'trace_reply', 'publish_reply_progress'):
            setattr(a, name, lambda *x, **k: None)
        a._count_out = lambda *x: None
        a._auto_reply = lambda k, b: False
        a.lv = lambda k: {'emoji_level': 5}
        return a

    def test_in_and_out_are_kept(self):
        a = self.wire()
        a.tick_poll('clara')
        self.assertEqual(a.reply('clara', {'text': 'Noted, Friday for the plumber'})[0], 200)
        a._post_own_chat('clara', 'poll', 1, {'poll': {'question': {'text': 'Plumber time?'}, 'answers': [{'poll_media': {'text': 'morning'}}]}}, {})
        text = self.mem('recall', words='plumber')[0]
        for part in ('THEM: the plumber comes Friday', 'YOU: Noted, Friday', '(poll) Plumber time? | morning'):
            self.assertIn(part, text)
        self.assertNotIn('not theirs', text)

    def test_a_database_fault_never_stops_the_chat(self):
        a = self.wire()
        def broken(*x): raise sqlite3.OperationalError('disk I/O error')
        a.adb.chat_insert = broken
        try:
            self.assertEqual(a.reply('clara', {'text': 'still here'})[1]['sent'], True)
            self.assertNotIn('still here', ' '.join(self.logs))
        finally:
            del a.adb.chat_insert


class Tools(Base):
    def test_only_the_memory_persona_has_the_tools(self):
        names = {'recall', 'promise_add', 'promise_done', 'forget_memory'}
        self.assertTrue(names <= {t['name'] for t in M.tools_for('clara')})
        for key in ('rob', 'claire', 'hearth_x'):
            self.assertFalse(names & {t['name'] for t in M.tools_for(key)})
        self.assertIn('recall', mcp_prompt.setup('clara'))
        self.assertNotIn('MEMORY:', mcp_prompt.setup('rob'))

    def test_call_through_the_toolbox(self):
        self.say('them', 'the spare key is with the neighbour')
        box = M.Toolbox(self.app, 8830)
        r = box.handle('clara', {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': 'recall', 'arguments': {'words': 'spare key'}}})[1]['result']
        self.assertIn('neighbour', r['content'][0]['text'])


if __name__ == '__main__':
    unittest.main()
