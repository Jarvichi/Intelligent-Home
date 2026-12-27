"""ih_data bus_times topic: a small made-up timetable file, no network."""
import io, os, sys, tempfile, time, unittest, zipfile
from datetime import date, datetime
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
from providers import bus_times as bt

TZ = ZoneInfo('Europe/London')


def at(*a):
    return datetime(*a, tzinfo=TZ).timestamp()


FEED = {
    'agency.txt': 'agency_id,agency_name\nA1,Example Buses\n',
    'stops.txt': 'stop_id,stop_name,stop_lat,stop_lon\nS1,Market Street,51.000,-3.000\nS2,High Street,51.050,-3.000\nS3,Far Away,55.000,-3.000\nS4,Lonely Lane,51.020,-3.100\n',
    'routes.txt': 'route_id,agency_id,route_short_name\nR1,A1,7\n',
    'trips.txt': 'route_id,service_id,trip_id,trip_headsign\nR1,WK,T1,Hillton\nR1,WK,T2,Hillton\nR1,NIGHT,T3,Hillton\n',
    'stop_times.txt': ('trip_id,arrival_time,departure_time,stop_id,stop_sequence,pickup_type,drop_off_type\n'
                       'T1,09:00:00,09:00:00,S1,0,0,0\nT1,09:20:00,09:20:00,S2,1,0,0\nT1,12:00:00,12:00:00,S3,2,0,0\n'
                       'T2,08:00:00,08:00:00,S1,0,0,0\nT2,08:20:00,08:20:00,S2,1,0,0\n'
                       'T3,24:30:00,24:30:00,S1,0,0,0\nT3,24:50:00,24:50:00,S2,1,0,0\n'),
    'calendar.txt': ('service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n'
                     'WK,1,1,1,1,1,0,0,20260101,20260630\nNIGHT,0,0,0,0,1,0,0,20260101,20260630\n'),
    'calendar_dates.txt': 'service_id,date,exception_type\nWK,20260309,2\nWK,20260314,1\n',
    'feed_info.txt': 'feed_start_date,feed_end_date\n20260101,20261231\n',
}


def zip_bytes():
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w') as z:
        for k, v in FEED.items():
            z.writestr(k, v)
    return b.getvalue()


class HA:
    def get(self, path, timeout=0):
        return {'attributes': {'latitude': 51.0, 'longitude': -3.0}}


class Geo:
    PLACES = {'oldtown': (51.0, -3.0), 'newtown': (51.05, -3.0), 'lonely': (51.02, -3.1)}

    def geocode(self, q, now):
        p = self.PLACES.get(q.lower())
        return ({'lat': p[0], 'lon': p[1]} if p else None), q, False


class BusTimesTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.now = at(2026, 3, 1, 3, 0)
        data = zip_bytes()
        self.bt = bt.BusTimes({}, ha=HA(), path=os.path.join(self.dir.name, 'b.sqlite'), geo=Geo(), clock=lambda: self.now, opener=lambda req, timeout=0: io.BytesIO(data))

    def tearDown(self):
        self.dir.cleanup()

    def ask(self, day, src='Oldtown', dst='Newtown'):
        return bt.get(self.bt, {'from': src, 'to': dst, 'date': day}, self.now)

    def test_not_downloaded_is_unknown(self):
        self.assertFalse(self.ask('2026-03-02')['known'])

    def test_download_only_keeps_nearby_and_removes_zip(self):
        self.assertTrue(self.bt.due())
        self.assertEqual(self.bt.refresh(), 3)
        self.assertFalse(self.bt.due())
        self.assertEqual(os.listdir(self.dir.name), ['b.sqlite'])

    def test_due_only_at_night(self):
        self.now = at(2026, 3, 1, 14, 0)
        self.assertFalse(self.bt.due())

    def test_weekday_saturday_and_exceptions(self):
        self.bt.refresh()
        d = self.ask('2026-03-02')     # Monday
        self.assertEqual([(j['leave'], j['arrive']) for j in d['journeys']], [('08:00', '08:20'), ('09:00', '09:20')])
        self.assertEqual(d['journeys'][0]['operator'], 'Example Buses')
        for closed in ('2026-03-08', '2026-03-09'):       # Sunday; a Monday removed by the feed
            d = self.ask(closed)
            self.assertEqual((d['known'], d['journeys']), (True, []), closed)
            self.assertIn('No direct buses', d['answer'])
        self.assertEqual(len(self.ask('2026-03-14')['journeys']), 3)      # added Saturday, plus Friday's night bus

    def test_after_midnight_belongs_to_both_days(self):
        self.bt.refresh()
        self.assertEqual(self.ask('2026-03-06')['journeys'][-1]['leave'], '00:30 (next day)')
        self.assertEqual(self.ask('2026-03-07')['journeys'][0]['leave'], '00:30')

    def test_unknown_never_no_buses(self):
        self.bt.refresh()
        for d in (self.ask('2025-12-01'), self.ask('2027-02-01'), self.ask('2026-08-03'), self.ask('2026-03-02', 'Newtown', 'Oldtown'),
                  self.ask('2026-03-02', 'Oldtown', 'Lonely'), self.ask('2026-03-02', 'Nowhere')):
            self.assertFalse(d['known'], d)
            self.assertNotIn('No direct buses', d['answer'])

    def test_stop_names_and_holiday_note(self):
        self.bt.refresh()
        self.assertEqual(len(self.ask('2026-03-02', 'Market Street', 'High Street')['journeys']), 2)
        self.assertEqual(len(self.ask('2026-03-02', 'Market, Oldtown')['journeys']), 2)
        self.assertIn('check_operator', self.ask('2026-04-03'))        # Good Friday
        self.assertNotIn('check_operator', self.ask('2026-03-02'))
        self.assertIn('Timetables fetched 2026-03-01', bt.text(self.ask('2026-03-02')))

    def test_bad_params(self):
        for p in ({'from': 'a'}, {'from': 'a', 'to': 'b', 'date': 'tomorrow'}, {'from': 'a', 'to': 'b', 'date': '2026-02-30'}):
            with self.assertRaises(ValueError):
                bt.get(self.bt, p, self.now)

    def test_holidays(self):
        for d in (date(2026, 12, 24), date(2027, 1, 2), date(2027, 3, 29), date(2027, 5, 31), date(2027, 8, 30)):
            self.assertTrue(bt.holiday(d), d)
        self.assertFalse(bt.holiday(date(2027, 3, 10)))


if __name__ == '__main__':
    unittest.main()
