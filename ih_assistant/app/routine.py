"""Clara's getting up and going to bed (task 937): the steps, in order, with their minutes. Data and pure functions only; the game
is world.py. She cannot skip a step: where she is in it is worked out from when it began, so nothing ticks and no model is woken.
The saved form is world['routine'] = {'to': 'day'|'bed', 'at': when the first step begins}, plus 'room' ('bed'|'bed reading') going
to bed and 'then' (the screen room she asked for) getting up. A meal is one more (step, minutes) row with its ROOMS and WORDS."""

MORNING = (('wash', 20), ('dress', 10), ('tea', 15))     # out of bed -> dressed and up
EVENING = (('tea', 15), ('wash', 20), ('pjs', 10))       # home -> in bed
ROOMS = {'wash': 'bathroom', 'dress': 'dressing room', 'tea': 'kitchen', 'pjs': 'dressing room'}      # the screen's room for a step
WORDS = {'wash': 'in the bath or shower', 'dress': 'getting dressed', 'tea': 'in the kitchen with a cup of tea', 'pjs': 'putting your pyjamas on'}


def steps(routine):
    return MORNING if routine['to'] == 'day' else EVENING


def minutes(rows):
    return sum(m for _, m in rows)


def ends(routine):
    """When the last step is over."""
    return routine['at'] + minutes(steps(routine)) * 60


def step(routine, now):
    """-> (name, when it ends). 'up' (dressed, or bedtime not begun yet) and 'bed' have no end; else a row of MORNING / EVENING."""
    if not routine or now < routine['at']:
        return 'up', None
    until = routine['at']
    for name, length in steps(routine):
        until += length * 60
        if now < until:
            return name, until
    return ('up' if routine['to'] == 'day' else 'bed'), None


def pyjamas(routine, now):
    """Is she in pyjamas: in bed, putting them on, or in the morning until she is dressed."""
    name = step(routine, now)[0]
    return name in ('bed', 'pjs') or (bool(routine) and routine['to'] == 'day' and name in ('wash', 'dress'))
