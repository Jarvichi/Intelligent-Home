"""ih_esp_flash core: checks and esptool calls. stdlib only.

Every check that can refuse a flash lives here so the tests can cover it with a fake runner.
A runner is `runner(cmd_list, on_line) -> return_code`; the real one starts esptool.
"""
import glob
import hashlib
import os
import re
import subprocess
import threading
import time

CHIPS = ('ESP32-C6', 'ESP32-S3')        # a board chip is one of these, or 'unknown' (never flashed)
UNKNOWN = 'unknown'
PORT_RE = re.compile(r'^/dev/tty(USB|ACM)\d{1,2}$')
PORT_GLOBS = ('/dev/ttyUSB*', '/dev/ttyACM*')
OFFSET_RE = re.compile(r'^0x[0-9a-fA-F]{1,8}$')
CHIP_RE = re.compile(r'(?:Chip is|Chip type:)\s+(ESP32(?:-[A-Z0-9]+)?)')
NAME_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9 _.-]{0,39}$')
FILE_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}\.bin$')
IMAGE_MAGIC = 0xE9                      # first byte of every ESP application or bootloader image
MAX_FIRMWARE_BYTES = 16 * 1024 * 1024
ESPTOOL_TIMEOUT_S = 300
DEFAULT_OFFSET = '0x0'                  # merged images start at 0x0 on C6 and S3
MAX_LOG_CHARS = 60000


class Refused(Exception):
    """A safety check said no. str(e) is a plain sentence for the page."""


def list_ports(globber=glob.glob):
    found = []
    for pattern in PORT_GLOBS:
        found.extend(globber(pattern))
    return sorted(p for p in found if PORT_RE.match(p))


def parse_chip(text):
    m = CHIP_RE.search(text or '')
    return m.group(1).upper() if m else None


def sha256_of(data):
    return hashlib.sha256(data).hexdigest()


def check_firmware_bytes(name, data):
    """Refuse files that cannot be an ESP image. Returns the sha256."""
    if not FILE_RE.match(name or ''):
        raise Refused('The file name must be letters, digits, dot, dash or underscore and end in .bin.')
    if not data:
        raise Refused('The file is empty.')
    if len(data) > MAX_FIRMWARE_BYTES:
        raise Refused('The file is larger than 16 MB.')
    if data[0] != IMAGE_MAGIC:
        raise Refused('This is not an ESP image (it must start with byte 0xE9).')
    return sha256_of(data)


def real_runner(cmd, on_line):
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    timer = threading.Timer(ESPTOOL_TIMEOUT_S, p.kill)
    timer.start()
    try:
        for line in p.stdout:
            on_line(line.rstrip('\n'))
        return p.wait()
    finally:
        timer.cancel()


def esptool(port, *args):
    return ['python3', '-m', 'esptool', '--port', port] + list(args)


def detect_chip(port, runner, on_line=lambda s: None):
    """Run chip_id. Returns the chip name, or raises Refused with the reason."""
    seen = []

    def grab(line):
        seen.append(line)
        on_line(line)
    code = runner(esptool(port, 'chip_id'), grab)
    chip = parse_chip('\n'.join(seen))
    if code != 0 or not chip:
        raise Refused('Could not read the chip on %s (esptool exit %s). Hold BOOT while plugging in, or check the cable.' % (port, code))
    return chip


def preflight(enabled, ports, port, board, firmware, offset, confirm, ack_no_ble):
    """All checks that need no USB. Raises Refused. `board` and `firmware` are dict rows."""
    if not enabled:
        raise Refused('Flashing is switched off. It stays off until Andrew OKs USB access for this add-on.')
    if not port or not PORT_RE.match(port):
        raise Refused('Pick a serial port such as /dev/ttyACM0.')
    if port not in ports:
        raise Refused('The add-on cannot see %s. USB access may be off, or the board is not plugged in.' % port)
    if not board:
        raise Refused('Pick a board.')
    if board['chip'] not in CHIPS:
        raise Refused('The chip of board "%s" is not set. Set it to C6 or S3 first.' % board['name'])
    if not firmware:
        raise Refused('Pick a firmware file.')
    if not OFFSET_RE.match(offset or ''):
        raise Refused('The offset must look like 0x0 or 0x10000.')
    if confirm != board['name']:
        raise Refused('Type the board name exactly to confirm.')
    if not firmware['keeps_ble'] and not ack_no_ble:
        raise Refused('This firmware is not marked as keeping the iPhone and watch BLE sensors. Tick the box to say you know, or mark the file.')


def run_flash(board, firmware_path, port, offset, erase, backup_path, backup_bytes, runner, on_line):
    """chip check, backup, optional erase, write. Returns ('ok', msg). Raises Refused on a check failure
    and RuntimeError when an esptool step fails."""
    chip = detect_chip(port, runner, on_line)
    want = board['chip']
    if chip != want:
        raise Refused('Chip mismatch: the board is set to %s but %s is plugged in. Nothing was written.' % (want, chip))
    on_line('--- chip matches (%s)' % chip)
    if backup_path:
        on_line('--- saving the current flash to %s' % backup_path)
        code = runner(esptool(port, 'read_flash', '0x0', hex(backup_bytes), backup_path), on_line)
        if code != 0 or not os.path.isfile(backup_path):
            raise Refused('The backup of the current flash failed, so nothing was written.')
    if erase:
        on_line('--- erasing the whole flash (you ticked this)')
        if runner(esptool(port, 'erase_flash'), on_line) != 0:
            raise RuntimeError('erase_flash failed')
    on_line('--- writing %s at %s' % (os.path.basename(firmware_path), offset))
    if runner(esptool(port, 'write_flash', offset, firmware_path), on_line) != 0:
        raise RuntimeError('write_flash failed')
    return 'ok', 'Written and verified by esptool.'


def now_iso(clock=time.time):
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(clock()))
