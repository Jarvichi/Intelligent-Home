import http.client, json, os, sys, tempfile, threading, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import engine as E
import main as MAIN
import ui_server
import training
from ihlib import db as ihdb

NOW = 1_800_000_000.0
W = 600


def setUpModule():
    training.DEFAULT_PLAN = '/nonexistent/floorplan.json'   # never read the real house map in tests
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












    def test_restart_last_changed_is_not_motion(self):
        s = states()
        s[E.ROOMS['kitchen']] = st('off', lc=NOW - 30)     # HA restart: off, changed 30 s ago, no 'on' in history
        e = self.eng(s, hist={E.ROOMS['kitchen']: [{'state': 'off', 'last_changed': iso(NOW - 30)}]})
        self.assertIsNone(e.run_once()['people']['person_a']['room'])





    def test_unavailable_sensor_is_no_signal(self):
        s = states()
        s[E.ROOMS['utility_room']] = st('unavailable', lc=NOW - 10)
        self.assertIsNone(self.eng(s).run_once()['people']['person_a']['room'])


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







    def test_stale_person_linked_room_is_ignored(self):
        s = states(home=('person_a', 'person_b'), extra={'sensor.phone_room': st('kitchen')})
        e = self.eng(s, opts={'person_room_entities': ['person_a=sensor.phone_room']})
        self.assertIsNone(e.run_once()['people']['person_a']['room'])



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




class MoveGate(unittest.TestCase):
    """A person cannot change room without movement on the way (Andrew 20 Dec 2026: Claire jumped to the dining room)."""
    PATH = {('bedroom', 'dining_room'): ['bedroom', 'landing', 'hall', 'dining_room'], ('bedroom', 'landing'): ['bedroom', 'landing']}

    def setUp(self):
        tmp = tempfile.mkdtemp()
        self.e = E.Engine(ihdb.open(os.path.join(tmp, 'ih.db'), E.MIGRATIONS), FakeHA(states()), {'window_min': 10}, clock=lambda: NOW)
        self.e.rooms = {'landing': 'x', 'hall': 'y', 'kitchen': 'z'}
        self.e.training.path = lambda a, b: self.PATH.get((a, b))

    def move(self, motion, new='dining_room', signals=None, ages=None):
        return self.e.can_move('p', 'bedroom', new, NOW, NOW - 300, signals or {}, ages or {}, motion)

    def test_far_room_without_motion_is_refused(self):
        self.assertFalse(self.move({}))

    def test_landing_motion_alone_does_not_reach_the_dining_room(self):
        self.assertFalse(self.move({'landing': 20.0}))

    def test_motion_along_the_whole_path_allows_it(self):
        self.assertTrue(self.move({'landing': 90.0, 'hall': 20.0}))

    def test_old_motion_before_placement_does_not_count(self):
        self.assertFalse(self.move({'landing': 900.0, 'hall': 900.0}))

    def test_unsensed_neighbour_needs_motion_in_the_old_room(self):
        self.e.rooms = {}
        self.assertFalse(self.move({}, 'landing'))
        self.assertTrue(self.move({'bedroom': 30.0}, 'landing'))

    def test_person_report_naming_the_room_allows_it(self):
        self.assertTrue(self.move({}, signals={'p': 'dining_room'}, ages={'p': 40}))

    def test_gate_holds_the_old_room_and_says_so(self):
        self.e.placed['p'] = ('bedroom', NOW - 300)
        res = {'room': 'dining_room', 'odds': [{'room': 'dining_room', 'p': 0.97}, {'room': 'bedroom', 'p': 0.02}]}
        self.assertEqual(self.e._gate('p', res, NOW, {}, {}, {}), 'dining_room')
        self.assertEqual(res['room'], 'bedroom')
        self.assertEqual(self.e.placed['p'][0], 'bedroom')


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

    def test_where_answers_with_the_room_model(self):
        self.eng.run_once()
        code, body = self.get('/where?person=person_a')
        a = json.loads(body)
        self.assertEqual((code, a['room']), (200, 'hall'))
        self.assertIn(a['confidence'], ('weak', 'likely'))
        self.assertTrue(any(e['kind'] == 'predictor' for e in a['evidence']))
        j = json.loads(self.get('/where')[1])
        self.assertNotIn('story', j); self.assertNotIn('preview', j)

    def test_no_result_yet(self):
        self.assertEqual(self.get('/where')[0], 503)

    def test_stale_result_is_not_served_as_current(self):
        self.eng.run_once()
        self.eng.clock = lambda: NOW + 91
        code, body = self.get('/where')
        self.assertEqual(code, 503)
        self.assertEqual(json.loads(body)['error'], 'location data is stale')
        self.assertTrue(ui_server.public_data(self.eng, E.VERSION)['stale'])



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








    def test_too_old_reading_ignored(self):
        self.assertIsNone(self.run_a(self.A1, age=7 * 3600)['room'])

    def test_other_person_and_away_not_placed(self):
        self.assertFalse(self.run_a(self.A1, home=('person_b',))['home'])




















if __name__ == '__main__':
    unittest.main()
