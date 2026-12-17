"""Parcels provider: which parcels are on the way, read from the Evri sensors in Home Assistant (read only, no outside call, no new secret).

The sensors are found by name pattern (`sensor.evri_*`), so no entity id is written in the repository. Per parcel the answer holds: status,
expected date or window, last update. Tracking numbers and addresses are never in the answer (the repo is public and answers may reach Discord).
The attribute names of the sensors are not fixed, so they are matched by word (expected / eta / due / delivery; updated) and anything else is ignored.
When every Evri sensor is unavailable the provider raises, and the hub serves its last good answer flagged stale (up to 6 hours).
Served only to the clients named in the `parcels_clients` option (default: nobody; the ingress page can always look).
"""
import re

TOPIC = 'parcels'
DESCRIPTION = 'Parcels on the way (Evri sensors in Home Assistant): status, expected date or window, last update per parcel. No tracking numbers.'
STALE_KEEP_S = 6 * 3600
INGRESS_CLIENT = 'ingress page'
SENSOR = re.compile(r'^sensor\.evri_[a-z0-9_]+$')
BAD = ('unavailable', 'unknown', 'none', '')
MAX_PARCELS = 50
EXPECTED_KEYS = ('expected', 'eta', 'due', 'delivery_date', 'delivery_window', 'estimated')
UPDATED_KEYS = ('last_update', 'updated', 'last_event', 'last_seen')
NUMBER_KEYS = ('tracking', 'barcode', 'reference', 'postcode', 'address', 'name', 'friendly')


class Parcels:
    def __init__(self, opts):
        self.allowed = {str(c).strip().lower() for c in (opts.get('parcels_clients') or []) if str(c).strip()}

    def allows(self, client):
        return client == INGRESS_CLIENT or str(client).lower() in self.allowed


def _short(v):
    s = str(v).strip()
    return s[:80] if s and s.lower() not in BAD else None


def _pick(attrs, words):
    for k, v in sorted(attrs.items()):
        kl = str(k).lower()
        if any(n in kl for n in NUMBER_KEYS):
            continue
        if any(w in kl for w in words) and isinstance(v, (str, int, float)):
            s = _short(v)
            if s:
                return s
    return None


def _one(state, attrs, updated):
    status = _short(state)
    delivered = bool(status and re.search(r'deliver', status, re.I) and not re.search(r'out for|due|expected|today|will be', status, re.I))
    return {'status': status or 'unknown', 'expected': _pick(attrs, EXPECTED_KEYS), 'updated': _pick(attrs, UPDATED_KEYS) or _short(updated), 'delivered': delivered}


def read(states):
    """List of HA state dicts -> (parcels, sensors_seen, sensors_ok)."""
    out, seen, ok = [], 0, 0
    for st in states if isinstance(states, list) else []:
        eid = st.get('entity_id') if isinstance(st, dict) else None
        if not isinstance(eid, str) or not SENSOR.match(eid):
            continue
        seen += 1
        attrs = st.get('attributes') if isinstance(st.get('attributes'), dict) else {}
        if _short(st.get('state')) is None:
            continue
        ok += 1
        listed = next((v for k, v in attrs.items() if str(k).lower() in ('parcels', 'items', 'tracked_parcels') and isinstance(v, list)), None)
        if listed is not None:      # one sensor that lists all parcels
            for it in listed:
                if isinstance(it, dict):
                    out.append(_one(it.get('status') or it.get('state'), it, None))
        elif str(st.get('state')).strip().isdigit() and not any(w in str(k).lower() for k in attrs for w in EXPECTED_KEYS):
            continue                # a plain count sensor: nothing to list
        else:
            out.append(_one(st.get('state'), attrs, st.get('last_updated')))
    return out[:MAX_PARCELS], seen, ok


def get(c, ha, params, now):
    parcels, seen, ok = read(ha.get('states'))
    if seen and not ok:
        raise LookupError('parcel sensors unavailable')     # the hub then serves the last good answer, flagged stale
    way = [p for p in parcels if not p['delivered']]
    return {'on_the_way': len(way), 'count': len(parcels), 'parcels': parcels, 'sensors': seen}


def text(d):
    if not d.get('parcels'):
        return 'No parcels on the way.'
    return '\n'.join('%s%s' % (p['status'], ', expected ' + p['expected'] if p.get('expected') else '') for p in d['parcels'])
