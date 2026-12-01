import json
import sys
import tempfile
import unittest
from pathlib import Path
from datetime import datetime, timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
import vehicle
import main

class FakeHA:
    def __init__(self, rows): self.rows=rows;self.posts=[]
    def get(self,path): assert path=='states';return self.rows
    def post(self,path,data): self.posts.append((path,data))

class VehicleTests(unittest.TestCase):
    def test_normalised_fields_and_explicit_actions(self):
        config=vehicle.validate({'name':'Example car','fuel_type':'electric','entities':{'battery':'sensor.battery','range':'sensor.range','tyre_fl':'sensor.tyre','image':'image.car','location':'device_tracker.car'},'actions':{'lock':'lock.car','preheat':'button.heat'}})
        rows=[{'entity_id':'sensor.battery','state':'72','attributes':{'unit_of_measurement':'%','fixture':True},'last_updated':'2026-01-01T00:00:00Z'},
              {'entity_id':'sensor.range','state':'unknown'}, {'entity_id':'sensor.tyre','state':'35','attributes':{'unit_of_measurement':'psi'}},
              {'entity_id':'image.car','state':'ready','attributes':{'entity_picture':'/local/car.png'}}, {'entity_id':'device_tracker.car','state':'home','attributes':{'latitude':1.0,'longitude':2.0}},
              {'entity_id':'lock.car','state':'locked'}, {'entity_id':'button.heat','state':'unavailable'}]
        doc=vehicle.build('example',config,rows,datetime(2026,1,1,tzinfo=timezone.utc))
        self.assertTrue(doc['fixture']);self.assertEqual(doc['metrics']['battery']['state'],'72');self.assertNotIn('range',doc['metrics'])
        self.assertEqual(doc['metrics']['image']['picture'],'/local/car.png');self.assertEqual(doc['metrics']['location']['latitude'],1.0)
        self.assertEqual([a['id'] for a in doc['actions']],['lock','unlock'])
        self.assertNotIn('preheat',json.dumps(doc['actions']))
    def test_unpressed_button_is_available(self):
        config=vehicle.validate({'name':'Car','fuel_type':'electric','entities':{},'actions':{'preheat':'button.heat'}})
        doc=vehicle.build('example',config,[{'entity_id':'button.heat','state':'unknown'}])
        self.assertEqual(doc['actions'][0]['id'],'preheat')

    def test_action_domains_are_restricted(self):
        with self.assertRaises(vehicle.Invalid): vehicle.validate({'name':'Car','fuel_type':'electric','entities':{},'actions':{'preheat':'script.any'}})
    def test_adapter_publishes_only_after_configuration(self):
        with tempfile.TemporaryDirectory() as d:
            ha=FakeHA([{'entity_id':'sensor.battery','state':'61','attributes':{'unit_of_measurement':'%'}}]); adapter=main.Adapter(d,ha,'example')
            self.assertFalse(adapter.run_once());self.assertEqual(ha.posts,[])
            adapter.save({'name':'Car','fuel_type':'electric','entities':{'battery':'sensor.battery'},'actions':{}})
            self.assertTrue(adapter.run_once());self.assertEqual(ha.posts[0][0],'states/sensor.ih_vehicle_example')
            self.assertEqual(ha.posts[0][1]['attributes']['ih_vehicle']['version'],1)

if __name__=='__main__': unittest.main()
