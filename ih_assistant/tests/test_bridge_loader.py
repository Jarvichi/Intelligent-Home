"""Host loader for the bridge (task #576): sync from origin/main, keep the old copy on any problem, run the client in the loader's own namespace."""
import importlib.util
import os
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
LOADER = os.path.join(HERE, '..', 'bridge', 'host_loader.py')
CLIENT = os.path.join(HERE, '..', 'bridge', 'assistant_bridge.py')


def load():
    os.environ['IH_LOADER_NO_RUN'] = '1'
    spec = importlib.util.spec_from_file_location('host_loader_t', LOADER)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class R:
    def __init__(self, out='', code=0):
        self.stdout, self.returncode = out, code


GOOD = 'def main():\n    print("synced client")\nVALUE = 7\n'


class Sync(unittest.TestCase):
    def setUp(self):
        self.m = load()
        self.dir = tempfile.mkdtemp()
        self.synced = os.path.join(self.dir, 'assistant_bridge_synced.py')

    def git_ok(self, args, timeout):
        return R(GOOD) if args[0] == 'show' else R()

    def test_first_sync_writes_the_copy(self):
        self.assertEqual(self.m.sync(git=self.git_ok, synced=self.synced), 'updated')
        self.assertEqual(open(self.synced).read(), GOOD)

    def test_fresh_copy_is_not_fetched_again(self):
        open(self.synced, 'w').write('old')
        calls = []
        self.assertEqual(self.m.sync(git=lambda a, t: calls.append(a) or R(GOOD), synced=self.synced), 'fresh')
        self.assertEqual(calls, [])

    def test_stale_copy_is_replaced(self):
        open(self.synced, 'w').write('old')
        os.utime(self.synced, (time.time() - 7200,) * 2)
        self.assertEqual(self.m.sync(git=self.git_ok, synced=self.synced), 'updated')
        self.assertEqual(open(self.synced).read(), GOOD)

    def test_failure_keeps_the_old_copy_and_does_not_retry_for_an_hour(self):
        open(self.synced, 'w').write('old copy def main')
        os.utime(self.synced, (time.time() - 7200,) * 2)
        def boom(a, t): raise subprocess.TimeoutExpired('git', t)
        self.assertEqual(self.m.sync(git=boom, synced=self.synced), 'kept')
        self.assertEqual(open(self.synced).read(), 'old copy def main')
        self.assertEqual(self.m.sync(git=boom, synced=self.synced), 'fresh')   # the hour was claimed first

    def test_no_copy_and_no_repo_is_none(self):
        def boom(a, t): raise OSError('no git')
        self.assertEqual(self.m.sync(git=boom, synced=self.synced), 'none')

    def test_bad_content_is_rejected(self):
        open(self.synced, 'w').write('old copy def main')
        os.utime(self.synced, (time.time() - 7200,) * 2)
        for bad in (R('', 128), R('print(1)'), R('def main(:\n')):
            os.utime(self.synced, (time.time() - 7200,) * 2)
            self.assertEqual(self.m.sync(git=lambda a, t, b=bad: b, synced=self.synced), 'kept')
        self.assertEqual(open(self.synced).read(), 'old copy def main')

    def test_source_path_prefers_the_synced_copy(self):
        local = os.path.join(self.dir, 'local.py')
        self.assertEqual(self.m.source_path(self.synced, local), local)
        open(self.synced, 'w').write(GOOD)
        self.assertEqual(self.m.source_path(self.synced, local), self.synced)


class RunsClient(unittest.TestCase):
    def test_loader_runs_the_client_as_main_and_as_a_module(self):
        d = tempfile.mkdtemp()
        loader = os.path.join(d, 'assistant_bridge.py')
        open(loader, 'w').write(open(LOADER).read().replace("REPO = os.environ.get('IH_REPO_CLONE', '/homeassistant/claude_scripts/ih/repo')", "REPO = '/nonexistent'"))
        open(os.path.join(d, 'assistant_bridge_local.py'), 'w').write(open(CLIENT).read())
        env = dict(os.environ, IH_LOADER_NO_RUN='')
        r = subprocess.run([sys.executable, loader], capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual(r.returncode, 1, r.stderr)           # no command = usage text and exit 1 (the client's own behaviour)
        self.assertIn('usage', (r.stdout + r.stderr).lower())
        r = subprocess.run([sys.executable, '-c', "import assistant_bridge as B; print(B.parse_when_home(['milk', '12']), B.D)"], capture_output=True, text=True, env=env, cwd=d, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("'text': 'milk'", r.stdout); self.assertIn(d, r.stdout)   # importable, and its state folder is the loader's folder


if __name__ == '__main__':
    unittest.main()
