"""Broker-first lookup of the shared Discord token with compare-first fallback. No live broker is used."""
import json
import os
import sys
import unittest

APP = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app')
sys.path.insert(0, APP)
import brokerlookup as BL
import speaker as sp

OPTS = {'broker_url': 'http://b:8790', 'broker_key': 'MODKEY', 'api_token': 'APITOKEN',
        'discord_token': 'OWNTOKEN', 'discord_tokens': ['alex=PERSONATOKEN']}


class Fake:
    def __init__(self, token=None, boom=False):
        self.token, self.boom, self.asked = token, boom, []

    def get_secret(self, name):
        self.asked.append(name)
        if self.boom:
            raise RuntimeError('BROKERVALUE')
        return self.token


def run(opts, client):
    cfg, lines = sp.parse_options(opts), []
    link = BL.Lookup(opts, cfg, lines.append, client=client)
    return cfg, link.refresh(), lines, link


class TestBrokerLookup(unittest.TestCase):
    def check(self, cfg, src, source, token):
        self.assertEqual((src, cfg['discord_token']), (source, token))
        self.assertEqual(cfg['api_token'], 'APITOKEN')
        self.assertEqual(cfg['discord_tokens'], {'alex': 'PERSONATOKEN'})

    def test_match_uses_broker(self):
        fake = Fake('OWNTOKEN')
        cfg, src, _lines, _ = run(OPTS, fake)
        self.check(cfg, src, 'broker', 'OWNTOKEN')
        self.assertEqual(fake.asked, ['discord_bot_token'])

    def test_empty_option_uses_broker(self):
        cfg, src, _lines, _ = run(dict(OPTS, discord_token=''), Fake('NEWTOKEN'))
        self.check(cfg, src, 'broker', 'NEWTOKEN')

    def test_differs_keeps_option(self):
        cfg, src, lines, _ = run(OPTS, Fake('NEWTOKEN'))
        self.check(cfg, src, 'differs', 'OWNTOKEN')
        self.assertEqual(lines, ['discord token: differs'])

    def test_broker_unset(self):
        for missing in ('broker_url', 'broker_key'):
            fake = Fake('NEWTOKEN')
            cfg, src, _lines, link = run(dict(OPTS, **{missing: ''}), fake)
            self.check(cfg, src, 'option', 'OWNTOKEN')
            self.assertIsNone(link.start())
            self.assertEqual(fake.asked, [])

    def test_broker_off_no_answer_or_raising(self):
        for fake in (Fake(None), Fake(boom=True)):
            cfg, src, _lines, _ = run(OPTS, fake)
            self.check(cfg, src, 'option', 'OWNTOKEN')

    def test_fallback_restores_option(self):
        fake = Fake('NEWTOKEN')
        cfg, _src, _lines, link = run(dict(OPTS, discord_token=''), fake)
        fake.token = None
        link.refresh()
        self.assertEqual(cfg['discord_token'], '')

    def test_no_values_in_logs_and_logged_once(self):
        for fake in (Fake('OWNTOKEN'), Fake('BROKERVALUE'), Fake(boom=True)):
            _cfg, _src, lines, link = run(OPTS, fake)
            link.refresh()
            self.assertEqual(len(lines), 1)
            self.assertRegex(lines[0], r'^discord token: (broker|option|differs)$')

    def test_real_client_with_nothing_listening(self):
        opts = dict(OPTS, broker_url='http://127.0.0.1:9')
        cfg = sp.parse_options(opts)
        self.assertEqual(BL.Lookup(opts, cfg, lambda line: None).refresh(), 'option')
        self.assertEqual(cfg['discord_token'], 'OWNTOKEN')

    def test_speaker_sends_with_the_looked_up_token(self):
        spk = sp.Speaker(None, dict(OPTS, discord_token=''))
        BL.Lookup(OPTS, spk.cfg, lambda line: None, client=Fake('NEWTOKEN')).refresh()
        self.assertEqual(spk._token_for('alex'), 'PERSONATOKEN')
        self.assertEqual(spk._token_for('other'), 'NEWTOKEN')

    def test_manifest_declares_the_secret(self):
        with open(os.path.join(APP, 'manifest.json')) as f:
            m = json.load(f)
        self.assertEqual(m['name'], BL.MODULE)
        self.assertIn(BL.SECRET_NAME, m['declares_secrets'])


if __name__ == '__main__':
    unittest.main()
