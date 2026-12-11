import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / 'app'))
import house


def test_car_climate_skipped():
    by_id = {
        'climate.garage_volkswagen_129442_climate_control': {'state': 'off', 'attributes': {'current_temperature': 5}},
        'climate.hallway_thermostat': {'state': 'heat', 'attributes': {'current_temperature': 19, 'temperature': 20}},
    }
    out = house.heating_payload(by_id)
    assert 'volkswagen' not in str(out).lower()
    assert 'hallway' in str(out).lower()
