#!/usr/bin/env python3
"""Host loader for the assistants' command-line client (task #576). Install it as scripts/host_scripts/assistant_bridge.py (copy this file).
The real client is ih_assistant/bridge/assistant_bridge.py in the IH repo. On each run the loader makes sure a copy of it from origin/main sits next to itself
(assistant_bridge_synced.py, refreshed at most once an hour, atomic, checked to compile) and runs THAT in its own namespace, so `import assistant_bridge`
(persona_runner, persona_dates, ...) and the state files next to it (cursors, assistant_files, persona_sessions, logs) work as before.
If the repo or the network is not reachable it keeps the last synced copy; if there is none it runs assistant_bridge_local.py (a copy of the last host version).
Never raises into the caller because of the sync: a sync problem only means the previous copy is used."""
import os
import subprocess
import time

D = os.path.dirname(os.path.abspath(__file__))
SYNCED = os.path.join(D, 'assistant_bridge_synced.py')
LOCAL = os.path.join(D, 'assistant_bridge_local.py')
REPO = os.environ.get('IH_REPO_CLONE', os.path.join(os.path.dirname(D), 'ih', 'repo'))
PATH_IN_REPO = 'ih_assistant/bridge/assistant_bridge.py'
MAX_AGE = 3600


def _fresh(path, now, max_age=MAX_AGE):
    try:
        return now - os.path.getmtime(path) < max_age
    except OSError:
        return False


def _git(args, timeout):
    return subprocess.run(['git', '-C', REPO] + args, capture_output=True, text=True, timeout=timeout)


def sync(now=None, git=_git, synced=SYNCED, max_age=MAX_AGE):
    """Refresh `synced` from origin/main when it is older than max_age. Returns 'fresh', 'updated', 'kept' (a problem; the old copy stays) or 'none' (problem and no copy)."""
    now = time.time() if now is None else now
    if _fresh(synced, now, max_age):
        return 'fresh'
    try:
        if os.path.exists(synced):
            os.utime(synced, (now, now))   # claim the hour first so parallel runs do not all fetch
        git(['fetch', '-q', 'origin', 'main'], 25)
        p = git(['show', 'origin/main:' + PATH_IN_REPO], 15)
        src = p.stdout
        if p.returncode != 0 or 'def main' not in src:
            raise ValueError('no usable client in origin/main')
        compile(src, PATH_IN_REPO, 'exec')
        tmp = synced + '.tmp%d' % os.getpid()
        with open(tmp, 'w') as f:
            f.write(src)
        os.replace(tmp, synced)
        return 'updated'
    except Exception:
        return 'kept' if os.path.exists(synced) else 'none'


def source_path(synced=SYNCED, local=LOCAL):
    return synced if os.path.exists(synced) else local


def run():
    sync()
    path = source_path()
    with open(path) as f:
        code = compile(f.read(), path, 'exec')
    exec(code, globals())   # __file__ stays this loader's, so the client's state files (cursors, assistant_files, ...) stay next to it


if not os.environ.get('IH_LOADER_NO_RUN'):   # the tests import this file without running the client
    run()
