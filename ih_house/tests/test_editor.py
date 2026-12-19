"""Floor plan editor back end: the check, the dated backup, pruning, the pickers, and admin-only access."""
import copy
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import editor as E
import house
import ui_server as U

DEFAULT = json.load(open(os.path.join(os.path.dirname(__file__), '..', 'app', 'floorplan.default.json')))


class Check(unittest.TestCase):
    def test_default_plan_passes(self):
        self.assertEqual(E.check_plan(DEFAULT), (True, 'ok'))

    def test_refusals(self):
        bad = copy.deepcopy(DEFAULT); bad['floors'][0]['svg'] = '<svg><polygon'
        self.assertFalse(E.check_plan(bad)[0])
        bad = copy.deepcopy(DEFAULT); bad['floors'][0]['svg'] = bad['floors'][0]['svg'].replace('</svg>', '<script>x</script></svg>')
        self.assertIn('not allowed', E.check_plan(bad)[1])
        bad = copy.deepcopy(DEFAULT); bad['floors'][0]['svg'] = bad['floors'][0]['svg'].replace('<polygon ', '<polygon onclick="x()" ', 1)
        self.assertFalse(E.check_plan(bad)[0])
        bad = copy.deepcopy(DEFAULT); del bad['rooms']['kitchen']
        self.assertIn('kitchen', E.check_plan(bad)[1])
        bad = copy.deepcopy(DEFAULT); bad['floors'][0]['svg'] = bad['floors'][0]['svg'].replace('data-room="kitchen"', 'data-room="Kit chen"')
        self.assertFalse(E.check_plan(bad)[0])
        bad = copy.deepcopy(DEFAULT); bad['floors'][0]['svg'] = '<svg xmlns="http://www.w3.org/2000/svg"><polygon data-room="living_room" points="0,0 10,0"/></svg>'
        self.assertIn('three corners', E.check_plan(bad)[1])
        self.assertFalse(E.check_plan({'floors': [], 'rooms': {}})[0])
        dup = copy.deepcopy(DEFAULT); dup['floors'].append(copy.deepcopy(dup['floors'][0]))
        self.assertFalse(E.check_plan(dup)[0])


class Doorway(unittest.TestCase):
    def with_way(self, tag):
        plan = copy.deepcopy(DEFAULT); plan['floors'][0]['svg'] = plan['floors'][0]['svg'].replace('</svg>', tag + '</svg>')
        return plan

    def test_doorway_is_accepted(self):
        plan = self.with_way('<line data-doorway="doorway" x1="10" y1="20" x2="10" y2="60"/>')
        self.assertEqual(E.check_plan(plan), (True, 'ok'))
        self.assertIsNotNone(house.valid_plan(plan))

    def test_doorway_refusals(self):
        for tag in ('<line data-doorway="a" x1="1" y1="1" x2="1" y2="1"/>', '<line data-doorway="a" x1="x" y1="1" x2="5" y2="1"/>',
                    '<line data-doorway="A b" x1="1" y1="1" x2="5" y2="1"/>', '<line data-doorway="a" x1="1" y1="1"/>',
                    '<line data-doorway="a" x1="1" y1="1" x2="5" y2="1"/><line data-doorway="a" x1="1" y1="2" x2="5" y2="2"/>'):
            self.assertFalse(E.check_plan(self.with_way(tag))[0], tag)

    def test_doorway_saves_and_loads(self):
        plan = self.with_way('<line data-doorway="hall_arch" x1="10" y1="20" x2="10" y2="60"/>')
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'floorplan.json')
            self.assertTrue(E.save_plan(plan, path)[0])
            back = house.load_plan(lambda: open(path).read(), lambda: '{}')
            self.assertIn('data-doorway="hall_arch"', back['floors'][0]['svg'])

    def test_doorway_passes_through_house_api_untouched(self):
        plan = self.with_way('<line data-doorway="hall_arch" x1="10" y1="20" x2="10" y2="60"/>')
        out = house.floor_payload({}, {}, {}, None, None, plan)
        self.assertIn('data-doorway="hall_arch"', out['plan']['floors'][0]['svg'])

    def test_old_plans_unchanged(self):
        self.assertNotIn('data-doorway', json.dumps(DEFAULT))
        self.assertEqual(E.check_plan(DEFAULT), (True, 'ok'))


class Save(unittest.TestCase):
    def test_save_backup_prune_and_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'sub', 'floorplan.json')
            self.assertTrue(E.save_plan(DEFAULT, path, datetime(2026, 12, 1, 9, 0, 0))[0])
            self.assertEqual([n for n in os.listdir(os.path.dirname(path)) if '.bak-' in n], [])
            for i in range(1, 8):
                plan = copy.deepcopy(DEFAULT); plan['rooms']['kitchen']['name'] = 'K%d' % i
                self.assertTrue(E.save_plan(plan, path, datetime(2026, 12, 1, 9, i, 0))[0])
            names = sorted(n for n in os.listdir(os.path.dirname(path)) if '.bak-' in n)
            self.assertEqual(len(names), E.KEEP_BACKUPS)
            self.assertEqual(names[-1], 'floorplan.json.bak-20261201-090700')
            self.assertEqual(json.load(open(os.path.join(os.path.dirname(path), names[-1])))['rooms']['kitchen']['name'], 'K6')   # backup = the file before the last save
            self.assertEqual(house.load_plan(lambda: open(path).read(), lambda: '{}')['rooms']['kitchen']['name'], 'K7')
            self.assertEqual([n for n in os.listdir(os.path.dirname(path)) if n.startswith('.floorplan-')], [])

    def test_bad_plan_is_refused_and_file_untouched(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'floorplan.json'); open(path, 'w').write('{"keep": 1}')
            ok, msg = E.save_plan({'floors': [], 'rooms': {}}, path)
            self.assertFalse(ok)
            self.assertEqual(open(path).read(), '{"keep": 1}')
            self.assertEqual(os.listdir(d), ['floorplan.json'])

    def test_read_only_share_gives_message(self):
        ok, msg = E.save_plan(DEFAULT, '/proc/nope/floorplan.json')
        self.assertFalse(ok)
        self.assertIn('read-write', msg)


class Pickers(unittest.TestCase):
    def test_entity_lists(self):
        by = {'binary_sensor.hall_motion': {'attributes': {'device_class': 'motion', 'friendly_name': 'Hall motion'}},
              'binary_sensor.front_door': {'attributes': {'device_class': 'door'}},
              'binary_sensor.kitchen_window': {'attributes': {'device_class': 'window'}},
              'binary_sensor.smoke': {'attributes': {'device_class': 'smoke'}},
              'sensor.hall_temp': {'attributes': {'device_class': 'temperature'}},
              'sensor.power': {'attributes': {'device_class': 'power'}},
              'lock.front': {'attributes': {}}, 'climate.hall': {'attributes': {}},
              'climate.garage_volkswagen_climate_control': {'attributes': {}}}
        out = E.entity_lists(by)
        self.assertEqual([x['id'] for x in out['motion']], ['binary_sensor.hall_motion'])
        self.assertEqual(out['motion'][0]['name'], 'Hall motion')
        self.assertEqual([len(out[k]) for k in ('door', 'window', 'fire', 'temperature', 'lock', 'climate')], [1, 1, 1, 1, 1, 1])


class Access(unittest.TestCase):
    def test_editor_tab_is_admin_only(self):
        full = house.build_all({}, None, datetime(2026, 12, 1).date(), [])
        self.assertIn('editor', [t['slug'] for t in full['tabs']])
        self.assertNotIn('editor', [t['slug'] for t in U.payload_for(full, False)['tabs']])
        self.assertIn('editor', [t['slug'] for t in U.payload_for(full, True)['tabs']])


if __name__ == '__main__':
    unittest.main()
