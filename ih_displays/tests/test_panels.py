import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'app'))
import dashboard_gen as g

HEAT = {'title': 'Heating', 'path': 'heating', 'icon': 'mdi:radiator', 'asset_base': '/local/example',
        'thermostat': 'climate.example_hall', 'boiler': 'binary_sensor.example_boiler',
        'boiler_today': 'sensor.example_boiler_today', 'schedule': 'sensor.example_schedule',
        'rooms': [{'name': 'Room <A>', 'climates': ['climate.example_a'], 'target': 'input_number.example_a'},
                  {'name': 'Floor', 'climates': ['climate.example_floor'], 'target': 'self'},
                  {'name': 'Nook', 'sensor': 'sensor.example_nook', 'climate': 'climate.example_floor'}]}
ENERGY = {'title': 'Energy', 'path': 'energy', 'icon': 'mdi:lightning-bolt', 'asset_base': '/local/example',
          'electricity': {k: 'sensor.example_el_' + k for k in ('rate', 'demand', 'cost', 'consumption')},
          'rates': {'current_day': 'event.example_today', 'next_day': 'event.example_tomorrow'},
          'gas': {'cost': 'sensor.example_gas_cost', 'consumption': 'sensor.example_gas_kwh'},
          'month_cost': 'sensor.example_month'}
SESSIONS = {'calendar': 'calendar.example_sessions', 'event': 'event.example_sessions'}


def cfg(name, params):
    return {'generators': {name: params}}


class Panels(unittest.TestCase):
    def test_heat(self):
        view = g.build(cfg('heat_panel', HEAT), 'heat_panel')
        card = view['sections'][0]['cards'][0]['config']
        self.assertIn('heatpanel.svg?v=1', card['image']['location'])
        self.assertIn('climate.example_a', json.dumps(card['rules']))
        files = g.assets(cfg('heat_panel', HEAT), 'heat_panel')
        self.assertIn('Room &lt;A&gt;', files['heatpanel.svg'])
        self.assertIn('viewBox="0 0 400 374"', files['heatpanel.svg'])  # two rows of tiles
        self.assertIn('.rtemp', files['heatpanel.css'])

    def test_heat_invalid(self):
        for bad in ({**HEAT, 'rooms': []}, {**HEAT, 'boiler': "x.y'];alert(1)//"}, {**HEAT, 'extra': 1},
                    {**HEAT, 'asset_base': '/local/../x'}, {**HEAT, 'default_schedule': [{'t': 1, 'c': 'x'}]},
                    {**HEAT, 'rooms': [{'name': 'x', 'climates': [], 'target': 'self'}]}):
            self.assertFalse(g.validate(cfg('heat_panel', bad)))

    def test_energy_without_sessions(self):
        files = g.assets(cfg('energy_panel', ENERGY), 'energy_panel')
        self.assertNotIn('ep_ss', files['energy.svg'])
        rules = g.build(cfg('energy_panel', ENERGY), 'energy_panel')['sections'][0]['cards'][0]['config']['rules']
        self.assertNotIn('ep_ss', [r['element'] for r in rules])
        self.assertEqual(len(rules), 66)

    def test_energy_with_sessions_and_bands(self):
        p = {**ENERGY, 'saving_sessions': SESSIONS, 'price_bands': [10, 20]}
        text = json.dumps(g.build(cfg('energy_panel', p), 'energy_panel'))
        self.assertIn('calendar.example_sessions', text)
        self.assertNotIn('__CAL__', text)
        self.assertIn('p<10', text)
        self.assertIn('id=\\"ep_ss\\"', json.dumps(g.assets(cfg('energy_panel', p), 'energy_panel')))

    def test_energy_invalid(self):
        for bad in ({**ENERGY, 'price_bands': [28, 15]}, {**ENERGY, 'gas': {'cost': 'sensor.x'}},
                    {**ENERGY, 'saving_sessions': {'calendar': 'calendar.x'}}):
            self.assertFalse(g.validate(cfg('energy_panel', bad)))

    def test_assets_only_for_panels(self):
        with self.assertRaises(ValueError):
            g.assets(cfg('heat_panel', HEAT), 'spend')


if __name__ == '__main__':
    unittest.main()
