"""Broker-first lookup of the shared Discord token with compare-first fallback. No live broker is used."""
import inspect
import json
import os
import sys
import tempfile
import unittest

APP = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app')
sys.path.insert(0, APP)
import brokerlookup as BL
import main
import pluginhost

OPTS = {'broker_url': 'http://b:8790', 'broker_key': 'MODKEY', 'discord_token': 'OWNTOKEN'}


class Fake:
    def __init__(self, token=None, boom=False):
        self.token, self.boom, self.asked = token, boom, []

    def get_secret(self, name):
        self.asked.append(name)
        if self.boom:
            raise RuntimeError('BROKERVALUE')
        return self.token


def run(client, **extra):
    opts, lines = dict(OPTS, **extra), []
    link = BL.Lookup(opts, lines.append, client=client)
    return opts, link.refresh(), lines, link


class Plugin:
    """Logs and raises with the token it was given, to prove both are scrubbed."""
    NAME, SCHEDULE, DEFAULTS = 'leaky', {'kind': 'event'}, {}

    def __init__(self, before=None):
        self.before, self.seen = before, None

    def run(self, ctx):
        if self.before:
            self.before()
        self.seen = ctx.option('discord_token')
        ctx.log('token is ' + self.seen)
        raise RuntimeError('bad ' + self.seen)


class TestBrokerLookup(unittest.TestCase):
    def test_match_uses_broker(self):
        fake = Fake('OWNTOKEN')
        opts, source, _lines, _ = run(fake)
        self.assertEqual((source, opts['discord_token']), ('broker', 'OWNTOKEN'))
        self.assertEqual(fake.asked, ['discord_bot_token'])

    def test_empty_option_uses_broker(self):
        opts, source, _lines, _ = run(Fake('NEWTOKEN'), discord_token='')
        self.assertEqual((source, opts['discord_token']), ('broker', 'NEWTOKEN'))

    def test_differs_keeps_option(self):
        opts, source, lines, _ = run(Fake('NEWTOKEN'))
        self.assertEqual((source, opts['discord_token']), ('differs', 'OWNTOKEN'))
        self.assertEqual(lines, ['discord token: differs'])

    def test_broker_unset(self):
        for missing in ('broker_url', 'broker_key'):
            fake = Fake('NEWTOKEN')
            opts, source, _lines, link = run(fake, **{missing: ''})
            self.assertEqual((source, opts['discord_token']), ('option', 'OWNTOKEN'))
            self.assertIsNone(link.start())
            self.assertEqual(fake.asked, [])

    def test_broker_off_no_answer_or_raising(self):
        for fake in (Fake(None), Fake(boom=True)):
            opts, source, _lines, _ = run(fake)
            self.assertEqual((source, opts['discord_token']), ('option', 'OWNTOKEN'))

    def test_fallback_restores_option(self):
        fake = Fake('NEWTOKEN')
        opts, _source, _lines, link = run(fake, discord_token='')
        fake.token = None
        link.refresh()
        self.assertEqual(opts['discord_token'], '')

    def test_no_values_in_logs_and_logged_once(self):
        for fake in (Fake('OWNTOKEN'), Fake('BROKERVALUE'), Fake(boom=True)):
            _opts, _source, lines, link = run(fake)
            link.refresh()
            self.assertEqual(len(lines), 1)
            self.assertRegex(lines[0], r'^discord token: (broker|option|differs)$')

    def test_real_client_with_nothing_listening(self):
        opts = dict(OPTS, broker_url='http://127.0.0.1:9')
        self.assertEqual(BL.Lookup(opts, lambda line: None).refresh(), 'option')
        self.assertEqual(opts['discord_token'], 'OWNTOKEN')

    def test_broker_value_scrubbed_from_plugin_logs_and_errors(self):
        # 'late': the broker only answers while the plugin is already running
        for late in (False, True):
            fake, lines = Fake(None if late else 'BROKERVALUE'), []
            opts = dict(OPTS, discord_token='', plugins=[{'name': 'leaky', 'live': False}])
            link = BL.Lookup(opts, lines.append, client=fake)
            link.refresh()

            def answer():
                fake.token = 'BROKERVALUE'
                link.refresh()
            plugin = Plugin(answer if late else None)
            with tempfile.TemporaryDirectory() as data:
                host = pluginhost.Host(opts, data=data, log=lines.append, plugins={'leaky': plugin}, token='HATOKEN')
                link.secrets = host.secrets
                self.assertFalse(host.run('leaky'))
                self.assertEqual(plugin.seen, 'BROKERVALUE')
                self.assertIn('[leaky] token is ***', lines)
                self.assertNotIn('BROKERVALUE', json.dumps([lines, host.status()]))

    def test_load_options_keeps_broker_options(self):
        with tempfile.NamedTemporaryFile('w', suffix='.json') as f:
            json.dump(OPTS, f)
            f.flush()
            opts = main.load_options(f.name)
        self.assertEqual((opts['broker_url'], opts['broker_key']), ('http://b:8790', 'MODKEY'))

    def test_main_looks_up_before_the_plugins_start(self):
        src = inspect.getsource(main.main)
        self.assertLess(src.index('link.refresh()'), src.index('pluginhost.Host('))

    def test_manifest_declares_the_secret(self):
        with open(os.path.join(APP, 'manifest.json')) as f:
            m = json.load(f)
        self.assertEqual(m['name'], BL.MODULE)
        self.assertIn(BL.SECRET_NAME, m['declares_secrets'])


if __name__ == '__main__':
    unittest.main()
