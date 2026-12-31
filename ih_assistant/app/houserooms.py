"""The rooms of her house, for the add-on page's map: read only. The list is the screen firmware's rooms, the pictures are
places/room-<key>.png (drawn by the same scripts as the screen's rooms). Links and grid places only lay the drawing out."""
# (key, name, column 0..3, row 0..5): every linked pair below is side by side or corner to corner, so no line crosses a room
ROOMS = (('lights', 'soft lights', 0, 0), ('window', 'window', 1, 0), ('pond', 'pond', 2, 0), ('garden', 'garden', 3, 0),
         ('study', 'study', 0, 1), ('snug', 'snug', 1, 1), ('cellar', 'cellar', 2, 1), ('conservatory', 'conservatory', 3, 1),
         ('library', 'library', 0, 2), ('hallway', 'hallway', 1, 2), ('kitchen', 'kitchen', 2, 2), ('attic', 'attic', 3, 2),
         ('ballroom', 'ballroom', 0, 3), ('porch', 'porch', 1, 3), ('bedroom', 'bedroom', 2, 3), ('dressing', 'dressing room', 3, 3),
         ('cinema', 'cinema room', 0, 4), ('driveway', 'driveway', 1, 4), ('bathroom', 'bathroom', 2, 4), ('balcony', 'balcony', 3, 4),
         ('shed', 'tool shed', 1, 5))
LINKS = (('porch', 'hallway'), ('porch', 'driveway'), ('driveway', 'shed'), ('hallway', 'snug'), ('hallway', 'kitchen'),
         ('hallway', 'library'), ('hallway', 'bedroom'), ('hallway', 'ballroom'), ('library', 'study'), ('snug', 'window'),
         ('snug', 'lights'), ('ballroom', 'cinema'), ('kitchen', 'cellar'), ('kitchen', 'conservatory'), ('conservatory', 'garden'),
         ('garden', 'pond'), ('bedroom', 'bathroom'), ('bedroom', 'dressing'), ('bedroom', 'balcony'), ('bedroom', 'attic'))
FRESH_S = 5 * 60          # her screen says where she is about once a minute


def view(seen, now, at_home):
    """seen: the saved feelings {'place', 'at'} from the screen's reports. -> {'rooms', 'links', 'now': key or '', 'note'}"""
    keys = {name: key for key, name, _, _ in ROOMS}
    keys.update({key: key for key, _, _, _ in ROOMS})
    here = keys.get(seen.get('place'), '') if at_home and now - (seen.get('at') or 0) < FRESH_S else ''
    note = '' if here else 'Which room she is in is not known just now.' if at_home else 'She is not at home just now.'
    return {'rooms': [{'id': k, 'name': n, 'col': c, 'row': r, 'picture': 'room-' + k} for k, n, c, r in ROOMS],
            'links': [list(x) for x in LINKS], 'now': here, 'note': note}
