"""Reads Home Assistant state and history, learns per room, builds the three outputs. READ-ONLY toward devices:
the only write is publishing our own sensor states (live mode); no service call exists in this add-on."""
import json
import urllib.request
from datetime import datetime, timedelta, timezone

import heating as H
import insights as I
import roomtemp as RT
import valve_room as V

VERSION = '0.6.2'
MIGRATIONS = [
    (1, 'CREATE TABLE runs(room TEXT NOT NULL, start TEXT NOT NULL, minutes REAL, rise REAL, min_per_deg REAL, PRIMARY KEY(room,start))'),
    (2, 'CREATE TABLE room_temp(room TEXT NOT NULL, at TEXT NOT NULL, temp REAL, source TEXT, target REAL, error REAL, would_set REAL, PRIMARY KEY(room,at))'),
    (3, 'CREATE TABLE valve_events(room TEXT NOT NULL, start TEXT NOT NULL, minutes REAL, valve REAL, room_temp REAL, target REAL, gap REAL, boiler_min REAL, ongoing INTEGER, PRIMARY KEY(room,start))'),
]


def utcnow():
    return datetime.now(timezone.utc)


def _at(iso):
    return datetime.fromisoformat(iso)


class Engine:
    def __init__(self, db, ha, opts, clock=utcnow, log=lambda *a: None, opener=None):
        self.db, self.ha, self.opts, self.clock, self.log = db, ha, opts, clock, log
        self.opener = opener or urllib.request.urlopen
        self._fires = []
        self.last = {}
        self.heating = {}
        self._heat_at = None
        self.room_temps = {}

    def fire_starts(self):
        """Fire start times from IH Data (GET <data_url>/data/fires, bearer data_token). Failure or unset: the last good list (empty at first)."""
        base, tok = str(self.opts.get('data_url') or '').strip().rstrip('/'), str(self.opts.get('data_token') or '').strip()
        if not base or not tok or not base.startswith(('http://', 'https://')):
            return self._fires
        try:
            req = urllib.request.Request(base + '/data/fires', headers={'Authorization': 'Bearer ' + tok})
            with self.opener(req, timeout=10) as r:
                body = json.loads(r.read(1_000_001))
            self._fires = [f['start'] for f in body['data']['fires'] if isinstance(f.get('start'), str)]
        except Exception as e:
            self.log('fires from IH Data failed (%s)' % type(e).__name__)
        return self._fires

    # ---- discovery ----
    def trvs(self):
        want = [e for e in (self.opts.get('rooms') or []) if e]
        if not want:   # the heating_rooms list is the room config: its climates are analysed
            want = [c for _, cl in H.rooms_from_options(self.opts.get('heating_rooms'))[0] for c in cl]
        if want:
            return want
        ex = tuple(x.lower() for x in (self.opts.get('exclude') or []))
        out = []
        for s in self.ha.get('states') or []:
            e = s.get('entity_id', '')
            if e.startswith('climate.') and e != self.opts.get('nest_entity') \
                    and not any(x in e for x in ex) and s.get('state') != 'unavailable':
                out.append(e)
        return sorted(out)

    def humidity_entities(self):
        want = [e for e in (self.opts.get('humidity_sensors') or []) if e]
        if want:
            return want
        return sorted(s['entity_id'] for s in (self.ha.get('states') or [])
                      if s.get('entity_id', '').startswith('sensor.') and (s.get('attributes') or {}).get('device_class') == 'humidity')

    # ---- learning ----
    def learn(self, room, samples):
        new = 0
        for r in I.warmup_runs(samples):
            old = dict(self.db.query('SELECT start,minutes FROM runs WHERE room=?', (room,)))
            if r['start'] in old:
                if r['minutes'] > old[r['start']]:   # it was still running when first stored
                    self.db.execute('UPDATE runs SET minutes=?,rise=?,min_per_deg=? WHERE room=? AND start=?',
                                    (r['minutes'], r['rise'], r['min_per_deg'], room, r['start']))
            # a start inside a stored run is the same run cut off by the history window
            elif not any(_at(s) < _at(r['start']) < _at(s) + timedelta(minutes=m) for s, m in old.items()):
                self.db.execute('INSERT INTO runs(room,start,minutes,rise,min_per_deg) VALUES(?,?,?,?,?)',
                                (room, r['start'], r['minutes'], r['rise'], r['min_per_deg']))
                new += 1
        rows = self.db.query('SELECT min_per_deg FROM runs WHERE room=? ORDER BY start', (room,))
        vals = [x[0] for x in rows]
        return I.median_min_per_deg(vals), len(vals), new

    def run_once(self):
        now = self.clock()
        start = now - timedelta(days=int(self.opts.get('history_days', 14)))
        rooms, frozen = {}, []
        for ent in self.trvs():
            try:
                samples = I.samples_from_history(self.ha.history(ent, start, now))
            except Exception as e:
                self.log('history failed for %s (%s)' % (ent, type(e).__name__))
                continue
            if 'underfloor' in ent:   # the electric underfloor climates report their heating as hvac_action 'cooling'
                for x in samples:
                    if x['action'] == 'cooling':
                        x['action'] = 'heating'
            mpd, n, _ = self.learn(ent, samples)
            real = [s for s in samples if s['cur'] is not None]
            cur, tgt = (real[-1]['cur'], real[-1]['target']) if real else (None, None)
            sus, why = I.frozen_check(samples, now, float(self.opts.get('frozen_hours', I.FROZEN_HOURS)))
            rooms[ent] = {'room': I.slug(ent), 'current': cur, 'target': tgt, 'min_per_deg': mpd, 'runs': n,
                          'minutes_to_target': I.minutes_to_target(cur, tgt, mpd), 'frozen': sus, 'frozen_why': why}
            if sus:
                frozen.append({'room': I.slug(ent), 'entity': ent, 'why': why, 'since': I.reading_since(samples)})
        mould = {}
        pct, hrs = float(self.opts.get('mould_pct', I.MOULD_PCT)), float(self.opts.get('mould_hours', I.MOULD_HOURS))
        for ent in self.humidity_entities():
            try:
                hs = I.humidity_samples(self.ha.history(ent, now - timedelta(hours=max(24, hrs * 6)), now))
            except Exception as e:
                self.log('history failed for %s (%s)' % (ent, type(e).__name__))
                continue
            mould[ent] = dict(I.mould_check(hs, now, pct, hrs), room=I.slug(ent))
        self.last = {'at': now.isoformat(), 'version': VERSION, 'rooms': rooms, 'frozen': frozen, 'mould': mould,
                     'mould_pct': pct, 'mould_hours': hrs, 'heating': self.heating_insights(now),
                     'valve_vs_room': self.valve_vs_room(now)}
        try:
            self.last['room_temps'] = self.room_temperatures(now)
        except Exception as e:
            self.log('room temperatures failed (%s)' % type(e).__name__)
        return self.last

    # ---- room temperature per room (read-only; the would-set value is only logged, never sent) ----
    def room_temperatures(self, now):
        states = {s.get('entity_id'): s for s in (self.ha.get('states') or [])}
        try:
            areas = self.ha.post('template', {'template': RT.AREAS_TEMPLATE})
        except Exception as e:
            self.log('area map failed (%s)' % type(e).__name__)
            areas = []
        rooms = RT.apply_overrides(RT.room_map(areas if isinstance(areas, list) else [], states,
                                               self.opts.get('room_temp_exclude') or ['underfloor']),
                                   self.opts.get('room_temp_rooms'))
        gain = float(self.opts.get('room_temp_gain', RT.GAIN))
        lo, hi = float(self.opts.get('room_temp_min', RT.MIN_SET)), float(self.opts.get('room_temp_max', RT.MAX_SET))
        out = {}
        for key, r in sorted(rooms.items()):
            val = lambda e: (states.get(e) or {}).get('state')
            cur = lambda e: ((states.get(e) or {}).get('attributes') or {}).get('current_temperature')
            temp, source, n = RT.room_temperature([val(e) for e in r['sensors']], [cur(e) for e in r['valves']])
            tgt = RT._f(val(RT.target_entity(key, rooms)))
            ws = RT.would_set(tgt, temp, gain, lo, hi)
            err = None if tgt is None or temp is None else round(tgt - temp, 2)
            out[key] = {'room': key, 'name': r.get('name') or key, 'temp': temp, 'source': source, 'count': n,
                        'target': tgt, 'error': err, 'would_set': ws, 'valves': len(r['valves'])}
            if temp is not None:
                at = now.replace(second=0, microsecond=0).isoformat()
                self.db.execute('INSERT OR REPLACE INTO room_temp(room,at,temp,source,target,error,would_set) VALUES(?,?,?,?,?,?,?)',
                                (key, at, temp, source, tgt, err, ws))
                if ws is not None:
                    self.log('room %s: %.1f (%s), target %s, would set valves to %s (dry run, nothing sent)' % (key, temp, source, tgt, ws))
        self.db.execute('DELETE FROM room_temp WHERE at < ?', ((now - timedelta(days=60)).isoformat(),))
        self.room_temps = out
        return out

    # ---- valve warm, room cold (history reads only; events kept in our own database) ----
    def keep_event(self, room, e):
        """Store one event as one row: rows that overlap it are the same stretch seen earlier, so the earliest start wins.
        -> the start it is stored under."""
        start, end = e['start'], _at(e['start']) + timedelta(minutes=e['minutes'])
        same = [r for r in self.db.query('SELECT start,minutes,gap,boiler_min FROM valve_events WHERE room=? ORDER BY start', (room,))
                if _at(r[0]) < end and _at(e['start']) < _at(r[0]) + timedelta(minutes=r[1])]
        gap, boiler = e['gap'], e['boiler_min']
        if same and _at(same[0][0]) < _at(start):
            start, gap, boiler = same[0][0], max(gap, same[0][2]), max(boiler, same[0][3])
        for r in same:
            self.db.execute('DELETE FROM valve_events WHERE room=? AND start=?', (room, r[0]))
        self.db.execute('INSERT OR REPLACE INTO valve_events(room,start,minutes,valve,room_temp,target,gap,boiler_min,ongoing) VALUES(?,?,?,?,?,?,?,?,?)',
                        (room, start, round((end - _at(start)).total_seconds() / 60), e['valve'], e['room'], e['target'], gap, boiler, 1 if e['ongoing'] else 0))
        return start

    def valve_vs_room(self, now):
        checks = [c for c in (self.opts.get('valve_checks') or []) if c.get('name') and c.get('climate') and c.get('room_sensor')]
        gap, mins = float(self.opts.get('valve_gap_c', 1.0)), int(self.opts.get('valve_gap_min', 30))
        start = now - timedelta(days=int(self.opts.get('history_days', 14)))
        boiler_ent, out = self.opts.get('boiler_entity') or '', []
        for c in checks:
            try:
                h = lambda e: self.ha.history(e, start, now) if e else []
                ev = V.find_events(h(c['climate']), h(c['room_sensor']), h(c.get('target')), h(boiler_ent),
                                   start.timestamp(), now.timestamp(), gap, mins)
            except Exception as e:
                self.log('valve check failed for %s (%s)' % (c['name'], type(e).__name__))
                continue
            self.db.execute('UPDATE valve_events SET ongoing=0 WHERE room=?', (c['name'],))
            for e in ev:
                self.keep_event(c['name'], e)
            n = self.db.query('SELECT COUNT(*) FROM valve_events WHERE room=?', (c['name'],))[0][0]
            out.append({'name': c['name'], 'events_total': n, 'events_window': len(ev)})
        rows = self.db.query('SELECT room,start,minutes,valve,room_temp,target,gap,boiler_min,ongoing FROM valve_events ORDER BY start DESC LIMIT 100')
        return {'gap_c': gap, 'minutes': mins, 'checks': out,
                'events': [dict(zip(('room', 'start', 'minutes', 'valve', 'room_temp', 'target', 'gap', 'boiler_min', 'ongoing'), r)) for r in rows]}

    # ---- heating analysis (ported from the old scripts; history reads only) ----
    def heating_insights(self, now):
        """race, nest schedule, heating days, gas per degree-day. Recomputed at most every `heating_every_min` minutes (default 60)."""
        every = timedelta(minutes=int(self.opts.get('heating_every_min', 60)))
        if self._heat_at and now - self._heat_at < every and self.heating:
            return self.heating
        days = max(int(self.opts.get('history_days', 14)), 21)
        start, t = now - timedelta(days=days + 2), now.timestamp()
        ids = [s.get('entity_id', '') for s in (self.ha.get('states') or [])]
        gp = self.opts.get('gas_prefix') or H.find_gas_prefix(ids)
        gas = H.gas_entities(gp)
        boiler, nest = self.opts.get('boiler_entity') or '', self.opts.get('nest_entity') or ''
        weather = self.opts.get('weather_entity') or ''
        rooms, _boost = H.rooms_from_options(self.opts.get('heating_rooms'))
        hist = {}
        for ent in H.all_entities(gp, boiler, nest, weather, rooms, _boost):
            try:
                hist[ent] = self.ha.history(ent, start, now)
            except Exception as e:
                self.log('history failed for %s (%s)' % (ent, type(e).__name__))
                hist[ent] = []
        for ent in (boiler, nest, weather):
            hist.setdefault(ent, [])   # an unset entity just gives an empty analysis
        g = lambda k: hist.get(gas.get(k), [])
        fires = self.fire_starts()
        out = {'race': H.race(hist[boiler], hist, t, days=int(self.opts.get('history_days', 14)), rooms=rooms),
               'nest_schedule': H.nest_schedule(hist[nest], t),
               'heating_days': H.heating_days(hist[boiler], g('prev_cost'), g('prev_kwh'), fires, t)}
        if gas:
            res = H.gas_per_degree_day(g('prev_kwh'), g('cur_kwh'), hist[weather], fires, t)
            out['gas_per_degree_day'] = {'summary': res['summary'], 'verdict': res['verdict'], 'text': H.render_gas_per_hdd(res)}
        out['warm_room'] = {e: H.warm_room_status({s['entity_id']: s for s in (self.ha.get('states') or [])}, e, nest)
                            for _, es in rooms for e in es}
        self.heating, self._heat_at = out, now
        return out

    # ---- publish (our own sensors only; live mode) ----
    def publish(self, out):
        w = lambda ent, state, attrs: self.ha.post('states/' + ent, {'state': state, 'attributes': attrs})
        for ent, r in out['rooms'].items():
            m = r['minutes_to_target']
            w('sensor.ih_warmup_' + r['room'], 'unknown' if m is None else m,
              {'unit_of_measurement': 'min', 'friendly_name': 'Warm-up %s' % r['room'].replace('_', ' '), 'minutes_per_degree': r['min_per_deg'],
               'runs_learned': r['runs'], 'current': r['current'], 'target': r['target'], 'source': 'ih_room_insights'})
        for k, r in (out.get('room_temps') or {}).items():
            if r['temp'] is None:
                continue
            w('sensor.room_temp_' + k, r['temp'],
              {'unit_of_measurement': '°C', 'device_class': 'temperature', 'state_class': 'measurement',
               'friendly_name': 'Room temperature %s' % r['name'], 'source': r['source'], 'sources_used': r['count'],
               'target': r['target'], 'error': r['error'], 'would_set': r['would_set'], 'published_by': 'ih_room_insights'})
        names = [f['room'] for f in out['frozen']]
        w('sensor.ih_frozen_valves', len(names), {'friendly_name': 'Suspect valves', 'rooms': names, 'detail': out['frozen'], 'source': 'ih_room_insights'})
        worst = 'ok'
        for m in out['mould'].values():
            if m['level'] == 'high' or (m['level'] == 'watch' and worst == 'ok'):
                worst = m['level']
        w('sensor.ih_mould_risk', worst, {'friendly_name': 'Mould risk', 'rooms': out['mould'], 'threshold_pct': out['mould_pct'],
                                          'hours': out['mould_hours'], 'source': 'ih_room_insights'})
