import datetime
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'app'))
import collection_tasks
import last_good

SRC=[{'entity':'sensor.one','label':'Example A'}]
CAL='calendar.example'
UTC=datetime.timezone.utc
NOW=datetime.datetime(2026,12,13,6,0,tzinfo=UTC)
GOOD={'state':'ok','attributes':{'2026-12-16':'event'}}
DOWN={'state':'unavailable','attributes':{}}

def make(values,cal=CAL,cache=None):
    return collection_tasks.Collections(SRC,cal,values.get,lambda:NOW,cache=cache)

class Tests(unittest.TestCase):
    def test_calendar_down_live_sources_complete(self):
        for cal in (DOWN,{'state':'unknown','attributes':{}},None):
            c=make({'sensor.one':GOOD,CAL:cal});feed=c.read()
            self.assertTrue(feed['complete']);self.assertEqual(len(feed['items']),1);self.assertTrue(c.status()['calendar_unavailable'])
    def test_calendar_ok_not_flagged(self):
        c=make({'sensor.one':GOOD,CAL:{'state':'off','attributes':{}}});self.assertTrue(c.read()['complete']);self.assertFalse(c.status()['calendar_unavailable'])
    def test_calendar_down_cached_sources_complete(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache=last_good.open_cache(tmp+'/ih.db')
            make({'sensor.one':GOOD,CAL:DOWN},cache=cache).read()
            c=make({'sensor.one':DOWN,CAL:DOWN},cache=cache);feed=c.read()
            self.assertTrue(feed['complete']);self.assertTrue(feed['stale'])
            self.assertTrue(c.status()['calendar_unavailable']);self.assertTrue(c.status()['stale'])
    def test_calendar_down_source_without_data_incomplete(self):
        self.assertFalse(make({'sensor.one':DOWN,CAL:DOWN}).read()['complete'])
    def test_invalid_calendar_id_incomplete(self):
        self.assertFalse(make({'sensor.one':GOOD},cal='calendar.Bad-Id').read()['complete'])
