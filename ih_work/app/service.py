"""The work service: queue store + pace gate + persisted state. Used by the API (main.py) and the ticker.
The gate override is a Python argument of claim() only. It is not read from any request, so no consumer can bypass the gate."""
import json, os, re, threading
from datetime import datetime, timedelta, timezone

import feed
import gate as G
import runs as R
from tasks_client import TasksError
from agents import JobNotes
from workers import Workers
from store import ACTIVE, OPEN, STATUSES, CONSUMER_RE, FileStore, StoreError, iso, parse, utcnow, queue_order
from workdb import WorkStore
from ihlib import log as ihlog

VERSION = '0.19.4'
READING_TTL_S = 30
FEED_CHECK_S = 300
FED_KEEP_DAYS = 30
RUN_FEED_CHECK_S = 30
NUM_RE = re.compile(r'[-+]?\d+(?:\.\d+)?')


def brief(i):
    return i and {k: i.get(k) for k in ('id', 'seq', 'kind', 'title', 'approved', 'queued_at', 'started_at', 'finished_at', 'status', 'claimed_by', 'priority')}


class Service:
    def __init__(self, data_dir, opts, reader=None, tasks=None, clock=utcnow, log=lambda *a: None):
        self.dir = data_dir
        self.opts = opts          # mode, lease_s, stop, bands, tz (tzinfo), feed_backlog, feed_prefixes
        self.reader, self.tasks, self.clock, self.log = reader, tasks, clock, log   # tasks: a TasksClient (IH Tasks API) or None
        self.store = WorkStore(data_dir, clock, log=log).open()   # database (or degraded files): see workdb.py
        self.workers = Workers(data_dir, clock)
        self.jobnotes = JobNotes(data_dir)
        self.lock = threading.RLock()
        self._reading = (0.0, None, '')
        self._last_gate_key = None
        self.tasks_problem = '' if tasks else 'IH Tasks is not configured (address or token missing)'

    def close(self):
        self.store.close()

    # ---- state ----
    def load_state(self):
        return self.store.load_state()

    def save_state(self, st):
        self.store.save_state(st)

    def stopped(self):
        return bool(self.opts.get('stop')) or os.path.exists(os.path.join(self.dir, 'STOP'))

    def local(self, now=None):
        return (now or self.clock()).astimezone(self.opts.get('tz') or timezone.utc)

    def reading(self, now=None):
        """-> (reading dict or None, problem text). Cached for READING_TTL_S."""
        now = now or self.clock()
        t, val, err = self._reading
        if now.timestamp() - t < READING_TTL_S and (val or err):
            return val, err
        try:
            val, err = self.reader.read(now), ''
        except Exception as e:   # the reason shown is the error type only: nothing from the response is passed on
            val, err = None, 'usage sensors could not be read (%s)' % type(e).__name__
        self._reading = (now.timestamp(), val, err)
        return val, err

    def _recent_claims(self, st, now):
        key = 'dry_claims' if self.opts.get('mode') != 'live' else 'claims'
        cut = now - timedelta(hours=1)
        keep = [t for t in st.get(key, []) if (parse(t) or cut) > cut]
        return key, keep

    # ---- run and gate log (0.18.0): best effort, never stops the queue ----
    def _safe(self, fn):
        try:
            return fn()
        except Exception as e:
            ihlog.report(self.log, 'run log write', e, secrets=ihlog.secret_values(self.opts))

    def _safe_reading(self, now):
        try:
            return self.reading(now)[0]
        except Exception:
            return None

    SPRINT_OFF = 'sprint active but no run: %s-run switch off (week %g%%, %.1f h to reset)'

    def log_gate(self, st, d, r, now):
        """One line each time the gate decision CHANGES (ok/stop or a different reason once numbers are ignored). Called by tick with the final decision d.
        The end-of-week sprint with the run switch off is its own line (21:00-23:00 on 7 Dec 2026 was lost this way)."""
        if self.stopped():
            return
        event, ok, reason = 'gate', d.ok, d.reason
        if (r is not None and not st.get('run') and self.runs_off(st, d.band) and G.in_sprint(r['pace'], r['week'])
                and r['week'] is not None and r['week'] < G.SPRINT_STOP):
            event, ok = 'sprint', False
            reason = self.SPRINT_OFF % (d.band, r['week'], G.hours_to_reset(r['pace'], r['week']))
        cls = ('ok ' if ok else 'stop ') + NUM_RE.sub('#', reason)
        if self._last_gate_key is None:
            self._last_gate_key = self.store.last_gate_key() or ('', '')
        if (event, cls) == self._last_gate_key:
            return
        self._last_gate_key = (event, cls)
        self.store.log_event(event, reason, run_id=(st.get('run') or {}).get('id'), cls=cls, band=d.band,
                             pace=r and r['pace'], session=r and r['session'], week=r and r['week'])

    def decide(self, st, now):
        r, err = self.reading(now)
        _, recent = self._recent_claims(st, now)
        d = G.decide(st.get('mode', 'idle'), st.get('band'), r and r['pace'], r and r['session'], r and r['week'], len(recent),
                     self.stopped(), self.local(now), self.opts['bands'])
        if r is None and not self.stopped():
            d = d._replace(reason='%s band: %s, nothing runs' % (d.band, err or 'pace cannot be read'))
        elif self.runs_off(st, d.band) and not self.stopped():
            d = d._replace(ok=False, reason=self.RUNS_OFF % d.band)
        return d, r

    RUNS_OFF = 'worker off: the %s run is switched off (handoffs and Work this now still go through)'

    def runs_off(self, st, band):
        """0.15.2 (Andrew 1 Dec 2026): each run switch is the on/off for its own band. Day run off = no pace-gated pickup, backlog feed or end-of-week sprint in the
        day band; same for night. A manual Now run counts as on. Interactive items (assistant handoffs, Work this now) are not affected: someone is waiting for them."""
        if st.get('run'):
            return False
        return not self.run_settings()[band].get('enabled')

    def _next_band_open(self, loc, band):
        """Local time the other band next begins (night_from / night_to), or None."""
        b = self.opts['bands']
        hhmm = b.night_from if band == 'day' else b.night_to
        try:
            h, m = (int(x) for x in str(hhmm).split(':'))
        except ValueError:
            return None
        t = loc.replace(hour=h, minute=m, second=0, microsecond=0)
        return t if t > loc else t + timedelta(days=1)

    def gate_line(self, d, r):
        return 'queue gate: %s, %s; state %s; session %s%%, week %s%%' % ('ok' if d.ok else 'STOP', d.reason, d.mode,
                                                                           r and r['session'], r and r['week'])

    def pickup_view(self, d, r, now):
        """When the gate is next expected to open if no more is used: {now, at (ISO with offset or None), hours, reason}."""
        loc = self.local(now)
        if not self.stopped() and self.runs_off(self.load_state(), d.band):
            other = 'night' if d.band == 'day' else 'day'
            nxt = self._next_band_open(loc, d.band) if not self.runs_off(self.load_state(), other) else None
            if nxt is None:
                return dict(now=False, at=None, hours=None, reason='worker off: the %s run is switched off' % d.band)
            return dict(now=False, at=nxt.isoformat(timespec='minutes'), hours=round((nxt - loc).total_seconds() / 3600, 1),
                        reason='the %s run is switched off; the %s band opens then (pace still has to be under its start level)' % (d.band, other))
        p = G.next_pickup(r and r['pace'], r and r['session'], r and r['week'], self.stopped(), loc, self.opts['bands'], d.mode)
        return dict(now=p.hours == 0.0, at=p.at.isoformat(timespec='minutes') if p.at else None,
                    hours=None if p.hours is None else round(p.hours, 1), reason=p.reason)

    def worker_view(self, items, d, r, st=None, now=None):
        active = next((i for i in items if i['status'] in ACTIVE), None)
        queued = [i for i in items if i['status'] == 'queued']
        if self.stopped():
            state, reason = 'stopped', d.reason
        elif active:
            state, reason = 'working', 'an item is running'
        elif not queued:
            state, reason = 'idle', 'queue empty'
        elif st is not None and self.urgent_head(items) is not None and not self.urgent_ok(st, r, now, self.urgent_head(items))[0]:
            state, reason = 'waiting for a limit', self.urgent_ok(st, r, now, self.urgent_head(items))[1]   # an urgent/run-now item is held by a hard stop (not the pace pause)
        elif not d.ok:
            state, reason = 'waiting for pace', d.reason
        else:
            state, reason = ('ready' if self.opts.get('mode') == 'live' else 'ready (test mode)'), d.reason
        return dict(state=state, reason=reason, mode=d.mode, band=d.band, start=d.start, stop=d.stop)

    # ---- runs: settings (persisted in /data/run_settings.json over the option defaults) ----
    def run_settings(self):
        base = R.defaults_from(self.opts.get('runs_options') or {}, self.log)
        try:
            with open(os.path.join(self.dir, 'run_settings.json')) as f:
                return R.clean_all(json.load(f), base)
        except (OSError, ValueError, TypeError):
            return base

    def set_run_settings(self, patch):
        """Validate a partial {night:{..}, day:{..}} change and persist it. Raises StoreError('bad')."""
        with self.lock:
            try:
                new = R.clean_all(patch, self.run_settings())
            except ValueError as e:
                raise StoreError('bad', str(e))
            FileStore.write_json(os.path.join(self.dir, 'run_settings.json'), new)
            self.log('run settings saved')
            return new

    def _end_run(self, st, now, reason):
        run = st.pop('run', None)
        if run:
            self._cancel_unstarted(run)
            st['run_last'] = dict(kind=run['kind'], started_at=run['started_at'], ended_at=iso(now), reason=reason, started=R.effective_started(run), dry=run.get('dry', False))
            self.log('run ended (%s run, %d items): %s' % (run['kind'], R.effective_started(run), reason))
            r = self._safe_reading(now)
            self._safe(lambda: self.store.run_close(run['id'], iso(now), reason, R.effective_started(run), r and r['pace'], r and r['session'], r and r['week'], bool(r and G.in_sprint(r['pace'], r['week']))))

    def _cancel_unstarted(self, run):
        """A run that ends leaves nothing behind: queued jobs it fed itself (tracked by id: block items and the plan job) are cancelled. Started ones finish."""
        n = 0
        for iid in list(run.get('block_ids') or []) + ([run['plan_id']] if run.get('plan_id') else []) + ([run['review_id']] if run.get('review_id') else []):
            try:
                self.store.cancel(iid)
                n += 1
            except StoreError:
                pass      # already started, finished or gone
        if n:
            self.log('run ended: %d queued job(s) that it fed were cancelled' % n)

    def _begin_run(self, st, kind, pace_target, max_items, now, stop_by=None, block_size=R.BLOCK_DEFAULT, review_batch_size=R.REVIEW_DEFAULT):
        run = R.new_run(kind, pace_target, max_items, now, stop_by, dry=self.opts.get('mode') != 'live', block_size=block_size, review_batch_size=review_batch_size)
        st['run'] = run
        r = self._safe_reading(now)
        self._safe(lambda: self.store.run_open(run, G.band_of(self.local(now), self.opts['bands']), r and r['pace'], r and r['session'], r and r['week'], bool(r and G.in_sprint(r['pace'], r['week']))))
        self.log('%srun started (%s): pace target %g, items %s, blocks of %d, %d answers to check%s' % ('[DRY] ' if run['dry'] else '', kind, pace_target, 'unlimited' if max_items is None else max_items, block_size, review_batch_size,
                                                              ', stop by ' + stop_by.astimezone(self.opts.get('tz') or timezone.utc).strftime('%H:%M') if stop_by else ''))
        return run

    def run_start_now(self, pace_target, max_items, block_size=None, review_batch_size=None):
        with self.lock:
            st = self.load_state()
            if st.get('run'):
                raise StoreError('conflict', 'a run is already active')
            try:
                t, n, b, rv = R.clean_pace(pace_target), R.clean_max(max_items), R.clean_block(block_size), R.clean_review(review_batch_size)
            except ValueError as e:
                raise StoreError('bad', str(e))
            self._begin_run(st, 'now', t, n, self.clock(), block_size=b, review_batch_size=rv)
            self.save_state(st)
            return self.runs_view()

    def run_stop(self, graceful=False):
        """Hard stop ends the run at once (queued jobs it fed are cancelled, started ones finish). graceful=True feeds nothing new, cancels what has not started and ends the run once the started items are done."""
        with self.lock:
            st = self.load_state()
            run = st.get('run')
            if not run:
                raise StoreError('conflict', 'no run is active')
            if graceful:
                run['finishing'] = True
                self.log('run: stop after the current items requested')
                self._finish_if_idle(st, self.clock())
            else:
                self._end_run(st, self.clock(), 'stopped by the user')
            self.save_state(st)
            return self.runs_view()

    def _finish_if_idle(self, st, now):
        """A finishing run ends when none of the jobs it fed is claimed or running. Queued ones are cancelled by _end_run."""
        run = st.get('run')
        if not run or not run.get('finishing'):
            return
        mine = set(run.get('block_ids') or []) | {run.get(k) for k in ('plan_id', 'review_id') if run.get(k)}
        if any(i['id'] in mine and i['status'] in ('claimed', 'running') for i in self.store.list()):
            return
        self._end_run(st, now, 'stopped by the user (after the current items)')

    def run_eval(self, st, now, r):
        """Keep the active run up to date (end it if it is over, or start a due scheduled one). -> the run dict or None. Caller saves st."""
        run = st.get('run')
        if run:
            why = R.end_reason(run, now, r and r['pace'], r and r['session'], r and r['week'], self.stopped())
            if why:
                self._end_run(st, now, why)
                run = None
            elif run.get('finishing'):
                self._finish_if_idle(st, now)
                run = st.get('run')
        if not run and not self.stopped():
            kind, wdate = R.due_kind(self.run_settings(), st.get('run_windows') or {}, self.local(now))
            if kind:
                s = self.run_settings()[kind]
                st['run_windows'] = dict(st.get('run_windows') or {}, **{kind: wdate})
                run = self._begin_run(st, kind, s['pace_target'], s['max_items'], now, R.stop_by_at(self.local(now), s['stop_by']), s['block_size'], s['review_batch_size'])
        return st.get('run')

    def run_decide(self, st, r):
        """The active run's gate -> (ok, reason), and the new gate mode is stored in the run. Caller saves st."""
        run = st['run']
        ok, mode, why = R.gate(run, r and r['pace'], r and r['session'], r and r['week'], self.stopped())
        run['gate_mode'] = mode
        n = run.get('max_items')
        if ok and n is not None and R.effective_started(run) >= n:
            ok, why = False, 'item count reached (%d)' % n
        return ok, 'run (%s): %s' % (run['kind'], why)

    def runs_view(self):
        with self.lock:
            st = self.load_state()
            run = st.get('run')
            now = self.clock()
            r, _ = self.reading(now)
            view = dict(settings=self.run_settings(), active=None, last=st.get('run_last'), mode=self.opts.get('mode'), pace=r and r['pace'], timezone=str(self.opts.get('tz')))
            if run:
                ok, why = self.run_decide(dict(st, run=dict(run)), r)
                byid = {i['id']: i for i in self.store.list()}
                bids = run.get('block_ids') or []
                done = run.get('block_total', 0) if run.get('dry') else sum(1 for x in bids if x in byid and byid[x]['status'] not in OPEN)
                shown = dict(run, block_done=done)
                view['active'] = dict(kind=run['kind'], started_at=run['started_at'], pace_target=run['pace_target'], max_items=run['max_items'], stop_by_at=run['stop_by_at'],
                                      started=R.effective_started(run), dry=run.get('dry', False), state='finishing' if run.get('finishing') else ('running' if ok else 'waiting'), finishing=bool(run.get('finishing')), reason=why,
                                      block_size=run.get('block_size', R.BLOCK_DEFAULT), review_batch_size=run.get('review_batch_size', 0), phase=run.get('phase', 'drain'), block_no=run.get('block_no', 0),
                                      block_total=run.get('block_total', 0), block_done=done, fed=run.get('fed', 0), phase_text=R.phase_text(shown))
            return view

    # ---- gate-guarded claim ----
    URGENT_KIND, URGENT_PREFIX = 'other', 'handoff-'   # 0.2.0: a person is waiting for a handoff from an assistant: it goes first and ignores the pace pause
    # 0.13.0 (task #379): "Work this now" from the Tasks page. The trusted local runner queues the to-do with a ref starting runnow-; it is treated like a handoff
    # (claimed first, no pace pause) with its own daily cap. The bypass is decided ONLY by that ref prefix, never by a request flag.
    RUNNOW_KINDS, RUNNOW_PREFIX = ('todo', 'other'), 'runnow-'   # no daily cap since 0.17.2 (Andrew 7 Dec 2026: if he needs something now there is no cap)

    def urgent_head(self, items):
        """The first queued urgent item: a handoff (kind other, ref handoff-...) first, else a run-now item (kind todo/other, ref runnow-...). None if neither."""
        q = [i for i in items if i['status'] == 'queued']
        return (next((i for i in q if i.get('kind') == self.URGENT_KIND and str(i.get('ref', '')).startswith(self.URGENT_PREFIX)), None)
                or next((i for i in q if i.get('kind') in self.RUNNOW_KINDS and str(i.get('ref', '')).startswith(self.RUNNOW_PREFIX)), None))

    def is_runnow(self, it):
        return it.get('kind') in self.RUNNOW_KINDS and str(it.get('ref', '')).startswith(self.RUNNOW_PREFIX)

    def urgent_ok(self, st, r, now, item=None):
        """-> (ok, reason). Hard stops still apply to urgent items: STOP switch (checked by the caller), session and week limits, (no daily cap since 0.17.2)."""
        run_now = bool(item) and self.is_runnow(item)
        what = 'run-now item' if run_now else 'urgent item'
        if r is not None and r.get('session') is not None and r['session'] >= G.SESSION_STOP:
            return False, '%s waits: 5-hour session at %g%% (limit %d%%)' % (what, r['session'], G.SESSION_STOP)
        if r is not None and r.get('week') is not None and r['week'] >= G.week_stop(r.get('pace'), r['week']):
            return False, '%s waits: week at %g%% (stop %g%%)' % (what, r['week'], G.week_stop(r.get('pace'), r['week']))
        return True, ''

    def claim(self, consumer, lease_s=None, override=False):
        if not isinstance(consumer, str) or not CONSUMER_RE.match(consumer):
            raise StoreError('bad', 'consumer must be 1-40 letters, digits, . _ -')
        lease = self.opts['lease_s'] if lease_s is None else lease_s
        with self.lock:
            now = self.clock()
            self.store.reap()
            st = self.load_state()
            items = self.store.list()
            if self.stopped():
                return dict(claimed=False, reason='STOP switch is on: nothing runs')
            held = next((i for i in items if i['status'] in ACTIVE), None)
            if held:
                return dict(claimed=False, reason='an item is already running')
            if not any(i['status'] == 'queued' for i in items):
                return dict(claimed=False, reason='queue empty')
            d, r = self.decide(st, now)
            if d.mode != st.get('mode') or d.band != st.get('band'):
                st.update(mode=d.mode, band=d.band, mode_since=iso(now))
            run = self.run_eval(st, now, r)
            urgent = self.urgent_head(items)
            if urgent:   # handoffs jump the line and skip the pace pause (hard stops above still apply)
                ok_u, why_u = self.urgent_ok(st, r, now, urgent)
                if not ok_u:
                    self.save_state(st)
                    return dict(claimed=False, reason=why_u, gate=self.gate_line(d, r))
                if self.opts.get('mode') != 'live':
                    self.log('[DRY] would hand out urgent item %s: %s' % (urgent['id'], urgent['title']))
                    return dict(claimed=False, dry=True, would_claim=brief(urgent), reason='test mode: would hand out urgent item %s' % urgent['id'], gate=self.gate_line(d, r))
                it = self.store.claim(consumer, lease, iid=urgent['id'])
                self.started(it, run and run['id'])
                ukey = 'runnow_claims' if self.is_runnow(urgent) else 'urgent_claims'
                st[ukey] = [t for t in st.get(ukey, []) if (parse(t) or now) > now - timedelta(hours=24)] + [iso(now)]
                self.save_state(st)
                return dict(claimed=True, item=it, lease_expires_at=it['lease_expires_at'], reason=('run-now item' if self.is_runnow(urgent) else 'urgent handoff') + ': pace pause skipped', gate=self.gate_line(d, r))
            if run:   # an active run replaces the day/night levels with its own pace target and item count
                ok_r, why_r = self.run_decide(st, r)
                d = d._replace(ok=ok_r, reason=why_r)
            if override:
                d = d._replace(ok=True, reason='override: ' + d.reason)
            if not d.ok:
                self.save_state(st)
                return dict(claimed=False, reason=d.reason, gate=self.gate_line(d, r))
            key, recent = self._recent_claims(st, now)
            if self.opts.get('mode') != 'live':
                head = queue_order(items)[0]
                st[key] = recent + [iso(now)]
                self.save_state(st)
                self.log('[DRY] would hand out item %s: %s' % (head['id'], head['title']))
                return dict(claimed=False, dry=True, would_claim=brief(head), reason='test mode: would hand out item %s' % head['id'], gate=self.gate_line(d, r))
            it = self.store.claim(consumer, lease)
            if not it:   # a run that ended just above cancelled everything that was still queued
                self.save_state(st)
                return dict(claimed=False, reason='queue empty')
            self.started(it, run and run['id'])
            if run and st.get('run') and it.get('kind') == 'todo' and it['id'] in (st['run'].get('ids') or []):   # only the to-dos the run fed count (not the plan job, not other jobs)
                st['run']['started'] += 1
            st[key] = recent + [iso(now)]
            self.save_state(st)
            return dict(claimed=True, item=it, lease_expires_at=it['lease_expires_at'], reason=d.reason, gate=self.gate_line(d, r))

    # ---- views ----
    def status(self):
        with self.lock:
            now = self.clock()
            self.store.reap()
            items = self.store.list()
            st = self.load_state()
            d, r = self.decide(st, now)
            counts = {s: 0 for s in ('queued', 'running', 'done', 'failed', 'cancelled', 'waiting')}
            for i in items:
                counts['running' if i['status'] in ACTIVE else i['status']] += 1
            fin = [i for i in items if i.get('finished_at') and i['status'] in ('done', 'failed')]
            w = self.worker_view(items, d, r, st, now)
            db = self.store.health()
            npk = self.pickup_view(d, r, now)
            return dict(version=VERSION, run_mode=self.opts.get('mode'), counts=counts,
                        next=brief(next(iter(queue_order(items)), None)),
                        running=brief(next((i for i in items if i['status'] in ACTIVE), None)),
                        last_finished=brief(max(fin, key=lambda i: i['finished_at'])) if fin else None,
                        worker=dict(state=w['state'], reason=w['reason'], mode=w['mode'], band=w['band'], updated=iso(now)),
                        gate=self.gate_line(d, r), next_pickup=npk, tasks_warning=self.tasks_problem, gate_at=iso(now), pace=r and r['pace'], week=r and r['week'], session=r and r['session'],
                        corrupt_files=list(self.store.corrupt), db=db, db_degraded=db['degraded'])

    # ---- ticker ----
    def tick(self):
        """Every ~30 s: free expired leases, keep the band and mode up to date, write the snapshot the page reads, maybe feed the backlog."""
        with self.lock:
            now = self.clock()
            for i in self.store.reap():
                self.log('lease expired for item %s: now %s' % (i['id'], i['status']))
            items = self.store.list()
            st = self.load_state()
            d, r = self.decide(st, now)
            if not self.stopped() and r is not None and (d.mode != st.get('mode') or d.band != st.get('band')):
                st.update(mode=d.mode, band=d.band, mode_since=iso(now))
            run = self.run_eval(st, now, r)
            if run:
                ok_r, why_r = self.run_decide(st, r)
                d = d._replace(ok=ok_r, reason=why_r)
            self._safe(lambda: self.log_gate(st, d, r, now))
            w = self.worker_view(items, d, r, st, now)
            st['snapshot'] = dict(worker=dict(w, updated=iso(now)), gate=self.gate_line(d, r), pace=r and r['pace'], at=iso(now), tasks_warning=self.tasks_problem)
            self.save_state(st)
            try:
                if st.get('run'):
                    self.run_step(st, items, d, now)
                else:
                    self.feed_once(st, items, d, now)
            except Exception as e:
                ihlog.report(self.log, 'feed', e, secrets=ihlog.secret_values(self.opts))

    # ---- backlog feeder (default off): one item at a time, only while no run is active ----
    def _todo_items(self):
        """The Approved tasks from IH Tasks. Raises when the API cannot be used: nothing is handed out then and there is no other list to fall back on."""
        if not self.tasks:
            raise TasksError('IH Tasks is not configured')
        try:
            items = self.tasks.approved()
            self.tasks_problem = ''
            return items
        except TasksError as e:
            if str(e) != self.tasks_problem:
                self.log('WARNING: no tasks handed out: %s' % e)
            self.tasks_problem = str(e)
            raise

    def _task_move(self, it, to, reason='', result=''):
        """Keep the IH Tasks stage in step with the queue item (best effort: a refused move is only logged)."""
        if not self.tasks or it.get('kind') != 'todo' or not str(it.get('ref', '')).isdigit():
            return
        why = self.tasks.move(int(it['ref']), to, reason, result)
        if why:
            self.log('IH Tasks: could not move task %s to %s (%s)' % (it['ref'], to, why))

    def _item_ref(self, it):
        return str(it['ref']) if it.get('kind') == 'todo' and str(it.get('ref', '')).isdigit() else ''

    def started(self, it, run_id=None):
        self._safe(lambda: self.store.log_event('pick', 'picked (%s)' % it.get('kind'), run_id=run_id, item=it.get('id'), ref=self._item_ref(it)))
        self._task_move(it, 'implementing')

    def finished(self, it, ok, text=''):
        """A queue item ended. Done -> Verifying with the worker's result; a failure goes back to Planning so the owner decides (never silently retried)."""
        self._safe(lambda: self.store.log_event('finish', 'done' if ok else 'failed', run_id=self.store.item_run(it.get('id')), item=it.get('id'), ref=self._item_ref(it), cls='done' if ok else 'failed'))
        if ok:
            self._task_move(it, 'verifying', result=text or 'The worker finished this task.')
        else:
            self._task_move(it, 'planning', reason='The worker could not finish this: %s' % (text or 'no reason given'))

    def waiting(self, it, kind, text=''):
        """The worker stopped without finishing (needs an OK, needs the owner, progress, cannot): back to Planning with the reason, so the owner sees it."""
        self._safe(lambda: self.store.log_event('finish', 'waiting (%s)' % kind, run_id=self.store.item_run(it.get('id')), item=it.get('id'), ref=self._item_ref(it), cls='waiting'))
        self._task_move(it, 'planning', reason='The worker stopped (%s): %s' % (kind, text or 'no details'))

    def feed_once(self, st, items, d, now):
        """Queue the next to-do item (option feed_backlog). A run feeds through run_step instead."""
        if not self.opts.get('feed_backlog') or not self.tasks or self.stopped():
            return None
        if any(i['status'] in OPEN for i in items) or not d.ok:
            return None
        t = parse(st.get('last_feed_check'))
        if t and (now - t).total_seconds() < FEED_CHECK_S:
            return None
        st['last_feed_check'] = iso(now)
        todo = self._todo_items()
        live = self.opts.get('mode') == 'live'
        fed = {k: v for k, v in (st.get('fed' if live else 'fed_dry') or {}).items() if (parse(v) or now) > now - timedelta(days=FED_KEEP_DAYS)}
        item, approved = feed.pick(todo, self.opts.get('feed_prefixes') or [], fed, now)
        if item:
            fed[item['uid']] = iso(now)
            if live:
                self.store.enqueue('todo', item['uid'], str(item['summary'])[:200], feed.instruction(item), approved, 'claude', item.get('priority') or 'normal')
                self.log('fed to-do item: %s (%s)' % (str(item['summary'])[:80], 'approved' if approved else 'read-only'))
            else:
                self.log('[DRY] would feed: %s (%s)' % (str(item['summary'])[:80], 'approved' if approved else 'read-only'))
        st['fed' if live else 'fed_dry'] = fed
        self.save_state(st)
        return item

    # ---- run phases (0.6.0): DRAIN -> PLAN -> REVIEW -> BLOCK -> DRAIN ... ----
    PLAN_TITLE = 'Plan open to-dos (free AIs)'
    PLAN_INSTRUCTION = 'Run the free-AI planner (plan_todos.py): writes research plans for open to-dos that have none. No Claude call.'

    REVIEW_TITLE = 'Check outside-AI answers (Claude)'

    def _review_instruction(self, n):
        return 'review_batch_size=%d. Check the oldest unreviewed outside-AI answers (plans and nightly code reviews) against the real files, entities and brain; record good or wrong, leave unsure ones with a note.' % n

    def _begin_block(self, st, now, d, run):
        """Planning (and review) are over: move on to the BLOCK phase and feed straight away."""
        run.update(phase='block', plan_id=None, plan_at=None, review_id=None, review_at=None)
        self.save_state(st)
        return self.run_step(st, [i for i in self.store.list()], d, now)

    def _pick_block(self, st, now, n, live):
        """Pick up to n distinct open to-dos (feed.pick rules, none already queued). -> [(item, approved)]. Records them as fed."""
        todo = self._todo_items()
        key = 'fed' if live else 'fed_dry'
        fed = {k: v for k, v in (st.get(key) or {}).items() if (parse(v) or now) > now - timedelta(days=FED_KEEP_DAYS)}
        for i in self.store.list(OPEN):
            if i.get('kind') == 'todo':
                fed[str(i['ref'])] = iso(now)
        picked = []
        while len(picked) < n:
            item, approved = feed.pick(todo, self.opts.get('feed_prefixes') or [], fed, now, any_item=True)   # runs work the whole list (0.5.1); the prefixes only limit the always-on feeder
            if not item:
                break
            fed[item['uid']] = iso(now)
            picked.append((item, approved))
        st[key] = fed
        return picked

    def run_step(self, st, items, d, now):
        """Advance the active run's phase. Called by tick after run_eval (so the run is not over). Caller has the lock. Saves st when it changes."""
        run = st.get('run')
        if not run or not self.tasks or self.stopped() or run.get('finishing'):
            return
        live = self.opts.get('mode') == 'live'
        byid = {i['id']: i for i in items}
        is_open = lambda iid: iid in byid and byid[iid]['status'] in OPEN
        phase = run.get('phase', 'drain')
        if not live:   # test mode: log what would happen, nothing is queued, a block counts as consumed at once
            return self._dry_step(st, items, d, now, run)
        if phase == 'drain':
            if any(i['status'] in OPEN for i in items):
                return                                   # the host worker consumes what is there first
            if not d.ok:
                return                                   # nothing new while the pace gate is shut
            if not run.get('block_ids') and run.get('short'):
                return self._end_run_save(st, now, 'backlog empty')
            it = self.store.enqueue(R.PLAN_KIND, 'plan-%s-%d' % (run['id'], run.get('block_no', 0) + 1), self.PLAN_TITLE, self.PLAN_INSTRUCTION, False, 'claude')
            run.update(phase='plan', plan_id=it['id'], plan_at=iso(now))
            self.log('run: queued the planning job (block %d next)' % (run.get('block_no', 0) + 1))
            self.save_state(st)
        elif phase == 'plan':
            pid = run.get('plan_id')
            late = (now - (parse(run.get('plan_at')) or now)) > timedelta(minutes=R.PLAN_WAIT_MIN)
            if pid and is_open(pid) and not late:
                return
            if pid and is_open(pid):                     # waited long enough: carry on without it
                try:
                    self.store.cancel(pid)
                except StoreError:
                    pass
                self.log('run: planning took more than %d min, carrying on' % R.PLAN_WAIT_MIN)
            elif pid in byid and byid[pid]['status'] == 'failed':
                self.log('run: planning job failed, carrying on')
            rn = run.get('review_batch_size', 0)
            if rn > 0:                                   # 0.6.0: Claude checks the oldest unreviewed answers before the block
                it = self.store.enqueue(R.REVIEW_KIND, 'review-%s-%d' % (run['id'], run.get('block_no', 0) + 1), self.REVIEW_TITLE, self._review_instruction(rn), False, 'claude')
                run.update(phase='review', plan_id=None, plan_at=None, review_id=it['id'], review_at=iso(now))
                self.log('run: queued the review job (%d answers to check)' % rn)
                self.save_state(st)
                return
            return self._begin_block(st, now, d, run)
        elif phase == 'review':
            rid = run.get('review_id')
            late = (now - (parse(run.get('review_at')) or now)) > timedelta(minutes=R.REVIEW_WAIT_MIN)
            if rid and is_open(rid) and not late:
                return
            if rid and is_open(rid):                     # waited long enough: cancel it if it never started, carry on either way
                try:
                    self.store.cancel(rid)
                except StoreError:
                    pass
                self.log('run: the review job took more than %d min, carrying on' % R.REVIEW_WAIT_MIN)
            elif rid in byid and byid[rid]['status'] == 'failed':
                self.log('run: review job failed, carrying on')
            return self._begin_block(st, now, d, run)
        else:   # block
            bids = run.get('block_ids') or []
            if bids:
                if any(is_open(x) for x in bids):
                    return                               # the worker is still consuming this block
                run.update(block_ids=[], phase='drain')
                self.log('run: block %d consumed' % run.get('block_no', 0))
                self.save_state(st)
                if run.get('short'):
                    return self._end_run_save(st, now, 'backlog empty')
                return
            if not d.ok:
                return
            t = parse(st.get('last_feed_check'))
            if t and (now - t).total_seconds() < RUN_FEED_CHECK_S:
                return
            st['last_feed_check'] = iso(now)
            n = run.get('block_size', R.BLOCK_DEFAULT)
            if run.get('max_items') is not None:
                n = min(n, run['max_items'] - run['fed'])
            if n <= 0:
                return self._end_run_save(st, now, 'item count reached (%d)' % run['max_items'])
            picked = self._pick_block(st, now, n, True)
            if not picked:
                return self._end_run_save(st, now, 'backlog empty')
            ids = []
            for item, approved in picked:
                it = self.store.enqueue('todo', item['uid'], str(item['summary'])[:200], feed.instruction(item), approved, 'claude', item.get('priority') or 'normal')
                ids.append(it['id'])
                self.log('fed to-do item: %s (%s)' % (str(item['summary'])[:80], 'approved' if approved else 'read-only'))
            run.update(block_ids=ids, block_no=run.get('block_no', 0) + 1, block_total=len(ids), fed=run['fed'] + len(ids), short=len(ids) < n,
                       ids=(run.get('ids') or [])[-300:] + ids)
            self.log('run: block %d fed (%d to-dos)' % (run['block_no'], len(ids)))
            self.save_state(st)

    def _end_run_save(self, st, now, reason):
        self._end_run(st, now, reason)
        self.save_state(st)

    def _dry_step(self, st, items, d, now, run):
        """Test mode: per feed check log the phases that would happen, count the block as fed and consumed. Nothing is queued."""
        if not d.ok:
            return
        t = parse(st.get('last_feed_check'))
        if t and (now - t).total_seconds() < RUN_FEED_CHECK_S:
            return
        st['last_feed_check'] = iso(now)
        n = run.get('block_size', R.BLOCK_DEFAULT)
        if run.get('max_items') is not None:
            n = min(n, run['max_items'] - run['fed'])
        if n <= 0:
            return self._end_run_save(st, now, 'item count reached (%d)' % run['max_items'])
        open_n = sum(1 for i in items if i['status'] in OPEN)
        if open_n:
            self.log('[DRY] would wait first: %d job(s) in the queue' % open_n)
        self.log('[DRY] would queue the planning job (plan_todos)')
        if run.get('review_batch_size', 0) > 0:
            self.log('[DRY] would queue the review job (review_batch, %d answers)' % run['review_batch_size'])
        picked = self._pick_block(st, now, n, False)
        if not picked:
            return self._end_run_save(st, now, 'backlog empty')
        for item, approved in picked:
            self.log('[DRY] would feed: %s (%s)' % (str(item['summary'])[:80], 'approved' if approved else 'read-only'))
        run.update(phase='block', block_no=run.get('block_no', 0) + 1, block_total=len(picked), fed=run['fed'] + len(picked))
        self.log('[DRY] block %d: %d to-do(s) would be fed' % (run['block_no'], len(picked)))
        self.save_state(st)
