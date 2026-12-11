import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / 'app'))
import house


def test_floor_payload_places_rooms():
    heating = {'rooms': [{'id': 'climate.snug_thermostat', 'current': 19.5, 'target': 20, 'status': 'ok'},
                         {'id': 'climate.garage_volkswagen_climate_control', 'current': 5, 'target': None, 'status': 'ok'}]}
    where = {'people': [{'person': 'Alex Smith', 'home': True, 'room': 'snug', 'confidence': 'medium'},
                        {'person': 'Sam', 'home': False, 'room': 'robs_room'}, {'person': 'Kim', 'home': True, 'room': None}]}
    batt = {'forecast': [{'name': 'Door sensor', 'area': 'Utility Room', 'pct': 10, 'due': True}, {'name': 'Fine', 'area': 'Kitchen', 'due': False}]}
    out = house.floor_payload(heating, where, batt)
    assert out['rooms']['snug']['temp'] == 19.5 and out['rooms']['snug']['people'][0]['name'].startswith('Alex')
    assert out['rooms']['utility_room']['batteries'][0]['name'] == 'Door sensor'
    assert 'robs_room' not in out['rooms'] and 'kitchen' not in out['rooms']
    assert out['people_home'] == 2 and out['people_placed'] == 1


def test_floor_payload_empty():
    assert house.floor_payload(None, None, None) == {'available': False, 'rooms': {}, 'people_home': 0, 'people_placed': 0}


def test_snug_temperature_from_twinguard():
    out = house.floor_payload(None, None, None, {'sensor.twinguard_temperature': {'state': '22.4', 'attributes': {}}})
    assert out['rooms']['snug']['temp'] == 22.4 and out['rooms']['snug']['status'] is None


def test_climate_matched_by_area():
    heating = {'rooms': [{'id': 'climate.radiator_thermostat', 'current': 17.3, 'target': 21, 'status': 'heating'}]}
    out = house.floor_payload(heating, None, None, None, {'climate.radiator_thermostat': 'Robs Room'})
    assert out['rooms']['robs_room']['temp'] == 17.3
