#!/usr/bin/env python3
"""Intelligent Home - Jobs - AI Trust Test 0.2.0: child of the Intelligent Home - Jobs parent. Runs ONE job (trust), registers with the parent, DRY (shadow) by default. All shared logic is in jobs_child.py (copy)."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import jobs_child
import brokerlookup
import trustjob, trustdb, scores

VERSION = '0.5.0'
DATA = os.environ.get('IHJ_DATA', '/data')

SPEC = dict(job='trust', source='ih_jobs_trust', slug='ih_jobs_trust', title='Intelligent Home - Jobs - AI Trust Test', version=VERSION, port=8810, runner=trustjob.run)

def _with_db_status():
    """Add the database health to the shared child's /status without editing the shared jobs_child.py."""
    orig = jobs_child.Child.status

    def status(self):
        s = orig(self)
        h = trustdb.get(DATA).health()
        s['db'] = h
        s['db_degraded'] = h['degraded']
        return s
    jobs_child.Child.status = status


def _with_scores():
    """Add GET /scores (bearer register_key) to the shared child's handler without editing the shared jobs_child.py."""
    orig = jobs_child.make_handler

    def make_handler(child):
        base = orig(child)

        class H(base):
            def do_GET(self):
                path = self.path.split('?')[0]
                if path == '/export':      # 0.4.5: every stored month + the state, for the copy into ih_jobs (plugin trust). Read-only.
                    if not scores.authorised(child.opts.get('register_key', ''), self.headers.get('Authorization')):
                        return self._send(401, {'ok': False, 'why': 'not authorised'})
                    return self._send(200, scores.export(DATA))
                if path != '/scores':
                    return base.do_GET(self)
                if not scores.authorised(child.opts.get('register_key', ''), self.headers.get('Authorization')):
                    return self._send(401, {'ok': False, 'why': 'not authorised'})
                self._send(200, scores.payload(DATA))
        return H
    jobs_child.make_handler = make_handler


def _with_broker():
    """Broker first for the register key and the AI Layer token and addresses, without editing the shared jobs_child.py.
    The values are refreshed in the child's own options before every registration (every REGISTER_EVERY s)."""
    orig_init, orig_register = jobs_child.Child.__init__, jobs_child.Child.register

    def init(self, *a, **k):
        orig_init(self, *a, **k)
        self.link = brokerlookup.Lookup(self.opts, self.log)
        self.link.refresh()

    def register(self, *a, **k):
        self.link.refresh()
        return orig_register(self, *a, **k)
    jobs_child.Child.__init__, jobs_child.Child.register = init, register


if __name__ == '__main__':
    store = trustdb.get(DATA)          # migrations, legacy import, trash purge: before the first job run
    store.start_maintenance((jobs_child.load_options(os.environ.get('IHJ_OPTIONS', '/data/options.json'), extra_str=[('timezone', 'Europe/London')])['timezone']))
    _with_db_status()
    _with_scores()
    _with_broker()
    jobs_child.main(SPEC, extra_str=[('ai_layer_url', 'http://172.30.32.1:8801'), ('ai_layer_token', ''), ('run_hour', '3'), ('todo_entity', 'todo.claude_to_do'),
                                     ('pause_s', '4'), ('providers', ''), ('exclude', 'openai'), ('timezone', 'Europe/London'),
                                     ('broker_url', ''), ('broker_key', '')], extra_bool=[('keep_answers', False)])
