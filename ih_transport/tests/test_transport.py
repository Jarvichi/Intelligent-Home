import io
import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
import urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import bus
import busplan
import flightdate
import cars
import datahub
import entities
import rail
import store

class Response:
    status = 200
    def __init__(self, data): self.data = json.dumps(data).encode()
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def read(self, size): return self.data[:size]

class Opener:
    def __init__(self, data): self.data=data; self.requests=[]
    def open(self, request, timeout=0):
        self.requests.append(request)
        if isinstance(self.data, Exception): raise self.data
        return Response(self.data)

class RailTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'state.db'; self.now=1000000
        self.source=Opener({'services':[{'temporalData':{'departure':{'scheduleAdvertised':'09:00','realtimeForecast':'09:03'}},'locationMetadata':{'platform':{'planned':'2'}},'destination':[{'location':{'description':'Example'}}]}]})
        self.rail=rail.Rail(self.path,'token',clock=lambda:self.now,opener=self.source)
    def test_cache_and_stale_after_rate_limit(self):
        first=self.rail.search('ABC'); self.assertEqual(first['services'][0]['platform'],'2'); self.assertEqual(first['services'][0]['destination'],'Example')
        self.assertTrue(self.rail.search('ABC')['cached']); self.assertEqual(len(self.source.requests),1)
        self.now+=301
        self.source.data=urllib.error.HTTPError('https://data.rtt.io',429,'limited',{'Retry-After':'120'},io.BytesIO())
        result=self.rail.search('ABC'); self.assertTrue(result['stale'])
        other=rail.Rail(self.path,'token',clock=lambda:self.now,opener=self.source)
        with self.assertRaises(rail.RailError): other.search('XYZ')
        self.assertEqual(len(self.source.requests),2)
    def test_shared_budget_across_instances(self):
        for _ in range(9): self.rail._reserve()
        other=rail.Rail(self.path,'token',clock=lambda:self.now,opener=self.source)
        with self.assertRaises(rail.RailError): other._reserve()
        self.now+=61; other._reserve()
    def test_station_directory_does_not_send_token_and_uses_cache(self):
        class CsvResponse:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self, size):
                rows = ['stationName,crsCode'] + ['Station %d,%s' % (i, chr(65+i//676)+chr(65+(i//26)%26)+chr(65+i%26)) for i in range(1000)]
                return ('\n'.join(rows)).encode()[:size]
        class CsvOpener:
            requests = []
            def open(self, request, timeout=0): self.requests.append(request); return CsvResponse()
        source = CsvOpener()
        self.rail.opener = source
        first = self.rail.stations()
        self.assertEqual(len(first['stations']), 1000)
        self.assertFalse(source.requests[0].has_header('Authorization'))
        self.assertEqual(self.rail.stations(), first)
        self.assertEqual(len(source.requests), 1)
        self.now += 31 * 86400
        self.rail.opener = Opener(urllib.error.URLError('offline'))
        self.assertTrue(self.rail.stations()['stale'])

    def test_authentication_failure_has_actionable_error(self):
        self.source.data = urllib.error.HTTPError('https://data.rtt.io',401,'unauthorised',{},io.BytesIO())
        with self.assertRaisesRegex(rail.RailError, 'token and token type'):
            self.rail.search('ABC')

    def test_refresh_token_detected_after_access_rejected(self):
        class Sequence:
            def __init__(self): self.calls = []
            def open(self, request, timeout=0):
                self.calls.append(request)
                if len(self.calls) == 1:
                    raise urllib.error.HTTPError(request.full_url, 401, 'unauthorised', {}, io.BytesIO())
                if len(self.calls) == 2:
                    self.assert_refresh(request)
                    return Response({'token':'short-lived', 'validUntil':'2099-01-01T00:00:00Z'})
                return Response({'services':[]})
            def assert_refresh(self, request):
                if not request.full_url.endswith('/api/get_access_token'): raise AssertionError('Expected token exchange')
        source = Sequence(); self.rail.opener = source
        self.rail.search('ABC')
        self.assertEqual(len(source.calls), 3)
        self.assertEqual(source.calls[-1].get_header('Authorization'), 'Bearer short-lived')
        self.rail.search('XYZ')
        self.assertEqual(len(source.calls), 4)
        self.assertEqual(source.calls[-1].get_header('Authorization'), 'Bearer short-lived')

    def test_forbidden_does_not_try_refresh(self):
        self.source.data = urllib.error.HTTPError('https://data.rtt.io', 403, 'forbidden', {}, io.BytesIO())
        with self.assertRaisesRegex(rail.RailError, 'account permissions'): self.rail.search('ABC')
        self.assertEqual(len(self.source.requests), 1)

    def test_invalid_code_makes_no_request(self):
        with self.assertRaises(ValueError): self.rail.search('ABC&token=oops')
        self.assertFalse(self.source.requests)
    def test_unexpected_shapes_are_safe(self):
        self.assertEqual(rail.normalise({'services':[{'temporalData':[]},{'temporalData':'x'}]}),[])

class EntityDirectoryTests(unittest.TestCase):
    def test_only_safe_entity_fields_are_returned(self):
        class HA:
            def get(self, path):
                self.path = path
                return [{'entity_id':'sensor.example_battery','state':'80','attributes':{'friendly_name':'Example battery','unit_of_measurement':'%','private':'hidden'}},
                        {'entity_id':'binary_sensor.example_charging','state':'on','attributes':{}},
                        {'entity_id':'invalid','state':'bad'}, None]
        ha = HA(); result = entities.directory(ha)
        self.assertEqual(ha.path, 'states')
        self.assertEqual(result, [{'id':'binary_sensor.example_charging','name':'binary_sensor.example_charging','state':'on'},
                                  {'id':'sensor.example_battery','name':'Example battery','state':'80'}])

class CarTests(unittest.TestCase):
    STATES=[{'entity_id':'sensor.garage_t_roc_fuel_level','state':'55','attributes':{'unit_of_measurement':'%'}},
            {'entity_id':'sensor.garage_t_roc_range','state':'480','attributes':{'unit_of_measurement':'km'}},
            {'entity_id':'sensor.garage_t_roc_secondary_engine_range','state':'1','attributes':{}},
            {'entity_id':'sensor.other_car_fuel_level','state':'10','attributes':{}},
            {'entity_id':'lock.garage_volkswagen_central_locking','state':'locked','attributes':{}}]
    def car(self,**extra):
        return dict({'source':'vag_connect','name':'T-Roc','fuel_type':'petrol','entities':{'fuel':'sensor.garage_t_roc_fuel_level'},'actions':{}},**extra)
    def test_sources_are_discovered_with_the_documented_fields(self):
        ids={s['id'] for s in cars.source_list()}
        self.assertTrue({'ha_entities','vag_connect','polestar_api','bmw_cardata'} <= ids)
        for mod in cars.SOURCES.values():
            for attr in ('NAME','LABEL','WHERE','FUEL','HINTS','ACTIONS'): self.assertTrue(hasattr(mod,attr),mod.NAME+' '+attr)
            self.assertTrue(set(mod.HINTS) <= set(cars.FIELDS)); self.assertTrue(set(mod.ACTIONS) <= set(cars.ACTION_FIELDS))
    def test_suggest_finds_entities_and_can_narrow_to_one_car(self):
        got=cars.suggest('vag_connect',self.STATES,'t_roc')
        self.assertEqual(got['entities']['fuel'],'sensor.garage_t_roc_fuel_level')
        self.assertEqual(got['entities']['range'],'sensor.garage_t_roc_range')
        self.assertEqual(got['actions'],{} )
        self.assertEqual(cars.suggest('vag_connect',self.STATES)['actions']['lock'],'lock.garage_volkswagen_central_locking')
        with self.assertRaises(cars.Invalid): cars.suggest('nope',self.STATES)
    def test_build_gives_the_common_format_without_extra_attributes(self):
        doc=cars.build('abc',cars.validate(self.car()),self.STATES)
        self.assertEqual((doc['version'],doc['id'],doc['name']),(1,'abc','T-Roc'))
        self.assertEqual(doc['metrics']['fuel']['state'],'55'); self.assertNotIn('range',doc['metrics'])
    def test_new_optional_fields_validate_and_old_cars_still_work(self):
        new=('door_fl','door_rr','window_fl','window_rr','doors_secured','tyre_target_fl','tyre_target_rr','since_refuel','oil_change_in','service_in','status')
        for key in new: self.assertIn(key,cars.FIELDS)
        old=cars.validate(self.car())   # a car saved before 0.3.0 has none of them
        self.assertEqual(set(old['entities']),{'fuel'})
        full=cars.validate(self.car(entities={k:'binary_sensor.x_'+k for k in new}))
        self.assertEqual(set(full['entities']),set(new))
        with self.assertRaises(cars.Invalid): cars.validate(self.car(entities={'door_fl':'not an entity'}))
        with self.assertRaises(cars.Invalid): cars.validate(self.car(entities={'door_xx':'binary_sensor.x'}))
    def test_hints_suggest_the_old_card_entities(self):
        mini=[{'entity_id':e,'state':'1','attributes':{}} for e in ('sensor.cooper_e_battery_ev_target_state_of_charge','sensor.cooper_e_battery_hv_state_of_charge','binary_sensor.garage_cooper_e_door_state_front_driver','binary_sensor.garage_cooper_e_window_open_front_passenger','binary_sensor.garage_cooper_e_tailgate_door_state','binary_sensor.garage_cooper_e_hood_state','sensor.garage_cooper_e_tire_pressure_target_rear_left','sensor.garage_cooper_e_tire_pressure_rear_left')]
        got=cars.suggest('bmw_cardata',mini)['entities']
        self.assertEqual(got['battery'],'sensor.cooper_e_battery_hv_state_of_charge'); self.assertEqual(got['door_fl'],'binary_sensor.garage_cooper_e_door_state_front_driver')
        self.assertEqual(got['window_fr'],'binary_sensor.garage_cooper_e_window_open_front_passenger'); self.assertEqual(got['boot'],'binary_sensor.garage_cooper_e_tailgate_door_state'); self.assertEqual(got['bonnet'],'binary_sensor.garage_cooper_e_hood_state')
        self.assertEqual(got['tyre_rl'],'sensor.garage_cooper_e_tire_pressure_rear_left'); self.assertEqual(got['tyre_target_rl'],'sensor.garage_cooper_e_tire_pressure_target_rear_left')
        troc=[{'entity_id':e,'state':'1','attributes':{}} for e in ('binary_sensor.garage_t_roc_door_front_left','binary_sensor.garage_t_roc_all_closures_secured','sensor.garage_t_roc_distance_since_refuelling','sensor.garage_t_roc_oil_change_in','sensor.garage_t_roc_service_in')]
        got=cars.suggest('vag_connect',troc)['entities']
        self.assertEqual((got['door_fl'],got['doors_secured'],got['since_refuel'],got['oil_change_in'],got['service_in']),('binary_sensor.garage_t_roc_door_front_left','binary_sensor.garage_t_roc_all_closures_secured','sensor.garage_t_roc_distance_since_refuelling','sensor.garage_t_roc_oil_change_in','sensor.garage_t_roc_service_in'))
    def test_build_passes_the_new_metrics_and_the_history_last_session(self):
        states=[{'entity_id':'sensor.t','state':'220','attributes':{'unit_of_measurement':'kPa'}},{'entity_id':'sensor.h','state':'3','attributes':{'last':{'t':'2026-12-01 09:00','kwh':12.5,'cost':'£2.00','secret':'x','nested':{'a':1}}}}]
        doc=cars.build('abc',cars.validate(self.car(entities={'tyre_fl':'sensor.t','history':'sensor.h'})),states)
        self.assertEqual(doc['metrics']['tyre_fl']['unit'],'kPa'); self.assertEqual(doc['metrics']['history']['last'],{'t':'2026-12-01 09:00','kwh':12.5,'cost':'£2.00'})
    def test_validation_rejects_bad_cars(self):
        for bad in (dict(self.car(),source='nope'),dict(self.car(),enabled='yes'),dict(self.car(),entities={'fuel':'not an entity'}),dict(self.car(),extra=1)):
            with self.assertRaises(cars.Invalid): cars.validate(bad)
    def test_store_allows_several_cars_of_one_source_and_can_disable_one(self):
        with tempfile.TemporaryDirectory() as d:
            s=cars.CarStore(Path(d)/'t.db'); a=s.save(self.car(name='Car A')); b=s.save(self.car(name='Car B'))
            self.assertEqual([c['name'] for c in s.list()],['Car A','Car B'])
            self.assertEqual(len(cars.build_all(s.list(),self.STATES)),2)
            s.save(dict(self.car(name='Car B'),enabled=False),b['id'])
            self.assertEqual([c['name'] for c in cars.build_all(s.list(),self.STATES)],['Car A'])
            self.assertTrue(s.delete(a['id'])); self.assertEqual(len(s.list()),1)

class StoreTests(unittest.TestCase):
    def test_save_validation_and_delete(self):
        with tempfile.TemporaryDirectory() as d:
            s=store.Store(Path(d)/'test.db'); item=s.save({'kind':'vehicle','name':'Car','entities':{'battery':'sensor.car_battery'}})
            self.assertEqual(s.list()[0]['id'],item['id']); self.assertTrue(s.delete(item['id']))
            with self.assertRaises(store.Invalid): s.save({'kind':[],'name':'Car','entities':{}})

class FlightStoreTests(unittest.TestCase):
    def test_callsign_flight_is_normalised_and_takes_no_entities(self):
        with tempfile.TemporaryDirectory() as d:
            s=store.Store(Path(d)/'test.db')
            item=s.save({'kind':'flight','name':'Trip','callsign':' ba-123 '})
            self.assertEqual((item['callsign'],item['entities']),('BA123',{}))
            self.assertEqual(s.list()[0]['callsign'],'BA123'); self.assertNotIn('date',s.list()[0])
            old=s.save({'kind':'flight','name':'Old client','entities':{'status':'sensor.x'},'callsign':'BAW1'}); self.assertEqual(old['entities'],{})   # entities from an old client are dropped
    def test_flight_date_saved_validated_and_clearable(self):
        with tempfile.TemporaryDirectory() as d:
            s=store.Store(Path(d)/'test.db')
            item=s.save({'kind':'flight','name':'Trip','callsign':'BA123','date':'2027-07-30'}); self.assertEqual(s.list()[0]['date'],'2027-07-30')
            s.save({'kind':'flight','name':'Trip','callsign':'BA123','date':''},item['id']); self.assertNotIn('date',s.list()[0])
            for bad in ('2027-02-30','2027-7-3','30/07/2027','2027-13-01','abc',7,'2027-07-30T10:00'):
                with self.assertRaises(store.Invalid): s.save({'kind':'flight','name':'x','callsign':'BA123','date':bad})
    def test_flight_invalid_input(self):
        with tempfile.TemporaryDirectory() as d:
            s=store.Store(Path(d)/'test.db')
            for bad in ({'kind':'flight','name':'x','callsign':'a/b'},{'kind':'flight','name':'x','callsign':'AB'},{'kind':'flight','name':'x'},{'kind':'flight','name':'x','entities':{'status':'sensor.f'}},{'kind':'flight','name':'x','callsign':7},
                        {'kind':'vehicle','name':'x','entities':{'battery':'sensor.a'},'callsign':'BAW123'},{'kind':'vehicle','name':'x','entities':{'battery':'sensor.a'},'date':'2027-07-30'},{'kind':'flight','name':'x','callsign':'BAW123','extra':1},{'kind':'vehicle','name':'x'}):
                with self.assertRaises(store.Invalid): s.save(bad)
    def test_legacy_entity_flight_loads_migrated_and_is_not_lost(self):
        with tempfile.TemporaryDirectory() as d:
            s=store.Store(Path(d)/'test.db')
            with s.db() as db:
                db.execute('INSERT INTO items(id,kind,name,data) VALUES(?,?,?,?)',('a'*32,'flight','Old',json.dumps({'kind':'flight','name':'Old','entities':{'status':'sensor.f','arrival':'sensor.a'}})))
                db.execute('INSERT INTO items(id,kind,name,data) VALUES(?,?,?,?)',('b'*32,'flight','Older',json.dumps({'kind':'flight','name':'Older','entities':{'status':'sensor.g'},'callsign':'BAW9'})))
            got={i['name']:i for i in s.list()}
            self.assertEqual((got['Old']['entities'],got['Old'].get('callsign')),({},None)); self.assertEqual(got['Older']['callsign'],'BAW9'); self.assertEqual(got['Older']['entities'],{})
            with self.assertRaises(store.Invalid): s.save({'kind':'flight','name':'Old'},'a'*32)        # needs a callsign to save
            self.assertEqual(s.save({'kind':'flight','name':'Old','callsign':'ba1'},'a'*32)['callsign'],'BA1')

class FlightDateTests(unittest.TestCase):
    def at(self,iso): return datetime.fromisoformat(iso)
    def test_undated(self):
        self.assertEqual(flightdate.phase('',self.at('2027-07-30T10:00:00+00:00')),('undated',None)); self.assertEqual(flightdate.phase(None),('undated',None))
    def test_phases_and_boundaries_summer(self):          # BST: London midnight is 23:00 UTC the day before
        p=lambda iso: flightdate.phase('2027-07-30',self.at(iso))
        self.assertEqual(p('2027-07-28T22:59:00+00:00'),('upcoming',2))
        self.assertEqual(p('2027-07-29T22:59:59+00:00'),('upcoming',1))
        self.assertEqual(p('2027-07-29T23:00:00+00:00'),('active',0))     # 00:00 London on the day
        self.assertEqual(p('2027-07-30T12:00:00+00:00'),('active',0))
        self.assertEqual(p('2027-07-31T22:59:59+00:00'),('active',-1))    # still the day after, overnight flights covered
        self.assertEqual(p('2027-07-31T23:00:00+00:00'),('past',-2))
    def test_winter_boundaries_use_utc_offset_zero(self):
        p=lambda iso: flightdate.phase('2027-01-15',self.at(iso))
        self.assertEqual(p('2027-01-14T23:59:59+00:00'),('upcoming',1)); self.assertEqual(p('2027-01-15T00:00:00+00:00'),('active',0))
        self.assertEqual(p('2027-01-16T23:59:59+00:00')[0],'active'); self.assertEqual(p('2027-01-17T00:00:00+00:00')[0],'past')
    def test_other_timezone_input_is_converted_to_london(self):
        self.assertEqual(flightdate.phase('2027-07-30',self.at('2027-07-29T19:30:00-04:00'))[0],'active')   # 00:30 London on the 30th
        self.assertEqual(flightdate.phase('2027-07-30',self.at('2027-07-30T08:00:00+10:00'))[0],'upcoming')  # still 23:00 on the 29th in London
    def test_dst_change_days(self):
        self.assertEqual(flightdate.phase('2027-03-28',self.at('2027-03-28T00:30:00+00:00'))[0],'active')     # clocks go forward at 01:00
        self.assertEqual(flightdate.phase('2027-10-31',self.at('2027-10-30T23:30:00+00:00'))[0],'active')     # 00:30 BST on the 31st
    def test_invalid(self):
        for bad in ('2027-02-30','2027-7-3','x',7,'2027-07-30 ','٢٠٢٧-٠٧-٣٠'):
            with self.assertRaises(ValueError): flightdate.phase(bad,self.at('2027-07-30T10:00:00+00:00'))
        with self.assertRaises(ValueError): flightdate.phase('2027-07-30',datetime(2027,7,30,10))

class FlightWindowTests(unittest.TestCase):
    def test_windows(self):
        at=lambda iso: datetime.fromisoformat(iso); w=lambda iso,d='2027-07-30': flightdate.windows(d,at(iso))
        self.assertEqual(flightdate.windows('',at('2027-07-30T10:00:00+00:00')),{'schedule':False,'live':True})      # undated: live only, as before
        self.assertEqual(w('2027-05-01T10:00:00+00:00'),{'schedule':True,'live':False})                              # weeks ahead: schedule, no OpenSky
        self.assertEqual(w('2027-07-29T10:00:00+00:00'),{'schedule':True,'live':False})                              # the day before: no OpenSky yet
        self.assertEqual(w('2027-07-30T10:00:00+00:00'),{'schedule':True,'live':True})
        self.assertEqual(w('2027-07-31T22:59:00+00:00'),{'schedule':True,'live':True})                               # day after
        self.assertEqual(w('2027-07-31T23:00:00+00:00'),{'schedule':False,'live':False})                             # long past: nothing
        with self.assertRaises(ValueError): flightdate.windows('2027-02-30',at('2027-07-30T10:00:00+00:00'))

class BusTests(unittest.TestCase):
    def test_live_blocks_when_jobs_unknown_or_live(self):
        with tempfile.TemporaryDirectory() as d:
            runner=bus.Bus(d,{'bus_mode':'live'},ha=object())
            runner.jobs_status=lambda:'unknown'; self.assertEqual(runner.run_once()['state'],'blocked')
            runner.jobs_status=lambda:'live'; self.assertEqual(runner.run_once()['state'],'blocked')
    def test_blocked_reason_identifies_live_job_and_unreachable_source(self):
        with tempfile.TemporaryDirectory() as d:
            runner=bus.Bus(d,{'bus_mode':'live'},ha=object())
            runner._get=lambda *args,**kwargs: b'{"plugins":{"bus_watch":{"mode":"live"}}}'
            self.assertIn('still running',runner.run_once()['reason'])
            def unavailable(*args, **kwargs): raise bus.BusError('Cannot reach IH Jobs.')
            runner._get=unavailable
            self.assertEqual(runner.run_once()['reason'],'Cannot reach IH Jobs.')
            runner._get=lambda *args,**kwargs: b'{"plugins":{}}'
            self.assertIn('did not report',runner.run_once()['reason'])

    def test_import_reports_unverified_source_without_mutating(self):
        with tempfile.TemporaryDirectory() as d:
            runner=bus.Bus(d,{'bus_mode':'disabled'},ha=object())
            def unavailable(*args, **kwargs): raise bus.BusError('Cannot reach IH Jobs.')
            runner._get=unavailable
            with self.assertRaisesRegex(bus.BusError,'Cannot reach IH Jobs'): runner.migrate({})
            self.assertFalse((Path(d)/'bus_watch').exists())

    def test_import_allows_empty_database_created_by_bus_types_view(self):
        with tempfile.TemporaryDirectory() as d:
            runner=bus.Bus(d,{'bus_mode':'disabled'},ha=object()); runner.jobs_status=lambda:'off'
            code, _ = bus.bus_watch.http_overrides(str(Path(d)/'bus_watch'), 'GET')
            self.assertEqual(code,200); self.assertTrue((Path(d)/'ih.db').exists())
            def get(path,*args,**kwargs):
                if path.endswith('/files'): return b'{"files":{}}'
                if path.endswith('/overrides'): return b'{"overrides":{"12345":"double"}}'
                raise AssertionError(path)
            runner._get=get
            runner.migrate({'line_ref':'x'})
            code, data=bus.bus_watch.http_overrides(str(Path(d)/'bus_watch'),'GET')
            self.assertEqual(code,200); self.assertEqual(data['overrides'],{'12345':'double'})

    def test_import_refuses_database_with_existing_answers(self):
        with tempfile.TemporaryDirectory() as d:
            runner=bus.Bus(d,{'bus_mode':'disabled'},ha=object()); runner.jobs_status=lambda:'off'
            code, _ = bus.bus_watch.http_overrides(str(Path(d)/'bus_watch'), 'POST', {'code':'12345','deck':'single'})
            self.assertEqual(code,200)
            runner._get=lambda path,*args,**kwargs: b'{"files":{}}' if path.endswith('/files') else b'{"overrides":{"12345":"double"}}'
            with self.assertRaisesRegex(bus.BusError,'already has bus data'): runner.migrate({})
            self.assertFalse((Path(d)/'bus_watch'/'transport_settings.json').exists())
            self.assertEqual(bus.bus_watch.http_overrides(str(Path(d)/'bus_watch'),'GET')[1]['overrides']['12345'],'single')

    def test_import_preserves_snapshot_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            runner=bus.Bus(d,{'bus_mode':'disabled'},ha=object()); runner.jobs_status=lambda:'off'
            def get(path,*args,**kwargs):
                if path.endswith('/files'): return b'{"files":{"config.json":10,"promise_log.jsonl":20}}'
                if path.endswith('/overrides'): return b'{"overrides":{"12345":"double"}}'
                if path.endswith('config.json'): return b'{"stops":{"a":{}}}'
                return b'{"vehicle":"12345"}\n'
            runner._get=get
            result=runner.migrate({'line_ref':'x','schedule':{'mon':[]}})
            self.assertEqual(result['imported_files'],2)
            self.assertEqual(json.loads((Path(d)/'bus_watch'/'deck_overrides.json').read_text()),{'12345':'double'})
            self.assertEqual(runner.settings()['line_ref'],'x')
            with self.assertRaises(bus.BusError): runner.migrate({})

class BusPageTests(unittest.TestCase):
    def test_bus_page_reads_published_entities(self):
        import main
        class HA:
            def get(self, path, timeout=30):
                if path=='states/sensor.missing': raise RuntimeError('404')
                return {'state':'On time','attributes':{'stop':'A'}}
        with tempfile.TemporaryDirectory() as d:
            svc=main.Services(d,{'bus_mode':'disabled'},ha=HA())
            svc.save_bus_settings({'morning_entity':'sensor.bus','promise_entity':'sensor.missing'})
            page=svc.bus_page()
            self.assertEqual(page['morning']['state'],'On time'); self.assertEqual(page['morning']['attributes']['stop'],'A')
            self.assertIsNone(page['promise']['state']); self.assertEqual(page['home']['entity'],'sensor.rob_bus_home_ih')   # blank settings fall back to the defaults
            self.assertEqual(set(page),{'morning','home','promise','schedule'})

class BusWatchTests(unittest.TestCase):
    CFG={'stops':{'lh':{'name':'Listers Hill','code':'3800A','lat':51.0,'lon':-3.1}},'schedule':{'mon':[{'stop':'lh','time':'07:29'}]},'closed':[['2026-12-20','2027-01-03','Holiday']],
         'return_leg':{'direction':'outbound','stops':{'hs':{'name':'High Street','code':'3800B','lat':51.1,'lon':-3.0}},'stop':'hs','departures':['15:20'],'lesson_end':{'tue':'15:00'}}}
    def make(self,d,ha=None,opts=None):
        import main
        svc=main.Services(d,dict({'bus_mode':'disabled'},**(opts or {})),ha=ha or type('HA',(),{'get':lambda self,p,timeout=30:{'state':'1','attributes':{}}})())
        svc.bus.save_local({k:v for k,v in self.CFG.items()})
        return svc
    def test_entity_defaults_when_blank_and_override_kept(self):
        with tempfile.TemporaryDirectory() as d:
            svc=self.make(d)
            self.assertEqual(svc.bus.settings()['morning_entity'],'sensor.rob_bus_ih'); self.assertEqual(svc.bus_settings()['schedule_entity'],'sensor.rob_bus_schedule_ih')
            svc.save_bus_settings({'morning_entity':'sensor.mine','promise_entity':''})
            self.assertEqual(svc.bus.settings()['morning_entity'],'sensor.mine'); self.assertEqual(svc.bus.settings()['promise_entity'],'sensor.rob_bus_promise_ih')
    def test_add_watch_groups_days_and_lists_it(self):
        with tempfile.TemporaryDirectory() as d:
            svc=self.make(d)
            out=svc.save_bus_watch({'name':'Wednesday lesson','days':['wed','tue'],'time':'08:10','journey':'morning','stop':'lh'})
            w=[x for x in out['watches'] if x['name']=='Wednesday lesson'][0]
            self.assertEqual(w['days'],['tue','wed']); self.assertEqual(w['journey_label'],'To college'); self.assertEqual(w['stop_name'],'Listers Hill')
            saved=svc.bus.config()['schedule']; self.assertEqual(saved['mon'],[{'stop':'lh','time':'07:29'}]); self.assertEqual(saved['wed'][0]['name'],'Wednesday lesson')
            with self.assertRaisesRegex(busplan.Invalid,'already a bus'): svc.save_bus_watch({'name':'x','days':['wed'],'time':'08:10','journey':'morning','stop':'lh'})
    def test_return_watch_with_new_stop_writes_the_return_leg_and_keeps_lesson_rules(self):
        with tempfile.TemporaryDirectory() as d:
            svc=self.make(d)
            out=svc.save_bus_watch({'name':'Bus home Fri','days':['fri'],'time':'16:05','journey':'return','stop':'','new_stop':{'name':'Town Centre','code':'3800C','lat':'51.02','lon':'-3.10'}})
            leg=svc.bus.config()['return_leg']
            self.assertEqual(leg['schedule']['fri'][0]['time'],'16:05'); self.assertEqual(leg['stops']['town_centre']['code'],'3800C'); self.assertEqual(leg['lesson_end'],{'tue':'15:00'})
            self.assertEqual(svc.bus.config()['schedule']['mon'][0]['time'],'07:29')   # morning untouched
            self.assertIn('To home',[w['journey_label'] for w in out['watches']])
    def test_edit_and_delete_by_id(self):
        with tempfile.TemporaryDirectory() as d:
            svc=self.make(d)
            ident=[w for w in svc.bus_watch_state()['watches'] if w['time']=='07:29'][0]['id']
            out=svc.save_bus_watch({'name':'Early','days':['mon','thu'],'time':'07:35','journey':'morning','stop':'lh'},ident)
            self.assertEqual([(w['time'],w['days']) for w in out['watches'] if w['journey']=='morning'],[('07:35',['mon','thu'])])
            out=svc.delete_bus_watch(out['watches'][0]['id']); self.assertEqual([w for w in out['watches'] if w['journey']=='morning'],[])
            with self.assertRaises(busplan.Invalid): svc.delete_bus_watch(ident)
    def test_validation(self):
        base={'name':'n','days':['mon'],'time':'07:00','journey':'morning','stop':'lh'}
        for bad in ({'name':''},{'days':[]},{'days':['xyz']},{'time':'7:00'},{'time':'25:00'},{'journey':'sideways'},{'stop':'nope'},{'extra':1},{'name':'x'*61}):
            with self.assertRaises(busplan.Invalid,msg=str(bad)): busplan.apply_watch(self.CFG,dict(base,**bad))
        with self.assertRaises(busplan.Invalid): busplan.apply_watch(self.CFG,dict(base,new_stop={'name':'A','code':'!!','lat':1,'lon':1}))
        with self.assertRaises(busplan.Invalid): busplan.apply_watch(self.CFG,dict(base,new_stop={'name':'A','code':'ABC123','lat':99,'lon':1}))
    def test_next_buses_skip_past_and_flag_closed_days(self):
        from zoneinfo import ZoneInfo
        rows=busplan.rule_rows(self.CFG)
        now=datetime(2026,12,14,8,0,tzinfo=ZoneInfo('Europe/London'))   # a Monday, after the 07:29 bus
        nxt=busplan.next_buses(rows,now,'',  '',8,self.CFG['closed'])
        self.assertEqual([(n['when'],n['time']) for n in nxt][:2],[('Tomorrow','15:20'),('Monday 21 Dec','07:29')])   # computed return rule on Tuesday
        self.assertEqual(nxt[1]['closed'],'Holiday')
        self.assertEqual(busplan.next_buses(rows,now,'lh','morning',3)[0]['date'],'2026-12-21')
    def test_lookup_uses_hub_for_live_and_published_rows_as_fallback(self):
        import main
        class HA:
            def get(self,path,timeout=30): return {'state':'2','attributes':{'rows':{'mon':[['Listers Hill','07:29'],['Bus home: High Street','15:20']]}}}
        class Hub:
            enabled=True
            def bus(self,route,stop='',direction='',limit=10): self.args=(route,stop); return {'route':route,'buses':[{'vehicle':'V1','eta_min':4}],'live':True}
        with tempfile.TemporaryDirectory() as d:
            svc=main.Services(d,{'bus_mode':'disabled'},ha=HA()); svc.hub=Hub()
            out=svc.bus_lookup('','30','',now=datetime(2026,12,14,8,0).astimezone())
            self.assertEqual(out['live']['buses'][0]['vehicle'],'V1'); self.assertEqual(svc.hub.args,('30',''))
            self.assertEqual({s['name'] for s in out['stops']},{'Listers Hill','High Street'}); self.assertEqual(out['next'][0]['stop_name'],'High Street')
            svc.hub=datahub.Hub('',''); out=svc.bus_lookup('','30','')
            self.assertIsNone(out['live']); self.assertIn('hub',out['live_note'])
    def test_hub_bus_retries_without_unknown_stop_and_caches(self):
        urls=[]
        class R:
            def __init__(s,b): s.b=b
            def __enter__(s): return s
            def __exit__(s,*a): pass
            def read(s,n): return s.b
        def opener(req,timeout=0):
            urls.append(req.full_url)
            if 'stop=' in req.full_url: raise urllib.error.HTTPError(req.full_url,400,'x',{},None)
            return R(json.dumps({'ok':True,'data':{'route':'30','buses':[{'vehicle':'V','secret':'x','eta_min':3}],'live':True,'window_open':True}}).encode())
        hub=datahub.Hub('http://hub','tok',opener=opener)
        out=hub.bus('30','3800A','inbound'); self.assertEqual(out['buses'],[{'vehicle':'V','eta_min':3}]); self.assertEqual(len(urls),2)
        hub.bus('30','3800A','inbound'); self.assertEqual(len(urls),2)
        self.assertIsNone(hub.bus('bad route!')); self.assertIsNone(datahub.Hub('','').bus('30'))

class CarHistoryTests(unittest.TestCase):
    def test_points_drop_bad_values_and_clamp_to_the_window(self):
        rows=[{'state':'50','last_changed':'2026-12-01T10:00:00+00:00'},{'state':'unavailable','last_changed':'2026-12-01T11:00:00+00:00'},{'state':'60','last_updated':'2026-12-01T12:00:00Z'},'x']
        pts=cars.history_points(rows,0,2**60)
        self.assertEqual([p[1] for p in pts],[50.0,60.0]); self.assertLess(pts[0][0],pts[1][0])
    def test_history_entity_prefers_battery(self):
        self.assertEqual(cars.history_entity({'entities':{'battery':'sensor.b','fuel':'sensor.f'}}),'sensor.b')
        self.assertEqual(cars.history_entity({'entities':{'fuel':'sensor.f'}}),'sensor.f'); self.assertEqual(cars.history_entity({'entities':{}}),'')
    def test_route_is_read_only_cached_and_minimal(self):
        import main
        calls=[]
        class HA:
            def get(self,path,timeout=30):
                calls.append(path)
                if path.startswith('history'): return [[{'state':'40','last_changed':'2026-12-01T10:00:00+00:00'}]]
                return [{'entity_id':'sensor.lim','state':'80'}]
        with tempfile.TemporaryDirectory() as d:
            svc=main.Services.__new__(main.Services); svc.opts={'api_token':'read'}; svc.history_cache={}; svc.ha=HA(); svc.cars=cars.CarStore(Path(d)/'t.sqlite')
            saved=svc.cars.save({'source':'ha_entities','name':'Mini','fuel_type':'electric','entities':{'battery':'sensor.b','charge_limit':'sensor.lim'},'actions':{}})
            out=svc.car_history(saved['id'],48)
            self.assertEqual(out['limit'],80.0); self.assertEqual(len(out['points']),2)   # one recorded state becomes a flat line to now
            self.assertIn('minimal_response',calls[0]); self.assertIn('no_attributes',calls[0])
            n=len(calls); svc.car_history(saved['id'],48); self.assertEqual(len(calls),n)   # cached
            with self.assertRaises(ValueError): svc.car_history('0'*32,48)
            self.assertEqual(ApiTokenTests().call(svc,'GET','/cars/%s/history?hours=48'%saved['id'],'read'),200)
            self.assertEqual(ApiTokenTests().call(svc,'GET','/cars/%s/history'%saved['id']),401)
    def test_allowed_mileage_field_and_attributes(self):
        self.assertIn('allowed_mileage',cars.FIELDS)
        states=[{'entity_id':'sensor.a','state':'11770','attributes':{'unit_of_measurement':'mi','odometer':8069.1,'lease_end_allowance':24000,'junk':'x'}}]
        doc=cars.build('x',cars.validate({'source':'ha_entities','name':'M','fuel_type':'electric','entities':{'allowed_mileage':'sensor.a'},'actions':{}}),states)
        m=doc['metrics']['allowed_mileage']; self.assertEqual((m['odometer'],m['lease_end_allowance']),(8069.1,24000)); self.assertNotIn('junk',m)

    def test_lease_allowance_settings(self):
        base={'source':'ha_entities','name':'M','fuel_type':'electric','entities':{'allowed_mileage':'sensor.a'},'actions':{}}
        self.assertNotIn('annual_allowance',cars.validate(base))
        cfg=cars.validate(dict(base,annual_allowance=8000,lease_end_allowance='24,000'))
        self.assertEqual((cfg['annual_allowance'],cfg['lease_end_allowance']),(8000,24000))
        self.assertNotIn('annual_allowance',cars.validate(dict(base,annual_allowance='',lease_end_allowance=None)))
        for bad in (0,-5,'abc',True,200001,float('nan'),[1]):
            with self.assertRaises(cars.Invalid): cars.validate(dict(base,annual_allowance=bad))
            with self.assertRaises(cars.Invalid): cars.validate(dict(base,lease_end_allowance=bad))
        plain=[{'entity_id':'sensor.a','state':'11770','attributes':{'unit_of_measurement':'mi','odometer':8069.1}}]
        m=cars.build('x',cfg,plain)['metrics']['allowed_mileage']; self.assertEqual((m['annual_allowance'],m['lease_end_allowance']),(8000,24000))
        sensor=[{'entity_id':'sensor.a','state':'11770','attributes':{'annual_allowance':'6000','lease_end_allowance':18000}}]
        m=cars.build('x',cfg,sensor)['metrics']['allowed_mileage']; self.assertEqual((m['annual_allowance'],m['lease_end_allowance']),(6000,18000))
        m=cars.build('x',cars.validate(base),plain)['metrics']['allowed_mileage']; self.assertNotIn('annual_allowance',m)

class LeaseLinkTests(unittest.TestCase):
    BASE={'source':'ha_entities','name':'M','fuel_type':'electric','entities':{},'actions':{}}
    def states(self,**row):
        r=dict({'id':'c1','kind':'car lease','name':'MINI','start':'2025-01-01','miles_per_year':'3650','excess_mile_pence':'6.6'},**row)
        return [{'entity_id':'sensor.lifestyle_money_contracts','state':'2','attributes':{'rows':[r,{'id':'l2','kind':'loan','name':'Loan'}]}}]
    def build(self,states,lease='c1',day=(2025,4,11)):
        cfg=cars.validate(dict(self.BASE,lease_id=lease)) if lease else cars.validate(self.BASE)
        return cars.build('x',cfg,states,datetime(*day,tzinfo=timezone.utc))['metrics'].get('allowed_mileage')
    def test_validate(self):
        self.assertEqual(cars.validate(dict(self.BASE,lease_id=' c1 '))['lease_id'],'c1')
        self.assertNotIn('lease_id',cars.validate(dict(self.BASE,lease_id='')))
        with self.assertRaises(cars.Invalid): cars.validate(dict(self.BASE,lease_id=5))
    def test_allowance_text_numbers_and_rate(self):
        m=self.build(self.states())
        self.assertEqual((m['state'],m['annual_allowance'],m['excess_pence']),('1000',3650.0,6.6))   # 100 days x 3650 / 365
    def test_collection_stops_allowance(self):
        m=self.build(self.states(collection_date='2025-02-10'))
        self.assertEqual(m['state'],'400')
    def test_no_rate(self):
        self.assertNotIn('excess_pence',self.build(self.states(excess_mile_pence='')))
    def test_deleted_or_wrong_kind_lease_keeps_old_display(self):
        self.assertIsNone(self.build(self.states(),lease='gone'))
        self.assertIsNone(self.build(self.states(),lease='l2'))
        self.assertIsNone(self.build([],lease='c1'))
        self.assertIsNone(self.build(self.states(miles_per_year='')))
    def test_lease_wins_over_manual_fields(self):
        cfg=cars.validate(dict(self.BASE,lease_id='c1',annual_allowance=9999))
        m=cars.build('x',cfg,self.states(),datetime(2025,4,11,tzinfo=timezone.utc))['metrics']['allowed_mileage']
        self.assertEqual(m['annual_allowance'],3650.0)
    def test_lease_rows(self):
        self.assertEqual(cars.lease_rows(self.states()),[{'id':'c1','name':'MINI'}]); self.assertEqual(cars.lease_rows([]),[])

class ApiTokenTests(unittest.TestCase):
    def call(self, svc, method, path, token=None, body=None):
        import threading, http.client
        from http.server import ThreadingHTTPServer
        import main
        server=ThreadingHTTPServer(('127.0.0.1',0),main.make_handler(svc))
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            conn=http.client.HTTPConnection('127.0.0.1',server.server_port)
            headers={'Authorization':'Bearer '+token} if token else {}
            data=json.dumps(body).encode() if body is not None else None
            if data: headers.update({'Content-Length':str(len(data)),'Content-Type':'application/json'})
            conn.request(method,path,data,headers); r=conn.getresponse(); return r.status
        finally: server.shutdown(); server.server_close()

    def test_map_tile_route_serves_png_and_rejects_bad_tiles(self):
        import threading, http.client, maptiles
        from http.server import ThreadingHTTPServer
        import main
        class Svc: pass
        with tempfile.TemporaryDirectory() as d:
            svc=Svc(); svc.opts={'api_token':'read'}; svc.tiles=maptiles.Tiles(d,opener=lambda req,timeout=0: type('R',(),{'__enter__':lambda s:s,'__exit__':lambda s,*a:False,'read':lambda s,n=-1:maptiles.PNG+b'x'*20})(),pause=0)
            server=ThreadingHTTPServer(('127.0.0.1',0),main.make_handler(svc)); threading.Thread(target=server.serve_forever,daemon=True).start()
            try:
                def get(path,token='read'):
                    c=http.client.HTTPConnection('127.0.0.1',server.server_port); c.request('GET',path,headers={'Authorization':'Bearer '+token} if token else {}); r=c.getresponse(); return r.status,r.getheader('Content-Type'),r.read()
                st,ct,body=get('/map/tile/15/16000/10600'); self.assertEqual((st,ct),(200,'image/png')); self.assertTrue(body.startswith(maptiles.PNG))
                self.assertEqual(get('/map/tile/15/16000/10600',None)[0],401)
                self.assertEqual(get('/map/tile/3/1/1')[0],400)
                svc.opts['map_enabled']=False; self.assertEqual(get('/map/tile/15/16000/10600')[0],404)
            finally: server.shutdown(); server.server_close()
    def test_read_token_is_read_only_and_admin_token_can_write(self):
        class Svc: pass
        with tempfile.TemporaryDirectory() as d:
            svc=Svc(); svc.opts={'api_token':'read','api_admin_token':'admin'}; svc.cars=cars.CarStore(Path(d)/'t.sqlite'); svc.ha=type('H',(),{'get':lambda self,p:[]})()
            car={'source':'vag_connect','name':'T-Roc','fuel_type':'petrol','entities':{'fuel':'sensor.garage_t_roc_fuel_level'},'actions':{}}
            self.assertEqual(self.call(svc,'POST','/cars/config','read',car),405)
            self.assertEqual(self.call(svc,'POST','/cars/config',None,car),401)
            self.assertEqual(self.call(svc,'POST','/cars/config','admin',car),201)
            self.assertEqual(len(svc.cars.list()),1)
            svc.opts['api_admin_token']=''
            self.assertEqual(self.call(svc,'POST','/cars/config','',car),401)

class HubOpener:
    def __init__(self, data, fail=False): self.data, self.fail, self.requests = data, fail, []
    def __call__(self, request, timeout=0):
        self.requests.append(request)
        if self.fail: raise OSError('down')
        return Response(self.data)

class DataHubTests(unittest.TestCase):
    DOC={'ok':True,'data':{'metrics':{'odometer':{'value':1234,'unit':'mi','updated':'2026-12-07T08:00:00+00:00'},'fuel':{'value':55,'unit':'%','updated':''}}}}
    CONFIG={'name':'Test Car','fuel_type':'petrol','source':'ha_entities','entities':{'odometer':'sensor.t_odo','fuel':'sensor.t_fuel','tyre_fl':'sensor.t_tyre'},'actions':{},'images':{}}
    STATES=[{'entity_id':'sensor.t_odo','state':'1','attributes':{'unit_of_measurement':'km'}},{'entity_id':'sensor.t_fuel','state':'unavailable','attributes':{}},{'entity_id':'sensor.t_tyre','state':'220','attributes':{'unit_of_measurement':'kPa'}}]
    def test_hub_id(self):
        self.assertEqual(datahub.hub_id('Car One-X!'),'car_one-x')
    def test_hub_fields_replace_ha_and_others_stay(self):
        opener=HubOpener(self.DOC); hub=datahub.Hub('http://hub:8870/','tok',opener=opener)
        car=cars.build_all([dict(self.CONFIG,id='a'*32)],self.STATES,hub=hub)[0]
        self.assertEqual(car['metrics']['odometer']['state'],'1234'); self.assertEqual(car['metrics']['odometer']['unit'],'mi')
        self.assertEqual(car['metrics']['fuel']['state'],'55')   # HA had it unavailable, the hub supplies it
        self.assertEqual(car['metrics']['tyre_fl']['state'],'220')   # not a hub field
        self.assertEqual(opener.requests[0].full_url,'http://hub:8870/data/car/test_car')
        self.assertEqual(opener.requests[0].get_header('Authorization'),'Bearer tok')
    def test_hub_down_or_unset_falls_back_to_ha(self):
        for hub in (datahub.Hub('http://hub:8870','tok',opener=HubOpener(None,fail=True)),datahub.Hub('','',opener=HubOpener(self.DOC)),None):
            car=cars.build_all([dict(self.CONFIG,id='a'*32)],self.STATES,hub=hub)[0]
            self.assertEqual(car['metrics']['odometer']['state'],'1'); self.assertNotIn('fuel',car['metrics'])
    def test_not_ok_answer_and_cache(self):
        hub=datahub.Hub('http://hub:8870','tok',opener=HubOpener({'ok':False}),clock=lambda:0)
        self.assertEqual(hub.metrics('Test Car'),{})
        opener=HubOpener(self.DOC); hub=datahub.Hub('http://hub:8870','tok',opener=opener,clock=lambda:0)
        hub.metrics('Test Car'); hub.metrics('Test Car'); self.assertEqual(len(opener.requests),1)
    RAIL={'ok':True,'data':{'from':'ABC','to':'','services':[{'scheduled':'08:00','expected':'08:02','platform':'2','destination':'Example','operator':'Op','cancelled':False}],'updated_at':5,'stale':True,'notice':'late'}}
    def test_rail_from_hub(self):
        opener=HubOpener(self.RAIL); hub=datahub.Hub('http://hub:8870','tok',opener=opener,clock=lambda:0)
        got=hub.rail('ABC','XYZ'); self.assertEqual(got['services'][0]['platform'],'2'); self.assertTrue(got['stale']); self.assertEqual(got['notice'],'late')
        self.assertEqual(opener.requests[0].full_url,'http://hub:8870/data/rail?from=ABC&to=XYZ'); self.assertEqual(opener.requests[0].get_header('Authorization'),'Bearer tok')
        hub.rail('ABC','XYZ'); self.assertEqual(len(opener.requests),1)
    def test_rail_hub_unusable_gives_none(self):
        for hub in (datahub.Hub('http://hub:8870','tok',opener=HubOpener(None,fail=True)),datahub.Hub('','',opener=HubOpener(self.RAIL)),datahub.Hub('http://hub:8870','tok',opener=HubOpener({'ok':False})),datahub.Hub('http://hub:8870','tok',opener=HubOpener({'ok':True,'data':{'services':'x'}}))):
            self.assertIsNone(hub.rail('ABC'))
    FLIGHT={'ok':True,'data':{'callsign':'BAW123','found':True,'state':'airborne','airborne':True,'lat':51.47,'lon':-0.45,'altitude_m':10350,'speed_kmh':828,'heading_deg':271,'last_contact':'2026-12-14T10:00:00Z','origin_country':'United Kingdom','source':'opensky','updated_at':5,'stale':True,'notice':'old','note':'n','secret':'x'}}
    def test_flight_from_hub(self):
        opener=HubOpener(self.FLIGHT); hub=datahub.Hub('http://hub:8870','tok',opener=opener,clock=lambda:0)
        got=hub.flight('ba 123'); self.assertEqual(got['callsign'],'BAW123'); self.assertTrue(got['airborne']); self.assertTrue(got['stale']); self.assertEqual(got['notice'],'old'); self.assertNotIn('secret',got)
        self.assertEqual(opener.requests[0].full_url,'http://hub:8870/data/flights?callsign=BA123'); self.assertEqual(opener.requests[0].get_header('Authorization'),'Bearer tok')
        hub.flight('BA123'); self.assertEqual(len(opener.requests),1)
        self.assertEqual(hub.flight('BAW123')['found'],True)
    SCHEDULE={'ok':True,'data':{'flight':'BA2037','date':'2027-07-30','configured':True,'found':True,'airline':'British Airways','status':'expected','status_text':'Expected','delay_minutes':25,'aircraft':'Airbus A320','legs':1,'source':'aerodatabox','updated_at':5,'stale':False,'cached':True,'notice':'',
        'departure':{'airport':{'iata':'LHR','name':'London Heathrow','city':'London','timezone':'Europe/London','x':1},'scheduled_local':'2027-07-30T09:00+01:00','scheduled_utc':'2027-07-30T08:00Z','revised_local':None,'terminal':'5','gate':None,'baggage_belt':None,'secret':'x'},
        'arrival':{'airport':{'iata':'AGP','name':'Malaga','city':'Malaga','timezone':'Europe/Madrid'},'scheduled_local':'2027-07-30T12:10+02:00','scheduled_utc':'2027-07-30T10:10Z','revised_local':'2027-07-30T12:35+02:00','terminal':'2','gate':'B4','baggage_belt':'3'},'secret':'x'}}
    def test_flight_schedule_from_hub(self):
        opener=HubOpener(self.SCHEDULE); hub=datahub.Hub('http://hub:8870','tok',opener=opener,clock=lambda:0)
        got=hub.flight_schedule('ba 2037','2027-07-30'); self.assertTrue(got['found']); self.assertEqual(got['departure']['airport']['iata'],'LHR'); self.assertEqual(got['arrival']['gate'],'B4'); self.assertEqual(got['delay_minutes'],25)
        self.assertNotIn('secret',got); self.assertNotIn('secret',got['departure']); self.assertNotIn('x',got['departure']['airport'])
        self.assertEqual(opener.requests[0].full_url,'http://hub:8870/data/flight_schedule?flight=BA2037&date=2027-07-30'); self.assertEqual(opener.requests[0].get_header('Authorization'),'Bearer tok')
        hub.flight_schedule('BA2037','2027-07-30'); self.assertEqual(len(opener.requests),1)
        hub.clock=lambda:601; hub.flight_schedule('BA2037','2027-07-30'); self.assertEqual(len(opener.requests),2)
    def test_flight_schedule_not_configured_and_not_found(self):
        got=datahub.Hub('http://hub:8870','tok',opener=HubOpener({'ok':True,'data':{'flight':'BA2037','date':'2027-07-30','configured':False,'found':False,'notice':'not set up'}})).flight_schedule('BA2037','2027-07-30')
        self.assertEqual((got['configured'],got['found'],got['notice']),(False,False,'not set up'))
        got=datahub.Hub('http://hub:8870','tok',opener=HubOpener({'ok':True,'data':{'found':False,'note':'nothing'}})).flight_schedule('BA2037','2027-07-30'); self.assertEqual((got['configured'],got['found'],got['note']),(True,False,'nothing'))
    def test_flight_schedule_unusable_gives_none(self):
        for hub in (datahub.Hub('http://hub:8870','tok',opener=HubOpener(None,fail=True)),datahub.Hub('','',opener=HubOpener(self.SCHEDULE)),datahub.Hub('http://hub:8870','tok',opener=HubOpener({'ok':False})),datahub.Hub('http://hub:8870','tok',opener=HubOpener({'ok':True,'data':{'x':1}}))):
            self.assertIsNone(hub.flight_schedule('BA2037','2027-07-30'))
        opener=HubOpener(self.SCHEDULE); hub=datahub.Hub('http://hub:8870','tok',opener=opener)
        for f,d in (('a/b?x=1','2027-07-30'),('BA2037','2027-7-30'),('BA2037',''),('BA2037','2027-07-30&x=1')): self.assertIsNone(hub.flight_schedule(f,d))
        self.assertEqual(opener.requests,[])
    def test_flight_hub_unusable_gives_none(self):
        for hub in (datahub.Hub('http://hub:8870','tok',opener=HubOpener(None,fail=True)),datahub.Hub('','',opener=HubOpener(self.FLIGHT)),datahub.Hub('http://hub:8870','tok',opener=HubOpener({'ok':False})),datahub.Hub('http://hub:8870','tok',opener=HubOpener({'ok':True,'data':{'x':1}}))):
            self.assertIsNone(hub.flight('BAW123'))
        opener=HubOpener(self.FLIGHT); self.assertIsNone(datahub.Hub('http://hub:8870','tok',opener=opener).flight('a/b?x=1')); self.assertEqual(opener.requests,[])
    def test_services_flights_list_and_status(self):
        import tempfile, main
        svc=main.Services(tempfile.mkdtemp(),{'data_url':'http://hub:8870','data_token':'tok'},ha=object())
        class Both:
            requests=[]
            def __call__(o,request,timeout=0):
                o.requests.append(request); return Response(self.SCHEDULE if '/flight_schedule' in request.full_url else self.FLIGHT)
        svc.hub.opener=Both(); now=datetime(2027,7,30,10,tzinfo=timezone.utc)
        svc.store.save({'kind':'flight','name':'Holiday','callsign':'ba 123'})
        svc.store.save({'kind':'flight','name':'Soon','callsign':'BA124','date':'2027-07-30'})
        svc.store.save({'kind':'flight','name':'Later','callsign':'BA125','date':'2027-09-01'})
        svc.store.save({'kind':'flight','name':'Gone','callsign':'BA126','date':'2027-07-01'})
        svc.store.save({'kind':'flight','name':'Yesterday','callsign':'BA127','date':'2027-07-29'})
        with svc.store.db() as db: db.execute('INSERT INTO items(id,kind,name,data) VALUES(?,?,?,?)',('a'*32,'flight','Old',json.dumps({'kind':'flight','name':'Old','entities':{'status':'sensor.f'}})))   # no callsign: not listed, no hub call
        out=svc.flights(now); self.assertTrue(out['configured']); by={f['name']:f for f in out['flights']}
        self.assertEqual(sorted(by),['Gone','Holiday','Later','Soon','Yesterday'])
        self.assertEqual((by['Holiday']['callsign'],by['Holiday']['phase'],by['Holiday']['date']),('BA123','undated','')); self.assertTrue(by['Holiday']['flight']['found']); self.assertIsNone(by['Holiday']['schedule'])
        self.assertEqual((by['Soon']['phase'],by['Soon']['days_until']),('active',0)); self.assertTrue(by['Soon']['available']); self.assertTrue(by['Soon']['schedule_available'])
        self.assertEqual((by['Later']['phase'],by['Later']['days_until'],by['Later']['available'],by['Later']['flight']),('upcoming',33,False,None)); self.assertTrue(by['Later']['schedule']['found'])      # schedule weeks ahead, no OpenSky
        self.assertEqual((by['Yesterday']['phase'],by['Yesterday']['available'],by['Yesterday']['schedule_available']),('active',True,True))
        self.assertEqual((by['Gone']['phase'],by['Gone']['available'],by['Gone']['schedule']),('past',False,None))
        asked=sorted(r.full_url for r in svc.hub.opener.requests)
        self.assertEqual(asked,['http://hub:8870/data/flight_schedule?flight=BA124&date=2027-07-30','http://hub:8870/data/flight_schedule?flight=BA125&date=2027-09-01','http://hub:8870/data/flight_schedule?flight=BA127&date=2027-07-29',
                                'http://hub:8870/data/flights?callsign=BA123','http://hub:8870/data/flights?callsign=BA124','http://hub:8870/data/flights?callsign=BA127'])   # long past never reaches the hub; OpenSky only on the day and the day after
        svc.hub.opener=HubOpener(None,fail=True); svc.hub._cache.clear()
        self.assertEqual(svc.flight_status('BAW123'),{'configured':True,'available':False,'flight':None,'schedule':None,'schedule_available':False,'date':'','phase':'undated','days_until':None})
        self.assertEqual(main.Services(tempfile.mkdtemp(),{},ha=object()).flight_status('BAW123'),{'configured':False,'available':False,'flight':None,'schedule':None,'schedule_available':False,'date':'','phase':'undated','days_until':None})
        with self.assertRaises(ValueError): svc.flight_status('BAW123','2027-02-30')
    def test_departures_hub_first_then_local(self):
        import tempfile, main
        svc=main.Services(tempfile.mkdtemp(),{'data_url':'http://hub:8870','data_token':'tok'},ha=object())
        svc.hub.opener=HubOpener(self.RAIL)
        self.assertEqual(svc.departures('abc')['services'][0]['destination'],'Example')
        svc.hub.opener=HubOpener(None,fail=True); svc.hub._cache.clear()
        with self.assertRaisesRegex(rail.RailError,'Configure the Realtime Trains token'): svc.departures('abc')   # hub down, no local token: old behaviour
        with self.assertRaises(ValueError): svc.departures('a b')
    def test_real_fake_server(self):
        import http.server, threading
        seen=[]
        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(h):
                seen.append((h.path,h.headers.get('Authorization')))
                body=json.dumps(DataHubTests.DOC).encode(); h.send_response(200); h.send_header('Content-Length',str(len(body))); h.end_headers(); h.wfile.write(body)
            def log_message(h,*a): pass
        srv=http.server.HTTPServer(('127.0.0.1',0),H); threading.Thread(target=srv.serve_forever,daemon=True).start(); self.addCleanup(srv.server_close); self.addCleanup(srv.shutdown)
        hub=datahub.Hub('http://127.0.0.1:%d'%srv.server_port,'tok')
        self.assertEqual(hub.metrics('Test Car')['odometer']['state'],'1234'); self.assertEqual(seen,[('/data/car/test_car','Bearer tok')])

if __name__=='__main__': unittest.main()
