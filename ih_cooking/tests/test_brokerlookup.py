"""Broker-first lookup of the shared Discord token with compare-first fallback, and the manifest push. No live broker is used."""
import inspect
import json
import os
import sys
import tempfile
import unittest

APP = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app')
sys.path.insert(0, APP)
import brokerlookup as BL
import cooking
import main

OPTS = {'broker_url': 'http://b:8790', 'broker_key': 'MODKEY'}
OWN = 'OWNTOKEN'


class Fake:
    def __init__(self, token=None, boom=False):
        self.token, self.boom, self.asked = token, boom, []

    def get_secret(self, name):
        self.asked.append(name)
        if self.boom:
            raise RuntimeError('BROKERVALUE')
        return self.token


def run(client, own=OWN, **extra):
    got, lines = [], []
    link = BL.Lookup(dict(OPTS, **extra), own, got.append, lines.append, client=client)
    return got, link.refresh(), lines, link


class Reply:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def manifest():
    with open(os.path.join(APP, 'manifest.json')) as f:
        return json.load(f)


class TestBrokerLookup(unittest.TestCase):
    def store(self, token=OWN):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        opts = cooking.load_options('/nonexistent/options.json')
        opts['cook']['discord_token'] = token
        self.lines = []
        return cooking.Store(tmp.name, tmp.name, opts, log=self.lines.append)

    def test_match_uses_broker(self):
        fake = Fake(OWN)
        got, source, _lines, _ = run(fake)
        self.assertEqual((source, got), ('broker', [OWN]))
        self.assertEqual(fake.asked, ['discord_bot_token'])

    def test_empty_option_uses_broker(self):
        got, source, _lines, _ = run(Fake('NEWTOKEN'), own='')
        self.assertEqual((source, got), ('broker', ['NEWTOKEN']))

    def test_differs_keeps_option(self):
        got, source, lines, _ = run(Fake('NEWTOKEN'))
        self.assertEqual((source, got), ('differs', [OWN]))
        self.assertEqual(lines, ['discord token: differs'])

    def test_broker_unset(self):
        for missing in ('broker_url', 'broker_key'):
            fake = Fake('NEWTOKEN')
            got, source, _lines, link = run(fake, **{missing: ''})
            self.assertEqual((source, got), ('option', [OWN]))
            self.assertIsNone(link.start())
            self.assertEqual(fake.asked, [])

    def test_broker_off_no_answer_or_raising(self):
        for fake in (Fake(None), Fake(boom=True)):
            got, source, _lines, _ = run(fake)
            self.assertEqual((source, got), ('option', [OWN]))

    def test_real_client_with_nothing_listening(self):
        got = []
        link = BL.Lookup(dict(OPTS, broker_url='http://127.0.0.1:9'), OWN, got.append, lambda line: None)
        self.assertEqual((link.refresh(), got), ('option', [OWN]))

    def test_no_values_in_logs_and_logged_once(self):
        for fake in (Fake(OWN), Fake('BROKERVALUE'), Fake(boom=True)):
            _got, _source, lines, link = run(fake)
            link.refresh()
            self.assertEqual(len(lines), 1)
            self.assertRegex(lines[0], r'^discord token: (broker|option|differs)$')

    def test_broker_token_reaches_engine_and_is_scrubbed(self):
        st = self.store('')
        en = st.make_engine()
        self.assertIsNone(en.discord)
        fake = Fake('BROKERVALUE')
        link = BL.Lookup(OPTS, '', st.set_discord_token, self.lines.append, client=fake)
        link.refresh()
        self.assertEqual((en.discord.token, st.opts['cook']['discord_token']), ('BROKERVALUE', 'BROKERVALUE'))
        self.assertIn('BROKERVALUE', en.secrets)

        def boom():
            raise RuntimeError('refused BROKERVALUE')
        en._safe(boom)
        self.assertNotIn('BROKERVALUE', '\n'.join(self.lines))
        fake.token = None   # fallback restores the empty option
        link.refresh()
        self.assertIsNone(en.discord)
        self.assertEqual(st.opts['cook']['discord_token'], '')

    def test_engine_built_after_lookup_uses_broker_token(self):
        st = self.store('')
        BL.Lookup(OPTS, '', st.set_discord_token, self.lines.append, client=Fake('BROKERVALUE')).refresh()
        self.assertEqual(st.make_engine().discord.token, 'BROKERVALUE')

    def test_load_options_keeps_broker_options(self):
        with tempfile.NamedTemporaryFile('w', suffix='.json') as f:
            json.dump(OPTS, f)
            f.flush()
            opts = cooking.load_options(f.name)
        self.assertEqual((opts['broker_url'], opts['broker_key']), ('http://b:8790', 'MODKEY'))
        self.assertIn('MODKEY', cooking.secrets_of(opts))

    def test_main_pushes_then_looks_up_before_engine_and_status_line(self):
        src = inspect.getsource(main.main)
        order = [src.index(x) for x in ('push(opts', 'link.refresh()', 'st.make_engine()', "'token set'")]
        self.assertEqual(order, sorted(order))

    def test_manifest_declares_the_secret(self):
        m = manifest()
        self.assertEqual((m['name'], m['version']), (BL.MODULE, cooking.VERSION))
        self.assertIn(BL.SECRET_NAME, m['declares_secrets'])

    def test_push_sends_manifest_and_status(self):
        sent = []

        def opener(req, timeout):
            sent.append(req)
            return Reply()
        opts = {'ingest_url': 'http://o:8790/', 'ingest_token': 'INGESTKEY'}
        self.assertTrue(main.push(opts, manifest(), now=1, opener=opener))
        body = json.loads(sent[0].data)
        self.assertEqual(sent[0].full_url, 'http://o:8790/ingest')
        self.assertEqual((body['source'], body['manifests'][0]['name'], body['status'][0]['name']), ('ih_cooking',) * 3)
        self.assertNotIn('INGESTKEY', sent[0].data.decode())

    def test_push_off_without_token_and_failure_is_quiet_about_secrets(self):
        self.assertFalse(main.push({'ingest_url': 'http://o:8790', 'ingest_token': ''}, manifest()))
        lines = []

        def opener(req, timeout):
            raise OSError('refused INGESTKEY')
        self.assertFalse(main.push({'ingest_url': 'http://o:8790', 'ingest_token': 'INGESTKEY'}, manifest(), opener=opener, log=lines.append))
        self.assertNotIn('INGESTKEY', '\n'.join(lines))


if __name__ == '__main__':
    unittest.main()
