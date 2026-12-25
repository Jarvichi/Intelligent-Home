import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'app'))
import dashboard_gen as g

P = {'title': 'Zigbee', 'path': 'zigbee-panel', 'icon': 'mdi:zigbee', 'asset_base': '/local/example', 'version': 3, 'mapped_on': '1 Jan',
     'devices': [{'name': 'Example relay', 'entity': 'sensor.example_relay', 'lq': 'lq-good', 'relay': True, 'lqi': 200},
                 {'name': 'Example <motion>', 'entity': 'binary_sensor.example_motion', 'lq': 'lq-weak', 'lqi': 40},
                 {'name': 'No entity', 'lq': 'lq-none'}]}


class ZigbeePanel(unittest.TestCase):
    def test_valid_and_registered(self):
        self.assertTrue(g.zigbee_panel_valid(P))
        self.assertTrue(g.validate({'generators': {'zigbee_panel': P}}))

    def test_invalid(self):
        for bad in ({**P, 'devices': []}, {**P, 'asset_base': '/local/../x'}, {**P, 'extra': 1},
                    {**P, 'devices': [{'name': 'x', 'lq': 'bogus'}]},
                    {**P, 'devices': [{'name': 'x', 'lq': 'lq-ok', 'entity': 'Bad Entity'}]},
                    {**P, 'devices': [{'name': 'x', 'lq': 'lq-ok', 'lqi': 999}]}):
            self.assertFalse(g.zigbee_panel_valid(bad))

    def test_view_and_rules(self):
        v = g.build({'generators': {'zigbee_panel': P}}, 'zigbee_panel')
        self.assertEqual(v['path'], 'zigbee-panel')
        cfg = v['sections'][0]['cards'][0]['config']
        self.assertIn('zigpanel.svg?v=3', cfg['image']['location'])
        self.assertEqual(len(cfg['rules']), 5)
        self.assertEqual(cfg['rules'][0]['entities'], ['binary_sensor.example_motion', 'sensor.example_relay'])
        self.assertIn('sensor.example_relay', cfg['rules'][0]['state_action']['service_data'])

    def test_assets(self):
        a = g.zigbee_panel_assets(P)
        svg = a['zigpanel.svg']
        self.assertIn('4 devices', svg)
        self.assertIn('Example &lt;motion&gt;', svg)
        self.assertNotIn('No entity</text><rect class="wtrack"', svg)  # no lqi: not in weakest links
        self.assertIn('.wbar', a['zigpanel.css'])
        json.dumps(g.zigbee_panel_rules(P))


if __name__ == '__main__':
    unittest.main()
