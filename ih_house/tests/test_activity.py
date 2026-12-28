import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import house
import ui_server


def st(eid, state, **attrs):
    return {'entity_id': eid, 'state': state, 'attributes': attrs}


PLAN = {'floors': [{'slug': 'g', 'title': 'Ground floor', 'svg': '<svg><polygon data-room="hallway"/><polygon data-room="kitchen"/></svg>'},
                   {'slug': 't', 'title': 'Top floor', 'svg': "<svg><polygon data-room='top_floor_landing'/></svg>"}],
        'rooms': {'hallway': {'name': 'Hallway', 'areas': ['Hall']}, 'kitchen': {'name': 'Kitchen'}, 'top_floor_landing': {'name': 'Landing', 'areas': []}}}
STATES = house.index_states([
    st('sensor.motion_recency_hall', 'recent'), st('sensor.motion_recency_kitchen', 'idle'), st('sensor.motion_recency_top_floor', 'unavailable'),
    st('sensor.activity_hall', '2'), st('sensor.activity_hall_second', '3'), st('sensor.activity_kitchen', '9'),
    st('sensor.activity_top_floor', 'unknown'), st('sensor.activity_steps', '4000', unit_of_measurement='steps'),
    st('binary_sensor.k_motion', 'on', device_class='motion'), st('binary_sensor.k_door', 'on', device_class='door', friendly_name='Back door'),
    st('binary_sensor.fridge_door', 'on', device_class='door'), st('binary_sensor.k_door_2', 'off', device_class='door', friendly_name='Back door'),
])
AREAS = {'binary_sensor.k_motion': 'Kitchen', 'binary_sensor.k_door': 'Kitchen', 'binary_sensor.fridge_door': 'Kitchen', 'binary_sensor.k_door_2': 'Kitchen'}


class ActivityTest(unittest.TestCase):
    def test_grouped_by_floor_and_ranked(self):
        a = house.activity_payload(STATES, AREAS, PLAN)
        self.assertEqual([f['title'] for f in a['floors']], ['Ground floor', 'Top floor'])
        ground = a['floors'][0]['rooms']
        self.assertEqual([(r['name'], r['count'], r['recency']) for r in ground], [('Kitchen', 9, 'idle'), ('Hallway', 5, 'recent')])
        self.assertEqual(ground[0]['doors'], [{'name': 'Back door', 'open': True}])
        self.assertTrue(ground[0]['now'])
        self.assertEqual(a['floors'][1]['rooms'][0], {'name': 'Landing', 'count': None, 'recency': None, 'now': False, 'doors': []})
        self.assertEqual((a['total'], a['now']), (14, ['Kitchen']))

    def test_no_plan_and_no_data(self):
        a = house.activity_payload(STATES)
        self.assertEqual([f['title'] for f in a['floors']], ['Other'])
        self.assertEqual(house.activity_payload({})['available'], False)

    def test_security_tab_has_it_and_kindle_does_not(self):
        out = house.build_all(STATES, None, __import__('datetime').date(2026, 1, 1), plan=PLAN)
        self.assertTrue(out['data']['security']['activity']['available'])
        kindle = ui_server.kindle_payload(out)
        self.assertNotIn('activity', kindle['data']['security'])
        self.assertEqual(set(kindle['data']['security']), {'available', 'locks', 'contacts', 'alarms', 'summary'})


if __name__ == '__main__':
    unittest.main()
