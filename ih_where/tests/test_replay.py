import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_training import make, NOW
import replay as R
import training as T

BASE = 1_799_000_000   # a multiple of 10
DAY = 86400


def seed(db, with_wrong_room=False):
    """Three labelled stretches per room (kitchen strong on b1, snug on b2), then a test label for each."""
    t = BASE
    for k in range(3):
        for room, vals in (('kitchen', (-50, -85, -85)), ('snug', (-85, -50, -85))):
            db.execute('INSERT INTO label VALUES(?,?,?,?)', (t, 'person_a', room, ''))
            for i in range(12):
                for b, v in zip(('b1', 'b2', 'b3'), vals):
                    db.execute('INSERT INTO rssi VALUES(?,?,?,?)', (t + 5 + i * 4, b, 'pa_phone', v))
            t += 100
    return t


class Pure(unittest.TestCase):
    def test_slot_length_caps_the_number_of_points(self):
        self.assertEqual(R.slot_len(0, 3600), 10)
        self.assertEqual(R.slot_len(0, 86400), 220)
        self.assertLessEqual((86400 // R.slot_len(0, 86400)) + 1, R.MAX_SLOTS + 1)
        self.assertEqual(R.slot_len(0, 3600) % T.STEP, 0)

    def test_label_at_uses_settled_stretches(self):
        st = [(105, 155, 'kitchen'), (205, 255, 'snug')]
        self.assertIsNone(R.label_at(st, 104))
        self.assertEqual(R.label_at(st, 105), 'kitchen')
        self.assertIsNone(R.label_at(st, 155))
        self.assertEqual(R.label_at(st, 210), 'snug')

    def test_score_counts_missing_guess_as_a_miss(self):
        self.assertEqual(R.score([('a', 'a'), ('b', 'a'), (None, 'a'), ('c', 'c')]), {'windows': 4, 'matched': 2, 'score': 0.5})
        self.assertEqual(R.score([]), {'windows': 0, 'matched': 0, 'score': None})


class Service(unittest.TestCase):
    def test_replay_returns_signal_labels_cues_and_matches(self):
        db, t = make()
        end = seed(db)
        db.execute('INSERT INTO label VALUES(?,?,?,?)', (end, 'person_a', 'kitchen', ''))
        for i in range(15):
            for b, v in zip(('b1', 'b2', 'b3'), (-52, -84, -86)):
                db.execute('INSERT INTO rssi VALUES(?,?,?,?)', (end + 5 + i * 4, b, 'pa_phone', v))
        db.execute('INSERT INTO cue VALUES(?,?,?)', (end + 20, 'binary_sensor.kitchen_door', 'on'))
        r = t.replay('person_a', end - 10, end + 70)
        self.assertEqual(r['slot_s'], 10)
        pts = {p['t']: p for p in r['points']}
        self.assertEqual(pts[end + 10]['label'], 'kitchen')
        self.assertEqual(pts[end + 10]['pred'], 'kitchen')
        self.assertTrue(pts[end + 10]['match'])
        self.assertEqual(pts[end + 10]['dbm']['b1'], -52.0)
        self.assertIsNone(pts[end - 10]['match'] if pts[end - 10]['label'] is None else 0)
        self.assertEqual(r['score']['score'], 1.0)
        self.assertEqual(r['cues'], [[end + 20, 'binary_sensor.kitchen_door', 'on']])
        self.assertEqual(r['labels'], [{'ts': end, 'room': 'kitchen'}])

    def test_wrong_guess_is_a_mismatch(self):
        db, t = make()
        end = seed(db)
        db.execute('INSERT INTO label VALUES(?,?,?,?)', (end, 'person_a', 'snug', ''))   # says snug while the signal says kitchen
        for i in range(12):
            for b, v in zip(('b1', 'b2', 'b3'), (-52, -84, -86)):
                db.execute('INSERT INTO rssi VALUES(?,?,?,?)', (end + 5 + i * 4, b, 'pa_phone', v))
        r = t.replay('person_a', end, end + 60)
        self.assertEqual(r['score']['matched'], 0)
        self.assertTrue(r['score']['windows'] >= 4)
        self.assertTrue(all(p['match'] is False for p in r['points'] if p['label']))

    def test_query_range_only_returns_rows_inside_it(self):
        db, t = make()
        end = seed(db)
        db.execute('INSERT INTO cue VALUES(?,?,?)', (end - 5000, 'binary_sensor.old_door', 'on'))
        db.execute('INSERT INTO cue VALUES(?,?,?)', (end + 500, 'binary_sensor.late_door', 'on'))
        r = t.replay('person_a', end, end + 100)
        self.assertEqual(r['cues'], [])
        self.assertEqual(r['to'] - r['from'], 100)
        self.assertEqual(len(r['points']), 10)

    def test_a_long_range_is_thinned_and_capped(self):
        db, t = make()
        r = t.replay('person_a', BASE, BASE + 30 * DAY)
        self.assertLessEqual(len(r['points']), R.MAX_SLOTS + 1)
        self.assertEqual(r['to'] - r['from'], 7 * DAY)

    def test_day_scores_group_by_day_and_offset(self):
        db, t = make()
        end = seed(db)
        days = t.replay_days('person_a', 0)['days']
        self.assertEqual(len(days), 1)
        self.assertEqual(days[0]['labels'], 6)
        self.assertEqual(days[0]['score'], 1.0)    # trained on these very windows: documented self-test
        self.assertEqual(days[0]['to'] - days[0]['from'], DAY)
        shifted = t.replay_days('person_a', 600)['days']       # 10 h east of UTC may move the date but not the length
        self.assertEqual(shifted[0]['to'] - shifted[0]['from'], DAY)
        self.assertEqual(shifted[0]['from'] % DAY, (-600 * 60) % DAY)

    def test_api_routes_and_errors(self):
        db, t = make()
        seed(db)
        self.assertEqual(t.get('replay', {'person': ['nobody']})[0], 404)
        self.assertEqual(t.get('replay', {'person': ['person_a'], 'from': ['x']})[0], 400)
        self.assertEqual(t.get('replay', {'person': ['person_a'], 'from': ['10'], 'to': ['5']})[0], 400)
        code, body = t.get('replay', {'person': ['person_a'], 'from': [str(BASE)], 'to': [str(BASE + 100)]})
        self.assertEqual(code, 200)
        self.assertIn('points', body)
        code, body = t.get('replay_days', {'person': ['person_a']})
        self.assertEqual((code, len(body['days'])), (200, 1))

    def test_say_where_i_am_writes_a_label_that_replay_shows(self):
        db, t = make()
        self.assertEqual(t.post('label', {'person': 'person_a', 'room': 'kitchen'})[0], 200)
        r = t.replay('person_a', NOW - 60, NOW + 60)
        self.assertEqual(r['labels'], [{'ts': NOW, 'room': 'kitchen'}])


class Assets(unittest.TestCase):
    def test_replay_assets_are_served_and_tab_is_in_the_page(self):
        import ui_server
        for a in ('/replay.js', '/replay.css'):
            self.assertIn(a, ui_server.ASSETS)
            self.assertTrue((ui_server.ROOT / ui_server.ASSETS[a]).exists())
        html = (ui_server.ROOT / 'index.html').read_text()
        self.assertIn('id="tab-replay"', html)
        self.assertIn('replay.js', html)


if __name__ == '__main__':
    unittest.main()
