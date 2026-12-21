import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / 'app'
sys.path.insert(0, str(APP))
import flasher  # noqa: E402
import main  # noqa: E402
from service import Service  # noqa: E402

IMG = b'\xe9' + b'\x00' * 100
PORT = '/dev/ttyACM0'


class FakeRunner:
    """Pretends to be esptool. chip is what chip_id reports; fail lists commands that return 2."""
    def __init__(self, chip='ESP32-C6', fail=()):
        self.chip, self.fail, self.calls = chip, fail, []

    def __call__(self, cmd, on_line):
        sub = [c for c in cmd if c in ('chip_id', 'read_flash', 'erase_flash', 'write_flash')][0]
        self.calls.append(sub)
        if sub in self.fail:
            on_line('A fatal error occurred')
            return 2
        if sub == 'chip_id':
            on_line('Chip is %s (revision v0.1)' % self.chip)
        if sub == 'read_flash':
            Path(cmd[-1]).write_bytes(b'old')
        on_line('%s done' % sub)
        return 0


def make(tmp, runner=None, enabled=True, ports=(PORT,)):
    return Service(tmp, enabled, runner=runner or FakeRunner(), port_lister=lambda: list(ports))


class Base(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.tmp = self._t.name

    def tearDown(self):
        self._t.cleanup()

    def setup_board(self, svc, chip='ESP32-C6', ble=True):
        svc.save_board('bedroom', chip)
        svc.add_firmware('zb.bin', IMG, ble)
        b = svc._one('boards', 'name', 'bedroom')
        f = svc._one('firmware', 'filename', 'zb.bin')
        return b['id'], f['id']


class TestChecks(Base):
    def test_parse_chip(self):
        self.assertEqual(flasher.parse_chip('Chip is ESP32-C6 (QFN40)'), 'ESP32-C6')
        self.assertEqual(flasher.parse_chip('Chip type:          ESP32-S3 (QFN56)'), 'ESP32-S3')
        self.assertIsNone(flasher.parse_chip('nothing'))

    def test_bad_files(self):
        for name, data in (('x.txt', IMG), ('../x.bin', IMG), ('x.bin', b''), ('x.bin', b'\x00abc'), ('x.bin', IMG + b'0' * (17 << 20))):
            with self.assertRaises(flasher.Refused, msg=name):
                flasher.check_firmware_bytes(name, data)

    def test_starting_boards_have_unknown_chip(self):
        svc = make(self.tmp)
        names = {b['name']: b['chip'] for b in svc.state()['boards']}
        self.assertEqual(names, {'bedroom': 'unknown', 'snug': 'unknown', 'guest bedroom': 'unknown', 'living room': 'unknown'})

    def test_disabled_refuses_everything(self):
        svc = make(self.tmp, enabled=False)
        b, f = self.setup_board(svc)
        with self.assertRaisesRegex(flasher.Refused, 'switched off'):
            svc.start_flash(b, f, PORT, confirm='bedroom')
        with self.assertRaisesRegex(flasher.Refused, 'switched off'):
            svc.check_chip(b, PORT)

    def test_no_port(self):
        svc = make(self.tmp, ports=())
        b, f = self.setup_board(svc)
        with self.assertRaisesRegex(flasher.Refused, 'cannot see'):
            svc.start_flash(b, f, PORT, confirm='bedroom')

    def test_bad_port_offset_confirm_chip_unknown(self):
        svc = make(self.tmp)
        b, f = self.setup_board(svc)
        for kw, msg in (({'port': '/dev/sda'}, 'serial port'), ({'offset': 'zero'}, 'offset'), ({'confirm': 'bed'}, 'confirm')):
            args = dict(port=PORT, offset='0x0', confirm='bedroom')
            args.update(kw)
            with self.assertRaisesRegex(flasher.Refused, msg):
                svc.start_flash(b, f, args['port'], args['offset'], confirm=args['confirm'])
        svc.save_board('snug', 'unknown')
        sid = svc._one('boards', 'name', 'snug')['id']
        with self.assertRaisesRegex(flasher.Refused, 'not set'):
            svc.start_flash(sid, f, PORT, confirm='snug')

    def test_ble_warning_needs_tick(self):
        svc = make(self.tmp)
        b, f = self.setup_board(svc, ble=False)
        with self.assertRaisesRegex(flasher.Refused, 'BLE'):
            svc.start_flash(b, f, PORT, confirm='bedroom')
        svc.start_flash(b, f, PORT, confirm='bedroom', ack_no_ble=True, background=False)
        self.assertEqual(svc.job['status'], 'ok')

    def test_tampered_file_refused(self):
        svc = make(self.tmp)
        b, f = self.setup_board(svc)
        Path(self.tmp, 'firmware', 'zb.bin').write_bytes(IMG + b'x')
        with self.assertRaisesRegex(flasher.Refused, 'checksum'):
            svc.start_flash(b, f, PORT, confirm='bedroom')


class TestFlash(Base):
    def test_good_flash_logged_and_backed_up(self):
        r = FakeRunner()
        svc = make(self.tmp, r)
        b, f = self.setup_board(svc)
        fid = svc.start_flash(b, f, PORT, confirm='bedroom', background=False)
        self.assertEqual(r.calls, ['chip_id', 'read_flash', 'write_flash'])
        row = svc.state()['flashes'][0]
        self.assertEqual((row['id'], row['status']), (fid, 'ok'))
        self.assertTrue(os.path.isfile(row['backup']))
        self.assertIn('write_flash done', svc.flash_log(fid))

    def test_chip_mismatch_writes_nothing(self):
        r = FakeRunner(chip='ESP32-S3')
        svc = make(self.tmp, r)
        b, f = self.setup_board(svc)
        fid = svc.start_flash(b, f, PORT, confirm='bedroom', background=False)
        self.assertEqual(r.calls, ['chip_id'])
        row = svc.state()['flashes'][0]
        self.assertEqual(row['status'], 'refused')
        self.assertIn('mismatch', row['message'])

    def test_backup_failure_writes_nothing(self):
        r = FakeRunner(fail=('read_flash',))
        svc = make(self.tmp, r)
        b, f = self.setup_board(svc)
        svc.start_flash(b, f, PORT, confirm='bedroom', background=False)
        self.assertNotIn('write_flash', r.calls)
        self.assertEqual(svc.state()['flashes'][0]['status'], 'refused')

    def test_erase_only_when_ticked_and_skip_backup(self):
        r = FakeRunner()
        svc = make(self.tmp, r)
        b, f = self.setup_board(svc)
        svc.start_flash(b, f, PORT, confirm='bedroom', erase=True, skip_backup=True, background=False)
        self.assertEqual(r.calls, ['chip_id', 'erase_flash', 'write_flash'])

    def test_write_failure_is_failed_status(self):
        svc = make(self.tmp, FakeRunner(fail=('write_flash',)))
        b, f = self.setup_board(svc)
        svc.start_flash(b, f, PORT, confirm='bedroom', background=False)
        self.assertEqual(svc.state()['flashes'][0]['status'], 'failed')

    def test_no_chip_read(self):
        svc = make(self.tmp, FakeRunner(fail=('chip_id',)))
        b, f = self.setup_board(svc)
        svc.start_flash(b, f, PORT, confirm='bedroom', background=False)
        self.assertEqual(svc.state()['flashes'][0]['status'], 'refused')

    def test_check_chip(self):
        svc = make(self.tmp, FakeRunner(chip='ESP32-S3'))
        b, _ = self.setup_board(svc)
        self.assertEqual(svc.check_chip(b, PORT), {'chip': 'ESP32-S3', 'matches': False, 'board_chip': 'ESP32-C6'})


class TestHttp(Base):
    def test_token_peer_and_flow(self):
        svc = make(self.tmp, enabled=False)
        api = main.serve(svc, 'tok-123', 0, False)
        old = main.PEER
        main.PEER = ''
        ui = main.serve(svc, '', 0, True)
        try:
            base = 'http://127.0.0.1:%d' % api.server_address[1]
            self.assertEqual(urllib.request.urlopen(base + '/healthz').read(), b'ok')
            with self.assertRaises(urllib.error.HTTPError) as c:
                urllib.request.urlopen(base + '/api/state')
            self.assertEqual(c.exception.code, 403)
            req = urllib.request.Request(base + '/api/state', headers={'Authorization': 'Bearer tok-123'})
            self.assertFalse(json.load(urllib.request.urlopen(req))['enabled'])
            up = urllib.request.Request(base + '/api/firmware?name=a.bin&keeps_ble=1', data=IMG, method='POST', headers={'Authorization': 'Bearer tok-123'})
            self.assertTrue(json.load(urllib.request.urlopen(up))['ok'])
            fl = urllib.request.Request(base + '/api/flash', data=b'{}', method='POST', headers={'Authorization': 'Bearer tok-123'})
            with self.assertRaises(urllib.error.HTTPError) as c:
                urllib.request.urlopen(fl)
            self.assertEqual(c.exception.code, 409)
            page = urllib.request.urlopen('http://127.0.0.1:%d/' % ui.server_address[1]).read()
            self.assertIn(b'ESP Flash', page)
        finally:
            main.PEER = old
            api.shutdown(); ui.shutdown()

    def test_empty_token_refuses_api(self):
        svc = make(self.tmp)
        api = main.serve(svc, '', 0, False)
        try:
            req = urllib.request.Request('http://127.0.0.1:%d/api/state' % api.server_address[1], headers={'Authorization': 'Bearer '})
            with self.assertRaises(urllib.error.HTTPError) as c:
                urllib.request.urlopen(req)
            self.assertEqual(c.exception.code, 403)
        finally:
            api.shutdown()


if __name__ == '__main__':
    unittest.main()
