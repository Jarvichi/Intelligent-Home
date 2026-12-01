"""Car sources: one small module per way of getting a car's data into Home Assistant (an integration, a HACS add-on).
See ../../DOCS.md 'Cars: adding a car or fixing a source'. A source module defines:
  NAME      short id stored with each car (never rename it once cars use it)
  LABEL     what the settings page shows
  WHERE     where the data comes from (integration / HACS repository), so a future change is easy to trace
  FUEL      default fuel type: electric, petrol, diesel, hybrid or unknown
  HINTS     {field: [regex, ...]} entity-id patterns tried in order to suggest entities for a field (case-insensitive)
  ACTIONS   {action: [regex, ...]} the same for controls (lock, preheat, cool)
  CONFIRMED False while the patterns are guesses that have not been checked against real entities
Optional: adapt(metrics) -> metrics, to convert odd values (for example a lock that reports 'locked'/'unlocked')."""
import importlib
import pkgutil

def load():
    found = {}
    for module in pkgutil.iter_modules(__path__):
        if module.name.startswith('_'): continue
        mod = importlib.import_module(__name__ + '.' + module.name)
        if all(hasattr(mod, a) for a in ('NAME', 'LABEL', 'WHERE', 'FUEL', 'HINTS', 'ACTIONS')):
            found[mod.NAME] = mod
    return found
