import datetime
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'app'))
import collection_tasks
import last_good

SOURCES=[{'entity':'sensor.one','label':'Example A'}]
UTC=datetime.timezone.utc
def sensor(*dates,state='ok'):
    return {'state':state,'attributes':{day:'event' for day in dates}}
def day(d,hour=6):
    return datetime.datetime(2026,12,d,hour,0,tzinfo=UTC)
def read(values,now,cache):
    return collection_tasks.Collections(SOURCES,'',values.get,lambda:now,cache=cache).read()

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.cache=last_good.open_cache(self.tmp.name+'/ih.db');self.assertIsNotNone(self.cache)
    def test_good_fetch_is_cached(self):
        feed=read({'sensor.one':sensor('2026-12-16')},day(13),self.cache)
        self.assertTrue(feed['complete']);self.assertNotIn('stale',feed)
        self.assertEqual(self.cache.recall('sensor.one',day(13))[0],['2026-12-16'])
    def test_unavailable_uses_cache(self):
        read({'sensor.one':sensor('2026-12-16')},day(13),self.cache)
        for value in ({'sensor.one':sensor(state='unavailable')},{}):
            collections=collection_tasks.Collections(SOURCES,'',value.get,lambda:day(14),cache=self.cache)
            feed=collections.read()
            self.assertTrue(feed['complete']);self.assertTrue(feed['stale']);self.assertEqual(feed['stale_since'],day(13).isoformat())
            self.assertIn('Example A',feed['items'][0]['title']);self.assertIn('Wed 16 Dec',feed['items'][0]['title'])
            self.assertTrue(collections.status()['stale']);self.assertEqual(collections.status()['stale_sources'][0]['entity'],'sensor.one')
    def test_recovery_clears_stale(self):
        read({'sensor.one':sensor('2026-12-16')},day(13),self.cache)
        collections=collection_tasks.Collections(SOURCES,'',{'sensor.one':sensor('2026-12-17')}.get,lambda:day(14),cache=self.cache)
        feed=collections.read();self.assertNotIn('stale',feed);self.assertFalse(collections.status()['stale'])
    def test_expired_cache_is_incomplete(self):
        read({'sensor.one':sensor('2026-12-16')},day(13),self.cache)
        feed=read({},day(17),self.cache)  # all cached dates are in the past
        self.assertFalse(feed['complete']);self.assertEqual(feed['items'],[]);self.assertNotIn('stale',feed)
    def test_old_cache_is_incomplete(self):
        self.cache.remember('sensor.one',['2027-01-30'],day(1))
        self.assertFalse(read({},day(16),self.cache)['complete'])  # 15 days old
        self.assertTrue(read({},day(14),self.cache)['complete'])   # 13 days old
    def test_empty_cache_is_incomplete(self):
        feed=read({},day(13),self.cache);self.assertFalse(feed['complete']);self.assertNotIn('stale',feed)
        self.assertFalse(read({},day(13),None)['complete'])
    def test_empty_good_fetch_does_not_wipe_cache(self):
        read({'sensor.one':sensor('2026-12-16')},day(13),self.cache)
        read({'sensor.one':sensor()},day(13),self.cache)
        self.assertEqual(self.cache.recall('sensor.one',day(13))[0],['2026-12-16'])
    def test_bad_entry_ignored(self):
        self.cache.kv.set('sensor.one',{'dates':'x','seen_at':'nope'})
        self.assertFalse(read({},day(13),self.cache)['complete'])

class SeedTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.cache=last_good.open_cache(self.tmp.name+'/ih.db')
    def feed(self,seed,values=None,now=None):
        return collection_tasks.Collections(SOURCES,'',(values or {}).get,lambda:now or day(14),cache=self.cache,seed=seed).read()
    def entry(self,**kw):
        e={'entity':'sensor.one','dates':['2026-12-16'],'seen_at':day(12).isoformat()};e.update(kw);return e
    def test_seed_fills_empty_cache(self):
        feed=self.feed([self.entry()])
        self.assertTrue(feed['complete']);self.assertTrue(feed['stale']);self.assertEqual(len(feed['items']),1)
        self.assertEqual(self.cache.recall('sensor.one',day(14))[1],day(12).isoformat())
    def test_seed_does_not_overwrite_real_entry(self):
        self.cache.remember('sensor.one',['2026-12-20'],day(13))
        self.feed([self.entry()])
        self.assertEqual(self.cache.recall('sensor.one',day(14))[0],['2026-12-20'])
    def test_seed_does_not_overwrite_after_good_read(self):
        self.feed([self.entry()],{'sensor.one':sensor('2026-12-18')})
        self.feed([self.entry()])
        self.assertEqual(self.cache.recall('sensor.one',day(14))[0],['2026-12-18'])
    def test_expired_seed_ignored(self):
        feed=self.feed([self.entry(seen_at='2026-11-01T06:00:00+00:00')])
        self.assertFalse(feed['complete'])
    def test_unconfigured_entity_ignored(self):
        self.feed([self.entry(entity='sensor.other')])
        self.assertEqual(self.cache.recall('sensor.other',day(14)),([],None))
    def test_malformed_entries_ignored(self):
        bad=[None,'x',{},{'entity':'sensor.one'},self.entry(dates='2026-12-16'),self.entry(seen_at='nope'),self.entry(dates=[5]),self.entry(seen_at=None)]
        self.assertFalse(self.feed(bad)['complete'])
        self.assertFalse(self.feed('junk')['complete'])

if __name__=='__main__':unittest.main()
