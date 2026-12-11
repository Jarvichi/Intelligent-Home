import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / 'app'))
import house, json
PLAN = house.valid_plan(json.load(open(pathlib.Path(__file__).resolve().parent.parent / 'app' / 'floorplan.default.json')))


def test_floor_payload_places_rooms():
    heating = {'rooms': [{'id': 'climate.snug_thermostat', 'current': 19.5, 'target': 20, 'status': 'ok'},
                         {'id': 'climate.garage_volkswagen_climate_control', 'current': 5, 'target': None, 'status': 'ok'}]}
    where = {'people': [{'person': 'Alex Smith', 'home': True, 'room': 'snug', 'confidence': 'medium'},
                        {'person': 'Sam', 'home': False, 'room': 'robs_room'}, {'person': 'Kim', 'home': True, 'room': None}]}
    batt = {'forecast': [{'name': 'Door sensor', 'area': 'Utility Room', 'pct': 10, 'due': True}, {'name': 'Fine', 'area': 'Kitchen', 'due': False}]}
    out = house.floor_payload(heating, where, batt, None, None, PLAN)
    assert out['rooms']['snug']['temp'] == 19.5 and out['rooms']['snug']['people'][0]['name'].startswith('Alex')
    assert out['rooms']['utility_room']['batteries'][0]['name'] == 'Door sensor'
    assert 'robs_room' not in out['rooms'] and 'kitchen' not in out['rooms']
    assert out['people_home'] == 2 and out['people_placed'] == 1


def test_floor_payload_empty():
    assert house.floor_payload(None, None, None, None, None, PLAN) ['rooms'] == {} and not house.floor_payload(None, None, None, None, None, PLAN)['available']


def test_snug_temperature_from_twinguard():
    out = house.floor_payload(None, None, None, {'sensor.twinguard_temperature': {'state': '22.4', 'attributes': {}}}, None, PLAN)
    assert out['rooms']['snug']['temp'] == 22.4 and out['rooms']['snug']['status'] is None


def test_climate_matched_by_area():
    heating = {'rooms': [{'id': 'climate.radiator_thermostat', 'current': 17.3, 'target': 21, 'status': 'heating'}]}
    out = house.floor_payload(heating, None, None, None, {'climate.radiator_thermostat': 'Robs Room'}, PLAN)
    assert out['rooms']['robs_room']['temp'] == 17.3


def test_floor_overlay_details():
    by_id = {
        'person.alex_smith': {'state': 'home', 'attributes': {'friendly_name': 'Alex Smith', 'entity_picture': '/api/image/serve/abc/512x512'}},
        'input_boolean.snug_fire_lit': {'state': 'on', 'attributes': {}},
        'binary_sensor.hall_motion': {'state': 'on', 'attributes': {'device_class': 'motion'}},
        'binary_sensor.kitchen_window': {'state': 'on', 'attributes': {'device_class': 'window', 'friendly_name': 'Kitchen window'}},
        'lock.front': {'state': 'unlocked', 'attributes': {'friendly_name': 'Front door'}},
        'binary_sensor.garage_t_roc_doors_open': {'state': 'on', 'attributes': {'device_class': 'door'}},
    }
    areas = {'binary_sensor.hall_motion': 'Hallway', 'binary_sensor.kitchen_window': 'Kitchen', 'lock.front': 'Foyer', 'binary_sensor.garage_t_roc_doors_open': 'Kitchen'}
    where = {'people': [{'person': 'Alex', 'home': True, 'room': 'snug', 'confidence': 'high'}]}
    batt = {'forecast': [{'name': 'Door sensor', 'area': 'Utility Room', 'pct': 10, 'due': True, 'change': '2026-12-29', 'days_to_change': 18}]}
    heating = {'rooms': [{'id': 'climate.dining_room_underfloor', 'current': 17.0, 'target': 20, 'status': 'cold', 'heating': True},
                         {'id': 'climate.hallway_thermostat', 'current': 22.5, 'target': 20, 'status': 'ok'}]}
    out = house.floor_payload(heating, where, batt, by_id, areas, PLAN)
    r = out['rooms']
    assert r['snug']['fire'] and r['snug']['people'][0]['picture'] == 'api/avatar/alex_smith'
    assert r['hallway']['motion'] and r['hallway']['heat'] == 'hot'
    assert r['dining_room']['heat'] == 'cold' and r['dining_room']['heating']
    assert r['kitchen']['openings'] == [{'name': 'Kitchen window', 'kind': 'window', 'open': True, 'unlocked': False}]
    assert r['foyer']['openings'][0]['unlocked']
    texts = ' | '.join(n['text'] for n in out['notes'])
    assert 'Door sensor battery is 10%; change it by Tue 29 Dec.' in texts and 'Kitchen window is open.' in texts and 'Front door is unlocked.' in texts
    assert 't_roc' not in texts.lower()


def test_heat_class_without_target():
    assert house._heat_class(16, None) == 'cold' and house._heat_class(21, None) == 'warm' and house._heat_class(25, None) == 'hot'
    assert house.avatar_path({'person.x': {'attributes': {'entity_picture': '/local/a.png'}}}, 'x') is None


def test_plan_validation_and_override():
    good = json.dumps(PLAN)
    assert house.load_plan(lambda: good, lambda: 'nope')['floors']
    assert house.load_plan(lambda: '{bad json', lambda: good)['floors']            # broken override falls back to the default
    assert house.load_plan(lambda: '{"floors": [], "rooms": {}}', lambda: good)['floors']
    assert house.load_plan(lambda: (_ for _ in ()).throw(OSError()), lambda: good)['floors']
    assert house.load_plan(lambda: '[]', lambda: '[]') is None


def test_explicit_entities_in_plan():
    plan = {'floors': [{'slug': 'g', 'title': 'G', 'svg': '<svg/>'}], 'rooms': {'den': {'name': 'Den', 'areas': ['Games room'],
            'entities': {'temperature': 'sensor.den_t', 'fire': 'input_boolean.den_fire', 'motion': ['binary_sensor.den_pir'],
                         'openings': [{'entity': 'binary_sensor.den_door', 'kind': 'door'}]}}}}
    by_id = {'sensor.den_t': {'state': '21', 'attributes': {}}, 'input_boolean.den_fire': {'state': 'on', 'attributes': {}},
             'binary_sensor.den_pir': {'state': 'on', 'attributes': {'device_class': 'motion'}},
             'binary_sensor.den_door': {'state': 'on', 'attributes': {'device_class': 'door', 'friendly_name': 'Den door'}}}
    out = house.floor_payload(None, {'people': [{'person': 'Sam', 'home': True, 'room': 'Games room'}]}, None, by_id, None, plan)
    d = out['rooms']['den']
    assert d['temp'] == 21 and d['fire'] and d['motion'] and d['people'][0]['name'] == 'Sam' and d['openings'][0]['open']
    assert out['plan']['rooms']['den']['name'] == 'Den'
