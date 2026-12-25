"""Standard failure logging (ihlib.log.report): type and reason in the line, secret option values never."""
import pathlib, sys, tempfile, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'app'))
import cooking, freshdates, weeklypost
from ihlib import log as ihlog

SECRET = 'sekret-value-123'


class StandardLog(unittest.TestCase):
    def setUp(self):
        ihlog._last.clear()
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.lines = []
        opts = cooking.load_options('/nonexistent/options.json')
        opts['ha_token'] = SECRET
        opts['publish_webhook_url'] = 'http://example.invalid/hook-abc123'
        self.st = cooking.Store(self.tmp.name, self.tmp.name, opts, log=self.lines.append)

    def test_publisher_failure_has_type_reason_and_no_secret(self):
        def plan():
            raise ValueError('bad row 4 near sekret-value-123 and http://example.invalid/hook-abc123')
        self.st.plan = plan
        self.assertEqual(freshdates.Publisher(self.st, object(), log=self.st.log).once(), 'failed')
        text = '\n'.join(self.lines)
        self.assertIn('failed: ValueError: bad row 4', text)
        self.assertNotIn(SECRET, text)
        self.assertNotIn('hook-abc123', text)

    def test_engine_and_poster_use_the_same_scrubbing(self):
        en = self.st.make_engine()

        def boom():
            raise RuntimeError('oven said no to sekret-value-123')
        en._safe(boom)
        self.st.clashes = lambda days, today: boom()
        poster = weeklypost.ClashPoster(self.st, now=lambda: weeklypost.datetime(2026, 12, 6, 9, 30))
        self.st.opts['clash_post_enabled'] = True
        self.assertEqual(poster.tick(), 'failed')
        text = '\n'.join(self.lines)
        self.assertIn('oven action failed: RuntimeError: oven said no', text)
        self.assertIn('clash post compute failed: RuntimeError: oven said no', text)
        self.assertNotIn(SECRET, text)

    def test_startup_line(self):
        line = ihlog.startup(self.lines.append, 'ih_cooking', cooking.VERSION, secrets=self.st.secrets, data=self.st.data)
        self.assertTrue(line.startswith('ih_cooking %s starting' % cooking.VERSION))
        self.assertNotIn(SECRET, line)


if __name__ == '__main__':
    unittest.main()
