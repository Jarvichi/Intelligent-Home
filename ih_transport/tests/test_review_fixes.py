"""A broken HTTP reply does not end the bus thread; mpg counts every litre between two full fills."""
import http.client, pathlib, sys, tempfile, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'app'))
import bus
import fuel


class Stop(Exception):
    pass


class Broken:
    def open(self, *a, **k):
        raise http.client.IncompleteRead(b'')


class BusLoop(unittest.TestCase):
    def mk(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        return bus.Bus(t.name, {'bus_mode': 'live', 'jobs_url': 'http://jobs'}, ha=object(), opener=Broken())

    def test_broken_status_reply_blocks_the_pass(self):
        self.assertEqual(self.mk().run_once()['state'], 'blocked')

    def test_loop_survives_an_unexpected_error(self):
        b = self.mk(); passes = []
        def run_once():
            passes.append(1); raise RuntimeError('x')
        b.run_once = run_once
        b.loop(stop=lambda: len(passes) >= 2, sleep=lambda s: None)
        self.assertEqual(len(passes), 2); self.assertEqual(b.last['state'], 'error')


class Mpg(unittest.TestCase):
    def row(self, litres, odo, full=True, day=1):
        return {'date': '2026-12-%02d' % day, 'litres': litres, 'cost_gbp': litres, 'odometer': odo, 'full': full}

    def test_partial_fills_count(self):
        out = fuel.compute([self.row(40, 1000, day=1), self.row(20, 1200, full=False, day=2), self.row(20, 1400, day=3)])
        self.assertEqual(out['mpg'], round(400 / (40 / fuel.GAL), 1))
        self.assertEqual(out['ppm'], 10.0)

    def test_full_fill_without_odometer_counts(self):
        out = fuel.compute([self.row(40, 1000, day=1), self.row(30, None, day=2), self.row(10, 1400, day=3)])
        self.assertEqual(out['mpg'], round(400 / (40 / fuel.GAL), 1))


if __name__ == '__main__': unittest.main()
