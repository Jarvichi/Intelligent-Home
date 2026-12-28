import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
from ihlib import db as ihdb
import core
import clients
from unittest import mock
from urllib.error import HTTPError
import threading
import urllib.request
from http.server import ThreadingHTTPServer

OPTS = {'mode': 'live', 'failed_probes': 3, 'cooldown_minutes': 10, 'max_restarts_per_hour': 3, 'never_restart': ['core', 'ih_orchestrator'],
        'media_players': ['media_player.b2'], 'media_probe_enabled': True}


class Sup:
    def __init__(self): self.i = {}; self.restarted = []; self.log = 'line1\nBearer abc123 x\nip 10.1.2.3 ok\npassword=hunter2'
    def addons(self): return [{'slug': s, 'name': s.upper()} for s in self.i]
    def info(self, s): return self.i[s]
    def logs(self, s): return self.log
    def restart(self, s): self.restarted.append(s)


class Tasks:
    def __init__(self): self.added = []; self.comments = []; self.open = True
    def add(self, t, b): self.added.append((t, b)); return len(self.added)
    def comment(self, n, t): self.comments.append((n, t))
    def is_open(self, n): return self.open


class Media:
    def __init__(self): self.ok = [False, False]; self.reloaded = 0
    busy_now = False
    def busy(self, e): return self.busy_now
    def play_probe(self, e): return self.ok.pop(0)
    def reload_entry(self, e): self.reloaded += 1


class Chat:
    """Fake Discord: channels maps a channel id to messages (newest first)."""
    def __init__(self): self.channels = {}; self.fail = False
    def me(self, tok): return 'HEARTH'
    def messages(self, ch, tok):
        if self.fail: raise OSError('x')
        return self.channels.get(ch, [])
    def dm_channel(self, tok, uid): return 'dm-' + uid


class Host:
    def __init__(self, now): self.s = None; self.sent = []; self.retry_ok = True; self.now = now
    def status(self): return self.s
    def send(self, op, timeout=60, **kw):
        self.sent.append((op, kw)); return {'ok': self.retry_ok if op == 'retry' else True}


def msg(i, author='U1', bot=False, content='please check the thing', ago=0, now=1000000.0, react=False):
    from datetime import datetime, timezone
    return {'id': i, 'author': {'id': author, 'bot': bot}, 'content': content, 'reactions': [{'me': True}] if react else [],
            'timestamp': datetime.fromtimestamp(now - ago, timezone.utc).isoformat()}


IDLE = 'old output\n❯ hello\n● done\n────\n❯ \n────\n'
BUSY = '● working\n  esc to interrupt\n❯ \n'


class Page(unittest.TestCase):
    def test_shared_ui_assets_are_served_to_ingress(self):
        import main
        with mock.patch.object(main, 'PEER', '127.0.0.1'):
            server = ThreadingHTTPServer(('127.0.0.1', 0), main.handler(None, None, None, None))
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            try:
                for path in ('/', '/ih-ui.css', '/ih-ui.js', '/ih-elements.css', '/ih-elements.js'):
                    with urllib.request.urlopen('http://127.0.0.1:%d%s' % (server.server_port, path), timeout=3) as response:
                        self.assertEqual(response.status, 200)
            finally:
                server.shutdown(); thread.join(); server.server_close()


class T(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        self.db = ihdb.open_db(os.path.join(d, 'ih.db'), core.MIGRATIONS)
        self.kv = ihdb.KV(self.db, 'w')
        self.sup, self.tasks, self.media, self.notes, self.now = Sup(), Tasks(), Media(), [], [1000000.0]
        self.opts = dict(OPTS)
        self.http = {'ok': True}
        self.wd = core.Watchdog(self.db, self.kv, self.sup, lambda u: (self.http['ok'], 'x'), self.tasks, self.notes.append, self.media, lambda: self.opts, lambda: self.now[0])

    def run_cycles(self, n, step=60):
        for _ in range(n):
            self.wd.cycle(); self.now[0] += step

    def started(self, slug='a', **kw):
        self.sup.i[slug] = dict({'state': 'started', 'boot': 'auto', 'ingress': True, 'ingress_port': 8000, 'ip_address': '1.2.3.4'}, **kw)

    def test_failure_line_has_type_reason_and_no_secret(self):
        lines = []
        self.wd.log = lines.append
        self.opts['tasks_token'] = 'sekrit-value-123'
        self.started(); self.http['ok'] = False
        self.sup.logs = lambda s: (_ for _ in ()).throw(ValueError('bad sekrit-value-123'))
        self.run_cycles(3)
        text = ' '.join(lines)
        self.assertIn('read log of a failed: ValueError: bad ***', text)
        self.assertNotIn('sekrit-value-123', text)

    def test_healthy_nothing_happens(self):
        self.started(); self.run_cycles(5)
        self.assertEqual(self.sup.restarted, []); self.assertEqual(self.tasks.added, [])

    def test_failed_task_is_retried_after_addon_recovers(self):
        self.started('core'); self.http['ok'] = False
        add = self.tasks.add
        self.tasks.add = mock.Mock(side_effect=OSError('unavailable'))
        self.run_cycles(3)
        self.assertIn('could not be filed', self.notes[-1])
        self.assertIsNone(self.db.query('SELECT task FROM incidents')[0][0])
        self.tasks.add = add
        self.http['ok'] = True
        self.run_cycles(1)
        self.assertEqual(len(self.tasks.added), 1)
        self.assertEqual(self.db.query('SELECT task FROM incidents')[0][0], 1)

    def test_http_server_error_is_unhealthy_and_auth_can_fallback(self):
        with mock.patch.object(clients.urllib.request, 'urlopen', side_effect=HTTPError('http://x', 503, 'error', {}, None)):
            self.assertFalse(clients.http_probe('http://x')[0])
        self.started()
        probe = mock.Mock(side_effect=[(True, 'HTTP 404'), (True, 'HTTP 200')])
        self.wd.http_probe = probe
        self.assertTrue(self.wd.probe('a', self.sup.i['a'])[0])
        self.assertTrue(probe.call_args_list[0].args[0].endswith('/healthz'))
        self.assertTrue(probe.call_args_list[1].args[0].endswith('/'))

    def test_stuck_restarts_after_three(self):
        self.started(); self.http['ok'] = False
        self.run_cycles(2); self.assertEqual(self.sup.restarted, [])
        self.run_cycles(1); self.assertEqual(self.sup.restarted, ['a'])
        self.assertEqual(len(self.tasks.added), 1)
        self.assertEqual(self.tasks.added[0][0].startswith('Add-on'), True)
        self.assertEqual(len(self.notes), 1)

    def test_redaction(self):
        self.started(); self.http['ok'] = False; self.run_cycles(3)
        ex = self.db.query('SELECT excerpt FROM incidents')[0][0]
        for bad in ('abc123', '10.1.2.3', 'hunter2'): self.assertNotIn(bad, ex)

    def test_dry_restarts_nothing_marks_task(self):
        self.opts['mode'] = 'dry'; self.started(); self.http['ok'] = False; self.run_cycles(4)
        self.assertEqual(self.sup.restarted, [])
        self.assertTrue(self.tasks.added[0][0].startswith('[DRY]'))
        self.assertEqual(self.db.query('SELECT dry FROM incidents')[0][0], 1)

    def test_cooldown_and_hourly_limit(self):
        self.started(); self.http['ok'] = False
        self.run_cycles(3)                         # restart 1
        self.run_cycles(5); self.assertEqual(len(self.sup.restarted), 1)   # inside cool-down
        for _ in range(4): self.run_cycles(11, 60)
        self.assertEqual(len(self.sup.restarted), 3)   # never more than 3 in the hour window while it keeps failing
        self.assertTrue(any('escalated' in r[0] for r in self.db.query('SELECT action FROM incidents')))

    def test_never_restart_list_gets_task_only(self):
        self.started('core'); self.started('32c8114c_ih_orchestrator'); self.http['ok'] = False; self.run_cycles(3)
        self.assertEqual(self.sup.restarted, [])
        self.assertEqual(len(self.tasks.added), 2)

    def test_suffix_match(self):
        self.assertTrue(core.listed('32c8114c_ih_orchestrator', ['ih_orchestrator']))
        self.assertFalse(core.listed('x_ih_orchestrator2', ['ih_orchestrator']))

    def test_stopped_boot_auto_after_seen_started(self):
        self.started(); self.run_cycles(1)
        self.sup.i['a']['state'] = 'stopped'; self.run_cycles(3)
        self.assertEqual(self.sup.restarted, ['a'])

    def test_stopped_never_seen_or_manual_ignored(self):
        self.sup.i['m'] = {'state': 'stopped', 'boot': 'manual'}; self.sup.i['n'] = {'state': 'stopped', 'boot': 'auto'}
        self.run_cycles(6); self.assertEqual(self.sup.restarted, [])

    def test_dedupe_repeat_is_comment(self):
        self.opts['cooldown_minutes'] = 1; self.opts['max_restarts_per_hour'] = 9
        self.started(); self.http['ok'] = False; self.run_cycles(3); self.run_cycles(40)
        self.assertEqual(len(self.tasks.added), 1); self.assertTrue(self.tasks.comments)

    def test_disabled_addon_ignored(self):
        self.started(); s = self.wd.st('a'); s['enabled'] = False; self.wd.save('a', s)
        self.http['ok'] = False; self.run_cycles(6); self.assertEqual(self.sup.restarted, [])

    def test_media_retry_after_reload(self):
        self.media.ok = [False, True]; r = self.wd.media_cycle()
        self.assertEqual(self.media.reloaded, 1); self.assertIn('retry ok', r[0][1])
        self.assertEqual(self.wd.media_cycle(), [])   # rate limit 30 min

    def test_media_skips_busy_player(self):
        self.media.busy_now = True; self.media.ok = [False, False]
        self.assertEqual(self.wd.media_cycle(), []); self.assertEqual(self.media.reloaded, 0)
        self.media.busy_now = False; self.media.ok = [True]
        self.assertEqual(self.wd.media_cycle()[0][1], 'ok')   # checked as soon as it is idle

    def boom(self, *a):
        raise OSError('HTTP 500')

    def test_media_probe_error_counts_as_failed(self):
        self.media.play_probe = self.boom
        r = self.wd.media_cycle()
        self.assertIn('retry failed', r[0][1])
        self.assertEqual((self.media.reloaded, len(self.notes), len(self.tasks.added)), (1, 1, 1))
        for _ in range(20):                            # same 30 min limit as any failed probe
            self.now[0] += 60; self.assertEqual(self.wd.media_cycle(), [])
        self.assertEqual((self.media.reloaded, len(self.notes), len(self.tasks.added)), (1, 1, 1))

    def test_media_failure_says_why(self):
        def probe(e):
            self.media.why = 'no reaction within 10 s (state before: unavailable, after: unavailable)'
            return False
        self.media.play_probe = probe
        said = []; self.tasks.add = lambda title, desc: said.append(desc) or 1
        self.wd.media_cycle()
        excerpt = self.db.query("SELECT excerpt FROM incidents WHERE slug LIKE 'media.%'")[0][0]
        for text in (said[0], excerpt, self.notes[0]):
            self.assertIn('First try: no reaction', text); self.assertIn('After reload:', text)

    def test_media_error_reason_is_kept(self):
        self.media.play_probe = self.boom
        said = []; self.tasks.add = lambda title, desc: said.append(desc) or 1
        self.wd.media_cycle()
        self.assertRegex(said[0], r'First try: \w+(Error|Exception): ')

    def test_media_reload_and_task_errors_do_not_repeat(self):
        self.opts['media_players'] = ['media_player.b2', 'media_player.b3']
        self.media.play_probe = self.media.reload_entry = self.tasks.add = self.boom
        self.assertEqual(len(self.wd.media_cycle()), 2)
        self.now[0] += 60
        self.assertEqual(self.wd.media_cycle(), [])
        self.assertEqual(len(self.notes), 2)

    def media_for(self, hours):
        """Run the media check every minute for that many simulated hours."""
        for _ in range(int(hours * 60)):
            self.wd.media_cycle(); self.now[0] += 60

    def counts(self):
        incidents = self.db.query("SELECT COUNT(*) FROM incidents WHERE slug LIKE 'media.%'")[0][0]
        return len(self.tasks.added), len(self.notes), incidents, self.media.reloaded

    def test_media_always_failing_for_24h(self):
        for probe in (self.boom, lambda e: False):
            self.setUp()
            self.media.play_probe = probe
            self.media_for(24)
            self.assertEqual(self.counts(), (1, 1, 1, 5))   # reloads at 0, 1, 3, 7 and 15 h
            self.media_for(48)
            self.assertEqual(self.counts(), (1, 1, 1, 7))   # then at 31 h and at most once a day

    def test_media_new_failure_reuses_open_task(self):
        self.media.play_probe = lambda e: False
        self.media_for(1)
        self.media.play_probe = lambda e: True
        self.media_for(30)
        self.media.play_probe = lambda e: False
        self.media_for(1)
        self.assertEqual((len(self.tasks.added), len(self.tasks.comments), len(self.notes)), (1, 1, 2))
        self.media.play_probe = lambda e: True
        self.media_for(30)
        self.tasks.open = False
        self.media.play_probe = lambda e: False
        self.media_for(1)
        self.assertEqual(len(self.tasks.added), 2)

    def test_media_flapping_is_limited(self):
        seen = [0]                       # works only on the probe straight after a reload
        def flap(e):
            ok, seen[0] = self.media.reloaded > seen[0], self.media.reloaded
            return ok
        self.media.play_probe = flap
        self.media_for(24)
        self.assertEqual(self.counts(), (1, 1, 1, 5))   # broken between reloads: one task

    def test_media_task_filing_is_retried(self):
        add, self.tasks.add = self.tasks.add, self.boom
        self.media.play_probe = lambda e: False
        self.media_for(1)
        self.tasks.add = add
        self.media_for(3)
        self.assertEqual((len(self.tasks.added), len(self.notes)), (1, 1))

    def test_one_failing_check_does_not_block_the_others(self):
        import main
        ran = []
        wd = mock.Mock()
        wd.cycle.side_effect = ValueError('x')
        wd.media_cycle.side_effect = OSError('y')
        wd.discord_check.side_effect = lambda: ran.append('discord')
        self.assertEqual(main.run_checks(wd), 'OSError')
        self.assertEqual(ran, ['discord'])

    def test_media_not_in_dry(self):
        self.opts['mode'] = 'dry'; self.assertEqual(self.wd.media_cycle(), [])


class DiscordCheck(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        self.db = ihdb.open_db(os.path.join(d, 'ih.db'), core.MIGRATIONS); self.kv = ihdb.KV(self.db, 'w')
        self.tasks, self.notes, self.now, self.chat = Tasks(), [], [1000000.0], Chat()
        self.host = Host(self.now)
        self.opts = dict(OPTS, claude_channel_id='C1', claude_unanswered_minutes=5, discord_bot_token='tok', claude_dm_chats=[], dm_bots=[{'name': 'persona1', 'token': 'ct', 'label': 'Persona One', 'key': 'p1'}])
        self.wd = core.Watchdog(self.db, self.kv, Sup(), lambda u: (True, 'x'), self.tasks, self.notes.append, Media(), lambda: self.opts, lambda: self.now[0],
                                discord=self.chat, host=self.host, incident=lambda: 'no incident')
        self.set_host()

    def set_host(self, pane=IDLE, has=True, created=0, managed=()):
        self.host.s = {'ts': self.now[0], 'has_session': has, 'session_created': created, 'pane': pane, 'managed': list(managed)}

    def tick(self, secs=60, **kw):
        self.now[0] += secs; self.set_host(**kw); return self.wd.discord_check()

    def stuck_msg(self, ago=600): self.chat.channels['C1'] = [msg('1', ago=ago, now=self.now[0])]

    def test_off_without_channel(self):
        self.opts['claude_channel_id'] = ''; self.assertIsNone(self.wd.discord_check())

    def test_healthy(self):
        r = self.wd.discord_check(); self.assertEqual((r['state'], r['probe']), ('started', 'ok')); self.assertEqual(self.host.sent, [])

    def test_host_helper_stale_is_reported_once(self):
        self.host.s['ts'] -= 500
        self.wd.discord_check(); self.wd.discord_check()
        self.assertEqual(len(self.notes), 1); self.assertIn('host helper', self.notes[0])

    def test_grace_after_start(self):
        self.set_host(created=self.now[0] - 30); self.stuck_msg()
        self.assertEqual(self.wd.discord_check()['probe'], 'grace after (re)start'); self.assertEqual(self.host.sent, [])

    def test_unanswered_message_retries_then_fresh_start(self):
        self.stuck_msg()
        r = self.wd.discord_check(); self.assertEqual(r['state'], 'waiting'); self.assertEqual(self.host.sent[0][0], 'retry')
        for _ in range(2): self.tick(300)
        self.assertEqual([o for o, _ in self.host.sent], ['retry'] * 3)
        r = self.tick(300); self.assertEqual(r['probe'], 'retries exhausted -> fresh start')
        self.assertEqual(self.host.sent[-1][0], 'fresh')
        self.assertTrue(any('fresh start' in n for n in self.notes))
        r = self.tick(100); self.assertIn('grace', r['probe'])

    def test_second_fresh_start_within_2h_gives_up_with_a_task(self):
        self.stuck_msg(); st = self.kv.load('claude_chat', {}); st['fresh'] = self.now[0] - 3600; st['retries'] = [self.now[0] - 100] * 3; self.kv.save('claude_chat', st)
        r = self.wd.discord_check(); self.assertEqual(r['probe'], 'stuck, gave up')
        self.assertFalse(any(o == 'fresh' for o, _ in self.host.sent)); self.assertEqual(len(self.tasks.added), 1)

    def test_recovery_posts_once(self):
        self.stuck_msg(); self.wd.discord_check(); self.tick(300)          # stuck post + retry
        self.chat.channels['C1'] = [msg('9', author='CLAUDEBOT', bot=True, ago=1, now=self.now[0])]
        self.tick(60); self.tick(60)
        self.assertEqual(sum('answering again' in n for n in self.notes), 1)

    def test_own_bot_message_is_not_an_answer_and_acks_need_none(self):
        self.chat.channels['C1'] = [msg('2', author='HEARTH', bot=True, ago=500, now=self.now[0]), msg('1', ago=600, now=self.now[0])]
        self.assertEqual(self.wd.discord_check()['state'], 'waiting')
        self.chat.channels['C1'] = [msg('3', content='thanks', ago=900, now=self.now[0])]; self.tick(10)
        self.assertEqual(self.tick(600)['probe'], 'ok')

    def test_login_expired_is_reported_without_retry(self):
        self.stuck_msg(); pane = 'x\n❯ hi\n⎿ Please run /login\n❯ \n'
        r = self.tick(1, pane=pane); self.tick(60, pane=pane)
        self.assertEqual(r['probe'], 'login expired, reported, no retry'); self.assertEqual(self.host.sent, []); self.assertEqual(len(self.notes), 1)

    def test_api_failure_on_screen_retries(self):
        pane = '❯ hi\n⎿  API Error: overloaded_error\n❯ \n'
        self.assertEqual(self.tick(1, pane=pane)['state'], 'waiting'); self.assertEqual(self.host.sent[0][0], 'retry')

    def test_frozen_busy_pane_gets_fresh_start(self):
        self.set_host(pane=BUSY); self.wd.discord_check()
        for _ in range(21): self.tick(60, pane=BUSY)
        self.assertEqual(self.host.sent[-1][0], 'fresh')

    def test_input_stuck_goes_straight_to_fresh_start(self):
        self.stuck_msg(); self.host.retry_ok = False
        self.assertEqual(self.wd.discord_check()['probe'], 'input stuck -> fresh start')

    def test_dry_reports_only(self):
        self.opts['mode'] = 'dry'; self.stuck_msg(); r = self.wd.discord_check()
        self.assertIn('would retry', r['probe']); self.assertEqual((self.host.sent, self.notes, self.tasks.added), ([], [], []))
        self.assertEqual(self.db.query("SELECT dry FROM incidents WHERE slug='discord.claude'")[0][0], 1)

    def test_persona_dm_is_alert_only(self):
        self.opts['claude_dm_chats'] = ['77:persona1']; self.chat.channels['dm-77'] = [msg('5', author='77', ago=1500, now=self.now[0])]
        self.set_host(managed=['p1']); r = self.wd.discord_check()
        self.assertEqual(r['probe'], 'ok'); self.assertEqual(self.host.sent, [])
        self.assertEqual(sum('Persona One has not answered' in n for n in self.notes), 1); self.tick(60, managed=['p1']); self.assertEqual(len(self.notes), 1)

    def test_unmanaged_dm_counts_as_stuck_and_fresh_start_carries_the_message(self):
        self.opts['claude_dm_chats'] = ['77:persona1']; self.chat.channels['dm-77'] = [msg('5', author='77', ago=1500, now=self.now[0])]
        self.wd.discord_check(); st = self.kv.load('claude_chat', {}); st['retries'] = [self.now[0] - 100] * 3; self.kv.save('claude_chat', st); self.tick(300)
        op, kw = self.host.sent[-1]; self.assertEqual(op, 'fresh'); self.assertEqual(kw['details'][0]['msg_id'], '5')

    def test_read_failure_does_not_raise(self):
        self.chat.fail = True; self.assertEqual(self.wd.discord_check()['probe'], 'ok')

    def test_watch_switch_off(self):
        s = self.wd.st('discord.claude'); s['enabled'] = False; self.wd.save('discord.claude', s)
        self.stuck_msg(); self.wd.discord_check(); self.assertEqual((self.notes, self.host.sent), ([], []))


class DmBotsOption(unittest.TestCase):
    def test_defaults_and_legacy_token_fallback(self):
        o = {'dm_bots': [{'name': 'a', 'token': 't1'}, {'name': 'b', 'label': 'Bee', 'key': 'kb'}, {'token': 'x'}], 'token_b': 'legacy'}
        r = core.dm_bots(o)
        self.assertEqual(r['a'], {'token': 't1', 'label': 'a', 'key': 'a'})
        self.assertEqual(r['b'], {'token': 'legacy', 'label': 'Bee', 'key': 'kb'})
        self.assertEqual(len(r), 2)
        self.assertEqual(core.dm_bots({}), {})


if __name__ == '__main__':
    unittest.main()
