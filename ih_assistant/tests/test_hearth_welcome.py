"""Hearth's dynamic Picard welcome (7 Dec 2026): facts, prompt, the model call, fallbacks, the delay. Fake HA, fake model, fake clock."""
import copy
import datetime
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_hearth as TH   # noqa: E402  (fixtures)
import hearth as hm   # noqa: E402
import welcome as W   # noqa: E402

EXTRA = {'ai_enabled': True, 'weather_entity': 'weather.home', 'fire_entities': ['input_boolean.snug_fire=the snug'], 'others_home': ['switch.andrew_home=Andrew'],
         'calendar_entity': 'calendar.claire', 'calendar_hours': 12}


def build(now=TH.T(17), ai=None, extra=EXTRA, lines=None):
    clk = TH.Clock(now)
    ha = TH.FakeHA(clk)
    ha.set('switch.p_home', 'on', ago_s=60)
    ha.set('binary_sensor.front', 'off')
    ha.set('weather.home', 'cloudy', temperature=3.4)
    ha.set('input_boolean.snug_fire', 'on')
    ha.set('switch.andrew_home', 'on')
    ha.cal['calendar.claire'] = [{'summary': 'Dentist', 'start': {'dateTime': (now + datetime.timedelta(hours=2)).isoformat()}}]
    opt = copy.deepcopy(TH.HEARTH)
    opt['picard'].update(extra)
    if lines is not None:
        opt['picard']['lines'] = lines
    spk = TH.FakeSpeaker()
    h = hm.Hearth(ha, hm.parse_options(opt), spk, clk.now, clk.sleep, lambda *a: None, lambda: True, ai=ai)
    return h, ha, spk, clk


class Facts(unittest.TestCase):
    def test_facts_cover_weather_fire_company_and_calendar(self):
        h, *_ = build()
        f = ' '.join(W.gather_facts(h, 'Pat'))
        for want in ('evening', 'cloudy, 3 degrees', 'fire is lit in the snug', 'Andrew is already at home', 'Pat has this coming up: Dentist'):
            self.assertIn(want, f)

    def test_unlit_fire_and_missing_entities_are_just_left_out(self):
        h, ha, *_ = build()
        ha.set('input_boolean.snug_fire', 'off'); ha.set('switch.andrew_home', 'off'); ha.cal['calendar.claire'] = []
        f = ' '.join(W.gather_facts(h, 'Pat'))
        self.assertNotIn('fire', f); self.assertNotIn('Dentist', f); self.assertIn('Nobody else is home', f)
        del ha.s['weather.home']
        self.assertTrue(W.gather_facts(h, 'Pat'))   # no crash

    def test_calendar_is_opt_in(self):
        h, *_ = build(extra=dict(EXTRA, calendar_entity=''))
        self.assertNotIn('Dentist', ' '.join(W.gather_facts(h, 'Pat')))


class Text(unittest.TestCase):
    def test_model_line_is_used_when_clean(self):
        seen = []
        h, ha, spk, _ = build(ai=lambda prompt, model: seen.append(prompt) or 'Welcome home, Pat. The fire in the snug burns bright, and Andrew keeps the watch.')
        r = h.picard()
        self.assertEqual((r['spoke'], r['source']), (True, 'ai'))
        self.assertIn('fire in the snug', spk.calls[0]['text'])
        self.assertIn('Captain Jean-Luc Picard', seen[0]); self.assertIn('fire is lit in the snug', seen[0]); self.assertIn('ONLY when it makes sense in context', seen[0])

    def test_unusable_model_answers_fall_back_to_the_lines(self):
        for bad in ('', 'Make it so, Pat.', 'Engage.', 'Make it so. The fire is lit.', 'x' * 400, 'See https://example.com', 'Welcome *home*', None):
            h, ha, spk, _ = build(ai=lambda p, m, b=bad: b, lines=['Hello {name}.'])
            r = h.picard()
            self.assertEqual((r['source'], spk.calls[0]['text']), ('lines', 'Hello Pat.'), bad)

    def test_order_phrase_allowed_only_after_something_it_answers(self):
        self.assertEqual(W.clean_line('The fire is lit and the kettle is on, {n}. Make it so.'.format(n='Pat'), 260), 'The fire is lit and the kettle is on, Pat. Make it so.')
        self.assertEqual(W.clean_line('Make it so. The fire is lit.', 260), '')

    def test_ai_off_or_missing_uses_the_lines(self):
        h, ha, spk, _ = build(ai=lambda p, m: 'Never used.', extra=dict(EXTRA, ai_enabled=False), lines=['Hello {name}.'])
        self.assertEqual(h.picard()['source'], 'lines')
        h, ha, spk, _ = build(ai=None, lines=['Hello {name}.'])
        self.assertEqual(h.picard()['source'], 'lines')

    def test_default_lines_never_say_the_reserved_phrases(self):
        for line in W.DEFAULT_LINES:
            self.assertNotRegex(line.lower(), r'make it so|engage')

    def test_model_name_is_passed_and_sanitised(self):
        got = []
        h, *_ = build(ai=lambda p, m: got.append(m) or 'Welcome home, Pat. All is well.', extra=dict(EXTRA, ai_model='claude-haiku-5-5; rm -rf'))
        h.picard()
        self.assertEqual(got, ['claude-haiku-5-5rm-rf'])

    def test_client_posts_to_the_layer_and_never_raises(self):
        class Resp:
            def __init__(self, b): self.b = b
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self, n=0): return self.b
        calls = []
        def opener(req, timeout=0):
            calls.append((req.full_url, req.get_header('Authorization'), json.loads(req.data)))
            return Resp(json.dumps({'ok': True, 'answer': 'Hello there.'}).encode())
        ask = W.make_ai_client('http://ai:8801/', 'tok', opener)
        self.assertEqual(ask('p', 'm'), 'Hello there.')
        self.assertEqual((calls[0][0], calls[0][1], calls[0][2]['capability'], calls[0][2]['model']), ('http://ai:8801/request', 'Bearer tok', 'general_qa', 'm'))
        self.assertEqual(W.make_ai_client('', 'tok')('p'), ''); self.assertEqual(W.make_ai_client('http://x', '')('p'), '')
        def boom(req, timeout=0): raise OSError('down')
        self.assertEqual(W.make_ai_client('http://x', 't', boom)('p'), '')
        self.assertEqual(W.make_ai_client('http://x', 't', lambda r, timeout=0: Resp(b'{"ok": false}'))('p'), '')


class Delay(unittest.TestCase):
    def test_welcome_waits_then_speaks(self):
        h, ha, spk, clk = build(ai=None, lines=['Hello {name}.'])
        t0 = clk.t
        r = h.picard_after_delay()
        self.assertTrue(r['spoke'])
        self.assertEqual((clk.t - t0).total_seconds(), 30)   # default delay_s

    def test_zero_delay_does_not_sleep(self):
        h, ha, spk, clk = build(ai=None, extra=dict(EXTRA, delay_s=0), lines=['Hello {name}.'])
        t0 = clk.t
        h.picard_after_delay()
        self.assertEqual(clk.t, t0)

    def test_person_gone_during_the_delay_means_no_welcome(self):
        h, ha, spk, clk = build(ai=None, lines=['Hello {name}.'])
        clk.on_sleep = lambda n: ha.set('switch.p_home', 'off', ago_s=1)
        self.assertFalse(h.picard_after_delay()['spoke'])
        self.assertEqual(spk.calls, [])

    def test_door_event_starts_the_delayed_welcome(self):
        h, ha, spk, clk = build(ai=None, lines=['Hello {name}.'])
        started = []
        h._spawn = lambda fn, *a: started.append(fn.__name__)
        h.on_state_change({'entity_id': 'binary_sensor.front', 'old_state': {'state': 'off'}, 'new_state': {'state': 'on'}})
        self.assertEqual(started, ['picard_after_delay'])


class Options(unittest.TestCase):
    def test_defaults_and_limits(self):
        c = hm.parse_options(TH.HEARTH)['picard']
        self.assertEqual((c['delay_s'], c['ai_enabled'], c['ai_max_chars'], c['calendar_entity']), (30, False, 260, ''))
        c = hm.parse_options(dict(TH.HEARTH, picard=dict(TH.HEARTH['picard'], delay_s=9999, ai_max_chars=5, fire_entities=['bad', 'input_boolean.f=the snug'])))['picard']
        self.assertEqual((c['delay_s'], c['ai_max_chars'], c['fire_entities']), (300, 60, [('input_boolean.f', 'the snug')]))


if __name__ == '__main__':
    unittest.main()
