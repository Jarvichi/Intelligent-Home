import json, os, sys, tempfile, unittest, urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import inbox_events as ie

ME, BOT = '1111', '9'


class Resp:
    status = 200
    def __enter__(self): return self
    def __exit__(self, *a): return False


class Opener:
    def __init__(self, fail=False): self.sent, self.fail = [], fail
    def __call__(self, req, timeout=0):
        if self.fail: raise urllib.error.URLError('down')
        self.sent.append((req.full_url, req.headers.get('Authorization'), json.loads(req.data)))
        return Resp()


def msg(i, uid=ME, content='hi', bot=False, reactions=None, atts=None):
    return {'id': str(i), 'content': content, 'timestamp': '2026-11-24T10:15:00.000000+00:00', 'author': {'id': uid, 'bot': bot},
            'attachments': atts or [], 'reactions': reactions or []}


class Chan:
    """Fake Discord: get(path) over a message list and a reactions table {(msg, emoji): [users]}."""
    def __init__(self, msgs, users=None): self.msgs, self.users = msgs, users or {}
    def __call__(self, path):
        if '/reactions/' in path:
            mid = path.split('/messages/')[1].split('/')[0]
            emoji = path.split('/reactions/')[1].split('?')[0]
            from urllib.parse import unquote
            return [{'id': u, 'bot': u == BOT} for u in self.users.get((mid, unquote(emoji)), [])]
        if 'after=' in path:
            after = int(path.split('after=')[1].split('&')[0])
            return [m for m in self.msgs if int(m['id']) > after]
        return sorted(self.msgs, key=lambda m: -int(m['id']))[:25 if 'limit=25' in path else 1]


class T(unittest.TestCase):
    def mk(self, live=True, fail=False):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.op = Opener(fail); self.logs = []
        return ie.InboxEvents('http://x:8800/', 'tok', live, self.tmp.name, self.logs.append, opener=self.op)

    def test_safe_ref_and_lines(self):
        self.assertEqual(ie.safe_ref('55', '\U0001f44d'), '55-u1f44d')
        self.assertEqual(ie.safe_ref('55', 'blob:12'), '55-blob:12')
        self.assertEqual(ie.reaction_line('x', '5', 'a\nb'), 'x on message 5: a b')

    def test_reactions_only_from_the_person_on_bot_messages(self):
        up = {'name': '\U0001f44d', 'id': None}
        ch = Chan([msg(20, uid=BOT, bot=True, content='question?', reactions=[{'emoji': up, 'count': 2, 'me': True}]),
                   msg(21, uid=ME, content='mine', reactions=[{'emoji': up, 'count': 1, 'me': False}])],
                  {('20', up['name']): [BOT, ME], ('21', up['name']): [ME]})
        ib = self.mk()
        self.assertEqual(ib.step_reactions('c', ch, 'C', [ME], 'claude-channel'), 0)   # first run: baseline
        ch.msgs.append(msg(22, uid=BOT, bot=True, content='second', reactions=[{'emoji': up, 'count': 2, 'me': True}]))
        ch.users[('22', up['name'])] = [BOT, '77']                       # a stranger reacted: ignored
        self.assertEqual(ib.step_reactions('c', ch, 'C', [ME], 'claude-channel'), 0)
        ch.users[('22', up['name'])] = [BOT, ME]
        self.assertEqual(ib.step_reactions('c', ch, 'C', [ME], 'claude-channel'), 1)
        body = self.op.sent[0][2]
        self.assertEqual((body['kind'], body['source'], body['ref']), ('reaction', 'claude-channel', '22-u1f44d'))
        self.assertEqual(body['text'], '\U0001f44d on message 22: second')
        self.assertEqual(ib.step_reactions('c', ch, 'C', [ME], 'claude-channel'), 0)

    def test_bots_own_reaction_only_is_skipped_without_a_users_call(self):
        up = {'name': 'x', 'id': None}; calls = []
        ch0 = Chan([msg(30, uid=BOT, bot=True, reactions=[{'emoji': up, 'count': 1, 'me': True}])])
        def ch(path): calls.append(path); return ch0(path)
        ib = self.mk(); ib.step_reactions('c', ch, 'C', [ME], 's'); ib.step_reactions('c', ch, 'C', [ME], 's')
        self.assertFalse(any('/reactions/' in c for c in calls))

class ModuleWiring(unittest.TestCase):
    """The add-on's Module: options -> thread setup -> one round against a fake Discord."""
    def setUp(self):
        import main as m
        self.m = m; self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)

    def opts(self, **kw):
        p = os.path.join(self.tmp.name, 'o.json')
        json.dump(dict({'discord_token': 'T', 'inbox_user_id': ME}, **kw), open(p, 'w'))
        return self.m.load_options(p)

    def test_defaults_are_shadow_and_off_without_a_user(self):
        o = self.opts()
        self.assertFalse(o['inbox_live'])
        self.assertEqual(o['inbox_url'], 'http://172.30.32.1:8800')
        mod = self.m.Module(self.opts(inbox_user_id=''), discord=object(), data=self.tmp.name)
        mod.tdiscord = object()
        self.assertIsNone(mod.build_inbox())

    def test_live_without_token_does_not_start(self):
        mod = self.m.Module(self.opts(inbox_events='live'), discord=object(), data=self.tmp.name)
        mod.tdiscord = object()
        self.assertIsNone(mod.build_inbox())

    def test_round_posts_only_the_claude_channel_reactions_and_never_the_hearth_dm(self):
        up = {'name': 'ok', 'id': None}
        chan = Chan([msg(40, uid=BOT, bot=True, reactions=[{'emoji': up, 'count': 2, 'me': True}])], {('40', 'ok'): [BOT, ME]})
        class FakeD:
            def req(s, method, path, body=None):
                if method == 'POST': raise AssertionError('the Hearth DM must not be opened (ih_assistant answers it, task 738)')
                return 200, chan(path)
        mod = self.m.Module(self.opts(inbox_events='live', inbox_token='t', inbox_claude_channel='CC'), discord=object(), data=self.tmp.name)
        mod.tdiscord = FakeD()
        ib = mod.build_inbox(); ib.opener = Opener()
        self.assertEqual(mod.inbox_tick(), 0)                      # baseline round
        chan.msgs.append(msg(41, uid=BOT, bot=True, content='new', reactions=[{'emoji': up, 'count': 2, 'me': True}]))
        chan.users[('41', 'ok')] = [BOT, ME]
        self.assertEqual(mod.inbox_tick(), 1)
        self.assertEqual([(b['kind'], b['source']) for _, _, b in ib.opener.sent], [('reaction', 'claude-channel')])
        self.assertEqual(mod.status()['inbox_events']['sent'], 1)


if __name__ == '__main__':
    unittest.main()
