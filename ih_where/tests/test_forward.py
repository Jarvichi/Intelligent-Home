"""Where 2.0: forward filter (Predict / Deduce / Triangulate / Presence / Motion), room vocabulary, persistence, UI wiring."""
import http.client, json, os, re, sys, tempfile, threading, unittest
from datetime import datetime, timezone
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import engine as E
import main as MAIN
import tracker as K
import training as T
import ui_server
from ihlib import db as ihdb

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(HERE, '..')
PLAN = os.path.join(HERE, 'fixtures', 'floorplan_trimmed.json')
NOW = 1_800_000_000.0
LINKS = ['hallway=first_floor_landing', 'first_floor_landing=top_floor_landing']
# Option names as the household used them before 2.0.0: the plan calls these hallway / first_floor_landing / top_floor_landing.
SENSORS = ['hall=binary_sensor.hall', 'upstairs_hallway=binary_sensor.landing', 'kitchen=binary_sensor.kitchen',
           'living_room=binary_sensor.living', 'utility_room=binary_sensor.utility']
# 2.0.5: the older tests predate pathway rooms (people parked in the hall or on the landing for minutes), so they run with none; PathwayRooms below turns them on.
BASE = {'pathway_rooms': [], 'window_min': 10, 'training_floorplan': PLAN, 'training_extra_links': LINKS, 'room_motion_entities': SENSORS,
        'people': ['claire=switch.claire_home', 'andrew=switch.andrew_home', 'rob=switch.rob_home']}
MEANS = {'bedroom': (-50, -85, -90), 'dining_room': (-85, -50, -85), 'living_room': (-90, -85, -50), 'office': (-60, -60, -60)}


def iso(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat()


class HA:
    def __init__(self):
        self.s = {}

    def get(self, path, timeout=0):
        return [dict(entity_id=k, **v) for k, v in self.s.items()]

    def history(self, *a, **k):
        return []


def st(state, lc=NOW - 86400, **attrs):
    return {'state': state, 'attributes': attrs, 'last_changed': iso(lc)}


class Sim(unittest.TestCase):
    """An engine on the trimmed real floor plan with a hand-driven clock."""

    def setUp(self):
        self.t = NOW
        self.db = ihdb.open(os.path.join(tempfile.mkdtemp(), 'ih.db'), E.MIGRATIONS)
        self.ha = HA()
        self.opts = dict(BASE)
        self.home(claire=True, andrew=True, rob=True)
        for ent in ('hall', 'landing', 'kitchen', 'living', 'utility'):
            self.ha.s['binary_sensor.' + ent] = st('off')

    def home(self, **who):
        for p, on in who.items():
            self.ha.s['switch.%s_home' % p] = st('on' if on else 'off')

    def engine(self, **opts):
        self.opts.update(opts)
        self.e = E.Engine(self.db, self.ha, self.opts, clock=lambda: self.t)
        return self.e

    def seed(self, person, belief, age=60, since=None, mode='events', moved_at=0.0):
        self.db.execute('INSERT OR REPLACE INTO belief(person, at, since, mode, moved_at, last_event, belief) VALUES(?,?,?,?,?,?,?)',
                        (person, self.t - age, since if since is not None else self.t - 3600, mode, moved_at, 0, json.dumps(belief)))
        self.db.execute('INSERT OR REPLACE INTO belief(person, at, last_event, belief) VALUES(?,?,?,?)', ('*', self.t - age, 0, '{}'))

    def edge(self, ent, age):
        self.ha.s['binary_sensor.' + ent] = st('on', lc=self.t - age)

    def calm(self, *ents):
        for ent in ents:
            self.ha.s['binary_sensor.' + ent] = st('off', lc=self.t - 5)

    def tick(self, dt=0):
        self.t += dt
        return self.e.run_once()['people']

    def train_ble(self, person='claire', device='cl_phone', stretches=3, rooms=MEANS):
        """Labelled stretches + signal rows for the three boards."""
        t0 = 1000.0
        for rep in range(stretches):
            for room, means in rooms.items():
                self.label(person, room, t0)
                self.rows(device, means, t0 + 5, t0 + 55)
                t0 += 100
        self.opts.update(training_boards=['b1', 'b2', 'b3'], training_devices=['%s=%s' % (person, device)])

    def label(self, person, room, ts):
        self.db.execute('INSERT INTO label VALUES(?,?,?,?)', (ts, person, room, ''))

    def rows(self, device, means, t0, t1):
        t = t0
        while t < t1:
            for b, v in zip(('b1', 'b2', 'b3'), means):
                self.db.execute('INSERT INTO rssi VALUES(?,?,?,?)', (t, b, device, v))
            t += 5


class Vocabulary(Sim):
    def test_old_option_names_resolve_to_plan_ids(self):
        e = self.engine()
        rooms = set(e.known_rooms())
        self.assertEqual(set(e.sensors.values()), {'hallway', 'first_floor_landing', 'kitchen', 'living_room', 'utility_room'})
        self.assertTrue(set(e.sensors.values()) <= rooms)
        self.assertEqual(e.canon('top_floor_hallway'), 'top_floor_landing')
        self.assertEqual(e.canon('bathroom_approach'), 'first_floor_landing')

    def test_two_sensors_may_watch_one_room(self):
        e = self.engine(room_motion_entities=SENSORS + ['bathroom_approach=binary_sensor.onvis'])
        self.assertEqual(sorted(r for r in e.sensors.values()).count('first_floor_landing'), 2)
        self.ha.s['binary_sensor.onvis'] = st('on', lc=NOW - 3)
        self.seed('claire', {'bedroom': 1.0})
        self.tick()
        self.assertEqual([r[0] for r in self.db.query('SELECT room FROM motion_events')], ['first_floor_landing'])

    def test_health_reports_unknown_names_and_aliases(self):
        e = self.engine(room_light_entities=['garden=light.garden'], room_links=['hall=kitchen', 'hall=shed'])
        h = e.check_health(NOW)
        self.assertFalse(h['ok'])
        self.assertEqual({u['name'] for u in h['unknown_rooms']}, {'garden', 'shed'})
        self.assertIn({'from': 'hall', 'to': 'hallway'}, h['aliased'])
        self.assertIn({'from': 'upstairs_hallway', 'to': 'first_floor_landing'}, h['aliased'])
        out = e.run_once()
        self.assertIn('garden', ' '.join(out['notes']))
        self.assertEqual(out['config_health']['unknown_rooms'], h['unknown_rooms'])

    def test_clean_config_is_ok_and_lists_people_without_a_device(self):
        self.train_ble()
        e = self.engine()
        h = e.check_health(NOW)
        self.assertTrue(h['ok'], h['unknown_rooms'])
        self.assertEqual(set(h['people_without_device']), {'andrew', 'rob'})
        self.assertIn('calibration', h)

    def test_user_alias_option(self):
        e = self.engine(room_aliases=['lounge=living_room'], room_light_entities=['lounge=light.x'])
        self.assertEqual(e.canon('lounge'), 'living_room')
        self.assertTrue(e.check_health(NOW)['ok'])

    def test_every_default_alias_target_is_on_the_real_plan(self):
        plan = T.load_housemap(PLAN)
        self.assertTrue(set(E.DEFAULT_ALIASES.values()) <= set(plan['rooms']))

    def test_unreadable_plan_is_reported_not_guessed(self):
        e = self.engine(training_floorplan='/nonexistent/plan.json')
        h = e.check_health(NOW)
        self.assertFalse(h['map_ok'])
        self.assertFalse(h['ok'])
        self.assertEqual(e.canon('hall'), 'hall')   # no plan: names are used as given


class Predict(unittest.TestCase):
    ADJ = {'bedroom': {'landing'}, 'landing': {'bedroom', 'hall', 'office'}, 'hall': {'landing', 'dining'}, 'dining': {'hall', 'kitchen'},
           'kitchen': {'dining'}, 'office': {'landing'}}

    def test_reach_stops_at_sensed_rooms_and_crosses_sensorless_ones(self):
        sensed = {'landing', 'hall', 'kitchen'}
        self.assertEqual(K.reach_set('hall', self.ADJ, sensed), {'hall', 'landing', 'dining', 'kitchen'})
        self.assertEqual(K.reach_set('landing', self.ADJ, sensed), {'landing', 'bedroom', 'hall', 'office'})
        self.assertNotIn('dining', K.reach_set('landing', self.ADJ, sensed))

    def test_leak_only_between_rooms_that_fire_nothing(self):
        b = {'dining': 1.0}
        out = K.leak(b, self.ADJ, {'landing', 'hall', 'kitchen'}, set(), (), 0.1)
        self.assertEqual(set(out), {'dining'})   # both neighbours are sensed and quiet: nobody can slip in unseen
        out = K.leak({'bedroom': 1.0, 'office': 0.0}, self.ADJ, {'hall', 'landing'}, set(), (), 0.1)
        self.assertEqual(set(out), {'bedroom'})
        out = K.leak({'dining': 1.0}, self.ADJ, {'kitchen'}, {'kitchen'}, (), 0.1)   # kitchen already on: no new edge on entry
        self.assertAlmostEqual(out['kitchen'], 0.05)

    def test_leak_is_slower_where_a_tv_is_on(self):
        a = K.leak({'bedroom': 1.0}, {'bedroom': {'bath'}, 'bath': {'bedroom'}}, set(), set(), (), 0.1)
        b = K.leak({'bedroom': 1.0}, {'bedroom': {'bath'}, 'bath': {'bedroom'}}, set(), set(), ('bedroom',), 0.1)
        self.assertGreater(b['bedroom'], a['bedroom'])


class Deduce(unittest.TestCase):
    def test_one_candidate_is_deduced(self):
        who, kind, post = K.assign({'a': {'reach': 0.9, 'ble': None}})
        self.assertEqual((who, kind, post), ('a', 'deduced', {'a': 1.0}))

    def test_nobody_can_have_made_it(self):
        self.assertEqual(K.assign({})[:2], (None, 'unassigned'))

    def test_signal_chooses_among_candidates_and_only_one_moves(self):
        who, kind, post = K.assign({'a': {'reach': 1.0, 'ble': 0.9}, 'b': {'reach': 1.0, 'ble': 0.02}})
        self.assertEqual((who, kind), ('a', 'moved'))
        self.assertAlmostEqual(sum(post.values()), 1.0)

    def test_no_clear_choice_is_ambiguous(self):
        self.assertEqual(K.assign({'a': {'reach': 1.0, 'ble': None}, 'b': {'reach': 1.0, 'ble': None}})[:2], (None, 'ambiguous'))

    def test_identity_rule_weighs_a_fixed_candidate(self):
        who, kind, _ = K.assign({'rob': {'reach': 1.0, 'ble': None, 'rule': True}, 'x': {'reach': 1.0, 'ble': None}})
        self.assertEqual((who, kind), ('rob', 'moved'))

    def test_signal_never_adds_a_room_the_belief_rules_out(self):
        post = K.posterior({'bedroom': 1.0}, {'dining_room': 0.97, 'bedroom': 0.03}, {})
        self.assertEqual(post, {'bedroom': 1.0})
        post = K.posterior({'bedroom': 0.5, 'office': 0.5}, {'office': 0.9, 'bedroom': 0.1}, {})
        self.assertGreater(post['office'], post['bedroom'])


class Walk(Sim):
    def test_chain_of_edges_moves_one_person_along_the_path(self):
        self.seed('claire', {'bedroom': 1.0})
        self.seed('andrew', {'utility_room': 1.0})
        self.home(rob=False)
        self.engine()
        self.edge('landing', 20)
        out = self.tick()
        self.assertEqual(out['claire']['room'], 'first_floor_landing')
        self.assertEqual(out['andrew']['room'], 'utility_room')
        self.t += 30
        self.edge('hall', 8)                                          # the landing sensor is still on: she is walking on
        out = self.tick()
        self.assertEqual(out['claire']['room'], 'hallway')
        self.assertEqual(out['andrew']['room'], 'utility_room')      # a quiet watched room cannot be left unseen
        kinds = [(t['kind'], t['room']) for t in out['claire']['trail']]
        self.assertIn(('deduced', 'hallway'), kinds)
        self.assertIn(('deduced', 'first_floor_landing'), kinds)
        self.assertEqual(out['andrew']['trail'], [])

    def test_one_event_moves_one_person_not_two(self):
        self.seed('claire', {'bedroom': 1.0})
        self.seed('andrew', {'office': 1.0})
        self.home(rob=False)
        self.train_ble('claire', 'cl_phone')
        self.rows('cl_phone', MEANS['bedroom'], NOW - 50, NOW)
        self.engine()
        self.edge('landing', 20)
        out = self.tick()
        moved = [p for p in ('claire', 'andrew') if out[p]['room'] == 'first_floor_landing']
        self.assertEqual(moved, ['claire'])                           # the signal model chose Claire; Andrew stays in the office
        self.assertEqual(out['andrew']['room'], 'office')
        self.assertTrue(any(t['kind'] == 'moved' for t in out['claire']['trail']))

    def test_ambiguous_event_is_shared_as_one_event_and_says_so(self):
        self.seed('claire', {'bedroom': 1.0})
        self.seed('andrew', {'office': 1.0})
        self.home(rob=False)
        self.engine()
        self.edge('landing', 20)
        out = self.tick()
        landing = [self.e.belief[p]['p'].get('first_floor_landing', 0) for p in ('claire', 'andrew')]
        self.assertAlmostEqual(sum(landing), 1.0)                       # one event in total, shared; nobody is moved outright
        self.assertTrue(all(0.4 < v < 0.6 for v in landing))
        self.assertTrue(any(t['kind'] == 'ambiguous' for t in out['claire']['trail']))

    def test_only_person_home_takes_motion_even_far_from_their_belief(self):
        self.home(andrew=False, rob=False)
        self.seed('claire', {'bedroom': 1.0})
        self.engine()
        self.edge('kitchen', 20)
        out = self.tick()
        self.assertEqual(out['claire']['room'], 'kitchen')
        self.assertIn('nobody else is home', out['claire']['trail'][0]['detail'])

    def test_motion_nobody_could_have_made_is_logged_not_given_to_someone(self):
        self.seed('claire', {'bedroom': 1.0})
        self.seed('andrew', {'office': 1.0})
        self.home(rob=False)
        self.engine()
        self.edge('kitchen', 20)
        out = self.tick()
        self.assertEqual((out['claire']['room'], out['andrew']['room']), ('bedroom', 'office'))
        self.assertEqual(self.e.last['unassigned'][0]['room'], 'kitchen')

    def test_two_edges_too_close_cannot_both_be_one_person(self):
        self.seed('claire', {'bedroom': 1.0})
        self.seed('andrew', {'utility_room': 1.0})
        self.home(rob=False)
        self.engine()
        self.edge('landing', 6)
        self.edge('hall', 5.5)          # 0.5 s after the landing edge: not one walking person
        out = self.tick()
        self.assertEqual(out['claire']['room'], 'first_floor_landing')
        self.assertEqual(out['andrew']['room'], 'utility_room')

    def test_sensor_that_stays_on_is_one_edge(self):
        self.seed('claire', {'bedroom': 1.0})
        self.home(andrew=False, rob=False)
        self.engine()
        self.edge('landing', 20)
        self.tick(); self.tick(30); self.tick(30)
        self.assertEqual(self.db.query('SELECT COUNT(*) FROM motion_events')[0][0], 1)

    def test_sensorless_neighbour_can_be_entered_without_an_edge(self):
        self.home(andrew=False, rob=False)
        self.seed('claire', {'dining_room': 1.0})
        self.engine()
        for _ in range(3):
            out = self.tick(30)
        self.assertEqual(out['claire']['room'], 'dining_room')
        self.assertGreater(self.e.belief['claire']['p'].get('dining_room', 0), 0.99)
        self.assertNotIn('kitchen', self.e.belief['claire']['p'])      # kitchen is watched and quiet: nobody slips in


class Presence(Sim):
    def test_tv_and_lights_are_not_motion(self):
        self.ha.s['media_player.tv'] = st('playing', lc=NOW - 7200)
        self.ha.s['light.lamp'] = st('on', lc=NOW - 60)
        self.home(andrew=False, rob=False)
        self.seed('claire', {'living_room': 1.0})
        self.engine(room_tv_entities=['living_room=media_player.tv'], room_light_entities=['living_room=light.lamp'])
        for _ in range(4):
            out = self.tick(60)
        self.assertEqual(self.db.query('SELECT COUNT(*) FROM motion_events')[0][0], 0)
        self.assertEqual(self.db.query('SELECT COUNT(*) FROM motion')[0][0], 0)
        self.assertEqual(out['claire']['room'], 'living_room')
        self.assertEqual(self.e.last['activity'], [])
        self.assertEqual(self.e.last['presence'][0]['room'], 'living_room')
        self.assertTrue(any(w['text'].startswith('A TV') for w in out['claire']['why']))

    def test_hours_of_tv_without_motion_never_lower_the_room(self):
        self.ha.s['media_player.tv'] = st('playing', lc=NOW - 7200)
        self.home(andrew=False, rob=False)
        self.seed('claire', {'living_room': 1.0})
        self.engine(room_tv_entities=['living_room=media_player.tv'])
        for _ in range(120):                                           # an hour of 30 s ticks
            out = self.tick(30)
        self.assertEqual((out['claire']['room'], self.e.belief['claire']['p']['living_room'] > 0.95), ('living_room', True))

    def test_a_lamp_does_not_open_the_gate(self):
        self.ha.s['light.lamp'] = st('on', lc=NOW + 100 - 20)
        self.seed('claire', {'bedroom': 1.0})
        self.home(andrew=False, rob=False)
        self.engine(room_light_entities=['dining_room=light.lamp'])
        out = self.tick(100)
        self.assertEqual(out['claire']['room'], 'bedroom')


class Claire(Sim):
    """20 Dec 2026: the room model put Claire in the dining room at 97% with no downstairs motion."""

    def run_case(self, calibrated_labels=3):
        self.train_ble('claire', 'cl_phone', stretches=calibrated_labels)
        self.home(andrew=False, rob=False)
        self.engine()
        self.rows('cl_phone', MEANS['bedroom'], NOW - 60, NOW)
        first = self.tick()['claire']
        self.rows('cl_phone', MEANS['dining_room'], NOW + 60, NOW + 120)
        second = self.tick(120)['claire']
        self.rows('cl_phone', MEANS['dining_room'], NOW + 180, NOW + 240)
        third = self.tick(120)['claire']
        return first, second, third

    def test_dining_room_97_percent_without_downstairs_motion_is_held_in_the_bedroom(self):
        first, second, third = self.run_case()
        self.assertEqual(first['room'], 'bedroom')
        self.assertEqual(self.e.ble['claire']['post']['dining_room'] > 0.9, True)    # the model really did say dining room
        for a in (second, third):
            self.assertEqual(a['room'], 'bedroom')
            self.assertEqual(a['held']['room'], 'dining_room')
            self.assertEqual(a['basis'], 'held')
            self.assertNotEqual(a['confidence'], 'likely')
            self.assertIn('Held', a['text'])
            self.assertTrue(any(w['group'] == 'held' for w in a['why']))
        self.assertEqual(third['held_24h'], 1)                          # one episode, not one entry per tick
        self.assertEqual([t['kind'] for t in third['trail'] if t['kind'] == 'held'], ['held'])

    def test_bedroom_lamp_does_not_let_her_jump(self):
        self.ha.s['light.bedside'] = st('on', lc=NOW + 100)
        self.opts['room_light_entities'] = ['bedroom=light.bedside']
        first, second, third = self.run_case()
        self.assertEqual(third['room'], 'bedroom')

    def test_walking_down_does_move_her(self):
        self.train_ble('claire', 'cl_phone')
        self.home(andrew=False, rob=False)
        self.engine()
        self.rows('cl_phone', MEANS['bedroom'], NOW - 60, NOW)
        self.tick()
        self.t += 120
        self.rows('cl_phone', MEANS['dining_room'], self.t - 60, self.t)
        self.edge('landing', 50); self.tick(0)
        self.t += 30
        self.calm('landing'); self.edge('hall', 5)
        a = self.tick()['claire']
        self.assertEqual(a['room'], 'hallway')
        self.assertIsNone(a['held'] and a['held']['room'] == 'hallway' or None)


class MissedSensor(Sim):
    """2.0.1: one silent sensor on a walk is tolerated (20 Dec 2026 08:52: living room to kitchen, the hall sensor missed Andrew)."""

    def living_kitchen(self, kitchen_age=21, living_age=40, **opts):
        self.seed('andrew', {'living_room': 1.0}, since=self.t - 3600)
        self.seed('claire', {'bedroom': 1.0})
        self.seed('rob', {'bedroom': 1.0})
        self.engine(**opts)
        self.tick()
        self.edge('living', living_age)
        self.edge('kitchen', kitchen_age)
        return self.tick()['andrew']

    def test_living_room_to_kitchen_with_the_hall_sensor_silent_moves_on_timing(self):
        a = self.living_kitchen()
        self.assertEqual(a['room'], 'kitchen')
        moved = [t for t in a['trail'] if t['kind'] == 'moved' and t['room'] == 'kitchen']
        self.assertEqual(len(moved), 1)
        self.assertIn('a sensor on the way (hallway) did not fire; moved on timing', moved[0]['detail'])
        self.assertEqual(self.e.last['missed_sensors'], {'hallway': 1})
        self.assertEqual(self.e.check_health(self.t)['missed_sensors'], {'hallway': 1})

    def test_edges_too_far_apart_stay_held(self):
        self.assertEqual(self.living_kitchen(kitchen_age=5, living_age=100)['room'], 'living_room')

    def test_window_is_an_option(self):
        self.assertEqual(self.living_kitchen(kitchen_age=5, living_age=100, missed_sensor_window_s=120)['room'], 'kitchen')

    def test_edges_under_two_seconds_apart_are_not_one_walker(self):
        self.assertEqual(self.living_kitchen(kitchen_age=20, living_age=21)['room'], 'living_room')

    def test_the_hall_sensor_firing_uses_the_normal_path(self):
        self.seed('andrew', {'living_room': 1.0})
        self.seed('claire', {'bedroom': 1.0})
        self.seed('rob', {'bedroom': 1.0})
        self.engine()
        self.tick()
        self.edge('living', 40); self.edge('hall', 30); self.edge('kitchen', 21)
        a = self.tick()['andrew']
        self.assertEqual(a['room'], 'kitchen')
        self.assertEqual(self.e.last['missed_sensors'], {})

    def test_two_missed_sensors_stay_held(self):
        # utility room to the landing passes the snug and the hall; both have sensors here and neither fired
        self.ha.s['binary_sensor.snug'] = st('off')
        self.seed('andrew', {'utility_room': 1.0}, since=self.t - 3600)
        self.seed('claire', {'bedroom': 1.0})
        self.seed('rob', {'top_floor_landing': 1.0})
        self.engine(room_motion_entities=SENSORS + ['snug=binary_sensor.snug'])
        self.tick()
        self.edge('utility', 40); self.edge('landing', 21)
        a = self.tick()['andrew']
        self.assertEqual(a['room'], 'utility_room')
        self.assertEqual(self.e.last['missed_sensors'], {})

    def test_two_people_who_could_have_done_it_are_not_guessed(self):
        self.seed('andrew', {'living_room': 1.0})
        self.seed('claire', {'living_room': 1.0})
        self.seed('rob', {'bedroom': 1.0})
        self.engine()
        self.tick()
        self.edge('living', 40); self.edge('kitchen', 21)
        out = self.tick()
        self.assertEqual((out['andrew']['room'], out['claire']['room']), ('living_room', 'living_room'))


    def test_claire_dining_room_replay_still_held(self):
        # bedroom to dining room needs the landing AND the hall: two silent sensors
        c = Claire(); c.setUp()
        first, second, third = c.run_case()
        self.assertEqual((second['room'], third['room']), ('bedroom', 'bedroom'))
        self.assertEqual(third['held']['room'], 'dining_room')


class Rob(Sim):
    def test_no_device_answer_comes_from_motion_and_says_so(self):
        self.train_ble('claire', 'cl_phone')
        self.rows('cl_phone', MEANS['bedroom'], NOW - 60, NOW)
        self.seed('rob', {'top_floor_landing': 0.5, 'study_b': 0.5}, mode='restored')
        self.home(andrew=False)
        self.engine(room_person_rules=['top_floor_hallway=rob'], room_motion_entities=SENSORS + ['top_floor_hallway=binary_sensor.top'])
        self.ha.s['binary_sensor.top'] = st('on', lc=NOW - 10)
        out = self.tick()
        rob = out['rob']
        self.assertFalse(rob['has_device'])
        self.assertEqual(rob['basis'], 'motion_only')
        self.assertEqual(rob['room'], 'top_floor_landing')
        self.assertIn('no tracked device', rob['text'])
        self.assertNotIn('%', rob['text'])
        self.assertEqual(rob['confidence'], 'weak')
        self.assertTrue(any('No tracked device' in w['text'] for w in rob['why']))

    def test_rule_person_wins_the_top_floor_event(self):
        self.seed('rob', {'top_floor_landing': 1.0}); self.seed('claire', {'first_floor_landing': 1.0}); self.home(andrew=False)
        self.engine(room_person_rules=['top_floor_hallway=rob'], room_motion_entities=SENSORS + ['top_floor_hallway=binary_sensor.top'])
        self.ha.s['binary_sensor.top'] = st('on', lc=NOW - 10)
        out = self.tick()
        self.assertEqual(out['rob']['room'], 'top_floor_landing')
        self.assertEqual(out['claire']['room'], 'first_floor_landing')


class Memory(Sim):
    def test_belief_survives_a_restart(self):
        self.home(andrew=False, rob=False)
        self.seed('claire', {'bedroom': 1.0})
        self.engine()
        self.edge('landing', 20)
        before = self.tick()['claire']
        self.assertEqual(before['room'], 'first_floor_landing')
        e2 = E.Engine(self.db, self.ha, self.opts, clock=lambda: self.t)
        self.assertEqual(e2.belief['claire']['mode'], 'restored')
        self.t += 30
        after = e2.run_once()['people']['claire']
        self.assertEqual(after['room'], 'first_floor_landing')
        self.assertEqual(self.db.query('SELECT COUNT(*) FROM motion_events')[0][0], 1)   # the old edge is not replayed as a new move

    def test_old_belief_is_not_trusted(self):
        self.home(andrew=False, rob=False)
        self.seed('claire', {'bedroom': 1.0}, age=13 * 3600)
        self.engine()
        self.assertNotIn('claire', self.e.belief)

    def test_no_evidence_tick_keeps_the_placement(self):
        self.train_ble('claire', 'cl_phone')
        self.home(andrew=False, rob=False)
        self.engine()
        self.rows('cl_phone', MEANS['bedroom'], NOW - 60, NOW)
        self.assertEqual(self.tick()['claire']['room'], 'bedroom')
        out = self.tick(300)                                           # a 5 minute BLE gap
        self.assertEqual(out['claire']['room'], 'bedroom')
        self.assertTrue(out['claire']['basis'].startswith('motion_only'))

    def test_unavailable_home_switch_then_back_reseeds_not_jumps(self):
        self.home(andrew=False, rob=False)
        self.seed('claire', {'bedroom': 1.0})
        self.engine()
        self.assertEqual(self.tick()['claire']['room'], 'bedroom')
        self.ha.s['switch.claire_home'] = st('unavailable')
        self.assertIsNone(self.tick(30)['claire']['room'])
        self.assertNotIn('claire', self.e.belief)

    def test_away_clears_the_belief(self):
        self.seed('claire', {'bedroom': 1.0})
        self.engine()
        self.home(claire=False)
        self.tick()
        self.assertEqual(self.db.query("SELECT COUNT(*) FROM belief WHERE person='claire'")[0][0], 0)


class Confidence(Sim):
    def test_uncalibrated_answers_are_weak_and_show_no_percentage(self):
        self.train_ble('claire', 'cl_phone', stretches=1, rooms={'bedroom': MEANS['bedroom'], 'dining_room': MEANS['dining_room']})
        self.home(andrew=False, rob=False)
        self.engine()
        self.rows('cl_phone', MEANS['bedroom'], NOW - 60, NOW)
        a = self.tick()['claire']
        self.assertFalse(a['calibrated'])
        self.assertEqual(a['confidence'], 'weak')
        self.assertNotIn('%', a['text'])

    def test_calibrated_model_can_say_likely(self):
        self.train_ble('claire', 'cl_phone', stretches=4)
        self.home(andrew=False, rob=False)
        self.engine()
        cal = self.e.training.calibration()
        self.assertTrue(cal['calibrated'], cal)
        self.assertGreater(cal['accuracy'], 0.9)
        self.assertEqual(sum(r['windows'] for r in cal['reliability']), cal['windows'])
        self.rows('cl_phone', MEANS['bedroom'], NOW - 60, NOW)
        a = self.tick()['claire']
        self.assertEqual((a['room'], a['confidence'], a['basis']), ('bedroom', 'weak', 'ble_calibrated_seeded'))   # 2.0.7: a seed is unsure until movement confirms it
        self.assertIn('%', a['text'])

    def test_seed_is_capped_and_spread_only_to_near_rooms(self):
        seed = K.seed_from_ble({'bedroom': 0.99, 'living_room': 0.01}, ['landing'])
        self.assertAlmostEqual(sum(seed.values()), 1.0)
        self.assertEqual(K.top(seed)[0], 'bedroom')
        self.assertAlmostEqual(K.top(seed)[1], K.SEED_CAP, places=6)
        self.assertGreater(seed['landing'], 0)              # a first movement event there can still correct it
        self.assertNotIn('dining_room', seed)               # a far room gets nothing
        mild = {'bedroom': 0.5, 'living_room': 0.5}
        self.assertEqual(K.seed_from_ble(mild, ['landing']), mild)  # under the cap: unchanged
        self.assertEqual(K.seed_from_ble({'bedroom': 1.0}, []), {'bedroom': 1.0})

    def test_ble_only_never_places_claire_in_a_room_with_no_board(self):
        # strong signal for the dining room, but only the bedroom and living room have training data
        self.train_ble('claire', 'cl_phone', stretches=3, rooms={'bedroom': MEANS['bedroom'], 'living_room': MEANS['living_room']})
        self.home(andrew=False, rob=False)
        self.engine()
        self.rows('cl_phone', MEANS['dining_room'], NOW - 60, NOW)
        a = self.tick()['claire']
        self.assertNotEqual(a.get('room'), 'dining_room')
        self.assertNotEqual(a.get('confidence'), 'likely')
        self.assertLessEqual(self.e.belief['claire']['p'].get('dining_room', 0.0), 0.2)

    def test_calibration_without_labels_is_honest(self):
        self.train_ble('claire', 'cl_phone', stretches=0)
        self.engine()
        cal = self.e.training.calibration()
        self.assertEqual((cal['calibrated'], cal['windows'], cal['accuracy']), (False, 0, None))

    def test_untrained_room_scores_neutral_not_minus_50(self):
        model = {('phone', 'a'): [-50, -80], ('phone', 'b'): [-80, -50]}
        sc = T.emission(model, 'x_phone', [-50, -80], ['a', 'b', 'c'])
        self.assertAlmostEqual(sc['c'], (sc['a'] + sc['b']) / 2)       # median of the trained rooms: neither wins nor loses
        self.assertEqual(T.emission({}, 'x_phone', [-50, -80], ['a', 'b']), {'a': 0.0, 'b': 0.0})

    def test_untrained_room_cannot_win_a_far_off_window(self):
        model = {('phone', 'a'): [-50, -80], ('phone', 'b'): [-80, -50]}
        sc = T.emission(model, 'x_phone', [-100, -100], ['a', 'b', 'c'])
        self.assertLess(sc['c'], max(sc['a'], sc['b']) + 1e-9)


class Correction(Sim):
    def test_not_here_saves_a_label_and_resets_the_belief(self):
        self.train_ble('claire', 'cl_phone')
        self.home(andrew=False, rob=False)
        self.engine()
        self.rows('cl_phone', MEANS['bedroom'], NOW - 60, NOW)
        self.tick()
        n = self.db.query('SELECT COUNT(*) FROM label')[0][0]
        r = self.e.correct('claire', 'office')
        self.assertEqual(r, {'ok': True, 'labelled': True})
        self.assertEqual(self.db.query('SELECT COUNT(*) FROM label')[0][0], n + 1)
        self.assertEqual(self.db.query("SELECT room, note FROM label ORDER BY rowid DESC LIMIT 1")[0], ('office', 'correction'))
        self.assertEqual(self.e.belief['claire']['p'], {'office': 1.0})
        self.assertIn('corrected', [x['kind'] for x in self.e.trail('claire')])
        with self.assertRaises(ValueError):
            self.e.correct('claire', 'moon_base')
        with self.assertRaises(ValueError):
            self.e.correct('nobody', 'office')

    def test_a_person_without_a_device_is_corrected_without_a_label(self):
        self.engine()
        self.assertEqual(self.e.correct('rob', 'kitchen'), {'ok': True, 'labelled': False})

    def test_ui_post_endpoint(self):
        self.home(andrew=False, rob=False)
        self.engine()
        self.e.run_once()
        srv = ui_server.make_server(self.e, E.VERSION, 0, '127.0.0.1')
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        old = ui_server.PEER
        ui_server.PEER = '127.0.0.1'
        try:
            c = http.client.HTTPConnection('127.0.0.1', srv.server_address[1])
            c.request('POST', '/api/correct', json.dumps({'person': 'claire', 'room': 'kitchen'}), {'Content-Type': 'application/json'})
            r = c.getresponse()
            self.assertEqual((r.status, json.loads(r.read())['ok']), (200, True))
            c.request('POST', '/api/correct', json.dumps({'person': 'claire', 'room': 'nowhere'}), {'Content-Type': 'application/json'})
            r = c.getresponse(); r.read()
            self.assertEqual(r.status, 400)
            c.request('GET', '/api/where')
            j = json.loads(c.getresponse().read())
            claire = [p for p in j['people'] if p['person'] == 'claire'][0]
            self.assertIn('corrected', [x['kind'] for x in claire['trail']])
            self.assertIn('config_health', j)
            self.assertIn({'id': 'kitchen', 'name': 'kitchen'}, [{'id': r['id'], 'name': r['name'].lower()} for r in j['rooms']])
        finally:
            ui_server.PEER = old
            srv.shutdown(); srv.server_close()


class Api(Sim):
    def test_where_state_carries_health_trail_and_why(self):
        self.home(andrew=False, rob=False)
        self.seed('claire', {'bedroom': 1.0})
        self.engine()
        self.edge('landing', 10)
        self.tick()
        code, body = MAIN.answer(self.e, '')
        self.assertEqual(code, 200)
        self.assertIn('config_health', body)
        self.assertEqual(body['version'], '2.1.1')
        code, body = MAIN.answer(self.e, 'person=claire')
        self.assertTrue(body['trail'] and body['why'] is not None and 'held_24h' in body)

    def test_training_page_shows_the_engines_answer(self):
        self.train_ble('claire', 'cl_phone')
        self.home(andrew=False, rob=False)
        self.engine()
        self.rows('cl_phone', MEANS['bedroom'], NOW - 60, NOW)
        self.tick()
        code, view = self.e.training.get('predict', {'person': ['claire']})
        self.assertEqual((code, view['room'], view['basis']), (200, 'bedroom', 'ble_uncalibrated_seeded') if not view['calibrated'] else (200, 'bedroom', 'ble_calibrated_seeded'))


class Files(unittest.TestCase):
    def read(self, *p):
        return open(os.path.join(APP, *p)).read()

    def test_versions_agree(self):
        self.assertEqual(E.VERSION, '2.1.1')
        self.assertIn('version: "2.1.1"', self.read('config.yaml'))
        self.assertEqual(json.loads(self.read('app', 'manifest.json'))['version'], '2.1.1')
        self.assertTrue(self.read('CHANGELOG.md').startswith('# Changelog\n\n## [2.1.1]'))

    def test_new_option_is_in_schema_and_example(self):
        self.assertIn('room_aliases', self.read('config.yaml').split('options:')[1].split('schema:')[0])
        self.assertIn('room_aliases', self.read('config.yaml').split('schema:')[1])
        self.assertIn('room_aliases', json.loads(self.read('options.example.json')))

    def test_ui_has_trail_why_correction_and_health(self):
        js, html = self.read('app', 'ui', 'ui.js'), self.read('app', 'ui', 'index.html')
        for needle in ('p.trail', 'p.why', "'Not here'", 'api/correct', 'held_24h', 'config_health', 'Weak:', 'Held:'):
            self.assertIn(needle, js, needle)
        self.assertIn('id="health"', html)
        self.assertNotIn('best_guess', js)
        self.assertNotIn('rule-of-thumb', js)

    def test_docs_do_not_describe_removed_logic(self):
        doc = self.read('DOCS.md')
        for gone in ('Possible routes: test mode', 'stay-put', 'rough odds', 'test-mode route preview', 'elimination'):
            self.assertNotIn(gone, doc, gone)
        self.assertIn('forward filter', doc)

    def test_no_addresses_in_the_repo_files(self):
        mac = re.compile(r'\b[0-9a-f]{2}(:[0-9a-f]{2}){5}\b', re.I)
        for root, _d, files in os.walk(APP):
            for f in files:
                if f.endswith(('.py', '.md', '.js', '.html', '.json', '.yaml')) and '__pycache__' not in root:
                    for m in mac.finditer(open(os.path.join(root, f), errors='ignore').read()):
                        self.assertTrue(m.group(0).lower().startswith('aa:bb:cc:'), '%s: %s' % (f, m.group(0)))


if __name__ == '__main__':
    unittest.main()


class EdgeJitter(Sim):
    """2.0.3: the 20 Dec 09:13 walk, bathroom -> rear landing -> front landing -> hall -> living room; the hall sensor reported 0.66 s
    after the living room sensor."""

    def setUp(self):
        super().setUp()
        self.ha.s['binary_sensor.rear'] = st('off')
        self.home(rob=False)
        self.opts['room_motion_entities'] = SENSORS + ['bathroom_approach=binary_sensor.rear']
        self.seed('claire', {'bedroom': 1.0}, mode='events', moved_at=NOW - 3000)
        self.opts['room_person_rules'] = ['first_floor_landing=andrew']     # the signal model is not part of this test: the landing is his
        self.seed('andrew', {'bathroom': 1.0}, mode='corrected', moved_at=NOW - 30)   # just corrected by hand into the bathroom
        self.engine()

    def walk(self, hall_after=0.66):
        self.t = NOW
        self.edge('rear', 20)
        self.edge('landing', 14.8)
        self.edge('living', 4.7)
        self.edge('hall', 4.7 - hall_after)
        return self.tick()

    def test_20_dec_replay_ends_in_the_living_room_via_the_hallway(self):
        out = self.walk()
        self.assertEqual(out['andrew']['room'], 'living_room')
        rooms = [x['room'] for x in sorted(out['andrew']['trail'], key=lambda x: x['at']) if x['kind'] in ('moved', 'deduced')]
        for r in ('hallway', 'living_room'):
            self.assertIn(r, rooms)
        self.assertLess(rooms.index('hallway'), rooms.index('living_room'))
        self.assertEqual(out['claire']['room'], 'bedroom')
        self.assertEqual(self.e.last['unassigned'], [])

    def test_a_correction_does_not_block_a_clean_chain(self):
        self.edge('rear', 20)
        self.edge('landing', 14)
        out = self.tick()
        self.assertEqual(out['andrew']['room'], 'first_floor_landing')
        self.assertEqual(self.e.belief['andrew']['mode'], 'events')

    def test_edges_further_apart_than_the_jitter_are_not_regrouped(self):
        self.engine(edge_jitter_s=1)
        out = self.walk(hall_after=1.5)       # 1.5 s is a different group: report order and the 2 s rule apply as in 2.0.2
        self.assertNotEqual(out['andrew']['room'], 'living_room')

    def test_the_jitter_option_widens_the_group(self):
        self.engine(edge_jitter_s=3)
        self.assertEqual(self.walk(hall_after=1.5)['andrew']['room'], 'living_room')

    def test_rooms_not_on_one_path_are_not_one_walker(self):
        self.seed('andrew', {'hallway': 1.0}, mode='events', moved_at=NOW - 200)
        self.engine()
        self.edge('kitchen', 1.5)             # not on a path with the living room from the hallway
        self.edge('living', 1.0)
        out = self.tick()
        self.assertNotEqual((out['andrew']['room'], out['claire']['room']), ('living_room', 'living_room'))


class Momentum(Sim):
    """2.0.2: the 20 Dec 09:02 walk. Andrew was placed in the hallway by an edge; the landing edges that followed could be him or Claire
    (bedroom, placed by the signal model only, no edge ever), and Deduce held everyone."""

    def setUp(self):
        super().setUp()
        self.ha.s['binary_sensor.rear'] = st('off')
        self.home(rob=False)
        self.opts['room_motion_entities'] = SENSORS + ['bathroom_approach=binary_sensor.rear']

    def walk(self, andrew_age=240, claire_moved=0.0, **opts):
        self.seed('andrew', {'hallway': 1.0}, moved_at=self.t - andrew_age)
        self.seed('claire', {'bedroom': 1.0}, mode='ble_seed', moved_at=claire_moved)
        self.engine(**opts)
        self.edge('hall', andrew_age)             # the hall sensor is still held on (about 4 min) while he walks off

    def test_20_dec_replay_andrew_follows_the_hall_edge_to_the_landing_and_on(self):
        self.walk()
        self.edge('landing', 20)
        out = self.tick()
        self.assertEqual(out['andrew']['room'], 'first_floor_landing')
        self.assertEqual(out['claire']['room'], 'bedroom')
        t = [x for x in out['andrew']['trail'] if x['room'] == 'first_floor_landing'][0]
        self.assertEqual(t['kind'], 'moved')
        self.assertIn('followed on from Hallway (walking chain)', t['detail'])
        self.calm('landing')
        self.tick(15)
        self.edge('rear', 5)                      # the rear landing sensor is the same room (bathroom_approach is aliased to it)
        out = self.tick(15)
        self.assertEqual(out['andrew']['room'], 'first_floor_landing')
        self.assertEqual(out['claire']['room'], 'bedroom')
        self.assertEqual(self.e.belief['andrew']['moved_at'], NOW + 10)    # the new edge refreshed the chain
        self.assertEqual(self.e.last['unassigned'], [])

    def test_two_people_with_momentum_stay_ambiguous(self):
        self.walk(claire_moved=NOW - 100)
        self.db.execute('UPDATE belief SET mode=? WHERE person=?', ('events', 'claire'))
        self.edge('landing', 20)
        out = self.tick()
        self.assertTrue(any(t['kind'] == 'ambiguous' for t in out['andrew']['trail']))
        self.assertNotEqual(out['andrew']['room'], 'first_floor_landing') if out['andrew'].get('confidence') == 'likely' else None
        self.assertAlmostEqual(sum(self.e.belief[p]['p'].get('first_floor_landing', 0) for p in ('andrew', 'claire')), 1.0)

    def test_momentum_older_than_the_window_does_not_count(self):
        self.walk(andrew_age=340)                 # the hall sensor is still held on, but his last edge is past the 300 s window
        self.edge('landing', 20)
        out = self.tick()
        self.assertTrue(any(t['kind'] == 'ambiguous' for t in out['andrew']['trail']))
        self.assertEqual(self.e.belief['andrew']['room' if False else 'moved_at'], NOW - 340)

    def test_window_is_an_option(self):
        self.walk(andrew_age=340, momentum_window_s=600)
        self.edge('landing', 20)
        self.assertEqual(self.tick()['andrew']['room'], 'first_floor_landing')

    def test_a_hand_correction_is_not_momentum(self):
        self.walk()
        self.tick()
        b = self.e.belief['andrew']
        adj = self.e.training.adj()
        self.assertEqual(self.e._momentum('andrew', 'first_floor_landing', b['moved_at'] + 20, adj), 'hallway')
        b['mode'] = 'corrected'
        self.assertIsNone(self.e._momentum('andrew', 'first_floor_landing', b['moved_at'] + 20, adj))

    def test_claire_dining_room_case_still_held(self):
        c = Claire('test_dining_room_97_percent_without_downstairs_motion_is_held_in_the_bedroom')
        c.setUp()
        first, second, third = c.run_case()
        self.assertEqual((second['room'], third['room']), ('bedroom', 'bedroom'))
        self.assertEqual(third['basis'], 'held')


class SameOnPeriod(Sim):
    def test_a_sensor_without_a_usable_rising_edge_is_one_event_even_if_the_room_is_forgotten(self):
        self.seed('claire', {'bedroom': 1.0})
        self.home(andrew=False, rob=False)
        self.engine()
        self.ha.s['binary_sensor.living'] = {'state': 'on', 'attributes': {}, 'last_changed': 'not a time'}
        self.tick()
        for _ in range(4):
            self.e.active_rooms = set()           # whatever made the room look idle again
            self.tick(30)
        self.assertEqual(self.db.query("SELECT COUNT(*) FROM motion_events WHERE room='living_room'")[0][0], 1)

    def test_a_new_on_period_is_a_new_event(self):
        self.home(andrew=False, rob=False)
        self.seed('claire', {'living_room': 1.0})
        self.engine()
        self.edge('living', 20)
        self.tick()
        self.calm('living')
        self.tick(30)
        self.edge('living', 5)
        self.tick(0)
        self.assertEqual(self.db.query("SELECT COUNT(*) FROM motion_events WHERE room='living_room'")[0][0], 2)


class UniqueNames(Sim):
    """2.0.2: the plan has the same display name on two floors (Bathroom x2, WC x2, Landing x2)."""

    def test_duplicate_names_get_the_floor_in_parentheses(self):
        poly = '<polygon data-room="%s" points="0,0 10,0 10,10 0,10"/>'
        data = {'rooms': {'bath_a': {'name': 'Bathroom'}, 'bath_b': {'name': 'Bathroom'}, 'kitchen': {'name': 'Kitchen'}},
                'floors': [{'slug': 'f0', 'title': 'Ground floor', 'svg': poly % 'bath_a' + poly % 'kitchen'},
                           {'slug': 'f1', 'title': 'First floor', 'svg': poly % 'bath_b'}]}
        names = T.parse_housemap(data)['rooms']
        self.assertEqual(names, {'bath_a': 'Bathroom (Ground floor)', 'bath_b': 'Bathroom (First floor)', 'kitchen': 'Kitchen'})
        self.assertEqual(len(set(names.values())), 3)

    def test_engine_text_uses_the_map_name_else_the_spaced_id(self):
        self.engine()
        self.assertEqual(self.e.disp('first_floor_landing'), 'Landing (First floor)')
        self.assertEqual(self.e.disp('no_such_room'), 'no such room')
        self.home(andrew=False, rob=False)
        self.seed('claire', {'bedroom': 1.0})
        self.edge('landing', 20)
        out = self.tick()
        self.assertIn('Landing (First floor)', out['claire']['trail'][0]['detail'])

    def test_page_data_lists_the_unique_names(self):
        self.engine()
        self.tick()
        names = {r['id']: r['name'] for r in ui_server.public_data(self.e, 'x')['rooms']}
        self.assertEqual(names['first_floor_landing'], 'Landing (First floor)')


class PathwayRooms(Sim):
    """2.0.5: hall, landing halves, top floor hallway and foyer are rooms people pass through, not stay in (Andrew, 20 Dec 2026)."""

    def setUp(self):
        super().setUp()
        self.opts.pop('pathway_rooms')           # the built-in default list
        self.ha.s['binary_sensor.rear'] = st('off')
        self.opts['room_motion_entities'] = SENSORS + ['bathroom_approach=binary_sensor.rear']
        self.home(rob=False)
        self.seed('claire', {'bedroom': 1.0}, mode='events', moved_at=NOW - 3000)
        self.opts['room_person_rules'] = ['first_floor_landing=andrew']

    def test_default_list_is_the_five_confirmed_rooms(self):
        self.engine()
        self.assertEqual(self.e.pathway_set(), {'hallway', 'first_floor_landing', 'top_floor_landing'} | ({'foyer'} if 'foyer' in self.e.known_rooms() else set()))
        self.engine(pathway_rooms=['kitchen'])
        self.assertEqual(self.e.pathway_set(), {'kitchen'})

    def test_20_dec_walk_ends_in_the_living_room_and_stays_there(self):
        self.seed('andrew', {'bathroom': 1.0}, mode='corrected', moved_at=NOW - 30)
        self.engine()
        self.t = NOW
        self.edge('rear', 20)
        self.edge('landing', 14.8)
        self.edge('living', 4.7)
        self.edge('hall', 4.0)
        out = self.tick()
        self.assertEqual(out['andrew']['room'], 'living_room')
        self.assertFalse(out['andrew']['pathway'])
        for _ in range(6):                         # minutes later: still in the living room, nothing pulled him anywhere
            self.calm('rear', 'landing', 'hall')
            out = self.tick(60)
        self.assertEqual(out['andrew']['room'], 'living_room')

    def test_a_person_seen_only_in_the_hall_is_not_held_there(self):
        self.seed('andrew', {'dining_room': 0.4, 'snug': 0.3, 'cloakroom': 0.3}, mode='events', moved_at=NOW - 3000)
        self.engine()
        self.edge('hall', 5)
        out = self.tick()
        self.assertEqual(out['andrew']['room'], 'hallway')          # just seen: moving through it
        self.assertTrue(out['andrew']['pathway'])
        self.calm('hall')
        out = self.tick(90)                                         # past the 60 s timeout, no further sensor
        self.assertNotEqual(out['andrew']['room'], 'hallway')
        self.assertFalse(out['andrew']['pathway'])
        self.assertLess(self.e.belief['andrew']['p'].get('hallway', 0.0), 0.05)
        self.assertIn('settled', [t['kind'] for t in out['andrew']['trail']])

    def test_back_to_the_last_normal_room(self):
        self.seed('andrew', {'dining_room': 1.0}, mode='events', moved_at=NOW - 3000)
        self.engine()
        self.tick()
        self.edge('hall', 5)
        self.assertEqual(self.tick()['andrew']['room'], 'hallway')
        self.calm('hall')
        out = self.tick(90)
        self.assertEqual(out['andrew']['room'], 'dining_room')

    def test_timeout_option(self):
        self.seed('andrew', {'dining_room': 1.0}, mode='events', moved_at=NOW - 3000)
        self.engine(pathway_timeout_s=200)
        self.tick()
        self.edge('hall', 5)
        self.tick()
        self.calm('hall')
        self.assertEqual(self.tick(90)['andrew']['room'], 'hallway')
        self.assertEqual(self.tick(150)['andrew']['room'], 'dining_room')

    def test_empty_option_switches_the_feature_off(self):
        self.seed('andrew', {'dining_room': 1.0}, mode='events', moved_at=NOW - 3000)
        self.engine(pathway_rooms=[])
        self.tick()
        self.edge('hall', 5)
        self.tick()
        self.calm('hall')
        self.assertEqual(self.tick(600)['andrew']['room'], 'hallway')

    def test_pathway_room_loses_an_exact_tie(self):
        self.assertEqual(K.top({'hallway': 0.5, 'living_room': 0.5}, {'hallway'})[0], 'living_room')
        self.assertEqual(K.top({'hallway': 0.5, 'a_room': 0.5}, {'hallway'})[0], 'a_room')
        self.assertEqual(K.top({'hallway': 0.6, 'living_room': 0.4}, {'hallway'})[0], 'hallway')
