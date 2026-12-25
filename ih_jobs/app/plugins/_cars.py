"""_cars: shared helper so a car plugin (car_log today) can handle more than one car .
Settings keep today's flat keys = the FIRST car (id 'default'), unchanged. Optional key `cars`: a list of objects, each with an `id` (letters, digits, _ -)
plus overrides of any key, e.g. {"id": "polestar", "car_name": "Polestar", "soc_entity": "sensor.polestar_battery"}.
An extra car does NOT inherit the first car's car-specific values (every *_entity, positions, picture and tyre image urls, publish/friendly name, plug values,
car_name, battery_kwh): they fall back to the plugin DEFAULTS, so a forgotten setting can never read the MINI's sensors. Everything else (user_id, names, thresholds)
is inherited. State of the default car keeps today's names ('tyres', 'charges'); other cars use '<name>.<id>'."""
import re

CAR_SPECIFIC = {'positions', 'picture_url', 'tyre_image_url', 'friendly_name', 'plug_value', 'plug2_value', 'car_name', 'battery_kwh', 'target_psi'}
ID_RE = re.compile(r'^[A-Za-z0-9_-]{1,30}$')


def _specific(key):
    return key.endswith('_entity') or key in CAR_SPECIFIC


def cars_of(settings, defaults=None):
    """-> list of (car_id, settings dict). One entry ('default', settings without `cars`) when there is no usable `cars` list.
    Bad entries (not an object, bad/duplicate/'default' id) are skipped."""
    base = {k: v for k, v in settings.items() if k != 'cars'}
    out = [('default', base)]
    extra = settings.get('cars')
    if not isinstance(extra, list):
        return out
    defaults = defaults or {}
    seen = {'default'}
    for c in extra:
        if not isinstance(c, dict):
            continue
        cid = str(c.get('id', ''))
        if not ID_RE.match(cid) or cid in seen:
            continue
        seen.add(cid)
        s = {k: (defaults[k] if _specific(k) and k in defaults else ('' if k.endswith('_entity') else v)) for k, v in base.items()}
        s.update({k: v for k, v in c.items() if k != 'id'})
        out.append((cid, s))
    return out


def state_key(name, car_id):
    """State file name for a car: the default car keeps the plain name."""
    return name if car_id == 'default' else '%s.%s' % (name, car_id)
