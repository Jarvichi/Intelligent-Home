import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / 'app'))
import house, json
PLAN = house.valid_plan(json.load(open(pathlib.Path(__file__).resolve().parent.parent / 'app' / 'floorplan.default.json')))


def test_floor_payload_places_rooms():
    heating = {'rooms': [{'id': 'climate.living_room_thermostat', 'current': 19.5, 'target': 20, 'status': 'ok'},
                         {'id': 'climate.garage_volkswagen_climate_control', 'current': 5, 'target': None, 'status': 'ok'}]}
    where = {'people': [{'person': 'Alex Smith', 'home': True, 'room': 'living_room', 'confidence': 'medium'},
                        {'person': 'Sam', 'home': False, 'room': 'bedroom'}, {'person': 'Kim', 'home': True, 'room': None}]}
    batt = {'forecast': [{'name': 'Door sensor', 'area': 'Hallway', 'pct': 10, 'due': True}, {'name': 'Fine', 'area': 'Kitchen', 'due': False}]}
    out = house.floor_payload(heating, where, batt, None, None, PLAN)
    assert out['rooms']['living_room']['temp'] == 19.5 and out['rooms']['living_room']['people'][0]['name'].startswith('Alex')
    assert out['rooms']['hallway']['batteries'][0]['name'] == 'Door sensor'
    assert 'bedroom' not in out['rooms'] and 'kitchen' not in out['rooms']
    assert out['people_home'] == 2 and out['people_placed'] == 1


def test_floor_payload_empty():
    out = house.floor_payload(None, None, None, None, None, PLAN)
    assert out['rooms'] == {} and not out['available']


def test_temperature_and_fire_from_plan_entities():
    plan = json.loads(json.dumps(PLAN))
    plan['rooms']['living_room']['entities'] = {'temperature': 'sensor.lr_temp', 'fire': 'input_boolean.lr_fire'}
    by_id = {'sensor.lr_temp': {'state': '22.4', 'attributes': {}}, 'input_boolean.lr_fire': {'state': 'on', 'attributes': {}}}
    r = house.floor_payload(None, None, None, by_id, None, plan)['rooms']['living_room']
    assert r['temp'] == 22.4 and r['fire'] and r['status'] is None


def test_climate_matched_by_area():
    heating = {'rooms': [{'id': 'climate.radiator_thermostat', 'current': 17.3, 'target': 21, 'status': 'heating'}]}
    out = house.floor_payload(heating, None, None, None, {'climate.radiator_thermostat': 'Bedroom 2'}, PLAN)
    assert out['rooms']['bedroom_2']['temp'] == 17.3


def test_floor_overlay_details():
    by_id = {
        'person.alex_smith': {'state': 'home', 'attributes': {'friendly_name': 'Alex Smith', 'entity_picture': '/api/image/serve/abc/512x512'}},
        'binary_sensor.hall_motion': {'state': 'on', 'attributes': {'device_class': 'motion'}},
        'binary_sensor.kitchen_window': {'state': 'on', 'attributes': {'device_class': 'window', 'friendly_name': 'Kitchen window'}},
        'lock.front': {'state': 'unlocked', 'attributes': {'friendly_name': 'Front door'}},
        'binary_sensor.garage_t_roc_doors_open': {'state': 'on', 'attributes': {'device_class': 'door'}},
    }
    areas = {'binary_sensor.hall_motion': 'Hallway', 'binary_sensor.kitchen_window': 'Kitchen', 'lock.front': 'Hallway', 'binary_sensor.garage_t_roc_doors_open': 'Kitchen'}
    where = {'people': [{'person': 'Alex', 'home': True, 'room': 'bedroom', 'confidence': 'high'}]}
    batt = {'forecast': [{'name': 'Door sensor', 'area': 'Bathroom', 'pct': 10, 'due': True, 'change': '2026-12-29', 'days_to_change': 18}]}
    heating = {'rooms': [{'id': 'climate.kitchen', 'current': 17.0, 'target': 20, 'status': 'cold', 'heating': True},
                         {'id': 'climate.hallway_thermostat', 'current': 22.5, 'target': 20, 'status': 'ok'}]}
    out = house.floor_payload(heating, where, batt, by_id, areas, PLAN)
    r = out['rooms']
    assert r['bedroom']['people'][0]['picture'] == 'api/avatar/alex_smith'
    assert r['hallway']['motion'] and r['hallway']['heat'] == 'hot' and r['hallway']['openings'][0]['unlocked']
    assert r['kitchen']['heat'] == 'cold' and r['kitchen']['heating']
    assert r['kitchen']['openings'] == [{'name': 'Kitchen window', 'kind': 'window', 'open': True, 'unlocked': False}]
    texts = ' | '.join(n['text'] for n in out['notes'])
    assert 'Door sensor battery is 10%; change it by Tue 29 Dec.' in texts and 'Kitchen window is open.' in texts and 'Front door is unlocked.' in texts
    assert 't_roc' not in texts.lower()


def test_heat_class_without_target():
    assert house._heat_class(16, None) == 'cold' and house._heat_class(21, None) == 'warm' and house._heat_class(25, None) == 'hot'
    assert house.avatar_path({'person.x': {'attributes': {'entity_picture': '/local/a.png'}}}, 'x') == ['/local/house-wall-profiles/x.png']   # only /api/image/serve pictures are trusted
    # Rob has no entity_picture: the wall display photo is used; a missing person gets nothing
    assert house.avatar_path({'person.rob': {'attributes': {}}}, 'rob') == ['/local/house-wall-profiles/rob.png']
    assert house.avatar_path({'person.andrew_lawson': {'attributes': {'entity_picture': '/api/image/serve/abc/512x512'}}}, 'andrew_lawson') == ['/api/image/serve/abc/512x512', '/local/house-wall-profiles/andrew.png']
    assert house.avatar_path({}, 'rob') == []
    assert house._avatar({'person.rob': {'attributes': {'friendly_name': 'Rob'}}}, 'Rob') == 'api/avatar/rob'


def test_plan_validation_and_override():
    good = json.dumps(PLAN)
    assert house.load_plan(lambda: good, lambda: 'nope')['floors']
    assert house.load_plan(lambda: '{bad json', lambda: good)['floors']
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


def test_openings_state_from_plan():
    plan = json.loads(json.dumps(PLAN))
    plan['floors'][0]['openings'] = [{'id': 'front', 'name': 'Front door', 'room': 'hallway', 'entity': 'binary_sensor.fd', 'lock': 'lock.fd'},
                                     {'id': 'back', 'name': 'Back door', 'room': 'kitchen', 'entity': 'binary_sensor.missing'}]
    by_id = {'binary_sensor.fd': {'state': 'on', 'attributes': {}}, 'lock.fd': {'state': 'unlocked', 'attributes': {}}}
    out = house.floor_payload(None, None, None, by_id, None, plan)
    assert out['openings']['front'] == {'open': True, 'unlocked': True, 'known': True}
    assert out['openings']['back'] == {'open': False, 'unlocked': False, 'known': False}
    assert any(n['text'] == 'Front door is open.' for n in out['notes'])


def test_lights_on_counted_per_room():
    plan = {'rooms': {'bedroom': {'name': 'Bedroom', 'areas': ['Bedroom']}, 'hallway': {'name': 'Hallway', 'areas': ['Hallway'], 'entities': {'lights': ['light.stairs']}}}, 'floors': []}
    by_id = {'light.bed': {'state': 'on', 'attributes': {}}, 'light.bed2': {'state': 'off', 'attributes': {}}, 'light.stairs': {'state': 'on', 'attributes': {}},
             'light.t_roc_x': {'state': 'on', 'attributes': {}}}
    areas = {'light.bed': 'Bedroom', 'light.bed2': 'Bedroom', 'light.t_roc_x': 'Bedroom'}
    r = house.floor_payload({}, {}, {}, by_id, areas, plan)['rooms']
    assert r['bedroom']['lights'] == 1 and r['hallway']['lights'] == 1


def test_arrival_photo_files():
    by = {'person.rob': {'attributes': {}}, 'input_number.arrival_last_photo_rob': {'state': '26.0', 'attributes': {}}}
    assert house.avatar_files(by, 'rob') == ['/media/arrivals/rob/rob_26_round.png', '/media/arrivals/rob/rob_1_round.png']
    assert house.avatar_files({'person.rob': {'attributes': {}}}, 'rob') == ['/media/arrivals/rob/rob_1_round.png']
    assert house.avatar_files({}, 'rob') == []


def test_room_sensor_and_fire_beat_the_radiator_valve():
    """Living room, fire lit: the valve by the radiator reads 17.3 (target 21) but the room sensor says 19.3. The tile should be warm, not cold."""
    plan = json.loads(json.dumps(PLAN))
    plan['rooms']['living_room']['entities'] = {'temperature': 'sensor.lr', 'fire': 'input_boolean.lr_fire'}
    heating = {'rooms': [{'id': 'climate.living_room_thermostat', 'current': 17.3, 'target': 21, 'status': 'cold'}]}
    by_id = {'sensor.lr': {'state': '19.3'}, 'input_boolean.lr_fire': {'state': 'on'}}
    r = house.floor_payload(heating, {}, {}, by_id, None, plan)['rooms']['living_room']
    assert r['temp'] == 19.3 and r['fire'] and r['heat'] == 'warm'
    by_id['input_boolean.lr_fire']['state'] = 'off'
    r = house.floor_payload(heating, {}, {}, by_id, None, plan)['rooms']['living_room']
    assert r['temp'] == 19.3 and r['heat'] == 'cold'   # no fire: still judged against the target of 21
