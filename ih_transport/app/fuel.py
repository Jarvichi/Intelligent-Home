"""Fuel log for petrol and diesel cars: fill-ups in the add-on's own database (table fuel_fillups in /data/ih.db, see jobsdb.py)
and the numbers the Cars tab shows (miles per gallon, pence per mile, this month's spend, price per litre, last fill-up)."""
import re
from datetime import date as _date, datetime, timezone

import jobsdb

GAL = 4.54609            # litres in one UK gallon
LIMITS = {'litres': (0, 200), 'cost_gbp': (0, 1000), 'odometer': (0, 999999)}
SERIES = 12              # fill-ups drawn in the bar graph
MPG_SAMPLES = 3          # mpg and p/mi are the mean of the latest three full tank intervals
MAX_IMPORT = 2000
DATE = re.compile(r'\d{4}-\d{2}-\d{2}')


class Invalid(ValueError):
    pass


def _num(value, lo, hi):
    if isinstance(value, bool):
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if lo < v <= hi and v == v else None


def clean(row):
    """One validated fill-up {date, litres, cost_gbp, odometer, full}. Raises Invalid."""
    if not isinstance(row, dict):
        raise Invalid('Check the fill-up.')
    litres, cost = _num(row.get('litres'), *LIMITS['litres']), _num(row.get('cost_gbp'), *LIMITS['cost_gbp'])
    if litres is None:
        raise Invalid('Litres must be a number between 0 and 200.')
    if cost is None:
        raise Invalid('Cost must be a number in pounds (up to 1000).')
    odo = row.get('odometer')
    if odo in (None, ''):
        odo = None
    else:
        odo = _num(odo, *LIMITS['odometer'])
        if odo is None:
            raise Invalid('Odometer must be a number of miles.')
    day = str(row.get('date') or datetime.now(timezone.utc).strftime('%Y-%m-%d'))[:10]
    try:
        if not DATE.fullmatch(day):
            raise ValueError
        _date.fromisoformat(day)
    except ValueError:
        raise Invalid('Date must look like 2026-11-08.')
    full = row.get('full', True)
    if not isinstance(full, bool):
        raise Invalid('Check the fill-up.')
    return {'date': day, 'litres': round(litres, 2), 'cost_gbp': round(cost, 2), 'odometer': odo, 'full': full}


def compute(rows, today=None):
    """The card's numbers from fill-ups sorted oldest first (same maths as the old fuel_log.stats)."""
    month = (today or datetime.now(timezone.utc).strftime('%Y-%m-%d'))[:7]
    this_month = [r for r in rows if r['date'].startswith(month)]
    out = {'n': len(rows), 'month_cost': round(sum(r['cost_gbp'] for r in this_month), 2), 'month_litres': round(sum(r['litres'] for r in this_month), 1),
           'series': [{'date': r['date'], 'cost': r['cost_gbp'], 'ppl': round(r['cost_gbp'] / r['litres'] * 100, 1)} for r in rows[-SERIES:]],
           'rows': list(reversed(rows[-SERIES:])), 'last': None, 'mpg': None, 'ppm': None, 'avg_ppl': None, 'odometer': None}
    if rows:
        out['last'] = dict(rows[-1], ppl=round(rows[-1]['cost_gbp'] / rows[-1]['litres'] * 100, 1))
        out['avg_ppl'] = round(sum(r['cost_gbp'] for r in rows) / sum(r['litres'] for r in rows) * 100, 1)
    # between two full fill-ups with an odometer, every litre added since the first (partial fills too) is what was burnt
    prev, mpg, ppm, litres, cost = None, [], [], 0, 0
    for r in rows:
        litres += r['litres']
        cost += r['cost_gbp']
        if r['odometer'] is not None and r['full']:
            if prev is not None and r['odometer'] > prev['odometer']:
                miles = r['odometer'] - prev['odometer']
                mpg.append(miles / (litres / GAL))
                ppm.append(cost * 100 / miles)
            prev, litres, cost = r, 0, 0
    if mpg:
        out['mpg'] = round(sum(mpg[-MPG_SAMPLES:]) / len(mpg[-MPG_SAMPLES:]), 1)
        out['ppm'] = round(sum(ppm[-MPG_SAMPLES:]) / len(ppm[-MPG_SAMPLES:]), 1)
    done = [r for r in rows if r['odometer'] is not None]
    if done:
        out['odometer'] = done[-1]['odometer']
    return out


class FuelLog:
    def __init__(self, root, legacy_dir=None):
        self.root, self.legacy_dir = str(root), legacy_dir
    def _db(self):
        j = jobsdb.shared(self.root, legacy_dir=self.legacy_dir)
        if not j.ready(True):
            raise RuntimeError('The add-on database is unavailable (%s).' % j.error)
        return j.db
    def rows(self, car_id):
        return [{'id': i, 'date': d, 'litres': l, 'cost_gbp': c, 'odometer': o, 'full': bool(f)} for i, d, l, c, o, f in
                self._db().query('SELECT id,date,litres,cost_gbp,odometer,full FROM fuel_fillups WHERE car_id=? ORDER BY date,id', (car_id,))]
    def stats(self, car_id, today=None):
        return compute(self.rows(car_id), today)
    def _insert(self, con, car_id, r):
        con.execute('INSERT INTO fuel_fillups(car_id,date,litres,cost_gbp,odometer,full,added) VALUES(?,?,?,?,?,?,?)',
                    (car_id, r['date'], r['litres'], r['cost_gbp'], r['odometer'], int(r['full']), datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')))
    def add(self, car_id, row):
        r = clean(row)
        with self._db().tx() as con:
            self._insert(con, car_id, r)
        return r
    def delete(self, car_id, ident):
        with self._db().tx() as con:
            return con.execute('DELETE FROM fuel_fillups WHERE car_id=? AND id=?', (car_id, int(ident))).rowcount > 0
    def import_rows(self, car_id, rows):
        """Load an old fuel_log.json list. Rows already stored (same date, litres, cost and odometer) are skipped, so a repeat is harmless.
        Everything is validated first: one bad row stores nothing. -> {'added': n, 'skipped': n}"""
        if not isinstance(rows, list) or len(rows) > MAX_IMPORT:
            raise Invalid('Send a list of fill-ups.')
        good = [clean(r) for r in rows]
        added = 0
        with self._db().tx() as con:
            have = {(d, l, c, o) for d, l, c, o in con.execute('SELECT date,litres,cost_gbp,odometer FROM fuel_fillups WHERE car_id=?', (car_id,))}
            for r in good:
                key = (r['date'], r['litres'], r['cost_gbp'], r['odometer'])
                if key not in have:
                    self._insert(con, car_id, r)
                    have.add(key)
                    added += 1
        return {'added': added, 'skipped': len(good) - added}
