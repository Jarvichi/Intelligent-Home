import http.client, json, os, sys, tempfile, threading, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import engine as E
import main as MAIN
import ui_server
from ihlib import db as ihdb

NOW = 1_800_000_000.0
W = 600


def setUpModule():
    global ORIGINAL_PEOPLE, ORIGINAL_ROOMS
    ORIGINAL_PEOPLE, ORIGINAL_ROOMS = E.PEOPLE, E.ROOMS
    E.PEOPLE = ('person_a', 'person_b', 'person_c')
    E.ROOMS = {'kitchen':'binary_sensor.kitchen_motion', 'hall':'binary_sensor.hall_motion', 'utility_room':'binary_sensor.utility_motion'}


def tearDownModule():
    E.PEOPLE, E.ROOMS = ORIGINAL_PEOPLE, ORIGINAL_ROOMS


def iso(t):
    from datetime import datetime, timezone
    return datetime.fromtimestamp(t, timezone.utc).isoformat()


class FakeHA:
    def __init__(self, states, hist=None):
        self.states, self.hist, self.calls = states, hist or {}, []

    def get(self, path):
        self.calls.append(('GET', path))
        return [dict(entity_id=k, **v) for k, v in self.states.items()]

    def history(self, ent, a, b=None):
        return self.hist.get(ent, [])

    def post(self, *a, **k):
        raise AssertionError('no write allowed')

    def call_service(self, *a, **k):
        raise AssertionError('no service call allowed')


def st(state, **kw):
    return dict(state=state, attributes=kw.pop('attributes', {}), last_changed=iso(kw.pop('lc', NOW - 86400)))


def states(home=('person_a',), motion=None, extra=None):
    s = {'switch.%s_home' % p: st('on' if p in home else 'off') for p in E.PEOPLE}
    for room, ent in E.ROOMS.items():
        s[ent] = st('on' if room == motion else 'off')
    s.update(extra or {})
    return s


class Decide(unittest.TestCase):
    def d(self, person, homes, motion, wifi=None, avail=False):
        return E.decide(person, homes, motion, wifi or {}, W, avail)

    def test_away_is_certain_no_room(self):
        r = self.d('person_c', {'person_a': True, 'person_c': False}, {'kitchen': 5})
        self.assertEqual((r['home'], r['room'], r['confidence']), (False, None, 'likely'))
        self.assertEqual(r['text'], 'Person_c: home switch says away.')

    def test_unknown_switch(self):
        r = self.d('person_c', {'person_c': None}, {'kitchen': 5})
        self.assertEqual((r['home'], r['room'], r['confidence']), (None, None, 'none'))

    def test_only_one_home_motion_is_them(self):
        r = self.d('person_a', {'person_a': True, 'person_b': False, 'person_c': False}, {'kitchen': 180, 'hall': 400})
        self.assertEqual((r['room'], r['confidence'], r['age_s']), ('kitchen', 'likely', 180))
        self.assertIn('probably in the kitchen', r['text'])
        self.assertEqual([e['kind'] for e in r['evidence']], ['home_switch', 'motion'])

    def test_several_home_motion_does_not_name(self):
        homes = {'person_a': True, 'person_b': True, 'person_c': False}
        r = self.d('person_a', homes, {'kitchen': 60})
        self.assertEqual((r['room'], r['confidence']), (None, 'none'))
        self.assertIn('room unknown', r['text'])
        self.assertNotIn('kitchen', r['text'])

    def test_wifi_names_person_and_motion_agrees(self):
        homes = {'person_a': True, 'person_b': True, 'person_c': False}
        r = self.d('person_a', homes, {'kitchen': 60}, {'person_a': 'kitchen'}, True)
        self.assertEqual((r['room'], r['confidence']), ('kitchen', 'likely'))
        r = self.d('person_b', homes, {'kitchen': 60}, {'person_a': 'kitchen'}, True)   # person_b has no wifi: still weak
        self.assertEqual((r['room'], r['confidence']), (None, 'none'))

    def test_wifi_without_motion_is_likely(self):
        r = self.d('person_a', {'person_a': True, 'person_b': True}, {}, {'person_a': 'hall'}, True)
        self.assertEqual((r['room'], r['confidence']), ('hall', 'weak'))

    def test_unknown_household_member_prevents_sole_resident_inference(self):
        r = self.d('person_a', {'person_a': True, 'person_b': None, 'person_c': False}, {'kitchen': 5})
        self.assertIsNone(r['room'])
        self.assertIn('room unknown', r['text'])

    def test_old_motion_ignored_never_invent_room(self):
        r = self.d('person_a', {'person_a': True}, {'kitchen': W + 1})
        self.assertEqual((r['room'], r['confidence'], r['age_s']), (None, 'none', None))
        self.assertIn('room unknown', r['text'])
        self.assertIn('motion only', r['text'])


class Run(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db = ihdb.open(os.path.join(self.tmp, 'ih.db'), E.MIGRATIONS)
        self.t = NOW

    def eng(self, s, hist=None, opts=None):
        o = {'window_min': 10}
        o.update(opts or {})
        self.ha = FakeHA(s, hist)
        return E.Engine(self.db, self.ha, o, clock=lambda: self.t)

    def test_explicit_people_and_room_configuration(self):
        s = {'binary_sensor.resident_home': st('on'), 'binary_sensor.study_motion': st('on')}
        e = self.eng(s, opts={'people': ['resident=binary_sensor.resident_home'],
                              'room_motion_entities': ['study=binary_sensor.study_motion']})
        result = e.run_once()
        self.assertEqual(set(result['people']), {'resident'})
        self.assertEqual(result['people']['resident']['room'], 'study')
        self.assertEqual(result['people']['resident']['evidence'][0]['entity'], 'binary_sensor.resident_home')

    def test_tv_on_is_a_room_signal_and_standby_is_not(self):
        opts = {'people': ['resident=binary_sensor.resident_home'], 'room_tv_entities': ['lounge=media_player.lounge_tv']}
        s = {'binary_sensor.resident_home': st('on'), 'media_player.lounge_tv': st('playing')}
        result = self.eng(s, opts=opts).run_once()
        self.assertEqual(result['people']['resident']['room'], 'lounge')
        self.assertIn('media_player.lounge_tv', [e.get('entity') for e in result['people']['resident']['evidence']])
        self.t = NOW + 3600
        s['media_player.lounge_tv'] = st('off')
        result = self.eng(s, opts=opts).run_once()
        self.assertIsNone(result['people']['resident']['room'])
        s['media_player.lounge_tv'] = st('unavailable')
        result = self.eng(s, opts=opts).run_once()
        self.assertIsNone(result['people']['resident']['room'])

    def test_identity_rule_follows_person_along_room_links(self):
        opts = {'people': ['resident=binary_sensor.resident_home', 'other=binary_sensor.other_home'],
                'room_motion_entities': ['landing=binary_sensor.landing_motion', 'hall=binary_sensor.hall_motion', 'study=binary_sensor.study_motion'],
                'room_links': ['landing=hall', 'hall=study'], 'room_person_rules': ['landing=resident']}
        s = {'binary_sensor.resident_home': st('on'), 'binary_sensor.other_home': st('on'),
             'binary_sensor.landing_motion': st('on'), 'binary_sensor.hall_motion': st('off'), 'binary_sensor.study_motion': st('off')}
        e = self.eng(s, opts=opts)
        r = e.run_once()
        self.assertEqual(r['people']['resident']['room'], 'landing')
        self.assertEqual(r['people']['resident']['confidence'], 'weak')
        self.assertEqual((r['people']['other']['room'], r['people']['other']['confidence']), ('landing', 'weak'))   # a room beats unknown, as a weak best guess
        self.assertEqual(r['people']['other']['evidence'][-1]['kind'], 'best_guess')
        self.t = NOW + 20
        s['binary_sensor.landing_motion'] = st('off'); s['binary_sensor.hall_motion'] = st('on')
        r = e.run_once()
        self.assertEqual(r['people']['resident']['room'], 'hall')
        self.assertIn('followed', r['people']['resident']['text'])
        self.assertNotIn('followed', r['people']['other']['text'])   # only the anonymous weak best guess
        self.t = NOW + 4000  # trail gone cold: stay-put keeps him where he was last placed (no exit sensor fired since)
        s['binary_sensor.hall_motion'] = st('off')
        r = e.run_once()
        self.assertEqual(r['people']['resident']['room'], 'hall')
        self.assertIn('no exit sensor', r['people']['resident']['text'])

    def test_path_from_a_known_person_beats_identity_rule(self):
        opts = {'people': ['resident=binary_sensor.resident_home', 'other=binary_sensor.other_home'],
                'person_room_entities': ['resident=sensor.guess_resident'],
                'room_motion_entities': ['lounge=binary_sensor.lounge_motion', 'hall=binary_sensor.hall_motion', 'landing=binary_sensor.landing_motion'],
                'room_links': ['lounge=hall', 'hall=landing'], 'room_person_rules': ['landing=other']}
        s = {'binary_sensor.resident_home': st('on'), 'binary_sensor.other_home': st('on'),
             'sensor.guess_resident': dict(state='lounge', attributes={}, last_changed=iso(NOW - 5), last_updated=iso(NOW - 5)),
             'binary_sensor.lounge_motion': st('off'), 'binary_sensor.hall_motion': st('on'), 'binary_sensor.landing_motion': st('off')}
        e = self.eng(s, opts=opts)
        e.run_once()
        self.t = NOW + 20
        s['binary_sensor.hall_motion'] = st('off'); s['binary_sensor.landing_motion'] = st('on')
        r = e.run_once()
        self.assertNotIn('followed', r['people']['other']['text'])   # the path is the resident's; the other only gets the anonymous weak guess
        self.assertEqual(r['people']['other']['confidence'], 'weak')
        self.assertEqual(r['people']['resident']['room'], 'landing')
        self.assertIn('followed', r['people']['resident']['text'])

    def test_room_odds_sum_to_one_and_moving_is_reported(self):
        opts = {'people': ['resident=binary_sensor.resident_home', 'other=binary_sensor.other_home'],
                'person_room_entities': ['resident=sensor.guess_resident'],
                'room_motion_entities': ['lounge=binary_sensor.lounge_motion', 'hall=binary_sensor.hall_motion'],
                'room_links': ['lounge=hall']}
        s = {'binary_sensor.resident_home': st('on'), 'binary_sensor.other_home': st('on'),
             'sensor.guess_resident': dict(state='lounge', attributes={}, last_changed=iso(NOW - 5), last_updated=iso(NOW - 5)),
             'binary_sensor.lounge_motion': st('off'), 'binary_sensor.hall_motion': st('on')}
        e = self.eng(s, opts=opts)
        r = e.run_once()
        odds = r['people']['resident']['rooms']
        self.assertAlmostEqual(sum(x['p'] for x in odds), 1.0, places=2)
        self.assertEqual(odds[-1]['room'], 'unknown')
        self.assertEqual(r['people']['resident']['moving']['to'], 'hall')
        self.assertEqual(r['people']['resident']['moving']['from'], 'lounge')
        away = self.eng(dict(s, **{'binary_sensor.other_home': st('off')}), opts=opts).run_once()
        self.assertEqual(away['people']['other']['rooms'], [])
        self.assertIsNone(away['people']['other']['moving'])

    def test_reasserted_report_does_not_hide_the_walk_after_it(self):
        opts = {'people': ['resident=binary_sensor.resident_home', 'other=binary_sensor.other_home'],
                'person_room_entities': ['resident=sensor.guess_resident'],
                'room_motion_entities': ['landing=binary_sensor.landing_motion', 'hall=binary_sensor.hall_motion', 'kitchen=binary_sensor.kitchen_motion'],
                'room_links': ['landing=hall', 'hall=kitchen']}
        def guess():  # the value was set at NOW but is re-asserted (last_updated moves) every run
            return dict(state='landing', attributes={}, last_changed=iso(NOW), last_updated=iso(self.t))
        s = {'binary_sensor.resident_home': st('on'), 'binary_sensor.other_home': st('on'), 'sensor.guess_resident': guess(),
             'binary_sensor.landing_motion': st('on'), 'binary_sensor.hall_motion': st('off'), 'binary_sensor.kitchen_motion': st('off')}
        self.t = NOW
        e = self.eng(s, opts=opts); e.run_once()
        self.t = NOW + 15; s.update({'sensor.guess_resident': guess(), 'binary_sensor.landing_motion': st('off'), 'binary_sensor.hall_motion': st('on')}); e.run_once()
        self.t = NOW + 28; s.update({'sensor.guess_resident': guess(), 'binary_sensor.hall_motion': st('off'), 'binary_sensor.kitchen_motion': st('on')}); e.run_once()
        self.t = NOW + 70; s.update({'sensor.guess_resident': guess(), 'binary_sensor.kitchen_motion': st('off')})
        r = e.run_once()
        self.assertEqual(r['people']['resident']['room'], 'kitchen')
        self.assertGreater(dict((x['room'], x['p']) for x in r['people']['resident']['rooms'])['kitchen'], dict((x['room'], x['p']) for x in r['people']['resident']['rooms']).get('landing', 0))

    def test_stay_put_moves_into_a_sensorless_room_and_ends_when_an_exit_fires(self):
        opts = {'people': ['resident=binary_sensor.resident_home', 'other=binary_sensor.other_home'],
                'person_room_entities': ['resident=sensor.guess_resident'],
                'room_motion_entities': ['utility=binary_sensor.utility_motion', 'kitchen=binary_sensor.kitchen_motion', 'hall=binary_sensor.hall_motion'],
                'room_links': ['utility=snug', 'snug=kitchen', 'snug=hall']}
        def guess():
            return dict(state='utility', attributes={}, last_changed=iso(self.t), last_updated=iso(self.t))
        s = {'binary_sensor.resident_home': st('on'), 'binary_sensor.other_home': st('on'), 'sensor.guess_resident': guess(),
             'binary_sensor.utility_motion': st('on'), 'binary_sensor.kitchen_motion': st('off'), 'binary_sensor.hall_motion': st('off')}
        self.t = NOW
        e = self.eng(s, opts=opts); e.run_once()
        s['binary_sensor.utility_motion'] = st('off')
        s['sensor.guess_resident'] = dict(state='unknown', attributes={}, last_changed=iso(NOW + 30), last_updated=iso(NOW + 30))
        self.t = NOW + 400
        r = e.run_once()['people']['resident']
        self.assertEqual(r['room'], 'snug')
        self.assertIn('no exit sensor', r['text'])
        self.assertEqual(r['rooms'][0]['room'], 'snug')
        self.assertGreater(r['rooms'][0]['p'], 0.7)
        self.t = NOW + 800  # the hall (an exit of the snug's neighbour chain is not the utility room's own exit) -> kitchen fires: an exit of the utility room
        s['binary_sensor.kitchen_motion'] = st('on')
        r = e.run_once()['people']['resident']
        self.assertEqual((r['room'], r['confidence']), ('kitchen', 'weak'))   # stay-put ended; the newest motion is the best guess, not 'unknown'
        self.assertEqual(r['evidence'][-1]['kind'], 'best_guess')

    def test_hint_tilts_a_sensorless_neighbour(self):
        opts = {'people': ['resident=binary_sensor.resident_home', 'other=binary_sensor.other_home'],
                'person_room_entities': ['resident=sensor.guess_resident'],
                'room_motion_entities': ['kitchen=binary_sensor.kitchen_motion'],
                'room_links': ['kitchen=snug', 'kitchen=dining_room'], 'room_hint_entities': ['snug=input_boolean.snug_fire']}
        def guess(v):
            return dict(state=v, attributes={}, last_changed=iso(NOW), last_updated=iso(NOW))
        s = {'binary_sensor.resident_home': st('on'), 'binary_sensor.other_home': st('on'), 'sensor.guess_resident': guess('kitchen'),
             'binary_sensor.kitchen_motion': st('on'), 'input_boolean.snug_fire': st('on')}
        self.t = NOW
        e = self.eng(s, opts=opts); e.run_once()
        s['binary_sensor.kitchen_motion'] = st('off'); s['sensor.guess_resident'] = guess('unknown')
        self.t = NOW + 400
        r = e.run_once()['people']['resident']
        odds = {x['room']: x['p'] for x in r['rooms']}
        self.assertEqual(r['room'], 'snug')
        self.assertGreater(odds['snug'], 4 * odds['dining_room'] * 0.9)
        s['input_boolean.snug_fire'] = st('off')
        r = e.run_once()['people']['resident']
        odds = {x['room']: x['p'] for x in r['rooms']}
        self.assertAlmostEqual(odds['snug'], odds['dining_room'], places=2)

    def test_existing_database_recovers_household_and_motion(self):
        self.db.execute("INSERT INTO answers(at,person,home,room,confidence,text) VALUES(?,?,?,?,?,?)", (NOW-10, 'resident', 1, None, 'none', 'home'))
        self.db.execute('INSERT INTO motion(room,seen_at,entity) VALUES(?,?,?)', ('study', NOW-10, 'binary_sensor.study_motion'))
        s = {'switch.resident_home': st('on'), 'binary_sensor.study_motion': st('off')}
        e = self.eng(s)
        result = e.run_once()
        self.assertEqual(set(result['people']), {'resident'})
        self.assertEqual(result['people']['resident']['room'], 'study')

    def test_motion_now_one_home(self):
        e = self.eng(states(motion='kitchen'))
        out = e.run_once()
        a = out['people']['person_a']
        self.assertEqual((a['home'], a['room'], a['confidence']), (True, 'kitchen', 'likely'))
        self.assertFalse(out['wifi_available'])
        self.assertTrue(out['notes'])
        self.assertEqual(out['people']['person_b']['text'], 'Person_b: home switch says away.')

    def test_motion_memory_survives_then_expires(self):
        e = self.eng(states(motion='kitchen'))
        e.run_once()
        self.t = NOW + 120
        e.ha.states = states()
        self.assertEqual(e.run_once()['people']['person_a']['age_s'], 120)
        self.t = NOW + W + 5
        self.assertIsNone(e.run_once()['people']['person_a']['room'])

    def test_restart_last_changed_is_not_motion(self):
        s = states()
        s[E.ROOMS['kitchen']] = st('off', lc=NOW - 30)     # HA restart: off, changed 30 s ago, no 'on' in history
        e = self.eng(s, hist={E.ROOMS['kitchen']: [{'state': 'off', 'last_changed': iso(NOW - 30)}]})
        self.assertIsNone(e.run_once()['people']['person_a']['room'])

    def test_short_pulse_between_polls_found_in_history(self):
        s = states()
        s[E.ROOMS['hall']] = st('off', lc=NOW - 100)
        h = [{'state': 'off', 'last_changed': iso(NOW - 400)}, {'state': 'on', 'last_changed': iso(NOW - 130)}, {'state': 'off', 'last_changed': iso(NOW - 100)}]
        e = self.eng(s, hist={E.ROOMS['hall']: h})
        a = e.run_once()['people']['person_a']
        self.assertEqual((a['room'], a['age_s']), ('hall', 130))  # timed from the pulse's start, not its end

    def test_off_edge_is_never_a_sighting_later_on_edge_in_linked_room_wins(self):
        # Replay: hall on 12:58:41 (held ~4 min), landing on 12:58:49 off 12:59:08, hall off 13:03:05, asked at 13:03:40.
        opts = {'people': ['resident=binary_sensor.resident_home'],
                'room_motion_entities': ['hall=binary_sensor.h_motion', 'landing=binary_sensor.l_motion', 'office=binary_sensor.o_motion'],
                'room_links': ['hall=landing', 'landing=office']}
        t0 = NOW
        def poll(dt, hall, landing, hall_lc, landing_lc):
            self.t = t0 + dt
            s = {'binary_sensor.resident_home': st('on'), 'binary_sensor.o_motion': st('off'),
                 'binary_sensor.h_motion': st(hall, lc=t0 + hall_lc), 'binary_sensor.l_motion': st(landing, lc=t0 + landing_lc)}
            self.e.ha.states = s
            return self.e.run_once()['people']['resident']
        self.e = self.eng({}, opts=opts)
        self.t = t0 - 60
        self.e.ha.states = {'binary_sensor.resident_home': st('on'), 'binary_sensor.h_motion': st('off'), 'binary_sensor.l_motion': st('off'), 'binary_sensor.o_motion': st('off')}
        self.e.run_once()
        poll(0, 'on', 'off', 0, -3600)
        poll(5, 'on', 'off', 0, -3600)
        poll(10, 'on', 'on', 0, 8)
        poll(25, 'on', 'on', 0, 8)
        poll(30, 'on', 'off', 0, 27)
        for dt in range(60, 260, 30):
            poll(dt, 'on', 'off', 0, 27)
        poll(270, 'off', 'off', 264, 27)
        a = poll(299, 'off', 'off', 264, 27)
        self.assertIn(a['room'], ('landing', 'office'))
        self.assertNotEqual(a['room'], 'hall')

    def test_sensor_on_since_before_hold_counts_as_seen_now(self):
        e = self.eng(states(extra={E.ROOMS['hall']: st('on', lc=NOW - 3000)}))
        a = e.run_once()['people']['person_a']
        self.assertEqual((a['room'], a['age_s']), ('hall', 0))

    def test_sensor_held_on_ages_from_its_on_edge(self):
        e = self.eng(states(extra={E.ROOMS['hall']: st('on', lc=NOW - 200)}))
        a = e.run_once()['people']['person_a']
        self.assertEqual((a['room'], a['age_s']), ('hall', 200))

    def test_unavailable_sensor_is_no_signal(self):
        s = states()
        s[E.ROOMS['utility_room']] = st('unavailable', lc=NOW - 10)
        self.assertIsNone(self.eng(s).run_once()['people']['person_a']['room'])

    def test_wifi_from_tracker_attribute(self):
        s = states(home=('person_a', 'person_b'), motion='kitchen',
                   extra={'device_tracker.a_phone': st('home', lc=NOW - 30, attributes={'access_point': 'Kitchen Deco'})})
        e = self.eng(s, opts={'wifi_trackers': ['person_a=device_tracker.a_phone'], 'node_rooms': ['Kitchen Deco=kitchen']})
        out = e.run_once()
        self.assertTrue(out['wifi_available'])
        self.assertEqual(out['people']['person_a']['confidence'], 'likely')
        self.assertEqual((out['people']['person_b']['room'], out['people']['person_b']['confidence']), ('kitchen', 'weak'))   # anonymous motion: weak best guess

    def test_tracker_without_node_attribute_gives_nothing(self):
        s = states(home=('person_a', 'person_b'), extra={'device_tracker.a_phone': st('home', attributes={'source_type': 'router', 'band': '5G'})})
        e = self.eng(s, opts={'wifi_trackers': ['person_a=device_tracker.a_phone'], 'node_rooms': ['Kitchen Deco=kitchen']})
        self.assertIsNone(e.run_once()['people']['person_a']['room'])

    def test_unavailable_sensor_does_not_reuse_previous_activity(self):
        e = self.eng(states(motion='kitchen'))
        e.run_once()
        self.t += 30
        s = states(); s[E.ROOMS['kitchen']] = st('unavailable')
        e.ha.states = s
        result = e.run_once()
        self.assertIsNone(result['people']['person_a']['room'])
        self.assertEqual(result['activity'], [])
        self.assertIn('kitchen', result['unavailable_rooms'])
        self.assertEqual(len(result['timeline']), 1)  # historical evidence remains labelled

    def test_one_active_period_is_one_timeline_event(self):
        e = self.eng(states(motion='kitchen'))
        e.run_once(); self.t += 30; e.run_once()
        self.assertEqual(len(e.timeline()), 1)
        self.assertEqual(e.last['activity'][0]['room'], 'kitchen')

    def test_stale_or_unmapped_wifi_is_not_available(self):
        s = states(home=('person_a', 'person_b'), extra={'device_tracker.a_phone': st('home', attributes={'access_point': 'Kitchen Deco'})})
        e = self.eng(s, opts={'wifi_trackers': ['person_a=device_tracker.a_phone'], 'node_rooms': ['Kitchen Deco=kitchen']})
        out = e.run_once()
        self.assertFalse(out['wifi_available'])
        self.assertIsNone(out['people']['person_a']['room'])

    def test_route_preview_and_followed_answer_expire(self):
        s = states(extra={'device_tracker.a_phone': st('home', lc=NOW - 30, attributes={'access_point': 'Kitchen Deco'})})
        e = self.eng(s, opts={'wifi_trackers': ['person_a=device_tracker.a_phone'], 'node_rooms': ['Kitchen Deco=kitchen'], 'room_links': ['kitchen=hall']})
        e.run_once(); self.t += 30; e.ha.states = dict(s, **{E.ROOMS['hall']: st('on')})
        result = e.run_once()
        # Owner rule, 30 Nov: an unbroken path from a known position is assumed to be that person (weak answer).
        self.assertEqual(result['people']['person_a']['room'], 'hall')
        self.assertEqual(result['people']['person_a']['confidence'], 'weak')
        self.assertEqual(result['preview'][0]['path'], ['kitchen', 'hall'])
        self.assertIn('may be someone else', result['preview'][0]['text'])
        self.t += W + 1
        self.assertFalse(e.run_once()['preview'])

    def test_route_preview_rejects_untracked_resident_and_crossing_paths(self):
        s = states(home=('person_a', 'person_b'), extra={'device_tracker.a_phone': st('home', lc=NOW - 30, attributes={'access_point': 'Kitchen Deco'})})
        e = self.eng(s, opts={'wifi_trackers': ['person_a=device_tracker.a_phone'], 'node_rooms': ['Kitchen Deco=kitchen'], 'room_links': ['kitchen=hall']})
        e.run_once(); self.t += 30; e.ha.states = dict(s, **{E.ROOMS['hall']: st('on')})
        self.assertEqual(e.run_once()['preview'], [])

    def test_optional_room_motion_sensor(self):
        s = states(home=('person_a', 'person_b'), extra={'binary_sensor.office_motion': st('on')})
        e = self.eng(s, opts={'room_motion_entities': ['office=binary_sensor.office_motion']})
        out = e.run_once()
        self.assertIn('office', [a['room'] for a in out['activity']])
        self.assertEqual(out['people']['person_a']['room'], 'office')   # a room beats unknown (weak best guess)
        self.assertEqual(out['people']['person_a']['confidence'], 'weak')
        self.assertIn('office', [a['room'] for a in out['timeline']])

    def test_crossing_simultaneous_motion_prevents_preview(self):
        s = states(extra={'sensor.phone_room': st('kitchen', lc=NOW - 30)})
        e = self.eng(s, opts={'person_room_entities': ['person_a=sensor.phone_room'],
                              'room_links': ['kitchen=hall', 'kitchen=utility_room']})
        e.run_once(); self.t += 30
        e.ha.states = dict(s, **{E.ROOMS['hall']: st('on'), E.ROOMS['utility_room']: st('on')})
        self.assertEqual(e.run_once()['preview'], [])

    def test_person_linked_room_and_media_are_distinct(self):
        s = states(home=('person_a', 'person_b'), extra={
            'sensor.phone_room': st('Kitchen', lc=NOW - 20),
            'media_player.kitchen': st('playing')})
        e = self.eng(s, opts={'person_room_entities': ['person_a=sensor.phone_room'],
                              'room_context_entities': ['kitchen=media_player.kitchen']})
        out = e.run_once()
        self.assertEqual((out['people']['person_a']['room'], out['people']['person_a']['confidence']), ('kitchen', 'weak'))
        self.assertEqual(out['people']['person_a']['evidence'][-1]['kind'], 'linked_device')
        self.assertIsNone(out['people']['person_b']['room'])
        self.assertIn('does not establish', out['context'][0]['detail'])
        self.assertFalse(out['wifi_available'])

    def test_conflicting_person_linked_reports_do_not_select_room(self):
        s = states(extra={'sensor.phone_room': st('hall', lc=NOW - 20),
                          'device_tracker.a_phone': st('home', lc=NOW - 20, attributes={'access_point': 'Kitchen Deco'})})
        e = self.eng(s, opts={'person_room_entities': ['person_a=sensor.phone_room'],
                              'wifi_trackers': ['person_a=device_tracker.a_phone'], 'node_rooms': ['Kitchen Deco=kitchen']})
        result = e.run_once()
        self.assertIsNone(result['people']['person_a']['room'])
        self.assertIn('disagree', result['people']['person_a']['text'])
        self.assertNotIn('person_a', e.anchors)

    def test_stale_person_linked_room_is_ignored(self):
        s = states(home=('person_a', 'person_b'), extra={'sensor.phone_room': st('kitchen')})
        e = self.eng(s, opts={'person_room_entities': ['person_a=sensor.phone_room']})
        self.assertIsNone(e.run_once()['people']['person_a']['room'])

    def test_ibeacon_requires_recent_mapped_close_receiver(self):
        s = states(home=('person_a', 'person_b'), extra={'sensor.beacon_distance': st('1.5', lc=NOW - 20, attributes={'source': 'upstairs_receiver'})})
        e = self.eng(s, opts={'ibeacon_sensors': ['person_a=sensor.beacon_distance'],
                              'ibeacon_receivers': ['upstairs_receiver=office'], 'ibeacon_max_distance_m': 3.0})
        result = e.run_once()['people']['person_a']
        self.assertEqual((result['room'], result['confidence']), ('office', 'weak'))
        self.assertEqual(result['evidence'][-1]['kind'], 'ibeacon')
        for state, source, age in (('4', 'upstairs_receiver', 20), ('1', 'unmapped', 20), ('1', 'upstairs_receiver', 900), ('unknown', 'upstairs_receiver', 20)):
            fresh = self.eng(dict(s, **{'sensor.beacon_distance': st(state, lc=NOW-age, attributes={'source': source})}),
                             opts={'ibeacon_sensors': ['person_a=sensor.beacon_distance'], 'ibeacon_receivers': ['upstairs_receiver=office'], 'ibeacon_max_distance_m': 3.0})
            self.assertIsNone(fresh.run_once()['people']['person_a']['room'])

    def test_conflicting_ibeacon_and_linked_sensor_abstains(self):
        s = states(home=('person_a', 'person_b'), extra={
            'sensor.phone_room': st('kitchen', lc=NOW - 10),
            'sensor.beacon_distance': st('1', lc=NOW - 10, attributes={'source': 'receiver'})})
        e = self.eng(s, opts={'person_room_entities': ['person_a=sensor.phone_room'],
                              'ibeacon_sensors': ['person_a=sensor.beacon_distance'],
                              'ibeacon_receivers': ['receiver=office']})
        result = e.run_once()['people']['person_a']
        self.assertIsNone(result['room'])
        self.assertIn('disagree', result['text'])

    def test_recovery_does_not_treat_sensor_outage_as_motion_end(self):
        ent = E.ROOMS['hall']
        s = states(); s[ent] = st('off', lc=NOW - 10)
        h = [{'state': 'on', 'last_changed': iso(NOW - 50)},
             {'state': 'unavailable', 'last_changed': iso(NOW - 10)}]
        e = self.eng(s, hist={ent: h})
        self.assertIsNone(e.run_once()['people']['person_a']['room'])
        self.assertEqual(e.timeline(), [])

    def test_answer_log_only_on_change(self):
        e = self.eng(states(motion='kitchen'))
        e.run_once()
        e.run_once()
        n = self.db.query("SELECT COUNT(*) FROM answers WHERE person='person_a'")[0][0]
        self.assertEqual(n, 1)
        e.ha.states = states(home=())
        e.run_once()
        self.assertEqual(self.db.query("SELECT COUNT(*) FROM answers WHERE person='person_a'")[0][0], 2)
        self.assertEqual(e.recent(5)[0]['person'] in E.PEOPLE, True)

    def test_only_reads(self):
        e = self.eng(states(motion='kitchen'))
        e.run_once()
        self.assertTrue(all(c[0] == 'GET' for c in self.ha.calls))


class RoomOverUnknown(unittest.TestCase):
    """Owner rule, 30 Nov 2026: when the choice is between unknown and a room, the room is used."""

    def test_unknown_with_highest_odds_still_names_the_room(self):
        a = {'person': 'person_a', 'home': True, 'room': None, 'confidence': 'none', 'age_s': None, 'evidence': [], 'text': 'Person_a: home, room unknown.'}
        odds = [{'room': 'unknown', 'p': 0.7}, {'room': 'kitchen', 'p': 0.2}, {'room': 'hall', 'p': 0.1}]
        r = E.best_room_guess(a, odds, NOW, {'kitchen': 720})
        self.assertEqual((r['room'], r['confidence'], r['age_s']), ('kitchen', 'weak', 720))
        self.assertIn('home, probably in the kitchen (last seen 12 min ago', r['text'])
        self.assertNotIn('room unknown', r['text'])
        self.assertEqual(r['evidence'][-1]['kind'], 'best_guess')

    def test_last_known_room_age_is_used(self):
        a = {'person': 'person_a', 'home': True, 'room': None, 'confidence': 'none', 'age_s': None, 'evidence': [], 'text': 'x'}
        r = E.best_room_guess(a, [{'room': 'snug', 'p': 0.1}, {'room': 'unknown', 'p': 0.4}], NOW, {}, ('snug', NOW - 300))
        self.assertEqual((r['room'], r['age_s']), ('snug', 300))

    def test_no_room_evidence_stays_unknown(self):
        a = {'person': 'person_a', 'home': True, 'room': None, 'confidence': 'none', 'age_s': None, 'evidence': [], 'text': 'Person_a: home, room unknown.'}
        self.assertIs(E.best_room_guess(a, [{'room': 'unknown', 'p': 1.0}], NOW), a)
        self.assertIs(E.best_room_guess(a, [], NOW), a)
        self.assertIs(E.best_room_guess(a, [{'room': 'kitchen', 'p': 0}, {'room': 'unknown', 'p': 1.0}], NOW), a)

    def test_away_and_named_rooms_are_untouched(self):
        away = {'person': 'person_a', 'home': False, 'room': None, 'confidence': 'likely', 'evidence': [], 'text': 'away'}
        self.assertIs(E.best_room_guess(away, [{'room': 'kitchen', 'p': 0.5}], NOW), away)
        named = {'person': 'person_a', 'home': True, 'room': 'hall', 'confidence': 'likely', 'evidence': [], 'text': 'hall'}
        self.assertIs(E.best_room_guess(named, [{'room': 'unknown', 'p': 0.9}, {'room': 'kitchen', 'p': 0.1}], NOW), named)

    def test_engine_names_room_with_several_home_and_keeps_unknown_in_odds(self):
        db = ihdb.open(os.path.join(tempfile.mkdtemp(), 'ih.db'), E.MIGRATIONS)
        s = states(home=('person_a', 'person_b'), motion='kitchen')
        out = E.Engine(db, FakeHA(s), {'window_min': 10}, clock=lambda: NOW).run_once()
        a = out['people']['person_a']
        odds = {o['room']: o['p'] for o in a['rooms']}
        self.assertGreater(odds['unknown'], odds['kitchen'])   # unknown has the highest odds ...
        self.assertEqual((a['room'], a['confidence']), ('kitchen', 'weak'))   # ... and the room still wins
        self.assertIn('probably in the kitchen', a['text'])
        self.assertNotIn('room unknown', a['text'])

    def test_engine_without_evidence_says_room_unknown(self):
        db = ihdb.open(os.path.join(tempfile.mkdtemp(), 'ih.db'), E.MIGRATIONS)
        out = E.Engine(db, FakeHA(states(home=('person_a', 'person_b'))), {'window_min': 10}, clock=lambda: NOW).run_once()
        a = out['people']['person_a']
        self.assertEqual((a['room'], a['confidence']), (None, 'none'))
        self.assertIn('room unknown', a['text'])

    def test_ui_uses_best_room_and_footnote(self):
        ui = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app', 'ui', 'ui.js')).read()
        self.assertIn('function bestRoom', ui)
        self.assertIn('room = bestRoom(p)', ui)
        self.assertNotIn('is always kept', ui)


class RoomLights(unittest.TestCase):
    OPTS = {'people': ['resident=binary_sensor.resident_home'], 'room_light_entities': ['study=light.desk', 'study=light.shelf', 'lounge=light.lamp'],
            'room_motion_entities': ['kitchen=binary_sensor.kitchen_m']}

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db = ihdb.open(os.path.join(self.tmp, 'ih.db'), E.MIGRATIONS)
        self.t = NOW - 3600  # the engine "starts" an hour before the checks, so no change falls in the restart grace

    def run_with(self, s, opts=None, others=False):
        o = {'window_min': 10}; o.update(opts or self.OPTS)
        s = dict({'binary_sensor.resident_home': st('on'), 'binary_sensor.kitchen_m': st('off')}, **s)
        e = E.Engine(self.db, FakeHA(s), o, clock=lambda: self.t)
        self.t = NOW
        return e, e.run_once()

    def test_light_switched_on_is_a_room_signal(self):
        e, r = self.run_with({'light.desk': st('on', lc=NOW - 120), 'light.lamp': st('off')})
        a = r['people']['resident']
        self.assertEqual(a['room'], 'study')
        self.assertEqual(a['confidence'], 'likely')
        light = [x for x in a['evidence'] if x['kind'] == 'light']
        self.assertEqual(light[0]['entity'], 'light.desk')
        self.assertIn('someone, not who', light[0]['detail'])
        self.assertFalse(any(x['kind'] == 'motion' for x in a['evidence']))
        self.assertEqual(self.db.query('SELECT COUNT(*) FROM motion_events')[0][0], 0)

    def test_second_light_in_room_and_fresh_beats_stale(self):
        e, r = self.run_with({'light.desk': st('on', lc=NOW - 7200), 'light.shelf': st('on', lc=NOW - 60)})
        a = r['people']['resident']
        self.assertEqual(a['room'], 'study')
        self.assertEqual([x['entity'] for x in a['evidence'] if x['kind'] == 'light'], ['light.shelf'])

    def test_stale_on_light_is_weak_and_never_beats_fresh_motion(self):
        e, r = self.run_with({'light.lamp': st('on', lc=NOW - 7200), 'binary_sensor.kitchen_m': st('on', lc=NOW - 400)})
        a = r['people']['resident']
        self.assertEqual(a['room'], 'kitchen')
        odds = {o['room']: o['p'] for o in a['rooms']}
        self.assertGreater(odds['kitchen'], odds['lounge'])
        self.assertGreater(odds['lounge'], 0)
        self.assertLess(odds['lounge'], 0.2)

    def test_stale_on_light_alone_gives_only_a_weak_guess(self):
        e, r = self.run_with({'light.lamp': st('on', lc=NOW - 7200)})
        a = r['people']['resident']
        self.assertEqual((a['room'], a['confidence']), ('lounge', 'weak'))
        self.assertTrue(any(x['kind'] == 'light' and x['age_s'] is None for x in a['evidence']))
        odds = {o['room']: o['p'] for o in a['rooms']}
        self.assertAlmostEqual(odds['lounge'], 0.2 / 1.2, places=2)

    def test_light_weight_is_half_of_motion(self):
        o1 = E.room_probabilities('p', True, {'kitchen': 60}, {}, {}, None, False, W, NOW)
        o2 = E.room_probabilities('p', True, {}, {}, {}, None, False, W, NOW, lights={'fresh': {'lounge': 60}, 'stale': set()})
        w1 = o1['rooms'][0]['p'] / o1['rooms'][-1]['p']
        w2 = o2['rooms'][0]['p'] / o2['rooms'][-1]['p']
        self.assertAlmostEqual(w2, w1 * 0.5, places=1)

    def test_light_off_is_an_event_only(self):
        e, r = self.run_with({'light.lamp': st('off', lc=NOW - 90)})
        a = r['people']['resident']
        self.assertEqual(a['room'], 'lounge')
        self.assertIn('off', [x for x in a['evidence'] if x['kind'] == 'light'][0]['detail'])
        self.t = NOW + 3600
        r = e.run_once()
        self.assertIsNone(r['people']['resident']['room'])

    def test_restart_timestamp_is_not_counted(self):
        # Changed 2 min after the add-on started: HA restart artefact.
        self.t = NOW - 100
        o = dict(self.OPTS, window_min=10)
        s = {'binary_sensor.resident_home': st('on'), 'light.desk': st('on', lc=NOW - 90)}
        e = E.Engine(self.db, FakeHA(s), o, clock=lambda: self.t)
        self.t = NOW
        r = e.run_once()['people']['resident']
        self.assertEqual(r['room'], 'study')
        self.assertEqual(r['confidence'], 'weak')  # only the stale-on weak guess, not a fresh sighting
        self.assertFalse(any(x['kind'] == 'light' and x['age_s'] is not None for x in r['evidence']))

    def test_restart_burst_is_not_counted(self):
        s = {'light.desk': st('on', lc=NOW - 120)}
        for i in range(25):
            s['sensor.x%d' % i] = st('on', lc=NOW - 118)
        e, r = self.run_with(s)
        a = r['people']['resident']
        self.assertEqual(a['confidence'], 'weak')
        self.assertFalse(any(x['kind'] == 'light' and x['age_s'] is not None for x in a['evidence']))

    def test_brightness_change_while_on_is_a_sighting(self):
        s = {'light.desk': st('on', lc=NOW - 7200, attributes={'brightness': 100})}
        e, r = self.run_with(s)
        self.assertEqual(r['people']['resident']['confidence'], 'weak')
        s['light.desk'] = st('on', lc=NOW - 7200, attributes={'brightness': 200})
        e.ha.states = dict(e.ha.states, **{'light.desk': s['light.desk']})
        self.t = NOW + 30
        a = e.run_once()['people']['resident']
        self.assertEqual((a['room'], a['confidence']), ('study', 'likely'))

    def test_fresh_motion_elsewhere_beats_fresh_light_in_odds(self):
        e, r = self.run_with({'light.lamp': st('on', lc=NOW - 200), 'binary_sensor.kitchen_m': st('on', lc=NOW - 20)}, opts=dict(self.OPTS, people=['resident=binary_sensor.resident_home', 'other=binary_sensor.other_home']),)
        odds = {o['room']: o['p'] for o in r['people']['resident']['rooms']}
        self.assertGreater(odds['kitchen'], odds['lounge'])


class Api(unittest.TestCase):
    def setUp(self):
        db = ihdb.open(os.path.join(tempfile.mkdtemp(), 'ih.db'), E.MIGRATIONS)
        self.eng = E.Engine(db, FakeHA(states(home=('person_a', 'person_c'), motion='hall')), {'window_min': 10}, clock=lambda: NOW)
        self.srv = MAIN.Server(('127.0.0.1', 0), MAIN.make_handler(self.eng, lambda: 'tok'))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.port = self.srv.server_address[1]

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()

    def get(self, path, tok='tok'):
        c = http.client.HTTPConnection('127.0.0.1', self.port)
        c.request('GET', path, headers={'Authorization': 'Bearer ' + tok} if tok else {})
        r = c.getresponse()
        return r.status, r.read()

    def test_health_open_where_needs_token(self):
        self.assertEqual(self.get('/healthz', None)[0], 200)
        self.assertEqual(self.get('/where', None)[0], 401)
        self.assertEqual(self.get('/where', 'bad')[0], 401)

    def test_no_result_yet(self):
        self.assertEqual(self.get('/where')[0], 503)

    def test_stale_result_is_not_served_as_current(self):
        self.eng.run_once()
        self.eng.clock = lambda: NOW + 91
        code, body = self.get('/where')
        self.assertEqual(code, 503)
        self.assertEqual(json.loads(body)['error'], 'location data is stale')
        self.assertTrue(ui_server.public_data(self.eng, E.VERSION)['stale'])

    def test_where_all_and_one(self):
        self.eng.run_once()
        code, body = self.get('/where')
        j = json.loads(body)
        self.assertEqual(code, 200)
        self.assertEqual(set(j['people']), set(E.PEOPLE))
        code, body = self.get('/where?person=Person_a')
        p = json.loads(body)
        self.assertEqual(set(p), {'person', 'home', 'room', 'confidence', 'evidence', 'age_s', 'text', 'rooms', 'moving', 'p_away'})
        self.assertEqual((p['person'], p['room'], p['confidence']), ('person_a', 'hall', 'weak'))   # person_a and person_c both home: anonymous motion is a weak best guess
        self.assertEqual(self.get('/where?person=nobody')[0], 404)
        self.assertNotIn(b'tok', body)


class Ui(unittest.TestCase):
    def test_public_data_is_whitelisted(self):
        db = ihdb.open(os.path.join(tempfile.mkdtemp(), 'ih.db'), E.MIGRATIONS)
        eng = E.Engine(db, FakeHA(states(motion='kitchen')), {'window_min': 10, 'api_token': 'SECRET-TOKEN'}, clock=lambda: NOW)
        eng.run_once()
        j = json.dumps(ui_server.public_data(eng, E.VERSION))
        self.assertNotIn('SECRET-TOKEN', j)
        self.assertIn('kitchen', j)

    def test_files_and_no_external_urls(self):
        import re
        ui = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app', 'ui')
        for f in ('index.html', 'ui.css', 'ui.js', 'ih-ui.css', 'ih-ui.js', 'ih-patterns.css', 'ui.json'):
            self.assertTrue(os.path.isfile(os.path.join(ui, f)), f)
        for f in ('index.html', 'ui.js', 'ui.css'):
            txt = open(os.path.join(ui, f)).read()
            self.assertFalse(re.search(r'(src|href)=["\']https?://|url\(https?://|fetch\(["\']https?://', txt), f)

    def test_floorplan_private_and_whitelisted(self):
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, 'avatars'))
        open(os.path.join(d, 'avatars', 'a.png'), 'wb').write(b'x')
        json.dump({'floors': [{'id': 'f', 'label': 'F', 'viewBox': [0, 0, 10, 10], 'rooms': [{'id': 'r1', 'label': 'R', 'points': [[0, 0], [5, 0], [5, 5]], 'secret': 1}, {'id': 'bad', 'points': [[0, 0]]}]}],
                   'aliases': {'hall': 'r1'}, 'avatars': {'p': 'a.png', 'q': '../etc/passwd'}, 'token': 'zzz'}, open(os.path.join(d, 'floorplan.json'), 'w'))
        ui_server.PLAN_DIR = ui_server.Path(d)
        try:
            plan = ui_server.load_plan()
            self.assertEqual([r['id'] for r in plan['floors'][0]['rooms']], ['r1'])
            self.assertNotIn('secret', json.dumps(plan)); self.assertNotIn('zzz', json.dumps(plan))
            self.assertEqual(plan['avatars'], {'p': 'a.png'})
            ui_server.PLAN_DIR = ui_server.Path(tempfile.mkdtemp())
            self.assertEqual(ui_server.load_plan()['floors'], [])   # no plan installed
        finally:
            ui_server.PLAN_DIR = ui_server.Path('/share/ih_where')

    def test_ui_server_serves_only_gateway(self):
        db = ihdb.open(os.path.join(tempfile.mkdtemp(), 'ih.db'), E.MIGRATIONS)
        eng = E.Engine(db, FakeHA(states()), {}, clock=lambda: NOW)
        srv = ui_server.make_server(eng, E.VERSION, 0, '127.0.0.1')
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        c = http.client.HTTPConnection('127.0.0.1', srv.server_address[1])
        c.request('GET', '/api/where')
        self.assertEqual(c.getresponse().status, 403)   # not the ingress peer
        srv.shutdown()
        srv.server_close()


class BssidNode(unittest.TestCase):
    A1, A2, A3 = 'aa:bb:cc:00:00:01', 'aa:bb:cc:00:00:02', 'aa:bb:cc:00:00:03'
    OPTS = {'person_bssid_entities': ['person_a=sensor.phone_bssid'], 'bssid_rooms': ['aa:bb:cc:00:00:01=kitchen', 'aa:bb:cc:00:00:02=hall', 'aa:bb:cc:00:00:03=kitchen']}

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db = ihdb.open(os.path.join(self.tmp, 'ih.db'), E.MIGRATIONS)
        self.t = NOW

    def eng(self, s, opts=None):
        o = {'window_min': 10}
        o.update(self.OPTS); o.update(opts or {})
        return E.Engine(self.db, FakeHA(s), o, clock=lambda: self.t)

    def run_a(self, state, age=60, home=('person_a', 'person_b'), motion=None, extra=None, opts=None):
        s = states(home=home, extra=dict({'sensor.phone_bssid': st(state, lc=NOW - age)}, **(extra or {})))
        for room, a in (motion or {}).items():
            s[E.ROOMS[room]] = st('on', lc=NOW - a)
        out = self.eng(s, opts).run_once()
        return out['people']['person_a']

    def test_mapped_address_gives_room(self):
        r = self.run_a(self.A2)
        self.assertEqual((r['room'], r['confidence']), ('hall', 'likely'))
        self.assertIn('hall Wi-Fi node (may lag', r['text'])
        self.assertEqual(r['evidence'][-1]['kind'], 'wifi_node')

    def test_unmapped_unknown_and_empty_ignored(self):
        for state in ('aa:bb:cc:00:00:99', 'unknown', 'unavailable', '', 'not connected', 'zz:bb:cc:00:00:01'):
            self.assertIsNone(self.run_a(state)['room'], state)

    def test_leading_zeros_and_case_normalised(self):
        self.assertEqual(E.norm_bssid('AA:BB:CC:0:0:1'), self.A1)
        self.assertEqual(self.run_a('AA:bb:cc:0:0:1')['room'], 'kitchen')

    def test_two_addresses_one_room(self):
        self.assertEqual(self.run_a(self.A1)['room'], 'kitchen')
        self.assertEqual(self.run_a(self.A3)['room'], 'kitchen')

    def test_timed_from_last_changed_not_last_updated(self):
        s = states(extra={'sensor.phone_bssid': dict(st(self.A1, lc=NOW - 90), last_updated=iso(NOW))})
        r = self.eng(s).run_once()['people']['person_a']
        self.assertEqual(r['age_s'], 90)

    def test_firm_people_other_person_is_weak_without_newer_clue(self):
        r = self.run_a(self.A1, opts={'bssid_firm_people': ['kitchen=person_b']})
        self.assertIsNone(r['room'])
        self.assertEqual(r['confidence'], 'weak')
        self.assertIn('upstairs, room unclear', r['text'])

    def test_firm_people_newer_motion_any_room_beats_weak_node(self):
        r = self.run_a(self.A1, age=600, motion={'hall': 30}, opts={'bssid_firm_people': ['kitchen=person_b']})
        self.assertEqual(r['room'], 'hall')

    def test_firm_people_listed_person_keeps_old_behaviour(self):
        r = self.run_a(self.A1, opts={'bssid_firm_people': ['kitchen=person_a']})
        self.assertEqual((r['room'], r['confidence']), ('kitchen', 'likely'))

    def test_firm_people_empty_option_is_old_behaviour(self):
        r = self.run_a(self.A1)
        self.assertEqual((r['room'], r['confidence']), ('kitchen', 'likely'))

    def test_firm_people_other_room_unaffected(self):
        r = self.run_a(self.A2, opts={'bssid_firm_people': ['kitchen=person_b']})
        self.assertEqual(r['room'], 'hall')

    def test_firm_people_bedside_lamp_beats_weak_node(self):
        r = self.run_a(self.A1, age=600, extra={'light.bedside': st('on', lc=NOW - 20)},
                       opts={'bssid_firm_people': ['kitchen=person_b'], 'room_light_entities': ['hall=light.bedside']})
        self.assertEqual(r['room'], 'hall')

    def test_newer_motion_in_linked_room_beats_older_wifi(self):
        r = self.run_a(self.A1, age=300, motion={'hall': 30}, opts={'room_links': ['kitchen=hall']})
        self.assertEqual(r['room'], 'hall')
        self.assertIn('may lag', r['text'])
        kinds = [e['kind'] for e in r['evidence']]
        self.assertIn('wifi_node', kinds); self.assertIn('motion', kinds)
        odds = {x['room']: x['p'] for x in r['rooms']}
        self.assertGreater(odds['hall'], odds['kitchen'])

    def test_older_motion_does_not_beat_wifi(self):
        r = self.run_a(self.A1, age=30, motion={'hall': 200}, opts={'room_links': ['kitchen=hall']})
        self.assertEqual(r['room'], 'kitchen')

    def test_stale_wifi_loses_to_newer_motion_anywhere(self):
        r = self.run_a(self.A1, age=3 * W, motion={'utility_room': 40}, opts={'room_links': ['kitchen=hall']})
        self.assertEqual(r['room'], 'utility_room')

    def test_stale_wifi_loses_to_older_motion_outside_window_when_alone(self):
        r = self.run_a(self.A1, age=3 * W, motion={'utility_room': 2 * W}, opts={'room_links': ['kitchen=hall']}, home=('person_a',))
        self.assertEqual(r['room'], 'utility_room')

    def test_unlinked_newer_motion_does_not_override_fresh_wifi_with_others_home(self):
        r = self.run_a(self.A1, age=300, motion={'utility_room': 30}, opts={'room_links': ['kitchen=hall']})
        self.assertEqual(r['room'], 'kitchen')

    def test_most_recent_wins_when_alone_even_if_unlinked_and_fresh_wifi(self):
        r = self.run_a(self.A1, age=300, motion={'utility_room': 30}, opts={'room_links': ['kitchen=hall']}, home=('person_a',))
        self.assertEqual(r['room'], 'utility_room')

    def test_wifi_only_answer_text(self):
        r = self.run_a(self.A1, age=2 * 3600, home=('person_a',))
        self.assertEqual((r['room'], r['confidence']), ('kitchen', 'likely'))
        self.assertIn('on the kitchen Wi-Fi node (may lag', r['text'])

    def test_too_old_reading_ignored(self):
        self.assertIsNone(self.run_a(self.A1, age=7 * 3600)['room'])

    def test_other_person_and_away_not_placed(self):
        self.assertFalse(self.run_a(self.A1, home=('person_b',))['home'])

    def test_sensorless_neighbour_with_hint_can_win(self):
        r = self.run_a(self.A1, age=600, home=('person_a',), opts={'room_links': ['kitchen=snug'], 'room_hint_entities': ['snug=input_boolean.snug_fire']},
                       extra={'input_boolean.snug_fire': st('on')})
        self.assertEqual(r['room'], 'snug')

    def test_recently_paused_speaker_is_a_hint_but_an_old_one_is_not(self):
        o = {'room_links': ['kitchen=snug'], 'room_hint_entities': ['snug=media_player.snug']}
        r = self.run_a(self.A1, age=600, home=('person_a',), opts=o, extra={'media_player.snug': st('paused', lc=NOW - 300)})
        self.assertEqual(r['room'], 'snug')
        r = self.run_a(self.A1, age=600, home=('person_a',), opts=o, extra={'media_player.snug': st('paused', lc=NOW - 7200)})
        self.assertNotEqual(r['room'], 'snug')


class WifiReachTests(unittest.TestCase):
    def test_reach_shares_node_weight(self):
        W = 600
        plain = E.room_probabilities('p', True, {}, {'p': 'kitchen'}, {'p': 1}, None, False, W, NOW, kind='wifi_node')
        shared = E.room_probabilities('p', True, {}, {'p': 'kitchen'}, {'p': 1}, None, False, W, NOW, kind='wifi_node', reach=E.wifi_reach({'wifi_reach': ['kitchen=bathroom', 'kitchen=snug', 'bad']}))
        p = lambda o, r: next((x['p'] for x in o['rooms'] if x['room'] == r), 0)
        self.assertEqual(p(plain, 'bathroom'), 0)
        self.assertGreater(p(shared, 'bathroom'), 0.1)
        self.assertAlmostEqual(p(shared, 'bathroom'), p(shared, 'snug'), places=3)
        self.assertLess(p(shared, 'kitchen'), p(plain, 'kitchen'))


class NearLightTests(unittest.TestCase):
    def test_near_helper(self):
        adj = {'hall': {'robs_room'}}
        self.assertEqual(E.near_stale_lights(('hall', 1), {'robs_room', 'kitchen'}, adj), {'robs_room'})
        self.assertEqual(E.near_stale_lights(None, {'kitchen'}, adj), set())

    def test_near_light_weighs_more(self):
        W = 600
        lt = {'fresh': {}, 'stale': {'robs_room'}}
        a = E.room_probabilities('p', True, {'hall': 30}, {}, {}, None, False, W, NOW, lights=lt)
        b = E.room_probabilities('p', True, {'hall': 30}, {}, {}, None, False, W, NOW, lights=lt, near={'robs_room'})
        p = lambda o: next(x['p'] for x in o['rooms'] if x['room'] == 'robs_room')
        self.assertGreater(p(b), p(a))


class TvDarkRoomTests(unittest.TestCase):
    def test_tv_room_is_dark_while_tv_off(self):
        tvs = {'snug': 'media_player.tv'}
        self.assertEqual(E.sensor_room_set({'kitchen': 'x'}, tvs, {'media_player.tv': {'state': 'off'}}), {'kitchen'})
        self.assertEqual(E.sensor_room_set({'kitchen': 'x'}, tvs, {'media_player.tv': {'state': 'playing'}}), {'kitchen', 'snug'})
        self.assertEqual(E.sensor_room_set({'kitchen': 'x'}, tvs, {}), {'kitchen'})

    def test_stay_put_reaches_the_tv_room_when_tv_off(self):
        adj = {'utility_room': {'kitchen', 'snug'}}
        dark = E.stay_put('utility_room', NOW - 300, NOW, adj, E.sensor_room_set({'utility_room': 'x', 'kitchen': 'y'}, {'snug': 't'}, {'t': {'state': 'off'}}), {})
        self.assertGreater(dark['dist']['snug'], 0.8)


class DarkDeductionTests(unittest.TestCase):
    def test_quiet_motion_points_to_the_dark_neighbour(self):
        W = 600
        de = {'utility_room': (['snug'], ['kitchen'])}
        p = lambda o, r: next((x['p'] for x in o['rooms'] if x['room'] == r), 0)
        base = E.room_probabilities('p', True, {'utility_room': 300}, {}, {}, None, False, W, NOW)
        ded = E.room_probabilities('p', True, {'utility_room': 300}, {}, {}, None, False, W, NOW, dark_exits=de)
        self.assertEqual(p(base, 'snug'), 0)
        self.assertGreater(p(ded, 'snug'), 0.1)
        fresh = E.room_probabilities('p', True, {'utility_room': 60}, {}, {}, None, False, W, NOW, dark_exits=de)
        self.assertEqual(p(fresh, 'snug'), 0)
        moved = E.room_probabilities('p', True, {'utility_room': 300, 'kitchen': 100}, {}, {}, None, False, W, NOW, dark_exits=de)
        self.assertEqual(p(moved, 'snug'), 0)


class QuietNodeReachTests(unittest.TestCase):
    def test_silent_sensored_node_room_gives_weight_to_reach_rooms(self):
        W, reach = 600, E.wifi_reach({'wifi_reach': ['kitchen=snug']})
        p = lambda o, r: next((x['p'] for x in o['rooms'] if x['room'] == r), 0)
        args = ('p', True, {}, {'p': 'kitchen'}, {'p': 1}, None, False, W, NOW)
        a = E.room_probabilities(*args, kind='wifi_node', reach=reach)
        b = E.room_probabilities(*args, kind='wifi_node', reach=reach, sensored={'kitchen'})
        self.assertGreater(p(b, 'snug'), p(b, 'kitchen'))
        self.assertGreater(p(b, 'snug'), p(a, 'snug'))


class OddsBetweenPeopleTests(unittest.TestCase):
    def person(self, room, conf, rooms, home=True):
        return {'home': home, 'room': room, 'confidence': conf, 'rooms': rooms}

    def test_cap_95(self):
        out = E.cap_odds([{'room': 'office', 'p': 0.99}, {'room': 'unknown', 'p': 0.01}])
        self.assertEqual(out[0]['p'], 0.95)
        self.assertAlmostEqual(sum(o['p'] for o in out), 1.0, places=3)

    def test_probabilities_never_above_95(self):
        o = E.room_probabilities('p', True, {'kitchen': 1}, {'p': 'kitchen'}, {'p': 1}, None, False, W, NOW)
        self.assertLessEqual(max(x['p'] for x in o['rooms']), 0.95)
        self.assertAlmostEqual(sum(x['p'] for x in o['rooms']), 1.0, places=2)

    def test_away_is_all_away(self):
        o = E.room_probabilities('p', False, {'kitchen': 5}, {}, {}, None, True, W, NOW)
        self.assertEqual((o['rooms'], o['p_away']), ([], 1.0))

    def test_top_floor_person_c_while_person_a_in_office(self):
        # Person C confirmed in the bedroom explains bedroom motion; Person A (office) loses that room.
        people = {'person_c': self.person('bedroom', 'likely', [{'room': 'bedroom', 'p': 0.7}, {'room': 'unknown', 'p': 0.3}]),
                  'person_a': self.person(None, 'none', [{'room': 'office', 'p': 0.4}, {'room': 'bedroom', 'p': 0.4}, {'room': 'unknown', 'p': 0.2}])}
        E.exclude_between_people(people)
        a = {o['room']: o['p'] for o in people['person_a']['rooms']}
        self.assertGreater(a['office'], 3 * a['bedroom'] - 0.01)
        self.assertAlmostEqual(sum(a.values()), 1.0, places=2)
        self.assertEqual(people['person_c']['rooms'][0]['p'], 0.7)

    def test_office_to_bathroom_walk(self):
        # Person A confirmed in the bathroom: the office motion (just left) no longer counts for the other person.
        people = {'person_a': self.person('bathroom', 'likely', [{'room': 'bathroom', 'p': 0.6}, {'room': 'office', 'p': 0.2}, {'room': 'unknown', 'p': 0.2}]),
                  'person_c': self.person(None, 'none', [{'room': 'bathroom', 'p': 0.5}, {'room': 'lounge', 'p': 0.3}, {'room': 'unknown', 'p': 0.2}])}
        E.exclude_between_people(people)
        r = {o['room']: o['p'] for o in people['person_c']['rooms']}
        self.assertEqual(max(r, key=r.get), 'lounge')

    def test_confirmed_people_not_changed_and_weak_ignored(self):
        people = {'a': self.person('x', 'weak', [{'room': 'x', 'p': 0.5}, {'room': 'unknown', 'p': 0.5}]),
                  'b': self.person('y', 'likely', [{'room': 'x', 'p': 0.5}, {'room': 'unknown', 'p': 0.5}])}
        E.exclude_between_people(people)
        self.assertEqual(people['b']['rooms'][0]['p'], 0.5)


class EliminationTests(unittest.TestCase):
    LINKS = ['kitchen=hall', 'hall=upstairs_hallway', 'upstairs_hallway=bathroom_approach', 'upstairs_hallway=bedroom',
             'bathroom_approach=bathroom', 'bathroom_approach=guest_bedroom']
    ADJ = E.adjacency({'room_links': LINKS})
    A = {'kitchen': 'aa:bb:cc:00:00:01', 'bedroom': 'aa:bb:cc:00:00:02', 'hall': 'aa:bb:cc:00:00:03'}

    def test_pure_single_candidate_chains_along_links(self):
        pos = {'a': ('kitchen', NOW - 400), 'b': ('bedroom', NOW - 900)}
        ev = [{'room': 'hall', 'at': NOW - 262}, {'room': 'upstairs_hallway', 'at': NOW - 245}, {'room': 'bathroom_approach', 'at': NOW - 193}]
        moved = E.eliminate(pos, ev, self.ADJ, {}, W, NOW)
        self.assertEqual(moved, {'a': ('bathroom_approach', NOW - 193)})

    def test_pure_someone_already_there_explains_motion(self):
        pos = {'a': ('kitchen', NOW - 400), 'b': ('hall', NOW - 900)}
        self.assertEqual(E.eliminate(pos, [{'room': 'hall', 'at': NOW - 100}], self.ADJ, {}, W, NOW), {})

    def test_pure_two_candidates_wifi_picks(self):
        pos = {'a': ('hall', NOW - 400), 'b': ('bedroom', NOW - 400)}
        ev = [{'room': 'upstairs_hallway', 'at': NOW - 100}]
        self.assertEqual(E.eliminate(pos, ev, self.ADJ, {}, W, NOW), {})   # nothing separates them
        moved = E.eliminate(pos, ev, self.ADJ, {'a': 'hall', 'b': 'kitchen'}, W, NOW)  # only a's Wi-Fi room is next to the motion
        self.assertEqual(moved, {'a': ('upstairs_hallway', NOW - 100)})

    def test_pure_stale_wifi_does_not_pull_back(self):
        # positions are max(last_known, wifi): the later one wins, so a reading older than the motion moves nobody back
        pos = {'a': ('bathroom_approach', NOW - 193), 'b': ('bedroom', NOW - 900)}
        self.assertEqual(E.eliminate(pos, [], self.ADJ, {'a': 'kitchen'}, W, NOW), {})

    def run13(self, extra_people=('person_a', 'person_b', 'person_c'), ret=None):
        tmp = tempfile.mkdtemp()
        db = ihdb.open(os.path.join(tmp, 'ih.db'), E.MIGRATIONS)
        rooms = ['hall', 'upstairs_hallway', 'bathroom_approach']
        ents = {r: 'binary_sensor.%s_motion' % r for r in rooms}
        s = states(home=extra_people, extra={'sensor.pa': st(self.A['kitchen'], lc=NOW - 420), 'sensor.pb': st(self.A['bedroom'], lc=NOW - 1200),
                                              'sensor.pc': st(self.A['bedroom'], lc=NOW - 1200)})
        for r, e in ents.items():
            s[e] = st('off', lc=NOW - 100)
        for r, at in (('hall', NOW - 262), ('upstairs_hallway', NOW - 245), ('bathroom_approach', NOW - 193)):
            db.execute('INSERT INTO motion_events(room,at,source) VALUES(?,?,?)', (r, at, 'observed'))
            db.execute('INSERT INTO motion(room,seen_at,entity) VALUES(?,?,?)', (r, at if r != 'bathroom_approach' else NOW - 130, ents[r]))
        opts = {'window_min': 10, 'room_links': self.LINKS, 'room_motion_entities': ['%s=%s' % kv for kv in ents.items()],
                'person_bssid_entities': ['person_a=sensor.pa', 'person_b=sensor.pb', 'person_c=sensor.pc'],
                'bssid_rooms': ['%s=%s' % (v, k) for k, v in self.A.items()]}
        e = E.Engine(db, FakeHA(s), opts, clock=lambda: NOW)
        return e.run_once()['people']

    def test_replay_walk_to_landing_with_others_home(self):
        out = self.run13()
        a = out['person_a']
        self.assertEqual(a['room'], 'bathroom_approach')  # not hall, and not the stale kitchen node reading
        self.assertEqual(a['confidence'], 'weak')
        odds = {o['room']: o['p'] for o in a['rooms']}
        self.assertGreater(odds.get('bathroom', 0) + odds.get('guest_bedroom', 0), 0)  # onward prediction kept in the odds
        self.assertNotEqual(out['person_b']['room'], 'bathroom_approach')  # the landing motion is not shared out to the others

    def test_replay_alone_unchanged_and_stale_reading_stays_behind(self):
        self.t = NOW
        a = self.run13(extra_people=('person_a',))['person_a']
        self.assertEqual(a['room'], 'bathroom_approach')  # alone: motion newer than the reading already won before this rule


class MovementStoryTests(unittest.TestCase):
    """Story log: text per motion event, 'A or B' until later evidence settles it, onward prediction, capped DB, API."""
    ADJ = EliminationTests.ADJ

    def trace(self, pos, ev, wifi=None):
        t = []
        E.eliminate(pos, ev, self.ADJ, wifi or {}, W, NOW, t)
        return t

    def test_trace_either_then_resolved_text(self):
        pos = {'a': ('hall', NOW - 400), 'b': ('bedroom', NOW - 400)}
        ev = [{'room': 'upstairs_hallway', 'at': NOW - 100}]
        t = self.trace(pos, ev)
        self.assertEqual(E.story_text(t[0]), 'Motion in the upstairs hallway: A or B.')
        t = self.trace(pos, ev, {'a': 'hall', 'b': 'kitchen'})
        self.assertEqual(E.story_text(t[0]), 'B was in the bedroom, so it was A (motion in the upstairs hallway).')

    def test_story_text_variants(self):
        stay = self.trace({'a': ('hall', NOW - 900)}, [{'room': 'hall', 'at': NOW - 100}])
        self.assertEqual(E.story_text(stay[0]), 'Motion in the hall: A (already there).')
        self.assertEqual(E.predict_text('a', 'hall', 'upstairs_hallway', self.ADJ, None), 'Motion in the upstairs hallway: A, next probably the bathroom approach or bedroom (prediction).')
        self.assertIsNone(E.predict_text('a', 'x', 'nowhere', self.ADJ, None))

    def engine(self):
        db = ihdb.open(os.path.join(tempfile.mkdtemp(), 'ih.db'), E.MIGRATIONS)
        return E.Engine(db, FakeHA({}), {'window_min': 10}, clock=lambda: NOW)

    def test_record_updates_either_to_resolved_and_keeps_old_text(self):
        e = self.engine()
        pos = {'a': ('hall', NOW - 400), 'b': ('bedroom', NOW - 400)}
        ev = [{'room': 'upstairs_hallway', 'at': NOW - 100}]
        e._record_story(NOW - 90, self.trace(pos, ev), {}, pos, self.ADJ)
        s = e.story()
        self.assertEqual([x['text'] for x in s], ['Motion in the upstairs hallway: A or B.'])
        self.assertIsNone(s[0]['was'])
        wifi = {'a': 'hall', 'b': 'kitchen'}
        moved = E.eliminate(pos, ev, self.ADJ, wifi, W, NOW)
        e._record_story(NOW - 60, self.trace(pos, ev, wifi), moved, pos, self.ADJ)
        s = e.story()
        self.assertEqual(len(s), 2)
        resolved = [x for x in s if x['kind'] == 'seen'][0]
        self.assertTrue(resolved['text'].startswith('B was in the bedroom, so it was A'))
        self.assertEqual(resolved['was'], 'Motion in the upstairs hallway: A or B.')
        self.assertEqual(resolved['updated_at'], NOW - 60)
        pred = [x for x in s if x['kind'] == 'prediction'][0]
        self.assertIn('next probably', pred['text'])
        self.assertIn('(prediction)', pred['text'])
        # a later 'already there' reading of the same event never overwrites the resolved text
        e._record_story(NOW - 30, self.trace({'a': ('upstairs_hallway', NOW - 100), 'b': ('bedroom', NOW - 400)}, ev), {}, pos, self.ADJ)
        self.assertEqual([x['text'] for x in e.story() if x['kind'] == 'seen'], [resolved['text']])

    def test_story_capped_and_pruned(self):
        e = self.engine()
        for i in range(E.STORY_KEEP + 30):
            e.db.execute('INSERT INTO story(key,at,updated_at,kind,text) VALUES(?,?,?,?,?)', ('k%d' % i, NOW - 1000 + i, NOW - 1000 + i, 'seen', 't'))
        e.db.execute('INSERT INTO story(key,at,updated_at,kind,text) VALUES(?,?,?,?,?)', ('old', NOW - 90000, NOW - 90000, 'seen', 'old'))
        e._record_story(NOW, [], {}, {}, self.ADJ)
        n = e.db.query('SELECT COUNT(*), SUM(key="old") FROM story')[0]
        self.assertEqual(n[0], E.STORY_KEEP)
        self.assertFalse(n[1])

    def test_run_once_and_api_expose_story(self):
        e = self.engine()
        e.db.execute('INSERT INTO story(key,at,updated_at,kind,text) VALUES(?,?,?,?,?)', ('hall@1', NOW - 60, NOW - 60, 'seen', 'Motion in the hall: A (already there).'))
        e.run_once()
        self.assertEqual(e.last['story'][0]['text'], 'Motion in the hall: A (already there).')
        code, body = MAIN.answer(e, '')
        self.assertEqual(body['story'][0]['kind'], 'seen')
        self.assertEqual(ui_server.public_data(e, E.VERSION)['story'][0]['updated_at'], NOW - 60)


if __name__ == '__main__':
    unittest.main()
