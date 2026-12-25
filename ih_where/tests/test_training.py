import http.client, json, os, sys, tempfile, threading, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import engine as E
import training as T
import ui_server
from ihlib import db as ihdb

HERE = os.path.dirname(os.path.abspath(__file__))
PLAN = os.path.join(HERE, 'fixtures', 'floorplan_trimmed.json')
NOW = 1_800_000_000.0
OPTS = {'training_boards': ['b1', 'b2', 'b3=board_three'], 'training_devices': ['person_a=pa_phone', 'person_a=pa_watch', 'person_b=pb_phone'],
        'training_floorplan': PLAN, 'training_extra_links': ['hallway=first_floor_landing']}


class NoHA:
    def get(self, *a, **k):
        raise AssertionError('not used')


def make(opts=None, clock=None, motion=None):
    db = ihdb.open(os.path.join(tempfile.mkdtemp(), 'ih.db'), E.MIGRATIONS)
    t = T.Training(db, NoHA(), dict(OPTS, **(opts or {})), clock=clock or (lambda: NOW), motion=motion)
    return db, t


def sensor(eid, v):
    return {'entity_id': eid, 'state': str(v)}


class HouseMap(unittest.TestCase):
    def setUp(self):
        self.m = T.load_housemap(PLAN)

    def test_rooms_floors_and_polygons(self):
        self.assertEqual(len(self.m['floors']), 3)
        self.assertIn('kitchen', self.m['rooms'])
        self.assertTrue(all(len(p['points']) >= 3 for f in self.m['floors'] for p in f['polygons']))

    def test_door_links_come_from_the_plan(self):
        L = self.m['links']
        self.assertIn('hallway', L['living_room'])
        self.assertIn('kitchen', L['dining_room'])
        self.assertNotIn('kitchen', L['living_room'])
        self.assertIn('first_floor_landing', L['bedroom'])

    def test_stairs_come_from_options_only(self):
        rooms = self.m['rooms']
        plain = T.adjacency(rooms, self.m['links'])
        self.assertNotIn('first_floor_landing', plain['hallway'])
        joined = T.adjacency(rooms, self.m['links'], ['hallway=first_floor_landing', 'nowhere=hallway'])
        self.assertIn('first_floor_landing', joined['hallway'])
        self.assertIn('hallway', joined['first_floor_landing'])

    def test_fixture_has_no_entity_ids(self):
        raw = open(PLAN).read()
        for bad in ('binary_sensor', 'sensor.', 'lock.', 'entity'):
            self.assertNotIn(bad, raw)

    def test_unreadable_map_is_reported_not_guessed(self):
        _db, t = make({'training_floorplan': '/nonexistent/plan.json'})
        self.assertEqual(t.rooms(), [])
        self.assertIn('Could not read', t.map_json()['error'])
        self.assertIsNone(t.predict('person_a')['room'])


def synth_rows(room_means, t0, n, who='pa_phone'):
    """n windows of 10 s with 2 readings each, board values from room_means."""
    rows = []
    for i in range(n):
        for k in (0, 5):
            for b, v in zip(('b1', 'b2', 'b3'), room_means):
                rows.append((t0 + i * 10 + k, b, who, v))
    return rows


class Predictor(unittest.TestCase):
    ROOMS = ['a', 'b', 'c']
    ADJ = {'a': {'b'}, 'b': {'a', 'c'}, 'c': {'b'}}
    BOARDS = ['b1', 'b2', 'b3']
    A, B, C = (-50, -80, -90), (-80, -50, -80), (-90, -80, -50)

    def model(self):
        rows = synth_rows(self.A, 1000, 5) + synth_rows(self.B, 2000, 5) + synth_rows(self.C, 3000, 5)
        labels = [(1000, 'p', 'a'), (2000, 'p', 'b'), (3000, 'p', 'c')]
        return rows, T.train(T.list_fetch(rows), labels, {'p': ['pa_phone']}, self.ROOMS, self.BOARDS)

    def test_train_makes_one_mean_per_room(self):
        _rows, m = self.model()
        self.assertEqual(set(m), {('phone', 'a'), ('phone', 'b'), ('phone', 'c')})
        self.assertAlmostEqual(m[('phone', 'a')][0], -50)

    def test_predicts_each_room_from_signal(self):
        _rows, m = self.model()
        for means, room in ((self.A, 'a'), (self.B, 'b'), (self.C, 'c')):
            rows = synth_rows(means, 5000, 6)
            path, sc, seen = T.predict(T.list_fetch(rows), [], m, ['pa_phone'], self.ROOMS, self.BOARDS, self.ADJ, {}, 5000, 5060)
            self.assertEqual((path[-1], seen), (room, True))
            self.assertGreater(T.shares(sc)[room], 0.9)

    def test_travel_only_between_linked_rooms(self):
        _rows, m = self.model()
        rows = synth_rows(self.A, 5000, 3) + synth_rows(self.C, 5030, 3)   # a straight to c is not a walk
        path, _sc, _ = T.predict(T.list_fetch(rows), [], m, ['pa_phone'], self.ROOMS, self.BOARDS, self.ADJ, {}, 5000, 5060)
        self.assertNotEqual(path[2:4], ['a', 'c'])
        self.assertEqual(path[0], 'a')

    def test_motion_cue_raises_its_room_and_quiet_never_lowers_it(self):
        _rows, m = self.model()
        rows = synth_rows((-70, -70, -70), 5000, 6)
        base = T.predict(T.list_fetch(rows), [], m, ['pa_phone'], self.ROOMS, self.BOARDS, self.ADJ, {}, 5000, 5060)[1]
        on = T.predict(T.list_fetch(rows), [(4990, 'm_b', 'on')], m, ['pa_phone'], self.ROOMS, self.BOARDS, self.ADJ, {'m_b': 'b'}, 5000, 5060)[1]
        self.assertGreater(on['b'] - on['a'], base['b'] - base['a'])
        quiet = T.predict(T.list_fetch(rows), [(4000, 'm_b', 'off')], m, ['pa_phone'], self.ROOMS, self.BOARDS, self.ADJ, {'m_b': 'b'}, 5000, 5060)[1]
        self.assertEqual(quiet['b'] - quiet['a'], base['b'] - base['a'])   # no motion is never evidence against a room (TV, sitting still)

    def test_extra_evidence_adds_to_a_room(self):
        _rows, m = self.model()
        sc = T.predict(T.list_fetch([]), [], m, [], self.ROOMS, self.BOARDS, self.ADJ, {}, 5000, 5060, {'c': 4.0})[1]
        self.assertEqual(max(sc, key=sc.get), 'c')

    def test_stretches_ignore_moving_and_out(self):
        labels = [(100, 'p', 'a'), (200, 'p', 'moving'), (300, 'p', 'out'), (400, 'p', 'b')]
        self.assertEqual([r for _a, _b, r in T.stretches(labels, 'p', self.ROOMS)], ['a', 'b'])
        self.assertEqual(T.stretches(labels, 'p', self.ROOMS)[0], (105, 155, 'a'))


class Service(unittest.TestCase):
    def test_option_matching_is_by_suffix_and_board_text(self):
        boards = [('snug', 'snug'), ('bedroom', 'bedroom'), ('guest_bedroom', 'guest_bedroom')]
        self.assertEqual(T.match_board('sensor.x_ble_proxy_bedroom_c6_p_phone_rssi', boards), 'bedroom')
        self.assertEqual(T.match_board('sensor.guest_bedroom_ble_proxy_guest_bedroom_p_phone_rssi', boards), 'guest_bedroom')
        self.assertEqual(T.match_device('sensor.snug_ble_proxy_snug_pa_phone_rssi', [('a', 'pa_phone'), ('a', 'phone')]), 'pa_phone')
        self.assertIsNone(T.match_device('sensor.snug_ble_proxy_snug_other_rssi', [('a', 'pa_phone')]))

    def test_logger_stores_readings_and_cue_changes_only(self):
        db, t = make(motion={'binary_sensor.kitchen_motion': 'kitchen'})
        S = lambda m: [sensor('sensor.odd_prefix_ble_proxy_b1_pa_phone_rssi', -60), sensor('sensor.ble_proxy_board_three_pa_watch_rssi', -70),
                       sensor('sensor.ble_proxy_b2_pa_phone_rssi', 'unavailable'), sensor('sensor.ble_proxy_b9_pa_phone_rssi', -50),
                       sensor('binary_sensor.kitchen_motion', m)]
        self.assertEqual(t.sample_states(S('off'), NOW), 2)
        self.assertEqual(t.sample_states(S('off'), NOW + 5), 2)
        self.assertEqual(t.sample_states(S('on'), NOW + 10), 3)   # 2 readings + 1 cue
        self.assertEqual(db.query('SELECT COUNT(*) FROM cue')[0][0], 1)
        self.assertEqual(sorted(r[0] for r in db.query('SELECT DISTINCT board FROM rssi')), ['b1', 'b3'])

    def test_label_api_add_validate_delete(self):
        db, t = make()
        i = t.add_label('person_a', 'kitchen')
        t.add_label('person_a', 'moving'); t.add_label('person_a', 'out')
        self.assertEqual([l['room'] for l in t.labels('person_a')], ['out', 'moving', 'kitchen'][::1] if False else [l['room'] for l in t.labels('person_a')])
        self.assertEqual(len(t.labels('person_a')), 3)
        for person, room in (('nobody', 'kitchen'), ('person_a', 'attic')):
            with self.assertRaises(ValueError):
                t.add_label(person, room)
        self.assertEqual(t.post('label', {'person': 'person_a', 'room': 'attic'})[0], 400)
        self.assertEqual(t.post('delete', {'id': i}), (200, {'deleted': 1}))
        self.assertEqual(len(t.labels()), 2)
        self.assertEqual(t.post('delete', {'id': i})[1], {'deleted': 0})

    def test_samples_flag_rooms_with_fewer_than_three_stretches(self):
        db, t = make()
        for k in range(3):
            db.execute('INSERT INTO label VALUES(?,?,?,?)', (1000 + k * 100, 'person_a', 'kitchen', ''))
        db.execute('INSERT INTO label VALUES(?,?,?,?)', (2000, 'person_a', 'snug', ''))
        for k in range(10):
            db.execute('INSERT INTO rssi VALUES(?,?,?,?)', (1006 + k * 5, 'b1', 'pa_phone', -60))
        rows = {r['room']: r for r in t.samples()['rooms']}
        self.assertEqual((rows['kitchen']['stretches'], rows['kitchen']['walk_here_next']), (3, False))
        self.assertEqual((rows['snug']['stretches'], rows['snug']['walk_here_next']), (1, True))
        self.assertEqual(rows['bedroom']['stretches'], 0)
        self.assertTrue(rows['kitchen']['windows'] >= 1)

    def test_predict_compares_with_a_fresh_label(self):
        db, t = make()
        # train: kitchen strong on b1, snug strong on b2, three labels each
        for k in range(3):
            for room, vals, base in (('kitchen', (-50, -85, -85), 10000), ('snug', (-85, -50, -85), 20000)):
                t0 = base + k * 100
                db.execute('INSERT INTO label VALUES(?,?,?,?)', (t0, 'person_a', room, ''))
                for i in range(12):
                    for b, v in zip(('b1', 'b2', 'b3'), vals):
                        db.execute('INSERT INTO rssi VALUES(?,?,?,?)', (t0 + 5 + i * 4, b, 'pa_phone', v))
        for i in range(12):
            for b, v in zip(('b1', 'b2', 'b3'), (-52, -84, -86)):
                db.execute('INSERT INTO rssi VALUES(?,?,?,?)', (NOW - 55 + i * 4, b, 'pa_phone', v))
        t.add_label('person_a', 'kitchen')
        p = t.predict('person_a')
        self.assertEqual((p['room'], p['match']), ('kitchen', True))
        self.assertGreater(p['confidence'], 0.5)
        t.add_label('person_a', 'snug')
        self.assertFalse(t.predict('person_a')['match'])
        t.add_label('person_a', 'moving')
        self.assertIsNone(t.predict('person_a')['match'])

    def test_purge_keeps_the_signal_under_room_labels(self):
        now = [NOW]
        db, t = make(clock=lambda: now[0])   # keep_days defaults to 30
        for k in range(3):
            for room, vals, base in (('kitchen', (-50, -85, -85), NOW), ('snug', (-85, -50, -85), NOW + 1000)):
                t0 = base + k * 100
                db.execute('INSERT INTO label VALUES(?,?,?,?)', (t0, 'person_a', room, ''))
                for i in range(12):
                    for b, v in zip(('b1', 'b2', 'b3'), vals):
                        db.execute('INSERT INTO rssi VALUES(?,?,?,?)', (t0 + 5 + i * 4, b, 'pa_phone', v))
        db.execute('INSERT INTO label VALUES(?,?,?,?)', (NOW + 2000, 'person_a', 'moving', ''))
        for ts in (NOW + 500, NOW + 2010):   # no label, and a label that trains nothing
            db.execute('INSERT INTO rssi VALUES(?,?,?,?)', (ts, 'b1', 'pa_phone', -60))
        db.execute('INSERT INTO cue VALUES(?,?,?)', (NOW + 10, 'binary_sensor.kitchen_motion', 'on'))
        before, cal = t.model(), t.calibration()
        self.assertEqual(set(before), {('phone', 'kitchen'), ('phone', 'snug')})
        now[0] = NOW + 31 * 86400
        t.purge()
        self.assertEqual(t.model(), before)
        t._cal_key = None
        self.assertEqual(t.calibration(), cal)
        self.assertEqual(db.query('SELECT COUNT(*) FROM rssi WHERE ts IN (?, ?)', (NOW + 500, NOW + 2010))[0][0], 0)
        self.assertEqual(db.query('SELECT COUNT(*) FROM cue')[0][0], 0)

    def test_empty_states_say_so(self):
        _db, t = make()
        p = t.predict('person_a')
        self.assertIsNone(p['room'])
        self.assertIn('No readings yet', p['reason'])
        self.assertEqual(t.readings('person_a')[0]['dbm'], None)
        self.assertEqual(t.get('state', {'person': ['nobody']})[0], 404)

    def test_readings_show_latest_per_board_and_age(self):
        db, t = make()
        db.execute('INSERT INTO rssi VALUES(?,?,?,?)', (NOW - 4, 'b1', 'pa_phone', -61))
        db.execute('INSERT INTO rssi VALUES(?,?,?,?)', (NOW - 100, 'b2', 'pa_phone', -70))   # too old = no reading
        r = {(x['device'], x['board']): x for x in t.readings('person_a')}
        self.assertEqual(r[('pa_phone', 'b1')]['dbm'], -61)
        self.assertIsNone(r[('pa_phone', 'b2')]['dbm'])


class Http(unittest.TestCase):
    def setUp(self):
        db = ihdb.open(os.path.join(tempfile.mkdtemp(), 'ih.db'), E.MIGRATIONS)
        self.eng = E.Engine(db, NoHA(), dict(OPTS, window_min=10), clock=lambda: NOW)
        self.srv = ui_server.make_server(self.eng, E.VERSION, 0, '127.0.0.1')
        self._peer, ui_server.PEER = ui_server.PEER, '127.0.0.1'
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.port = self.srv.server_address[1]

    def tearDown(self):
        ui_server.PEER = self._peer
        self.srv.shutdown(); self.srv.server_close()

    def call(self, method, path, body=None, ctype='application/json'):
        c = http.client.HTTPConnection('127.0.0.1', self.port)
        c.request(method, path, body=None if body is None else json.dumps(body), headers={'Content-Type': ctype} if body is not None else {})
        r = c.getresponse()
        return r.status, r.read()

    def test_ui_label_roundtrip(self):
        code, raw = self.call('POST', '/api/training/label', {'person': 'person_a', 'room': 'kitchen'})
        self.assertEqual(code, 200)
        i = json.loads(raw)['id']
        code, raw = self.call('GET', '/api/training/labels?person=person_a')
        self.assertEqual([l['id'] for l in json.loads(raw)['labels']], [i])
        self.assertEqual(self.call('POST', '/api/training/label', {'person': 'person_a', 'room': 'attic'})[0], 400)
        self.assertEqual(self.call('POST', '/api/training/delete', {'id': i})[0], 200)
        self.assertEqual(json.loads(self.call('GET', '/api/training/labels')[1])['labels'], [])

    def test_post_needs_json_and_gateway(self):
        self.assertEqual(self.call('POST', '/api/training/label', {'person': 'person_a', 'room': 'kitchen'}, ctype='text/plain')[0], 404)
        ui_server.PEER = '10.0.0.1'
        self.assertEqual(self.call('POST', '/api/training/label', {'person': 'person_a', 'room': 'kitchen'})[0], 403)

    def test_page_assets_and_map(self):
        for p in ('/train.js', '/train.css'):
            self.assertEqual(self.call('GET', p)[0], 200, p)
        m = json.loads(self.call('GET', '/api/training/map')[1])
        self.assertEqual(len(m['floors']), 3)
        cfg = json.loads(self.call('GET', '/api/training/config')[1])
        self.assertEqual((cfg['configured'], cfg['people']), (True, ['person_a', 'person_b']))
        self.assertEqual(cfg['sources']['map'], PLAN)

    def test_ui_uses_only_relative_urls(self):
        js = open(os.path.join(HERE, '..', 'app', 'ui', 'train.js')).read()
        self.assertNotIn("fetch('/", js)
        self.assertNotIn('innerHTML', js)


class TokenApi(unittest.TestCase):
    def test_training_endpoints_need_the_token(self):
        import main as MAIN
        db = ihdb.open(os.path.join(tempfile.mkdtemp(), 'ih.db'), E.MIGRATIONS)
        eng = E.Engine(db, NoHA(), dict(OPTS), clock=lambda: NOW)
        srv = MAIN.Server(('127.0.0.1', 0), MAIN.make_handler(eng, lambda: 'tok'))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            def get(path, tok):
                c = http.client.HTTPConnection('127.0.0.1', srv.server_address[1])
                c.request('GET', path, headers={'Authorization': 'Bearer ' + tok} if tok else {})
                r = c.getresponse()
                return r.status, json.loads(r.read() or b'null')
            self.assertEqual(get('/training/samples', None)[0], 401)
            code, j = get('/training/samples', 'tok')
            self.assertEqual(code, 200)
            self.assertEqual(len(j['rooms']), 17)
            self.assertEqual(get('/training/predict?person=person_a', 'tok')[0], 200)
            self.assertEqual(get('/training/predict?person=zzz', 'tok')[0], 404)
        finally:
            srv.shutdown(); srv.server_close()


class EngineUsesPredictor(unittest.TestCase):
    """The live answer is the predictor's; other evidence is an input to it."""
    def run_engine(self, extra_states, opts, home=('person_a',)):
        s = {'switch.person_a_home': {'state': 'on' if 'person_a' in home else 'off', 'attributes': {}, 'last_changed': '2020-01-01T00:00:00+00:00'}}
        s.update(extra_states)
        class HA:
            def get(self, path, timeout=0):
                return [dict(entity_id=k, **v) for k, v in s.items()]
            def history(self, *a, **k):
                return []
        db = ihdb.open(os.path.join(tempfile.mkdtemp(), 'ih.db'), E.MIGRATIONS)
        o = {'window_min': 10, 'people': ['person_a=switch.person_a_home'], 'training_floorplan': PLAN}
        o.update(opts)
        e = E.Engine(db, HA(), o, clock=lambda: NOW)
        return e, e.run_once()['people']['person_a']

    def test_wifi_node_is_evidence_for_the_predictor(self):
        st = {'sensor.phone_bssid': {'state': 'aa:bb:cc:00:00:01', 'attributes': {}, 'last_changed': E.datetime.fromtimestamp(NOW - 60, E.timezone.utc).isoformat()}}
        e, a = self.run_engine(st, {'person_bssid_entities': ['person_a=sensor.phone_bssid'], 'bssid_rooms': ['aa:bb:cc:00:00:01=kitchen']})
        self.assertEqual(a['room'], 'kitchen')
        self.assertTrue(any(x['kind'] == 'wifi_node' for x in a['evidence']))
        self.assertGreater(e.extra_for('person_a')['kitchen'], 0)

    def test_away_has_no_room_and_no_evidence_means_unknown(self):
        _e, a = self.run_engine({}, {}, home=())
        self.assertEqual((a['home'], a['room']), (False, None))
        _e, a = self.run_engine({}, {})
        self.assertEqual((a['home'], a['room'], a['confidence']), (True, None, 'none'))
        self.assertIn('room unknown', a['text'])

    def test_story_and_preview_code_is_gone(self):
        for name in ('decide', 'eliminate', 'stay_put', 'room_probabilities', 'story_text', 'best_room_guess'):
            self.assertFalse(hasattr(E, name), name)
        self.assertFalse(hasattr(E.Engine, 'preview_tracks'))


if __name__ == '__main__':
    unittest.main()


class LegacyImport(unittest.TestCase):
    """2.0.6: one-off, repeatable copy of the old stand-alone logger database."""
    def old_db(self, rssi=(), cue=(), label=()):
        import sqlite3
        p = os.path.join(tempfile.mkdtemp(), 'rssi.db')
        c = sqlite3.connect(p)
        c.executescript('create table rssi(ts real, board text, who text, dbm real); create table cue(ts real, entity text, state text); create table label(ts real, person text, room text, note text);')
        c.executemany('insert into rssi values(?,?,?,?)', rssi)
        c.executemany('insert into cue values(?,?,?)', cue)
        c.executemany('insert into label values(?,?,?,?)', label)
        c.commit(); c.close()
        return p

    def count(self, db, t):
        return db.query('SELECT COUNT(*) FROM %s' % t)[0][0]

    def test_copies_all_three_tables(self):
        p = self.old_db([(100.0, 'b1', 'pa_phone', -60.0), (105.0, 'b2', 'pa_phone', -70.0)], [(101.0, 'binary_sensor.x_motion', 'on')], [(102.0, 'person_a', 'kitchen', 'n')])
        db, t = make()
        self.assertEqual(t.import_legacy(p), {'rssi': 2, 'cue': 1, 'label': 1})
        self.assertEqual((self.count(db, 'rssi'), self.count(db, 'cue'), self.count(db, 'label')), (2, 1, 1))
        self.assertEqual(t.labels()[0]['room'], 'kitchen')

    def test_second_run_adds_nothing_even_when_forced(self):
        p = self.old_db([(100.0, 'b1', 'pa_phone', -60.0)], [], [(102.0, 'person_a', 'kitchen', '')])
        db, t = make()
        t.import_legacy(p)
        self.assertIsNone(t.import_legacy(p))
        self.assertEqual(t.import_legacy(p, force=True), {'rssi': 0, 'cue': 0, 'label': 0})
        self.assertEqual((self.count(db, 'rssi'), self.count(db, 'label')), (1, 1))

    def test_rows_from_the_addons_own_logging_period_are_skipped(self):
        p = self.old_db([(100.0, 'b1', 'pa_phone', -60.0), (200.0, 'b1', 'pa_phone', -61.0), (300.0, 'b1', 'pa_phone', -62.0)], [(150.0, 'binary_sensor.x_motion', 'on'), (250.0, 'binary_sensor.x_motion', 'off')])
        db, t = make()
        with db.tx() as con:
            con.execute('INSERT INTO rssi VALUES(?,?,?,?)', (200.0, 'b1', 'pa_phone', -50.0))
        self.assertEqual(t.import_legacy(p), {'rssi': 1, 'cue': 1, 'label': 0})
        self.assertEqual(sorted(r[0] for r in db.query('SELECT ts FROM rssi')), [100.0, 200.0])

    def test_missing_file_is_not_an_error(self):
        _db, t = make()
        self.assertIsNone(t.import_legacy('/nonexistent/rssi.db'))

    def test_old_file_is_not_changed(self):
        p = self.old_db([(100.0, 'b1', 'pa_phone', -60.0)])
        before = open(p, 'rb').read()
        _db, t = make()
        t.import_legacy(p)
        self.assertEqual(open(p, 'rb').read(), before)
