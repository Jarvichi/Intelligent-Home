"""Standard failure and startup lines (ihlib.log). Made-up values only, no network."""
import os, sys, threading, unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import logfail
import router as R

OPTS = {'discord_token': 'made-up-bot-value', 'modules': [{'name': 'demo', 'signing_key': 'made-up-module-value'}],
        'extra_channels': [{'key': 'approvals', 'id': '1234'}], 'personas': 'one=made-up-persona-value,two=other-persona-value',
        'brain_webhook_id': 'made-up-hook-value'}


def bad_poll(key):
    raise ValueError('bad reply made-up-bot-value')


class StandardLog(unittest.TestCase):
    def setUp(self):
        logfail.set_secrets(OPTS, env={'SUPERVISOR_TOKEN': 'made-up-supervisor-value'})

    def tearDown(self):
        logfail.set_secrets({}, env={})

    def test_failure_line_has_type_and_reason_and_no_secret(self):
        out = []
        text = ' '.join(['database is locked', 'made-up-bot-value', 'made-up-module-value', 'made-up-persona-value',
                         'other-persona-value', 'made-up-hook-value', 'made-up-supervisor-value'])
        logfail.report(out.append, 'test: secrets', OSError(text))
        self.assertEqual(out, ['test: secrets failed: OSError: database is locked *** *** *** *** *** ***'])

    def test_channel_keys_are_not_hidden(self):
        out = []
        logfail.report(out.append, 'test: channel key', KeyError('approvals'))
        self.assertIn('approvals', out[0])

    def test_router_poll_failure_uses_the_standard_line(self):
        out = []
        router = R.Router.__new__(R.Router)
        router.channels, router.stats, router.log = {'house': '1'}, {'poll_errors': 0}, out.append
        router.poll_channel = bad_poll
        router.claims = {'house': [object()]}
        router.lock, router.clock = threading.RLock(), lambda: 0
        router.poll_once()
        self.assertEqual(out, ['router: poll of a channel failed: ValueError: bad reply ***'])

    def test_startup_line(self):
        out = []
        logfail.startup(out.append, 'ih_discord', '1.2.3', data='/data', state='transport only')
        self.assertEqual(out, ['ih_discord 1.2.3 starting: data=/data state=transport only'])


if __name__ == '__main__':
    unittest.main()
