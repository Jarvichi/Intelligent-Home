import io
import json
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import buswindows
import datahub
import main


class Resp:
    def __init__(self, doc): self.data = json.dumps(doc).encode()
    def __enter__(self): return self
    def __exit__(self, *a): pass
    def read(self, n=-1): return self.data[:n]


class FakeHub:
    """Stands in for the ih_data hub: keeps a list, can refuse."""
    def __init__(self, lines=None, source='option', mode='ok'):
        self.lines, self.source, self.mode, self.requests = list(lines or []), source, mode, []
    def __call__(self, request, timeout=0):
        body = json.loads(request.data) if request.data else None
        self.requests.append((request.get_method(), request.full_url, request.get_header('Authorization'), body))
        if self.mode == 'down': raise OSError('down')
        if self.mode == '403': raise urllib.error.HTTPError(request.full_url, 403, 'no', {}, io.BytesIO(b'{}'))
        if request.get_method() == 'GET': return Resp({'windows': self.lines, 'source': self.source})
        if self.mode == '400': raise urllib.error.HTTPError(request.full_url, 400, 'bad', {}, io.BytesIO(json.dumps({'ok': False, 'error': 'bad line', 'bad': ['zzz']}).encode()))
        self.lines, self.source = body['windows'], 'stored'
        return Resp({'ok': True, 'windows': self.lines})


SEED = ['mon,tue,wed,thu,fri@07:00-09:00', 'stopa:mon@07:45+25', 'fri@15:30-17:00']
ROW = {'stop': '', 'days': ['sat', 'mon'], 'start': '08:00', 'end': '10:00', 'adj': ''}


def make(d, hub_lines=None, mode='ok', source='option', url='http://hub:1', token='t'):
    svc = main.Services(d, {'bus_mode': 'disabled', 'data_url': url, 'data_token': token}, ha=type('HA', (), {'get': lambda self, p, timeout=30: {'state': '1', 'attributes': {}}})())
    opener = FakeHub(SEED if hub_lines is None else hub_lines, source, mode)
    svc.hub.opener = opener
    return svc, opener


class LineTests(unittest.TestCase):
    def test_round_trip(self):
        for text in SEED + ['mon@07:45-25+25']:
            self.assertEqual(buswindows.line(buswindows.parse_line(text)), text)
    def test_bad_rows(self):
        for row in (dict(ROW, days=[]), dict(ROW, days=['xyz']), dict(ROW, start='25:00'), dict(ROW, end='07:00'), dict(ROW, stop='a b')):
            with self.assertRaises(buswindows.Invalid): buswindows.clean_row(row)
    def test_unreadable_line(self):
        self.assertIsNone(buswindows.parse_line('nonsense'))
    def test_days_sorted(self):
        self.assertEqual(buswindows.line(buswindows.clean_row(ROW)), 'mon,sat@08:00-10:00')


class SyncTests(unittest.TestCase):
    def test_first_start_seeds_from_hub_option(self):
        with tempfile.TemporaryDirectory() as d:
            svc, hub = make(d)
            svc.windows_sync()
            self.assertEqual(svc.windows.lines(), SEED)
            self.assertTrue(svc.windows_synced); self.assertIn('Copied 3', svc.windows_note)
            self.assertEqual([r[0] for r in hub.requests], ['GET'])   # seeding never writes to the hub
    def test_empty_hub_still_marks_seeded(self):
        with tempfile.TemporaryDirectory() as d:
            svc, hub = make(d, hub_lines=[]); svc.windows_sync()
            self.assertTrue(svc.windows.seeded()); self.assertEqual(svc.windows.list(), [])
    def test_unreadable_hub_line_is_not_copied(self):
        with tempfile.TemporaryDirectory() as d:
            svc, hub = make(d, hub_lines=['nonsense']); svc.windows_sync()
            self.assertFalse(svc.windows.seeded()); self.assertFalse(svc.windows_synced)
    def test_restart_resends_stored_list(self):
        with tempfile.TemporaryDirectory() as d:
            svc, hub = make(d); svc.windows_sync()
            hub.lines = []   # the hub lost its list
            svc2 = main.Services(d, {'bus_mode': 'disabled', 'data_url': 'http://hub:1', 'data_token': 't'}, ha=svc.ha); svc2.hub.opener = hub
            svc2.windows_sync()
            self.assertEqual(hub.lines, SEED); self.assertTrue(svc2.windows_synced)
            self.assertEqual(hub.requests[-1][:3], ('PUT', 'http://hub:1/data/bus/windows', 'Bearer t'))
    def test_notes_for_unset_down_and_403(self):
        with tempfile.TemporaryDirectory() as d:
            svc, _ = make(d, url='', token=''); svc.windows_sync()
            self.assertIn('not set', svc.windows_note); self.assertFalse(svc.windows_synced)
        for mode, word in (('403', '403'), ('down', 'not answering')):
            with tempfile.TemporaryDirectory() as d:
                svc, _ = make(d, mode=mode); svc.windows_sync()
                self.assertIn(word, svc.windows_note); self.assertFalse(svc.windows.seeded())


class ChangeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.svc, self.hub = make(self.tmp.name); self.svc.windows_sync()
    def test_add_edit_delete_send_full_list(self):
        state = self.svc.windows_change('add', ROW)
        self.assertEqual(self.hub.lines, SEED + ['mon,sat@08:00-10:00']); self.assertEqual(len(state['rows']), 4)
        ident = state['rows'][3]['id']
        self.svc.windows_change('edit', dict(ROW, days=['sun']), ident)
        self.assertEqual(self.hub.lines[-1], 'sun@08:00-10:00')
        self.svc.windows_change('delete', None, ident)
        self.assertEqual(self.hub.lines, SEED); self.assertEqual(self.svc.windows.lines(), SEED)
    def test_usual_time_row_keeps_minutes_on_edit(self):
        row = self.svc.windows.list()[1]
        self.svc.windows_change('edit', {'stop': row['stop'], 'days': row['days'], 'start': '07:50', 'end': '', 'adj': row['adj']}, row['id'])
        self.assertEqual(self.hub.lines[1], 'stopa:mon@07:50+25')
    def test_hub_rejects_nothing_saved(self):
        self.hub.mode = '400'
        with self.assertRaises(buswindows.HubRefused) as c: self.svc.windows_change('add', ROW)
        self.assertEqual(c.exception.bad, ['zzz']); self.assertEqual(self.svc.windows.lines(), SEED)
    def test_hub_down_or_403_nothing_saved(self):
        for mode in ('down', '403'):
            self.hub.mode = mode
            with self.assertRaises(buswindows.Invalid): self.svc.windows_change('add', ROW)
            self.assertEqual(self.svc.windows.lines(), SEED)
    def test_invalid_row_never_reaches_hub(self):
        n = len(self.hub.requests)
        with self.assertRaises(buswindows.Invalid): self.svc.windows_change('add', dict(ROW, days=[]))
        self.assertEqual(len(self.hub.requests), n)
    def test_not_seeded_refuses_change(self):
        with tempfile.TemporaryDirectory() as d:
            svc, _ = make(d)
            with self.assertRaises(buswindows.Invalid): svc.windows_change('add', ROW)
    def test_state_shape(self):
        s = self.svc.windows_state()
        self.assertEqual(set(s), {'rows', 'days', 'stops', 'hub', 'note', 'synced'}); self.assertEqual(len(s['days']), 7)


if __name__ == '__main__':
    unittest.main()
