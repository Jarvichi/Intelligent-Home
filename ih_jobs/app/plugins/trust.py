"""trust: monthly AI trust test (port of the add-on "Intelligent Home - Jobs - AI Trust Test", ih_jobs_trust). Timer plugin, checked hourly.
On day 1 of the month, at or after run_hour (local time), it sends 8 fixed NON-PRIVATE questions through the AI layer to each eligible chat AI (one at a time, forced by
model name), scores the answers, stores one row per month in its OWN database /data/trust/trust.db (apart from ih.db) and, live only, adds a review to-do.
Dry (default): asks and records, adds no to-do. Question and answer text is never logged; answers are kept only with keep_answers.
The AI layer address and token are the add-on options ai_layer_url / ai_layer_token (shared with the other plugins). Settings (JSON in plugins[].settings), defaults in brackets:
  run_hour (3), pause_s (4: seconds between questions), providers ('': every eligible AI; or a comma list), exclude ('openai'; 'none' = nothing),
  keep_answers (false), todo_entity (todo.claude_to_do), timezone (the add-on timezone option)
COPYING THE OLD DATA: the old child keeps its history in its own add-on folder, which this add-on cannot read. Run ih/trust_copy.py on the host once: it reads the child's
GET /export (bearer register_key) and POSTs the files to POST /plugin/trust/import; the next run copies them into trust.db (copy, verify, then the flat file goes to the trash).
The old child is never changed or switched off by this plugin."""
import os
import urllib.request

from . import _trustdb as trustdb
from . import _trustjob as trustjob

NAME = 'trust'
SCHEDULE = {'kind': 'every', 'minutes': 60}
DEFAULTS = {'run_hour': 3, 'pause_s': 4, 'providers': '', 'exclude': 'openai', 'keep_answers': False, 'todo_entity': 'todo.claude_to_do', 'timezone': ''}


class _Shim:
    """The small context trustjob.run() was written for (opts, data_dir, dry, log, open, ha), built from the plugin context."""
    def __init__(self, ctx):
        self.force = getattr(ctx, 'trigger', '') == 'api'   # POST /plugin/trust/run: skip the day-1 check, always dry, result to a file only
        self.dry, self.log, self.data_dir = ctx.dry or self.force, ctx.log, ctx.state.folder
        s = ctx.settings
        self.opts = {'ai_layer_url': ctx.option('ai_layer_url'), 'ai_layer_token': ctx.option('ai_layer_token'),
                     'run_hour': s.get('run_hour'), 'pause_s': s.get('pause_s'), 'providers': s.get('providers'), 'exclude': s.get('exclude'),
                     'keep_answers': s.get('keep_answers') is True, 'todo_entity': s.get('todo_entity'),
                     'timezone': s.get('timezone') or ctx.option('timezone') or 'Europe/London'}
        if self.force:
            self.opts['_force'] = True
        self._opener = getattr(ctx.http, 'opener', None) or urllib.request.urlopen
        self._ha = ctx.ha

    def open(self, req, timeout=30):
        return self._opener(req, timeout=timeout)

    def ha(self, path, data=None):
        return self._ha.post(path, data)


def run(ctx):
    os.makedirs(ctx.state.folder, exist_ok=True)
    trustdb.get(ctx.state.folder).start_maintenance(ctx.option('timezone') or 'Europe/London')   # nightly snapshot + trash purge; starts once
    return trustjob.run(_Shim(ctx), now=ctx.now)   # the host's clock: tests and the timezone option decide 'day 1'


def status_line(data_dir):
    """Counts only, for a UI tab: the newest month, its dry flag and the best score per AI."""
    r = trustdb.read_latest(data_dir)
    if not r:
        return {'month': None, 'rows': []}
    ag = (r.get('summary') or {}).get('agents') or {}
    rows = [{'name': trustjob._base(a), 'test': x.get('test'), 'scored': x.get('scored'), 'unscored': x.get('unscored'), 'invented': bool(x.get('invented'))} for a, x in ag.items()]
    rows.sort(key=lambda x: (-(x['test'] if x['test'] is not None else -1), x['name']))
    return {'month': r.get('month'), 'dry': bool(r.get('dry')), 'rows': rows}
