"""Regression: per-request feed reads must not leak sqlite connections (fds) or threads."""
import datetime
import gc
import os
import pathlib
import sys
import tempfile
import threading
import unittest

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'app'))
import collection_tasks
import dishwasher
import last_good

UTC=datetime.timezone.utc
NOW=datetime.datetime(2026,12,13,6,0,tzinfo=UTC)
SOURCES=[{'entity':'sensor.one','label':'Example A'}]

def fds():return len(os.listdir('/proc/self/fd'))

class Tests(unittest.TestCase):
    def test_repeated_reads_keep_fds_and_threads_flat(self):
        if not os.path.isdir('/proc/self/fd'):self.skipTest('needs /proc')
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        cache=last_good.open_cache(tmp.name+'/ih.db');self.assertIsNotNone(cache)
        values={'sensor.one':{'state':'ok','attributes':{'2026-12-16':'event'}}}
        bins=collection_tasks.Collections(SOURCES,'',values.get,lambda:NOW,cache=cache,seed=[{'entity':'sensor.one','dates':['2026-12-16'],'seen_at':NOW.isoformat()}])
        combined=dishwasher.Combined(bins,bins)
        combined.read()  # warm up
        gc.collect();before_fds,before_threads,before_cons=fds(),threading.active_count(),len(cache.kv.db._all)
        for i in range(40):
            if i%2:values.pop('sensor.one',None)  # alternate live (remember) and outage (recall)
            else:values['sensor.one']={'state':'ok','attributes':{'2026-12-16':'event'}}
            result=combined.read();self.assertTrue(result['complete'])
        gc.collect()
        self.assertLessEqual(fds(),before_fds+2)
        self.assertEqual(threading.active_count(),before_threads)
        self.assertEqual(len(cache.kv.db._all),before_cons)

if __name__=='__main__':unittest.main()
